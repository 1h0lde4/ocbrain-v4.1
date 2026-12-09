"""AZ2 control probe (new, read-only): when does the tree under test admit a request to GET /executions/{id},
one of the endpoints behind the HTTP-layer findings? Four cases through the real ASGI app:
no credentials; a wrong token; a valid token with a non-local Host; a valid token with a local Host.
On a tree without the DEBT-025 boundary (the review baseline) all four are admitted; on main only the last is.
The token comes from OCBRAIN_API_TOKEN and is never printed."""
import asyncio, os, sys
sys.path.insert(0, ".")
import httpx
from interface import api
TOKEN = os.environ["OCBRAIN_API_TOKEN"]
CASES = [
    ("no Authorization header, Host 127.0.0.1", "http://127.0.0.1", {}),
    ("wrong bearer token, Host 127.0.0.1", "http://127.0.0.1", {"Authorization": "Bearer " + "x" * 43}),
    ("valid bearer token, Host t (not local)", "http://t", {"Authorization": "Bearer " + TOKEN}),
    ("valid bearer token, Host 127.0.0.1", "http://127.0.0.1", {"Authorization": "Bearer " + TOKEN}),
]
async def main():
    for label, base, hdr in CASES:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app), base_url=base,
                                     headers={"X-OCBrain-Local": "1", **hdr}) as c:
            r = await c.get("/executions/az2-control")
            print(f"{label:42s} -> HTTP {r.status_code}")
asyncio.run(main())
