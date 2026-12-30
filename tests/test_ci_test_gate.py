"""Tests for scripts/ci_test_gate.py and its wiring in .github/workflows/ci.yml (FZ-07).

FZ-07: the ``tests`` job discarded pytest's exit code and gated only on
``^FAILED `` lines, so collection errors, setup errors, INTERNALERROR,
zero-collected and killed runs all passed the gate. These tests pin:

* the decision logic (``evaluate``) over the full scenario matrix, using output
  shapes taken from real pytest runs;
* the CLI contract (exit codes 0 / 1 / 2);
* the wiring: the REAL ``run:`` blocks of the "Run test suite" and "Gate ..."
  steps are executed under ``bash -e`` (GitHub's default shell, no pipefail)
  with a fake ``pytest``, so re-introducing ``|| true`` or dropping the exit
  code record turns these red.

The known-failure list itself is not touched or re-validated here.
"""
from __future__ import annotations

import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ci_test_gate as gate  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
ALLOWLIST_FILE = ROOT / "docs" / "architecture" / "D10_KNOWN_ENVIRONMENTAL_FAILURES.txt"

KNOWN_A = "tests/test_known.py::test_a"
KNOWN_B = "tests/test_known.py::test_b"
ALLOW = {KNOWN_A, KNOWN_B}
OK_SUMMARY = "1788 passed, 14 skipped, 1 xfailed in 100.00s (0:01:40)"


def _failed(*ids: str, reason: str = " - AssertionError") -> str:
    return "".join(f"FAILED {i}{reason}\n" for i in ids)


