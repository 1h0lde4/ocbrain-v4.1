"""Canonical runtime execution state for progress inspection.

The graph is runtime state, not a planner tree.  It is intentionally
provider-agnostic and keeps private execution details separate from the
user-safe projection layer.
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, Optional


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    STALLED = "stalled"
    RECOVERING = "recovering"
    WAITING = "waiting"
    BLOCKED = "blocked"


# Terminal vs. active statuses (cancellation study section 9.5). Terminal statuses are absorbing for the
# native-cancellation finalization: it never rewrites them. ``BLOCKED`` and ``PENDING`` are not-yet-started
# states: a node that never ran is not relabelled by a cancellation of the execution that owned it.
TERMINAL_STATUSES = frozenset({
    ExecutionStatus.COMPLETED, ExecutionStatus.FAILED, ExecutionStatus.CANCELLED,
})
ACTIVE_STATUSES = frozenset({
    ExecutionStatus.RUNNING, ExecutionStatus.STALLED, ExecutionStatus.RECOVERING,
    ExecutionStatus.WAITING,
})


@dataclass
class ExecutionNode:
    node_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    parent_id: str = ""
    operation_type: str = "operation"
    title: str = ""
    status: ExecutionStatus = ExecutionStatus.PENDING
    summary: str = ""
    progress: Optional[float] = None
    progress_units: Dict[str, Any] = field(default_factory=dict)
    started_at: float = 0.0
    updated_at: float = field(default_factory=time.time)
    completed_at: float = 0.0
    last_progress_at: float = 0.0
    current_action: str = ""
    failure_type: str = ""
    failure_message: str = ""
    recovery_action: str = ""
    execution_detail: Dict[str, Any] = field(default_factory=dict)
    children: list[str] = field(default_factory=list)

    def elapsed_seconds(self, now: Optional[float] = None) -> float:
        if not self.started_at:
            return 0.0
        end = self.completed_at or (now if now is not None else time.time())
        return max(0.0, end - self.started_at)


class ExecutionGraph:
    """Mutable, hierarchical state for one live execution."""

    def __init__(self, execution_id: str, *, title: str = "Execution") -> None:
        self.execution_id = execution_id
        self.root = ExecutionNode(
            node_id=execution_id,
            operation_type="execution",
            title=title,
        )
        self._nodes: Dict[str, ExecutionNode] = {self.root.node_id: self.root}
        self._lock = asyncio.Lock()

    async def add_node(self, *, title: str, parent_id: str = "",
                       operation_type: str = "operation",
                       node_id: str = "") -> ExecutionNode:
        async with self._lock:
            parent = self._nodes.get(parent_id or self.root.node_id)
            if parent is None:
                raise KeyError(f"Unknown parent node: {parent_id}")
            node = ExecutionNode(
                node_id=node_id or str(uuid.uuid4()),
                parent_id=parent.node_id,
                operation_type=operation_type,
                title=title,
            )
            self._nodes[node.node_id] = node
            parent.children.append(node.node_id)
            parent.updated_at = time.time()
            return node

    async def update(self, node_id: str, **changes: Any) -> ExecutionNode:
        async with self._lock:
            node = self._nodes[node_id]
            for key, value in changes.items():
                if key == "status" and isinstance(value, str):
                    value = ExecutionStatus(value)
                if not hasattr(node, key):
                    raise AttributeError(f"Unknown execution node field: {key}")
                setattr(node, key, value)
            node.updated_at = time.time()
            if changes.get("status") == ExecutionStatus.RUNNING and not node.started_at:
                node.started_at = node.updated_at
            if changes.get("status") in {
                ExecutionStatus.COMPLETED, ExecutionStatus.FAILED,
                ExecutionStatus.CANCELLED,
            }:
                node.completed_at = node.updated_at
            if "progress" in changes or "progress_units" in changes:
                node.last_progress_at = node.updated_at
            return node

    def cancel_active_nodes(self, *, summary: str = "Execution cancelled") -> list[str]:
        """Monotonic finalization of a natively cancelled execution (study section 9.5, stage C-d).

        The root and every ACTIVE node become ``CANCELLED``. Terminal nodes (``COMPLETED``,
        ``FAILED``, ``CANCELLED``) are never rewritten, and nodes that never started
        (``PENDING``/``BLOCKED``) are not relabelled; the root is the one exception to the last rule,
        because the execution itself is over whatever the root's previous status was.

        Deliberately SYNCHRONOUS: it contains no await, so no other task can interleave with it, and
        no cancellation can be delivered in the middle of it. The finalizer can therefore call it in
        a ``finally`` and be certain the graph never stays "running" behind a cancelled execution.
        (``update()`` takes an async lock, but its critical section has no await either, so the two
        are mutually atomic with respect to the event loop.)

        This is the native-cancellation routine only. The general absorbing-state guard in
        ``update()`` is C-g work and must not land before the watchdog stops writing ``FAILED`` for
        a *request* (study section 9.5, phasing hazard).

        Returns the ids of the nodes that were changed, root last.
        """
        now = time.time()
        changed: list[str] = []
        for node in self._nodes.values():
            if node is self.root:
                continue
            if node.status in ACTIVE_STATUSES:
                self._mark_cancelled(node, now, summary)
                changed.append(node.node_id)
        if self.root.status not in TERMINAL_STATUSES:
            self._mark_cancelled(self.root, now, summary)
            changed.append(self.root.node_id)
        return changed

    @staticmethod
    def _mark_cancelled(node: ExecutionNode, now: float, summary: str) -> None:
        node.status = ExecutionStatus.CANCELLED
        node.summary = summary
        node.current_action = ""
        node.updated_at = now
        node.completed_at = now

    async def get(self, node_id: str) -> Optional[ExecutionNode]:
        async with self._lock:
            return self._nodes.get(node_id)

    async def snapshot(self) -> Dict[str, Any]:
        async with self._lock:
            return {
                "execution_id": self.execution_id,
                "root_id": self.root.node_id,
                "nodes": [self._node_dict(node) for node in self._nodes.values()],
            }

    async def node_snapshot(self, node_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            node = self._nodes.get(node_id)
            return self._node_dict(node) if node else None

    @staticmethod
    def _node_dict(node: ExecutionNode) -> Dict[str, Any]:
        data = dict(vars(node))
        data["status"] = node.status.value
        data["children"] = list(node.children)
        return data


class ExecutionRegistry:
    """Process-local index of active/recent graphs and event queues.

    Queues are fed from the canonical EventStream by ``attach_event_stream``;
    they are a bounded delivery adapter for SSE, not a second event bus.
    """

    def __init__(self) -> None:
        self._graphs: Dict[str, ExecutionGraph] = {}
        self._queues: Dict[str, asyncio.Queue] = {}
        # Per-execution completion signal (stage C-d, study section 21.2 B): set by the owner when the
        # execution ends, so subscribers terminate even if no terminal event was ever persisted or
        # broadcast. It is deliberately NOT derived from the event stream.
        self._finished: Dict[str, asyncio.Event] = {}
        self._stream = None

    def attach_event_stream(self, stream: Any) -> None:
        if self._stream is stream:
            return
        if self._stream is not None:
            self._stream.unsubscribe("*", self._on_event)
        self._stream = stream
        stream.subscribe("*", self._on_event)

    def create(self, execution_id: str, *, title: str = "Execution") -> ExecutionGraph:
        existing = self._graphs.get(execution_id)
        if existing is not None:
            if title and existing.root.title == "Execution":
                existing.root.title = title
            return existing
        graph = ExecutionGraph(execution_id, title=title)
        self._graphs[execution_id] = graph
        self._queues[execution_id] = asyncio.Queue(maxsize=256)
        self._finished[execution_id] = asyncio.Event()
        return graph

    def mark_finished(self, execution_id: str) -> None:
        """Signal that the execution has ended; every subscriber of ``events()`` terminates.

        Synchronous, idempotent and incapable of raising: it is called from a ``finally`` while a
        cancellation may be propagating. It does not depend on any event having been persisted or
        broadcast, which is the point (probe C5: persisted terminal row, terminal snapshot, subscriber
        still waiting).
        """
        self._finished.setdefault(execution_id, asyncio.Event()).set()

    def reopen(self, execution_id: str) -> None:
        """A new attempt of an existing execution id starts: subscribers of it stay open again."""
        event = self._finished.get(execution_id)
        if event is not None:
            event.clear()

    def is_finished(self, execution_id: str) -> bool:
        event = self._finished.get(execution_id)
        return event is not None and event.is_set()

    def get(self, execution_id: str) -> Optional[ExecutionGraph]:
        return self._graphs.get(execution_id)

    async def _on_event(self, event: Any) -> None:
        execution_id = event.payload.get("execution_id")
        queue = self._queues.get(execution_id)
        if queue is None:
            return
        item = {"event_type": event.event_type, **event.payload,
                "timestamp": event.timestamp, "sequence": event.sequence}
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            queue.put_nowait(item)

    async def events(self, execution_id: str):
        """Yield queued events; end when the execution is marked finished AND the queue is drained.

        Termination does not depend on a terminal event having been delivered: ``mark_finished`` ends
        the stream after whatever was already queued has been yielded.
        """
        queue = self._queues.get(execution_id)
        if queue is None:
            return
        finished = self._finished.setdefault(execution_id, asyncio.Event())
        while True:
            try:
                item = queue.get_nowait()
            except asyncio.QueueEmpty:
                item = None
            if item is not None:
                yield item
                continue
            if finished.is_set():
                return
            getter = asyncio.ensure_future(queue.get())
            waiter = asyncio.ensure_future(finished.wait())
            try:
                await asyncio.wait({getter, waiter}, return_when=asyncio.FIRST_COMPLETED)
            except BaseException:       # the subscriber went away: leave no helper task behind
                getter.cancel()
                waiter.cancel()
                raise
            waiter.cancel()
            if getter.done() and not getter.cancelled():
                yield getter.result()
            else:
                getter.cancel()         # finished fired first; whatever is queued is drained at the top

    def ids(self) -> Iterable[str]:
        return self._graphs.keys()


execution_registry = ExecutionRegistry()