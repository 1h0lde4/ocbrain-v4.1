"""FZ-01 probe: does POST /query report success when the orchestrator returns its generic failure text?
In-process TestClient; the orchestrator's handle() is replaced by an AsyncMock returning the project's generic
failure sentence. Run from the repo root with OCBRAIN_API_TOKEN set to a throwaway value and HOME at an empty dir."""
import os, sys, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from unittest.mock import MagicMock, AsyncMock
from fastapi.testclient import TestClient
from interface import api

TOK = os.environ["OCBRAIN_API_TOKEN"]
orch = MagicMock()
FAIL = "I'm sorry, something went wrong while processing your request. Please try again."
orch.handle = AsyncMock(return_value=FAIL)
api.setup(orch, None)
c = TestClient(api.app, raise_server_exceptions=False)
H = {"Host": "localhost:7437", "Authorization": "Bearer " + TOK, "X-OCBrain-Local": "1"}  # mutating requests need the local-origin header
r = c.post("/query", headers=H, json={"query": "do something"})
print("status:", r.status_code)
print("body:", r.json())
print("orchestrator.handle called:", orch.handle.await_count, "time(s)")
print("=> success field:", r.json().get("success"), "| handle() returned the generic failure text:", FAIL[:40] + "...")
