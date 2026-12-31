import os
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1-at-e08f77e")
import asyncio, sys, tempfile, pathlib
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "tests"))
from unittest.mock import AsyncMock
from test_runtime_integration import _build_runtime_stack, _mock_llm_calls
from core.runtime.execution_graph import execution_registry

async def run(label, adapter_fails, fail_mode):
    tmp = pathlib.Path(tempfile.mkdtemp())
    orch, es, mem, wr, adapter = _build_runtime_stack(tmp, use_k42_frontend=True, adapter_fails=adapter_fails)
    eid = f"exec-f-{label}"
    execution_registry.create(eid, title="t"); execution_registry.attach_event_stream(es)
    seen = []
    def handler(ev):                                   # request-scoped evidence handler (closure, no module state)
        p = ev.payload
        if p.get("execution_id") == eid and p.get("node_id") == eid:
            seen.append(ev.event_type)
    es.subscribe("execution.completed", handler); es.subscribe("execution.failed", handler)
    real = es.append
    async def flaky(*a, **k):
        et = k.get("event_type") or (a[0] if a and isinstance(a[0], str) else getattr(a[0], "event_type", None) if a else None)
        pl = k.get("payload") or (getattr(a[0], "payload", None) if a and not isinstance(a[0], str) else None) or {}
        if fail_mode == "status" and et == "execution.node.status" and pl.get("node_id") == eid and pl.get("status") in ("completed", "failed"):
            raise RuntimeError("append failure (root terminal status)")
        if fail_mode == "event" and et in ("execution.completed", "execution.failed") and pl.get("execution_id") == eid and pl.get("node_id") == eid:
            raise RuntimeError("append failure (root terminal event)")
        return await real(*a, **k)
    es.append = flaky
    p1, p2, p3 = _mock_llm_calls()
    try:
        with p1 as eng, p2, p3:
            eng.return_value.assemble_context = AsyncMock(return_value="")
            ans = await orch.handle("Summarize the quarterly report.", execution_id=eid)
    finally:
        es.unsubscribe("execution.completed", handler); es.unsubscribe("execution.failed", handler)
    await orch.close()
    snap = await execution_registry.get(eid).snapshot()
    root = [n["status"] for n in snap["nodes"] if n["node_id"] == eid][0]
    left = len(es._subscribers.get("execution.completed", [])) + len(es._subscribers.get("execution.failed", []))
    print(f"[{label:<22}] root={root:<9} handler observed root terminal: {seen or 'NONE'} | handle()->{'P09 sentence' if 'went wrong' in ans else repr(ans)[:28]} | leftover handlers: {left}")

async def main():
    await run("normal_success", False, None)
    await run("normal_failure", True, None)
    await run("status_append_fails", True, "status")
    await run("event_append_fails", True, "event")
asyncio.run(main())
