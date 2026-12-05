"""Validation harness for toy_v25 (ALGORITHM evidence only; the toy is not the production class)."""
import asyncio
import gc
import logging
import math
import sys
import threading
import time
import traceback
import weakref

import toy_v25 as T
from toy_v25 import CTask, Out, St, W

PY = f"{sys.version_info.major}.{sys.version_info.minor}"
SCEN = []
RESULTS = []


class Cap(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def count(self, level, needle=""):
        return sum(1 for r in self.records if r.levelno == level and needle in r.getMessage())


class Ctx:
    def __init__(self):
        self.handler_calls = []
        self.cap = Cap()
        self.gates = []
        self.allow_handler = False

    def gate(self):
        e = asyncio.Event()
        self.gates.append(e)
        return e


def check(cond, msg="assertion failed"):
    if not cond:
        raise AssertionError(msg)


def scenario(tid, name, min_py=None, eager=False):
    def deco(fn):
        SCEN.append((tid, name, fn, min_py, eager))
        return fn
    return deco


# ---------------------------------------------------------------- children
def prompt():
    async def f():
        await asyncio.sleep(3600)
    return f


def held_cleanup(gin, grel, rec):
    async def f():
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            gin.set()
            try:
                await grel.wait()
                rec["cleanup"] = "completed"
            except asyncio.CancelledError:
                rec["cleanup"] = "interrupted by escalation"
                raise
    return f


def swallower(release, then_raise=False):
    async def f():
        while True:
            try:
                await release.wait()
                break
            except asyncio.CancelledError:
                pass
        if then_raise:
            raise RuntimeError("late failure")
    return f


def busy_swallower(release):
    """Suppresses cancellation and keeps the loop awake every 10 ms (realistic busy child): early timers fire only when the loop is awake."""
    async def f():
        while not release.is_set():
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                pass
    return f


def swallow_first(rec=None):
    async def f():
        first = True
        while True:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                if first:
                    first = False
                    continue
                raise
    return f


def raise_in_cleanup():
    async def f():
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            raise RuntimeError("cleanup failed")
    return f


def finish_when(gate, exc=None):
    async def f():
        await gate.wait()
        if exc:
            raise exc
        return "done"
    return f


def now():
    return time.monotonic()


class FailingCancelHandle:
    """Proxy returned by an injected call_at(): delegates everything except cancel(), which raises."""
    def __init__(self, real):
        self._real = real

    def cancel(self):
        raise OSError("timer cancel")

    def cancelled(self):
        return self._real.cancelled()

    def real_cancel(self):
        self._real.cancel()


async def started(factory, **kw):
    w = W(factory, **kw)
    w.start()
    await asyncio.sleep(0)
    return w, w._task


async def settle(n=3):
    for _ in range(n):
        await asyncio.sleep(0)


# ------------------------------------------------------------ invariants (state table v2.5)
def inv(w, loop=None):
    st = w._state
    if st is St.IDLE:
        check(w._task is None and w._loop is None and not w._cancel_requested and not w._escalated, "IDLE: flags/task/loop")
        check(w._escalate_at is None and w._abandon_at is None and not w._timers and w._outcome is None and not w._finalized, "IDLE: deadlines/timers/outcome")
    elif st is St.RUNNING:
        check(w._loop is not None and not w._cancel_requested and not w._escalated, "RUNNING: loop/flags")
        check(w._escalate_at is None and w._abandon_at is None and not w._timers and w._outcome is None and not w._finalized, "RUNNING: deadlines/timers/outcome")
    elif st is St.STOPPING:
        check(w._task is not None and w._loop is not None and w._cancel_requested, "STOPPING: owned task/loop/cancel")
        check(w._escalate_at is not None and w._abandon_at is not None and len(w._timers) == 2, "STOPPING: deadlines + two timers")
        check(w._outcome is None and not w._finalized, "STOPPING: outcome unset, not finalized")
    elif st is St.ABANDONED:
        check(w._task is not None and w._cancel_requested and w._escalated, "ABANDONED: task retained, cancel+escalation")
        check(w._outcome is Out.TIMED_OUT and not w._finalized and not w._timers, "ABANDONED: TIMED_OUT, unfinalized, timers released")
    elif st is St.STOPPED:
        check(w._task is None and w._loop is None and not w._timers, "STOPPED: task/loop/timers cleared")
        check(w._outcome is not None and (w._finalized or w._outcome is Out.NOT_STARTED), "STOPPED: outcome + (finalized or NOT_STARTED)")
    check(w.abandon_entries <= 1, "I11: at most one ABANDONED transition")


# ================================================================== scenarios
@scenario("T-B1", "prompt child; stop()")
async def _(ctx):
    w, t = await started(prompt(), stop_timeout=1, cancel_grace=1)
    check(await w.stop() is Out.STOPPED)
    check(w.state is St.STOPPED and w._task is None and not w._timers and t.cancelled())
    check(t.cancel_calls == 1 and t.exception_calls == 0 and w.commit_count == 1)
    inv(w)


@scenario("T-B2", "held cleanup; caller cancelled during the join (long bounds)")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    c = asyncio.create_task(w.stop())
    await gin.wait()
    c.cancel()
    await asyncio.gather(c, return_exceptions=True)
    check(c.cancelled() and c.cancelling() == 1, "caller cancelled, cancelling()==1")
    check(t.cancel_calls == 1 and w.state is St.STOPPING and w.outcome is None and w._task is t and len(w._timers) == 2)
    check("cleanup" not in rec, "cleanup uninterrupted")
    grel.set()
    await settle(5)
    check(w.state is St.STOPPED and rec["cleanup"] == "completed" and w.outcome is Out.STOPPED)
    inv(w)


@scenario("T-B3", "outer try/finally: await stop(), cancelled twice")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)

    async def outer():
        try:
            await asyncio.sleep(3600)
        finally:
            await w.stop()
    o = asyncio.create_task(outer())
    await settle()
    o.cancel()
    await gin.wait()
    o.cancel()
    await asyncio.gather(o, return_exceptions=True)
    check(o.cancelled() and o.cancelling() == 2, f"cancelling()=={o.cancelling()}")
    check(t.cancel_calls == 1 and "cleanup" not in rec)
    grel.set()
    await settle(5)
    check(w.state is St.STOPPED)


