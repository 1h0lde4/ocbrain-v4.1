"""
tests/test_workflow_cancellation.py -- stage C-d (WorkflowRuntime boundary of issue #105)

A native ``asyncio.CancelledError`` delivered to a workflow task must (study sections 9.3-9.5, 11, 13.2, 13.5):

* propagate (``execute()`` never converts it into a result) after ONE finalization path ran at whatever await
  it landed on -- before ``watchdog.start()``, in each ``watchdog.stop()`` site, in the terminal emissions;
* never be retried or branched on as an ordinary failure, and never be counted as one;
* leave the graph terminal and MONOTONIC (completed predecessors stay COMPLETED; the active node and the
  root become CANCELLED; never-started nodes stay PENDING; nothing terminal is rewritten);
* publish ``execution.cancelled`` and ``workflow.completed{success:false, cancelled:true}`` best-effort and
  bounded, a second cancellation propagating at once;
* terminate event-stream subscribers WITHOUT depending on any event having been persisted or broadcast;
* leave no watchdog task behind.

Evidence classes are kept apart: these are production-class tests of the real ``WorkflowRuntime``,
``ExecutionRuntime``, workers, graph, registry and watchdog; only the event store is wrapped (SpyStream).
"""

import asyncio
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.events.event_stream import EventStream, SQLiteEventStore
from core.runtime.execution_graph import (
    ExecutionGraph, ExecutionRegistry, ExecutionStatus, execution_registry,
)
from core.runtime.execution_runtime import ExecutionRuntime
from core.runtime.watchdog import GraphExecutionWatchdog
from core.runtime.worker_registry import WorkerRegistry
from core.governance.governance_kernel import get_governance_kernel
from core.workers.base import AbstractCognitiveWorker, WorkerContext, WorkerResult
from core.workflow.definition import (
    NodeStatus, RetryPolicy, WorkflowDefinition, WorkflowEdge, WorkflowNode,
)
from core.workflow.runtime import WorkflowRuntime


# ── Event store spy ───────────────────────────────────────────────────────────────────────────


class SpyStream:
    """Delegates to a real EventStream and records every append.

    * ``block_once(type, where)`` makes the FIRST matching append hang (the test cancels the task there);
    * ``hang_types`` / ``raise_types`` make every append of that type hang / raise;
    * ``delivered`` lists only appends that actually completed.
    """

    def __init__(self, real):
        self._real = real
        self.calls = []                 # (event_type, payload), every attempt
        self.delivered = []             # (event_type, payload), completed appends
        self._rules = []                # [event_type, predicate, entered_event, fired]
        self.hang_types = set()
        self.raise_types = set()

    def block_once(self, event_type, where=None):
        entered = asyncio.Event()
        self._rules.append([event_type, where or (lambda p: True), entered, False])
        return entered

    async def append(self, event_type, **kwargs):
        payload = kwargs.get("payload")
        self.calls.append((event_type, payload))
        for rule in self._rules:
            if not rule[3] and rule[0] == event_type and rule[1](payload):
                rule[3] = True
                rule[2].set()
                await asyncio.sleep(3600)
        if event_type in self.hang_types:
            await asyncio.sleep(3600)
        if event_type in self.raise_types:
            raise RuntimeError("deliberate event store failure")
        result = await self._real.append(event_type, **kwargs)
        self.delivered.append((event_type, payload))
        return result

    def delivered_types(self):
        return [t for t, _ in self.delivered]

    def delivered_payloads(self, event_type):
        return [p for t, p in self.delivered if t == event_type]

    def __getattr__(self, name):
        return getattr(self._real, name)


# ── Workers ───────────────────────────────────────────────────────────────────────────────────


class Quick(AbstractCognitiveWorker):
    worker_type = "Quick"

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).invocations.append((context.metadata or {}).get("node_id"))
        return WorkerResult(success=True, output="quick")

    invocations: list = []


class Sleeper(AbstractCognitiveWorker):
    """Blocks inside _run() until cancelled (a worker that does not cooperate with any token)."""

    worker_type = "Sleeper"
    started = None
    invocations: list = []

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).invocations.append((context.metadata or {}).get("node_id"))
        type(self).started.set()
        await asyncio.sleep(3600)
        return WorkerResult(success=True)


class Recovery(AbstractCognitiveWorker):
    worker_type = "Recovery"
    invocations: list = []

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).invocations.append((context.metadata or {}).get("node_id"))
        return WorkerResult(success=True, output="recovered")


class Flaky(AbstractCognitiveWorker):
    worker_type = "Flaky"
    attempts = 0

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).attempts += 1
        return WorkerResult(success=False, error="transient failure")


@pytest.fixture(autouse=True)
def _fresh_state():
    Sleeper.started = asyncio.Event()
    Sleeper.invocations = []
    Quick.invocations = []
    Recovery.invocations = []
    Flaky.attempts = 0


# ── Helpers ───────────────────────────────────────────────────────────────────────────────────


def _runtime(tmp_path, *worker_classes):
    real = EventStream(SQLiteEventStore(db_path=str(tmp_path / "events.db")))
    spy = SpyStream(real)
    registry = WorkerRegistry()
    for cls in worker_classes:
        registry.register(cls)
    exec_rt = ExecutionRuntime(worker_registry=registry, governance=get_governance_kernel(),
                               event_stream=spy)
    return WorkflowRuntime(execution_runtime=exec_rt, event_stream=spy), spy