# (id, output, exit_code, expected_ok)
MATRIX = [
    ("clean pass", f"....\n{OK_SUMMARY}\n", 0, True),
    ("clean pass with decoration", f"=== {OK_SUMMARY} ===\n", 0, True),
    ("warnings in summary", "1 passed, 2 warnings in 0.01s\n", 0, True),
    ("xfail only", "1 passed, 1 xfailed in 0.02s\n", 0, True),
    ("one listed failure", _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", 1, True),
    ("two listed failures", _failed(KNOWN_A, KNOWN_B) + "2 failed, 1786 passed in 1.0s\n", 1, True),
    ("listed failure without reason suffix", f"FAILED {KNOWN_A}\n1 failed, 5 passed in 1.0s\n", 1, True),
    ("stale allowlist entry, nothing failing", "1788 passed in 1.0s\n", 0, True),
    ("captured stdout 'ERROR ...' line inside a listed failure is not a pytest ERROR entry",
     "--- Captured stdout call ---\nERROR connection refused\nERROR foo.bar failed\n"
     + _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", 1, True),
    ("logged ERROR line inside listed failure is not a pytest ERROR entry",
     "--- Captured log call ---\nERROR    root:mod.py:12 something logged\n"
     + _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", 1, True),
    # --- must fail ---
    ("unlisted failure", _failed("tests/test_new.py::test_x") + "1 failed, 1787 passed in 1.0s\n", 1, False),
    ("listed + unlisted failure",
     _failed(KNOWN_A, "tests/test_new.py::test_x") + "2 failed, 1786 passed in 1.0s\n", 1, False),
    ("strict XPASS surfaces as unlisted FAILED",
     "FAILED tests/test_i.py::test_hint - [XPASS(strict)] needs hint\n1 failed, 1787 passed in 1.0s\n", 1, False),
    ("fixture setup ERROR, exit 1",
     "ERROR tests/test_a.py::test_x - RuntimeError: boom\n1786 passed, 1 error in 1.0s\n", 1, False),
    ("ERROR entry listed although the summary counts none (inconsistent run)",
     "ERROR tests/a.py::t - boom\n1788 passed in 1.0s\n", 0, False),
    ("ERROR entry with a parametrize id containing spaces",
     "ERROR tests/a.py::t[a b] - boom\n1788 passed in 1.0s\n", 0, False),
    ("teardown ERROR, exit 1", "ERROR tests/test_a.py::test_x - boom\n2 passed, 1 error in 0.02s\n", 1, False),
    ("collection ERROR, exit 2",
     "ERROR collecting tests/test_a.py\nERROR tests/test_a.py\n"
     "!!! Interrupted: 1 error during collection !!!\n1 error in 0.23s\n", 2, False),
    ("collection ERROR hides a listed failure (exit 2)",
     _failed(KNOWN_A) + "ERROR tests/test_a.py - ImportError\n1 failed, 1 error in 1.0s\n", 2, False),
    ("listed failure plus setup error (exit 1)",
     _failed(KNOWN_A) + "ERROR tests/test_a.py::t - x\n1 failed, 1 passed, 1 error in 1.0s\n", 1, False),
    ("INTERNALERROR without FAILED line", "INTERNALERROR> Traceback\nINTERNALERROR> KeyError\n", 3, False),
    ("INTERNALERROR even with a clean-looking summary and exit 0",
     f"INTERNALERROR> boom\n{OK_SUMMARY}\n", 0, False),
    ("usage error", "ERROR: usage: pytest [options]\n", 4, False),
    ("nothing collected", "no tests ran in 0.01s\n", 5, False),
    ("interrupted (130)", "....\n", 130, False),
    ("killed / OOM (137) with truncated output", "....\n", 137, False),
    ("pytest not found (127)", "bash: pytest: command not found\n", 127, False),
    ("exit code not recorded", f"{OK_SUMMARY}\n", None, False),
    # Only the exit code reveals these: complete, clean-looking output.
    ("clean summary but segfault at interpreter exit (139)", f"{OK_SUMMARY}\n", 139, False),
    ("clean summary but exit 2", f"{OK_SUMMARY}\n", 2, False),
    ("clean summary but exit 5", f"{OK_SUMMARY}\n", 5, False),
    ("exit 1 and nothing parseable", "something went wrong\n", 1, False),
    ("exit 0 but FAILED line present", _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", 0, False),
    ("exit 0 but summary reports an error", "1787 passed, 1 error in 1.0s\n", 0, False),
    ("exit 0 but nothing passed (all skipped)", "14 skipped in 1.0s\n", 0, False),
    ("summary count exceeds identified FAILED lines",
     _failed(KNOWN_A, KNOWN_B) + "3 failed, 1785 passed in 1.0s\n", 1, False),
    ("exit 1 with no failures and no errors reported", "1788 passed in 1.0s\n", 1, False),
    ("CR-terminated FAILED id never matches the list (preserved fail-closed)",
     f"FAILED {KNOWN_A}\r\n1 failed, 1787 passed in 1.0s\r\n", 1, False),
    ("empty output, exit 0", "", 0, False),
]


@pytest.mark.parametrize("name,output,code,expected", MATRIX, ids=[m[0] for m in MATRIX])
def test_gate_matrix(name: str, output: str, code: int | None, expected: bool) -> None:
    v = gate.evaluate(output, code, ALLOW)
    assert v.ok is expected, (name, v.reasons)
    assert bool(v.reasons) is (not expected)


def test_new_failures_and_known_failures_are_reported_separately() -> None:
    out = _failed(KNOWN_A, "tests/test_new.py::test_x") + "2 failed, 5 passed in 1.0s\n"
    v = gate.evaluate(out, 1, ALLOW)
    assert v.known_failures_seen == [KNOWN_A]
    assert v.new_failures == ["tests/test_new.py::test_x"]


def test_errors_are_never_allowlisted() -> None:
    # Even an allowlist naming the exact node ID cannot excuse an ERROR entry.
    out = "ERROR tests/test_known.py::test_a - boom\n3 passed, 1 error in 1.0s\n"
    assert not gate.evaluate(out, 1, {KNOWN_A, "tests/test_known.py::test_a - boom"}).ok


def test_summary_parser_uses_last_summary_line() -> None:
    out = "99 passed in 0.01s\n1 failed, 3 passed in 1.0s\n"  # bare decoy printed by a test, then the real one
    s = gate.parse_summary(out)
    assert s is not None and (s.failed, s.passed) == (1, 3)


def test_allowlist_semantics_unchanged() -> None:
    text = "# comment\n\n" + KNOWN_A + "\n" + KNOWN_A + "\n  indented::never\n" + KNOWN_B + "\n"
    assert gate.parse_allowlist(text) == {KNOWN_A, KNOWN_B, "  indented::never"}
    # "id - reason" is cut at the first " - " exactly like the previous sed.
    assert gate.parse_failed_ids("FAILED a::b[x - y] - reason\n") == {"a::b[x"}


def test_real_allowlist_file_parses_to_node_ids() -> None:
    entries = gate.parse_allowlist(ALLOWLIST_FILE.read_bytes().decode("utf-8"))
    assert entries, "allowlist parsed empty"
    assert all("::" in e and e.startswith("tests/") for e in entries)


# --------------------------------------------------------------------- CLI

def _run_cli(tmp: Path, output: str | None, code: str | None, allow: str | None = "# none\n"):
    args = [sys.executable, str(ROOT / "scripts" / "ci_test_gate.py")]
    out_f, code_f, allow_f = tmp / "out.txt", tmp / "rc.txt", tmp / "allow.txt"
    if output is not None:
        out_f.write_bytes(output.encode())
    if code is not None:
        code_f.write_text(code)
    if allow is not None:
        allow_f.write_text(allow)
    args += ["--output", str(out_f), "--exit-code-file", str(code_f), "--allowlist", str(allow_f)]
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def test_cli_pass(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, f"{OK_SUMMARY}\n", "0\n")
    assert r.returncode == 0 and "Test gate passed" in r.stdout


def test_cli_fail_prints_reason(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, "ERROR collecting tests/a.py\n1 error in 0.1s\n", "2\n")
    assert r.returncode == 1
    assert "TEST GATE FAILED" in r.stdout and "exited with code 2" in r.stdout


def test_cli_fail_on_unlisted_failure_names_it(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, _failed("tests/test_new.py::test_x") + "1 failed, 5 passed in 1s\n", "1\n")
    assert r.returncode == 1 and "tests/test_new.py::test_x" in r.stdout


@pytest.mark.parametrize("code", [None, "", "abc\n"])
def test_cli_unrecorded_or_garbled_exit_code_fails(tmp_path: Path, code: str | None) -> None:
    r = _run_cli(tmp_path, f"{OK_SUMMARY}\n", code)
    assert r.returncode == 1 and "not recorded" in r.stdout


def test_cli_cr_in_output_is_not_normalised_away(tmp_path: Path) -> None:
    # Same shape as the unit case, but through the file-reading path: a CR-terminated
    # node ID must not be silently "fixed" into matching the list.
    r = _run_cli(tmp_path, f"FAILED {KNOWN_A}\r\n1 failed, 1787 passed in 1.0s\r\n", "1\n", allow=KNOWN_A + "\n")
    assert r.returncode == 1


def test_cli_cr_in_allowlist_is_not_normalised_away(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", "1\n", allow=KNOWN_A + "\r\n")
    assert r.returncode == 1


def test_cli_listed_failure_passes_through_the_file_path(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, _failed(KNOWN_A) + "1 failed, 1787 passed in 1.0s\n", "1\n", allow=KNOWN_A + "\n")
    assert r.returncode == 0 and KNOWN_A in r.stdout


def test_cli_missing_output_fails(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, None, "0\n")
    assert r.returncode == 1


def test_cli_missing_allowlist_is_a_gate_error(tmp_path: Path) -> None:
    r = _run_cli(tmp_path, f"{OK_SUMMARY}\n", "0\n", allow=None)
    assert r.returncode == 2 and "GATE ERROR" in r.stdout


# ------------------------------------------------------------------ wiring

def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _tests_job_steps() -> dict[str, str]:
    # The pytest + gate steps live in the matrix job; the job named `tests` is only the aggregate.
    found: dict[str, str] = {}
    for st in _workflow()["jobs"]["tests_matrix"]["steps"]:
        n = st.get("name", "")
        if n.startswith("Run test suite"):
            found["run"] = st["run"]
        elif n.startswith("Gate on"):
            found["gate"] = st["run"]
    assert set(found) == {"run", "gate"}, f"expected both steps in the tests job, found {sorted(found)}"
    return found


_NEEDS_BASH = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="wiring test executes the workflow's bash steps",
)


def _run_real_steps(tmp: Path, pytest_output: str, pytest_rc: int, run_step1: bool = True) -> tuple[int, int]:
    """Run the workflow's two real steps with a fake pytest; return their exit codes."""
    steps = _tests_job_steps()
    bindir = tmp / "bin"
    bindir.mkdir()
    shim = bindir / "pytest"
    shim.write_text('#!/bin/bash\ncat "$FAKE_OUT"\nexit "$FAKE_RC"\n')
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    (tmp / "fake_out.txt").write_bytes(pytest_output.encode())
    env = {
        "PATH": f"{bindir}:/usr/bin:/bin:{Path(sys.executable).parent}",
        "FAKE_OUT": str(tmp / "fake_out.txt"),
        "FAKE_RC": str(pytest_rc),
        "HOME": str(tmp),
    }
    scratch = tmp / "scratch"
    scratch.mkdir()

    def run(script: str) -> int:
        f = tmp / "step.sh"
        f.write_text(script.replace("/tmp/", f"{scratch}/"), encoding="utf-8")  # relocate scratch paths only
        # `bash -e` == GitHub's default shell for run: without `shell:` (no pipefail).
        return subprocess.run(["bash", "-e", str(f)], cwd=ROOT, env=env, capture_output=True, timeout=60).returncode

    rc1 = run(steps["run"]) if run_step1 else 0
    rc2 = run(steps["gate"])
    return rc1, rc2


def _job_is_red(tmp: Path, pytest_output: str, pytest_rc: int, run_step1: bool = True) -> bool:
    """True if either of the workflow's two real steps fails."""
    rc1, rc2 = _run_real_steps(tmp, pytest_output, pytest_rc, run_step1)
    return rc1 != 0 or rc2 != 0


@_NEEDS_BASH
@pytest.mark.parametrize(
    "output,rc,red",
    [
        (f"{OK_SUMMARY}\n", 0, False),
        (_failed("tests/test_new.py::test_x") + "1 failed, 1787 passed in 1.0s\n", 1, True),
        ("ERROR collecting tests/a.py\n1 error in 0.1s\n", 2, True),
        ("ERROR tests/a.py::t - boom\n1786 passed, 1 error in 1.0s\n", 1, True),
        ("INTERNALERROR> boom\n", 3, True),
        ("no tests ran in 0.01s\n", 5, True),
        ("....\n", 137, True),
        ("bash: pytest: command not found\n", 127, True),
        (f"{OK_SUMMARY}\n", 139, True),  # clean output, only the exit code reveals the crash
    ],
    ids=["clean", "unlisted-failure", "collection-error", "setup-error",
         "internalerror", "nothing-collected", "killed", "no-pytest", "segfault-at-exit-clean-output"],
)
def test_workflow_steps_end_to_end(tmp_path: Path, output: str, rc: int, red: bool) -> None:
    assert _job_is_red(tmp_path, output, rc) is red


@_NEEDS_BASH
def test_workflow_listed_failure_is_tolerated_only_with_exit_code_1(tmp_path: Path) -> None:
    # Uses a real entry of the committed known-failure list (not hard-coded, not modified).
    entry = sorted(gate.parse_allowlist(ALLOWLIST_FILE.read_bytes().decode("utf-8")))[0]
    out = _failed(entry) + "1 failed, 1787 passed in 1.0s\n"
    (tmp_path / "a").mkdir()
    assert _job_is_red(tmp_path / "a", out, 1) is False
    (tmp_path / "b").mkdir()
    assert _job_is_red(tmp_path / "b", out, 2) is True  # same output, but pytest was interrupted


@_NEEDS_BASH
def test_workflow_step_one_is_required(tmp_path: Path) -> None:
    # If the test step never ran there is no exit-code record: the gate must fail.
    assert _job_is_red(tmp_path, f"{OK_SUMMARY}\n", 0, run_step1=False) is True


def test_workflow_does_not_discard_pytest_exit_code() -> None:
    steps = _tests_job_steps()
    assert "|| true" not in steps["run"].replace("PIPESTATUS", "")
    assert "PIPESTATUS" in steps["run"]
    assert "ci_test_gate.py" in steps["gate"] and "--exit-code-file" in steps["gate"]


# ------------------------------------------------------------------------------------------
# C-e: Python 3.11/3.12 matrix, independent completion receipts, aggregate `tests` gate.
# These tests parse the workflow and execute its real bash fragments with simulated inputs.
# They do NOT reproduce GitHub's hosted matrix-output aggregation; that needs a real PR run.
# ------------------------------------------------------------------------------------------

PYTHONS = ["3.11", "3.12"]
RECEIPTS = {"3.11": "python_311_result", "3.12": "python_312_result"}
MATRIX_EXPR = "${{ matrix.python-version }}"
ALLOWLIST_ARG = "--allowlist docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt"
GATE_COMMAND = (
    "python3 scripts/ci_test_gate.py --output /tmp/pytest-output.txt "
    "--exit-code-file /tmp/pytest-exit-code.txt " + ALLOWLIST_ARG
)
EXPR_RE = re.compile(r"^\$\{\{\s*(.+?)\s*\}\}$")


def _matrix_job() -> dict:
    return _workflow()["jobs"]["tests_matrix"]


def _step(job: dict, step_id: str) -> dict:
    found = [st for st in job["steps"] if st.get("id") == step_id]
    assert len(found) == 1, f"expected exactly one step with id {step_id!r}, found {len(found)}"
    return found[0]


def _always(cond: object) -> bool:
    if not isinstance(cond, str):
        return False
    m = EXPR_RE.match(cond.strip())
    return (m.group(1) if m else cond.strip()) == "always()"


def _tolerates_failure(node: dict) -> bool:
    return node.get("continue-on-error") not in (None, False)


def _expand(value: object, ctx: dict[str, str]) -> str:
    """Evaluate a workflow env value against the simulated contexts; unmodelled expressions fail loudly."""
    text = str(value)
    m = EXPR_RE.match(text.strip())
    if m is None:
        return text  # a literal (a hard-coded value is caught by the structural tests)
    assert m.group(1) in ctx, f"unmodelled expression in workflow env: {m.group(1)!r}"
    return ctx[m.group(1)]


def _bash(tmp: Path, name: str, script: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    d = tmp / name
    d.mkdir()
    f = d / "step.sh"
    f.write_text(script, encoding="utf-8")
    full = {"PATH": "/usr/bin:/bin", **env}
    # `bash -e` == GitHub's default shell for run: without `shell:` (no pipefail).
    return subprocess.run(["bash", "-e", str(f)], cwd=d, env=full, capture_output=True, timeout=30)


def _recorder(tmp: Path, name: str, python: str, job_status: str, suite: str, gate_outcome: str):
    step = _step(_matrix_job(), "record_result")
    ctx = {
        "matrix.python-version": python,
        "job.status": job_status,
        "steps.run_suite.outcome": suite,
        "steps.exit_code_gate.outcome": gate_outcome,
    }
    env = {k: _expand(v, ctx) for k, v in step["env"].items()}
    out = tmp / f"{name}.github_output"
    out.write_text("")
    proc = _bash(tmp, name, step["run"], {**env, "GITHUB_OUTPUT": str(out)})
    lines = [ln for ln in out.read_text().splitlines() if ln]
    return proc.returncode, lines


def _aggregate_passes(
    tmp: Path, name: str, matrix: str, r311: str, r312: str,
    distributions: str = "success",
    token_acl: str = "success",
    workflow_claim: str = "success",
) -> bool:
    steps = _workflow()["jobs"]["tests"]["steps"]
    assert len(steps) == 1
    ctx = {
        "needs.tests_matrix.result": matrix,
        "needs.tests_matrix.outputs.python_311_result": r311,
        "needs.tests_matrix.outputs.python_312_result": r312,
        "needs.python-distributions.result": distributions,
        "needs.token-acl-windows.result": token_acl,
        "needs.workflow-claim-windows.result": workflow_claim,
    }
    env = {k: _expand(v, ctx) for k, v in steps[0]["env"].items()}
    return _bash(tmp, name, steps[0]["run"], env).returncode == 0


# ------------------------------------------------------------------ structure of the workflow


def test_ci_job_set_and_permissions_are_the_expected_ones() -> None:
    doc = _workflow()
    # The aggregate required check consumes the distribution build and both Windows invariants,
    # in addition to the Python 3.11/3.12 matrix receipts.
    assert set(doc["jobs"]) == {
        "drift-and-ownership", "python-distributions", "tests_matrix", "tests",
        "token-acl-windows", "workflow-claim-windows",
    }
    assert doc["permissions"] == {"contents": "read"}


def test_ci_matrix_is_exactly_python_311_and_312_without_fail_fast() -> None:
    job = _matrix_job()
    versions = job["strategy"]["matrix"]["python-version"]
    assert versions == PYTHONS and all(isinstance(v, str) for v in versions)  # unquoted 3.10 would be a float
    assert job["strategy"]["fail-fast"] is False
    assert job["name"] == "tests (" + MATRIX_EXPR + ")"


def test_ci_each_leg_sets_up_its_own_interpreter_and_uploads_a_unique_artifact() -> None:
    steps = _matrix_job()["steps"]
    setup = next(st for st in steps if st.get("name") == "Set up Python")
    assert setup["with"]["python-version"] == MATRIX_EXPR and setup["with"]["cache"] == "pip"
    upload = next(st for st in steps if str(st.get("uses", "")).startswith("actions/upload-artifact@"))
    expanded = {upload["with"]["name"].replace(MATRIX_EXPR, v) for v in PYTHONS}
    assert len(expanded) == len(PYTHONS) and MATRIX_EXPR in upload["with"]["name"]
    assert upload.get("if") == "always()"


def test_ci_suite_and_gate_steps_are_the_unchanged_existing_ones() -> None:
    job = _matrix_job()
    run, gate_step = _step(job, "run_suite"), _step(job, "exit_code_gate")
    assert run["name"].startswith("Run test suite") and "pytest tests/ -q --tb=short" in run["run"]
    assert gate_step["name"].startswith("Gate on")
    assert " ".join(gate_step["run"].replace("\\\n", " ").split()) == GATE_COMMAND


def test_ci_job_outputs_are_two_distinct_version_specific_receipts() -> None:
    outs = _matrix_job()["outputs"]
    assert outs == {name: "${{ steps.record_result.outputs." + name + " }}" for name in RECEIPTS.values()}
    assert len(set(outs)) == len(PYTHONS)  # unique static names, no shared result key


def test_ci_recorder_is_last_unconditional_and_reads_actual_outcomes() -> None:
    job = _matrix_job()
    steps = job["steps"]
    rec = _step(job, "record_result")
    ids = [st.get("id") for st in steps]
    upload_at = next(i for i, st in enumerate(steps) if str(st.get("uses", "")).startswith("actions/upload-artifact@"))
    assert steps[-1] is rec  # after the suite, artifact and gate steps
    assert ids.index("run_suite") < upload_at < ids.index("exit_code_gate") < ids.index("record_result")
    assert _always(rec["if"])
    assert rec["env"] == {
        "MATRIX_PYTHON": MATRIX_EXPR,
        "JOB_STATUS": "${{ job.status }}",
        "SUITE_OUTCOME": "${{ steps.run_suite.outcome }}",
        "GATE_OUTCOME": "${{ steps.exit_code_gate.outcome }}",
    }
    # only the pre-continue-on-error `outcome` counts; the post-tolerance `conclusion` must never be used
    assert "conclusion" not in str(rec)


def test_ci_nothing_tolerates_failure_or_can_skip_the_suite_gate_or_recorder() -> None:
    job, agg = _matrix_job(), _workflow()["jobs"]["tests"]
    assert not _tolerates_failure(job) and "if" not in job
    assert not _tolerates_failure(agg)
    for sid in ("run_suite", "exit_code_gate", "record_result"):
        assert not _tolerates_failure(_step(job, sid)), sid
    for sid in ("run_suite", "exit_code_gate"):
        assert "if" not in _step(job, sid), sid  # the existing gate must never be conditionally skipped
    assert all(not _tolerates_failure(st) for st in agg["steps"]) and all("if" not in st for st in agg["steps"])


def test_ci_aggregate_rejects_each_distribution_or_windows_invariant_failure(tmp_path: Path) -> None:
    assert not _aggregate_passes(tmp_path, "distribution-fails", "success", "success", "success", distributions="failure")
    assert not _aggregate_passes(tmp_path, "token-acl-fails", "success", "success", "success", token_acl="failure")
    assert not _aggregate_passes(tmp_path, "claim-fails", "success", "success", "success", workflow_claim="failure")


def test_ci_aggregate_is_named_tests_and_consumes_the_matrix_result_and_both_receipts() -> None:
    agg = _workflow()["jobs"]["tests"]
    assert agg["name"] == "tests"
    assert (agg["needs"] if isinstance(agg["needs"], list) else [agg["needs"]]) == [
        "tests_matrix", "python-distributions", "token-acl-windows", "workflow-claim-windows"
    ]
    assert _always(agg["if"])
    assert len(agg["steps"]) == 1
    assert agg["steps"][0]["env"] == {
        "MATRIX_RESULT": "${{ needs.tests_matrix.result }}",
        "PYTHON_311_RESULT": "${{ needs.tests_matrix.outputs.python_311_result }}",
        "PYTHON_312_RESULT": "${{ needs.tests_matrix.outputs.python_312_result }}",
        "PYTHON_DISTRIBUTIONS_RESULT": "${{ needs.python-distributions.result }}",
        "TOKEN_ACL_WINDOWS_RESULT": "${{ needs.token-acl-windows.result }}",
        "WORKFLOW_CLAIM_WINDOWS_RESULT": "${{ needs.workflow-claim-windows.result }}",
    }


# --------------------------------------------------------------- completion-recorder behaviour

# job.status, full-suite step outcome, existing gate outcome, expected receipt
RECORDER_CASES = [
    ("success", "success", "success", "success"),
    ("success", "failure", "success", "success"),  # an outcome the existing gate accepted is not overridden
    ("failure", "failure", "success", "failure"),
    ("success", "skipped", "success", "failure"),
    ("success", "cancelled", "success", "failure"),
    ("success", "success", "failure", "failure"),
    ("cancelled", "cancelled", "cancelled", "failure"),
    ("failure", "success", "success", "failure"),  # job.status alone vetoes
    ("success", "success", "skipped", "failure"),
    ("success", "success", "cancelled", "failure"),
    ("success", "success", "", "failure"),
    ("success", "", "success", "failure"),
    ("", "success", "success", "failure"),
    ("success", "success", "Success", "failure"),  # exact match only
]


@_NEEDS_BASH
@pytest.mark.parametrize("python", PYTHONS)
@pytest.mark.parametrize("job_status,suite,gate_outcome,expected", RECORDER_CASES)
def test_ci_recorder_emits_exactly_one_own_receipt(
    tmp_path: Path, python: str, job_status: str, suite: str, gate_outcome: str, expected: str
) -> None:
    rc, lines = _recorder(tmp_path, "rec", python, job_status, suite, gate_outcome)
    assert rc == 0
    assert lines == [f"{RECEIPTS[python]}={expected}"]  # one line, only this interpreter's key


@_NEEDS_BASH
@pytest.mark.parametrize("python", ["3.13", "3.1", "", "3.11 "])
def test_ci_recorder_records_nothing_for_an_unexpected_python(tmp_path: Path, python: str) -> None:
    rc, lines = _recorder(tmp_path, "rec", python, "success", "success", "success")
    assert rc != 0 and lines == []


@_NEEDS_BASH
@pytest.mark.parametrize(
    "name,output,rc,accepted",
    [
        ("clean", f"{OK_SUMMARY}\n", 0, True),
        ("listed-known-failure-exit-1", None, 1, True),  # the existing gate accepts it: receipt must stay success
        ("listed-known-failure-exit-2", None, 2, False),
        ("unlisted-failure", _failed("tests/test_new.py::test_x") + "1 failed, 1787 passed in 1.0s\n", 1, False),
        ("collection-error", "ERROR collecting tests/a.py\n1 error in 0.1s\n", 2, False),
        ("internalerror", "INTERNALERROR> boom\n", 3, False),
        ("nothing-collected", "no tests ran in 0.01s\n", 5, False),
        ("killed", "....\n", 137, False),
        ("no-pytest", "bash: pytest: command not found\n", 127, False),
        ("segfault-clean-output", f"{OK_SUMMARY}\n", 139, False),
    ],
)
def test_ci_receipt_agrees_with_the_existing_gate_on_the_real_steps(
    tmp_path: Path, name: str, output: str | None, rc: int, accepted: bool
) -> None:
    if output is None:  # a real entry of the committed known-failure list (not hard-coded, not modified)
        entry = sorted(gate.parse_allowlist(ALLOWLIST_FILE.read_bytes().decode("utf-8")))[0]
        output = _failed(entry) + "1 failed, 1787 passed in 1.0s\n"
    (tmp_path / "steps").mkdir()
    rc1, rc2 = _run_real_steps(tmp_path / "steps", output, rc)
    assert (rc1 == 0 and rc2 == 0) is accepted  # the existing gate's own verdict, unchanged
    # GitHub semantics for the recorder inputs: the gate is skipped when the suite step failed
    suite = "success" if rc1 == 0 else "failure"
    gate_outcome = "skipped" if rc1 != 0 else ("success" if rc2 == 0 else "failure")
    job_status = "success" if rc1 == 0 and rc2 == 0 else "failure"
    for python in PYTHONS:
        code, lines = _recorder(tmp_path, f"rec{python}", python, job_status, suite, gate_outcome)
        assert code == 0 and lines == [f"{RECEIPTS[python]}={'success' if accepted else 'failure'}"]


# ------------------------------------------------------------------ aggregate-gate behaviour

AGGREGATE_CASES = [
    ("success", "success", "success", True),
    ("failure", "success", "success", False),
    ("cancelled", "success", "success", False),
    ("success", "failure", "success", False),
    ("success", "success", "failure", False),
    ("success", "", "success", False),
    ("success", "success", "", False),
    ("success", "cancelled", "success", False),
    ("success", "skipped", "success", False),
    ("success", "unexpected", "success", False),
    ("success", "", "", False),  # a green matrix summary with no receipts at all
    ("success", "success", "cancelled", False),
    ("skipped", "success", "success", False),
    ("", "success", "success", False),
    ("success", "Success", "success", False),
    ("success", "success", "success ", False),
]


@_NEEDS_BASH
@pytest.mark.parametrize("matrix,r311,r312,passes", AGGREGATE_CASES)
def test_ci_aggregate_passes_only_when_matrix_and_both_receipts_are_exactly_success(
    tmp_path: Path, matrix: str, r311: str, r312: str, passes: bool
) -> None:
    assert _aggregate_passes(tmp_path, "agg", matrix, r311, r312) is passes


@_NEEDS_BASH
def test_ci_two_leg_model_requires_both_independent_receipts_in_any_order(tmp_path: Path) -> None:
    """Model (not GitHub): job outputs of all legs are combined; empty values never overwrite a populated one."""

    def leg(python: str, suite: str, gate_outcome: str, job_status: str) -> dict[str, str]:
        _, lines = _recorder(tmp_path, f"leg{python}{suite}{gate_outcome}{job_status}", python, job_status, suite, gate_outcome)
        return dict(ln.split("=", 1) for ln in lines)

    def combine(*legs: dict[str, str]) -> dict[str, str]:
        merged: dict[str, str] = {}
        for out in legs:
            merged.update({k: v for k, v in out.items() if v})
        return merged

    ok311, ok312 = leg("3.11", "success", "success", "success"), leg("3.12", "success", "success", "success")
    bad311 = leg("3.11", "success", "failure", "failure")
    for i, legs in enumerate(((ok311, ok312), (ok312, ok311))):  # execution order is not guaranteed
        merged = combine(*legs)
        assert _aggregate_passes(tmp_path, f"m1-{i}", "success", merged.get("python_311_result", ""), merged.get("python_312_result", ""))
    merged = combine(bad311, ok312)  # failed 3.11 leg: matrix result is failure, receipt is non-success
    assert not _aggregate_passes(tmp_path, "m2", "failure", merged.get("python_311_result", ""), merged.get("python_312_result", ""))
    # reported GitHub anomaly: matrix result "success" although the 3.11 leg never ran (no receipt at all)
    merged = combine(ok312)
    assert not _aggregate_passes(tmp_path, "m3", "success", merged.get("python_311_result", ""), merged.get("python_312_result", ""))
