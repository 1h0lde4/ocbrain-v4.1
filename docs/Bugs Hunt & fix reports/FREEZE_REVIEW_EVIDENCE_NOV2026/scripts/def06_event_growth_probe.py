"""DEF-06 / EVG-04 probe: how many events and how many bytes does the EventStream store grow by per Orchestrator.handle() call,
and is anything ever removed? Uses the repo's own test construction (tests/test_orchestrator_memory_migration.py): a real Orchestrator with a mocked
router (fixed RouteResult), mocked ContextMemory and mocked UnifiedMemory, writing to the real default SQLite event store (.data/events/stream.db
relative to the current directory). Run from a throw-away checkout with HOME at an empty directory.
Limits: mocked provider/memory, so event content for a real workload will differ; per-request figure is for this stubbed path only."""
import asyncio, os, sys, sqlite3, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from unittest.mock import MagicMock, AsyncMock
from core.context import ContextMemory
from core.model_router import RouteResult
from core.orchestrator import Orchestrator
from core.memory.unified_memory import UnifiedMemory

DB = ".data/events/stream.db"
def size():
    return sum(os.path.getsize(DB + s) for s in ("", "-wal", "-shm") if os.path.exists(DB + s))
def stats():
    c = sqlite3.connect(DB)
    try:
        n, b = c.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(payload) + LENGTH(event_type) + LENGTH(source) + LENGTH(event_id)), 0) FROM events").fetchone()
        types = dict(c.execute("SELECT event_type, COUNT(*) FROM events GROUP BY event_type").fetchall())
    finally:
        c.close()
    return n, b, types

async def main():
    router = MagicMock(); router.route = AsyncMock(return_value=RouteResult(answer="mocked answer", source="mock"))
    orch = Orchestrator(modules={}, context=MagicMock(spec=ContextMemory), router=router, memory=AsyncMock(spec=UnifiedMemory))
    await orch.handle("warm-up query")          # create the store and settle schema
    n0, b0, t0 = stats(); s0 = size()
    N = 50
    for i in range(N):
        await orch.handle(f"growth probe query number {i} about the event stream")
    n1, b1, t1 = stats(); s1 = size()
    await orch.close()
    print(f"queries: {N} | rows before/after: {n0} -> {n1} | rows added: {n1 - n0} ({(n1 - n0) / N:.1f} per query)")
    print(f"row payload bytes before/after: {b0} -> {b1} | added {b1 - b0} ({(b1 - b0) / N:.0f} B per query)")
    print(f"on-disk bytes (db+wal+shm) before/after: {s0} -> {s1} | added {s1 - s0} ({(s1 - s0) / N:.0f} B per query)")
    added = {k: t1.get(k, 0) - t0.get(k, 0) for k in t1 if t1.get(k, 0) - t0.get(k, 0)}
    print("event types added (count):", dict(sorted(added.items(), key=lambda kv: -kv[1])))
    print("rows ever removed: rows after >= rows before ->", n1 >= n0)

asyncio.run(main())
