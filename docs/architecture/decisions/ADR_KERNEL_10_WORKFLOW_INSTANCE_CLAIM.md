# ADR-KERNEL-10 — Workflow instance single-flight claim (DEBT-028)

**Status:** IMPLEMENTED; **accepted by the owner on Dec 10, 2026**; not FINAL (no finalization criteria are defined). History: on Nov 23, 2026 the owner accepted decisions D-1, D-2 and D-4, made D-3 conditional, and stated that the implementation was not accepted and no merge was authorized until the five requirements in §10 were met. The decisions are recorded in §9; the status of each requirement is in §10. On Dec 9, 2026 the owner **ratified D-5** (atomic fencing in the EventStream's database) **with the conditions listed in §9** and authorized the implementation and pushes to the PR #114 branch only. On Dec 10, 2026 the owner **confirmed the D-3 wording**, **authorized the merge of PR #114**, and **accepted this ADR** (decisions D-1 to D-5 and the implementation). The implementation was merged to `main` by PR #114 (merge `be7519a`; the merged tree is identical to the tree whose checks passed). Closing DEBT-028 remains unauthorized (D-4): it stays OPEN until a production `resume()` caller exists and is verified.
**Date:** Nov 2026.
**Origin:** the owner's instruction of Nov 21, 2026 that PR #81 (closed, unmerged, Nov 20) be **redone anew**, read together with
the Oct 28, 2026 disposition recorded on DEBT-028: *deferred; the guard must coordinate at the actual deployment boundary; no code change is
warranted before the deployment model is decided*. This ADR proposes that decision and a fresh implementation; it does not close DEBT-028.
**Related:** DEBT-028 (stays OPEN), DEBT-003 (checkpoint/resume), DEBT-015 sub-item (7) (side-effect idempotency, explicitly out of scope),
PR #81 (closed), LAW 2 "Event Sourcing Over Hidden State", LAW 4 "Determinism Over Magic".

Evidence tags: `[FACT]` verified against the repository (§2 against `main` `ef1351f`, the state before this change; §4 and §6 against the implementation merged as `be7519a`); `[PROPOSED]` a decision as it was put to the owner, and every decision D-1 to D-5 is now accepted (§9); `[ACCEPTED]` accepted by the owner; `[INFER]` reasoning, not observation.

## 1. The requirement (the acceptance criteria)

From the DEBT-028 row and the Oct 28 independent review `[FACT]`:

- **R1** Two concurrent `execute()`/`resume()` calls on one `instance_id` must not both run it.
- **R2** The guard must coordinate "at the actual deployment boundary": the deployment model decides whether an in-process guard suffices or a durable cross-process claim is required.
- **R3** The guard must live in the same change as the first production `resume()` entry point, or earlier.
- **R4** Idempotency of external side effects (DEBT-015 sub-item (7)) stays out of scope.

## 2. What the code does today `[FACT]`

- Exactly one production `WorkflowRuntime` is constructed (`main.py`, inside one `uvicorn.Server`); there is no `multiprocessing`, process pool or `--workers`.
- There is **no production caller of `resume()`**, and `execute()` mints a fresh `uuid4()` per call. So the race is real in shape and currently unreachable, as the register says.
- `Orchestrator.handle()` runs every query through a one-node planner workflow via `execute()`: this is the hot path, so any guard must be nearly free by default.
- Checkpoints live in the SQLite/WAL `EventStream`, which any process pointed at the same data directory can open. That, not the current process count, is the cross-process surface.
- `resume()` reads the checkpoint **before** calling `_run`. A guard that wraps only `_run` leaves the read-then-run window open.

## 3. Decision `[ACCEPTED]`

A **reject-fast single-flight claim** on `instance_id`, taken by both `execute()` and `resume()`:

- A second claimant gets `WorkflowResult(success=False)` with `metadata["claim_failure"] == "instance_busy"` and a `workflow.instance_claim_rejected` event. It never waits and the runtime never raises, consistent with the rest of `WorkflowRuntime`.
- The claim is taken at the very start of `resume()`, before the checkpoint is read, and released on every exit path including exceptions and task cancellation.
- Its **scope is an explicit deployment setting**, not a guess about the deployment:

| `runtime.workflow_claim_scope` | Exclusivity | Cost | Correct when |
|---|---|---|---|
| `process` (default) | in-process registry | zero I/O | exactly one process owns the checkpoint store (today) |
| `host` | in-process registry **plus** a durable lease in a shared SQLite file | two small writes per run and a heartbeat | several processes on one host share a data directory |

An unknown value stops startup; there is no silent fallback.

## 4. Design details `[ACCEPTED, IMPLEMENTED]`

1. **In-process layer.** A dict of in-flight ids guarded by a `threading.Lock` (the check-and-add is atomic and loop-independent). Entries exist only while a run is in flight and are removed on every exit path, so memory is bounded by concurrency.
2. **Durable layer (`host` only).** Two tables in the **EventStream's own SQLite database** (decision D-5, §5, §9): `workflow_instance_claims(instance_id PRIMARY KEY, holder_id, host, pid, operation, acquired_at, lease_expires_at, fencing_token)` and the one-row `workflow_claim_epoch`. They are operational tables, not events; the EventStream stays the canonical event log. Acquire is a single `BEGIN IMMEDIATE` transaction that purges expired rows, then inserts or reports the live holder, so two processes cannot both win. The claim store is built **from the event store** (`SqliteClaimStore.from_event_store`) and reads the event store's clock, and `WorkflowRuntime` refuses `host` scope at construction unless the claims and the events resolve to one backend that supports atomic fencing: this is a shared backend, not a shared-looking path. Every SQLite call runs in a worker thread (`asyncio.to_thread`) with its own connection: nothing blocks the event loop.
3. **Lease, not liveness probing.** A holder renews its lease every `ttl/3` while it runs; a crashed holder's lease simply expires. No PID probing: on Windows `os.kill(pid, 0)` terminates the process.
4. **Losing a lease: cancellation is a request, not proof, so there are two independent mechanisms** (owner finding of Nov 23, 2026).

   **Fact `[FACT]`:** `AbstractCognitiveWorker.execute()` (`core/workers/base.py`) catches `asyncio.CancelledError` and turns it into a failed `WorkerResult`. A bare `task.cancel()` is therefore absorbed by the first worker it reaches, and a worker may also swallow it outright. Nothing in the worker contract forces a worker to stop.

   **(a) Enforced stop**, built only from things the runtime itself owns:
   - on loss the **token is cancelled synchronously** inside `ClaimHandle.mark_lost()`, so it happens before the run can reach its next step. The runtime's own checks (top of `_execute_from`, and the retry loop) then refuse to start another node or another retry, whatever the workers do;
   - the **task running the workflow is cancelled**, interrupting the node in flight at its next `await`;
   - the supervisor **awaits the task, bounded** (`claim_stop_grace_s`, default 5 s), so "stopped" is observed and not assumed. The result and the `workflow.instance_claim_lost` event carry `stopped: true|false`.

   **(b) Atomic fencing**, for whatever keeps running anyway (D-5). Every durable claim carries a `fencing_token` drawn from one monotonic epoch row (bounded storage; strictly increasing across all claims, never purged, so it cannot fall back after expired rows are deleted or after a restart). A **protected write** carries a `Fence(instance_id, holder_id, fencing_token)` to `EventStream.append(..., fence=...)`. The SQLite store then runs `BEGIN IMMEDIATE; INSERT INTO events ... SELECT ... WHERE EXISTS (SELECT 1 FROM workflow_instance_claims WHERE instance_id=? AND holder_id=? AND fencing_token=? AND lease_expires_at > now); COMMIT` on one connection: the claim check **is part of the insert**, in the same transaction, so a takeover cannot land between "check" and "write". Exactly one of two things happens: the claim was live and the event is committed, or it was not and nothing is written (`FencedOutError`). Subscribers are notified only after a commit. A store that cannot do this declares `supports_fencing = False` and **refuses** a fenced append (`FencingUnsupportedError`); it never ignores the fence.

   **Expired leases are never revived** (second-review finding, verified in code). `renew()` is one conditional UPDATE on holder **and** fencing token **and** `lease_expires_at > now`; `verify()` rejects an expired lease at the store; a heartbeat that wakes up after its own local deadline marks the claim lost and **never attempts a renewal**; a failed renewal never advances the local deadline.

   **A fence refusal is a loss of authority, not a persistence warning.** `EventStream.append` calls `Fence.reject()` (which marks the claim lost: token cancelled synchronously, supervisor woken) **before** re-raising, so a caller that catches or logs the exception cannot forget that authority is gone. A fence is also re-checked at **write time** with no I/O (`Fence.precheck`), because a fence minted at the start of a long node is spent when the node ends. An *ordinary* persistence failure keeps its existing containment (warn, nothing claimed as written) and does not mark the claim lost.

   `ClaimHandle.verify()` remains the cheap pre-check and the final guard before a result is returned. If the store cannot be reached it rests on the local deadline alone; it never extends a lease.

   **What this does not do `[FACT]`:** it cannot stop code that cannot be interrupted (a blocking thread call, or a worker that swallows cancellation and keeps going), and it cannot undo an external side effect already performed. A run that does not confirm a stop within the grace period is reported as `claim_lost` with `claim_stopped: false`, is kept referenced until it ends, and is fenced. Side-effect idempotency remains DEBT-015 sub-item (7) and is out of scope.

5. **Fail closed.** In `host` scope, if exclusivity cannot be established or stored, the run is refused (`claim_failure == "claim_unavailable"`). An operator who chose `host` asked for exclusivity; running without it would defeat that choice.
6. **Governance.** No new authority boundary or autonomous side effect: the guard can only refuse. It is runtime-internal and does not call the GovernanceKernel.
7. **Observability.** Refusals and lost claims are events. Routine acquire/release are not: they are already represented by the workflow start/complete events carrying the same `instance_id`.
8. **Diff discipline.** `execute()` wraps its single `_run` call; `resume()` keeps its original body verbatim as `_resume_from_checkpoint` behind a thin guarded wrapper. No block is re-indented.

9. **Invalid instance ids and the never-raise contract** (owner finding of Nov 23, 2026). Every error the guard raises derives from `ClaimError`, and `WorkflowRuntime` maps all of them to a failed `WorkflowResult` (`claim_failure` in `invalid_instance_id`, `instance_busy`, `claim_unavailable`, `claim_lost`) with an event. An id must be a non-empty `str` of at most 256 characters without a NUL; anything else is `InvalidInstanceIdError` (still a `ValueError`) and `resume("")`, `resume(None)` or an oversized id returns a failed result instead of raising.

10. **What is protected (C3) `[FACT]`.** Under a `host` claim these are protected writes, and a holder that lost the claim cannot publish them: the `system.checkpoint` of every node boundary; the worker-level `execution.completed` (`ExecutionRuntime.invoke(..., fence=...)`, whose payload then also carries `instance_id`); the root `execution.completed` **or** `execution.failed`; `workflow.completed`, emitted for success **and** failure; and every `ProgressMonitor` report whose status is COMPLETED (`execution.node.completed`, a `COMPLETED` `execution.node.status`), because it is a success indication a consumer can mistake for committed progress. **Deliberately not protected (observational telemetry):** `workflow.started`/`resumed`, `execution.progress`, `execution.node.failed`, `execution.recovery.*`, `worker.*` (emitted by `AbstractCognitiveWorker`), and `workflow.instance_claim_rejected`/`_lost` (emitted outside the claim by design). The in-memory execution graph is a reporting surface, not a record; it is finalized (`CANCELLED`/`FAILED`) on loss. A structural test fails if a `ProgressMonitor` is added to the runtime without a fence provider.
11. **Native cancellation (integration with main #128).** `ExecutionRuntime.invoke` now propagates `CancelledError` (clearing WorkingMemory first, publishing no completion event). `WorkflowRuntime._run` catches it around `_execute_from`, stops the watchdog, marks the graph root `CANCELLED`, and re-raises, so the supervisor reports `claim_lost` with the stop observed. Residual `[FACT]`: a cancellation that lands in the short aggregation tail after `_execute_from` is not finalized there (the watchdog exits on the cancelled token by itself).

## 5. Alternatives considered

- **PR #81's per-instance, reference-counted `asyncio.Lock` inside `WorkflowRuntime`** (closed). In-process only, so it cannot satisfy R2; it waits (a queue per id); it re-indented large blocks (+676/−201 across 4 files, including unrelated `watchdog` changes). Rejected; its tests' intent is kept.
- **Waiting/serialising instead of rejecting.** A second `resume()` would block for the duration of a long run, holding a caller (an API request) and growing a waiter queue. Rejecting gives the caller an explicit, immediate answer. `[INFER]` if the owner prefers waiting for the in-process case it is a small change, see D-2.
- **OS advisory file locks.** Auto-release on death is attractive, but one lock file per `instance_id` accumulates without bound (every `execute()` mints a new id), deleting after unlock has a known inode race, and Windows needs a different API. Rejected.
- **PID/liveness probing for stale claims.** Unsafe on Windows (above) and wrong across PID reuse. Rejected.
- **A claims table inside the `EventStream` schema.** Originally rejected (Nov 2026) as coupling claim traffic to the audit store. **REVERSED by D-5 (ratified Dec 9, 2026):** a claims table in a *different* database makes "verify, then write" two independent steps, which a takeover can split, and that is the exact defect atomic fencing removes. Atomicity outweighs the coupling. The tables stay operational (not events), and the standalone file is retired (§7).
- **Status quo (deferral).** Valid today because the race is unreachable; no longer wanted by the owner's Nov 21 instruction.

## 6. Test plan and evidence `[FACT]` (local; the CI result is recorded on the PR, not here)

`tests/test_workflow_instance_guard.py`, 112 tests (the 77 of the first revision, plus the D-5 and second-review additions listed after the first-revision bullets):

- in-process: immediate rejection, independence of ids, release on exit/exception/cancellation, bounded registry, a 50-way storm with exactly one winner and no waiting;
- id validation: 8 unusable and 5 usable ids at the guard, and the same unusable ids through `WorkflowRuntime.resume()` in both scopes (a failed result, an event, no node run, never an exception);
- durable store with an injected clock: conflict with holder details, strictly increasing fencing tokens, a rejected acquire burns no token, expiry, stale holder cannot renew or release, `verify()` semantics, purge of crash leftovers, 16-way concurrent acquire with exactly one winner;
- `ClaimHandle.verify()`: fenced out by a newer claimant, the local deadline fences before anyone can take over, an unreachable store cannot extend a lease, `on_lost` runs once and synchronously;
- through the real `WorkflowRuntime`: the race reproduced without the guard (5 concurrent resumes run the node 5 times) and exactly once with it; a live `execute()` refuses a resume; `host` fails closed;
- **lost-claim enforcement, with workers that do not cooperate:** a worker that ignores the token is stopped; with a worker that swallows cancellation **and then succeeds**, node b never starts (only the token check stands in the way); a failed node is not retried; a worker that swallows cancellation outright is reported `stopped: false`, kept referenced, drained when it ends, and fenced (no checkpoint); a holder whose heartbeat is starved is fenced by its own deadline; a holder fenced out by a newer claimant commits nothing and the newer claimant is undisturbed; a run that finishes without exclusivity does not report success; cancelling the caller stops the run and releases the claim;
- **second-review corrections (Dec 2026):** an expired lease cannot be renewed even *before* anyone takes it (the ordering the earlier test did not cover), renew is bound to the exact token, a renewal at the expiry instant is too late, `verify()` rejects an expired lease at the store, a late heartbeat marks the claim lost and never calls `renew()`, a failed renewal never advances the local deadline, and fencing tokens stay strictly increasing through expiry purge and a restart (C1);
- **atomic fencing (D-5):** a live fence commits and is broadcast only after the commit; five stale-fence cases (no claim, wrong token, wrong holder, expired, taken over) are refused with **no prior `verify()`**, write nothing, are never broadcast and notify the holder; the check and the insert are asserted to be one `INSERT ... WHERE EXISTS` inside `BEGIN IMMEDIATE ... COMMIT` with no separate claims read before it; a caller that swallows the exception cannot forget the loss; an ordinary persistence failure is not a loss of authority; a store that cannot fence refuses; a 30-round two-thread takeover race (one transaction replaces the claim *and* writes a marker) in which no event of the stale holder ever follows the marker;
- **protected outcome events (C3):** a takeover between the last checkpoint and `execution.completed` / `workflow.completed` leaves no workflow-level outcome record; with a newer claimant no checkpoint, completion, node-completed or COMPLETED status is persisted **or broadcast**; a worker that swallows the cancel and then succeeds publishes nothing (node b never starts, the root is not left running); ordinary checkpoint failures keep their containment; a structural test requires every `ProgressMonitor` in the runtime to carry a fence provider;
- **native cancellation (#128 integration):** a worker that propagates `CancelledError` after a claim loss leaves the watchdog stopped, the graph root `CANCELLED`, no completion event, the claim released and the stop observed;
- **migration:** the epoch survives and is never reset, a higher new epoch is kept, a live legacy claim or an unreadable legacy file is refused (fail closed), re-runs are harmless, and tokens stay monotonic through migration, purge and restart;
- **construction:** `host` without a fencing event store is an error, a non-fencing store is refused, and claims in a different database than the events stop startup;
- **two real processes:** a child holds the claim, the parent is refused (naming the child's PID), the lease survives past its TTL because of the child's heartbeat, the child is hard-killed, and the parent acquires once the lease expires.

- **two real processes, fencing:** a child publishes protected events and never renews; when its lease runs out the **store** refuses its next write (`REFUSED`), the parent then takes over with a larger token, and every child event precedes the parent's.

Mutation check, first revision: 17 deliberate defects (rejection, durable conflict, heartbeat, release, registry cleanup, task cancel, token cancel, checkpoint fence, final fence, local deadline, store verification, id validation, error mapping, caller-cancel token, token advance, synchronous `on_lost`, observed stop), each caught by the suite. Two survivors found along the way (token cancel not covered, caller-cancel token not covered) were test gaps, now closed; one mutation that made a test hang was fixed so a failing test cannot hang the suite.

Mutation check, Dec 2026: 6 for the expired-lease/C1 mechanisms and 15 for D-5 (claim check always true, expiry ignored in the fenced insert, refusal not detected, `BEGIN` instead of `BEGIN IMMEDIATE`, `fence.reject` skipped, write-time precheck skipped, checkpoint / outcome events / worker-level event / monitor each unfenced, cancellation finalization removed, shared-backend startup check removed, migration resets the epoch, migration ignores live legacy claims), each caught by the suite. Two earlier candidate mutants were invalid (they changed the SQL parameter count and "failed" for the wrong reason) and were replaced by well-formed ones. Two real omissions were found and fixed by the new tests while writing them: a second per-node `ProgressMonitor` built without a fence provider, and fences that were checked only when minted, not when spent.

Full suite after the D-5 change, merged with `main` `5642362` (sandbox without `sentence-transformers`): 3,166 passed / 8 failed, the 8 being the same `tests/core/sandbox/test_namespace_backend.py` tests that fail identically on pristine `main` `5642362` (8 failed, 6 passed; they need Linux namespaces and root). First-revision figures, kept for the record: pristine `main` `ef1351f` 2,374 passed / 8 failed; this branch 2,451 passed / the **same** 8 failed (all in `tests/core/sandbox/test_namespace_backend.py`, which needs Linux namespaces and root) — no regression. Real start-up, re-run after D-5 (Dec 9, 2026): `main.py` booted from an isolated copy in `host` scope with a pre-D-5 claims file (epoch 7) present; the migration logged the carry-over and retained the file as `*.migrated`; `/health` answered 401 without the token and 200 with it; three real `POST /query` calls each returned 200, took and released a claim through the shared database (epoch 7 to 10, no row left), protected events were written through the fenced path, and there was no traceback. First-revision boot: the actual `main.py` was booted from an isolated copy of the tree in `host` scope; with the real API token, `/health` answered 200 (401 without it), one real `POST /query` and four concurrent ones each returned 200, each took and released a durable claim (epoch 0 to 5, no row left behind), with no guard rejection and no traceback. That boot is a manual verification, not a CI test.

## 7. Compatibility, migration, rollback

- Default scope `process` changes nothing observable except that a duplicate concurrent run of one id is refused, which no production path can currently produce.
- Settings (all optional): `runtime.workflow_claim_scope`, `runtime.workflow_claim_lease_s`. **`runtime.workflow_claim_db_path` is retired as a place claims live**; if a deployment still sets it, it is read only as the *source* of the one-time epoch migration below. `host` scope without a fencing-capable EventStream stops startup (no fallback to a separate file). In `host` scope the two claim tables are created in the events database (`CREATE TABLE IF NOT EXISTS`); `process` scope does no claim I/O.
- **Migration of the pre-D-5 standalone claims file (`.data/events/workflow_claims.db`).** The fencing epoch must survive: `migrate_legacy_claim_epoch` sets the new epoch to `max(new, legacy)` in one `BEGIN IMMEDIATE` transaction (never a reset to zero; re-running is harmless), verifies it, then **retains** the old file as `*.migrated` (inactive backup, nothing deleted). It **refuses** (`ClaimMigrationError`) while the legacy file still records an unexpired claim or cannot be read: **stop every old host-scope process first.** Do not migrate live: an old process would stop coordinating with new ones.
- `WorkflowRuntime(..., instance_guard=None)` keeps existing call sites valid.
- Rollback: revert the change. Two empty-or-idle tables remain in the events database and are harmless. **Do not roll back below D-5 while `host` scope is in use without carrying the epoch back**: pre-D-5 code would start a fresh standalone claims file at epoch 0.

## 8. Non-goals

- No production `resume()` entry point is added (R3 is about ordering, not scope).
- No multi-host coordination: a lease compares wall clocks, which is sound on one host and not across hosts.
- No side-effect idempotency (DEBT-015 sub-item (7)).
- No change to DEBT-025, authentication or the control plane.

## 9. Decisions and the owner's dispositions (Nov 23, 2026)

| ID | Recommendation | Owner disposition |
|---|---|---|
| D-1 | `process` default, `host` opt-in | **Accepted** |
| D-2 | Reject immediately; never queue | **Accepted** |
| D-3 | 60 s lease, renewed every 20 s | **Conditional.** Condition, as recorded in the Dec 9, 2026 review: *the 60-second lease and 20-second renewal interval are accepted only when expired claims cannot be revived, loss is detected and enforced, and stale holders cannot commit authoritative workflow state or report successful completion* (§4.4, §4.10, §10). **Wording confirmed by the owner on Dec 10, 2026.** |
| D-4 | Keep DEBT-028 OPEN until a production `resume()` caller exists and is verified | **Accepted** |

**D-5 (Dec 9, 2026): RATIFIED WITH CONDITIONS.** Move the durable claims and the fencing epoch into the EventStream's SQLite database and add an atomic fenced append. Conditions: one shared backend injected into both EventStream and InstanceGuard; claim check and protected insert in one transaction; expired claims cannot be renewed or verified live; fence rejection propagates as lost authority and is never swallowed; checkpoints and authoritative completion/outcome events are covered (both `execution.completed` producers, `workflow.completed`); the old standalone database's epoch is preserved; C1 proves monotonicity through purge, restart and migration; C3 covers all relevant producers; the #128 cancellation integration is tested against the final merge. This ratifies the design and authorizes the implementation and pushes to the PR #114 branch; it does not authorize merging or closing DEBT-028.

**ADR accepted (Dec 10, 2026).** The owner accepted ADR-KERNEL-10: decisions D-1 to D-5, D-3 with its confirmed wording, and the implementation merged by PR #114 (`be7519a`). Status IMPLEMENTED, not FINAL. DEBT-028 stays OPEN until a production `resume()` caller exists and is verified (D-4). Recorded follow-up on `main`: the optional job `workflow-claim-windows` failed once after the merge in a test with a fixed-sleep timing assumption (PR #134 replaces the sleeps with a wait for the condition); it is not a required check and was not a product defect.

## 10. Implementation acceptance: the owner's five pre-merge requirements

No merge is authorized. Status as of this revision:

| # | Requirement | Status |
|---|---|---|
| 1 | Resolve the host-lease-loss overlap risk | **Implemented and verified**, including atomic fencing (D-5), expired-lease handling and protected outcome events (§4.4, §4.10, §6). CI green at head `2bcea7c` (Dec 9, 2026). Residual limits are stated in §4.4 and §4.10 and are not claimed to be solved. |
| 2 | Correct invalid-instance-id handling, with an integration test | **Done and verified** (§4.9; 12 integration cases through `resume()`); CI green on 3.11 and 3.12 at head `2bcea7c`. |
| 3 | End-to-end `main.py` start-up verification | **Re-verified on Dec 9, 2026 after the D-5 wiring change** by a manual boot in an isolated tree (§6). Not a CI test. |
| 4 | A real cross-process host-scope test on Windows | **Done.** The `workflow-claim-windows` job passed at head `2bcea7c`, running the whole guard file including the real two-process kill test and the real two-process fencing test (a child whose lease expired is refused by the store). |
| 5 | Fresh verification of the exact PR head and all required CI checks | **Done at head `2bcea7c`** (tests 3.11 and 3.12, receipt, both Windows jobs, drift, CodeQL x3, with `main` at `5642362` already merged in). The head that is merged adds only this documentation update and is re-verified on PR #114 before the merge. |

Second-review closure items (Dec 9, 2026), retained under their existing identifiers:

| ID | Acceptance requirement | Status |
|---|---|---|
| C1 | Tokens strictly increasing after expired rows are purged, after reopening, and across the migration | **Implemented and verified** (§6); CI green at `2bcea7c`. |
| C2 | Correct expired-lease renewal; atomic claim validation plus protected persistence in the shared database | **Implemented and verified** (§4.4); CI green at `2bcea7c`. |
| C3 | Fence every authoritative completion/outcome producer; resolve the node-completion boundary | **Implemented, verified locally** (§4.10): checkpoints, both `execution.completed` producers, `execution.failed`, `workflow.completed`, COMPLETED progress reports. |
| D-3 | Record the condition attached to the 60 s lease / 20 s renewal | **Recorded and confirmed by the owner (Dec 10, 2026)** (§9). |
| #128 | Cancellation integration tested against the final merge | **Implemented, verified locally** (§4.11) against merged `main` `5642362`. |
| R5 | One pinned SHA, every required check | **Done** at `2bcea7c`; the merged head is the same tree plus this documentation update and is re-verified on the PR. |