@scenario("T-B4", "cancel-suppressing child; small bounds -> TIMED_OUT, ABANDONED once")
async def _(ctx):
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.1, cancel_grace=0.1)
    t0 = now()
    out = await w.stop()
    el = now() - t0
    check(out is Out.TIMED_OUT and w.state is St.ABANDONED and w.abandon_entries == 1, f"{out} {w.state}")
    check(t.cancel_calls == 2, f"cancel_calls={t.cancel_calls}")
    check(el >= 0.2 - 1e-3, f"grace is a true minimum: elapsed {el:.4f}")
    check(el < 0.2 + 0.15, f"elapsed {el:.4f}")
    check(ctx.cap.count(logging.ERROR, "abandoned") == 1)
    check(await w.stop() is Out.TIMED_OUT and t.cancel_calls == 2, "later stop(): no cancel")
    inv(w)
    rel.set()
    await settle(5)
    check(w.state is St.STOPPED and w.outcome is Out.TIMED_OUT)


@scenario("T-B5", "3 concurrent callers; child swallows the first cancel only")
async def _(ctx):
    w, t = await started(swallow_first(), stop_timeout=0.1, cancel_grace=0.3)
    r = await asyncio.gather(w.stop(), w.stop(), w.stop())
    check(all(x is Out.STOPPED for x in r) and t.cancel_calls == 2 and w.commit_count == 1 and w.abandon_entries == 0, f"{r} {t.cancel_calls}")
    inv(w)


@scenario("T-B6", "2 concurrent callers; child held in cleanup")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    a, b = asyncio.create_task(w.stop()), asyncio.create_task(w.stop())
    await gin.wait()
    await asyncio.sleep(0.05)
    check(t.cancel_calls == 1 and "cleanup" not in rec)
    grel.set()
    r = await asyncio.gather(a, b)
    check(r == [Out.STOPPED, Out.STOPPED] and w.commit_count == 1)


@scenario("T-B7", "child raises in cleanup; and after TIMED_OUT")
async def _(ctx):
    w, t = await started(raise_in_cleanup(), stop_timeout=1, cancel_grace=1)
    check(await w.stop() is Out.CHILD_ERROR and t.exception_calls == 1 and w.task_result == "error" and isinstance(w.child_exception, RuntimeError))
    check(ctx.cap.count(logging.WARNING) == 1)
    rel = ctx.gate()
    w2, t2 = await started(swallower(rel, then_raise=True), stop_timeout=0.05, cancel_grace=0.05)
    check(await w2.stop() is Out.TIMED_OUT)
    rel.set()
    await settle(5)
    check(w2.state is St.STOPPED and w2.outcome is Out.TIMED_OUT and t2.exception_calls == 1 and w2.task_result == "error")


@scenario("T-B8", "already done child: returned / raised / cancelled")
async def _(ctx):
    for kind in ("returned", "raised", "cancelled"):
        gate = ctx.gate()
        gate.set()
        factory = finish_when(gate, RuntimeError("x") if kind == "raised" else None)
        w, t = await started(factory, stop_timeout=1, cancel_grace=1)
        if kind == "cancelled":
            w2, t2 = await started(prompt(), stop_timeout=1, cancel_grace=1)
            t2.cancel()
            await settle()
            w, t = w2, t2
        await settle(3)
        out = await w.stop()
        check(t.cancel_calls == (1 if kind == "cancelled" else 0) and not w._timers, kind)
        check(out is (Out.CHILD_ERROR if kind == "raised" else Out.STOPPED), f"{kind}: {out}")


@scenario("T-B9", "IDLE stop then start; double start; start after completion/stop")
async def _(ctx):
    w = W(prompt())
    check(await w.stop() is Out.NOT_STARTED and w.state is St.STOPPED)
    try:
        w.start()
        check(False, "start after IDLE stop must raise")
    except RuntimeError:
        pass
    check(w.state is St.STOPPED and w.outcome is Out.NOT_STARTED, "T-B27: sticky NOT_STARTED")
    w2 = W(prompt())
    w2.start()
    try:
        w2.start()
        check(False)
    except RuntimeError:
        pass
    check(w2.state is St.RUNNING)
    await w2.stop()
    try:
        w2.start()
        check(False)
    except RuntimeError:
        pass


