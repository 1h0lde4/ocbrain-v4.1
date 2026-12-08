#!/usr/bin/env python3
"""R02 to R06 preliminary checks of the Q4-b HTTP-layer review against a head revision of main.

Read-only: runs git (rev-parse, show, diff, grep, merge-base, log) and reads the recorded CI-log
archives from the working tree. Executes no repository code, no test and no probe; no network access.

Usage: python3 r02_r06_checks.py <repo> [<head-ref>]
  <repo>      a clone that contains the base commit, the prior checkpoint, <head-ref>, the commits
              4a4783c and f13bfde, and the recorded Batch 3 log archives in its working tree
  <head-ref>  default: origin/main

Exit 0 only if every check passes AND the number of checks equals EXPECTED (a script that checks
nothing must not pass). These checks describe what is present at the located code, files and
documents. They are not a disposition of any finding (no behaviour was executed).
"""
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

BASE = "2491ae469edd6ef1267a14604c4f8f40d698f7ea"  # review base (handoff section 7)
PRIOR = "9e50e37"                                   # main at handoff version 1.7
RUN_COMMITS = ["4a4783c", "f13bfde"]                # commits of the two recorded CI runs
EXPECTED = 23

ALLOWLIST = "docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt"
R02_SCRIPT = ("docs/reviews/q4b-independent-review/artifacts/"
              "ME_R01_R02_HTTP_LAYER_PRELIMINARY_2026-12-04/analysis/analyze_r02.py")
LOG_DIR = ("docs/reviews/q4b-independent-review/artifacts/"
           "ME_RECOVERY_BATCH_3_LOGS_INTAKE_2026-11-20/received/")
LOGS = {"I006 (run 40781867485, 4a4783c)": LOG_DIR + "I006__workflow-logs_1.zip",
        "I007 (run 39226693573, f13bfde)": LOG_DIR + "I007__workflow-logs-39226693573.zip"}
HTTP_PATHS = ["interface/api.py", "interface/auth.py", "core/orchestrator.py",
              "core/workflow", "core/workers"]

if len(sys.argv) < 2:
    sys.exit("usage: r02_r06_checks.py <repo> [<head-ref>]")
REPO = sys.argv[1]
HEAD_REF = sys.argv[2] if len(sys.argv) > 2 else "origin/main"


def git(*args):
    r = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def show(rev, path):
    rc, out = git("show", f"{rev}:{path}")
    return out if rc == 0 else None


results = []


def check(cid, name, ok, observed):
    results.append(bool(ok))
    print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} | {name} | {observed}")


rc, head = git("rev-parse", f"{HEAD_REF}^{{commit}}")
head = head.strip()
if rc != 0 or not head:
    sys.exit(f"cannot resolve head ref {HEAD_REF}")
rc, base_res = git("rev-parse", f"{BASE}^{{commit}}")
print(f"base  {base_res.strip()}\nhead  {head}  (ref {HEAD_REF})\nprior {git('rev-parse', PRIOR)[1].strip()}\n")

# ---------------------------------------------------------------- R02
check("C01", "base commit resolves to the recorded SHA", rc == 0 and base_res.strip() == BASE, base_res.strip())
rc, _ = git("merge-base", "--is-ancestor", PRIOR, head)
check("C02", "prior checkpoint (9e50e37) is an ancestor of head", rc == 0, f"exit {rc}")

