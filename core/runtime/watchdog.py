"""Execution watchdog that observes graph progress and cancels canonically.

DEBT-016 / ADR-KERNEL-02: this watchdog used to detect a stalled node and
only ever *record* that fact (`ExecutionStatus.STALLED`), with no bounded
recovery attempt and no path to actually cancel because of a stall — it
would cancel only via the unrelated hard-ceiling check. That meant a
genuinely stuck workflow (the K4.2 default execution path, live since Aug
28, 2026) could sit "stalled" indefinitely until its full hard ceiling
elapsed, while the model-router-facing watchdog
(core/runtime/execution_watchdog.py) already granted a bounded extension
and then gave up correctly. Both watchdogs now share the exact same
decision core (core/runtime/watchdog_decision.py); this module supplies a
synchronous, per-poll-tick adapter over the graph so that shared logic can
run without changing its "pure function, no I/O" contract.

Scope note: the decision (extend vs. give up) is evaluated once per poll
tick for the execution as a whole, against the single `ExecutionBudget`
`WorkflowRuntime.execute()` already constructs for the whole workflow run
— it is not fragmented per node. Per-node `STALLED`/`RECOVERING` status
recording (for the execution-inspection UI) still happens per active node,
unchanged in spirit from before; what's new is that the underlying
decision now actually tries bounded recovery and can actually cancel.
"""

import asyncio
import enum
import logging
import math
import time
from typing import Optional

from core.runtime.cancellation import CancellationToken
from core.runtime.execution_budget import ExecutionBudget
from core.runtime.execution_graph import ExecutionGraph, ExecutionStatus
from core.runtime.progress import ProgressMonitor
from core.runtime.watchdog_decision import CancelReason, WatchdogVerdict, decide

logger = logging.getLogger("ocbrain.runtime.graph_watchdog")

# C-b supervised stop (design v2.5). Defaults are PROVISIONAL (Q-B9): stop() allows
# `stop_timeout` for a cooperative end after the first cancel(), then `cancel_grace`
# after one escalating cancel() before it stops waiting. Both are *minimums* (never
# taken early; may be late if the event loop is slow or blocked).
DEFAULT_STOP_TIMEOUT_S = 1.0
DEFAULT_CANCEL_GRACE_S = 1.0
# PROVISIONAL upper bound for stop_timeout + cancel_grace (Q-B9, to be settled after the
# cancellation-latency measurement T-B45). Must stay >= the sum of the defaults above.
MAX_STOP_ENVELOPE_S = 10.0


class WatchdogState(str, enum.Enum):
    """Lifecycle of the watchdog's own child task (design v2.5 section 6)."""

    IDLE = "IDLE"            # never started; nothing owned
    RUNNING = "RUNNING"      # child owned, no stop requested
    STOPPING = "STOPPING"    # first cancel() issued; deadlines and two timers armed
    ABANDONED = "ABANDONED"  # supervision exhausted; the child MAY STILL BE PENDING
    STOPPED = "STOPPED"      # finalization committed (or NOT_STARTED recorded)


class WatchdogStopOutcome(str, enum.Enum):
    """Sticky result of stop(); never None once stop() returns."""

    STOPPED = "stopped"          # the child ended (returned or was cancelled)
    CHILD_ERROR = "child_error"  # the child ended with an exception (recorded, never raised by stop())
    TIMED_OUT = "timed_out"      # supervision expired; the child was abandoned (it may still end later)
    NOT_STARTED = "not_started"  # stop() on a watchdog that was never started