@scenario("T-B14/T-B29", "abandoned child later returns / raises: finalization, retrieval, sticky TIMED_OUT, collectable")
async def _(ctx):
    for raise_ in (False, True):
        rel = ctx.gate()
        w, t = await started(swallower(rel, raise_), stop_timeout=0.05, cancel_grace=0.05)
        check(await w.stop() is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == 2)
        rel.set()
        await settle(5)
        check(w.state is St.STOPPED and w.outcome is Out.TIMED_OUT and w._task is None and not w._timers and t.exception_calls == 1 and t.cancel_calls == 2, f"raise={raise_}")
        check(w.task_result == ("error" if raise_ else "finished"))
        ref = weakref.ref(w)
        del w, t
        gc.collect()
        check(ref() is None, "watchdog collectable after completion")


@scenario("T-B15/T-B32", "late callers (white-box: timers cancelled, deadlines moved into the past); no extra scheduling turn")
async def _(ctx):
    loop = asyncio.get_running_loop()

    async def prepared(esc_delta, abn_delta, run_escalation_timer=False):
        rel = ctx.gate()
        if run_escalation_timer:
            w, t = await started(swallower(rel), stop_timeout=0.05, cancel_grace=30)
        else:
            w, t = await started(swallower(rel), stop_timeout=30, cancel_grace=30)
        c = asyncio.create_task(w.stop())
        await settle()
        c.cancel()                                       # the first caller is gone: only timers supervise
        await asyncio.gather(c, return_exceptions=True)
        if run_escalation_timer:
            await asyncio.sleep(0.12)                    # the escalation timer really runs
            check(w._escalated and t.cancel_calls == 2 and w.state is St.STOPPING)
        for h in w._timers:
            h.cancel()                                   # white-box: no timer callback will run
        base = loop.time()
        if esc_delta is not None:
            w._escalate_at = base + esc_delta
        w._abandon_at = base + abn_delta
        return w, t, rel

    # trace 1: escalation overdue, abandonment not yet due, escalation timer never ran
    w, t, rel = await prepared(-1.0, 0.3)
    e0, a0 = w._escalate_at, w._abandon_at
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.05)
    check(t.cancel_calls == 2 and w.state is St.STOPPING, f"escalation performed BEFORE waiting: cancel_calls={t.cancel_calls}")
    check(await c is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == 2 and (w._escalate_at, w._abandon_at) == (e0, a0), "then waited only for the remaining time")
    rel.set()
    await settle(5)
    # trace 2: both deadlines overdue: immediate; no scheduling turn granted
    w, t, rel = await prepared(-2.0, -1.0)
    flag = []
    loop.call_soon(flag.append, 1)
    out = await w.stop()
    check(not flag, "no scheduling turn granted to the child")
    check(out is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == 2, f"{out} {w.state} {t.cancel_calls}")
    rel.set()
    await settle(5)
    # trace 3: escalation already done by its timer; abandonment overdue but its timer has not executed
    w, t, rel = await prepared(None, -1.0, run_escalation_timer=True)
    flag = []
    loop.call_soon(flag.append, 1)
    out = await w.stop()
    check(not flag and out is Out.TIMED_OUT and t.cancel_calls == 2, f"no second escalation, no extra turn: {out} {t.cancel_calls}")
    inv(w)
    rel.set()
    await settle(5)
    # trace 5: concurrent callers observing the same deadline
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.1, cancel_grace=0.1)
    r = await asyncio.gather(w.stop(), w.stop(), w.stop())
    check(all(x is Out.TIMED_OUT for x in r) and w.abandon_entries == 1 and t.cancel_calls == 2, f"{r} {w.abandon_entries} {t.cancel_calls}")
    rel.set()
    await settle(5)


@scenario("T-B16", "task/timer accounting: no task created by stop(); <= 2 watchdog timers")
async def _(ctx):
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    before = set(asyncio.all_tasks())
    c = asyncio.ensure_future(w.stop())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    check(len(w._timers) <= 2)
    new = [x for x in asyncio.all_tasks() if x not in before and x is not c]
    check(not new, f"stop() created tasks: {new}")
    await c
    rel.set()
    await settle(5)


@scenario("T-B17/T-B31", "natural completion BEFORE the done callback, then stop() (F-01)")
async def _(ctx):
    gate = ctx.gate()
    w, t = await started(finish_when(gate), stop_timeout=1, cancel_grace=1)
    gate.set()
    await asyncio.sleep(0)                               # child completes in this turn; its done callbacks have NOT run yet
    check(t.done() and not w.finalized and w.state is St.RUNNING, "setup: done but callback pending")
    out = await w.stop()
    check(out is Out.STOPPED and t.cancel_calls == 0 and w.commit_count == 1 and not w._timers, f"{out} cancel_calls={t.cancel_calls}")
    check(w.task_result == "finished")
    await settle(5)
    check(w.commit_count == 1, "exactly one finalization")
    # cancellation-completion variant: completion by cancel lands before a second caller's decision
    w2, t2 = await started(prompt(), stop_timeout=1, cancel_grace=1)
    a = asyncio.create_task(w2.stop())
    await asyncio.sleep(0)                               # a requests stop; child's cancellation step is queued
    b = asyncio.create_task(w2.stop())                   # b is queued AFTER the child's step
    r = await asyncio.gather(a, b)
    check(r == [Out.STOPPED, Out.STOPPED] and t2.cancel_calls == 1 and w2.commit_count == 1, f"{r}")


