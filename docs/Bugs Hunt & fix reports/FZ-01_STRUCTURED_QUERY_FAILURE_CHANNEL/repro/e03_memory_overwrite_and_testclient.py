import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, json, sys, tempfile, pathlib
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
import interface.api as api
import core.orchestrator as om

Q = "Summarize the quarterly report."

async def overwrite_and_evaluator():
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True)
    p1, p2, p3 = _mock_llm_calls()
    iid = om._interaction_id(Q)
    with p1 as eng, p2, p3:
        eng.return_value.assemble_context = AsyncMock(return_value="")
        good = await orch.handle(Q, execution_id="exec-good")
        e1 = await mem.read(iid)
        print("RUN1 (success) answer:", repr(good), "| L1 content:", repr(e1.content if e1 else None))
        adapter._fail = True
        bad = await orch.handle(Q, execution_id="exec-bad")
        e2 = await mem.read(iid)
        print("RUN2 (adapter fails) answer:", repr(bad), "| L1 content now:", repr(e2.content if e2 else None))
    evs = await es.query(event_type="cognitive.evaluation_completed", limit=10)
    for e in sorted(evs, key=lambda e: e.sequence):
        print("  evaluation_completed payload:", {k: e.payload[k] for k in ("goal_completed","quality_score","workflow_id")})
    await orch.close()

def testclient_probe():
    from fastapi.testclient import TestClient
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=True)
    api._orchestrator = orch
    p1, p2, p3 = _mock_llm_calls()
    client = TestClient(api.app, base_url="http://localhost")
    with p1 as eng, p2, p3:
        eng.return_value.assemble_context = AsyncMock(return_value="")
        r = client.post("/query", json={"query": Q, "execution_id": "exec-tc"}, headers={"X-OCBrain-Local": "1"})
    print("TestClient POST /query ->", r.status_code, r.json())



asyncio.run(overwrite_and_evaluator())
testclient_probe()
