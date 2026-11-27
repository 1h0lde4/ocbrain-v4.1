# ADR-KERNEL-10 — Workflow instance single-flight claim (DEBT-028)

**Status:** PROPOSED. Nothing here is ACCEPTED. On Nov 23, 2026 the owner accepted decisions D-1, D-2 and D-4, made D-3 conditional, and stated that the **implementation is not accepted and no merge is authorized** until the five requirements in §10 are met. The decisions are recorded in §9; the status of each requirement is in §10.
**Date:** Nov 2026.
**Origin:** the owner's instruction of Nov 21, 2026 that PR #81 (closed, unmerged, Nov 20) be **redone anew**, read together with
the Oct 28, 2026 disposition recorded on DEBT-028: *deferred; the guard must coordinate at the actual deployment boundary; no code change is
warranted before the deployment model is decided*. This ADR proposes that decision and a fresh implementation; it does not close DEBT-028.
**Related:** DEBT-028 (stays OPEN), DEBT-003 (checkpoint/resume), DEBT-015 sub-item (7) (side-effect idempotency, explicitly out of scope),
PR #81 (closed), LAW 2 "Event Sourcing Over Hidden State", LAW 4 "Determinism Over Magic".

Evidence tags: `[FACT]` verified against the repository at `main` `ef1351f`; `[PROPOSED]` a decision awaiting the owner; `[INFER]` reasoning, not observation.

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

## 3. Decision `[PROPOSED]`

A **reject-fast single-flight claim** on `instance_id`, taken by both `execute()` and `resume()`:

- A second claimant gets `WorkflowResult(success=False)` with `metadata["claim_failure"] == "instance_busy"` and a `workflow.instance_claim_rejected` event. It never waits and the runtime never raises, consistent with the rest of `WorkflowRuntime`.
- The claim is taken at the very start of `resume()`, before the checkpoint is read, and released on every exit path including exceptions and task cancellation.
- Its **scope is an explicit deployment setting**, not a guess about the deployment:

| `runtime.workflow_claim_scope` | Exclusivity | Cost | Correct when |
|---|---|---|---|
| `process` (default) | in-process registry | zero I/O | exactly one process owns the checkpoint store (today) |
| `host` | in-process registry **plus** a durable lease in a shared SQLite file | two small writes per run and a heartbeat | several processes on one host share a data directory |

An unknown value stops startup; there is no silent fallback.

## 4. Design details `[PROPOSED]`

1. **In-process layer.** A dict of in-flight ids guarded by a `threading.Lock` (the check-and-add is atomic and loop-independent). Entries exist only while a run is in flight and are removed on every exit path, so memory is bounded by concurrency.
2. **Durable layer (`host` only).** One table, `workflow_instance_claims(instance_id PRIMARY KEY, holder_id, host, pid, operation, acquired_at, lease_expires_at)`. Acquire is a single `BEGIN IMMEDIATE` transaction that purges expired rows, then inserts or reports the live holder, so two processes cannot both win. Every SQLite call runs in a worker thread (`asyncio.to_thread`) with its own connection: nothing blocks the event loop.
3. **Lease, not liveness probing.** A holder renews its lease every `ttl/3` while it runs; a crashed holder's lease simply expires. No PID probing: on Windows `os.kill(pid, 0)` terminates the process.
4. **Losing a lease: cancellation is a request, not proof, so there are two independent mechanisms** (owner finding of Nov 23, 2026).

   **Fact `[FACT]`:** `AbstractCognitiveWorker.execute()` (`core/workers/base.py`) catches `asyncio.CancelledError` and turns it into a failed `WorkerResult`. A bare `task.cancel()` is therefore absorbed by the first worker it reaches, and a worker may also swallow it outright. Nothing in the worker contract forces a worker to stop.

   **(a) Enforced stop**, built only from things the runtime itself owns:
   - on loss the **token is cancelled synchronously** inside `ClaimHandle.mark_lost()`, so it happens before the run can reach its next step. The runtime's own checks (top of `_execute_from`, and the retry loop) then refuse to start another node or another retry, whatever the workers do;
   - the **task running the workflow is cancelled**, interrupting the node in flight at its next `await`;
   - the supervisor **awaits the task, bounded** (`claim_stop_grace_s`, default 5 s), so "stopped" is observed and not assumed. The result and the `workflow.instance_claim_lost` event carry `stopped: true|false`.

   **(b) Fencing**, for whatever keeps running anyway. Every durable claim carries a `fencing_token` drawn from one monotonic epoch row (bounded storage; strictly increasing across all claims). `ClaimHandle.verify()` answers "does this holder still have exclusivity right now?": the holder's own lease deadline first (no I/O; it stops trusting itself before anyone else can take over), then the stored claim and token. It is called **before every checkpoint write** and **before a result is returned**: a stale holder commits nothing, and a run that finishes without exclusivity does not report success. If the store cannot be reached, `verify()` rests on the local deadline alone; it never extends a lease.

   **What this does not do `[FACT]`:** it cannot stop code that cannot be interrupted (a blocking thread call, or a worker that swallows cancellation and keeps going), and it cannot undo an external side effect already performed. A run that does not confirm a stop within the grace period is reported as `claim_lost` with `claim_stopped: false`, is kept referenced until it ends, and is fenced. Side-effect idempotency remains DEBT-015 sub-item (7) and is out of scope.

