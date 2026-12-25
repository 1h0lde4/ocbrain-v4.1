"""
tests/test_watchdog_supervised_stop.py -- stage C-b

Production tests for the supervised ``GraphExecutionWatchdog.stop()`` (C-b design v2.5,
section 20; handoff branch study/cancellation-contract-final-gap-oct2026-r3,
docs/handoffs/c-b-v25/C-B_DESIGN_V2.5.md).

Scope and honesty rules (design section 21):
* These run the REAL watchdog class. The *child* task is the only thing replaced: tests that
  need a misbehaving child (cancel-suppressing, slow cleanup, raising cleanup) subclass the
  watchdog and override ``_run()``. Tests of the real ``_run()`` loop are marked "real _run".
* Deadlines are minimums (never early, possibly late), so assertions use wide margins and lower
  bounds; no test asserts an exact ordering between a completion and a timer callback (T-B38
  asserts only the allowed outcome set).
* NOT covered here: T-B25 (the three WorkflowRuntime call sites, stage C-d) and the production
  latency measurement T-B45 (a measurement protocol, not a pass/fail test).
"""

import asyncio
import gc
import logging
import random
import sys
import threading
import time

import pytest
import pytest_asyncio

from core.events.event_stream import EventStream, StreamEvent
from core.runtime.cancellation import CancellationToken
from core.runtime.execution_budget import ExecutionBudget
from core.runtime.execution_graph import ExecutionGraph, ExecutionStatus
from core.runtime.progress import ProgressMonitor
import core.runtime.watchdog as wd_mod
from core.runtime.watchdog import (
    MAX_STOP_ENVELOPE_S,
    GraphExecutionWatchdog,
    WatchdogState as St,
    WatchdogStopOutcome as Out,
)

LOGGER = "ocbrain.runtime.graph_watchdog"
REAL_MAX_ENVELOPE = MAX_STOP_ENVELOPE_S


# ── infrastructure ───────────────────────────────────────────────────────────────────────────────


class CTask(asyncio.Task):
    """Counting task: counts cancel()/exception() calls and injects faults."""

    cancel_calls = 0
    exception_calls = 0
    fail_cancel = None
    fail_cancel_at = None        # raise only on this (1-based) cancel() call
    fail_exception = None

    def cancel(self, msg=None):
        self.cancel_calls += 1
        self.cancel_times = getattr(self, "cancel_times", []) + [time.monotonic()]
        if self.fail_cancel is not None:
            raise self.fail_cancel
        if self.fail_cancel_at is not None and self.cancel_calls == self.fail_cancel_at:
            raise OSError("cancel failed on call %d" % self.cancel_calls)
        return super().cancel(msg)

    def exception(self):
        self.exception_calls += 1
        if self.fail_exception is not None:
            raise self.fail_exception
        return super().exception()


class MemoryStore:
    def __init__(self):
        self.events = []

    async def append(self, event):
        event = StreamEvent(**{**vars(event), "sequence": len(self.events) + 1})
        self.events.append(event)
        return event.sequence

    async def query(self, **kwargs):
        return list(self.events)

    async def replay(self, since_sequence=0):
        for event in self.events:
            if event.sequence > since_sequence:
                yield event

    async def get_checkpoint(self, name):
        return None

    async def count(self):
        return len(self.events)

    async def close(self):
        return None


class Ctx:
    def __init__(self):
        self.handler_calls = []
        self.gates = []
        self.watchdogs = []

    def gate(self):
        event = asyncio.Event()
        self.gates.append(event)
        return event


@pytest.fixture(autouse=True)
def _wide_envelope(monkeypatch):
    """Several tests use deliberately long bounds (30 s + 30 s) so that no phase can fire during them;
    the provisional production envelope limit (Q-B9) is widened for the test process only."""
    monkeypatch.setattr(wd_mod, "MAX_STOP_ENVELOPE_S", 120.0)


@pytest_asyncio.fixture
async def ctx():
    """Counting task factory + loop exception-handler capture; every watchdog must end STOPPED."""
    loop = asyncio.get_running_loop()
    previous_factory = loop.get_task_factory()
    previous_handler = loop.get_exception_handler()
    loop.set_task_factory(lambda lp, coro, **kw: CTask(coro, loop=lp, **kw))
    c = Ctx()
    loop.set_exception_handler(lambda lp, context: c.handler_calls.append(context.get("message", "")[:80]))
    try:
        yield c
    finally:
        for gate in c.gates:
            gate.set()
        for _ in range(100):
            if all(w.state is St.STOPPED for w in c.watchdogs):
                break
            await asyncio.sleep(0.01)
        loop.set_task_factory(previous_factory)
        loop.set_exception_handler(previous_handler)
    assert all(w.state is St.STOPPED for w in c.watchdogs), [w.state for w in c.watchdogs]
    assert not c.handler_calls, c.handler_calls


def _deps():
    graph = ExecutionGraph("wd-test")
    stream = EventStream(MemoryStore())
    monitor = ProgressMonitor(graph, stream)
    budget = ExecutionBudget(startup_deadline_s=60, progress_deadline_s=60, hard_ceiling_s=600,
                             absolute_ceiling_s=900, max_extension_s=10)
    return graph, budget, CancellationToken(), monitor, stream


def make_watchdog(ctx, child=None, **kw):
    """A real GraphExecutionWatchdog; ``child`` (a coroutine function) replaces ``_run()``."""
    graph, budget, token, monitor, _ = _deps()

    class Scripted(GraphExecutionWatchdog):
        commits = 0
        abandon_time = None

        def _cancel_timers(self):
            if self._state is St.ABANDONED and self.abandon_time is None:
                self.abandon_time = time.monotonic()
            super()._cancel_timers()

        async def _run(self):
            if child is None:
                return await super()._run()
            return await child()

        def _finalize(self, task):
            before = self._finalized
            super()._finalize(task)
            if self._finalized and not before:
                self.commits += 1

    w = Scripted(graph, budget, token, monitor, **kw)
    ctx.watchdogs.append(w)
    return w


async def started(ctx, child, **kw):
    w = make_watchdog(ctx, child, **kw)
    w.start()
    await asyncio.sleep(0)
    return w, w._task


async def settle(n=4):
    for _ in range(n):
        await asyncio.sleep(0)


def now():
    return time.monotonic()


# children ---------------------------------------------------------------------------------------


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
    async def f():
        while not release.is_set():
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                pass
    return f


def swallow_first(release=None):
    async def f():
        first = True
        while True:
            try:
                if release is None:
                    await asyncio.sleep(3600)
                else:
                    await release.wait()
                    return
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