@scenario("T-B18", "completion before / between / after the deadlines (wide margins)")
async def _(ctx):
    g = ctx.gate()
    w, t = await started(finish_when(g), stop_timeout=0.3, cancel_grace=0.3)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.01)
    check(t.cancel_calls == 1)                           # finish_when ignores nothing: cancel ends it
    check(await c is Out.STOPPED and not w._timers and t.cancel_calls == 1)
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.1, cancel_grace=0.4)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.25)                            # between the deadlines (escalated, not abandoned)
    rel.set()
    check(await c is Out.STOPPED and t.cancel_calls == 2 and w.abandon_entries == 0)
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    check(await w.stop() is Out.TIMED_OUT)
    await asyncio.sleep(0.25)
    rel.set()
    await settle(5)
    check(w.state is St.STOPPED and w.outcome is Out.TIMED_OUT and t.cancel_calls == 2 and w.abandon_entries == 1)


@scenario("T-B20", "configuration validation")
async def _(ctx):
    bad = [-1, float("nan"), float("inf"), True, "1", None, 1e9]
    for b in bad:
        for k in ("stop_timeout", "cancel_grace"):
            try:
                W(prompt(), **{k: b})
                check(False, f"{k}={b!r} accepted")
            except (TypeError, ValueError):
                pass
    try:
        W(prompt(), stop_timeout=T.MAX_STOP_ENVELOPE_S, cancel_grace=1)
        check(False, "envelope")
    except ValueError:
        pass
    W(prompt(), stop_timeout=0, cancel_grace=0)
    check(2.0 <= T.MAX_STOP_ENVELOPE_S, "MAX envelope accommodates the provisional 1.0 + 1.0 defaults")
    W(prompt())                                           # defaults construct


@scenario("T-B22", "non-finite computed deadline (patched loop.time)")
async def _(ctx):
    w, t = await started(prompt(), stop_timeout=1, cancel_grace=1)
    loop = asyncio.get_running_loop()
    real = loop.time
    loop.time = lambda: float("inf")
    try:
        try:
            await w.stop()
            check(False, "must raise")
        except RuntimeError:
            pass
    finally:
        loop.time = real
    check(w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers)
    inv(w)
    check(await w.stop() is Out.STOPPED)


@scenario("T-B23", "stop() immediately after start()")
async def _(ctx):
    ran = []

    async def body():
        ran.append(1)
        await asyncio.sleep(3600)
    w = W(body, stop_timeout=1, cancel_grace=1)
    w.start()
    t = w._task
    check(await w.stop() is Out.STOPPED and not ran and w.task_result == "cancelled" and t.cancel_calls == 1)


@scenario("T-B24", "child calls stop() on its own watchdog (I12)")
async def _(ctx):
    box = {}

    async def child():
        await asyncio.sleep(0)
        await box["w"].stop()
    w = W(child, stop_timeout=1, cancel_grace=1)
    box["w"] = w
    w.start()
    t = w._task
    await asyncio.sleep(0.05)
    check(w.state is St.STOPPED and w.outcome is Out.CHILD_ERROR and isinstance(w.child_exception, RuntimeError) and t.cancel_calls == 0)


@scenario("T-B26", "slow cleanup interrupted by escalation (documented as intended)")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=0.1, cancel_grace=0.5)
    check(await w.stop() is Out.STOPPED and rec["cleanup"] == "interrupted by escalation" and t.cancel_calls == 2)


@scenario("T-B28", "cleanup child, SOLE caller cancelled; supervision continues by timers (B2)")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=0.1, cancel_grace=0.2)
    c = asyncio.create_task(w.stop())
    await gin.wait()
    c.cancel()
    await asyncio.gather(c, return_exceptions=True)
    await asyncio.sleep(0.35)
    check(t.cancel_calls == 2 and rec["cleanup"] == "interrupted by escalation" and w.state is St.STOPPED and w.outcome is Out.STOPPED, f"(a) {t.cancel_calls} {rec} {w.state}")
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.1, cancel_grace=0.2)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.02)
    c.cancel()
    await asyncio.gather(c, return_exceptions=True)
    await asyncio.sleep(0.45)
    check(w.state is St.ABANDONED and w.outcome is Out.TIMED_OUT and t.cancel_calls == 2 and not w._timers, f"(b) {w.state} {t.cancel_calls}")
    rel.set()
    await settle(5)
    check(w.state is St.STOPPED and w.outcome is Out.TIMED_OUT)


@scenario("T-B33", "first call_at() fails: no state change, no cancellation")
async def _(ctx):
    w, t = await started(prompt(), stop_timeout=1, cancel_grace=1)
    loop = asyncio.get_running_loop()

    def boom(*a, **k):
        raise OSError("timer 1")
    loop.call_at = boom
    try:
        await w.stop()
        check(False)
    except OSError:
        pass
    finally:
        del loop.call_at
    check(w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers and w._escalate_at is None)
    inv(w)
    check(await w.stop() is Out.STOPPED)


