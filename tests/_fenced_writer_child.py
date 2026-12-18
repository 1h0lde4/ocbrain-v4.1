"""Child process for tests/test_workflow_instance_guard.py (not a test module: no ``test_`` prefix).

argv: <repo_root> <events_db_path> <instance_id> <lease_ttl_seconds>

Takes a claim in the EventStream's OWN database (decision D-5), prints ``CLAIMED <token>``,
then publishes PROTECTED events (``EventStream.append(..., fence=...)``) every 20 ms and
never renews its lease. When the lease runs out the store must refuse its next write: the
child then prints ``REFUSED <events_written>`` and exits. The parent uses this to prove, with
a real second process (and on Windows in CI), that a holder whose lease expired cannot write.
"""
import asyncio
import sys

sys.path.insert(0, sys.argv[1])
DB, INSTANCE, TTL = sys.argv[2], sys.argv[3], float(sys.argv[4])

from core.events.event_stream import EventStream, SQLiteEventStore  # noqa: E402
from core.events.fencing import Fence, FencedOutError  # noqa: E402
from core.workflow.instance_guard import SqliteClaimStore  # noqa: E402


async def main() -> None:
    store = SQLiteEventStore(db_path=DB)
    claims = SqliteClaimStore.from_event_store(store)
    stream = EventStream(store)
    out = await claims.acquire(INSTANCE, holder_id="child", operation="execute", ttl_s=TTL)
    print("CLAIMED", out.fencing_token, flush=True)
    fence = Fence(INSTANCE, "child", out.fencing_token)
    written = 0
    while True:
        try:
            await stream.append("child.write", source="child", payload={"n": written}, fence=fence)
        except FencedOutError:
            print("REFUSED", written, flush=True)
            return
        written += 1
        await asyncio.sleep(0.02)


asyncio.run(main())