def inv(w):
    """State-table properties (design section 6)."""
    st = w._state
    if st is St.IDLE:
        assert w._task is None and w._loop is None and not w._cancel_requested and not w._escalated
        assert w._escalate_at is None and w._abandon_at is None and not w._timers and w._outcome is None and not w._finalized
    elif st is St.RUNNING:
        assert w._loop is not None and not w._cancel_requested and not w._escalated
        assert w._escalate_at is None and w._abandon_at is None and not w._timers and w._outcome is None and not w._finalized
    elif st is St.STOPPING:
        assert w._task is not None and w._loop is not None and w._cancel_requested
        assert w._escalate_at is not None and w._abandon_at is not None and len(w._timers) == 2
        assert w._outcome is None and not w._finalized
    elif st is St.ABANDONED:
        assert w._task is not None and w._cancel_requested and w._escalated
        assert w._outcome is Out.TIMED_OUT and not w._finalized and not w._timers
    elif st is St.STOPPED:
        assert w._task is None and w._loop is None and not w._timers
        assert w._outcome is not None and (w._finalized or w._outcome is Out.NOT_STARTED)


# ── T-B1 .. T-B9 ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_tb1_prompt_child_stops_cleanly(ctx):
    w, t = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
    assert await w.stop() is Out.STOPPED
    assert w.state is St.STOPPED and w._task is None and not w._timers and t.cancelled()
    assert t.cancel_calls == 1 and t.exception_calls == 0 and w.commits == 1
    inv(w)


@pytest.mark.asyncio
async def test_tb2_caller_cancelled_during_join_leaves_cleanup_and_supervision_intact(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    caller = asyncio.create_task(w.stop())
    await gin.wait()
    caller.cancel()
    await asyncio.gather(caller, return_exceptions=True)
    assert caller.cancelled() and caller.cancelling() == 1
    assert t.cancel_calls == 1 and w.state is St.STOPPING and w.outcome is None
    assert w._task is t and len(w._timers) == 2 and "cleanup" not in rec
    grel.set()
    await settle(5)
    assert w.state is St.STOPPED and rec["cleanup"] == "completed" and w.outcome is Out.STOPPED


@pytest.mark.asyncio
async def test_tb3_try_finally_stop_cancelled_twice(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)

    async def outer():
        try:
            await asyncio.sleep(3600)
        finally:
            await w.stop()
    task = asyncio.create_task(outer())
    await settle()
    task.cancel()
    await gin.wait()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert task.cancelled() and task.cancelling() == 2
    assert t.cancel_calls == 1 and "cleanup" not in rec
    grel.set()
    await settle(5)
    assert w.state is St.STOPPED


@pytest.mark.asyncio
async def test_tb4_cancel_suppressing_child_is_abandoned_once_after_the_true_minimum(ctx):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.1, cancel_grace=0.1)
    t0 = now()
    out = await w.stop()
    elapsed = now() - t0
    assert out is Out.TIMED_OUT and w.state is St.ABANDONED
    assert t.cancel_calls == 2
    assert elapsed >= 0.2 - 1e-3, f"deadlines are minimums (never early): {elapsed:.4f}"
    assert elapsed < 0.2 + 0.5
    assert await w.stop() is Out.TIMED_OUT and t.cancel_calls == 2   # later stop(): no further cancel
    inv(w)
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED and w.outcome is Out.TIMED_OUT


@pytest.mark.asyncio
async def test_tb5_three_concurrent_callers_child_swallows_first_cancel(ctx):
    w, t = await started(ctx, swallow_first(), stop_timeout=0.1, cancel_grace=0.3)
    results = await asyncio.gather(w.stop(), w.stop(), w.stop())
    assert all(r is Out.STOPPED for r in results)
    assert t.cancel_calls == 2 and w.commits == 1
    inv(w)


