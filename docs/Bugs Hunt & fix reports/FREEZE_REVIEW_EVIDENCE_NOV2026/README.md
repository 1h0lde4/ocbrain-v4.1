# Evidence for the Freeze Remediation Register (Nov 2026)

Read-only evidence supporting `FREEZE_REMEDIATION_REGISTER_NOV2026.md`. Baseline: `main` @ `fbe1ebdef553b52abf270a819d976d2e078feeef`. Environment: Python 3.12.3, `chromadb==0.5.3`, numpy 1.26.4, scipy 1.13.1; `sentence-transformers` not installed.

## DEBT-012 files

- `debt012_config_content_diff.patch` — `git diff --ignore-cr-at-eol -- config` after a full `pytest tests -q` run from a clean tree (6 insertions, 35 deletions; CRLF noise excluded). Three independent full-suite runs produced the same content changes (runs 2 and 3 compared byte-for-byte with `cmp`; run 1 was inspected earlier in the review session).
- `debt012_config_writers.tsv` — writes to tracked `config/` and `data/` files observed by a throw-away pytest plugin that wrapped `builtins.open`, `io.open`, `os.replace` and `os.rename` and recorded the running test node ID. Limits: it sees Python-level writes only; SQLite C-level writes are not captured; one row has no test attribution (`<between tests>`, a `config/settings.toml` write outside any test body — setup/teardown, a fixture or collection-time code; not further attributed).
- `data/context.sqlite` SHA-256 before: `858b5af1dec53ff0f4811db8c0e91d9ba407f0e727ec63e02084b1e3c95a76f0`; after `import interface.api` alone and after the full suite (identical): `a59c39a22e84bc225e47a2e375b1c1226f2fe4a963a17897ab3e2d57447c3860`. Call site of the import-time open: `core/context.py:320` (`context_memory = ContextMemory()`), opening the database at `core/context.py:34`, reached via `core/orchestrator.py:13` (`from .context import ContextMemory`) from `interface/api.py:24`.

## Sandbox files

- `sandbox_namespace_tests_run.txt` — per-test outcomes of `tests/core/sandbox/test_namespace_backend.py` (14 tests) under the system interpreter: 14 passed; header records the earlier venv-interpreter run (8 failed, `execvp` `FileNotFoundError`). Single environment; says nothing about what CI executes (see register EVG-01).

- `sandbox_namespace_tests_cc446f8.txt` — the same file at the exact CI commit `cc446f8` with host configuration (kernel, cgroup filesystem type, `memory` directory writable, `unshare` exit code): 14 passed, 0 skipped. Author-run, single environment, system interpreter. The CI result for this commit (14 skipped) was reported to the review and is not stored here as a retrieved artifact.

- `issue105_probe_cc446f8.txt` — output of the repo's own #105 probe (script on `origin/follow-up/fz02-b2d-latent-token-cancellation-oct2026`, `docs/handoffs/fz02_gate_probe.py`) run against `main` @ `cc446f8`: retry-after-cancel reproduced (node ran twice, `execute()` returned after cancellation) and the 0.3 s graph budget not enforced until the router's 2.0 s deadline. Author-run, single environment, faked provider stream.
- `dependabot_open_alerts_2026-11-25.tsv` — the seven open Dependabot alerts as read from the GitHub API on 2026-11-25 (manifest, range, patched version, CVE, creation date).

## Manifest and scripts (Revision 2)

- `EVIDENCE_MANIFEST.tsv` — one row per evidence item (`EV-01` …): file, SHA-256, repository SHA, command, environment, executor, recorded-at time, result, limitations. `EV-10` is the **reported** CI run (not retrieved). Recorded-at times are file times; original run times were not captured at execution. `debt012_config_content_diff.patch` is stored LF-normalized so its committed bytes match its hash.
- `scripts/r1_gate_probe.py`, `scripts/api_auth_probe.py`, `scripts/debt012b_import_attribution.py` — reproduction scripts and their outputs (`r1_gate_probe_output.txt`, `api_auth_probe_output.txt`, `debt012b_import_attribution_output.txt`). `fullsuite_runs_fbe1ebd.txt` holds the full-suite summaries.
- Not stored: the write-spy pytest plugin behind `debt012_config_writers.tsv`, the upstream #105 probe script (branch `origin/follow-up/fz02-b2d-latent-token-cancellation-oct2026`, `docs/handoffs/fz02_gate_probe.py`), and the raw full-suite logs.