p = subprocess.run([sys.executable, str(Path(REPO) / R02_SCRIPT), REPO, BASE, head],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print("--- R02 locator output (analyze_r02.py, unchanged from the 2026-12-04 package) ---")
print(p.stdout.rstrip())
if p.stderr.strip():
    print(p.stderr.rstrip())
print("--- end R02 locator output ---")
check("C03", "R02 locator exits 0 (code located for every finding)", p.returncode == 0, f"exit {p.returncode}")
rows = [l for l in p.stdout.splitlines() if l.startswith("RV-")]
unchanged = [l for l in rows if "| UNCHANGED" in l]
affected = [l for l in rows if "POSSIBLY AFFECTED" in l or "NOT LOCATED" in l]
check("C04", "R02: 8 located rows, all UNCHANGED, none possibly affected or not located",
      len(rows) == 8 and len(unchanged) == 8 and not affected,
      f"rows={len(rows)} unchanged={len(unchanged)} affected_or_missing={len(affected)}")

rc, _ = git("diff", "--quiet", PRIOR, head, "--", *HTTP_PATHS)
check("C05", "no change since the prior checkpoint in interface/api.py, interface/auth.py, "
      "core/orchestrator.py, core/workflow, core/workers", rc == 0, f"git diff --quiet exit {rc}")
rc, names = git("diff", "--name-only", PRIOR, head)
nondoc = sorted(n for n in names.splitlines() if not n.startswith("docs/") and not n.endswith(".md"))
want = ["core/runtime/execution_runtime.py", "tests/test_execution_runtime_cancellation_cleanup.py"]
check("C06", "non-document files changed since the prior checkpoint are exactly the PR #128 pair",
      nondoc == want, ", ".join(nondoc) or "(none)")

# ---------------------------------------------------------------- R03
ci_base, ci_head = show(BASE, ".github/workflows/ci.yml"), show(head, ".github/workflows/ci.yml")
ok = bool(ci_base and ci_head) and all("pytest tests/ -q --tb=short" in t for t in (ci_base, ci_head))
check("C07", "pytest invocation 'pytest tests/ -q --tb=short' present at base and head", ok, "")
flag = f"--allowlist {ALLOWLIST}"
check("C08", "gate allowlist flag unchanged at base and head",
      bool(ci_base and ci_head) and flag in ci_base and flag in ci_head, flag)
counts = {}
for rev in RUN_COMMITS + [BASE, head]:
    t = show(rev, ALLOWLIST)
    counts[rev[:7]] = None if t is None else sum(1 for l in t.splitlines() if l.strip() and not l.lstrip().startswith("#"))
check("C09", "known-failure allowlist has 34 entries at both run commits, the base and head",
      all(v == 34 for v in counts.values()) and len(counts) == 4, str(counts))
check("C10", "head runs a Python 3.11 and 3.12 matrix; base runs 3.12 only",
      bool(ci_head and ci_base) and "python-version: ['3.11', '3.12']" in ci_head
      and "python-version: ['3.11', '3.12']" not in ci_base, "")
check("C11", "artifact name: 'pytest-output' at base, 'pytest-output-<matrix version>' at head",
      bool(ci_head and ci_base) and re.search(r"name: pytest-output\s*$", ci_base, re.M) is not None
      and "pytest-output-${{ matrix.python-version }}" in ci_head, "")

ts = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z\s?")  # CI log lines carry this timestamp prefix
log_ok, log_obs = True, []
for label, rel in LOGS.items():
    path = Path(REPO) / rel
    try:
        z = zipfile.ZipFile(io.BytesIO(path.read_bytes()))
    except Exception as e:
        log_ok = False
        log_obs.append(f"{label}: cannot open ({e})")
        continue
    members = [n for n in z.namelist() if not n.endswith("/")]
    lines = []
    for n in members:
        lines += [ts.sub("", l) for l in z.read(n).decode("utf-8", "replace").splitlines()]
    bad = [l for l in lines if l.startswith(("FAILED ", "ERROR ")) or "INTERNALERROR" in l]
    summ = [l for l in lines if l.startswith("pytest summary:")]
    idx = [i for i, l in enumerate(lines) if l.startswith("Known environmental failures still failing")]
    gate_next = bool(idx) and lines[idx[0] + 1].startswith("Test gate passed")
    # 'xfailed' is an expected-failure count, not a failure: match a real "<n> failed" / "<n> error(s)" count.
    s_ok = (len(summ) == 1 and re.search(r"\b\d+ passed\b", summ[0]) is not None
            and re.search(r"\b\d+ (failed|errors?)\b", summ[0]) is None)
    this_ok = len(members) == 4 and not bad and s_ok and len(idx) == 1 and gate_next
    log_ok &= this_ok
    log_obs.append(f"{label}: members={len(members)} fail/error lines={len(bad)} "
                   f"summary={summ[0].split(':', 1)[1].strip() if summ else None!r} gate-after-header={gate_next}")
check("C12", "both recorded CI logs: 4 members, no FAILED/ERROR/INTERNALERROR line (timestamps stripped), "
      "summary without failed/error, empty known-failure list followed by 'Test gate passed'",
      log_ok, " || ".join(log_obs))

# ---------------------------------------------------------------- R04
rc, _ = git("cat-file", "-e", f"{BASE}:interface/auth.py")
auth, api = show(head, "interface/auth.py"), show(head, "interface/api.py")
check("C13", "interface/auth.py absent at base, present at head", rc != 0 and auth is not None, f"base exit {rc}")
a = auth or ""
check("C14", "public allowlist is GET/HEAD on '/' and '/static/' only",
      'PUBLIC_METHODS = frozenset({"GET", "HEAD"})' in a and 'PUBLIC_EXACT_PATHS = frozenset({"/"})' in a
      and 'PUBLIC_PATH_PREFIXES = ("/static/",)' in a, "")
check("C15", "middleware rejects with 400 (host), 401 (token) and 503 (misconfigured)",
      all(f"_reject(scope, send, {c}," in a for c in (400, 401, 503)), "")
i_csrf = (api or "").find("app.add_middleware(CSRFHeaderMiddleware)")
i_auth = (api or "").find("api_auth.ApiAuthMiddleware")
check("C16", "ApiAuthMiddleware is added after the CSRF middleware (outermost layer)",
      i_csrf != -1 and i_auth != -1 and i_auth > i_csrf, f"csrf@{i_csrf} auth@{i_auth}")
check("C17", "module states that authentication is not authorisation",
      "Authentication is not authorisation" in a, "")

# ---------------------------------------------------------------- R05
rc, d = git("diff", "-U0", BASE, head, "--", "core/privacy.py")
add = [l for l in d.splitlines() if l.startswith("+") and not l.startswith("+++")]
dele = [l for l in d.splitlines() if l.startswith("-") and not l.startswith("---")]
hunks = len(re.findall(r"^@@", d, re.M))
check("C18", "core/privacy.py: 2 hunks, +6/-1 lines, adds a module_child() call",
      hunks == 2 and len(add) == 6 and len(dele) == 1 and any("module_child(" in l for l in add),
      f"hunks={hunks} +{len(add)} -{len(dele)}")

# ---------------------------------------------------------------- R06
ki = show(head, "KNOWN_ISSUES.md") or ""
check("C19", "KNOWN_ISSUES.md records FZ-D1 option (a) and FZ-D2 option (i) as ACCEPTED",
      "FZ-D1 — ACCEPTED, option (a)" in ki and "FZ-D2 — ACCEPTED, option (i)" in ki, "")
fz01 = [l for l in ki.splitlines() if l.startswith("| FZ-01 |")]
check("C20", "FZ-01 row says 'OPEN — implementation not started'",
      len(fz01) == 1 and "OPEN — implementation not started" in fz01[0], f"rows={len(fz01)}")
check("C21", "KNOWN_ISSUES.md (Dec 4 update) says stages C-a to C-d are not started",
      "stages C-a to C-d are not started" in ki, "")
rc, g = git("grep", "-n", "-I", "-E", r"#128|cancellation_cleanup", head, "--", "*.md", ":!docs/reviews")
check("C22", "no markdown document outside docs/reviews mentions PR #128 or its test file",
      rc == 1 and not g.strip(), f"git grep exit {rc}, matches={len(g.splitlines())}")
rc, lg = git("log", "--format=%h %s", f"{PRIOR}..{head}")
pr128 = [l for l in lg.splitlines() if "(#128)" in l]
check("C23", "exactly one commit since the prior checkpoint carries '(#128)' (C-a)",
      len(pr128) == 1 and "ExecutionRuntime.invoke" in pr128[0], pr128[0] if pr128 else "(none)")

passed = sum(results)
total = len(results)
print(f"\n{passed} of {total} checks passed (expected {EXPECTED} checks)")
sys.exit(0 if passed == total == EXPECTED else 1)