@pytest.mark.asyncio
async def test_tb6_two_concurrent_callers_child_held_in_cleanup(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    a, b = asyncio.create_task(w.stop()), asyncio.create_task(w.stop())
    await gin.wait()
    await asyncio.sleep(0.05)
    assert t.cancel_calls == 1 and "cleanup" not in rec
    grel.set()
    assert await asyncio.gather(a, b) == [Out.STOPPED, Out.STOPPED]
    assert w.commits == 1


@pytest.mark.asyncio
async def test_tb7_child_raises_in_cleanup_and_after_timeout(ctx, caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    w, t = await started(ctx, raise_in_cleanup(), stop_timeout=1, cancel_grace=1)
    assert await w.stop() is Out.CHILD_ERROR
    assert t.exception_calls == 1 and w.task_result == "error" and isinstance(w.child_exception, RuntimeError)
    assert sum(1 for r in caplog.records if r.levelno == logging.WARNING and "child_failed" in r.getMessage()) == 1
    rel = ctx.gate()
    w2, t2 = await started(ctx, swallower(rel, then_raise=True), stop_timeout=0.05, cancel_grace=0.05)
    assert await w2.stop() is Out.TIMED_OUT
    rel.set()
    await settle(5)
    assert w2.state is St.STOPPED and w2.outcome is Out.TIMED_OUT      # sticky
    assert t2.exception_calls == 1 and w2.task_result == "error"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["returned", "raised", "cancelled"])
async def test_tb8_already_finished_child_gets_no_cancel(ctx, kind):
    gate = ctx.gate()
    gate.set()
    if kind == "cancelled":
        w, t = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
        t.cancel()
        await settle()
    else:
        w, t = await started(ctx, finish_when(gate, RuntimeError("x") if kind == "raised" else None),
                             stop_timeout=1, cancel_grace=1)
        await settle(3)
    out = await w.stop()
    assert t.cancel_calls == (1 if kind == "cancelled" else 0) and not w._timers
    assert out is (Out.CHILD_ERROR if kind == "raised" else Out.STOPPED)


@pytest.mark.asyncio
async def test_tb9_and_tb27_lifecycle_misuse_is_rejected(ctx):
    w = make_watchdog(ctx, prompt())
    assert await w.stop() is Out.NOT_STARTED and w.state is St.STOPPED
    with pytest.raises(RuntimeError):
        w.start()
    assert w.state is St.STOPPED and w.outcome is Out.NOT_STARTED
    w2 = make_watchdog(ctx, prompt())
    w2.start()
    with pytest.raises(RuntimeError):
        w2.start()
    assert w2.state is St.RUNNING
    await w2.stop()
    with pytest.raises(RuntimeError):
        w2.start()


# ── T-B12 / T-B13 (real _run) ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_tb13_real_run_healthy_cycles_then_stop(ctx):
    graph, budget, token, monitor, stream = _deps()
    calls = []

    class Counting(GraphExecutionWatchdog):
        async def inspect(self, now=None):
            calls.append(1)
            return await super().inspect(now)

    w = Counting(graph, budget, token, monitor, interval_seconds=0.05, stop_timeout=1, cancel_grace=1)
    ctx.watchdogs.append(w)
    asyncio.get_running_loop().set_debug(True)
    w.start()
    await asyncio.sleep(0.3)
    assert len(calls) >= 2, "at least two real inspect() cycles ran"
    assert await w.stop() is Out.STOPPED and w.task_result == "cancelled"
    assert not token.is_cancelled and stream._store.events == []
    inv(w)


@pytest.mark.asyncio
async def test_tb13_real_run_child_error_is_recorded_not_raised(ctx, caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    graph, budget, token, monitor, _ = _deps()

    class Boom(GraphExecutionWatchdog):
        async def inspect(self, now=None):
            raise ValueError("inspect failed")

    w = Boom(graph, budget, token, monitor, interval_seconds=0.05)
    ctx.watchdogs.append(w)
    w.start()
    await asyncio.sleep(0.2)
    assert await w.stop() is Out.CHILD_ERROR
    assert isinstance(w.child_exception, ValueError) and w._task is None
    assert sum(1 for r in caplog.records if "child_failed" in r.getMessage()) == 1


@pytest.mark.asyncio
async def test_tb12_real_run_stop_while_sleeping_changes_nothing(ctx):
    graph, budget, token, monitor, stream = _deps()
    node = await graph.add_node(title="work")
    await monitor.record_status(node.node_id, ExecutionStatus.RUNNING)
    before = await graph.snapshot()
    events_before = len(stream._store.events)
    w = GraphExecutionWatchdog(graph, budget, token, monitor, interval_seconds=30)
    ctx.watchdogs.append(w)
    w.start()
    await settle()
    assert await w.stop() is Out.STOPPED
    after = await graph.snapshot()
    assert [n["status"] for n in after["nodes"]] == [n["status"] for n in before["nodes"]]
    assert len(stream._store.events) == events_before and not token.is_cancelled


@pytest.mark.asyncio
async def test_tb12_real_run_stop_during_snapshot_changes_nothing(ctx):
    graph, budget, token, monitor, stream = _deps()
    node = await graph.add_node(title="work")
    await monitor.record_status(node.node_id, ExecutionStatus.RUNNING)
    events_before = len(stream._store.events)
    gate = ctx.gate()
    real_snapshot = graph.snapshot

    async def held_snapshot():
        await gate.wait()
        return await real_snapshot()
    graph.snapshot = held_snapshot
    w = GraphExecutionWatchdog(graph, budget, token, monitor, interval_seconds=0.05)
    ctx.watchdogs.append(w)
    w.start()
    await asyncio.sleep(0.15)                       # the child is now parked inside graph.snapshot()
    assert await w.stop() is Out.STOPPED
    graph.snapshot = real_snapshot
    after = await graph.snapshot()
    assert [n["status"] for n in after["nodes"] if n["node_id"] == node.node_id] == ["running"]
    assert len(stream._store.events) == events_before and not token.is_cancelled


@pytest.mark.asyncio
async def test_tb12_real_run_stop_during_failure_emit_has_no_prohibited_effect(ctx):
    """Cancelled while the watchdog is inside monitor.record_failure()'s awaited emit (I4)."""
    graph, _, token, monitor, stream = _deps()
    node = await graph.add_node(title="work")
    await monitor.record_status(node.node_id, ExecutionStatus.RUNNING)
    budget = ExecutionBudget(startup_deadline_s=0.01, progress_deadline_s=0.01, hard_ceiling_s=0.02,
                             absolute_ceiling_s=0.03, max_extension_s=0.0)
    await asyncio.sleep(0.1)                        # the node is now past every deadline
    gate = ctx.gate()
    parked = []
    real_append = stream.append

    async def held_append(*a, **kw):
        parked.append(1)
        await gate.wait()
        return await real_append(*a, **kw)
    stream.append = held_append
    w = GraphExecutionWatchdog(graph, budget, token, monitor, interval_seconds=0.05)
    ctx.watchdogs.append(w)
    w.start()
    for _ in range(100):
        if parked:
            break
        await asyncio.sleep(0.01)
    assert parked, "the watchdog never reached the awaited emit"
    stream.append = real_append
    assert await w.stop() is Out.STOPPED
    snap = await graph.snapshot()
    statuses = {n["node_id"]: n["status"] for n in snap["nodes"]}
    assert not token.is_cancelled, "the token must not be set by a cancelled watchdog"
    assert "completed" not in statuses.values()
    ids = [e.event_id for e in stream._store.events]
    assert len(ids) == len(set(ids)), "no duplicate events"


# ── T-B14/29 .. T-B24, T-B26, T-B28 ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("raises", [False, True])
async def test_tb14_tb29_abandoned_child_later_completes(ctx, raises):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel, raises), stop_timeout=0.05, cancel_grace=0.05)
    assert await w.stop() is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == 2
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED and w.outcome is Out.TIMED_OUT and w._task is None and not w._timers
    assert t.exception_calls == 1 and t.cancel_calls == 2
    assert w.task_result == ("error" if raises else "finished")
    ref = [w]
    del w, t
    gc.collect()
    assert ref[0].state is St.STOPPED


