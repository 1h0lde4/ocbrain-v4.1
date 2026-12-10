# Session Handoff v2.1 — PR #114 MERGED: workflow instance single-flight claim (DEBT-028 / ADR-KERNEL-10)

No credential appears in this file. Labels: VERIFIED (checked against git/GitHub/code/tests this session), UNVERIFIED, PROPOSED, DEFERRED. This file is a transfer record, not an authority: verify against the live repository first (§18).

## 1. Handoff Metadata
- Version 2.1 (supersedes v1 of Dec 2, which described PR head `894610b`; v2 of Dec 10 was updated the same day after the owner's replies), 2026-12-10. Repo `1h0lde4/ocbrain-v4.1`.
- Workstream: DEBT-028 redo of closed PR #81 as PR #114. **PR #114 is MERGED** (merge commit `be7519a`, Dec 10, 2026, owner-authorized). DEBT-028 stays OPEN (D-4).
- Branches: `fix/debt-028-instance-single-flight-nov2026` (merged; retained, NOT deleted); this handoff lives on `handoff/pr-114-debt-028-dec2026`.
- Source session purpose: implement D-5, verify, merge, then record state.

## 2. Original starting prompt (owner's words, verbatim where they matter; carried from handoff v1)
- Nov 21: "**81 must be redone anew**" (PR #81 = old in-process lock for DEBT-028, closed unmerged by the owner Nov 20).
- Governing documents: `PROJECT_INSTRUCTIONS.md` (laws: governance, event sourcing, isolation, determinism; evidence discipline; handoff structure §18.4.8; no destructive git).

## 3. Subsequent owner instructions / decisions (verbatim; Dec 2 and earlier carried from v1, Dec 9-10 added below)
D-1 `process` default, `host` opt-in: **Accept**. D-2 reject immediately, never queue: **Accept**. D-3 60 s lease, 20 s renewal: **Conditional**. D-4 keep DEBT-028 OPEN until production `resume()` exists and is verified: **Accept**.
"There are two issues I would resolve before accepting the implementation. 1. Host lease loss is not a hard execution stop ... cancellation is cooperative ... needs an explicit solution: enforceable execution cancellation or an appropriate fencing mechanism. 2. Invalid instance IDs violate the runtime's failure contract ... This should return a controlled failed WorkflowResult, with an integration regression test."
"**NO MERGE AUTHORIZATION YET.** Before merge, require: 1. Resolution of the host-lease-loss overlap risk. 2. Correction of invalid-instance-ID failure handling. 3. End-to-end main.py startup verification. 4. A real cross-process host-scope test on Windows, not just Linux. 5. Fresh verification of the exact PR head and all required CI checks."
Second independent review (pasted Dec): D-3 means lease length; its condition = "provided lease loss is enforceable ... a holder which has lost ownership cannot subsequently publish a checkpoint or report successful workflow completion." Windows CI and R5 are NOT conditions of D-3. It also requires three checks in the corrective commit: **C1** fencing generations stay monotonic after expired claim rows are deleted and after restart; **C2** fencing verification and durable publication cannot race (a separate read followed by an independent write is not atomic fencing); **C3** both successful result returns AND `workflow.completed` success events are protected against stale holders.
Last instruction: "Push the finished work to the repo and then create a handoff file for the remaining work to be done in a fresh session."

Dec 9, 2026 (owner, after a pasted "deeper review"): asked by me "Do you ratify D-5 with the review's listed conditions, and do you authorize me to implement it and push to the PR #114 branch only?" -> owner: "**Yes**". Conditions of that review: one shared SQLite backend injected into EventStream and InstanceGuard; claim verification and protected insert in one transaction; expired claims cannot be renewed or verified live; fence rejection propagates as lost authority, never swallowed; checkpoints and authoritative completion/outcome events covered (both `execution.completed` producers, `workflow.completed`); the old standalone claims DB migration preserves the fencing epoch; C1 proves monotonicity through purge, restart and migration; the #128 cancellation integration is tested after rebase; D-3 text recorded.
Dec 10, 2026 (owner): "**1, confirmed. 2 Merge. 3, update**" = (1) the D-3 wording is confirmed; (2) merge PR #114; (3) update this handoff.
Dec 10, 2026 (owner, replying to my three questions): "**1- ok. 2- yes.**" = open the test-hardening fix as a PR and wait for every check on its head, merging only on the owner's word; record ADR-KERNEL-10's formal acceptance now. Item 3 was a communication instruction to the assistant; it is followed and not restated here.
Standing limit from the earlier PR #109 sequence (in the owner's project memory, not restated this session): no PR comments or description edits, no other merges, without separate explicit authorization. See §15 item 5.

## 4. Goal, scope, success
- Goal: a verified guard so two concurrent `execute()`/`resume()` calls on one `instance_id` cannot both run, at the actual deployment boundary; merged only on explicit owner authorization. **Achieved and merged.**
- Out of scope (unchanged): a production `resume()` caller; multi-host coordination; side-effect idempotency (DEBT-015 sub-item 7); DEBT-025; closing DEBT-028.

## 5. Requirement ledger
| ID | Requirement | Status |
|---|---|---|
| R1 | lease loss: enforced stop + atomic fencing | VERIFIED (CI green at PR head `7971199`; merged) |
| R2 | invalid ids -> controlled failed result | VERIFIED |
| R3 | end-to-end `main.py` startup | VERIFIED manually Dec 9 after the D-5 wiring (isolated copy, host scope, legacy epoch 7 migrated, `/health` 401/200, 3 real `/query`); not a CI test |
| R4 | real cross-process test on Windows | VERIFIED on PR heads `13f910c`, `2bcea7c`, `7971199`; **FAILED once on main's merge commit `be7519a`** (see §6, §15): a timing flake in a test I had not hardened |
| R5 | exact head + all required CI | VERIFIED at `7971199` (tests 3.11/3.12, receipt, both Windows jobs, drift, CodeQL x3) with main `5642362` already merged in; merged tree == tested tree |
| C1 / C2 / C3 | monotonic tokens / atomic fencing / protected outcome events | VERIFIED |
| D-3 | condition recorded | DONE; wording CONFIRMED by owner Dec 10 |
| D-5 | atomic fencing in the EventStream DB | RATIFIED Dec 9, IMPLEMENTED, MERGED |
| R6 | harden fixed-sleep tests (fix for the main flake) | **PR #134 OPEN** (branch `fix/guard-tests-wait-for-worker-start-dec2026`, head `f292542`, base `main` `be7519a`): all checks success incl. `workflow-claim-windows`; mergeable `clean`; **NOT merged, awaits the owner's word**. Backup copy kept as `handoff-pr114-guard-test-hardening.patch` in this branch |
| R8 | record ADR-KERNEL-10's formal acceptance | **PR #135 OPEN** (branch `docs/adr-kernel-10-owner-acceptance-dec2026`, head `9ecdae2`, docs only, 3 markdown files): required `tests` and `drift-and-ownership` success, all checks success except `Graphify` neutral; mergeable `clean`; **NOT merged, awaits the owner's word**. `CURRENT_STATE.md` untouched (it has no mention to update) |
| R7 | main CI after the merge | `tests`, `tests (3.11/3.12)`, `drift-and-ownership`, `token-acl-windows`, CodeQL x3 success; `workflow-claim-windows` FAILED once (flake, §6); re-run it on `main` after #134 merges |

## 6. Current verified state
- VERIFIED: `origin/main` = `be7519a` (parents `5642362`, `7971199`); merged tree `53e5737...` equals the tested head's tree. Required checks on `main` are `tests` and `drift-and-ownership`; `drift-and-ownership` passed on `be7519a`.
- VERIFIED: on `main` ADR-KERNEL-10 still reads PROPOSED; the owner accepted it on Dec 10 and PR #135 records that (IMPLEMENTED, not FINAL); it takes effect only when #135 merges.
- VERIFIED: PR #134 (head `f292542`) and PR #135 (head `9ecdae2`) are open, unmerged, mergeable `clean`, every check success (`Graphify` neutral on #135); `main` was still `be7519a` at last read. One green Windows run on #134 does not by itself prove the flake is gone (the original also passed on its PR head).
- **VERIFIED failure on main:** job `workflow-claim-windows` at `be7519a`: `TestLostClaimEnforcement::test_cancelling_the_caller_stops_the_run_and_releases_the_claim`, `assert [] == [('a', 1)]`. Same tree passed on the PR head. Cause (VERIFIED by experiment): the test slept a fixed 0.2 s then cancelled, assuming the worker was inside node a; with `ExecutionRuntime.invoke` delayed 0.5 s the old test fails identically and the hardened one passes. It is a test timing assumption, not a product defect. The Windows job is NOT a required check, so main is not blocked.
- VERIFIED: main's `tests (3.11)` and `tests (3.12)` at `be7519a` finished success. UNVERIFIED: that `workflow-claim-windows` is green on `main` (it is only green on #134's head).

## 7. Git / Repository checkpoint
- Remote: `https://github.com/1h0lde4/ocbrain-v4.1`. Base branch `main`, tip `be7519a`. PR #114 head `7971199` (docs-only commit over `2bcea7c`, the D-5 implementation; `12d8cf5` merged main `5642362`; `d40438a` expired-lease fix; `13f910c` Windows test determinism).
- This handoff: branch `handoff/pr-114-debt-028-dec2026` (based at `894610b`, only `handoff.md` differs from the work branch, plus the patch file added now). Remote push status and remote verification: see the final commit of this branch.
- Open PRs: #134 (tests, head `f292542`) and #135 (docs, head `9ecdae2`), both based on `main` `be7519a`. Whichever merges second must first have `main` merged in and its checks re-run (main requires an up-to-date branch).

## 8. Active files
`core/events/fencing.py` (new), `core/events/event_stream.py` (CRLF: fenced append, `supports_fencing`, `backend_key`, clock), `core/workflow/instance_guard.py` (`SqliteClaimStore.from_event_store`, `ClaimHandle.fence()`, `migrate_legacy_claim_epoch`), `core/workflow/runtime.py` (`_fence_for`, fenced checkpoint/outcome events, `_finalize_cancelled`, `_require_atomic_fencing`), `core/runtime/execution_runtime.py` (`fence=`), `core/runtime/progress.py` (`fence_provider`), `main.py` (CRLF), `config/settings.toml`, `tests/test_workflow_instance_guard.py` (112 tests), `tests/_fenced_writer_child.py`, ADR-KERNEL-10, ADR index, `KNOWN_ISSUES.md` DEBT-028 row, `handoff-pr114-guard-test-hardening.patch` (this branch).

## 9. Changes made (all merged unless stated)
Claims and the fencing epoch live in the EventStream's database; every protected write is one `BEGIN IMMEDIATE` + `INSERT ... SELECT ... WHERE EXISTS` transaction; refusals call `Fence.reject()` (marks the claim lost) before raising; fences are re-checked at write time; renew/verify refuse expired leases; heartbeats never renew after their deadline; pre-D-5 `workflow_claims.db` epoch migrated (`max`, never reset, retained as `*.migrated`, refused while a live legacy claim exists); native `CancelledError` finalizes the run (watchdog stopped, root `CANCELLED`). Protected: checkpoints, worker-level and root `execution.completed`/`failed`, `workflow.completed`, ProgressMonitor COMPLETED reports (two monitors). Deliberately unprotected: `worker.*`, started/progress/failed/recovery telemetry, `workflow.instance_claim_*`.

## 10. Decisions
D-1 `process` default, D-2 reject never queue, D-4 DEBT-028 stays OPEN: accepted. D-3: 60 s lease / 20 s renewal accepted only while expired claims cannot be revived, loss is detected and enforced, and a stale holder cannot commit authoritative state or report success (**confirmed Dec 10**). D-5 ratified Dec 9 with the conditions in §3. Merge convention in this repo: merge commit, head SHA pinned, main merged in first, CI green on the exact head, verify merged tree == tested tree. Reopen only on verified contradiction, new evidence, or owner request.

## 11. Investigation performed
Verified against code (not trusted from the pasted review): expired-lease renewal defect; swallowed exceptions in `_save_checkpoint`/`_emit_event`/`ExecutionRuntime.invoke`; the missing `try/finally` around `watchdog.stop()`; worker-level `execution.completed` had no instance id. Correction to the review: `execution.failed` is also emitted on the root path. Found by my own tests: a second per-node `ProgressMonitor` with no fence provider; fences checked only at creation. Windows flake root cause (§6). Not investigated: whether a cancellation landing in the short tail after `_execute_from` needs finalizing (documented as a residual in ADR §4.11).

## 12. Failed attempts / pitfalls (do not repeat)
All of v1's: `pkill -f <pattern>` kills the tool's own shell (it did again this session; use `ps -eo pid,args | grep '[x]yz'` + `kill PID`); `/bin/sh` is not bash; background processes do not survive between tool calls; the sandbox resets between turns; GitHub Actions logs are unreachable (use check-run annotations). New: **running the full suite rewrites tracked `config/settings.toml`, `config/models.toml`, `config/sources.toml` and `data/context.sqlite` (it clobbered my own `settings.toml` edit once): copy your intended edit aside, then `git checkout --` them after every run**; a mutant that changes the SQL parameter count "fails" for the wrong reason (keep mutants well-formed, e.g. `OR 1=1`); fixed `asyncio.sleep` before an assertion about worker state is a timing guess that loses on a slow runner: poll for the condition (`_wait_until`).

## 13. Verification evidence
- PR head `7971199`: all checks success (tests 3.11, 3.12, receipt, `workflow-claim-windows`, `token-acl-windows`, `drift-and-ownership`, CodeQL x3).
- Local at `2bcea7c`: 112 guard tests; full suite 3,166 passed / 8 failed, the 8 being `tests/core/sandbox/test_namespace_backend.py` (need Linux namespaces/root), identical on pristine `main` `5642362` (8 failed, 6 passed); 21 mutants each caught; real `main.py` boot (R3).
- `main` `be7519a` at last read: `drift-and-ownership`, `token-acl-windows`, CodeQL x3 success; `workflow-claim-windows` FAILURE (§6); `tests (3.11)`, `tests (3.12)` in progress (UNVERIFIED).
- Hardened tests: 112 pass locally; under a 0.5 s worker-start delay the old cancel-the-caller and concurrent-resumes tests fail, the 5 hardened runtime tests pass.

## 14. Environment / tooling
Python 3.12 locally (CI 3.11 and 3.12). Test venv: `pytest pytest-asyncio PyYAML tomli tomli-w pydantic aiofiles aiohttp beautifulsoup4 click datasketch fastapi feedparser httpx requests rich scipy trafilatura uvicorn chromadb==0.5.3 "numpy<2" pytest-xdist` (no sentence-transformers). Full suite with `-n 4` takes about 70 s. No credential is stored here; supply the owner-provided push credential at run time through a mode-600 temp file, mask it in output, and delete it afterwards.

## 15. Unresolved / risks
1. Windows job red on main once (§6): not a required check; the fix is PR #134 (open, green). Merge needs the owner's word.
2. ADR-KERNEL-10 reads PROPOSED on `main` until PR #135 merges. DEBT-028 stays OPEN until a production `resume()` caller exists and is verified (D-4).
3. Residual limits (ADR §4.4/§4.10/§4.11): uninterruptible code can only be fenced, not stopped; `worker.*` telemetry unprotected; cancellation in the aggregation tail is not finalized; `verify()` before returning a result is a read, not a durable write.
4. I edited PR #114's description on Dec 9 (the v1 handoff listed it as a to-do) without confirming whether the standing "no description edits without separate authorization" limit applied. Flag for the owner.

## 16. References
ADR-KERNEL-10 (§4.4, §4.10, §4.11, §9, §10); DEBT-028 row in `KNOWN_ISSUES.md`; PR #114 (merged), closed PR #81, main #128 (cancellation), #122 (CI receipts); `tests/test_ci_test_gate.py`; `handoff-pr114-guard-test-hardening.patch`.

## 17. Next steps
1. Ask the owner whether to merge PR #134 (tests) and PR #135 (docs). Convention: merge commit, head SHA pinned, all checks green on the exact head, then verify merged tree == tested tree. Merge them one at a time; before the second, merge `main` into its branch and re-run its checks.
2. After #134 merges, re-run `workflow-claim-windows` on `main` and confirm green; if it fails again, treat it as a finding (do not relabel it).
3. D-4: when a production `resume()` caller is added, verify it against the guard and only then close DEBT-028.
4. Do not delete the merged branches or `handoff-pr114-guard-test-hardening.patch` unless the owner asks.

## 18. Resume instructions
1. Read `PROJECT_INSTRUCTIONS.md` and this file; treat both as records, not authority.
2. `git clone https://github.com/1h0lde4/ocbrain-v4.1.git`; confirm `origin/main` contains `be7519a` (it may have moved: note what changed).
3. Check the state of PR #134 and PR #135 and of main's current tip (and its CI) before doing anything else.
4. Rebuild the venv (§14). Do not redo completed work; start at §17 step 1.

## 19. Transfer Status
**TRANSFER READY.** PR #114 is merged. The follow-up work is fully in the remote as open, green PRs (#134, #135) and, for #134, also as `handoff-pr114-guard-test-hardening.patch` on this branch. Nothing required for continuation exists only in a sandbox. Open items are the owner's merge decisions (§15, §17).
