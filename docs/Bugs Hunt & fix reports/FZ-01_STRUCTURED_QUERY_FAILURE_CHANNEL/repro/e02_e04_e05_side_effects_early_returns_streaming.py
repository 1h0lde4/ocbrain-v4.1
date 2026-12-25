import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, json, sys, tempfile, pathlib
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
import interface.api as api
from core.runtime.execution_graph import execution_registry
import core.orchestrator as orch_mod

def show(evs, only=("orchestrator.","execution.completed","execution.failed","workflow.completed","cognitive.evaluation","cognitive.reflection")):
    for e in sorted(evs, key=lambda e: e.sequence):
        if e.event_type.startswith(only):
            p = e.payload
            k = {x: p[x] for x in ("execution_id","request_id","success","status","outcome","node_id") if x in p}
            print(f"   seq={e.sequence:<3} {e.event_type:<34} src={e.source[:20]:<20} {k}")

async def part_b_side_effects():
    print("\n=== (b) SIDE EFFECTS after genuine workflow failure (K4.2, failing adapter) ===")
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=True)
    mem_write = AsyncMock(wraps=mem.write); mem.write = mem_write
    shadow = MagicMock()
    p1, p2, p3 = _mock_llm_calls()
    try:
        with p1 as eng, p2, p3, patch.object(orch_mod, "shadow_learner", shadow):
            eng.return_value.assemble_context = AsyncMock(return_value="")
            ans = await orch.handle("Summarize the quarterly report.", execution_id="exec-b")
    finally:
        await orch.close()
    print("   handle() ->", repr(ans))
    print("   context.save calls:", orch.context.save.call_count, "args[2] (answer):", repr(orch.context.save.call_args.args[2]) if orch.context.save.call_count else None)
    print("   memory.write calls:", mem_write.await_count, "content:", repr(mem_write.await_args.kwargs.get("content")) if mem_write.await_count else None)
    print("   shadow_learner.record_interaction calls:", shadow.record_interaction.call_count)
    evs = await es.query(limit=500)
    types = [e.event_type for e in evs]
    print("   EvaluatorWorker ran:", "cognitive.evaluation_completed" in types, "| ReflectionWorker ran:", "cognitive.reflection_completed" in types)
    ev = [e for e in evs if e.event_type=="cognitive.evaluation_completed"]
    if ev: print("   evaluation payload keys:", sorted(ev[0].payload.keys()))
    # Does EvaluatorWorker see the workflow failure at all? it receives only execution_plan:
    print("   (Evaluator invoked with metadata parameters keys: ['execution_plan'] -- per orchestrator.py:598-603)")

async def part_c_early_returns():
    print("\n=== (c) WorkflowRuntime EARLY unsuccessful returns ===")
    from core.workflow.definition import WorkflowDefinition, WorkflowNode
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True)
    wfr = orch._workflow_runtime
    bad = WorkflowDefinition(workflow_id="bad", name="bad", nodes=[], entry_node="missing")
    print("   definition.validate() errors:", bad.validate())
    res = await wfr.execute(bad, query="q", metadata={"execution_id": "exec-c1"})
    print("   result.success:", res.success, "| error:", res.error)
    evs = await es.query(limit=100)
    print("   terminal-ish events emitted:", [e.event_type for e in evs if e.event_type.startswith(("execution.completed","execution.failed","workflow."))])
    snap = await execution_registry.get("exec-c1").snapshot()
    print("   graph root status after early failure:", [n["status"] for n in snap["nodes"] if n["node_id"]=="exec-c1"])
    # unexpected exception path
    orch2, es2, *_ = _build_runtime_stack(pathlib.Path(tempfile.mkdtemp()), use_k42_frontend=True)
    wfr2 = orch2._workflow_runtime
    from core.workflow.definition import build_planner_workflow
    d = build_planner_workflow()
    with patch.object(wfr2, "_execute_from", side_effect=RuntimeError("boom /secret/path")):
        res2 = await wfr2.execute(d, query="q", metadata={"execution_id": "exec-c2"})
    print("   [unexpected exc] success:", res2.success, "| error:", res2.error)
    evs2 = await es2.query(limit=100)
    print("   terminal-ish events:", [e.event_type for e in evs2 if e.event_type.startswith(("execution.completed","execution.failed","workflow.completed"))])
    snap2 = await execution_registry.get("exec-c2").snapshot()
    print("   graph root status:", [n["status"] for n in snap2["nodes"] if n["node_id"]=="exec-c2"])

async def part_d_multimodule_stream():
    print("\n=== (d) multi-module streaming, real K4.2 failing stack ===")
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=True)
    from core.events.event_stream import get_event_stream
    import core.events.event_stream as esmod
    esmod._event_stream = es if hasattr(esmod, "_event_stream") else None
    eid = "exec-d"
    execution_registry.create(eid, title="OCBrain execution"); execution_registry.attach_event_stream(es)
    two = [SimpleNamespace(module="a", subtask="x"), SimpleNamespace(module="b", subtask="y")]
    p1, p2, p3 = _mock_llm_calls()
    frames = []
    with p1 as eng, p2, p3, patch("core.parser.parse", lambda q: q), \
         patch("core.classifier.label", AsyncMock(return_value=["a","b"])), \
         patch("core.decomposer.build", lambda p, l: two), \
         patch("core.events.event_stream.get_event_stream", lambda: es), \
         patch("interface.api.get_event_stream", lambda: es, create=True):
        eng.return_value.assemble_context = AsyncMock(return_value="")
        async for f in api._stream_response(orch, "Summarize the quarterly report.", eid):
            frames.append(f)
    await orch.close()
    print("   SSE frames:", [f.strip() for f in frames])
    evs = await es.query(limit=500)
    show(evs, only=("orchestrator.query","execution.completed","execution.failed","workflow.completed"))
    snap = await execution_registry.get(eid).snapshot()
    print("   graph statuses:", [(n["title"][:22], n["status"]) for n in snap["nodes"]])

async def part_d2_governance_stream():
    print("\n=== (d2) multi-module streaming when handle() returns a NON-answer (stub returning governance-rejection text) ===")
    tmp = pathlib.Path(tempfile.mkdtemp())
    from core.events.event_stream import EventStream, SQLiteEventStore
    es = EventStream(store=SQLiteEventStore(db_path=str(tmp/"e.db")))
    eid = "exec-d2"; execution_registry.create(eid, title="OCBrain execution"); execution_registry.attach_event_stream(es)
    orch = SimpleNamespace(context=SimpleNamespace(), handle=AsyncMock(return_value="This request was blocked by governance (X): reason"))
    two = [SimpleNamespace(module="a", subtask="x"), SimpleNamespace(module="b", subtask="y")]
    frames = []
    with patch("core.parser.parse", lambda q: q), patch("core.classifier.label", AsyncMock(return_value=["a","b"])), \
         patch("core.decomposer.build", lambda p, l: two), patch("core.events.event_stream.get_event_stream", lambda: es):
        async for f in api._stream_response(orch, "hi", eid):
            frames.append(f)
    print("   SSE frames (first 2 + last):", [frames[0].strip(), frames[-1].strip()], "count", len(frames))
    evs = await es.query(limit=100)
    show(evs, only=("execution.completed","execution.failed","execution.node"))
    snap = await execution_registry.get(eid).snapshot()
    print("   graph statuses:", [(n["title"][:22], n["status"]) for n in snap["nodes"]])

async def main():
    await part_b_side_effects(); await part_c_early_returns(); await part_d_multimodule_stream(); await part_d2_governance_stream()
asyncio.run(main())
