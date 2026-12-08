# Session Handoff — PR #114: workflow instance single-flight claim (DEBT-028 / ADR-KERNEL-10)

No credential appears in this file. Labels: VERIFIED (checked against git/GitHub/code/tests), UNVERIFIED, PROPOSED, DEFERRED.

## 1. Handoff Metadata
- Version 1, created 2026-12-02. Repo `1h0lde4/ocbrain-v4.1`. Workstream: DEBT-028 redo of closed PR #81 as **PR #114**.
- Work branch: `fix/debt-028-instance-single-flight-nov2026` (PR #114, open, NOT merged, no merge authorized). This handoff lives on branch `handoff/pr-114-debt-028-dec2026`, which contains the work branch plus this file (kept off PR #114 so the PR stays clean).
- Transfer status: see §19.

## 2. Original starting prompt (owner's words, verbatim where they matter)
- Nov 21: "**81 must be redone anew**" (PR #81 = old in-process lock for DEBT-028, closed unmerged by the owner Nov 20).
- Governing documents: `PROJECT_INSTRUCTIONS.md` (laws: governance, event sourcing, isolation, determinism; evidence discipline; handoff structure §18.4.8; no destructive git).

## 3. Subsequent owner instructions / decisions (verbatim)
D-1 `process` default, `host` opt-in: **Accept**. D-2 reject immediately, never queue: **Accept**. D-3 60 s lease, 20 s renewal: **Conditional**. D-4 keep DEBT-028 OPEN until production `resume()` exists and is verified: **Accept**.
"There are two issues I would resolve before accepting the implementation. 1. Host lease loss is not a hard execution stop ... cancellation is cooperative ... needs an explicit solution: enforceable execution cancellation or an appropriate fencing mechanism. 2. Invalid instance IDs violate the runtime's failure contract ... This should return a controlled failed WorkflowResult, with an integration regression test."
"**NO MERGE AUTHORIZATION YET.** Before merge, require: 1. Resolution of the host-lease-loss overlap risk. 2. Correction of invalid-instance-ID failure handling. 3. End-to-end main.py startup verification. 4. A real cross-process host-scope test on Windows, not just Linux. 5. Fresh verification of the exact PR head and all required CI checks."
Second independent review (pasted Dec): D-3 means lease length; its condition = "provided lease loss is enforceable ... a holder which has lost ownership cannot subsequently publish a checkpoint or report successful workflow completion." Windows CI and R5 are NOT conditions of D-3. It also requires three checks in the corrective commit: **C1** fencing generations stay monotonic after expired claim rows are deleted and after restart; **C2** fencing verification and durable publication cannot race (a separate read followed by an independent write is not atomic fencing); **C3** both successful result returns AND `workflow.completed` success events are protected against stale holders.
Last instruction: "Push the finished work to the repo and then create a handoff file for the remaining work to be done in a fresh session."

## 4. Goal, scope, success
- Goal: a verified guard so two concurrent `execute()`/`resume()` calls on one `instance_id` cannot both run, at the actual deployment boundary; merge only on the owner's explicit authorization.
- In scope: `core/workflow/instance_guard.py`, `core/workflow/runtime.py`, `core/events/event_stream.py` (additive, see §17), `main.py`, `config/settings.toml`, tests, ADR-KERNEL-10, ADR index row, DEBT-028 register note, the Windows CI job.
- Out of scope: adding a production `resume()` caller; multi-host coordination; side-effect idempotency (DEBT-015 sub-item 7); DEBT-025; closing DEBT-028; merging PR #114.

## 5. Requirement ledger
| ID | Requirement | Status |
|---|---|---|
| R1 | host lease loss: enforceable stop or fencing | enforced stop VERIFIED locally + CI Linux; **fencing is NOT atomic (C2) and success events are unfenced (C3)** — OPEN |
| R2 | invalid ids -> controlled failed result + integration test | DONE, VERIFIED (12 integration cases, CI green on 3.11/3.12) |
| R3 | end-to-end `main.py` startup | VERIFIED manually (isolated tree, host scope, real queries); not a CI test |
| R4 | real cross-process test on Windows | **FAILED on first real Windows run** (3 tests, §11) — OPEN |
| R5 | fresh verification of exact head + all CI | OPEN (re-do after the fixes) |
| C1 | monotonic fencing after purge/restart | by design (single epoch row, never purged); **no dedicated test yet** |
| C2 | atomic fencing | **NOT satisfied**; design in §17 |
| C3 | success events fenced | **NOT satisfied** (`execution.completed` / `workflow.completed` are emitted inside `_run()` before the supervisor verifies) |
| D-3 | record the condition explicitly in ADR | NOT done (docs correction pending) |

## 6. Current verified state
- PR #114 head `894610b` (4 commits over base). CI on `98f2313` (VERIFIED via API): `tests (3.11)`, `tests (3.12)`, `tests` receipt, `drift-and-ownership`, CodeQL x3, `token-acl-windows` all success; Graphify neutral; **`workflow-claim-windows` failure**. `894610b` only changes that job to emit annotations; its CI result showed the same 3 failures (§11).
- Local full suite on the merged tree: 3,121 passed / 8 failed; pristine `main` `76b6514`: 3,044 passed / the SAME 8 failed (all `tests/core/sandbox/test_namespace_backend.py`, need Linux namespaces/root). 77 tests in `tests/test_workflow_instance_guard.py`; 17 mutations of the implementation each caught.

## 7. Git checkpoint
- Commits on PR #114: `d96e644` (original) -> `40ec546` (corrective: enforced stop, fencing, ClaimError/id validation, 77 tests, ADR/index/register, Windows job) -> `98f2313` (merge of main `76b6514`, registers the Windows job in `tests/test_ci_test_gate.py`) -> `894610b` (Windows job diagnostics). All pushed, remote tip verified.
- `main` moves often (it was `ef1351f`, now at least `76b6514`; #122 added a 3.11/3.12 matrix + receipt job). Re-merge before merging.
- Exported copies: `/mnt/user-data/outputs/pr114-corrective-work.{patch,bundle}` = `40ec546` only (may not persist).

## 8. Files / artifacts
`core/workflow/instance_guard.py` (guard, `SqliteClaimStore`, `ClaimHandle`, `ClaimError` family, `validate_instance_id`); `core/workflow/runtime.py` (`_run_guarded`, `_run_host_claimed`, `_LostClaimControl`, `_CURRENT_CLAIM`, fenced `_save_checkpoint`, `claim_stop_grace_s`); `main.py` (CRLF) + `config/settings.toml` (`runtime.workflow_claim_scope|db_path|lease_s`); `tests/test_workflow_instance_guard.py`, `tests/_instance_claim_child.py`; `docs/architecture/decisions/ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md`, `ADR_INDEX.md`; `KNOWN_ISSUES.md` (DEBT-028 row notes Nov 21 + Nov 23); `.github/workflows/ci.yml` (`workflow-claim-windows`); `tests/test_ci_test_gate.py` (job-set tripwire).

## 9. What was built (behaviour)
Reject-fast claim on `instance_id` taken by `execute()` and `resume()` (`resume()` claims BEFORE reading the checkpoint). Scope setting: `process` (default, direct path, zero I/O) or `host` (adds a SQLite lease: `BEGIN IMMEDIATE` acquire, heartbeat every ttl/3, no PID probing, fails closed). Failures never raise: `claim_failure` in `invalid_instance_id|instance_busy|claim_unavailable|claim_lost`. Host-scope loss: token cancelled synchronously in `ClaimHandle.mark_lost()` (the runtime's own node-boundary/retry checks then stop), workflow task cancelled by a supervisor, stop observed within `claim_stop_grace_s`, `workflow.instance_claim_lost` carries `stopped`; fencing token from one monotonic epoch row; `ClaimHandle.verify()` before checkpoint writes and before returning a result.

## 10. Decisions and rationale
Settled (do not reopen without evidence): reject-fast, never queue (D-2); `process` default (D-1); DEBT-028 stays OPEN (D-4); no PID probing (`os.kill(pid, 0)` terminates on Windows); epoch row instead of per-instance counters (bounded storage); default scope keeps the direct path so default behaviour is unchanged. Reversal to make (see §17): claims must share the events database to get atomic fencing (the ADR §5 alternative "claims table inside the EventStream schema" was rejected for coupling; atomicity outweighs it).

## 11. Investigation already performed
- VERIFIED fact: `AbstractCognitiveWorker.execute()` (`core/workers/base.py:~293`) catches `CancelledError` and returns a failed result, so one `task.cancel()` is absorbed; the runtime's own checks (`_execute_from` top, retry loop) are what stop further nodes/retries.
- VERIFIED: checkpoints are append-only `system.checkpoint` events in the same `events` table as every other event (`core/events/event_stream.py`, `SQLiteEventStore._append_sync`, plain autocommit INSERT per call; `get_checkpoint` returns the latest). Claims are in a different file => verify-then-write is two independent steps (C2).
- VERIFIED: `_run()` emits `execution.completed` (~line 890) and `workflow.completed` (~924) before returning (C3).
- **Windows failure (from annotations, `894610b`)**: `TestLostClaimEnforcement::test_the_next_node_never_starts_when_the_worker_swallows_the_cancel_and_succeeds` (`assert [] == [('a', 1)]`), `::test_a_node_is_not_retried_after_the_claim_is_lost` (same), `::test_a_worker_that_swallows_cancellation_is_reported_unstopped_and_fenced` (`assert True is False`, i.e. `claim_stopped`). Install and import succeeded; 21 s of pytest ran. **UNVERIFIED hypothesis**: a timing assumption in my tests, not a product defect: the scripted store reports the lease lost at ~50 ms, and on a slower Windows runner that fires before node `a`'s worker has started (`ran == []`, and a worker cancelled before its loop starts is "stopped"). Fix by making the loss deterministic (the store's `renew` returns False only after the worker signals it started). The other 74 tests, incl. the real two-process kill test, passed on Windows.
- Python 3.11: CI matrix green, so 3.11 compatibility is confirmed by CI.

## 12. Failed attempts / pitfalls (do not repeat)
`pkill -f <pattern>` kills the tool's own shell (use `ps -eo pid,args | grep '[x]yz'` + `kill PID`); `cut -c` splits UTF-8 (use Python); `/bin/sh` is not bash (no `${v:0:7}`, no `<(...)`); background processes do NOT survive between tool calls (wait inside the call; 300 s limit per call); the sandbox resets between turns (re-clone; the venv is gone); `config.flush()` and tests rewrite tracked files (`config/*.toml`, `data/context.sqlite`): `git checkout --` them before committing; `main.py` and `event_stream.py` are CRLF (preserve); GitHub Actions logs are unreachable from the sandbox (blob host blocked): use check-run annotations; a boot test must run in a COPY of the tree (config has no env override and is written back).

## 13. Verification evidence
See §6. Real boot (manual, Nov 25): isolated tree, `host` scope, real API token, `/health` 200 (401 without), 5 real `POST /query` calls (header `X-OCBrain-Local: 1` required) each took and released a durable claim (epoch 0 -> 5, 0 rows left), 0 tracebacks.

## 14. Environment / tooling
Python 3.12 locally (CI: 3.11 and 3.12). Test venv: `pytest pytest-asyncio PyYAML tomli tomli-w pydantic aiofiles aiohttp beautifulsoup4 click datasketch fastapi feedparser httpx requests rich scipy trafilatura uvicorn chromadb==0.5.3 numpy<2` (no sentence-transformers: 8 sandbox-namespace failures are environmental and identical on main). GitHub token: the one in the owner's saved preferences works (user `1h0lde4`, push+admin) — write it to a mode-600 temp file, mask it in output, delete it afterwards, never store it. Read-only git needs no credential.

## 15. Unresolved / risks
Atomic fencing needs a contract change in `core/events` (decision D-5 below). The owner has not seen the Windows result. PR #114's description is OUTDATED (says 32 tests, old design) and should be updated. `main` will have moved again.

## 16. References
ADR-KERNEL-10 §4.4 (lost claims), §9 (decisions), §10 (the five requirements); DEBT-028 row in `KNOWN_ISSUES.md`; closed PR #81; PR #122 (CI receipts); `tests/test_ci_test_gate.py`.

## 17. Next steps (in order)
1. **Fix the Windows tests (R4)**: make loss deterministic in the 3 tests (see §11), keep the real two-process test; push; read the `workflow-claim-windows` annotations. If other tests fail on Windows, treat as findings.
2. **C3** — fence run-scoped events: route every `_emit_event` made under a host claim through the fence; do not fence `workflow.instance_claim_rejected`/`_lost` (emitted outside the claim context). Add a test where takeover happens after the last checkpoint and before `workflow.completed`: no success event persisted.
3. **C2** — atomic fencing (PROPOSED design; needs the owner's OK as D-5 because it extends the EventStream contract): new `core/events/fencing.py` (`CLAIMS_TABLE`, `Fence`, `FencedOutError`); `SQLiteEventStore.append(event, *, fence=None)` doing `BEGIN IMMEDIATE; INSERT ... SELECT ... WHERE EXISTS (SELECT 1 FROM workflow_instance_claims WHERE instance_id=? AND holder_id=? AND fencing_token=?)`, rowcount 0 -> `FencedOutError`; `EventStream.append/create_checkpoint(..., fence=None)` (pass `fence` only when not None, keep subclasses working); `EventStream.db_path`; claims table in the SAME database file as the events (main.py: `db_path = event_stream.db_path`; drop the `runtime.workflow_claim_db_path` setting; `WorkflowRuntime` refuses `host` scope unless both paths resolve to one file); `ClaimHandle.fence()`; runtime writes with the fence and calls `mark_lost` on `FencedOutError`. Tests: structural (the fenced append is ONE INSERT...WHERE EXISTS statement), stale fence refused without any prior verify, deterministic takeover tests. Update ADR §4.4/§5 (reversal), §9 (add D-5), and the register/index.
4. **C1** — test: tokens stay monotonic after expired rows are purged and a new `SqliteClaimStore` is built on the same file.
5. Record the D-3 condition explicitly in the ADR/register (effective fencing and enforcement: a stale holder cannot publish a checkpoint or report success).
6. Re-run: guard tests, full suite vs a pristine `main` worktree, mutation harness for the new mechanisms, boot test, drift; merge `main` again; update PR #114's description; push; verify the exact head and ALL checks incl. both Windows and 3.11/3.12 (R5).
7. Report to the owner; ask for D-5 and the merge decision. Do NOT merge without explicit authorization.

## 18. Resume instructions
1. Read `PROJECT_INSTRUCTIONS.md` and this file; treat both as records, not authority.
2. `git clone https://github.com/1h0lde4/ocbrain-v4.1.git && cd ocbrain-v4.1 && git checkout handoff/pr-114-debt-028-dec2026` (or the PR branch). Verify `git log --oneline -6` shows `894610b` and that PR #114's remote tip is `894610b`.
3. Fetch `main`; if it moved, note which files changed (especially `ci.yml`, `KNOWN_ISSUES.md`, `core/events/`).
4. Rebuild the venv (§14), run the 77 guard tests, then start at §17 step 1.

## 19. Transfer status
**TRANSFER READY.** All finished work is committed, pushed and remote-verified (PR #114 head `894610b`); this handoff is pushed on its own branch. The WORK itself is incomplete by design: requirements R1 (C2, C3), R4 and R5 are open and no merge is authorized.