@scenario("T-B34", "second call_at() fails: rollback of timer 1; rollback-cancel failure is inert")
async def _(ctx):
    for fail_rollback in (False, True):
        w, t = await started(prompt(), stop_timeout=5, cancel_grace=5)
        loop = asyncio.get_running_loop()
        real = loop.call_at
        made = []

        def flaky(when, cb, *a, **k):
            if getattr(cb, "__name__", "") != "_advance":
                return real(when, cb, *a, **k)
            if made:
                raise OSError("timer 2")
            h = real(when, cb, *a, **k)
            made.append(h)
            return FailingCancelHandle(h) if fail_rollback else h
        loop.call_at = flaky
        try:
            await w.stop()
            check(False)
        except OSError as e:
            check(str(e) == "timer 2")
        finally:
            del loop.call_at
        check(w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers, f"rb_fail={fail_rollback}")
        if not fail_rollback:
            check(made[0].cancelled(), "installed handle rolled back")
        else:
            check(ctx.cap.count(logging.ERROR, "rollback") >= 1)
        inv(w)
        if fail_rollback:
            check(not made[0].cancelled(), "the stale handle is still scheduled (rollback cancel failed) ...")
            await asyncio.sleep(0)
            made[0].cancel()                                       # test cleanup of the real handle
        check(await w.stop() is Out.STOPPED)


@scenario("T-B35", "initial task.cancel() fails: timers rolled back; never recorded as requested; retry works")
async def _(ctx):
    w, t = await started(prompt(), stop_timeout=5, cancel_grace=5)
    t.fail_cancel = OSError("cancel")
    try:
        await w.stop()
        check(False)
    except OSError:
        pass
    check(w.state is St.RUNNING and not w._cancel_requested and not w._timers and w._escalate_at is None, "no claimed request")
    inv(w)
    t.fail_cancel = None
    check(await w.stop() is Out.STOPPED and t.cancel_calls == 2, "retry (documented: cancel() was invoked twice in total)")


@scenario("T-B36", "finalizer fault injection: every operation that can fail")
async def _(ctx):
    # (a) exception retrieval fails
    gate = ctx.gate()
    w, t = await started(finish_when(gate, RuntimeError("c")), stop_timeout=1, cancel_grace=1)
    t.fail_exception = OSError("retrieval")
    gate.set()
    await settle(5)
    check(w.state is St.STOPPED and w.finalized and w.task_result == "error" and isinstance(w.child_exception, OSError) and w.outcome is Out.CHILD_ERROR)
    check(t.exception_calls == 1, "retrieval attempted once")
    inv(w)
    # (b) timer cancel fails during finalization
    w, t = await started(prompt(), stop_timeout=5, cancel_grace=5)
    loop = asyncio.get_running_loop()
    real_call_at = loop.call_at
    reals = []

    def proxying(when, cb, *a, **k):
        h = real_call_at(when, cb, *a, **k)
        if getattr(cb, "__name__", "") != "_advance":
            return h
        reals.append(h)
        return FailingCancelHandle(h)
    loop.call_at = proxying
    c = asyncio.create_task(w.stop())
    await settle()
    del loop.call_at
    out = await c
    for h in reals:
        h.cancel()                                                 # test cleanup of the real handles
    check(out is Out.STOPPED and w.state is St.STOPPED and w.finalized and not w._timers)
    check(ctx.cap.count(logging.ERROR, "timer cancel failed") >= 1)
    # (c) logging fails
    w, t = await started(finish_when(ctx.gate(), RuntimeError("c")), stop_timeout=1, cancel_grace=1)
    real = T.log.log
    T.log.log = lambda *a, **k: (_ for _ in ()).throw(OSError("log"))
    try:
        t.get_loop().call_soon(lambda: None)
        w._task.cancel()
        await settle(5)
    finally:
        T.log.log = real
    check(w.state is St.STOPPED and w.finalized)
    # (d) repeated / late callbacks and a partially completed finalization
    w, t = await started(prompt(), stop_timeout=1, cancel_grace=1)
    t.cancel()
    await asyncio.sleep(0)
    real_ct = w._cancel_timers
    calls = []

    def once_fatal():
        if not calls:
            calls.append(1)
            raise KeyboardInterrupt("simulated half-finalization")   # not an Exception: escapes the callback guard
        real_ct()
    w._cancel_timers = once_fatal
    try:
        w._finalize(t)
        check(False)
    except KeyboardInterrupt:
        pass
    check(not w.finalized and w.state is St.RUNNING and w.task_result == "cancelled", "partial: not claimed finalized; classification kept")
    n_exc = t.exception_calls
    w._advance()                                         # recovery: retry completes finalization
    check(w.finalized and w.state is St.STOPPED and w.commit_count == 1 and t.exception_calls == n_exc, "recovered without re-retrieval")
    w._finalize(t)
    w._on_done(t)
    check(w.commit_count == 1, "repeated/late callbacks are no-ops")
    inv(w)