def _validate_seconds(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number of seconds, got {type(value).__name__}")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return value


# The one verdict that should write a fresh graph touch: the instant an
# extension is actually granted. Writing again on every subsequent
# RECOVERING tick (still inside that same grace period) would repeatedly
# touch node.updated_at -- exactly the signal _GraphProgressSignal reads --
# letting the watchdog's own diagnostic writes perpetually look like fresh
# progress and mask a genuine stall indefinitely. One write per grant is
# enough: the persisted RECOVERING status already answers "what's going on"
# for anyone polling the graph/API in between.
_WRITES_RECOVERY_EVENT = (WatchdogVerdict.EXTENDED,)


class _GraphProgressSignal:
    """Synchronous, already-resolved ProgressSignal (see
    watchdog_decision.py) computed from one graph snapshot.

    Built fresh each poll tick from `await graph.snapshot()` so the shared
    `decide()` function can stay a plain, I/O-free, synchronously callable
    function — the async graph read happens once, here, before decide() is
    called, not inside it.

    "Progress" is aggregated across every currently-active (RUNNING) node
    via whichever was touched most recently: the workflow as a whole has
    shown a sign of life if any active node has, and the relevant
    staleness clock is however long it's been since the *most recent* of
    those updates — one node quietly finishing its step keeps the whole
    execution looking alive, which matches how a human watching the graph
    would judge it.

    Deliberately keyed on `updated_at`, not `last_progress_at`: nothing in
    production calls `ProgressMonitor.report_progress()` on this
    (graph-aware) path today — only `record_status()` /
    `record_completion()` / `record_failure()`, none of which touch
    `last_progress_at` (see core/runtime/execution_graph.py `update()`).
    Keying on `last_progress_at` here would mean `has_progressed()` is
    always False and every execution gets treated as "never progressed,"
    which `decide()` expires at `startup_deadline_s` (10s) regardless of
    whether real work is happening — a severe, silent regression this
    module's own tests (see tests/test_execution_inspection.py) exist to
    catch. `updated_at` is the correct broader "activity" signal for this
    adapter, analogous to `progress_monitor.ProgressMonitor`'s
    activity/progress distinction but drawn the other way for this domain:
    a workflow node's mere status touch is meaningful sign-of-life here,
    where a raw LLM keepalive chunk is deliberately not meaningful there.
    """

    def __init__(self, active_nodes: list[dict], wall_now: float) -> None:
        touch_times = [n["updated_at"] for n in active_nodes if n.get("updated_at")]
        self._last_touch_at: Optional[float] = max(touch_times) if touch_times else None
        self._wall_now = wall_now

    def has_progressed(self) -> bool:
        return self._last_touch_at is not None

    def since_last_progress_s(self) -> float:
        if self._last_touch_at is None:
            return 0.0
        return max(0.0, self._wall_now - self._last_touch_at)

    def is_actively_progressing(self) -> bool:
        # No sub-second "currently mid-update" signal exists at the graph
        # level (unlike progress_monitor.ProgressMonitor's PROGRESSING
        # state, which is set the instant a chunk arrives). Approximating
        # "recent enough to call it active" as "updated within the last
        # poll tick" is deliberately conservative — it only affects the
        # cosmetic HEALTHY vs. SLOW_BUT_PROGRESSING verdict, never
        # should_cancel, so imprecision here has no safety consequence.
        return self.since_last_progress_s() <= 1.5


class GraphExecutionWatchdog:
    """Supervises one ExecutionGraph (all its nodes) against one shared
    ExecutionBudget for the lifetime of one workflow execution.

    Renamed from `ExecutionWatchdog` (DEBT-016 / ADR-KERNEL-02): the
    model-router-facing watchdog (core/runtime/execution_watchdog.py) also
    defines a class literally named `ExecutionWatchdog`. The two were never
    import-ambiguous (different modules), but the identical name was
    exactly the kind of "duplicated authority, easy to confuse" pattern
    DEBT-016 called out. This is the only production/test call site
    (core/workflow/runtime.py, tests/test_execution_inspection.py); no
    compatibility alias is needed.

    C-b (design v2.5): ``stop()`` is a *supervised* stop -- one cooperative cancel(), at most one
    escalating cancel() after ``stop_timeout``, then it stops waiting after a further
    ``cancel_grace``. ABANDONED means supervision is exhausted, NOT that the child ended: asyncio
    cannot terminate a task that suppresses cancellation. The owner must retain an ABANDONED
    watchdog (otherwise its pending child can be garbage-collected) and must apply its own
    shutdown policy (``asyncio.run()`` waits for such a child without a timeout). The three
    ``WorkflowRuntime`` call sites are unchanged in C-b (limitation L-1; closed by C-d).
    """

    # C-b clock contract ("not-before", design v2.5 section 12): timers are installed at
    # deadline + TIMER_SLACK_S and every comparison is a strict `loop.time() >= deadline`, so a
    # phase is never taken before its deadline even though asyncio may run a timer up to one
    # clock resolution early. It may be taken LATE (slack + event-loop latency; unbounded if the
    # loop is blocked) -- the deadlines are minimums, not guarantees of promptness.
    TIMER_SLACK_S: float = time.get_clock_info("monotonic").resolution + 0.001
    # F-14: with stop_timeout == 0 the escalating cancel() would land in the same loop turn as the
    # first one; asyncio coalesces them into ONE CancelledError delivery while cancelling() would
    # still read 2. The redundant call is therefore elided (the escalation phase is only marked).
    _ELIDE_ZERO_ESCALATION: bool = True

    def __init__(self, graph: ExecutionGraph, budget: ExecutionBudget,
                 cancellation_token: CancellationToken,
                 monitor: ProgressMonitor, *, interval_seconds: float = 1.0,
                 stop_timeout: float = DEFAULT_STOP_TIMEOUT_S,
                 cancel_grace: float = DEFAULT_CANCEL_GRACE_S) -> None:
        self.graph = graph
        self.budget = budget
        self.cancellation_token = cancellation_token
        self.monitor = monitor
        self.interval_seconds = max(0.05, interval_seconds)
        self.stop_timeout = _validate_seconds("stop_timeout", stop_timeout)
        self.cancel_grace = _validate_seconds("cancel_grace", cancel_grace)
        if self.stop_timeout + self.cancel_grace > MAX_STOP_ENVELOPE_S:
            raise ValueError(
                f"stop_timeout + cancel_grace must be <= {MAX_STOP_ENVELOPE_S}s "
                f"(got {self.stop_timeout + self.cancel_grace}s)")
        self._task: Optional[asyncio.Task] = None
        self.last_verdict: WatchdogVerdict = WatchdogVerdict.HEALTHY
        # Lifecycle / supervision state (instance attributes only; no module-level mutable state).
        self._state = WatchdogState.IDLE
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._cancel_requested = False
        self._escalated = False
        self._escalate_at: Optional[float] = None
        self._abandon_at: Optional[float] = None
        self._timers: list = []
        self._outcome: Optional[WatchdogStopOutcome] = None
        self._finalized = False
        self.task_result: Optional[str] = None            # "finished" | "cancelled" | "error"
        self.child_exception: Optional[BaseException] = None

    # ── read-only observability (no task, no event, no token) ──────────────────────────────────────
    @property
    def state(self) -> WatchdogState:
        return self._state

    @property
    def outcome(self) -> Optional[WatchdogStopOutcome]:
        return self._outcome

    @property
    def finalized(self) -> bool:
        return self._finalized

    # ── helpers ─────────────────────────────────────────────────────────────────────────────────────
    def _log(self, level: int, msg: str, *args) -> None:
        """Best-effort diagnostics. A logging failure (a broken handler, a failing ``repr``) must never
        alter the lifecycle: it can run before the finalization commit, inside timer callbacks and while
        a rollback is propagating the original exception (design sections 15 and 17)."""
        try:
            logger.log(level, msg, *args)
        except Exception:
            pass

    def _label(self) -> str:
        try:
            return str(self.graph.root.node_id)
        except Exception:
            return "?"

    def _check_loop(self) -> None:
        if self._state in (WatchdogState.RUNNING, WatchdogState.STOPPING, WatchdogState.ABANDONED) \
                and asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("GraphExecutionWatchdog is bound to another event loop")

    def _due(self, when: float) -> bool:
        return self._loop.time() >= when

    def _cancel_timers(self) -> None:
        handles, self._timers = self._timers, []
        for handle in handles:
            try:
                handle.cancel()
            except Exception as exc:   # an inert leftover handle only calls the idempotent _advance()
                self._log(logging.ERROR, "graph.watchdog.timer_cancel_failed execution=%s error=%r", self._label(), exc)

    # ── start() ─────────────────────────────────────────────────────────────────────────────────────
    def start(self) -> None:
        """Start the supervision child task. Single use; must run inside an event loop."""
        if self._state is not WatchdogState.IDLE:
            raise RuntimeError("GraphExecutionWatchdog is single-use: start() requires the IDLE state")
        loop = asyncio.get_running_loop()          # RuntimeError (no mutation yet) without a running loop
        # State and loop are set BEFORE the task exists: an eager task factory may run the child's
        # first segment inside create_task(), before `_task` is assigned.
        self._loop = loop
        self._state = WatchdogState.RUNNING
        coro = None
        try:
            coro = self._run()
            task = loop.create_task(coro)
        except BaseException:
            if coro is not None:
                try:
                    coro.close()
                except Exception:
                    pass
            self._state, self._loop, self._task = WatchdogState.IDLE, None, None
            raise
        self._task = task                           # ownership begins here
        task.add_done_callback(self._on_done)

    def _on_done(self, task: asyncio.Task) -> None:
        try:
            self._finalize(task)
        except Exception as exc:                    # the done-callback never raises Exception
            self._log(logging.ERROR, "graph.watchdog.finalizer_failed execution=%s error=%r", self._label(), exc)

    # ── finalizer: two stages, one commit point, never raises Exception ─────────────────────────────
    def _finalize(self, task: asyncio.Task) -> None:
        if self._finalized or task is not self._task:
            return
        if not task.done():
            self._log(logging.ERROR, "graph.watchdog.finalize_on_pending_task execution=%s", self._label())
            return
        if self.task_result is None:                # stage 1: classification; retrieval at most once
            try:
                if task.cancelled():
                    result, exc = "cancelled", None
                else:
                    exc = task.exception()
                    result = "finished" if exc is None else "error"
            except asyncio.CancelledError:
                result, exc = "cancelled", None
            except Exception as retrieval_error:    # retrieval itself failed: recorded, never lost
                result, exc = "error", retrieval_error
                self._log(logging.ERROR, "graph.watchdog.exception_retrieval_failed execution=%s error=%r",
                             self._label(), retrieval_error)
            self.task_result, self.child_exception = result, exc
        self._cancel_timers()                       # stage 2: commit (assignments + guarded timer cancels)
        if self._outcome is None:
            self._outcome = (WatchdogStopOutcome.CHILD_ERROR if self.task_result == "error"
                             else WatchdogStopOutcome.STOPPED)
        self._task, self._loop, self._state = None, None, WatchdogState.STOPPED
        self._finalized = True                      # LAST
        if self.task_result == "error":
            self._log(logging.WARNING, "graph.watchdog.child_failed execution=%s error=%r",
                           self._label(), self.child_exception)

    # ── _advance(): await-free, idempotent, never raises Exception ──────────────────────────────────
    def _advance(self) -> None:
        if self._finalized:
            return
        task = self._task
        if task is None:
            return
        if task.done():                             # completion wins over everything below
            self._finalize(task)
            return
        if not self._cancel_requested:
            return
        if not self._escalated and self._due(self._escalate_at):
            self._escalated = True                  # "attempt made": set BEFORE the call, never retried
            if self.stop_timeout == 0 and self._ELIDE_ZERO_ESCALATION:
                pass                                # F-14: see the class comment above
            else:
                try:
                    task.cancel()
                except Exception as exc:
                    self._log(logging.ERROR, "graph.watchdog.escalation_cancel_failed execution=%s error=%r",
                                 self._label(), exc)
        if self._state is WatchdogState.STOPPING and self._due(self._abandon_at):
            self._state = WatchdogState.ABANDONED
            self._outcome = WatchdogStopOutcome.TIMED_OUT
            self._cancel_timers()
            self._log(logging.ERROR, 
                "graph.watchdog.abandoned execution=%s stop_timeout=%.3fs cancel_grace=%.3fs -- the "
                "child task may still be pending (cancellation is cooperative)",
                self._label(), self.stop_timeout, self.cancel_grace)

    # ── transactional supervision setup ─────────────────────────────────────────────────────────────
    def _request_stop(self, loop: asyncio.AbstractEventLoop, task: asyncio.Task) -> None:
        escalate_at = loop.time() + self.stop_timeout
        abandon_at = escalate_at + self.cancel_grace
        if not (math.isfinite(escalate_at) and math.isfinite(abandon_at)):
            raise RuntimeError("non-finite computed deadline")       # nothing mutated yet
        handles: list = []
        try:
            handles.append(loop.call_at(escalate_at + self.TIMER_SLACK_S, self._advance))
            handles.append(loop.call_at(abandon_at + self.TIMER_SLACK_S, self._advance))
            task.cancel()                           # the irrevocable step goes LAST
        except BaseException:
            for handle in handles:
                try:
                    handle.cancel()
                except Exception as exc:
                    self._log(logging.ERROR, "graph.watchdog.rollback_timer_cancel_failed execution=%s error=%r",
                                 self._label(), exc)
            raise                                   # state stays RUNNING; nothing recorded as requested
        self._timers = handles                      # commit: assignments only
        self._escalate_at, self._abandon_at = escalate_at, abandon_at
        self._cancel_requested = True
        self._state = WatchdogState.STOPPING

    # ── stop() ──────────────────────────────────────────────────────────────────────────────────────
    async def stop(self) -> WatchdogStopOutcome:
        """Ask the child to end; escalate once; stop waiting after ``stop_timeout + cancel_grace``.

        Returns the sticky outcome (never None). It never raises the child's exception and never
        claims the child is gone: ``TIMED_OUT`` means the child was abandoned and MAY STILL BE
        PENDING (it is still owned and is finalized if it ever ends). Supervision needs a live
        owner event loop (deadlines are minimums, not hard real time). A caller's own
        ``CancelledError`` propagates unchanged and supervision continues without it.
        """
        self._check_loop()
        if self._state is WatchdogState.IDLE:
            self._state, self._outcome = WatchdogState.STOPPED, WatchdogStopOutcome.NOT_STARTED
            return self._outcome
        if self._state is WatchdogState.STOPPED:
            return self._outcome
        task = self._task
        if task is None:
            raise RuntimeError("stop() was called while start() is still executing")
        if task is asyncio.current_task():
            raise RuntimeError("stop() must not be called from the watchdog's own task")
        loop = self._loop
        self._advance()                             # reconcile BEFORE any wait: finalize a done child, advance overdue phases
        if self._state is WatchdogState.RUNNING:    # child still pending and no request yet
            self._request_stop(loop, task)
            self._advance()                         # zero-valued phases are due immediately
        while self._state is WatchdogState.STOPPING:
            remaining = (self._abandon_at + self.TIMER_SLACK_S) - loop.time()
            if remaining > 0:
                await asyncio.wait({task}, timeout=remaining)   # never raises the child's exception; never cancels it
            self._advance()
        return self._outcome

    async def inspect(self, now: Optional[float] = None) -> str:
        """Inspect the graph once; useful for tests and manual polling.

        `now` overrides the progress-staleness check below (wall-clock node
        timestamps). It does not override the hard-deadline check: the real
        ExecutionBudget (core/runtime/execution_budget.py, K4.4) measures
        elapsed time from its own `created_at` via time.monotonic() and has
        no fake-time injection hook.

        Returns the verdict's string value (e.g. "healthy", "stalled",
        "expired", "recovering", "extended") for backward-compatible
        callers/tests that check the returned string; `self.last_verdict`
        carries the typed `WatchdogVerdict` for new callers.
        """
        snapshot = await self.graph.snapshot()
        wall_now = time.time() if now is None else now
        # RUNNING and RECOVERING both count as "in flight" for watchdog
        # purposes: RECOVERING is the status this watchdog itself applies
        # (via record_recovery(), below) to a node currently riding out a
        # granted extension. Excluding it here would make a node invisible
        # to the very next poll tick right when it most needs continued
        # tracking -- found via test_watchdog_extends_then_eventually_
        # cancels_with_stall_reason during this change. WAITING/BLOCKED are
        # deliberately excluded: those are external, governance-held states
        # (e.g. awaiting human approval), not something this watchdog's
        # stall clock should race against.
        active = [node for node in snapshot["nodes"]
                  if node["status"] in (ExecutionStatus.RUNNING.value,
                                         ExecutionStatus.RECOVERING.value)]

        if not active:
            # Nothing running right now -- between nodes, or before the
            # first one has started. There is no "stall" to detect and no
            # startup window to police here (that concern belongs to the
            # node that's about to start, not this gap); only the
            # unconditional hard-deadline still applies.
            if self.budget.is_hard_expired():
                self.last_verdict = WatchdogVerdict.EXPIRED
                self.cancellation_token.cancel(f"execution {CancelReason.HARD_DEADLINE.value}")
                return "expired"
            self.last_verdict = WatchdogVerdict.HEALTHY
            return "idle"

        signal = _GraphProgressSignal(active, wall_now)
        decision = decide(self.budget, signal)
        self.last_verdict = decision.verdict

        if decision.should_cancel:
            reason = (decision.cancel_reason or CancelReason.HARD_DEADLINE).value
            for node in active:
                await self.monitor.record_failure(
                    node["node_id"], error=f"Execution cancelled: {reason}",
                    failure_type=reason,
                )
            self.cancellation_token.cancel(f"execution {reason}")
        elif decision.verdict in _WRITES_RECOVERY_EVENT:
            for node in active:
                await self.monitor.record_recovery(node["node_id"], action=decision.verdict.value)

        return decision.verdict.value

    async def _run(self) -> None:
        while not self.cancellation_token.is_cancelled:
            await asyncio.sleep(self.interval_seconds)
            state = await self.inspect()
            if state in (WatchdogVerdict.EXPIRED.value, WatchdogVerdict.STALLED.value):
                break
