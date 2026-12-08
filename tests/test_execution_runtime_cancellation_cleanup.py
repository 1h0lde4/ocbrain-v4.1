"""
tests/test_execution_runtime_cancellation_cleanup.py — stage C-a

ExecutionRuntime.invoke(): WorkingMemory is cleared FIRST, synchronously, on
every exit path (including CancelledError), before any awaited runtime event,
and no ordinary ``execution.completed`` event is published for an invocation
that is leaving by cancellation.

Study references (docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md,
on the handoff branch): §11.2 C-a; tests T-R1 (three cases) and T-R15.

Scope: C-a only. Worker.execute() still converts a cancellation into a failed
result today (issue #105, stage C-c); these tests therefore drive the runtime
with workers that let CancelledError propagate out of execute(), which is the
only situation in which invoke() ever sees one. Nothing here asserts or
requires ``worker.cancelled`` events (that is C-c).
"""

import asyncio
import logging

import pytest

from core.events.event_stream import EventStream, SQLiteEventStore
from core.governance.governance_kernel import get_governance_kernel
from core.runtime.execution_context import ExecutionContext
from core.runtime.execution_runtime import ExecutionRuntime
from core.runtime.worker_registry import WorkerRegistry
from core.runtime.working_memory import WorkingMemory
from core.workers.base import AbstractCognitiveWorker, WorkerContext, WorkerResult

SCRATCH_KEY = "scratch"


# ── Test workers ──────────────────────────────────────────────────────────────


class EchoWorker(AbstractCognitiveWorker):
    worker_type = "EchoWorker"

    async def _run(self, context: WorkerContext) -> WorkerResult:
        return WorkerResult(success=True, output="ok")


class FailingWorker(AbstractCognitiveWorker):
    worker_type = "FailingWorker"

    async def _run(self, context: WorkerContext) -> WorkerResult:
        raise RuntimeError("deliberate failure")


class PropagatingCancelWorker(AbstractCognitiveWorker):
    """execute() lets a native cancellation propagate (post-C-c behaviour)."""

    worker_type = "PropagatingCancelWorker"
    started = False

    async def execute(self, context):  # type: ignore[override]
        type(self).started = True
        await asyncio.sleep(3600)
        return WorkerResult(success=True)

    async def _run(self, context: WorkerContext) -> WorkerResult:  # pragma: no cover
        return WorkerResult(success=True)


class ImmediateCancelWorker(AbstractCognitiveWorker):
    """execute() raises CancelledError without ever suspending."""

    worker_type = "ImmediateCancelWorker"

    async def execute(self, context):  # type: ignore[override]
        raise asyncio.CancelledError()

    async def _run(self, context: WorkerContext) -> WorkerResult:  # pragma: no cover
        return WorkerResult(success=True)


# ── Helpers ───────────────────────────────────────────────────────────────────


class SpyStream:
    """Delegates to a real EventStream and records each append().

    ``wm`` is the WorkingMemory under test: the number of keys it holds at the
    moment of each append is recorded, which proves ordering. ``block_on``
    makes the matching append() suspend forever (to deliver a cancellation
    during the awaited runtime event).
    """

    def __init__(self, real: EventStream, wm: WorkingMemory, block_on: str = ""):
        self._real = real
        self._wm = wm
        self._block_on = block_on
        self.calls: list = []          # (event_type, wm_len_at_call, kwargs)
        self.blocked = False

    async def append(self, event_type: str, **kwargs):
        self.calls.append((event_type, len(self._wm), kwargs))
        if event_type == self._block_on:
            self.blocked = True
            await asyncio.sleep(3600)
        return await self._real.append(event_type, **kwargs)

    def types(self) -> list:
        return [c[0] for c in self.calls]

    def __getattr__(self, name):
        return getattr(self._real, name)


def _runtime(tmp_path, wm: WorkingMemory, *worker_classes, block_on: str = ""):
    registry = WorkerRegistry()
    for cls in worker_classes:
        registry.register(cls)
    real = EventStream(SQLiteEventStore(db_path=str(tmp_path / "events.db")))
    spy = SpyStream(real, wm, block_on=block_on)
    runtime = ExecutionRuntime(
        worker_registry=registry,
        governance=get_governance_kernel(),
        event_stream=spy,
    )
    return runtime, spy


def _context(wm: WorkingMemory) -> ExecutionContext:
    wm.set(SCRATCH_KEY, "x")
    return ExecutionContext(working_memory=wm, metadata={"query": "q"})


async def _run_until_started(coro, flag) -> "asyncio.Task":
    task = asyncio.ensure_future(coro)
    for _ in range(500):
        if flag():
            return task
        await asyncio.sleep(0.005)
    task.cancel()
    raise AssertionError("worker never started")


class ExplodingWorkingMemory(WorkingMemory):
    def clear(self) -> None:
        raise RuntimeError("clear exploded")


# ── T-R1: WorkingMemory cleared on success / ordinary failure / native cancel ─