@scenario("T-B38", "same-time completion vs timer callbacks: outcomes restricted to the documented set (no ordering asserted)")
async def _(ctx):
    seen = set()
    for i in range(40):
        gate = ctx.gate()
        w, t = await started(swallower(gate), stop_timeout=0.02, cancel_grace=0.02)
        c = asyncio.create_task(w.stop())
        await asyncio.sleep(0.04 + 0.0005 * (i % 10) + T.W.TIMER_SLACK_S - 0.0025)   # straddle the abandonment boundary
        gate.set()
        r = await c
        await settle(5)
        inv(w)
        check(r in (Out.STOPPED, Out.TIMED_OUT) and w.state is St.STOPPED and w.commit_count == 1)
        seen.add((r.value, w.outcome.value))
    ctx.note = sorted(seen)
    check(seen <= {("stopped", "stopped"), ("timed_out", "timed_out")}, f"{seen}")


@scenario("T-B40", "indefinitely pending abandoned child: ABANDONED, TIMED_OUT, retained, not finalized, observable")
async def _(ctx):
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    check(await w.stop() is Out.TIMED_OUT)
    await asyncio.sleep(0.3)
    check(w.state is St.ABANDONED and w.outcome is Out.TIMED_OUT and w._task is t and not t.done() and not w.finalized and not w._timers)
    check(w.task_result is None and w.child_exception is None, "no false completion claim")
    inv(w)
    rel.set()
    await settle(5)
    check(w.state is St.STOPPED)


@scenario("T-B42", "caller cancelled during asyncio.wait: propagates, no extra cancel, child not cancelled by the wait, timers stay active")
async def _(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    c = asyncio.create_task(w.stop())
    await gin.wait()
    c.cancel()
    try:
        await c
        check(False)
    except asyncio.CancelledError:
        pass
    check(c.cancelled() and t.cancel_calls == 1 and not t.done() and "cleanup" not in rec)
    check(len(w._timers) == 2 and not any(h.cancelled() for h in w._timers), "supervision stays armed")
    grel.set()
    await settle(5)


@scenario("T-B44", "wrong-loop / stopped lifecycle matrix incl. run_coroutine_threadsafe")
async def _(ctx):
    loop1 = asyncio.get_running_loop()
    loop2 = asyncio.new_event_loop()
    th = threading.Thread(target=loop2.run_forever, daemon=True)
    th.start()
    try:
        def foreign(coro_fn):
            return asyncio.run_coroutine_threadsafe(coro_fn(), loop2).result(5)

        async def probe(w):
            try:
                return await w.stop()
            except RuntimeError as e:
                return "RuntimeError"
        idle = W(prompt())
        check(await asyncio.get_running_loop().run_in_executor(None, lambda: foreign(lambda: probe(idle))) is Out.NOT_STARTED)
        rel = ctx.gate()
        w, t = await started(swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
        res = await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w)))
        check(res == "RuntimeError" and w.state is St.RUNNING and t.cancel_calls == 0, f"RUNNING from another loop: {res}")
        c = asyncio.create_task(w.stop())
        await asyncio.sleep(0.02)
        res = await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w)))
        check(res == "RuntimeError" and w.state is St.STOPPING, "STOPPING from another loop")
        await c
        check(w.state is St.ABANDONED)
        res = await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w)))
        check(res == "RuntimeError" and w.state is St.ABANDONED, "ABANDONED from another loop")
        rel.set()
        await settle(5)
        res = await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w)))
        check(res is Out.TIMED_OUT, "STOPPED from any loop")
        # marshalling a stop onto the owner loop from a foreign thread
        w2, t2 = await started(prompt(), stop_timeout=1, cancel_grace=1)
        fut = []
        th2 = threading.Thread(target=lambda: fut.append(asyncio.run_coroutine_threadsafe(w2.stop(), loop1).result(5)))
        th2.start()
        while th2.is_alive():
            await asyncio.sleep(0.01)
        check(fut == [Out.STOPPED])
    finally:
        loop2.call_soon_threadsafe(loop2.stop)
        th.join(2)


@scenario("F-10", "cancellation accounting: watchdog never calls uncancel(); cancelling() reflects requests", )
async def _(ctx):
    rows = {}
    for label, factory_fn in (("propagates first", prompt), ("suppresses first", swallow_first), ("suppresses both", None)):
        rel = ctx.gate()
        f = factory_fn() if factory_fn else swallower(rel)
        w, t = await started(f, stop_timeout=0.05, cancel_grace=0.05)
        out = await w.stop()
        rows[label] = (out.value, t.cancel_calls, t.cancelling())
        check(t.cancelling() == t.cancel_calls, "cancelling() == cancel_calls (no uncancel by the watchdog)")
        rel.set()
        await settle(5)
        rows[label] += (w.state.value,)
    ctx.note = rows


@scenario("F-09", "start(): creation failure closes the coroutine; state restored", )
async def _(ctx):
    import warnings
    w = W(prompt())
    loop = asyncio.get_running_loop()
    real = loop.create_task

    def boom(coro, **kw):
        raise OSError("create_task")
    loop.create_task = boom
    try:
        with warnings.catch_warnings(record=True) as wl:
            warnings.simplefilter("always")
            try:
                w.start()
                check(False)
            except OSError:
                pass
            gc.collect()
        check(not [x for x in wl if "never awaited" in str(x.message)], "no 'never awaited' warning")
    finally:
        loop.create_task = real
    check(w.state is St.IDLE and w._loop is None and w._task is None)
    inv(w)
    w.start()                                            # a failed start consumed nothing
    check(await w.stop() is Out.STOPPED)


