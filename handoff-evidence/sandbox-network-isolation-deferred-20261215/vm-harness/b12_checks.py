"""B12 refusal checks inside the disposable VM (real daemon, real iptables)."""
import asyncio, socket, subprocess, sys, tempfile
from core.sandbox.backends.docker_backend import DockerBackend, DockerBackendError, DockerBackendEnforcementError
from core.sandbox.contracts import SandboxPolicy, SandboxRequest

async def _capacity():
    return 8  # skip the 29-network probe: slow under emulation, evidenced by B11

CANARY = "ocbrain-test/canary:local"
SCRIPT = "scripts/sandbox/provision_network_isolation.sh"

def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout

def state():
    return (sh("docker", "ps", "-aq"), sh("docker", "network", "ls", "-q", "--filter", "label=ocbrain.sandbox=1"))

async def attempt(backend):
    ws = tempfile.mkdtemp()
    req = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=ws + "/w", allowed_hosts=("example.com",), timeout_sec=30))
    try:
        handle = await backend.create(req)
    except DockerBackendError as exc:
        return type(exc).__name__, str(exc)
    result = await backend.run(handle, req)
    await backend.destroy(handle)
    return "created", f"exit={result.exit_code}"

async def main(mode):
    backend = DockerBackend(image_ref="python:3.12-slim", capacity_probe=_capacity, canary_image=sys.argv[2] if len(sys.argv) > 2 else CANARY)
    caps = [l for l in open("/proc/self/status") if l.startswith(("CapEff", "CapBnd"))]
    before = state()
    holder = None
    if mode == "collision":
        holder = socket.socket(); holder.bind(("0.0.0.0", 3128)); holder.listen()
    outcome, detail = await attempt(backend)
    if holder:
        holder.close()
    print(f"[{mode}] {outcome}: {detail[:300]}")
    print(f"[{mode}] net_admin in effective set: {bool(int(caps[0].split()[1], 16) >> 12 & 1) if caps[0].startswith('CapEff') else caps}")
    print(f"[{mode}] baseline restored: {state() == before}")

asyncio.run(main(sys.argv[1]))