5. **Fail closed.** In `host` scope, if exclusivity cannot be established or stored, the run is refused (`claim_failure == "claim_unavailable"`). An operator who chose `host` asked for exclusivity; running without it would defeat that choice.
6. **Governance.** No new authority boundary or autonomous side effect: the guard can only refuse. It is runtime-internal and does not call the GovernanceKernel.
7. **Observability.** Refusals and lost claims are events. Routine acquire/release are not: they are already represented by the workflow start/complete events carrying the same `instance_id`.
8. **Diff discipline.** `execute()` wraps its single `_run` call; `resume()` keeps its original body verbatim as `_resume_from_checkpoint` behind a thin guarded wrapper. No block is re-indented.

9. **Invalid instance ids and the never-raise contract** (owner finding of Nov 23, 2026). Every error the guard raises derives from `ClaimError`, and `WorkflowRuntime` maps all of them to a failed `WorkflowResult` (`claim_failure` in `invalid_instance_id`, `instance_busy`, `claim_unavailable`, `claim_lost`) with an event. An id must be a non-empty `str` of at most 256 characters without a NUL; anything else is `InvalidInstanceIdError` (still a `ValueError`) and `resume("")`, `resume(None)` or an oversized id returns a failed result instead of raising.

## 5. Alternatives considered

- **PR #81's per-instance, reference-counted `asyncio.Lock` inside `WorkflowRuntime`** (closed). In-process only, so it cannot satisfy R2; it waits (a queue per id); it re-indented large blocks (+676/−201 across 4 files, including unrelated `watchdog` changes). Rejected; its tests' intent is kept.
- **Waiting/serialising instead of rejecting.** A second `resume()` would block for the duration of a long run, holding a caller (an API request) and growing a waiter queue. Rejecting gives the caller an explicit, immediate answer. `[INFER]` if the owner prefers waiting for the in-process case it is a small change, see D-2.
- **OS advisory file locks.** Auto-release on death is attractive, but one lock file per `instance_id` accumulates without bound (every `execute()` mints a new id), deleting after unlock has a known inode race, and Windows needs a different API. Rejected.
- **PID/liveness probing for stale claims.** Unsafe on Windows (above) and wrong across PID reuse. Rejected.
- **A claims table inside the `EventStream` schema.** Couples claim traffic to the audit store and its migration path. Rejected in favour of a small separate file, `.data/events/workflow_claims.db`.
- **Status quo (deferral).** Valid today because the race is unreachable; no longer wanted by the owner's Nov 21 instruction.

## 6. Test plan and evidence `[FACT]` (local; the CI result is recorded on the PR, not here)

`tests/test_workflow_instance_guard.py`, 77 tests:

- in-process: immediate rejection, independence of ids, release on exit/exception/cancellation, bounded registry, a 50-way storm with exactly one winner and no waiting;
- id validation: 8 unusable and 5 usable ids at the guard, and the same unusable ids through `WorkflowRuntime.resume()` in both scopes (a failed result, an event, no node run, never an exception);
- durable store with an injected clock: conflict with holder details, strictly increasing fencing tokens, a rejected acquire burns no token, expiry, stale holder cannot renew or release, `verify()` semantics, purge of crash leftovers, 16-way concurrent acquire with exactly one winner;
- `ClaimHandle.verify()`: fenced out by a newer claimant, the local deadline fences before anyone can take over, an unreachable store cannot extend a lease, `on_lost` runs once and synchronously;
- through the real `WorkflowRuntime`: the race reproduced without the guard (5 concurrent resumes run the node 5 times) and exactly once with it; a live `execute()` refuses a resume; `host` fails closed;
- **lost-claim enforcement, with workers that do not cooperate:** a worker that ignores the token is stopped; with a worker that swallows cancellation **and then succeeds**, node b never starts (only the token check stands in the way); a failed node is not retried; a worker that swallows cancellation outright is reported `stopped: false`, kept referenced, drained when it ends, and fenced (no checkpoint); a holder whose heartbeat is starved is fenced by its own deadline; a holder fenced out by a newer claimant commits nothing and the newer claimant is undisturbed; a run that finishes without exclusivity does not report success; cancelling the caller stops the run and releases the claim;
- **two real processes:** a child holds the claim, the parent is refused (naming the child's PID), the lease survives past its TTL because of the child's heartbeat, the child is hard-killed, and the parent acquires once the lease expires.

Mutation check: 17 deliberate defects (rejection, durable conflict, heartbeat, release, registry cleanup, task cancel, token cancel, checkpoint fence, final fence, local deadline, store verification, id validation, error mapping, caller-cancel token, token advance, synchronous `on_lost`, observed stop), each caught by the suite. Two survivors found along the way (token cancel not covered, caller-cancel token not covered) were test gaps, now closed; one mutation that made a test hang was fixed so a failing test cannot hang the suite.

Full suite in a sandbox without `sentence-transformers`: pristine `main` `ef1351f` 2,374 passed / 8 failed; this branch 2,451 passed / the **same** 8 failed (all in `tests/core/sandbox/test_namespace_backend.py`, which needs Linux namespaces and root) — no regression. Real start-up: the actual `main.py` was booted from an isolated copy of the tree in `host` scope; with the real API token, `/health` answered 200 (401 without it), one real `POST /query` and four concurrent ones each returned 200, each took and released a durable claim (epoch 0 to 5, no row left behind), with no guard rejection and no traceback. That boot is a manual verification, not a CI test.

## 7. Compatibility, migration, rollback

- Default scope `process` changes nothing observable except that a duplicate concurrent run of one id is refused, which no production path can currently produce.
- New settings (all optional): `runtime.workflow_claim_scope`, `runtime.workflow_claim_db_path`, `runtime.workflow_claim_lease_s`. No schema change to existing stores; the claims file is created only in `host` scope.
- `WorkflowRuntime(..., instance_guard=None)` keeps existing call sites valid.
- Rollback: revert the change; `host` scope leaves only a small standalone file that can be deleted.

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
| D-3 | 60 s lease, renewed every 20 s | **Conditional.** The condition was not spelled out in the owner's message; it is read here as "acceptable once lease loss is enforceable" (§4.4, §10 item 1). **To be confirmed by the owner.** |
| D-4 | Keep DEBT-028 OPEN until a production `resume()` caller exists and is verified | **Accepted** |

## 10. Implementation acceptance: the owner's five pre-merge requirements

No merge is authorized. Status as of this revision:

| # | Requirement | Status |
|---|---|---|
| 1 | Resolve the host-lease-loss overlap risk | **Implemented and verified locally** (§4.4, §6). Residual limits are stated in §4.4 and are not claimed to be solved. CI result pending. |
| 2 | Correct invalid-instance-id handling, with an integration test | **Done and verified locally** (§4.9; 12 integration cases through `resume()`: 6 unusable ids in each of 2 scopes). CI result pending. |
| 3 | End-to-end `main.py` start-up verification | **Verified locally by a manual boot in an isolated tree** (§6). Not a CI test. |
| 4 | A real cross-process host-scope test on Windows | **NOT VERIFIED.** A `workflow-claim-windows` CI job that runs the guard tests, including the real two-process kill test, was added; it has not run on Windows. |
| 5 | Fresh verification of the exact PR head and all required CI checks | **NOT DONE.** This revision was made without GitHub access (the token had expired), so it has not been pushed and no CI has run on it. |

DEBT-028 stays OPEN (D-4). The guard must be present before or with the first production `resume()` caller, and that caller must be verified before the debt closes.