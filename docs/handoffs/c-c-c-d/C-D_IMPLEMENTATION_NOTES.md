# C-d implementation notes (design sketch, code-site map, test plan)

Status: **PROPOSED** (nothing of C-d exists in code). Companion to `handoff.md` in this directory. Authority: the study (`docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md`) §9.3–9.5, §11, §13, §21 and the C-b design (`docs/handoffs/c-b-v25/C-B_DESIGN_V2.5.md`) §16, §19. If this file and the study disagree, the study wins; correct this file.

## 1. Code-site map (branch `feat/c-c-c-d-native-cancellation-dec2026` @ `9579a6a4`; line numbers will shift)

`core/workflow/runtime.py` (check the file's line endings before editing; preserve them):

| Line | What |
|---|---|
| 386 | `self._unstopped_runs: set` — owner-held registry of runs that did not confirm stop (precedent for retaining ABANDONED watchdogs) |
| 418 | `execute()` (public) · 741 `_run_host_claimed()` (host-claim wrapper; already cancels the token when the caller is cancelled — a workaround for the old swallowing worker; keep, do not regress `tests/test_workflow_instance_guard.py` and the Windows claim job) |
| 812 | `_run()` — the C-d target |
| 845 / 856 / 880 | `execution_registry.create(...)` / `GraphExecutionWatchdog(...)` / `watchdog.start()` |
| 885–886 | **site 1** validation failure: `_total_failures += 1; await watchdog.stop()` |
| 926–935 | existing `except asyncio.CancelledError` inside the `_execute_from` try: counts the cancellation as a **failure** (wrong, D-05) and calls `_finalize_cancelled`; covers only a cancel during `_execute_from` |
| 937–938 | **site 2** unexpected `_execute_from` exception: `_total_failures += 1; await watchdog.stop()` |
| 1001–1044 | **site 3** normal end: root status, `execution.completed|failed` (1010), `await watchdog.stop()` (1020), `workflow.completed` (1044) |
| 1054 | `_finalize_cancelled()` (stops the watchdog, root → CANCELLED) — replace/extend |
| 1067 | `_execute_from()` |
| 1340 | `stats()` — add a cancellation counter |

`core/runtime/execution_graph.py`: registry `events()` (~183) — add a completion signal; `ExecutionGraph.update()` and node statuses (read them: RUNNING/RETRYING/… and terminal states). `interface/api.py` ~271–289: the SSE route that consumes `events()`. `main.py`: shutdown path with `drain_audit` (S2 hook); `tests/test_main_shutdown_e2e.py` shows how to e2e-test shutdown.

## 2. Proposed shape of `_run()`

```text
graph/budget/token/monitor/watchdog created as today
progress = _Terminal()            # records: watchdog_stopped, root_terminal_emitted, workflow_completed_emitted
try:
    <existing body, with these changes>
      - remove the inner `except CancelledError` + _finalize_cancelled (superseded by the outer handler)
      - each of the three `await watchdog.stop()` -> `await self._stop_watchdog(watchdog, progress)`
        (records the WatchdogStopOutcome; retains an ABANDONED watchdog in an owner-held collection)
      - set progress.workflow_completed_emitted right after the `workflow.completed` emission
except asyncio.CancelledError:
    await self._finalize_native_cancellation(graph, monitor, watchdog, progress, ...)   # bounded; a SECOND cancel propagates at once
    raise
finally:
    registry completion signal (subscribers end) — independent of any broadcast succeeding
```
`_finalize_native_cancellation` (idempotent, best-effort, bounded, never replaces the cancellation):
1. stop the watchdog if not yet stopped (`stop()` is bounded by `stop_timeout + cancel_grace`; keep the outcome; retain ABANDONED);
2. **monotonic** graph finalization (study §9.5): root and *active* nodes → CANCELLED; COMPLETED/FAILED/CANCELLED never downgraded (this is local to the finalizer; the general `update()` guard is C-g);
3. emit `execution.cancelled` and `workflow.completed{success:false, cancelled:true, ...}` unless already emitted (D-10); a cancel arriving **after** `execution.completed` keeps COMPLETED and records the cancellation (D-09) — confirm the exact `success`/`cancelled` fields from study §9.5/D-09/D-10 and T-R14;
4. count `total_cancellations`, **not** `_total_failures` (D-05); expose it in `stats()`.

## 3. Subscribers (study §21.2 B)
`events()` must terminate when the execution ends even if no terminal event was persisted or broadcast (e.g. the event store failed or hung). Add a registry completion signal set from the `finally`; `events()` drains then ends; the SSE route needs no change if it simply iterates `events()` (verify). Tests T-E1–T-E3 (a: broadcast fails, b: nothing persisted, c: real HTTP subscriber ends within a bound).

## 4. Retention + S2 (C-b design §16, Q-B14 decided as S2)
- `WorkflowRuntime` keeps every watchdog whose `stop()` returned `TIMED_OUT` (ABANDONED) in an owner-held collection (like `_unstopped_runs`), with a read-only accessor.
- `async def shutdown_abandoned(wait_s)`: wait up to `wait_s` for ABANDONED watchdogs to reach STOPPED (poll `state`), log ERROR listing the rest, return them.
- `main.py` shutdown: after the existing shutdown awaits, call it; if any remain → log CRITICAL, flush, and **terminate the process explicitly** (`os._exit(code)` behind a small injectable function for tests). An e2e subprocess test with a cancel-suppressing child must show exit within a bound instead of an `asyncio.run()` hang (F-06).

## 5. Test plan (files; IDs from the study §13 and the C-b design §20)
- `tests/test_workflow_cancellation.py`: T-R2, T-R3 (no retry / no error branch after a native cancel), T-R7–T-R13, T-R14 (monotonic finalization), T-R15 (+`worker.cancelled`); cancellation at each await: before `watchdog.start()`, in each of the three sites, after `execution.completed`.
- `tests/test_graph_watchdog_cancel.py`: T-G1–T-G4 (watchdog stopped at every cancellation point; repeated cancel bounded).
- registry/SSE tests: T-E1–T-E3. Orchestrator: T-V1. Call sites: **T-B25** (three sites × cooperative and non-cooperative child).
- S2: retention test, `shutdown_abandoned` unit tests, e2e shutdown test.
- Production mutation check for C-c and C-d + committed reproducible evidence (pattern: `docs/handoffs/c-b-v25/production-evidence/`). Include mutations such as: cancellation counted as failure; finalizer skipped at one await; watchdog not stopped on cancel; `workflow.completed` without `cancelled`; non-monotonic downgrade; subscriber termination depends on broadcast; abandoned watchdog dropped; S2 not invoked.

## 6. Pitfalls
- Do not count a cancellation as a failure; do not retry after it; the cancellation must be re-raised after finalization.
- The finalizer must be bounded and idempotent; a second cancellation propagates at once.
- Keep each file's line endings; `core/workers/base.py` is mixed.
- Existing tests that use `_total_failures` for cancelled runs (search before changing) and host-claim/instance-guard tests must keep passing.
- Push after every commit (the sandbox can be reset).
