"""Design-validation toy v2.5 (stdlib only; NOT repository code; ALGORITHM evidence only).

Implements the v2.5 normative lifecycle/supervision algorithm (handoff Annex A) so that F-01..F-13 can be exercised:
  _advance order  : finalized -> task None -> task.done() -> not cancel_requested -> escalate -> abandon     (F-01)
  stop() order    : reconcile via _advance() BEFORE any wait; transactional _request_stop(); wait only while STOPPING (F-02, F-08)
  clock contract  : Model B (not-before): timers at deadline+SLACK, strict `now >= deadline`; Model A selectable for comparison (F-03)
  finalizer       : stage 1 classify (retrieval at most once), stage 2 commit, `_finalized=True` LAST, never raises (F-07)
  start()         : state/loop set BEFORE task creation (eager-safe), coroutine closed on failure (F-09)
"""
import asyncio
import enum
import logging
import math
import time

log = logging.getLogger("toy.watchdog")
MAX_STOP_ENVELOPE_S = 120.0  # placeholder; Q-B9 is OPEN


class Out(enum.Enum):
    STOPPED = "stopped"
    CHILD_ERROR = "child_error"
    TIMED_OUT = "timed_out"
    NOT_STARTED = "not_started"


class St(enum.Enum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    ABANDONED = "ABANDONED"
    STOPPED = "STOPPED"


class CTask(asyncio.Task):
    """Counting task: lets tests count cancel()/exception() calls and inject faults."""
    cancel_calls = 0
    exception_calls = 0
    fail_cancel = None       # exception instance to raise from cancel()
    fail_exception = None    # exception instance to raise from exception()

    def cancel(self, msg=None):
        self.cancel_calls += 1
        self.cancel_times = getattr(self, "cancel_times", []) + [time.monotonic()]
        if self.fail_cancel is not None:
            raise self.fail_cancel
        return super().cancel(msg)

    def exception(self):
        self.exception_calls += 1
        if self.fail_exception is not None:
            raise self.fail_exception
        return super().exception()


def _cfg(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and >= 0")
    return value


class W:
    MODEL = "B"                                                    # "B" = not-before (recommended); "A" = early-tolerant
    TIMER_SLACK_S = time.get_clock_info("monotonic").resolution + 0.001                # resolution + 1 ms margin (>> ulp) against the equality/rounding edge
    ELIDE_ZERO_ESCALATION = True                                   # F-14: with stop_timeout == 0 the escalation cancel() would coalesce with the initial one
    CLOCK_RES = None                                               # Model A only; None -> use the loop's clock resolution

    def __init__(self, child_factory, *, stop_timeout=1.0, cancel_grace=1.0):
        self._child_factory = child_factory
        self.stop_timeout = _cfg("stop_timeout", stop_timeout)
        self.cancel_grace = _cfg("cancel_grace", cancel_grace)
        if self.stop_timeout + self.cancel_grace > MAX_STOP_ENVELOPE_S:
            raise ValueError("stop envelope exceeds MAX_STOP_ENVELOPE_S")
        self._state = St.IDLE
        self._task = None
        self._loop = None
        self._cancel_requested = False
        self._escalated = False
        self._escalate_at = None
        self._abandon_at = None
        self._timers = []
        self._outcome = None
        self._finalized = False
        self.task_result = None
        self.child_exception = None
        self.abandon_entries = 0       # test aid
        self.commit_count = 0          # test aid
        self.advance_calls = 0         # test aid
        self.abandon_time = None       # test aid

    # ---- read-only observability (F-11): no task, no event, no token ----
    state = property(lambda s: s._state)
    outcome = property(lambda s: s._outcome)
    finalized = property(lambda s: s._finalized)

    # ---- helpers ----
    def _log(self, level, msg, *args):
        try:
            log.log(level, msg, *args)
        except Exception:               # logging failure must never break the lifecycle
            pass

    def _res(self):
        return self.CLOCK_RES if self.CLOCK_RES is not None else getattr(self._loop, "_clock_resolution", 0.0)

    def _due(self, when):
        if self.MODEL == "B":
            return self._loop.time() >= when
        return self._loop.time() + self._res() >= when

    def _timer_at(self, deadline):
        return deadline + (self.TIMER_SLACK_S if self.MODEL == "B" else 0.0)

    def _check_loop(self):
        if self._state in (St.RUNNING, St.STOPPING, St.ABANDONED) and asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("watchdog is bound to another event loop")

    def _cancel_timers(self):
        handles, self._timers = self._timers, []
        for h in handles:
            try:
                h.cancel()
            except Exception as e:      # an inert leftover handle only calls the idempotent _advance()
                self._log(logging.ERROR, "timer cancel failed: %r", e)

    # ---- start() (F-09) ----
    def start(self):
        if self._state is not St.IDLE:
            raise RuntimeError("single-use: start() requires IDLE")
        loop = asyncio.get_running_loop()                         # RuntimeError (no mutation) without a running loop
        self._loop, self._state = loop, St.RUNNING                # BEFORE task creation: eager-safe
        coro = None
        try:
            coro = self._child_factory()
            task = loop.create_task(coro)
        except BaseException:
            if coro is not None:
                try:
                    coro.close()
                except Exception:
                    pass
            self._state, self._loop, self._task = St.IDLE, None, None
            raise
        self._task = task
        task.add_done_callback(self._on_done)

    def _on_done(self, task):
        try:
            self._finalize(task)
        except Exception as e:                                    # the callback wrapper never raises
            self._log(logging.ERROR, "finalizer raised unexpectedly: %r", e)

    # ---- finalizer (F-07): two stages, commit point, never raises ----
    def _finalize(self, task):
        if self._finalized or task is not self._task:
            return
        if not task.done():
            self._log(logging.ERROR, "finalize on a pending task: no-op")
            return
        if self.task_result is None:                              # stage 1: classification, retrieval at most once
            try:
                if task.cancelled():
                    res, exc = "cancelled", None
                else:
                    exc = task.exception()
                    res = "finished" if exc is None else "error"
            except asyncio.CancelledError:
                res, exc = "cancelled", None
            except Exception as e:                                # retrieval itself failed: diagnostic failure
                res, exc = "error", e
                self._log(logging.ERROR, "exception retrieval failed: %r", e)
            self.task_result, self.child_exception = res, exc
        self._cancel_timers()                                     # stage 2: commit; each guarded
        if self._outcome is None:
            self._outcome = Out.CHILD_ERROR if self.task_result == "error" else Out.STOPPED
        self._task, self._loop, self._state = None, None, St.STOPPED
        self._finalized = True                                    # LAST
        self.commit_count += 1
        if self.task_result == "error":
            self._log(logging.WARNING, "child failed: %r", self.child_exception)

    # ---- _advance (F-01): await-free, idempotent, never raises ----
    def _advance(self):
        self.advance_calls += 1
        if self._finalized:
            return
        task = self._task
        if task is None:
            return
        if task.done():                                           # completion wins over everything below (I8)
            self._finalize(task)
            return
        if not self._cancel_requested:
            return
        if not self._escalated and self._due(self._escalate_at):
            self._escalated = True                                # "one escalation attempt made": set BEFORE the call
            if self.stop_timeout == 0 and self.ELIDE_ZERO_ESCALATION:
                pass                                              # F-14: same-turn second cancel() = same single delivery, but cancelling() would read 2
            else:
                try:
                    task.cancel()
                except Exception as e:
                    self._log(logging.ERROR, "escalation cancel() raised: %r", e)
        if self._state is St.STOPPING and self._due(self._abandon_at):
            self._state, self._outcome = St.ABANDONED, Out.TIMED_OUT
            self.abandon_entries += 1
            self.abandon_time = time.monotonic()
            self._cancel_timers()
            self._log(logging.ERROR, "supervision expired: child abandoned (may still be pending)")

    # ---- transactional supervision setup (F-08) ----
    def _request_stop(self, loop, task):
        escalate_at = loop.time() + self.stop_timeout
        abandon_at = escalate_at + self.cancel_grace
        if not (math.isfinite(escalate_at) and math.isfinite(abandon_at)):
            raise RuntimeError("non-finite computed deadline")   # nothing mutated yet
        handles = []
        try:
            handles.append(loop.call_at(self._timer_at(escalate_at), self._advance))
            handles.append(loop.call_at(self._timer_at(abandon_at), self._advance))
            task.cancel()                                         # the irrevocable step goes last
        except BaseException:
            for h in handles:
                try:
                    h.cancel()
                except Exception as e:
                    self._log(logging.ERROR, "rollback timer cancel failed: %r", e)
            raise                                                 # state stays RUNNING; nothing recorded as requested
        self._timers = handles                                    # commit (assignments only)
        self._escalate_at, self._abandon_at = escalate_at, abandon_at
        self._cancel_requested, self._state = True, St.STOPPING

    # ---- stop() (F-02) ----
    async def stop(self):
        self._check_loop()
        if self._state is St.IDLE:
            self._state, self._outcome = St.STOPPED, Out.NOT_STARTED
            return self._outcome
        if self._state is St.STOPPED:
            return self._outcome
        task = self._task
        if task is None:
            raise RuntimeError("stop() called while start() is still executing")
        if task is asyncio.current_task():
            raise RuntimeError("stop() must not be called from the watchdog's own task")
        loop = self._loop
        self._advance()                                           # reconcile BEFORE any wait
        if self._state is St.RUNNING:
            self._request_stop(loop, task)
            self._advance()                                       # zero-valued phases are due immediately
        while self._state is St.STOPPING:
            remaining = self._timer_at(self._abandon_at) - loop.time()
            if remaining > 0:
                await asyncio.wait({task}, timeout=remaining)     # never raises the child's exception
            self._advance()
        return self._outcome