def _chain(*nodes):
    """A linear workflow n0 -> n1 -> ...; ``nodes`` are (node_id, worker_type[, kwargs])."""
    built = []
    for item in nodes:
        node_id, worker_type, *rest = item
        built.append(WorkflowNode(node_id=node_id, worker_type=worker_type, **(rest[0] if rest else {})))
    edges = [WorkflowEdge(from_node=a.node_id, to_node=b.node_id) for a, b in zip(built, built[1:])]
    return WorkflowDefinition(workflow_id="wf-cancel", name="wf-cancel", nodes=built, edges=edges,
                              entry_node=built[0].node_id)


def _start(runtime, definition, execution_id):
    return asyncio.ensure_future(runtime.execute(
        definition, query="q", metadata={"execution_id": execution_id}))


async def _cancel_when(task, entered):
    await asyncio.wait_for(entered.wait(), 5)
    task.cancel()


async def _settle(task):
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 10)
    for _ in range(5):
        await asyncio.sleep(0)


def _watchdog_tasks():
    return [t for t in asyncio.all_tasks()
            if not t.done() and "GraphExecutionWatchdog" in getattr(t.get_coro(), "__qualname__", "")]


def _statuses(graph):
    return {nid: node.status for nid, node in graph._nodes.items()}


def _root_payloads(spy, event_type, exec_id):
    return [p for p in spy.delivered_payloads(event_type) if p.get("execution_id") == exec_id]


def _root_terminal(spy, exec_id):
    """The ROOT execution's terminal events. (ExecutionRuntime also emits a per-invocation
    ``execution.completed`` for each worker call; it carries no execution_id and is not a root outcome.)"""
    return [t for t, p in spy.delivered
            if t in ("execution.completed", "execution.failed", "execution.cancelled")
            and p.get("execution_id") == exec_id]


# ── T-R2 / T-R3 / T-R9 / T-R13: no retry, no error branch, no successor; execute() re-raises ──────


@pytest.mark.asyncio
async def test_r2_r3_r9_r13_native_cancel_is_not_retried_branched_or_continued(tmp_path):
    runtime, spy = _runtime(tmp_path, Quick, Sleeper, Recovery)
    definition = _chain(
        ("a", "Sleeper", {"retry_policy": RetryPolicy(max_retries=2, backoff_seconds=0.0),
                          "error_branch": "rec"}),
        ("b", "Quick"),
    )
    definition.nodes.append(WorkflowNode(node_id="rec", worker_type="Recovery"))
    task = _start(runtime, definition, "x-r2")
    await _cancel_when(task, Sleeper.started)
    await _settle(task)

    assert task.cancelled(), "execute() must re-raise the cancellation, not return a result (T-R13)"
    assert Sleeper.invocations == ["a"], "no retry attempt after a native cancel (T-R2)"
    assert Recovery.invocations == [], "no error branch after a native cancel (T-R3)"
    assert Quick.invocations == [], "no successor traversal after a native cancel (T-R9)"
    stats = runtime.stats()
    assert stats["total_cancellations"] == 1 and stats["total_failures"] == 0


# ── T-R14: monotonic finalization (graph, node_states, events) ────────────────────────────────


@pytest.mark.asyncio
async def test_r14_finalization_is_monotonic_and_events_agree(tmp_path):
    runtime, spy = _runtime(tmp_path, Quick, Sleeper)
    exec_id = "x-r14"
    definition = _chain(("a", "Quick"), ("b", "Sleeper"), ("c", "Quick"))
    task = _start(runtime, definition, exec_id)
    await _cancel_when(task, Sleeper.started)
    await _settle(task)

    graph = execution_registry.get(exec_id)
    st = _statuses(graph)
    assert st[exec_id] is ExecutionStatus.CANCELLED            # root
    assert st["a"] is ExecutionStatus.COMPLETED                # completed predecessor stays COMPLETED
    assert st["b"] is ExecutionStatus.CANCELLED                # the active node
    assert st["c"] is ExecutionStatus.PENDING                  # never started: not relabelled
    assert graph.root.completed_at > 0 and graph._nodes["b"].completed_at > 0
    assert graph._nodes["c"].completed_at == 0

    types = spy.delivered_types()
    assert len(_root_payloads(spy, "execution.cancelled", exec_id)) == 1
    assert _root_terminal(spy, exec_id) == ["execution.cancelled"], "one root terminal event, and it is not completed/failed"
    assert "execution.node.failed" not in types, "no FAILED -> COMPLETED history for a cancelled run (P8)"
    completed = spy.delivered_payloads("workflow.completed")
    assert len(completed) == 1
    assert completed[0]["success"] is False and completed[0]["cancelled"] is True

    ev = _root_payloads(spy, "execution.cancelled", exec_id)[0]
    assert ev["mechanism"] == "task_cancel"
    assert ev["observed"] == "node_stack_unwound", "never claims the workflow TASK has terminated"
    assert ev["phase"] == "execute" and ev["cleanup"] == "complete" and ev["effects"] == "unknown"
    assert ev["status"] == "cancelled" and "cause" in ev


@pytest.mark.asyncio
async def test_r14_workflow_node_states_record_the_cancelled_node(tmp_path):
    runtime, _ = _runtime(tmp_path, Quick, Sleeper)
    definition = _chain(("a", "Quick"), ("b", "Sleeper"), ("c", "Quick"))
    captured = {}
    real_run = runtime._run

    async def spying_run(defn, instance_id, node_states, node_results, **kw):
        captured["states"] = node_states
        return await real_run(defn, instance_id, node_states, node_results, **kw)

    runtime._run = spying_run
    task = _start(runtime, definition, "x-r14b")
    await _cancel_when(task, Sleeper.started)
    await _settle(task)
    states = {nid: s.status for nid, s in captured["states"].items()}
    assert states == {"a": NodeStatus.COMPLETED, "b": NodeStatus.CANCELLED, "c": NodeStatus.PENDING}


