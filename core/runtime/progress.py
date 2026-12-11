"""Evidence-based progress reporting for execution graphs."""

import logging
import time
from typing import Any, Callable, Optional

from core.events.event_stream import EventStream, get_event_stream
from core.events.fencing import FencedOutError, Fence
from core.runtime.execution_graph import ExecutionGraph, ExecutionStatus


logger = logging.getLogger("ocbrain.runtime.progress")


class ProgressMonitor:
    """Reports execution progress as events.

    ``fence_provider`` (DEBT-028 / ADR-KERNEL-10) returns the fence of the claim this run
    holds, or ``None`` when it holds none. Progress is OBSERVATIONAL telemetry, with one
    exception: an event announcing a COMPLETED status is a success indication consumers can
    mistake for committed progress, so it is published as a PROTECTED write and a holder that
    has lost its claim cannot publish it. Running / failed / recovering reports stay unfenced.
    """

    def __init__(self, graph: ExecutionGraph,
                 event_stream: Optional[EventStream] = None,
                 fence_provider: Optional[Callable[[], Optional[Fence]]] = None) -> None:
        self.graph = graph
        self.event_stream = event_stream or get_event_stream()
        self._fence_provider = fence_provider

    async def report_progress(self, node_id: str, *, summary: str = "",
                              current_action: str = "",
                              progress: Optional[float] = None,
                              progress_units: Optional[dict[str, Any]] = None,
                              metadata: Optional[dict[str, Any]] = None) -> None:
        changes = {"status": ExecutionStatus.RUNNING,
                   "summary": summary, "current_action": current_action}
        if progress is not None:
            changes["progress"] = max(0.0, min(1.0, progress))
        if progress_units is not None:
            changes["progress_units"] = progress_units
        node = await self.graph.update(node_id, **changes)
        await self._emit("execution.progress", node, metadata)

    async def record_status(self, node_id: str, status: ExecutionStatus,
                            *, summary: str = "", current_action: str = "") -> None:
        node = await self.graph.update(node_id, status=status, summary=summary,
                                       current_action=current_action)
        await self._emit("execution.node.status", node)

    async def record_completion(self, node_id: str, *, summary: str = "") -> None:
        node = await self.graph.update(node_id, status=ExecutionStatus.COMPLETED,
                                       summary=summary, current_action="")
        await self._emit("execution.node.completed", node)

    async def record_failure(self, node_id: str, error: str, *,
                             failure_type: str = "ExecutionError") -> None:
        node = await self.graph.update(
            node_id, status=ExecutionStatus.FAILED, failure_type=failure_type,
            failure_message=error, summary="Execution failed", current_action="",
        )
        await self._emit("execution.node.failed", node)

    async def record_recovery(self, node_id: str, action: str) -> None:
        node = await self.graph.update(node_id, status=ExecutionStatus.RECOVERING,
                                       recovery_action=action,
                                       current_action="Recovering execution")
        await self._emit("execution.recovery.started", node)

    async def _emit(self, event_type: str, node: Any,
                    metadata: Optional[dict[str, Any]] = None) -> None:
        fence: Optional[Fence] = None
        if self._fence_provider is not None and node.status is ExecutionStatus.COMPLETED:
            try:
                fence = self._fence_provider()
            except FencedOutError as exc:  # the claim is already marked lost; publish nothing
                logger.error("ProgressMonitor: '%s' for node '%s' NOT published: exclusivity "
                             "was lost (%s)", event_type, node.node_id, exc.reason)
                return
        try:
            await self.event_stream.append(
                event_type=event_type,
                source="ProgressMonitor",
                payload=self._payload(node, metadata),
                **({} if fence is None else {"fence": fence}),
            )
        except FencedOutError as exc:  # refused by the store; fence.reject() already told the holder
            logger.error("ProgressMonitor: '%s' for node '%s' NOT published: exclusivity "
                         "was lost (%s)", event_type, node.node_id, exc.reason)

    def _payload(self, node: Any, metadata: Optional[dict[str, Any]]) -> dict[str, Any]:
        return {
            "execution_id": self.graph.execution_id,
            "node_id": node.node_id,
            "parent_id": node.parent_id,
            "status": node.status.value,
            "summary": node.summary,
            "current_action": node.current_action,
            "progress": node.progress,
            "progress_units": node.progress_units,
            "updated_at": node.updated_at,
            "last_progress_at": node.last_progress_at,
            "metadata": metadata or {},
        }