@pytest.mark.asyncio
async def test_tb15_tb32_late_callers_no_extra_scheduling_turn(ctx):
    loop = asyncio.get_running_loop()

    async def prepared(esc_delta, abn_delta, run_escalation_timer=False):
        rel = ctx.gate()
        kw = dict(stop_timeout=0.05, cancel_grace=30) if run_escalation_timer else dict(stop_timeout=30, cancel_grace=30)
        w, t = await started(ctx, swallower(rel), **kw)
        first = asyncio.create_task(w.stop())
        await settle()
        first.cancel()                                  # the first caller is gone: only timers supervise
        await asyncio.gather(first, return_exceptions=True)
        if run_escalation_timer:
            await asyncio.sleep(0.12)
            assert w._escalated and t.cancel_calls == 2 and w.state is St.STOPPING
        for h in w._timers:
            h.cancel()                                  # white-box: no timer callback will run
        base = loop.time()
        if esc_delta is not None:
            w._escalate_at = base + esc_delta
        w._abandon_at = base + abn_delta
        return w, t, rel

    # trace 1: escalation overdue, abandonment not yet due
    w, t, rel = await prepared(-1.0, 0.3)
    e0, a0 = w._escalate_at, w._abandon_at
    late = asyncio.create_task(w.stop())
    await asyncio.sleep(0.05)
    assert t.cancel_calls == 2 and w.state is St.STOPPING, "escalation performed BEFORE waiting"
    assert await late is Out.TIMED_OUT and w.state is St.ABANDONED and (w._escalate_at, w._abandon_at) == (e0, a0)
    rel.set()
    await settle(5)
    # trace 2: both overdue -> immediate, no scheduling turn
    w, t, rel = await prepared(-2.0, -1.0)
    turned = []
    loop.call_soon(turned.append, 1)
    out = await w.stop()
    assert not turned, "no scheduling turn granted to the child"
    assert out is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == 2
    rel.set()
    await settle(5)
    # trace 3: escalation already done by its timer, abandonment overdue but its timer has not run
    w, t, rel = await prepared(None, -1.0, run_escalation_timer=True)
    turned = []
    loop.call_soon(turned.append, 1)
    out = await w.stop()
    assert not turned and out is Out.TIMED_OUT and t.cancel_calls == 2
    inv(w)
    rel.set()
    await settle(5)
    # trace 5: concurrent callers observing the same deadline
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.1, cancel_grace=0.1)
    results = await asyncio.gather(w.stop(), w.stop(), w.stop())
    assert all(r is Out.TIMED_OUT for r in results) and t.cancel_calls == 2
    rel.set()
    await settle(5)


@pytest.mark.asyncio
async def test_tb16_stop_creates_no_task_and_at_most_two_timers(ctx):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    before = set(asyncio.all_tasks())
    caller = asyncio.ensure_future(w.stop())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert len(w._timers) <= 2
    assert not [x for x in asyncio.all_tasks() if x not in before and x is not caller]
    await caller
    rel.set()
    await settle(5)


@pytest.mark.asyncio
async def test_tb17_tb31_natural_completion_before_the_done_callback(ctx):
    gate = ctx.gate()
    w, t = await started(ctx, finish_when(gate), stop_timeout=1, cancel_grace=1)
    gate.set()
    await asyncio.sleep(0)
    assert t.done() and not w.finalized and w.state is St.RUNNING, "setup: done but the callback is pending"
    assert await w.stop() is Out.STOPPED
    assert t.cancel_calls == 0 and w.commits == 1 and not w._timers and w.task_result == "finished"
    await settle(5)
    assert w.commits == 1
    # cancellation-completion variant
    w2, t2 = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
    a = asyncio.create_task(w2.stop())
    await asyncio.sleep(0)
    b = asyncio.create_task(w2.stop())
    assert await asyncio.gather(a, b) == [Out.STOPPED, Out.STOPPED]
    assert t2.cancel_calls == 1 and w2.commits == 1


@pytest.mark.asyncio
async def test_tb18_completion_before_between_and_after_the_deadlines(ctx):
    g = ctx.gate()
    w, t = await started(ctx, finish_when(g), stop_timeout=0.3, cancel_grace=0.3)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.01)
    assert await c is Out.STOPPED and not w._timers and t.cancel_calls == 1
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.1, cancel_grace=0.4)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.25)
    rel.set()
    assert await c is Out.STOPPED and t.cancel_calls == 2 and w.state is St.STOPPED
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    assert await w.stop() is Out.TIMED_OUT
    await asyncio.sleep(0.25)
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED and w.outcome is Out.TIMED_OUT and t.cancel_calls == 2


@pytest.mark.asyncio
async def test_tb20_configuration_validation(ctx, monkeypatch):
    monkeypatch.setattr(wd_mod, "MAX_STOP_ENVELOPE_S", REAL_MAX_ENVELOPE)     # validate against the real limit
    graph, budget, token, monitor, _ = _deps()
    for bad in (-1, float("nan"), float("inf"), True, "1", None, 1e9):
        for key in ("stop_timeout", "cancel_grace"):
            with pytest.raises((TypeError, ValueError)):
                GraphExecutionWatchdog(graph, budget, token, monitor, **{key: bad})
    with pytest.raises(ValueError):
        GraphExecutionWatchdog(graph, budget, token, monitor, stop_timeout=REAL_MAX_ENVELOPE, cancel_grace=1)
    GraphExecutionWatchdog(graph, budget, token, monitor, stop_timeout=0, cancel_grace=0)
    default = GraphExecutionWatchdog(graph, budget, token, monitor)
    assert (default.stop_timeout, default.cancel_grace) == (1.0, 1.0)
    assert default.stop_timeout + default.cancel_grace <= REAL_MAX_ENVELOPE


@pytest.mark.asyncio
async def test_tb22_non_finite_computed_deadline(ctx):
    w, t = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
    loop = asyncio.get_running_loop()
    real = loop.time
    loop.time = lambda: float("inf")
    try:
        with pytest.raises(RuntimeError):
            await w.stop()
    finally:
        loop.time = real
    assert w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers
    inv(w)
    assert await w.stop() is Out.STOPPED


@pytest.mark.asyncio
async def test_tb23_stop_immediately_after_start(ctx):
    ran = []

    async def body():
        ran.append(1)
        await asyncio.sleep(3600)
    w = make_watchdog(ctx, body, stop_timeout=1, cancel_grace=1)
    w.start()
    t = w._task
    assert await w.stop() is Out.STOPPED
    assert not ran and w.task_result == "cancelled" and t.cancel_calls == 1


@pytest.mark.asyncio
async def test_tb24_child_cannot_stop_its_own_watchdog(ctx):
    box = {}

    async def child():
        await asyncio.sleep(0)
        await box["w"].stop()
    w = make_watchdog(ctx, child, stop_timeout=1, cancel_grace=1)
    box["w"] = w
    w.start()
    t = w._task
    await asyncio.sleep(0.05)
    assert w.state is St.STOPPED and w.outcome is Out.CHILD_ERROR
    assert isinstance(w.child_exception, RuntimeError) and t.cancel_calls == 0


@pytest.mark.asyncio
async def test_tb26_slow_cleanup_is_interrupted_by_the_escalation(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=0.1, cancel_grace=0.5)
    assert await w.stop() is Out.STOPPED
    assert rec["cleanup"] == "interrupted by escalation" and t.cancel_calls == 2


