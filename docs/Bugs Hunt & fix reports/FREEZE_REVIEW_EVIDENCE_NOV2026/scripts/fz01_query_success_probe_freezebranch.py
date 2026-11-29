"""FZ-01 probe variant for the unreviewed branch fix/freeze-stream-retention-identity @ e872e09, whose /query calls
Orchestrator.handle_with_result() and maps result.success to the response. handle_with_result is replaced by an AsyncMock returning
an OrchestratorResult that reports failure. Shows the API layer's mapping only; the orchestrator itself is mocked.
Run from the branch checkout with OCBRAIN_API_TOKEN set to a throwaway value and HOME at an empty dir."""
import os, sys, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from unittest.mock import MagicMock, AsyncMock
from fastapi.testclient import TestClient
from interface import api
from core.orchestrator import OrchestratorResult

TOK = os.environ["OCBRAIN_API_TOKEN"]
FAIL = "I'm sorry, something went wrong while processing your request. Please try again."
orch = MagicMock()
orch.handle_with_result = AsyncMock(return_value=OrchestratorResult(success=False, answer=FAIL, error="workflow_failed"))
api.setup(orch, None)
c = TestClient(api.app, raise_server_exceptions=False)
H = {"Host": "localhost:7437", "Authorization": "Bearer " + TOK, "X-OCBrain-Local": "1"}
r = c.post("/query", headers=H, json={"query": "do something"})
print("status:", r.status_code)
print("body:", r.json())
print("handle_with_result awaited:", orch.handle_with_result.await_count, "time(s)")
print("=> success field:", r.json().get("success"), "| error:", r.json().get("error"))