class TestWorkingMemoryClearedOnEveryExit:
    @pytest.mark.asyncio
    async def test_cleared_on_success(self, tmp_path):
        wm = WorkingMemory()
        runtime, _ = _runtime(tmp_path, wm, EchoWorker)
        ctx = _context(wm)
        result = await runtime.invoke("EchoWorker", context=ctx)
        assert result.success is True
        assert wm.has(SCRATCH_KEY) is False and len(wm) == 0

    @pytest.mark.asyncio
    async def test_cleared_on_ordinary_failure(self, tmp_path):
        wm = WorkingMemory()
        runtime, _ = _runtime(tmp_path, wm, FailingWorker)
        ctx = _context(wm)
        result = await runtime.invoke("FailingWorker", context=ctx)
        assert result.success is False and "deliberate failure" in result.error
        assert len(wm) == 0

    @pytest.mark.asyncio
    async def test_cleared_on_native_cancel(self, tmp_path):
        wm = WorkingMemory()
        runtime, _ = _runtime(tmp_path, wm, PropagatingCancelWorker)
        ctx = _context(wm)
        PropagatingCancelWorker.started = False
        task = await _run_until_started(
            runtime.invoke("PropagatingCancelWorker", context=ctx),
            lambda: PropagatingCancelWorker.started,
        )
        assert wm.has(SCRATCH_KEY) is True            # still held while the worker runs
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert len(wm) == 0                            # cleared although the cancel escaped


# ── T-R15: no ordinary execution.completed on the cancellation path ───────────


class TestNoCompletedEventOnCancellationPath:
    @pytest.mark.asyncio
    async def test_no_execution_completed_and_no_failure_count(self, tmp_path):
        wm = WorkingMemory()
        runtime, spy = _runtime(tmp_path, wm, PropagatingCancelWorker)
        ctx = _context(wm)
        PropagatingCancelWorker.started = False
        task = await _run_until_started(
            runtime.invoke("PropagatingCancelWorker", context=ctx),
            lambda: PropagatingCancelWorker.started,
        )
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert "execution.completed" not in spy.types()
        stats = runtime.stats()
        assert stats["total_invocations"] == 1
        assert stats["total_failures"] == 0            # a cancellation is not counted as a failure here

    @pytest.mark.asyncio
    async def test_ordinary_paths_still_publish_exactly_one_completed_event(self, tmp_path):
        for cls, success in ((EchoWorker, True), (FailingWorker, False)):
            wm = WorkingMemory()
            runtime, spy = _runtime(tmp_path, wm, cls)
            await runtime.invoke(cls.__name__, context=_context(wm))
            completed = [c for c in spy.calls if c[0] == "execution.completed"]
            assert len(completed) == 1
            payload = completed[0][2]["payload"]
            assert set(payload) == {"request_id", "worker_type", "worker_id", "success", "duration_ms", "error"}
            assert payload["success"] is success
            assert completed[0][2]["source"] == "ExecutionRuntime"


# ── Ordering: clear BEFORE the awaited runtime event ──────────────────────────


class TestCleanupPrecedesTheAwaitedEvent:
    @pytest.mark.asyncio
    async def test_normal_path_clears_before_execution_completed(self, tmp_path):
        wm = WorkingMemory()
        runtime, spy = _runtime(tmp_path, wm, EchoWorker)
        await runtime.invoke("EchoWorker", context=_context(wm))
        completed = [c for c in spy.calls if c[0] == "execution.completed"]
        assert len(completed) == 1
        assert completed[0][1] == 0, "WorkingMemory must already be empty when the runtime event is appended"

    @pytest.mark.asyncio
    async def test_cancel_delivered_during_the_runtime_event_leaves_nothing_behind(self, tmp_path):
        wm = WorkingMemory()
        runtime, spy = _runtime(tmp_path, wm, EchoWorker, block_on="execution.completed")
        ctx = _context(wm)
        task = asyncio.ensure_future(runtime.invoke("EchoWorker", context=ctx))
        for _ in range(500):
            if spy.blocked:
                break
            await asyncio.sleep(0.005)
        assert spy.blocked, "runtime event emission never started"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(wm) == 0
        assert runtime.stats()["total_failures"] == 0


# ── Synchronous: no scheduling turn before the cleanup ────────────────────────


class TestCleanupIsSynchronous:
    @pytest.mark.asyncio
    async def test_no_loop_turn_between_the_cancel_and_the_cleanup(self, tmp_path):
        wm = WorkingMemory()
        runtime, spy = _runtime(tmp_path, wm, ImmediateCancelWorker)
        ctx = _context(wm)
        turned = []
        asyncio.get_running_loop().call_soon(turned.append, 1)
        with pytest.raises(asyncio.CancelledError):
            await runtime.invoke("ImmediateCancelWorker", context=ctx)
        assert turned == [], "the event loop must not have run any other callback before the cleanup"
        assert len(wm) == 0
        assert "execution.completed" not in spy.types()


# ── A failing cleanup never replaces the in-flight exception or the result ────


class TestCleanupFailureIsContained:
    @pytest.mark.asyncio
    async def test_cleanup_failure_does_not_mask_cancellation(self, tmp_path, caplog):
        wm = ExplodingWorkingMemory()
        runtime, _ = _runtime(tmp_path, wm, PropagatingCancelWorker)
        ctx = _context(wm)
        PropagatingCancelWorker.started = False
        task = await _run_until_started(
            runtime.invoke("PropagatingCancelWorker", context=ctx),
            lambda: PropagatingCancelWorker.started,
        )
        with caplog.at_level(logging.WARNING):
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert any("WorkingMemory cleanup failed" in r.getMessage() for r in caplog.records)

    @pytest.mark.asyncio
    async def test_cleanup_failure_on_the_normal_path_still_returns_the_result(self, tmp_path, caplog):
        wm = ExplodingWorkingMemory()
        runtime, spy = _runtime(tmp_path, wm, EchoWorker)
        with caplog.at_level(logging.WARNING):
            result = await runtime.invoke("EchoWorker", context=_context(wm))
        assert result.success is True
        assert "execution.completed" in spy.types()
        assert any("WorkingMemory cleanup failed" in r.getMessage() for r in caplog.records)
