import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, json, sys, tempfile, pathlib
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
from core.runtime.execution_graph import execution_registry

async def run(label, adapter_fails):
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=adapter_fails)
    eid = f"exec-e-{label}"
    execution_registry.create(eid, title="t"); execution_registry.attach_event_stream(es)
    real = es.append
    state = {"failed_once": False}
    async def flaky(*a, **k):
        et = k.get("event_type") or (getattr(a[0], "event_type", None) if a else None)
        pl = k.get("payload") or (getattr(a[0], "payload", None) if a else None) or {}
        if et == "execution.node.status" and pl.get("node_id") == eid and pl.get("status") in ("completed", "failed"):
            state["failed_once"] = True
            raise RuntimeError("simulated append failure on root terminal status")
        return await real(*a, **k)
    es.append = flaky
    p1, p2, p3 = _mock_llm_calls()
    with p1 as eng, p2, p3:
        eng.return_value.assemble_context = AsyncMock(return_value="")
        ans = await orch.handle("Summarize the quarterly report.", execution_id=eid)
    await orch.close()
    evs = await es.query(limit=1000)
    root_terminal_events = [e.event_type for e in sorted(evs, key=lambda e: e.sequence)
                            if e.event_type in ("execution.completed", "execution.failed") and e.payload.get("execution_id") == eid]
    q = execution_registry._queues[eid]; items = []
    while not q.empty(): items.append(q.get_nowait())
    snap = await execution_registry.get(eid).snapshot()
    root = [n["status"] for n in snap["nodes"] if n["node_id"] == eid]
    qtypes = [i["event_type"] for i in items]
    qterm = [t for t in qtypes if t in ("execution.completed", "execution.failed", "execution.cancelled")]
    q_events = [e.event_type for e in evs if e.event_type.startswith("orchestrator.query_")]
    print(f"[{label}] append-failure triggered: {state['failed_once']} | handle() -> {ans!r}")
    print(f"   graph root status: {root} | persisted root terminal events: {root_terminal_events} | live-queue terminal types: {qterm}")
    print(f"   persisted query-level events: {q_events}")

async def main():
    await run("workflow_failed", True)
    await run("workflow_ok", False)
asyncio.run(main())