## Revision 3 additions

- **Re-reproduction at `main` @ `cc446f8`** (throw-away worktrees): `r1_gate_probe_cc446f8_output.txt`, `api_auth_probe_cc446f8_output.txt`, `fz01_query_success_probe_cc446f8_output.txt`, `fz05a_registry_growth_probe_cc446f8_output.txt`, `debt012b_import_attribution_cc446f8_output.txt`, `fullsuite_cc446f8.txt`, `debt012_config_content_diff_cc446f8.patch` (new scripts: `scripts/fz01_query_success_probe.py`, `scripts/fz05a_registry_growth_probe.py`). The FZ-01 probe mocks the orchestrator, so it shows the API layer's contract, not a real workflow failure.
- `hosted_run_43644902316_pytest_output.txt` — hosted-runner `-rs` output extracted from the artifact zip stored on `origin/tmp/b03-ci-remediation-handoff-20261112` (path `handoff-evidence/b03-ci-remediation-20261106-hosted-run2/artifacts/run-43644902316-pytest-output.zip`). The zip's SHA-256 (`4c84c860e956…`) matches the branch's own `SHA256SUMS` and `GITHUB_DIGESTS.sha256`. It is **not main** (branch `integration/b03-ci-remediation-20261106`, head `a1aaffc3`; run date not stated in the stored documentation; artifacts supplied 2026-11-17): all 14 namespace tests skipped.
- `branch_candidates_2026-11-28.tsv` — the 12 branches examined (diffstat, ADR header, commit subjects or stored artifacts); **none reviewed for correctness**; 139 remote branches existed.

## Addendum A (unreviewed freeze branch)

- `freezebranch_probes_e872e09_output.txt`, `freezebranch_fullsuite_e872e09.txt`, `issue105_probe_freezebranch_e872e09_output.txt` (script: `scripts/fz01_query_success_probe_freezebranch.py`) — the same probes and the full suite run against `origin/fix/freeze-stream-retention-identity` @ `e872e097` in throw-away worktrees. **Candidate observations only** (author-run, provisional; the branch is unreviewed, based on `2ebf76a`, and not a verification of any row).

- `def12_concurrent_resume_probe_cc446f8_output.txt` (script: `scripts/def12_concurrent_resume_probe.py`) — two concurrent `resume()` calls on one checkpointed instance at `main` @ `cc446f8`: the node ran twice, both calls succeeded. Single event loop, in-process; author-run, provisional.

- `def04_trace_identity_probe_cc446f8_output.txt` (script: `scripts/def04_trace_identity_probe.py`) — an in-flow capability request through `AdapterRuntime.invoke` does not carry the active trace id (`main` @ `cc446f8`). `def03_pin_tests_cc446f8_output.txt` — the repo's FZ-02 tests that pin the two outcome classes pass. Author-run, provisional.

- `debt043_tests_cc446f8_output.txt` — the repo's DEBT-043 tests at `cc446f8` (167 passed, 1 xfailed). Author-run, provisional. `hosted_run_…` run date: not stated in the stored documentation (see register E-26).

- `ctx_auth_001b_test_cc446f8_output.txt` — the repo's CTX-AUTH tests at `cc446f8` (32 passed); the parser-acceptance class passes. Author-run, provisional; does not establish what CTX-AUTH-001b still requires.

- `def06_event_growth_probe_cc446f8_output.txt` (script: `scripts/def06_event_growth_probe.py`) — 50 stubbed `Orchestrator.handle()` calls against the real SQLite event store: append-only, 2 rows per query, nothing removed; the audit's ~13.4 kB/request is **not** reproduced on this path. Author-run, provisional.

## Commands (clean clone, working tree reverted afterwards)

```
python -m pytest tests -q -p no:cacheprovider --maxfail=80
git status --short; git diff --ignore-cr-at-eol -- config
sha256sum data/context.sqlite     # before / after
```
