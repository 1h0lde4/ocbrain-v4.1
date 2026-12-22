# DEBT-046 closure assessment (2026-12-19)

**Decision: DEBT-046 stays OPEN (fixed and merged, not closed).** Decided by Claude under the owner's delegation ("decide on the closure/resolution", "You do all the reviews"); the owner may overrule either way.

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
