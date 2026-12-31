import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
"""Read-only reproduction of FZ-01 on baseline e08f77e (scratch clone; no repo edits)."""
import asyncio, json, sys, tempfile, pathlib
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
import interface.api as api
from core.runtime.execution_graph import execution_registry

async def run_nonstream(exec_id):
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=True)
    api._orchestrator = orch
    p1, p2, p3 = _mock_llm_calls()
    try:
        with p1 as eng, p2, p3:
            eng.return_value.assemble_context = AsyncMock(return_value="")
            resp = await api.query(api.QueryRequest(query="Summarize the quarterly report.", execution_id=exec_id))
    finally:
        await orch.close()
    print("== NON-STREAM /query, failing adapter (K4.2) ==")
    print("adapter.call_count:", adapter.call_count)
    print("QueryResponse.success:", resp.success, "| error:", resp.error)
    print("answer repr:", repr(resp.answer))
    print("meta:", resp.meta)
    evs = await es.query(limit=500)
    for e in sorted(evs, key=lambda e: e.sequence):
        p = e.payload
        keys = {k: p[k] for k in ("execution_id","request_id","success","status","outcome","error_type","node_id") if k in p}
        if e.event_type.startswith(("orchestrator.","execution.","workflow.","cognitive.evaluation","cognitive.reflection")):
            print(f"  seq={e.sequence:<3} {e.event_type:<38} src={e.source:<18} {keys}")
    g = execution_registry.get(exec_id)
    snap = await g.snapshot() if g else None
    print("graph root status:", [n['status'] for n in snap['nodes'] if n['node_id']==exec_id] if snap else None)
    print("memory writes (interaction rows) present:", end=" ")
    try:
        r = await mem.search("quarterly report", limit=5) if hasattr(mem, "search") else None
        print(bool(r))
    except Exception as ex:
        print("n/a", type(ex).__name__)

asyncio.run(run_nonstream("exec-repro-1"))
