# DEBT-046 closure assessment (2026-12-19)

**Decision (updated 2026-12-20, see the last section): DEBT-046 is CLOSED.** The text below up to that section is the earlier assessment, kept as history: *DEBT-046 stays OPEN (fixed and merged, not closed).* Decided by Claude under the owner's delegation ("decide on the closure/resolution", "You do all the reviews"); the owner may overrule either way.

## Evidence for the fix (KNOWN_ISSUES s16.5)
| Condition | State | Evidence |
|---|---|---|
| Implementation path fixed | MET | PR #153 merged: `main` `ba4080329dfd49d9b0b92ca22384d86e30ba0e63` (typed `PlannerResult`, `PlannerContractViolation` guard, total structural precheck) |
| Regression/validation exists | MET | A1-A8 tests; mutation map executed, every mutation killed by its named test (`DEBT046_IMPLEMENTATION_EVIDENCE.md`) |
| Validation actually run | MET | CI green on PR head `9586d0f` (10/10); 436 focused tests pass on `ba40803` (A6 revalidation, criteria file) |
| Residual scope documented | MET | A12 (evidence file); the K4.2 s13 text correction is tracked in the accepted D8 record, outside this change |
| Code, tests, docs consistent | MET | ADR-KERNEL-07 s10.5 and the evidence file updated in #153 |
| **Result supports closure on the merged base** | **NOT YET** | see below |

## Why it is not closed
1. **Unexplained CI failure on the merge commit.** `tests (3.12)` failed at "Gate on pytest exit code, errors and unlisted failures" on `ba40803` (run 50572481720, attempt 1); the same tree had passed `tests (3.12)` on the PR head. Re-running only the failed jobs (attempt 2) passed. So the failure is non-deterministic, but **the failing test was not identified**: the job log and artifact are served from a host the reviewing sandbox cannot reach. Nothing here shows the failure is related to DEBT-046 and nothing shows it is not. It is not relabelled as environmental (s16.4). It was the first failure on `main` push CI in the 15 most recent runs. **Needed:** the failing node ID(s) from attempt 1's log (visible in the GitHub run UI); closure requires that they are identified and shown unrelated, or fixed.
2. **No independent review.** The only reviews are owner-designated self-reviews (records on PRs #120, #153), with their limits stated there. A human or genuinely independent review of `9586d0f`/`ba40803` has not happened. The owner delegated it; this is recorded, not hidden.
3. **A6 stays PROVISIONAL** until both items above are resolved.

## Reopen / close conditions
Close when: (a) the attempt-1 failure is identified and shown unrelated or fixed, and (b) the owner accepts the delegated review as sufficient or a reviewer signs the exact head. Reopen if either finds a defect in #153.

## Update 2026-12-20: owner accepts the delegated reviews
The owner wrote: "I accept the delegated reviews". Item 2 ("No independent review") is therefore **no longer a closure blocker**: the designated self-reviews (PRs #120, #153, #121) are accepted as sufficient by the owner's decision. They remain self-reviews; no independent review took place. Condition (b) under "Reopen / close conditions" is MET.

**Sole remaining blocker: item 1**, the unidentified non-deterministic `tests (3.12)` failure on `ba40803` (run 50572481720, attempt 1). Further local evidence on `6ffe057`, which does not identify it: two clean full runs (3582 passed) and one chunked full run under CPU contention (3578 passed, 5 skipped, 0 failed; chunking changes test order, so an order-dependent failure is not excluded). DEBT-046 stays **OPEN**, and A6 stays PROVISIONAL, until the failure is identified and shown unrelated or fixed, or the owner explicitly waives it.

## Update 2026-12-20: CI failure identified; DEBT-046 CLOSED
The owner supplied the gate output of the failed run: `tests/test_module_paths_direct_child.py::test_stat_probe_runs_only_on_the_validated_path`.

**Unrelated to DEBT-046.** The DEBT-046 changes (`7a54763..`) touch neither that test, `core/module_paths.py` nor `core/config.py`. The test patches `module_paths.os.stat`, which is the global `os.stat`, so any thread's call is recorded. `Config` starts daemon `_watch` threads that `stat` the config files; four are alive when this test runs, both on current `main` and on pre-DEBT-046 `7a54763` (recorded during full-suite runs). One concurrent `stat` caller reproduces the assertion failure; alone the test passed 30/30. **Limit:** only the test name of the CI failure was supplied, not its assertion diff, so that this mechanism fired in that run is a strong inference, not an observation.

**Fixed** in the same PR as this record: the spy records only the test thread's calls. It passes with a stray `stat` thread and still fails if the code probes before validating. The leaked watcher threads themselves are unchanged (separate, pre-existing hygiene item; not registered as a debt here).

**Closure (s16.5):** the implementation is merged; regression tests exist and ran; residual scope is A12; the delegated self-reviews were accepted by the owner (no independent review took place); the only remaining blocker is now identified, shown unrelated and fixed. **A6 is no longer PROVISIONAL** (D8 accepted; revalidated on `ba40803`, 436 tests). Reopen if a defect is found in the #153 change or if the same test fails again with a different cause.
