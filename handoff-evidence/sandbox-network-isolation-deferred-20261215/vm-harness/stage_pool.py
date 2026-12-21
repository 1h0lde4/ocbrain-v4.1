"""B11 evidence stage, run inside the disposable VM (never on a session host).

  stage_pool.py probe-default   the real capacity probe against dockerd's default address pools
  stage_pool.py small-pool      dockerd started with --default-address-pool base=10.99.0.0/22,size=24
                                (room for exactly four /24 networks): the real pool-exhaustion text,
                                the probe result, and a real create() refused by the daemon

It imports the repository's own helpers; it changes nothing in the repository.
"""
import asyncio
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, "/home/claude/ocbrain-v4.1")
from core.sandbox.backends import docker_backend as D  # noqa: E402
from tests.core.sandbox import test_docker_backend as T  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def say(msg: str) -> None:
    print(msg, flush=True)


def expect(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, ok, detail))
    say(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" | {detail}" if detail else ""))


def sh(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(list(argv), capture_output=True, text=True)


def sandbox_nets() -> list[str]:
    return sh("docker", "network", "ls", "-q", "--filter", "label=ocbrain.sandbox=1").stdout.split()


def probe_nets() -> list[str]:
    return sh("docker", "network", "ls", "-q", "--filter", "label=ocbrain.sandbox.probe").stdout.split()


def containers() -> list[str]:
    return sh("docker", "ps", "-aq").stdout.split()


def image() -> str:
    return os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "python:3.12-slim")


async def probe_default() -> None:
    say("== probe against the default address pools")
    say("kernel " + os.uname().release + " | docker " + sh("docker", "version", "--format", "{{.Server.Version}}").stdout.strip())
    info = sh("docker", "info").stdout
    say("docker info pools: " + " / ".join(l.strip() for l in info.splitlines() if "Pool" in l or "Base:" in l or "Size:" in l) or "(none listed)")
    existing = len(sandbox_nets())
    backend = T._networked_backend(image(), capacity_probe=None)
    result = await backend._probe_capacity()
    say(f"probe result={result} existing_sandbox_networks={existing} ceiling={D.MAX_CONCURRENT_SANDBOX_NETWORKS}")
    expect("the probe stops at the ceiling on default pools", result == D.MAX_CONCURRENT_SANDBOX_NETWORKS, f"result={result}")
    expect("the probe left no probe network", probe_nets() == [], str(probe_nets()))
    expect("the probe left no sandbox network", len(sandbox_nets()) == existing)


async def small_pool() -> None:
    say("== small address pool: base=10.99.0.0/22 size=24 (four networks)")
    say("kernel " + os.uname().release + " | docker " + sh("docker", "version", "--format", "{{.Server.Version}}").stdout.strip())
    info = sh("docker", "info").stdout
    say("docker info pools: " + " / ".join(l.strip() for l in info.splitlines() if "Pool" in l or "Base:" in l or "Size:" in l))
    before = (len(containers()), len(sandbox_nets()), len(probe_nets()))
    bridge = sh("docker", "network", "inspect", "bridge", "--format", "{{range .IPAM.Config}}{{.Subnet}}{{end}}").stdout.strip()
    free = 4 - (1 if bridge.startswith("10.99.") else 0)
    say(f"default bridge subnet={bridge} -> free /24 subnets in the pool: {free}")
    # 1. the raw daemon message
    made: list[str] = []
    refusal = ""
    for i in range(12):
        name = f"ocbrain-test-pool-{i:02d}"
        r = sh("docker", "network", "create", "--internal", "--label", "ocbrain.test.pool=1", name)
        if r.returncode != 0:
            refusal = r.stderr.strip()
            break
        made.append(name)
    say(f"raw: {len(made)} internal networks created before the daemon refused")
    say(f"raw: refusal text = {refusal!r}")
    for n in made:
        sh("docker", "network", "rm", n)
    expect("the daemon refused after the free subnets are used", len(made) == free, f"created={len(made)}")
    expect("the real refusal text is recognised as pool exhaustion", D._is_pool_exhausted(refusal), refusal)
    expect("the real refusal text is not mistaken for a name conflict", not D._is_name_conflict(refusal))
    expect("the raw loop cleaned up", sh("docker", "network", "ls", "-q", "--filter", "label=ocbrain.test.pool=1").stdout.split() == [])
    # 2. the backend's own probe
    backend = T._networked_backend(image(), capacity_probe=None)
    result = await backend._probe_capacity()
    say(f"probe result={result}")
    expect("the probe measures the free subnets", result == free, f"result={result}")
    expect("the probe left no probe network", probe_nets() == [], str(probe_nets()))
    # 3. a real create refused by the daemon (local limit raised to 29 so the daemon is the one that refuses)
    async def big() -> int:
        return 29

    backend2 = T._networked_backend(image(), capacity_probe=big)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ocb-pool-"))
    handles = []
    refused = None
    try:
        for i in range(6):
            req = T._d10_request(tmp / f"r{i}", ("true",))
            try:
                handles.append(await backend2.create(req))
            except D.DockerBackendCapacityError as exc:
                refused = (i, str(exc))
                break
        say(f"create: {len(handles)} sandboxes created before the refusal")
        say(f"create: refusal = {refused[1] if refused else None!r}")
        expect("one networked sandbox per free subnet was created", len(handles) == free, f"created={len(handles)}")
        expect("the next one was refused with DockerBackendCapacityError", refused is not None and refused[0] == free, str(refused and refused[0]))
        expect("the refusal left one sandbox network per created sandbox", len(sandbox_nets()) == free, str(len(sandbox_nets())))
        expect("no half-made network or container from the refused create", len(containers()) == free, f"containers={len(containers())}")
    finally:
        for h in handles:
            try:
                await backend2.destroy(h)
            except Exception as exc:  # noqa: BLE001 - evidence harness: report, keep cleaning
                say(f"destroy failed: {exc!r}")
    after = (len(containers()), len(sandbox_nets()), len(probe_nets()))
    expect("baseline restored (containers, sandbox networks, probe networks)", after == before, f"before={before} after={after}")


def main() -> int:
    mode = sys.argv[1]
    asyncio.run({"probe-default": probe_default, "small-pool": small_pool}[mode]())
    failed = [r for r in RESULTS if not r[1]]
    say(f"SUMMARY {mode}: {len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


sys.exit(main())