@scenario("T-B37", "eager task factory (3.12+): start invariants and ownership", min_py=(3, 12), eager=True)
async def _(ctx):
    box = {}

    async def seen_state():
        box["state"], box["task"] = box["w"].state, box["w"]._task
        try:
            await box["w"].stop()
        except RuntimeError as e:
            box["stop_err"] = str(e)
        await asyncio.sleep(3600)
    w = W(seen_state, stop_timeout=0.1, cancel_grace=0.1)
    box["w"] = w
    w.start()
    check(box["state"] is St.RUNNING and box["task"] is None and "start()" in box.get("stop_err", ""), f"{box}")
    check(w._task is not None and w.state is St.RUNNING)
    inv(w)
    check(await w.stop() is Out.STOPPED)

    async def immediate_finish():
        return 1
    w = W(immediate_finish)
    w.start()
    check(w._task.done() and w.state is St.RUNNING and not w.finalized, "done at creation; callback pending")
    check(await w.stop() is Out.STOPPED and w.task_result == "finished" and w._task is None)

    async def immediate_error():
        raise ValueError("eager")
    w = W(immediate_error)
    w.start()
    check(await w.stop() is Out.CHILD_ERROR and isinstance(w.child_exception, ValueError))

    def bad_factory():
        raise OSError("factory")
    w = W(bad_factory)
    try:
        w.start()
        check(False)
    except OSError:
        pass
    check(w.state is St.IDLE)


@scenario("T-B46", "stop_timeout == 0: escalation elided (F-14); the coalescing is demonstrated on the real event loop")
async def _(ctx):
    seen = []

    async def once_then_honor():
        while True:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                seen.append(1)
                if len(seen) >= 2:
                    raise
    for elide in (False, True):
        seen.clear()

        class WZ(W):
            ELIDE_ZERO_ESCALATION = elide
        w = WZ(once_then_honor, stop_timeout=0, cancel_grace=0.1)
        w.start()
        await asyncio.sleep(0)
        t = w._task
        out = await w.stop()
        await asyncio.sleep(0.02)
        label = "elide" if elide else "no-elide"
        rec = (out.value, f"cancel() calls={t.cancel_calls}", f"cancelling()={t.cancelling()}", f"CancelledError deliveries={len(seen)}")
        check(len(seen) == 1, f"{label}: both variants deliver exactly ONE CancelledError: {rec}")
        check(out is Out.TIMED_OUT and w.state is St.ABANDONED, f"{label}: {rec}")
        if elide:
            check(t.cancel_calls == 1 and t.cancelling() == 1, f"elided: no inflated accounting {rec}")
        else:
            check(t.cancel_calls == 2 and t.cancelling() == 2, f"non-elided: accounting inflated without a second delivery {rec}")
        ctx.note = (ctx.note or {}) | {label: rec}
        t.cancel()
        await settle(5)
    # both zero: immediate TIMED_OUT without yielding
    loop = asyncio.get_running_loop()
    rel = ctx.gate()
    w, t = await started(swallower(rel), stop_timeout=0, cancel_grace=0)
    flag = []
    loop.call_soon(flag.append, 1)
    out = await w.stop()
    check(not flag and out is Out.TIMED_OUT and t.cancel_calls == 1, f"{out} {t.cancel_calls}")
    rel.set()
    await settle(5)


# ----------------------------------------------------------- v2.4 defect reproductions
class V24(W):
    """v2.4 algorithm over the same base: cancel check BEFORE done (F-01), wait BEFORE advance (F-02), plain >= (F-03)."""
    MODEL = "plain"

    def _due(self, when):
        return self._loop.time() >= when

    def _timer_at(self, deadline):
        return deadline

    def _advance(self):
        self.advance_calls += 1
        t = self._task
        if self._finalized or t is None or not self._cancel_requested:     # F-01
            return
        if t.done():
            self._finalize(t)
            return
        if self._due(self._escalate_at) and not self._escalated:
            self._escalated = True
            t.cancel()
        if self._due(self._abandon_at) and self._state is St.STOPPING:
            self._state, self._outcome = St.ABANDONED, Out.TIMED_OUT
            self.abandon_entries += 1

    async def stop(self):
        self._check_loop()
        if self._state is St.IDLE:
            self._state, self._outcome = St.STOPPED, Out.NOT_STARTED
            return self._outcome
        if self._state is St.STOPPED:
            return self._outcome
        t = self._task
        loop = asyncio.get_running_loop()
        if not t.done() and not self._cancel_requested:
            e = loop.time() + self.stop_timeout
            a = e + self.cancel_grace
            self._cancel_requested, self._escalate_at, self._abandon_at, self._state = True, e, a, St.STOPPING
            t.cancel()
            self._timers = [loop.call_at(e, self._advance), loop.call_at(a, self._advance)]
        if self._task is not None and not t.done() and self._state is St.STOPPING:
            rem = self._abandon_at - loop.time()                          # F-02: waits before advancing
            if rem > 0:
                await asyncio.wait({t}, timeout=rem)
        if self._task is not None:
            self._advance()
        return self._outcome if self._state is St.STOPPED else Out.TIMED_OUT


