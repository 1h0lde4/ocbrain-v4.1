"""
tests/test_worker_cancellation.py -- stage C-c (worker boundary)

``AbstractCognitiveWorker.execute()``: a native cancellation is NEVER converted into a failed
WorkerResult (issue #105). It propagates after bounded, best-effort bookkeeping: lifecycle state,
one ``worker.cancelled`` event ``{phase, work_completed}``, and a cancellation counter that is
distinct from the failure counter.

Study: docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md (handoff branch) section 13.1,
tests T-W1 .. T-W10. The state, the exception, the events and the counters are asserted
independently (T-W7).
"""

import asyncio
import time
from types import SimpleNamespace

import pytest

from core.events.event_stream import EventStream, SQLiteEventStore
from core.governance.governance_kernel import GovernanceVerdict, get_governance_kernel
from core.runtime.execution_context import ExecutionContext
from core.workers.base import AbstractCognitiveWorker, WorkerContext, WorkerResult, WorkerState


class SpyStream:
    """Delegates to a real EventStream; records every append; selected event types can hang."""

    def __init__(self, real, hang_on=()):
        self._real = real
        self._hang_on = set(hang_on)
        self.calls = []                      # (event_type, payload)
        self.entered = {}                    # event_type -> asyncio.Event set when the append is entered

    def entered_event(self, event_type):
        return self.entered.setdefault(event_type, asyncio.Event())

    async def append(self, event_type, **kwargs):
        self.calls.append((event_type, kwargs.get("payload")))
        self.entered_event(event_type).set()
        if event_type in self._hang_on:
            await asyncio.sleep(3600)
        return await self._real.append(event_type, **kwargs)

    def types(self):
        return [c[0] for c in self.calls]

    def payload(self, event_type):
        return [p for t, p in self.calls if t == event_type]

    def cancel_fields(self):
        """The C-c fields of every worker.cancelled payload (the runtime adds task_id/worker_id)."""
        return [{k: p[k] for k in ("phase", "work_completed")} for p in self.payload("worker.cancelled")]

    def __getattr__(self, name):
        return getattr(self._real, name)


class Sleeper(AbstractCognitiveWorker):
    worker_type = "Sleeper"
    started = None

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).started.set()
        await asyncio.sleep(3600)
        return WorkerResult(success=True)


class Quick(AbstractCognitiveWorker):
    worker_type = "Quick"

    async def _run(self, context: WorkerContext) -> WorkerResult:
        return WorkerResult(success=True, output="done")


class Boom(AbstractCognitiveWorker):
    worker_type = "Boom"

    async def _run(self, context: WorkerContext) -> WorkerResult:
        raise ValueError("ordinary failure")


def _worker(cls, tmp_path, governance=None, **spy_kw):
    real = EventStream(SQLiteEventStore(db_path=str(tmp_path / "events.db")))
    spy = SpyStream(real, **spy_kw)
    worker = cls(governance=governance or get_governance_kernel(), event_stream=spy)
    return worker, spy


def _ctx():
    return ExecutionContext(metadata={"query": "q"})


async def _cancel_when(task, flag_event):
    await asyncio.wait_for(flag_event.wait(), 5)
    task.cancel()


@pytest.fixture(autouse=True)
def _fresh_sleeper_flag():
    Sleeper.started = asyncio.Event()


# ── T-W1: cancel during the awaited worker.started emission ───────────────────────────────────


@pytest.mark.asyncio
async def test_w1_cancel_during_started_emission_propagates_with_consistent_state(tmp_path):
    worker, spy = _worker(Quick, tmp_path, hang_on={"worker.started"})
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, spy.entered_event("worker.started"))
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelled()
    assert worker.state is WorkerState.CANCELLED          # was left RUNNING before C-c (probe P2)
    assert spy.cancel_fields() == [{"phase": "event_emission", "work_completed": False}]
    assert worker.stats()["total_failures"] == 0


# ── T-W2: cancel during _run() ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_w2_cancel_during_run_propagates_and_returns_no_failed_result(tmp_path):
    worker, spy = _worker(Sleeper, tmp_path)
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, Sleeper.started)
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelled(), "a native cancellation must not be converted into a returned (failed) result"
    assert worker.state is WorkerState.CANCELLED
    assert spy.cancel_fields() == [{"phase": "run", "work_completed": False}]
    assert "worker.completed" not in spy.types() and "worker.failed" not in spy.types()


