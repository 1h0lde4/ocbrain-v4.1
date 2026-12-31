import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, sys, tempfile, pathlib, json
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
from core.runtime.execution_graph import execution_registry

async def run(label, adapter_fails):
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=adapter_fails)
    eid = f"exec-g-{label}"
    execution_registry.create(eid, title="t"); execution_registry.attach_event_stream(es)
    p1, p2, p3 = _mock_llm_calls()
    with p1 as eng, p2, p3:
        eng.return_value.assemble_context = AsyncMock(return_value="")
        await orch.handle("Summarize the quarterly report.", execution_id=eid)
    await orch.close()
    q = execution_registry._queues[eid]; items = []
    while not q.empty(): items.append(q.get_nowait())
    print(f"[{label}] live-queue items: {len(items)}")
    for i in items:
        keys = sorted(k for k in i if k not in ("event_type","timestamp","sequence"))
        print(f"   {i['event_type']:<28} keys={keys}")
    # all persisted event types that carry execution_id (anywhere), vs those routed
    evs = await es.query(limit=2000)
    carry = sorted({e.event_type for e in evs if isinstance(e.payload, dict) and e.payload.get("execution_id") == eid})
    print(f"   persisted types carrying execution_id=={eid}: {carry}")
async def main():
    await run("success", False); await run("failure", True)
asyncio.run(main())