@pytest.mark.asyncio
async def test_tb28_sole_caller_cancelled_supervision_continues_by_timers(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=0.1, cancel_grace=0.2)
    c = asyncio.create_task(w.stop())
    await gin.wait()
    c.cancel()
    await asyncio.gather(c, return_exceptions=True)
    await asyncio.sleep(0.35)
    assert t.cancel_calls == 2 and rec["cleanup"] == "interrupted by escalation"
    assert w.state is St.STOPPED and w.outcome is Out.STOPPED
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.1, cancel_grace=0.2)
    c = asyncio.create_task(w.stop())
    await asyncio.sleep(0.02)
    c.cancel()
    await asyncio.gather(c, return_exceptions=True)
    await asyncio.sleep(0.45)
    assert w.state is St.ABANDONED and w.outcome is Out.TIMED_OUT and t.cancel_calls == 2 and not w._timers
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED and w.outcome is Out.TIMED_OUT


# ── T-B33 .. T-B38: fault injection ───────────────────────────────────────────────────────────────


class _FailingCancelHandle:
    def __init__(self, real):
        self._real = real

    def cancel(self):
        raise OSError("timer cancel")

    def cancelled(self):
        return self._real.cancelled()

    def real_cancel(self):
        self._real.cancel()


def _is_advance(cb):
    return getattr(cb, "__name__", "") == "_advance"


@pytest.mark.asyncio
async def test_tb33_first_call_at_fails_nothing_changes(ctx):
    w, t = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
    loop = asyncio.get_running_loop()

    def boom(*a, **k):
        raise OSError("timer 1")
    loop.call_at = boom
    try:
        with pytest.raises(OSError):
            await w.stop()
    finally:
        del loop.call_at
    assert w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers
    inv(w)
    assert await w.stop() is Out.STOPPED


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_rollback", [False, True])
async def test_tb34_second_call_at_fails_rolls_back_timer_one(ctx, caplog, fail_rollback):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    w, t = await started(ctx, prompt(), stop_timeout=5, cancel_grace=5)
    loop = asyncio.get_running_loop()
    real = loop.call_at
    made = []

    def flaky(when, cb, *a, **k):
        if not _is_advance(cb):
            return real(when, cb, *a, **k)
        if made:
            raise OSError("timer 2")
        handle = real(when, cb, *a, **k)
        made.append(handle)
        return _FailingCancelHandle(handle) if fail_rollback else handle
    loop.call_at = flaky
    try:
        with pytest.raises(OSError, match="timer 2"):
            await w.stop()
    finally:
        del loop.call_at
    assert w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers
    if fail_rollback:
        assert any("rollback_timer_cancel_failed" in r.getMessage() for r in caplog.records)
        assert not made[0].cancelled(), "stale handle is still scheduled but inert"
        await asyncio.sleep(0)
        made[0].cancel()
    else:
        assert made[0].cancelled()
    inv(w)
    assert await w.stop() is Out.STOPPED


@pytest.mark.asyncio
async def test_tb35_initial_cancel_fails_no_request_is_recorded(ctx):
    w, t = await started(ctx, prompt(), stop_timeout=5, cancel_grace=5)
    t.fail_cancel = OSError("cancel")
    with pytest.raises(OSError):
        await w.stop()
    assert w.state is St.RUNNING and not w._cancel_requested and not w._timers and w._escalate_at is None
    inv(w)
    t.fail_cancel = None
    assert await w.stop() is Out.STOPPED and t.cancel_calls == 2     # documented: cancel() invoked twice in total


