import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, json, sys, tempfile, pathlib
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
from core.runtime.execution_graph import execution_registry
from test_runtime_integration import CapabilityResult
S = "RAW-SENTINEL-7f3a"

async def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=True)
    async def boom(request, resources):
        adapter.call_count += 1
        return CapabilityResult(success=False, error=S, adapter_used=adapter.adapter_name)
    adapter.execute = boom
    eid = "exec-sentinel"
    execution_registry.create(eid, title="t"); execution_registry.attach_event_stream(es)
    p1, p2, p3 = _mock_llm_calls()
    with p1 as eng, p2, p3:
        eng.return_value.assemble_context = AsyncMock(return_value="")
        ans = await orch.handle("Summarize the quarterly report.", execution_id=eid)
    await orch.close()
    print("handle() answer:", repr(ans))
    evs = await es.query(limit=1000)
    print("\nEventStream events whose payload contains the sentinel:")
    for e in sorted(evs, key=lambda e: e.sequence):
        if S in json.dumps(e.payload, default=str):
            print(f"  seq={e.sequence:<3} {e.event_type:<34} has_execution_id={'execution_id' in e.payload}")
    q = execution_registry._queues[eid]; items = []
    while not q.empty(): items.append(q.get_nowait())
    print("\nLIVE QUEUE items for", eid, "->", len(items), "| containing sentinel:",
          [(i['event_type']) for i in items if S in json.dumps(i, default=str)])
    snap = await execution_registry.get(eid).snapshot()
    print("graph SNAPSHOT contains sentinel:", S in json.dumps(snap, default=str))
    for n in snap["nodes"]:
        if S in json.dumps(n, default=str):
            print("   node:", n.get("title"), {k: n[k] for k in n if S in str(n[k])})
asyncio.run(main())
