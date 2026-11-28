"""FZ-05a probe: do authenticated GET /executions/{unknown-id} requests allocate registry entries, and are they ever removed?
In-process TestClient; run from the repo root with OCBRAIN_API_TOKEN set to a throwaway value and HOME at an empty dir."""
import os, sys, uuid, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.CRITICAL)
sys.path.insert(0, ".")
from unittest.mock import MagicMock
from fastapi.testclient import TestClient
from interface import api
from core.runtime.execution_graph import execution_registry

TOK = os.environ["OCBRAIN_API_TOKEN"]
api.setup(MagicMock(), None)
c = TestClient(api.app, raise_server_exceptions=False)
H = {"Host": "localhost:7437", "Authorization": "Bearer " + TOK}
before = len(list(execution_registry.ids()))
N = 500
codes = {c.get(f"/executions/{uuid.uuid4()}", headers=H).status_code for _ in range(N)}
after = len(list(execution_registry.ids()))
print(f"requests: {N} distinct unknown execution ids | response statuses: {sorted(codes)}")
print(f"registry entries before: {before} | after: {after} | growth: {after - before}")
removers = [m for m in dir(execution_registry) if any(k in m.lower() for k in ("evict", "remove", "delete", "pop", "clear", "expire", "prune"))]
print("registry removal/eviction methods present:", removers or "none")