@pytest.mark.asyncio
async def test_tb36_finalizer_fault_injection(ctx, caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    # (a) exception retrieval fails
    gate = ctx.gate()
    w, t = await started(ctx, finish_when(gate, RuntimeError("c")), stop_timeout=1, cancel_grace=1)
    t.fail_exception = OSError("retrieval")
    gate.set()
    await settle(5)
    assert w.state is St.STOPPED and w.finalized and w.task_result == "error" and isinstance(w.child_exception, OSError)
    assert w.outcome is Out.CHILD_ERROR and t.exception_calls == 1
    t.fail_exception = None
    t.exception()                                   # the injected retrieval failure left it unretrieved: mark it retrieved
    # (b) timer cancellation fails during finalization
    w, t = await started(ctx, prompt(), stop_timeout=5, cancel_grace=5)
    loop = asyncio.get_running_loop()
    real_call_at = loop.call_at
    reals = []

    def proxying(when, cb, *a, **k):
        handle = real_call_at(when, cb, *a, **k)
        if not _is_advance(cb):
            return handle
        reals.append(handle)
        return _FailingCancelHandle(handle)
    loop.call_at = proxying
    c = asyncio.create_task(w.stop())
    await settle()
    del loop.call_at
    assert await c is Out.STOPPED and w.state is St.STOPPED and w.finalized and not w._timers
    assert any("timer_cancel_failed" in r.getMessage() for r in caplog.records)
    for handle in reals:
        handle.cancel()
    # (c) logging fails: the lifecycle is unaffected (the full matrix is in the logging-containment tests below)
    w, t = await started(ctx, finish_when(ctx.gate(), RuntimeError("c")), stop_timeout=1, cancel_grace=1)
    real_logger = wd_mod.logger
    wd_mod.logger = _FailingLogger()
    try:
        w._task.cancel()
        await settle(5)
    finally:
        wd_mod.logger = real_logger
    assert w.state is St.STOPPED and w.finalized
    # (d) half-finalization recovery and repeated/late callbacks
    w, t = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
    t.cancel()
    await asyncio.sleep(0)
    real_cancel_timers = w._cancel_timers
    calls = []

    def once_fatal():
        if not calls:
            calls.append(1)
            raise KeyboardInterrupt("simulated half-finalization")      # not an Exception
        real_cancel_timers()
    w._cancel_timers = once_fatal
    with pytest.raises(KeyboardInterrupt):
        w._finalize(t)
    assert not w.finalized and w.state is St.RUNNING and w.task_result == "cancelled"
    retrievals = t.exception_calls
    w._advance()                                                         # recovery completes the commit
    assert w.finalized and w.state is St.STOPPED and w.commits == 1 and t.exception_calls == retrievals
    w._finalize(t)
    w._on_done(t)
    assert w.commits == 1
    inv(w)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager task factory needs Python 3.12+")
@pytest.mark.asyncio
async def test_tb37_eager_task_factory(ctx):
    loop = asyncio.get_running_loop()
    loop.set_task_factory(asyncio.create_eager_task_factory(CTask))
    box = {}

    async def seen_state():
        box["state"], box["task"] = box["w"].state, box["w"]._task
        try:
            await box["w"].stop()
        except RuntimeError as exc:
            box["stop_err"] = str(exc)
        await asyncio.sleep(3600)
    w = make_watchdog(ctx, seen_state, stop_timeout=0.1, cancel_grace=0.1)
    box["w"] = w
    w.start()
    assert box["state"] is St.RUNNING and box["task"] is None and "start()" in box.get("stop_err", "")
    assert w._task is not None and w.state is St.RUNNING
    inv(w)
    assert await w.stop() is Out.STOPPED

    async def immediate_finish():
        return 1
    w = make_watchdog(ctx, immediate_finish)
    w.start()
    assert w._task.done() and w.state is St.RUNNING and not w.finalized
    assert await w.stop() is Out.STOPPED and w.task_result == "finished" and w._task is None

    async def immediate_error():
        raise ValueError("eager")
    w = make_watchdog(ctx, immediate_error)
    w.start()
    assert await w.stop() is Out.CHILD_ERROR and isinstance(w.child_exception, ValueError)

    w = make_watchdog(ctx, None)
    w._run = lambda: (_ for _ in ()).throw(OSError("factory"))
    with pytest.raises(OSError):
        w.start()
    assert w.state is St.IDLE
    assert await w.stop() is Out.NOT_STARTED        # leave no watchdog in IDLE for the fixture teardown


@pytest.mark.asyncio
async def test_tb38_same_time_completion_vs_timers_allowed_outcome_set_only(ctx):
    seen = set()
    for i in range(30):
        gate = ctx.gate()
        w, t = await started(ctx, swallower(gate), stop_timeout=0.02, cancel_grace=0.02)
        c = asyncio.create_task(w.stop())
        await asyncio.sleep(0.04 + 0.0005 * (i % 10) + type(w).TIMER_SLACK_S - 0.0025)
        gate.set()
        r = await c
        await settle(5)
        inv(w)
        assert r in (Out.STOPPED, Out.TIMED_OUT) and w.state is St.STOPPED and w.commits == 1
        seen.add((r, w.outcome))
    assert seen <= {(Out.STOPPED, Out.STOPPED), (Out.TIMED_OUT, Out.TIMED_OUT)}


@pytest.mark.asyncio
async def test_tb39_phases_are_neither_early_nor_late_nor_collapsed_under_a_coarse_clock(ctx):
    """Emulated 60 ms clock: asyncio runs a timer up to 60 ms early while the loop is awake (busy child).

    Not-before semantics (design section 12): no phase before its deadline (also on the reconcile path),
    no phase late by more than slack + loop latency, and the post-escalation window is at least
    ``cancel_grace`` (it must not collapse to zero because the escalation timer was mis-armed).
    """
    loop = asyncio.get_running_loop()
    res = 0.06
    loop._clock_resolution = res
    previous = GraphExecutionWatchdog.TIMER_SLACK_S
    GraphExecutionWatchdog.TIMER_SLACK_S = res + 0.001
    try:
        # reconcile path, deterministic (the emulated clock also shortens asyncio.sleep(), so no sleeps here):
        # a deadline 30 ms in the future must NOT be due, whatever the clock resolution
        rel0 = ctx.gate()
        w0, t0_ = await started(ctx, swallower(rel0), stop_timeout=30, cancel_grace=30)
        sole = asyncio.create_task(w0.stop())
        await settle()
        sole.cancel()
        await asyncio.gather(sole, return_exceptions=True)
        for h in w0._timers:
            h.cancel()
        w0._escalate_at = loop.time() + 0.03
        w0._abandon_at = loop.time() + 0.06
        w0._advance()
        assert t0_.cancel_calls == 1 and not w0._escalated, "escalation must not be taken before its deadline (reconcile path)"
        assert w0.state is St.STOPPING
        rel0.set()
        await settle(5)
        for te, cg in ((0.2, 0.0), (0.2, 0.1)):
            rel = ctx.gate()
            w, t = await started(ctx, busy_swallower(rel), stop_timeout=te, cancel_grace=cg)
            await asyncio.sleep(0.005)
            t0 = now()
            first = asyncio.create_task(w.stop())
            assert await first is Out.TIMED_OUT
            esc = t.cancel_times[-1] - t.cancel_times[0]
            total = w.abandon_time - t0
            eff_grace = w.abandon_time - t.cancel_times[-1]
            assert esc >= te - 1e-3, f"escalation must never be early: {esc:.4f} < {te}"
            assert esc <= te + 0.15, f"escalation unreasonably late: {esc:.4f}"
            assert total >= te + cg - 1e-3, f"abandonment must never be early: {total:.4f}"
            assert eff_grace >= cg - 1e-3, f"the post-escalation window must be at least cancel_grace: {eff_grace:.4f} < {cg}"
            rel.set()
            await settle(5)
    finally:
        GraphExecutionWatchdog.TIMER_SLACK_S = previous
        loop._clock_resolution = 1e-9


@pytest.mark.asyncio
async def test_tb40_indefinitely_pending_abandoned_child_is_retained_and_observable(ctx):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    assert await w.stop() is Out.TIMED_OUT
    await asyncio.sleep(0.3)
    assert w.state is St.ABANDONED and w.outcome is Out.TIMED_OUT and w._task is t and not t.done()
    assert not w.finalized and not w._timers and w.task_result is None and w.child_exception is None
    inv(w)
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED


@pytest.mark.asyncio
async def test_tb42_caller_cancelled_during_wait_does_not_cancel_the_child_or_disarm_supervision(ctx):
    gin, grel, rec = ctx.gate(), ctx.gate(), {}
    w, t = await started(ctx, held_cleanup(gin, grel, rec), stop_timeout=30, cancel_grace=30)
    c = asyncio.create_task(w.stop())
    await gin.wait()
    c.cancel()
    with pytest.raises(asyncio.CancelledError):
        await c
    assert c.cancelled() and t.cancel_calls == 1 and not t.done() and "cleanup" not in rec
    assert len(w._timers) == 2 and not any(h.cancelled() for h in w._timers)
    grel.set()
    await settle(5)


@pytest.mark.asyncio
async def test_tb44_wrong_loop_and_stopped_lifecycle_matrix(ctx):
    loop1 = asyncio.get_running_loop()
    loop2 = asyncio.new_event_loop()
    thread = threading.Thread(target=loop2.run_forever, daemon=True)
    thread.start()
    try:
        def foreign(coro_fn):
            return asyncio.run_coroutine_threadsafe(coro_fn(), loop2).result(5)

        async def probe(w):
            try:
                return await w.stop()
            except RuntimeError:
                return "RuntimeError"
        idle = make_watchdog(ctx, prompt())
        assert await loop1.run_in_executor(None, lambda: foreign(lambda: probe(idle))) is Out.NOT_STARTED
        rel = ctx.gate()
        w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
        assert await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w))) == "RuntimeError"
        assert w.state is St.RUNNING and t.cancel_calls == 0
        c = asyncio.create_task(w.stop())
        await asyncio.sleep(0.02)
        assert await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w))) == "RuntimeError"
        assert w.state is St.STOPPING
        await c
        assert await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w))) == "RuntimeError"
        assert w.state is St.ABANDONED
        rel.set()
        await settle(5)
        assert await loop1.run_in_executor(None, lambda: foreign(lambda: probe(w))) is Out.TIMED_OUT
        w2, t2 = await started(ctx, prompt(), stop_timeout=1, cancel_grace=1)
        results = []
        marshal = threading.Thread(
            target=lambda: results.append(asyncio.run_coroutine_threadsafe(w2.stop(), loop1).result(5)))
        marshal.start()
        while marshal.is_alive():
            await asyncio.sleep(0.01)
        assert results == [Out.STOPPED]
    finally:
        loop2.call_soon_threadsafe(loop2.stop)
        thread.join(2)