@scenario("F-01/F-02/F-03 repro", "v2.4 defects reproduced on the toy; fixed in v2.5")
async def _(ctx):
    rows = {}
    # F-01: natural completion before the callback
    gate = ctx.gate()
    w = V24(finish_when(gate), stop_timeout=1, cancel_grace=1)
    w.start()
    await asyncio.sleep(0)
    gate.set()
    await asyncio.sleep(0)
    rows["F-01 v2.4"] = (await w.stop()).value
    check(rows["F-01 v2.4"] == "timed_out", "v2.4 returns a FALSE TIMED_OUT for a naturally completed child")
    gate = ctx.gate()
    w, t = await started(finish_when(gate), stop_timeout=1, cancel_grace=1)
    gate.set()
    await asyncio.sleep(0)
    rows["F-01 v2.5"] = (await w.stop()).value
    check(rows["F-01 v2.5"] == "stopped")
    # F-02: late caller, escalation overdue, abandonment still 0.3 s away, timers never ran
    loop = asyncio.get_running_loop()
    for label, cls in (("v2.4", V24), ("v2.5", W)):
        rel = ctx.gate()
        w = cls(swallower(rel), stop_timeout=30, cancel_grace=30)
        w.start()
        await asyncio.sleep(0)
        t = w._task
        c0 = asyncio.create_task(w.stop())
        await settle()
        c0.cancel()
        await asyncio.gather(c0, return_exceptions=True)
        for h in w._timers:
            h.cancel()
        base = loop.time()
        w._escalate_at, w._abandon_at = base - 1.0, base + 0.3
        late = asyncio.create_task(w.stop())
        await asyncio.sleep(0.05)
        rows[f"F-02 {label}"] = f"cancel_calls 50 ms after the late caller arrived = {t.cancel_calls} (escalation overdue)"
        await late
        rel.set()
        await settle(5)
        rows[f"F-02 {label} (final)"] = f"cancel_calls={t.cancel_calls}"
    check("= 1 " in rows["F-02 v2.4"] and "= 2 " in rows["F-02 v2.5"], f"{rows}")
    # F-03: coarse clock (30 ms early-fire emulation), plain >= vs Model B
    RES = 0.03
    loop._clock_resolution = RES
    try:
        for label, cls in (("v2.4 plain >=", V24), ("v2.5 Model B", W)):
            T.W.TIMER_SLACK_S = RES + 0.001
            rel = ctx.gate()
            w = cls(busy_swallower(rel), stop_timeout=0.1, cancel_grace=0.1)
            w.start()
            await asyncio.sleep(0)
            t = w._task
            r = await w.stop()
            await asyncio.sleep(0.3)
            rows[f"F-03 {label}"] = (r.value if r else r, w.state.value, f"cancel_calls={t.cancel_calls}")
            rel.set()
            await settle(5)
    finally:
        loop._clock_resolution = 1e-9
        T.W.TIMER_SLACK_S = time.get_clock_info("monotonic").resolution + 0.001
    check(rows["F-03 v2.4 plain >="][0] in (None, "None") or rows["F-03 v2.4 plain >="][1] != "ABANDONED", f"{rows['F-03 v2.4 plain >=']}")
    check(rows["F-03 v2.5 Model B"][0] == "timed_out" and rows["F-03 v2.5 Model B"][1] == "ABANDONED")
    ctx.note = rows


# ================================================================== runner
async def harness(tid, name, fn, eager):
    loop = asyncio.get_running_loop()
    if eager:
        loop.set_task_factory(asyncio.create_eager_task_factory(CTask))
    else:
        loop.set_task_factory(lambda l, c, **kw: CTask(c, loop=l, **kw))
    ctx = Ctx()
    ctx.note = None
    loop.set_exception_handler(lambda l, c: ctx.handler_calls.append(c.get("message", "")[:80]))
    T.log.addHandler(ctx.cap)
    T.log.setLevel(logging.DEBUG)
    T.log.propagate = False
    try:
        await asyncio.wait_for(fn(ctx), 20)
    finally:
        T.log.removeHandler(ctx.cap)
        for g in ctx.gates:
            g.set()
    await asyncio.sleep(0.1)
    leaked = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
    check(not leaked, f"leaked pending tasks: {leaked}")
    check(ctx.allow_handler or not ctx.handler_calls, f"loop exception handler calls: {ctx.handler_calls}")
    return ctx.note


def main(selected=None):
    ok = fail = 0
    for tid, name, fn, min_py, eager in SCEN:
        if selected and tid not in selected:
            continue
        if min_py and sys.version_info < min_py:
            print(f"SKIP  {tid:<18} {name}  (requires Python {min_py[0]}.{min_py[1]}+)")
            continue
        try:
            note = asyncio.run(harness(tid, name, fn, eager), debug=bool(sys.flags.dev_mode or __import__("os").environ.get("PYTHONASYNCIODEBUG")))
            ok += 1
            print(f"PASS  {tid:<18} {name}" + (f"\n        note: {note}" if note else ""))
        except BaseException as e:
            fail += 1
            frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("validate_v25.py") and f.name != "check"]
            tb = frames[-1] if frames else traceback.extract_tb(e.__traceback__)[-1]
            print(f"FAIL  {tid:<18} {name}\n        {type(e).__name__}: {e}  (line {tb.lineno}: {tb.line})")
    print(f"python {PY}: {ok} passed, {fail} failed")
    return fail


if __name__ == "__main__":
    sys.exit(1 if main(set(sys.argv[1:]) or None) else 0)
