# R02 to R06 against main `5642362`: preliminary, read-only (2026-12-08)

**Status: PRELIMINARY. This is not a disposition of any finding, not an acceptance, and not a pass.**
Review disposition stays **OPEN, NO PASS**. Nothing was executed except `git` queries and a read of
recorded CI-log archives: no repository code, no test, no probe, no network access beyond fetching
the repository. Evidence class: DERIVED (produced by the reviewing session; not independent).

- Base: `2491ae469edd6ef1267a14604c4f8f40d698f7ea` (review base)
- Prior checkpoint: `9e50e37fbdacaaab63988b87a07a1e74ab319ad4` (main at handoff v1.7)
- Head: `5642362e12d236c681158cc47d7e3a87a614e784` (main, 2026-12-06; PR #128)
- Reproduce, in a clone that has `origin/main`, the base, `4a4783c` and `f13bfde`:
  `python3 analysis/r02_r06_checks.py <repo> origin/main` (exit 0 only if 23 of 23 checks pass)
- Recorded output: `recorded/R02_R06_OUTPUT.txt` (exit 0, 23 of 23)
- False-green checks: `recorded/FALSE_GREEN_CHECK_head_is_base.txt` (script pointed at the base as head: exit 1, 7 of 23);
  `recorded/FALSE_GREEN_CHECK_c12_pattern.txt` (the C12 summary pattern flags a real failure/error count, not `xfailed`)

## Results by matrix row

| Row | Observation | Class |
|---|---|---|
| R02 | The code behind all five HTTP-layer findings (RV-C1, RV-D3, RV-D4, RV-D5, RV-E1/FZ-01) is unchanged between the base and head (8 located rows, all UNCHANGED; `interface/api.py` and `core/orchestrator.py` changed only elsewhere). No change since `9e50e37` in `interface/api.py`, `interface/auth.py`, `core/orchestrator.py`, `core/workflow`, `core/workers`. The locator is a heuristic (git grep patterns plus a 6-line pad). | FACT (located code); not a disposition |
| R03 | Action pins moved (checkout v4 to v7.0.1, setup-python v5 to v7.1.0, upload-artifact v4 to v7.0.2). The pytest command, the triggers, the gate script and the allowlist path are unchanged. Since PR #122 CI runs Python 3.11 and 3.12 legs with separate completion receipts and an aggregate `tests` job; the artifact is now `pytest-output-<version>` (it was `pytest-output`). The known-failure allowlist has 34 entries at both run commits, the base and head. Both recorded run logs (I006, I007) show Python 3.12.15 only, an empty known-failure list under the gate header, no failed/error count in the pytest summary and `Test gate passed`. | FACT |
| R03 | The earlier CI evidence reads as before: the full suite passed on Python 3.12 only, with nothing tolerated. No Python 3.11 evidence exists for those two commits. The handoff's "empty known-failure list" means nothing was tolerated in those runs, not that the allowlist is empty. | INFER |
| R04 | `interface/auth.py` is absent at the base and present at head. It is a pure ASGI middleware added after the CSRF middleware, so it is the outermost layer. Public: GET/HEAD on `/` and `/static/`. Otherwise a bearer token and a local `Host` header are required (400 bad host, 401 missing or invalid token, 503 misconfigured); `OCBRAIN_API_AUTH=disabled` opts out. The module states that authentication is not authorisation. | FACT |
| R04 | Effect on the findings: narrower reachability only (a token, or auth explicitly disabled, is now a precondition for reproducing any of them). No handler logic changed. PR #112 (draft) is kept out of the evidence. | INFER |
| R05 | `core/privacy.py`: 2 hunks, +6/-1 lines, routing `wipe_module_data()` through `module_child()` (containment of a delete path). No effect on HTTP behaviour, logging or evidence visibility for these findings was identified; the callers of the `privacy` singleton were listed (`core/context.py`, `core/model_router.py`, `learning/crawler.py`, `modules/base.py`) but not traced. | FACT (diff); INFER (no effect) |
| R06 | `KNOWN_ISSUES.md` on head still records FZ-D1 option (a) and FZ-D2 option (i) as ACCEPTED, and FZ-01 as "OPEN — implementation not started", consistent with the unchanged orchestrator code. | FACT |

## New since handoff v1.7: PR #128 (C-a), a documentation discrepancy

- Main moved from `9e50e37` to `5642362` (four commits: three documentation, one code). The code commit is PR #128,
  "C-a", which changes `core/runtime/execution_runtime.py` and adds `tests/test_execution_runtime_cancellation_cleanup.py`
  (10 tests per the commit message). `ExecutionRuntime.invoke()` now clears WorkingMemory in a `finally` before the awaited
  `execution.completed` event, and a `CancelledError` escaping `execute()` publishes no completion event and propagates.
  The commit message says `Worker.execute()` still turns cancellation into a failed result (issue #105, stage C-c), so
  nothing triggers on today's paths. It touches no file of the HTTP-layer findings. It is in the cancellation area of the
  review (section 20, issue #105); this review does not duplicate #105 work and takes no position on it.
- Discrepancy (R06): the Dec 4 update in `KNOWN_ISSUES.md` says issue #105 is open and "stages C-a to C-d are not started".
  PR #128 (Dec 6) implements C-a. No markdown document outside `docs/reviews` mentions PR #128 (checks C21, C22). The
  statement was true when written; it is now behind the code on `main`.
- The commit message states CI was green on 3.11 and 3.12 (run 47678196606). Asserted; not checked.

## Corrections and limitations

1. The first run of `r02_r06_checks.py` failed check C12 because of a bug in the script (a substring test for `failed` also
   matched `xfailed`). All observed values in that row were correct. The script was fixed (a regex for `<n> failed` or
   `<n> error(s)`); the recorded output is from the fixed version.
2. In the chat, before this package, the reviewing session said "across the eight log files there are no FAILED or ERROR
   lines". That grep matched at line starts, and CI log lines carry a timestamp prefix, so it could not have matched. The
   recorded check C12 strips the prefix and gives 0 for both archives (4 members each). The conclusion is unchanged, but
   the in-chat evidence for it was weaker than stated; the real support is the pytest summary line (no failed or error
   count) and the gate line.
3. Not read in detail: `interface/auth.py` beyond its header, key symbols and the middleware dispatch; the G4 closure record
   (it appears to concern the SQLite/FTS memory backend); the callers of the `privacy` singleton.
4. Provenance of the CI-log archives is as recorded in Batch 3 (owner-delivered; no platform digest exists for log archives).
5. R07 and R08 (behaviour evidence and per-finding dispositions) need AZ2, which is not authorized. Nothing here classifies a
   finding as resolved, regressed or still reproducible.

## Files

- `analysis/r02_r06_checks.py`: the read-only script (it reuses `ME_R01_R02_HTTP_LAYER_PRELIMINARY_2026-12-04/analysis/analyze_r02.py` unchanged)
- `recorded/R02_R06_OUTPUT.txt`, `recorded/FALSE_GREEN_CHECK_head_is_base.txt`, `recorded/FALSE_GREEN_CHECK_c12_pattern.txt`
- `SHA256SUMS.txt` (everything above except itself)