@pytest.mark.asyncio
async def test_f10_cancellation_accounting_the_watchdog_never_uncancels(ctx):
    for factory in (prompt, swallow_first, None):
        rel = ctx.gate()
        child = factory() if factory else swallower(rel)
        w, t = await started(ctx, child, stop_timeout=0.05, cancel_grace=0.05)
        await w.stop()
        assert t.cancelling() == t.cancel_calls
        rel.set()
        await settle(5)


@pytest.mark.asyncio
async def test_f09_start_failure_closes_the_coroutine_and_restores_idle(ctx):
    import warnings
    w = make_watchdog(ctx, prompt())
    loop = asyncio.get_running_loop()
    real = loop.create_task

    def boom(coro, **kw):
        raise OSError("create_task")
    loop.create_task = boom
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with pytest.raises(OSError):
                w.start()
            gc.collect()
        assert not [x for x in caught if "never awaited" in str(x.message)]
    finally:
        loop.create_task = real
    assert w.state is St.IDLE and w._loop is None and w._task is None
    inv(w)
    w.start()
    assert await w.stop() is Out.STOPPED


# ── T-B46: stop_timeout == 0 ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_tb46_zero_stop_timeout_elides_the_redundant_escalation(ctx):
    seen = []

    async def once_then_honor():
        while True:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                seen.append(1)
                if len(seen) >= 2:
                    raise
    w, t = await started(ctx, once_then_honor, stop_timeout=0, cancel_grace=0.1)
    out = await w.stop()
    await asyncio.sleep(0.02)
    assert out is Out.TIMED_OUT and w.state is St.ABANDONED
    assert len(seen) == 1, "exactly one CancelledError was delivered"
    assert t.cancel_calls == 1 and t.cancelling() == 1, "accounting is not inflated by a redundant cancel()"
    t.cancel()
    await settle(5)
    # both zero: immediate TIMED_OUT with no scheduling turn
    loop = asyncio.get_running_loop()
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0, cancel_grace=0)
    turned = []
    loop.call_soon(turned.append, 1)
    out = await w.stop()
    assert not turned and out is Out.TIMED_OUT and t.cancel_calls == 1
    rel.set()
    await settle(5)


# ── T-B48: randomized lifecycle fuzz (state-table invariants, sticky outcome, bounded cancels) ───


@pytest.mark.asyncio
async def test_tb48_randomized_lifecycle_invariants(ctx):
    cases = 40
    watch = []
    violations = []
    stop_monitor = asyncio.Event()

    async def monitor():
        while not stop_monitor.is_set():
            for w in list(watch):
                try:
                    inv(w)
                    assert w.abandon_entries_ok() if hasattr(w, "abandon_entries_ok") else True
                except AssertionError as exc:
                    violations.append(repr(exc))
            await asyncio.sleep(0.003)

    async def one_case(seed):
        rng = random.Random(seed)
        rel, gin, grel, rec, gate = ctx.gate(), ctx.gate(), ctx.gate(), {}, ctx.gate()
        kind = rng.choice(["prompt", "held", "swallow_first", "swallower", "raise_cleanup", "finish_alone", "done_early"])
        te, cg = rng.choice([0, 0.02, 0.05, 0.1]), rng.choice([0, 0.02, 0.05, 0.1])
        child = {"prompt": prompt(), "held": held_cleanup(gin, grel, rec), "swallow_first": swallow_first(rel),
                 "swallower": swallower(rel, rng.random() < 0.4), "raise_cleanup": raise_in_cleanup(),
                 "finish_alone": finish_when(gate, RuntimeError("x") if rng.random() < 0.3 else None),
                 "done_early": finish_when(gate)}[kind]
        w, t = await started(ctx, child, stop_timeout=te, cancel_grace=cg)
        watch.append(w)
        if kind == "done_early":
            gate.set()
        returned = []

        async def caller(offset, cancel_after):
            await asyncio.sleep(offset)
            c = asyncio.ensure_future(w.stop())
            if cancel_after is not None:
                await asyncio.sleep(cancel_after)
                c.cancel()
            try:
                returned.append(await c)
            except asyncio.CancelledError:
                pass
        callers = [asyncio.create_task(caller(rng.random() * 0.25, rng.random() * 0.15 if rng.random() < 0.4 else None))
                   for _ in range(rng.randint(1, 3))]
        callers.append(asyncio.create_task(caller(0.4 + rng.random() * 0.2, None)))
        loop = asyncio.get_running_loop()
        if kind == "finish_alone":
            loop.call_later(rng.random() * 0.5, gate.set)
        loop.call_later(0.2 + rng.random() * 0.5, lambda: (rel.set(), grel.set()))
        await asyncio.gather(*callers)
        for _ in range(200):
            if w.state is St.STOPPED:
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.02)
        assert w.state is St.STOPPED and w.finalized and w.commits == 1, f"seed {seed} {kind} te={te} cg={cg}: {w.state}"
        assert t.exception_calls <= 1 and t.cancel_calls <= 2, f"seed {seed}"
        assert all(r is w.outcome for r in returned), f"seed {seed}: {returned} vs {w.outcome}"
        if w.outcome is Out.STOPPED:
            assert w.task_result in ("finished", "cancelled"), f"seed {seed}: false STOPPED"

    mon = asyncio.create_task(monitor())
    await asyncio.gather(*[one_case(2000 + i) for i in range(cases)])
    stop_monitor.set()
    await mon
    assert not violations, violations[:3]