# ── T-R10 and the L-1 sites: cancellation at EVERY await ──────────────────────────────────────


def _root(exec_id, status=None):
    return lambda p: p.get("execution_id") == exec_id and p.get("node_id") == exec_id \
        and (status is None or p.get("status") == status)


# (id, event type to block, predicate factory, worker, expected root status, expected phase)
EVENT_POINTS = [
    ("preparing", "execution.node.status", lambda e: _root(e, "running"), "Quick", "cancelled", "preparing"),
    ("workflow_started", "workflow.started", lambda e: None, "Quick", "cancelled", "workflow_started"),
    ("root_status", "execution.node.status", lambda e: _root(e, "completed"), "Quick", "completed", "root_status"),
    ("terminal_event", "execution.completed", lambda e: _root(e), "Quick", "completed", "terminal_event"),
    ("workflow_completed", "workflow.completed", lambda e: None, "Quick", "completed", "workflow_completed"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("name,event_type,where,worker,root_expected,phase", EVENT_POINTS,
                         ids=[p[0] for p in EVENT_POINTS])
async def test_r10_cancel_at_each_event_await_finalizes_once(tmp_path, name, event_type, where, worker,
                                                             root_expected, phase):
    runtime, spy = _runtime(tmp_path, Quick)
    exec_id = f"x-r10-{name}"
    entered = spy.block_once(event_type, where(exec_id))
    task = _start(runtime, _chain(("a", worker)), exec_id)
    await _cancel_when(task, entered)
    await _settle(task)

    assert task.cancelled()
    assert _watchdog_tasks() == [], "no GraphExecutionWatchdog task may survive the cancellation (T-R10)"
    graph = execution_registry.get(exec_id)
    assert graph.root.status.value == root_expected
    assert execution_registry.is_finished(exec_id)
    stats = runtime.stats()
    assert stats["total_cancellations"] == 1 and stats["total_failures"] == 0

    terminal = _root_terminal(spy, exec_id)
    assert len(terminal) == 1, f"exactly one root terminal event, got {terminal}"
    wf = spy.delivered_payloads("workflow.completed")
    assert len(wf) == 1 and wf[0]["cancelled"] is True
    if root_expected == "cancelled":
        assert terminal == ["execution.cancelled"] and wf[0]["success"] is False
        assert _root_payloads(spy, "execution.cancelled", exec_id)[0]["phase"] == phase
        assert _root_payloads(spy, "execution.cancelled", exec_id)[0]["effects"] == "none"
    else:
        # D-09: the decided outcome is retained, never downgraded; the cancellation is recorded.
        assert terminal == ["execution.completed"] and wf[0]["success"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("site", ["validation_failure", "normal_end"])
async def test_r10_cancel_inside_each_watchdog_stop_site(tmp_path, monkeypatch, site):
    runtime, spy = _runtime(tmp_path, Quick)
    entered = asyncio.Event()
    real_stop = GraphExecutionWatchdog.stop
    calls = {"n": 0}

    async def stop_hangs_once(self):
        calls["n"] += 1
        if calls["n"] == 1:
            entered.set()
            await asyncio.sleep(3600)
        return await real_stop(self)

    monkeypatch.setattr(GraphExecutionWatchdog, "stop", stop_hangs_once)
    exec_id = f"x-site-{site}"
    definition = _chain(("a", "Quick"))
    if site == "validation_failure":
        definition.entry_node = "missing"          # validate() rejects it -> the first stop() site
    task = _start(runtime, definition, exec_id)
    await _cancel_when(task, entered)
    await _settle(task)

    assert task.cancelled() and calls["n"] == 2, "the finalizer must stop the watchdog it found unstopped"
    assert _watchdog_tasks() == []
    graph = execution_registry.get(exec_id)
    expected = ExecutionStatus.CANCELLED if site == "validation_failure" else ExecutionStatus.COMPLETED
    assert graph.root.status is expected
    assert runtime.stats()["total_failures"] == (1 if site == "validation_failure" else 0), \
        "the validation failure was already counted as a failure by the run itself; the cancel adds none"
    assert runtime.stats()["total_cancellations"] == 1
    assert execution_registry.is_finished(exec_id)


# ── Finalizer: second cancellation, bound, best-effort ────────────────────────────────────────


@pytest.mark.asyncio
async def test_second_cancellation_during_finalization_propagates_at_once_and_graph_is_final(tmp_path):
    runtime, spy = _runtime(tmp_path, Quick, Sleeper)
    exec_id = "x-second"
    spy.hang_types.add("execution.cancelled")                 # the finalizer's own emission hangs
    task = _start(runtime, _chain(("a", "Sleeper")), exec_id)
    await _cancel_when(task, Sleeper.started)
    deadline = time.monotonic() + 5
    while not any(t == "execution.cancelled" for t, _ in spy.calls) and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    n_calls = len(spy.calls)
    task.cancel()                                             # the second cancellation
    await _settle(task)
    assert len(spy.calls) == n_calls, "no further await/event after the second cancellation"
    graph = execution_registry.get(exec_id)
    assert graph.root.status is ExecutionStatus.CANCELLED and graph._nodes["a"].status is ExecutionStatus.CANCELLED
    assert execution_registry.is_finished(exec_id)
    assert runtime.stats()["total_cancellations"] == 1, "counted once"


@pytest.mark.asyncio
async def test_finalization_is_bounded_when_the_event_store_hangs(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    runtime.CANCEL_FINALIZE_TIMEOUT_S = 0.2
    spy.hang_types.update({"execution.cancelled", "workflow.completed"})
    exec_id = "x-bounded"
    task = _start(runtime, _chain(("a", "Sleeper")), exec_id)
    await _cancel_when(task, Sleeper.started)
    t0 = time.monotonic()
    await _settle(task)
    assert time.monotonic() - t0 < 3, "finalization must be bounded"
    assert execution_registry.get(exec_id).root.status is ExecutionStatus.CANCELLED
    assert execution_registry.is_finished(exec_id)


@pytest.mark.asyncio
async def test_event_store_failure_never_replaces_the_cancellation(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    spy.raise_types.update({"execution.cancelled", "workflow.completed"})
    exec_id = "x-store-fails"
    task = _start(runtime, _chain(("a", "Sleeper")), exec_id)
    await _cancel_when(task, Sleeper.started)
    await _settle(task)
    assert task.cancelled()
    assert execution_registry.get(exec_id).root.status is ExecutionStatus.CANCELLED


# ── T-R11 (guard), T-R12 (isolation) ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_r11_ordinary_failures_still_retry_and_branch_as_configured(tmp_path):
    runtime, spy = _runtime(tmp_path, Flaky, Recovery)
    definition = WorkflowDefinition(
        workflow_id="wf-r11", name="wf-r11",
        nodes=[WorkflowNode(node_id="a", worker_type="Flaky",
                            retry_policy=RetryPolicy(max_retries=2, backoff_seconds=0.0), error_branch="rec"),
               WorkflowNode(node_id="rec", worker_type="Recovery")],
        edges=[], entry_node="a")
    result = await runtime.execute(definition, query="q", metadata={"execution_id": "x-r11"})
    assert Flaky.attempts == 3 and Recovery.invocations == ["rec"]
    assert result.success is True
    stats = runtime.stats()
    assert stats["total_cancellations"] == 0


@pytest.mark.asyncio
async def test_r12_unrelated_concurrent_execution_is_unaffected(tmp_path):
    runtime, spy = _runtime(tmp_path, Quick, Sleeper)
    a = _start(runtime, _chain(("a", "Sleeper")), "x-r12-a")
    await asyncio.wait_for(Sleeper.started.wait(), 5)
    b = _start(runtime, _chain(("b", "Quick")), "x-r12-b")
    a.cancel()
    result_b = await asyncio.wait_for(b, 10)
    await _settle(a)
    assert result_b.success is True
    assert execution_registry.get("x-r12-b").root.status is ExecutionStatus.COMPLETED
    assert execution_registry.get("x-r12-a").root.status is ExecutionStatus.CANCELLED


# ── Graph policy unit tests (monotonic, synchronous) ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_graph_cancel_active_nodes_is_monotonic_and_synchronous():
    graph = ExecutionGraph("g-mono", title="t")
    done = await graph.add_node(title="done", node_id="done")
    failed = await graph.add_node(title="failed", node_id="failed")
    running = await graph.add_node(title="running", node_id="running")
    stalled = await graph.add_node(title="stalled", node_id="stalled")
    pending = await graph.add_node(title="pending", node_id="pending")
    blocked = await graph.add_node(title="blocked", node_id="blocked")
    await graph.update("done", status=ExecutionStatus.COMPLETED)
    await graph.update("failed", status=ExecutionStatus.FAILED, failure_message="boom")
    await graph.update("running", status=ExecutionStatus.RUNNING)
    await graph.update("stalled", status=ExecutionStatus.STALLED)
    await graph.update("blocked", status=ExecutionStatus.BLOCKED)
    await graph.update("g-mono", status=ExecutionStatus.RUNNING)
    completed_at = graph._nodes["done"].completed_at

    changed = graph.cancel_active_nodes()

    st = _statuses(graph)
    assert st["done"] is ExecutionStatus.COMPLETED and graph._nodes["done"].completed_at == completed_at
    assert st["failed"] is ExecutionStatus.FAILED and graph._nodes["failed"].failure_message == "boom"
    assert st["running"] is ExecutionStatus.CANCELLED and st["stalled"] is ExecutionStatus.CANCELLED
    assert st["pending"] is ExecutionStatus.PENDING and st["blocked"] is ExecutionStatus.BLOCKED
    assert st["g-mono"] is ExecutionStatus.CANCELLED
    assert set(changed) == {"running", "stalled", "g-mono"} and changed[-1] == "g-mono"
    assert graph.cancel_active_nodes() == [], "idempotent"


@pytest.mark.asyncio
async def test_graph_cancel_never_downgrades_a_terminal_root():
    graph = ExecutionGraph("g-root", title="t")
    await graph.update("g-root", status=ExecutionStatus.COMPLETED)
    assert graph.cancel_active_nodes() == []
    assert graph.root.status is ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_graph_cancel_finalizes_a_pending_root():
    graph = ExecutionGraph("g-pending-root", title="t")
    assert graph.cancel_active_nodes() == ["g-pending-root"]
    assert graph.root.status is ExecutionStatus.CANCELLED


# ── Registry: subscriber termination independent of broadcast (study 21.2 B) ──────────────────


async def _collect(registry, exec_id, timeout=5):
    out = []

    async def run():
        async for item in registry.events(exec_id):
            out.append(item)

    await asyncio.wait_for(run(), timeout)
    return out


@pytest.mark.asyncio
async def test_registry_events_end_after_mark_finished_without_any_terminal_event():
    reg = ExecutionRegistry()
    reg.create("e1", title="t")
    sub = asyncio.ensure_future(_collect(reg, "e1"))
    await asyncio.sleep(0.05)
    assert not sub.done(), "a subscriber stays open while the execution runs"
    reg.mark_finished("e1")
    assert await sub == []


@pytest.mark.asyncio
async def test_registry_events_drain_queued_items_before_ending():
    reg = ExecutionRegistry()
    reg.create("e2", title="t")
    reg._queues["e2"].put_nowait({"event_type": "x", "n": 1})
    reg._queues["e2"].put_nowait({"event_type": "x", "n": 2})
    reg.mark_finished("e2")
    items = await _collect(reg, "e2")
    assert [i["n"] for i in items] == [1, 2]


@pytest.mark.asyncio
async def test_registry_events_every_subscriber_ends_and_reopen_keeps_new_attempts_open():
    reg = ExecutionRegistry()
    reg.create("e3", title="t")
    subs = [asyncio.ensure_future(_collect(reg, "e3")) for _ in range(3)]
    await asyncio.sleep(0.05)
    reg.mark_finished("e3")
    assert [await s for s in subs] == [[], [], []]
    reg.reopen("e3")
    assert reg.is_finished("e3") is False
    sub = asyncio.ensure_future(_collect(reg, "e3"))
    await asyncio.sleep(0.05)
    assert not sub.done()
    reg.mark_finished("e3")
    await sub


@pytest.mark.asyncio
async def test_registry_subscriber_cancel_leaves_no_helper_task():
    reg = ExecutionRegistry()
    reg.create("e4", title="t")
    before = len(asyncio.all_tasks())
    sub = asyncio.ensure_future(_collect(reg, "e4", timeout=3600))
    await asyncio.sleep(0.05)
    sub.cancel()
    with pytest.raises(asyncio.CancelledError):
        await sub
    for _ in range(5):
        await asyncio.sleep(0)
    assert len(asyncio.all_tasks()) == before


async def _run_cancelled_and_subscribe(runtime, exec_id):
    """Start a workflow, attach a registry subscriber, cancel; return the subscriber's items."""
    task = _start(runtime, _chain(("a", "Sleeper")), exec_id)
    await asyncio.wait_for(Sleeper.started.wait(), 5)
    sub = asyncio.ensure_future(_collect(execution_registry, exec_id, timeout=10))
    await asyncio.sleep(0.05)
    task.cancel()
    await _settle(task)
    return await sub


@pytest.mark.asyncio
async def test_e3a_subscriber_ends_when_the_terminal_event_is_never_persisted(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    spy.hang_types.add("execution.cancelled")
    runtime.CANCEL_FINALIZE_TIMEOUT_S = 0.2
    items = await _run_cancelled_and_subscribe(runtime, "x-e3a")
    assert all(i["event_type"] != "execution.cancelled" for i in items)
    assert "execution.cancelled" not in spy.delivered_types()


@pytest.mark.asyncio
async def test_e3b_subscriber_ends_when_the_terminal_event_is_persisted_but_not_broadcast(tmp_path, monkeypatch):
    runtime, spy = _runtime(tmp_path, Sleeper)
    real_on_event = execution_registry._on_event

    async def drop_terminal(event):                     # persisted by the store, never reaches the queue
        if event.event_type in ("execution.cancelled", "workflow.completed"):
            return
        await real_on_event(event)

    execution_registry._stream = None                   # force re-attach with the patched handler
    monkeypatch.setattr(execution_registry, "_on_event", drop_terminal)
    items = await _run_cancelled_and_subscribe(runtime, "x-e3b")
    assert "execution.cancelled" in spy.delivered_types(), "the row WAS persisted"
    assert all(i["event_type"] != "execution.cancelled" for i in items), "but it was not broadcast"
    # reaching this point already proves the subscriber ended: _collect has a 10 s bound.


@pytest.mark.asyncio
async def test_e3c_subscriber_ends_when_the_emitter_raises(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    spy.raise_types.update({"execution.cancelled", "workflow.completed"})
    await _run_cancelled_and_subscribe(runtime, "x-e3c")


@pytest.mark.asyncio
async def test_subscriber_still_receives_the_terminal_events_when_broadcast_works(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    items = await _run_cancelled_and_subscribe(runtime, "x-e3ok")
    types = [i["event_type"] for i in items]
    assert "execution.cancelled" in types, "the normal path still delivers the terminal event"


# ── stats ─────────────────────────────────────────────────────────────────────────────────────


def test_stats_expose_a_separate_cancellation_counter(tmp_path):
    runtime, _ = _runtime(tmp_path, Quick)
    assert runtime.stats() == {"total_executions": 0, "total_failures": 0, "total_cancellations": 0}


# ── T-E3a..c at the REAL HTTP subscriber: GET /executions/{id}/events ─────────────────────────
#
# httpx's ASGI transport runs the real FastAPI application and route (middleware included) and returns
# only once the response stream has ENDED, so completing the request is itself the termination proof.


async def _sse_get(exec_id):
    httpx = pytest.importorskip("httpx")
    api = pytest.importorskip("interface.api")
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        return await client.get(f"/executions/{exec_id}/events", headers={"X-OCBrain-Local": "1"})


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["delivered", "never_persisted", "not_broadcast", "emitter_raises"])
async def test_e3_http_subscriber_terminates_whatever_happens_to_the_terminal_event(tmp_path, monkeypatch, mode):
    pytest.importorskip("interface.api")        # import cost paid before the timed section
    runtime, spy = _runtime(tmp_path, Sleeper)
    runtime.CANCEL_FINALIZE_TIMEOUT_S = 0.2
    if mode == "never_persisted":
        spy.hang_types.add("execution.cancelled")
    elif mode == "emitter_raises":
        spy.raise_types.update({"execution.cancelled", "workflow.completed"})
    elif mode == "not_broadcast":
        real_on_event = execution_registry._on_event

        async def drop_terminal(event):
            if event.event_type != "execution.cancelled":
                await real_on_event(event)

        execution_registry._stream = None       # force re-attach with the patched handler
        monkeypatch.setattr(execution_registry, "_on_event", drop_terminal)

    exec_id = f"x-http-{mode}"
    task = _start(runtime, _chain(("a", "Sleeper")), exec_id)
    await asyncio.wait_for(Sleeper.started.wait(), 5)
    request = asyncio.ensure_future(_sse_get(exec_id))
    await asyncio.sleep(0.2)
    assert not request.done(), "the stream is open while the execution runs"
    task.cancel()
    await _settle(task)
    response = await asyncio.wait_for(request, 10)

    assert response.status_code == 200
    assert ('"execution.cancelled"' in response.text) is (mode == "delivered")
    if mode == "not_broadcast":
        assert "execution.cancelled" in spy.delivered_types(), "the row was persisted"


@pytest.mark.asyncio
async def test_e3_http_subscriber_of_an_already_finished_execution_ends_immediately(tmp_path):
    runtime, _ = _runtime(tmp_path, Quick)
    await runtime.execute(_chain(("a", "Quick")), query="q", metadata={"execution_id": "x-http-late"})
    response = await asyncio.wait_for(_sse_get("x-http-late"), 10)
    assert response.status_code == 200


# ── CD-5: retention of abandoned watchdogs and shutdown policy S2 ─────────────────────────────


async def _abandoned_watchdog(monkeypatch, release: asyncio.Event):
    """A REAL watchdog whose child suppresses cancellation until ``release`` is set."""
    async def stubborn(self):
        while not release.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                continue

    monkeypatch.setattr(GraphExecutionWatchdog, "_run", stubborn)
    watchdog = GraphExecutionWatchdog(ExecutionGraph("g-ab", title="t"), None, None, None,
                                      stop_timeout=0.05, cancel_grace=0.05)
    watchdog.start()
    await asyncio.sleep(0)
    return watchdog


@pytest.mark.asyncio
async def test_abandoned_watchdog_is_retained_reported_and_released_when_its_child_ends(tmp_path, monkeypatch):
    runtime, _ = _runtime(tmp_path, Quick)
    release = asyncio.Event()
    watchdog = await _abandoned_watchdog(monkeypatch, release)
    from core.workflow.runtime import _RunProgress
    progress = _RunProgress()
    outcome = await runtime._stop_watchdog(watchdog, progress)
    assert outcome.value == progress.watchdog_outcome.value
    assert runtime.abandoned_watchdogs() == [watchdog], "the owner retains the abandoned watchdog"
    assert await runtime.shutdown_abandoned(0.1) == [watchdog], "still pending after the bounded wait"
    release.set()
    assert await runtime.shutdown_abandoned(2.0) == []
    assert runtime.abandoned_watchdogs() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("child_ends", [True, False], ids=["child_ends_in_time", "child_never_ends"])
async def test_main_shutdown_terminates_only_when_a_child_survives(tmp_path, monkeypatch, child_ends):
    main = pytest.importorskip("main")
    runtime, _ = _runtime(tmp_path, Quick)
    release = asyncio.Event()
    watchdog = await _abandoned_watchdog(monkeypatch, release)
    from core.workflow.runtime import _RunProgress
    await runtime._stop_watchdog(watchdog, _RunProgress())

    flushed, exits = [], []

    class Store:
        async def stop(self):
            flushed.append("state")

    from core.config import config
    monkeypatch.setattr(config, "flush", lambda: flushed.append("config"))
    monkeypatch.setattr(main, "state_store", Store())
    monkeypatch.setattr(main.logging, "shutdown", lambda: None)
    if child_ends:
        asyncio.get_running_loop().call_later(0.1, release.set)
    await main._shutdown_abandoned_watchdogs(runtime, wait_s=0.5, terminate=exits.append)
    if child_ends:
        assert exits == [] and flushed == []
    else:
        assert exits == [1] and flushed == ["config", "state"], "state is flushed BEFORE terminating"
        release.set()
        await runtime.shutdown_abandoned(2.0)


def test_main_calls_the_watchdog_shutdown_policy_after_orchestrator_close():
    source = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
    assert source.count("await _shutdown_abandoned_watchdogs(workflow_runtime)") == 1
    assert source.index("await orchestrator.close()") < source.index(
        "await _shutdown_abandoned_watchdogs(workflow_runtime)")


_SHUTDOWN_CHILD = """
import asyncio, logging, sys
sys.path.insert(0, {repo!r})
import main
from core.workflow.runtime import WorkflowRuntime, _RunProgress
from core.runtime.watchdog import GraphExecutionWatchdog
from core.runtime.execution_graph import ExecutionGraph

async def stubborn(self):
    while True:
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            pass

async def amain():
    GraphExecutionWatchdog._run = stubborn
    wd = GraphExecutionWatchdog(ExecutionGraph("g", title="t"), None, None, None,
                                stop_timeout=0.05, cancel_grace=0.05)
    wd.start()
    await asyncio.sleep(0)
    rt = WorkflowRuntime.__new__(WorkflowRuntime)
    rt._abandoned_watchdogs = []
    await rt._stop_watchdog(wd, _RunProgress())
    print("abandoned", flush=True)
    if {policy!r}:
        class Store:
            async def stop(self): pass
        main.state_store = Store()
        from core.config import config
        config.flush = lambda: None
        await main._shutdown_abandoned_watchdogs(rt, wait_s=0.2)

asyncio.run(amain())
"""


@pytest.mark.parametrize("policy", [True, False], ids=["with_policy_S2", "without_policy_hangs"])
def test_shutdown_with_an_uncancellable_child_is_bounded_only_by_the_policy(tmp_path, policy):
    """F-06 end to end in a real process: ``asyncio.run()`` waits for ever for a suppressing child."""
    pytest.importorskip("main")
    repo = str(Path(__file__).resolve().parent.parent)
    code = _SHUTDOWN_CHILD.format(repo=repo, policy=policy)
    try:
        done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
                              timeout=60 if policy else 15)
    except subprocess.TimeoutExpired as exc:
        assert not policy, f"the policy did not bound the shutdown: {exc.stderr}"
        return
    assert policy, "without the policy the process was expected to hang"
    assert done.returncode == 1 and "abandoned" in done.stdout, done.stderr[-2000:]


# ── T-B25: the three real watchdog.stop() sites x cooperative / non-cooperative child ─────────


@pytest.mark.asyncio
@pytest.mark.parametrize("cooperative", [True, False], ids=["cooperative", "non_cooperative"])
@pytest.mark.parametrize("site", ["validation_failure", "unexpected_error", "normal_end"])
async def test_b25_cancel_while_joining_the_watchdog_at_each_site(tmp_path, monkeypatch, site, cooperative):
    release = asyncio.Event()

    async def held_child(self):
        # Gated slow-cancel child (design T-B25), so stop() really is held at the join: a cooperative
        # child honours the cancellation after a short cleanup, a non-cooperative one suppresses it
        # until released by the test.
        while not release.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                if cooperative:
                    await asyncio.sleep(0.1)
                    raise

    real_init, real_stop = GraphExecutionWatchdog.__init__, GraphExecutionWatchdog.stop
    joining = asyncio.Event()

    def quick_bounds(self, *args, **kwargs):
        kwargs.update(stop_timeout=0.2, cancel_grace=0.2)
        real_init(self, *args, **kwargs)

    async def observed_stop(self):
        # Let the child task start first: at the validation-failure site stop() directly follows
        # start(), and an unstarted child is cancelled without ever running.
        await asyncio.sleep(0)
        joining.set()
        return await real_stop(self)

    monkeypatch.setattr(GraphExecutionWatchdog, "_run", held_child)
    monkeypatch.setattr(GraphExecutionWatchdog, "__init__", quick_bounds)
    monkeypatch.setattr(GraphExecutionWatchdog, "stop", observed_stop)

    runtime, spy = _runtime(tmp_path, Quick)
    definition = _chain(("a", "Quick"))
    if site == "validation_failure":
        definition.entry_node = "missing"
    elif site == "unexpected_error":
        async def boom(*args, **kwargs):
            raise RuntimeError("deliberate")
        runtime._execute_from = boom

    exec_id = f"x-b25-{site}-{cooperative}"
    task = _start(runtime, definition, exec_id)
    await _cancel_when(task, joining)
    await _settle(task)

    try:
        assert task.cancelled()
        graph = execution_registry.get(exec_id)
        completed = site == "normal_end"
        assert graph.root.status is (ExecutionStatus.COMPLETED if completed else ExecutionStatus.CANCELLED)
        assert _root_terminal(spy, exec_id) == ["execution.completed" if completed else "execution.cancelled"]
        wf = spy.delivered_payloads("workflow.completed")
        assert len(wf) == 1 and wf[0]["cancelled"] is True and wf[0]["success"] is completed
        stats = runtime.stats()
        assert stats["total_failures"] == (0 if completed else 1) and stats["total_cancellations"] == 1
        assert execution_registry.is_finished(exec_id)
        if not completed:
            cleanup = _root_payloads(spy, "execution.cancelled", exec_id)[0]["cleanup"]
            assert (cleanup == "timed_out") is (not cooperative), cleanup
        if cooperative:
            assert runtime.abandoned_watchdogs() == [] and _watchdog_tasks() == []
        else:
            assert len(runtime.abandoned_watchdogs()) == 1, "retained, not dropped with the run"
    finally:
        release.set()
    assert await runtime.shutdown_abandoned(2.0) == []


# ── T-V1: a cancelled handle() reaches neither the Evaluator nor memory (K4.2 path) ───────────


async def _handle_on_k42_path(tmp_path, worker, cancel):
    from unittest.mock import AsyncMock, MagicMock, patch

    orchestrator_mod = pytest.importorskip("core.orchestrator")
    from core.cognitive.compiler import CompilationResult, CompilationStatus
    from core.cognitive.planner import ExecutionPlan, PlannerResult, PlannerStatus
    from core.context import ContextMemory
    from core.governance.governance_kernel import GovernanceResult
    from core.memory.unified_memory import UnifiedMemory
    from core.cognitive.intent import Goal

    workflow_runtime, spy = _runtime(tmp_path, Quick, Sleeper)
    evaluator_runtime = AsyncMock()
    evaluator_runtime.invoke.return_value = WorkerResult(success=False, error="stub evaluator")
    governance = MagicMock()
    governance.evaluate_action = MagicMock(return_value=GovernanceResult())
    orch = orchestrator_mod.Orchestrator(
        modules={}, context=MagicMock(spec=ContextMemory), router=MagicMock(),
        memory=AsyncMock(spec=UnifiedMemory), governance=governance, event_stream=spy,
        execution_runtime=evaluator_runtime, workflow_runtime=workflow_runtime,
        capability_registry=MagicMock(), use_k42_frontend=True,
    )
    goal = Goal(resource_id="g1", structured_form={"description": "t", "raw_request": "t"})
    planned = PlannerResult(status=PlannerStatus.READY_FOR_COMPILATION, execution_plan=ExecutionPlan())
    compiled = CompilationResult(status=CompilationStatus.COMPILED,
                                 workflow_definition=_chain(("a", worker)))
    with patch("core.cognitive.intent.interpret_request", new=AsyncMock(return_value=[goal])), \
         patch("core.cognitive.planner.plan", new=AsyncMock(return_value=planned)), \
         patch("core.cognitive.compiler.compile", new=AsyncMock(return_value=compiled)), \
         patch("core.orchestrator.shadow_learner", new=MagicMock(), create=True):
        task = asyncio.ensure_future(orch.handle("a request"))
        if cancel:
            await _cancel_when(task, Sleeper.started)
            await _settle(task)
        else:
            await asyncio.wait_for(task, 20)
    invoked = [c.args[0] for c in evaluator_runtime.invoke.await_args_list]
    return task, invoked, orch


@pytest.mark.asyncio
async def test_v1_control_a_completed_workflow_does_reach_the_evaluator(tmp_path):
    _, invoked, orch = await _handle_on_k42_path(tmp_path, "Quick", cancel=False)
    assert "EvaluatorWorker" in invoked, "the harness must reach the Evaluator, or T-V1 proves nothing"
    assert orch.memory.write.await_count >= 1


@pytest.mark.asyncio
async def test_v1_cancelled_handle_reaches_no_evaluator_and_writes_no_memory(tmp_path):
    task, invoked, orch = await _handle_on_k42_path(tmp_path, "Sleeper", cancel=True)
    assert task.cancelled()
    assert invoked == [], f"no Evaluator/Reflection/Supervisor after a cancel, got {invoked}"
    orch.memory.write.assert_not_awaited()
    orch.context.save.assert_not_called()


# ── T-R7, T-R8, T-R15, T-G4 ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_r7_cancel_between_nodes_starts_no_new_work(tmp_path):
    runtime, spy = _runtime(tmp_path, Quick)
    entered = spy.block_once("execution.node.completed", lambda p: p.get("node_id") == "a")
    task = _start(runtime, _chain(("a", "Quick"), ("b", "Quick")), "x-r7")
    await _cancel_when(task, entered)
    await _settle(task)
    assert Quick.invocations == ["a"], "node b must never start"
    st = _statuses(execution_registry.get("x-r7"))
    assert st["a"] is ExecutionStatus.COMPLETED and st["b"] is ExecutionStatus.PENDING
    assert st["x-r7"] is ExecutionStatus.CANCELLED


@pytest.mark.asyncio
async def test_r8_cancel_racing_node_success_keeps_graph_and_events_consistent(tmp_path):
    holder = {}

    class CancelsAsItSucceeds(AbstractCognitiveWorker):
        worker_type = "CancelsAsItSucceeds"

        async def _run(self, context):
            holder["task"].cancel()             # delivered at the next await after this success
            return WorkerResult(success=True, output="done")

    runtime, spy = _runtime(tmp_path, CancelsAsItSucceeds, Quick)
    holder["task"] = _start(runtime, _chain(("a", "CancelsAsItSucceeds"), ("b", "Quick")), "x-r8")
    await _settle(holder["task"])
    st = _statuses(execution_registry.get("x-r8"))
    assert st["a"] in (ExecutionStatus.COMPLETED, ExecutionStatus.CANCELLED), "never FAILED"
    assert "execution.node.failed" not in spy.delivered_types()
    assert Quick.invocations == []
    assert st["x-r8"] is ExecutionStatus.CANCELLED
    assert _root_terminal(spy, "x-r8") == ["execution.cancelled"]


@pytest.mark.asyncio
async def test_r15_cancel_mid_node_publishes_worker_cancelled_and_no_runtime_completion(tmp_path):
    runtime, spy = _runtime(tmp_path, Sleeper)
    task = _start(runtime, _chain(("a", "Sleeper")), "x-r15")
    await _cancel_when(task, Sleeper.started)
    await _settle(task)
    assert spy.delivered_types().count("worker.cancelled") == 1
    assert "execution.completed" not in spy.delivered_types()


@pytest.mark.asyncio
async def test_g4_repeated_cancel_while_stopping_the_watchdog_is_bounded(tmp_path, monkeypatch):
    release, joining = asyncio.Event(), asyncio.Event()

    async def stubborn(self):
        while not release.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                pass

    real_init, real_stop = GraphExecutionWatchdog.__init__, GraphExecutionWatchdog.stop

    def quick_bounds(self, *args, **kwargs):
        kwargs.update(stop_timeout=0.2, cancel_grace=0.2)
        real_init(self, *args, **kwargs)

    async def observed_stop(self):
        await asyncio.sleep(0)
        joining.set()
        return await real_stop(self)

    monkeypatch.setattr(GraphExecutionWatchdog, "_run", stubborn)
    monkeypatch.setattr(GraphExecutionWatchdog, "__init__", quick_bounds)
    monkeypatch.setattr(GraphExecutionWatchdog, "stop", observed_stop)
    runtime, _ = _runtime(tmp_path, Quick)
    task = _start(runtime, _chain(("a", "Quick")), "x-g4")
    await asyncio.wait_for(joining.wait(), 5)
    task.cancel()
    await asyncio.sleep(0.05)                   # now inside the finalizer's own stop()
    assert not task.done()
    task.cancel()
    t0 = time.monotonic()
    try:
        await _settle(task)
        assert time.monotonic() - t0 < 2
        assert len(runtime.abandoned_watchdogs()) == 1, "retained although the finalizer was interrupted"
        assert execution_registry.is_finished("x-g4")
        assert execution_registry.get("x-g4").root.status is ExecutionStatus.COMPLETED
    finally:
        release.set()
    assert await runtime.shutdown_abandoned(2.0) == []
