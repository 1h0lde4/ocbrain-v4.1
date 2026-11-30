"""DEF-12 probe: is there any guard against two concurrent resume() calls on the same checkpointed instance?
Builds a WorkflowRuntime exactly as tests/test_workflow_runtime.py does, hand-writes a checkpoint whose single node is PENDING
(as that test file does), then runs two resume() calls concurrently with a node that sleeps and counts its invocations.
Run from the repo root with HOME pointing at an empty directory; the event stream writes under the repo's data/ directory."""
import asyncio, sys, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from core.workflow.definition import NodeStatus, WorkflowDefinition, WorkflowNode
from core.workflow.runtime import WorkflowRuntime, WorkflowNodeState
from core.runtime.worker_registry import WorkerRegistry
from core.runtime.execution_runtime import ExecutionRuntime
from core.workers.base import AbstractCognitiveWorker, WorkerContext, WorkerResult
from core.governance.governance_kernel import get_governance_kernel
from core.events.event_stream import get_event_stream

class SlowCountingWorker(AbstractCognitiveWorker):
    worker_type = "SlowCountingWorker"
    invocations = []
    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).invocations.append((context.metadata or {}).get("node_id"))
        await asyncio.sleep(0.4)
        return WorkerResult(success=True, output="done")

async def main():
    registry = WorkerRegistry(); registry.register(SlowCountingWorker)
    stream = get_event_stream()
    runtime = WorkflowRuntime(execution_runtime=ExecutionRuntime(worker_registry=registry, governance=get_governance_kernel(), event_stream=stream), event_stream=stream)
    d = WorkflowDefinition(workflow_id="w-def12", nodes=[WorkflowNode(node_id="a", worker_type="SlowCountingWorker")], entry_node="a")
    instance_id = "def12-probe-instance"
    await runtime._save_checkpoint(instance_id, "w-def12", {"a": WorkflowNodeState(node_id="a", status=NodeStatus.PENDING)})
    r1, r2 = await asyncio.gather(runtime.resume(d, instance_id, query="q"), runtime.resume(d, instance_id, query="q"))
    print("two concurrent resume() calls on one instance_id")
    print("results: success =", (r1.success, r2.success))
    print("node invocations recorded:", SlowCountingWorker.invocations, "->", len(SlowCountingWorker.invocations), "execution(s) of node 'a'")
    print("lock/claim attributes on WorkflowRuntime:", [m for m in dir(runtime) if any(k in m.lower() for k in ("lock", "claim", "inflight", "single"))] or "none")

asyncio.run(main())