# ── logging containment: diagnostic logging must never alter the lifecycle (design sections 15, 17) ─────


class _FailingLogger:
    """Every logging method raises."""

    def __getattr__(self, name):
        def boom(*args, **kwargs):
            raise OSError("logging failed")
        return boom


@pytest.fixture
def failing_logger(monkeypatch):
    monkeypatch.setattr(wd_mod, "logger", _FailingLogger())


@pytest.mark.asyncio
async def test_logging_failure_cannot_escape_a_direct_stop_child_error(ctx, failing_logger):
    gate = ctx.gate()
    w, t = await started(ctx, finish_when(gate, RuntimeError("child failed")), stop_timeout=1, cancel_grace=1)
    gate.set()
    await asyncio.sleep(0)                           # the child is done; its done-callback has NOT run yet
    assert t.done() and not w.finalized
    assert await w.stop() is Out.CHILD_ERROR         # finalized by stop() itself; the failing log must not escape
    assert w.state is St.STOPPED and w.finalized and w.task_result == "error"
    assert isinstance(w.child_exception, RuntimeError)
    inv(w)


@pytest.mark.asyncio
async def test_logging_failure_during_exception_retrieval_failure_still_commits(ctx, failing_logger):
    gate = ctx.gate()
    w, t = await started(ctx, finish_when(gate, RuntimeError("c")), stop_timeout=1, cancel_grace=1)
    t.fail_exception = OSError("retrieval")
    gate.set()
    await asyncio.sleep(0)
    assert await w.stop() is Out.CHILD_ERROR
    assert w.finalized and w.state is St.STOPPED and isinstance(w.child_exception, OSError) and t.exception_calls == 1
    t.fail_exception = None
    t.exception()                                   # mark the child's own exception retrieved (no GC noise)
    inv(w)


@pytest.mark.asyncio
async def test_logging_failure_cannot_escape_a_direct_stop_abandonment(ctx, failing_logger):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    assert await w.stop() is Out.TIMED_OUT           # the abandonment is logged at ERROR: that must not escape
    assert w.state is St.ABANDONED and not w._timers and t.cancel_calls == 2
    inv(w)
    rel.set()
    await settle(5)
    assert w.state is St.STOPPED and w.outcome is Out.TIMED_OUT


@pytest.mark.asyncio
async def test_logging_failure_inside_the_timer_callbacks_is_contained(ctx, failing_logger):
    """Supervision by timers alone (the only caller is cancelled): a failing log must not reach the loop."""
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    caller = asyncio.create_task(w.stop())
    await settle()
    caller.cancel()
    await asyncio.gather(caller, return_exceptions=True)
    await asyncio.sleep(0.25)
    assert w.state is St.ABANDONED and w.outcome is Out.TIMED_OUT and t.cancel_calls == 2
    assert not ctx.handler_calls, "no exception may reach the event loop's handler"
    rel.set()
    await settle(5)


@pytest.mark.asyncio
async def test_logging_failure_while_cancelling_timers_still_commits(ctx, failing_logger):
    w, t = await started(ctx, prompt(), stop_timeout=5, cancel_grace=5)
    loop = asyncio.get_running_loop()
    real_call_at = loop.call_at
    reals = []

    def proxying(when, cb, *a, **k):
        handle = real_call_at(when, cb, *a, **k)
        if not _is_advance(cb):
            return handle
        reals.append(handle)
        return _FailingCancelHandle(handle)
    loop.call_at = proxying
    caller = asyncio.create_task(w.stop())
    await settle()
    del loop.call_at
    assert await caller is Out.STOPPED and w.finalized and w.state is St.STOPPED and not w._timers
    for handle in reals:
        handle.cancel()


@pytest.mark.asyncio
async def test_logging_failure_after_a_failed_escalation_cancel_is_contained(ctx, failing_logger):
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=0.05, cancel_grace=0.05)
    t.fail_cancel_at = 2                              # the escalating cancel() raises
    assert await w.stop() is Out.TIMED_OUT
    assert w.state is St.ABANDONED and t.cancel_calls == 2
    inv(w)
    rel.set()
    await settle(5)


@pytest.mark.asyncio
async def test_logging_failure_during_rollback_never_replaces_the_original_exception(ctx, failing_logger):
    w, t = await started(ctx, prompt(), stop_timeout=5, cancel_grace=5)
    loop = asyncio.get_running_loop()
    real = loop.call_at
    made = []

    def flaky(when, cb, *a, **k):
        if not _is_advance(cb):
            return real(when, cb, *a, **k)
        if made:
            raise OSError("timer 2")
        handle = real(when, cb, *a, **k)
        made.append(handle)
        return _FailingCancelHandle(handle)          # its rollback cancel() fails -> that failure is logged (and the log fails)
    loop.call_at = flaky
    try:
        with pytest.raises(OSError, match="timer 2"):
            await w.stop()
    finally:
        del loop.call_at
    assert w.state is St.RUNNING and not w._cancel_requested and t.cancel_calls == 0 and not w._timers
    made[0].cancel()
    inv(w)
    assert await w.stop() is Out.STOPPED


@pytest.mark.asyncio
async def test_logging_failure_in_the_done_callback_never_reaches_the_loop(ctx, failing_logger):
    gate = ctx.gate()
    w, t = await started(ctx, finish_when(gate, RuntimeError("late")), stop_timeout=1, cancel_grace=1)
    gate.set()
    await settle(6)                                   # the callback path finalizes with a failing logger
    assert w.finalized and w.state is St.STOPPED and w.outcome is Out.CHILD_ERROR
    assert not ctx.handler_calls


@pytest.mark.asyncio
async def test_logging_failure_cannot_escape_a_late_caller_abandonment(ctx, failing_logger):
    """The late caller (timers never ran, both deadlines overdue) performs the abandonment itself, inside
    stop(): the ERROR log written at that transition must not escape."""
    loop = asyncio.get_running_loop()
    rel = ctx.gate()
    w, t = await started(ctx, swallower(rel), stop_timeout=30, cancel_grace=30)
    first = asyncio.create_task(w.stop())
    await settle()
    first.cancel()
    await asyncio.gather(first, return_exceptions=True)
    for h in w._timers:
        h.cancel()                                   # white-box: no timer callback will run
    base = loop.time()
    w._escalate_at, w._abandon_at = base - 2.0, base - 1.0
    assert await w.stop() is Out.TIMED_OUT           # abandoned BY THIS CALLER; the failing log must not escape
    assert w.state is St.ABANDONED and t.cancel_calls == 2 and not w._timers
    inv(w)
    rel.set()
    await settle(5)