# ── T-W3 / T-W6: cancel after _run() returned (work done) ─────────────────────────────────────


@pytest.mark.asyncio
async def test_w3_w6_cancel_after_run_keeps_the_work_state_and_says_the_work_completed(tmp_path):
    worker, spy = _worker(Quick, tmp_path, hang_on={"worker.completed"})
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, spy.entered_event("worker.completed"))
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelled()
    assert worker.state is WorkerState.COMPLETED          # the finished work is not described as undone (P3)
    assert spy.cancel_fields() == [{"phase": "post_run", "work_completed": True}]
    assert worker.stats()["total_failures"] == 0


# ── T-W4: a second cancellation during the cleanup ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_w4_second_cancel_during_the_cancelled_emission_propagates_at_once(tmp_path, caplog):
    worker, spy = _worker(Sleeper, tmp_path, hang_on={"worker.cancelled"})
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, Sleeper.started)
    await asyncio.wait_for(spy.entered_event("worker.cancelled").wait(), 5)    # cleanup is now in flight
    n_calls = len(spy.calls)
    task.cancel()                                          # the second cancellation
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 2)
    assert task.cancelled()
    assert len(spy.calls) == n_calls, "no further await/event after the second cancellation"
    assert worker.stats()["total_cancellations"] == 1, "counted once"
    # The second cancellation must take the CancelledError branch: it is not an "abandoned emission"
    # (that branch is for ordinary failures and the bound) and must not be swallowed and logged.
    assert not [r for r in caplog.records if "emission abandoned" in r.getMessage()], \
        "a second cancellation must propagate, not be swallowed as an abandoned emission"


# ── T-W5: bounded cleanup ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_w5_a_hanging_cancelled_emission_is_abandoned_after_the_bound(tmp_path, monkeypatch):
    worker, spy = _worker(Sleeper, tmp_path, hang_on={"worker.cancelled"})
    monkeypatch.setattr(AbstractCognitiveWorker, "CANCEL_CLEANUP_TIMEOUT_S", 0.1)
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, Sleeper.started)
    t0 = time.monotonic()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 3)                    # a hang would raise TimeoutError here instead
    elapsed = time.monotonic() - t0
    assert task.cancelled() and elapsed < 1.5, f"cleanup must be bounded, took {elapsed:.2f}s"
    assert worker.state is WorkerState.CANCELLED


# ── T-W8 / T-W10: unchanged behaviour (guards) ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_w8_ordinary_failure_is_unchanged(tmp_path):
    worker, spy = _worker(Boom, tmp_path)
    result = await worker.execute(_ctx())
    assert result.success is False and "ordinary failure" in result.error
    assert "worker.failed" in spy.types() and "worker.cancelled" not in spy.types()
    stats = worker.stats()
    assert stats["total_failures"] == 1 and stats["total_cancellations"] == 0
    assert worker.state is WorkerState.FAILED


@pytest.mark.asyncio
async def test_success_path_is_unchanged(tmp_path):
    worker, spy = _worker(Quick, tmp_path)
    result = await worker.execute(_ctx())
    assert result.success is True and result.output == "done"
    assert spy.types()[:1] == ["worker.started"] and "worker.completed" in spy.types()
    assert "worker.cancelled" not in spy.types() and worker.state is WorkerState.COMPLETED


@pytest.mark.asyncio
async def test_w10_governance_rejection_is_unchanged(tmp_path):
    class Rejecting:
        def evaluate_action(self, action):
            return SimpleNamespace(verdict=GovernanceVerdict.REJECT, reason="not today", governor="TestGovernor")
    worker, spy = _worker(Quick, tmp_path, governance=Rejecting())
    result = await worker.execute(_ctx())
    assert result.success is False and "Governance rejected" in result.error
    assert "worker.rejected" in spy.types() and "worker.started" not in spy.types()
    assert worker.stats()["total_failures"] == 1


# ── T-W9: a cancellation is not a failure ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_w9_cancellation_is_counted_separately_from_failures(tmp_path):
    worker, spy = _worker(Sleeper, tmp_path)
    task = asyncio.ensure_future(worker.execute(_ctx()))
    await _cancel_when(task, Sleeper.started)
    with pytest.raises(asyncio.CancelledError):
        await task
    stats = worker.stats()
    assert stats["total_failures"] == 0                    # was +1 before C-c
    assert stats["total_cancellations"] == 1
    assert stats["total_executions"] == 1
