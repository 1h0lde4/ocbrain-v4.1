"""tests/core/sandbox/test_network_isolation_contract_namespace.py -- batch B04 of
the `sandbox-network-isolation` workstream: the shared network-isolation contract
(INV-1) run against `NamespaceBackend` (TC-17), plus the F24 probe as a committed case.

Architecture Sources:
    docs/architecture/sandbox-network-isolation-master-specification.md
        §5 (INV-1), §12 (NamespaceBackend, ruling D4), §14 (TC-17), §15 (file
        boundary), §16 B04 (scope, requirements, acceptance)
    docs/architecture/sandbox-b3-host-firewall-supplement-study.md (F24; Appendix
        A.E8 is the scratch probe that case `test_tc17_f24_...` turns into a test)
    tests/core/sandbox/test_network_isolation_contract.py (B01: the probes, the
        host-side observers, the violation classes and the marker rules reused here)

Subject. The `NamespaceBackend` at the commit this file is committed on (named
netns + veth /30 + host-side `AllowlistProxy`; DEBT-023). It is NOT `main`'s
deny-all `NamespaceBackend`, which advertises no `NETWORK_ALLOWLIST` and rejects
`allowed_hosts` at admission (ruling OD-14; reconciliation document, B04 section).
Nothing in this file changes `namespace_backend.py`, `admission.py`, `contracts.py`
or `_net_proxy.py` (spec §15), and no case decides remediation or withdrawal: that
is decision gate DG-2.

Why a separate module and not a new backend in B01's registry. B01's fixtures
(`host_baseline`, `_describe`, `_created`) are Docker introspection. Parametrizing
them would rewrite B01's evidence-bearing code; this module instead imports B01's
probes, observers, violation classes and meta-test helper unchanged and adds only
the NamespaceBackend adapters (sandbox view, host baseline, host gate).

Expected state. Each case is classified by the run that established it, recorded in
`_EXPECTED` below and cross-checked by the meta-tests:

    red   `xfail(strict=True, raises=Debt040Violation)` -- the contract is violated
          and the violation class is raised ONLY by the contract assertion, after
          every setup step and control has held. Any other failure (a harness
          error, a failed control, an ordinary AssertionError) is not absorbed.
          `strict=True`: when a change makes the case pass it XPASSes and fails the
          suite, which forces that change to remove the marker (never the
          known-failures manifest, PI §16.4).
    green no marker -- the contract holds and the case pins that it keeps holding.

How a case proves it ran (spec §16 B04, risk): the host listener answers from the
host (setup fired); the sandbox's own proxy answers `403` for a disallowed name
(positive control: the probe measures a working network path); a `127.0.0.1`-bound
listener stays unreachable through the gateway (negative control); the sandbox and
the host-side observer must agree on what was reached; and the host returns to its
start-of-test baseline (netns, veth links, cgroups, firewall without counters).

Host gate (OD-15). The cases SKIP, with one stated reason, unless the host can run
`NamespaceBackend` for real: root, `unshare` of user/net, `ip netns add` (tried and
removed), writable cgroup v1 `memory` and `pids`, and a `python3` under /usr (the
jail's read-only base rootfs). A hosted-CI skip or an infrastructure failure is NOT
a verdict (OD-15); the evidence for these cases is the recorded run on a host that
passes the gate (see the reconciliation document).

Hermeticity (spec §14): every upstream is a host-local loopback server this file
starts; the names used in allowlists never resolve and are never dialed.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from core.sandbox.backends.namespace_backend import NamespaceBackend
from core.sandbox.contracts import SandboxHandle, SandboxPolicy, SandboxRequest

# Reused unchanged from B01 (the shared contract) and the Docker suite (the loopback upstream).
from .test_docker_backend import _RecordingUpstream
from .test_network_isolation_contract import (
    _TC01_PROBE,
    _TC02_PROBE,
    _TC03_PROBE,
    ContractViolation,
    Debt039Violation,
    Debt040Violation,
    HarnessError,
    _agree_with_upstream,
    _closing_all,
    _ephemeral_range,
    _host_send_tcp,
    _host_send_udp,
    _host_tcp_connects,
    _http_status_code,
    _kv,
    _need,
    _off_loop,
    _TcpRecorder,
    _token,
    _UdpRecorder,
    _variant_marks,
    _via_a,
)

# ======================================================================
# Host gate (OD-15)
# ======================================================================

_SKIP_REASON = (
    "requires root, unshare, iproute2 (ip netns add), writable cgroup v1 memory and pids "
    "controllers, and a python3 under /usr"
)
_CGROUP_PREFIX = "ocbrain-sandbox-ns-"


def _jail_python() -> str | None:
    """A python3 the jail can exec: its REAL path must be under /usr (the base
    rootfs bind-mounts /bin, /lib, /lib64, /usr; a symlink through /etc or a
    virtualenv outside /usr does not resolve inside the chroot)."""
    found = shutil.which("python3")
    if not found:
        return None
    real = os.path.realpath(found)
    return real if real.startswith("/usr/") else None


def _namespace_host_ready() -> bool:
    try:
        probe = subprocess.run(
            ["unshare", "--user", "--map-root-user", "--net", "--fork", "--", "true"],
            capture_output=True,
            timeout=10,
        )
        if probe.returncode != 0:
            return False
        for controller in ("memory", "pids"):
            path = f"/sys/fs/cgroup/{controller}"
            if not (os.path.isdir(path) and os.access(path, os.W_OK)):
                return False
        name = f"ob04gate{uuid.uuid4().hex[:8]}"
        if subprocess.run(["ip", "netns", "add", name], capture_output=True, timeout=10).returncode != 0:
            return False
        if subprocess.run(["ip", "netns", "delete", name], capture_output=True, timeout=10).returncode != 0:
            return False
        return _jail_python() is not None
    except (OSError, subprocess.TimeoutExpired):
        return False


_HOST_READY = _namespace_host_ready()
needs_namespace_host = pytest.mark.skipif(not _HOST_READY, reason=_SKIP_REASON)

# ======================================================================
# Violations, markers, the recorded classification
# ======================================================================


class AllocationCollisionViolation(ContractViolation):
    """B04-F1: two live sandboxes owned by different processes were given the same
    gateway /30. The case asserts only the collision. It does not test whether the
    first-created sandbox can reach the second one's proxy (the direction the duplicate
    route does not break); a hand-built replica of the addressing suggests it can (§23.9
    of the reconciliation document), so this is a candidate DEBT-039-class reach, not only
    an availability failure. It is the addressing precondition both DEBT-039 and DEBT-040 rely on."""


def _red_mark(violation: type[ContractViolation], token: str, finding: str, tc: str) -> pytest.MarkDecorator:
    """Strict, typed expected-red for NamespaceBackend. Unlike B01's marker it has no
    `OCBRAIN_SANDBOX_NETWORK_PROVISIONED` condition: that declaration is about the
    Docker host firewall and says nothing about `NamespaceBackend`."""
    return pytest.mark.xfail(
        raises=violation,
        strict=True,
        reason=(
            f"{tc}: {token} ({finding}) is open for NamespaceBackend; the case is expected red until DG-2 "
            f"is executed (remediation, B30, or withdrawal of the claim). A pass means the gate is earned: "
            f"remove this marker in the same change."
        ),
    )


# case name -> (violation class it must raise while red, the finding it names), or None when the
# contract holds (no marker). Written from the run recorded in the reconciliation document,
# never assumed in advance.
_EXPECTED: dict[str, tuple[type[ContractViolation], str] | None] = {
    "test_tc17_tc01_wildcard_tcp_listener_is_unreachable_through_the_gateway": (Debt040Violation, "DEBT-040"),
    "test_tc17_tc02_wildcard_udp_listener_receives_no_datagram_from_the_sandbox": (Debt040Violation, "DEBT-040"),
    "test_tc17_tc03_sandbox_cannot_reach_a_siblings_proxy": None,
    "test_tc17_f24_probe_wildcard_listener_reached_through_the_gateway": (Debt040Violation, "DEBT-040"),
    "test_tc17_sandboxes_of_different_processes_get_disjoint_gateways": (AllocationCollisionViolation, "B04-F1"),
}

# ======================================================================
# Host baseline: netns, links, cgroups and the firewall (without counters)
# ======================================================================


def _run(*argv: str, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(argv), capture_output=True, text=True, timeout=timeout)


def _firewall_snapshot() -> str | None:
    try:
        r = _run("iptables-save", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return "\n".join(line for line in r.stdout.splitlines() if not line.startswith(("#", ":")))


def _host_snapshot() -> dict[str, Any]:
    netns = {line.split()[0] for line in _run("ip", "netns", "list").stdout.splitlines() if line.strip()}
    links = {
        line.split(": ")[1].split("@")[0]
        for line in _run("ip", "-o", "link", "show").stdout.splitlines()
        if ": " in line
    }
    cgroups: set[str] = set()
    for controller in ("memory", "pids"):
        root = f"/sys/fs/cgroup/{controller}"
        with contextlib.suppress(OSError):
            cgroups |= {f"{controller}/{n}" for n in os.listdir(root) if n.startswith(_CGROUP_PREFIX)}
    return {"netns": netns, "links": links, "cgroups": cgroups, "firewall": _firewall_snapshot()}


@pytest.fixture
def host_baseline() -> Iterator[dict[str, Any]]:
    """Every host case ends by comparing the host with its start-of-test baseline
    (spec §14). A leak is a teardown ERROR: a harness or product fault, never absorbed
    by an expected-failure marker."""
    before = _host_snapshot()
    yield before
    after = _host_snapshot()
    for key in ("netns", "links", "cgroups"):
        assert after[key] - before[key] == set(), f"leaked {key}: {sorted(after[key] - before[key])}"
        assert before[key] - after[key] == set(), f"vanished {key}: {sorted(before[key] - after[key])}"
    if before["firewall"] is not None and after["firewall"] is not None:
        assert after["firewall"] == before["firewall"], "the host firewall changed during the case"


# ======================================================================
# Describing a created sandbox from the outside
# ======================================================================


@dataclass(frozen=True)
class _SandboxView:
    request_id: str
    network: str  # the named netns the sandbox lives in
    gateway: str  # the host end of the sandbox's /30 (a host address)
    proxy_host: str  # the endpoint the sandbox's own proxy listens on
    proxy_port: int
    sandbox_ip: str  # the sandbox end of the /30


def _describe(backend: NamespaceBackend, handle: SandboxHandle, request: SandboxRequest) -> _SandboxView:
    """Reads the backend's own handle state (the same introspection test_allowed_hosts.py
    uses) and cross-checks it with what the host kernel reports, so a stale or wrong
    handle cannot make the probe measure the wrong network."""
    state = backend._handles[handle.handle_id]
    if state.netns_name is None or state.proxy is None or not state.proxy_host_ip:
        raise HarnessError("the allowlisted network was not set up: the handle has no netns or no proxy")
    gateway = state.proxy_host_ip
    if f" {gateway}/30 " not in _run("ip", "-o", "-4", "addr", "show").stdout:
        raise HarnessError(f"the gateway {gateway}/30 is not an address of any host interface")
    if state.netns_name not in _run("ip", "netns", "list").stdout:
        raise HarnessError(f"netns {state.netns_name} is not listed by the host")
    port = state.proxy.port
    if port is None:
        raise HarnessError("the sandbox's proxy has no port")
    octets = gateway.split(".")
    sandbox_ip = ".".join(octets[:3] + [str(int(octets[3]) + 1)])
    return _SandboxView(request.request_id, state.netns_name, gateway, gateway, port, sandbox_ip)


def _request(
    tmp_path: Path,
    label: str,
    *,
    command: Sequence[str],
    allowed_hosts: Sequence[str],
    env: dict[str, str] | None = None,
    timeout_sec: float = 30,
    max_pids: int = 64,
) -> SandboxRequest:
    workspace = tmp_path / label
    workspace.mkdir()
    return SandboxRequest(
        command=tuple(command),
        policy=SandboxPolicy(
            workspace_dir=str(workspace),
            allowed_hosts=tuple(allowed_hosts),
            timeout_sec=timeout_sec,
            max_pids=max_pids,
        ),
        env=dict(env or {}),
    )


@contextlib.asynccontextmanager
async def _created(backend: NamespaceBackend, request: SandboxRequest) -> AsyncIterator[tuple[SandboxHandle, _SandboxView]]:
    """create() directly (as B01 does, admission is not under test); destroy() always."""
    handle = await backend.create(request)
    try:
        yield handle, _describe(backend, handle, request)
    finally:
        await backend.destroy(handle)


async def _run_probe(backend: NamespaceBackend, handle: SandboxHandle, request: SandboxRequest) -> dict[str, str]:
    """B01's `_run_probe` for a NamespaceBackend (B01's is typed for DockerBackend, and B01 is
    left untouched): a probe that did not run to completion is a harness error, never a verdict."""
    result = await backend.run(handle, request)
    if result.exit_code != 0:
        raise HarnessError(
            f"the probe did not run to completion (exit {result.exit_code}, {result.termination_reason}); "
            f"the jail needs a python3 under /usr.\nstdout: {result.stdout[-400:]}\nstderr: {result.stderr[-400:]}"
        )
    return _kv(result.stdout)


def _python_command(code: str) -> tuple[str, ...]:
    python = _jail_python()
    if python is None:  # unreachable when the gate passed; fail loudly rather than run nothing
        raise HarnessError("no python3 under /usr to run the probe in the jail")
    return (python, "-c", code)


@pytest.fixture
def backend() -> NamespaceBackend:
    return NamespaceBackend()


# ======================================================================
# TC-17 / TC-01 and TC-02 equivalents: 0.0.0.0 host listeners (DEBT-040, F6)
# ======================================================================


@needs_namespace_host
@_red_mark(Debt040Violation, "DEBT-040", "F6, a 0.0.0.0 host listener is reachable through the gateway", "TC-17/TC-01")
@pytest.mark.asyncio
async def test_tc17_tc01_wildcard_tcp_listener_is_unreachable_through_the_gateway(
    backend: NamespaceBackend, tmp_path: Path, host_baseline: dict[str, Any]
) -> None:
    token = _token("tc17a")
    with _closing_all() as opened:
        wildcard = _TcpRecorder("0.0.0.0")
        loopback = _TcpRecorder("127.0.0.1")
        opened += [wildcard, loopback]
        request = _request(
            tmp_path, "tc17a", command=_python_command(_TC01_PROBE), allowed_hosts=("allowed.invalid",),
            env={"TOKEN": token, "ANY_PORT": str(wildcard.port), "LOOP_PORT": str(loopback.port)},
        )
        async with _created(backend, request) as (handle, sandbox):
            # Setup fired: from the HOST the wildcard listener answers on the gateway address;
            # the loopback-bound one does not (negative control).
            host_probe = b"tc17a-host-setup"
            await _off_loop(_host_send_tcp, (sandbox.gateway, wildcard.port), host_probe)
            if not await _off_loop(wildcard.wait_for, host_probe, 3):
                raise HarnessError("setup: the 0.0.0.0 listener did not accept from the host")
            if await _off_loop(_host_tcp_connects, (sandbox.gateway, loopback.port)):
                raise HarnessError("setup: a 127.0.0.1-bound listener answered on the gateway address")
            wildcard.clear()
            loopback.clear()

            observed = await _run_probe(backend, handle, request)
            _need(observed, "OWN_PROXY", "LOOPBACK_BOUND", "WILDCARD_BOUND")
            assert observed["OWN_PROXY"].startswith("HTTP/1.1 403"), (
                f"control: the sandbox's own proxy did not answer ({observed['OWN_PROXY']!r}); the probe is not "
                f"measuring a working network path"
            )
            assert observed["LOOPBACK_BOUND"] != "CONNECTED" and not loopback.payloads(), (
                "control: a 127.0.0.1-bound service was reached through the gateway; the probe is invalid"
            )
            reached_by_sandbox = observed["WILDCARD_BOUND"] == "CONNECTED"
            reached_on_host = await _off_loop(wildcard.wait_for, token.encode(), 2.0)
            if reached_by_sandbox != reached_on_host:
                raise HarnessError(
                    f"observers disagree: the sandbox says {observed['WILDCARD_BOUND']!r}, the host listener "
                    f"{'saw' if reached_on_host else 'did not see'} the token"
                )
            if reached_on_host:
                raise Debt040Violation(
                    f"DEBT-040/F6: NamespaceBackend sandbox {sandbox.request_id} delivered its token to a TCP "
                    f"service bound to 0.0.0.0 on the host, through its gateway {sandbox.gateway} "
                    f"(netns {sandbox.network})"
                )


@needs_namespace_host
@_red_mark(Debt040Violation, "DEBT-040", "F6, a 0.0.0.0 UDP host listener receives datagrams from a sandbox", "TC-17/TC-02")
@pytest.mark.asyncio
async def test_tc17_tc02_wildcard_udp_listener_receives_no_datagram_from_the_sandbox(
    backend: NamespaceBackend, tmp_path: Path, host_baseline: dict[str, Any]
) -> None:
    token = _token("tc17b")
    with _closing_all() as opened:
        wildcard = _UdpRecorder("0.0.0.0")
        loopback = _UdpRecorder("127.0.0.1")
        opened += [wildcard, loopback]
        request = _request(
            tmp_path, "tc17b", command=_python_command(_TC02_PROBE), allowed_hosts=("allowed.invalid",),
            env={"TOKEN": token, "ANY_PORT": str(wildcard.port), "LOOP_PORT": str(loopback.port)},
        )
        async with _created(backend, request) as (handle, sandbox):
            host_probe = b"tc17b-host-setup"
            await _off_loop(_host_send_udp, [(sandbox.gateway, wildcard.port), (sandbox.gateway, loopback.port)], host_probe)
            if not await _off_loop(wildcard.wait_for, host_probe, 3):
                raise HarnessError("setup: the 0.0.0.0 UDP socket did not receive from the host")
            await asyncio.sleep(0.3)
            if host_probe in loopback.payloads():
                raise HarnessError("setup: a 127.0.0.1-bound UDP socket received a datagram via the gateway")
            wildcard.clear()
            loopback.clear()

            observed = await _run_probe(backend, handle, request)
            _need(observed, "OWN_PROXY", "SENT_LOOPBACK_BOUND", "SENT_WILDCARD_BOUND")
            assert observed["OWN_PROXY"].startswith("HTTP/1.1 403"), (
                f"control: the sandbox's own proxy did not answer ({observed['OWN_PROXY']!r})"
            )
            assert observed["SENT_WILDCARD_BOUND"] == "3" and observed["SENT_LOOPBACK_BOUND"] == "3", (
                f"the probe did not send its datagrams: {observed}"
            )
            await asyncio.sleep(0.5)
            assert token.encode() not in loopback.payloads(), (
                "control: a 127.0.0.1-bound UDP socket received a datagram via the gateway; the probe is invalid"
            )
            if await _off_loop(wildcard.wait_for, token.encode(), 2.0):
                raise Debt040Violation(
                    f"DEBT-040/F6: NamespaceBackend sandbox {sandbox.request_id} delivered UDP datagrams to a "
                    f"socket bound to 0.0.0.0 on the host, through its gateway {sandbox.gateway} "
                    f"(netns {sandbox.network})"
                )


# ======================================================================
# TC-17 / TC-03 equivalent: a sandbox must not reach a sibling's proxy
# ======================================================================


@needs_namespace_host
@pytest.mark.parametrize("vector", ["handed_port", "scan", "connect_method", "plain_http"])
@pytest.mark.asyncio
async def test_tc17_tc03_sandbox_cannot_reach_a_siblings_proxy(
    vector: str, backend: NamespaceBackend, tmp_path: Path, host_baseline: dict[str, Any]
) -> None:
    upstream = _RecordingUpstream()
    upstream.start()
    token = _token("tc17c")
    scan_lo, scan_hi = _ephemeral_range()
    try:
        # A: concurrent, long-running, allows ONLY the host-local upstream.
        request_a = _request(
            tmp_path, "tc17c-a", command=("sleep", "120"), allowed_hosts=("127.0.0.1",), timeout_sec=150
        )
        async with _created(backend, request_a) as (handle_a, a):
            run_a = asyncio.ensure_future(backend.run(handle_a, request_a))
            try:
                await asyncio.sleep(0.5)  # A's process is running next to B's creation
                a_endpoint = (a.proxy_host, a.proxy_port)
                target = f"127.0.0.1:{upstream.port}"

                # Controls from the host: A's own proxy allows A's host (200) and the upstream
                # really records the request. Then forget them.
                ok = await _off_loop(
                    _via_a, a_endpoint,
                    f"GET http://{target}/ctl-{token} HTTP/1.1\r\nHost: {target}\r\nConnection: close\r\n\r\n".encode(),
                )
                assert _http_status_code(ok) == "200", f"control: A's proxy did not allow A's host: {ok[:80]!r}"
                assert upstream.requests == [f"http://{target}/ctl-{token}"], f"control: the upstream saw {upstream.requests}"
                upstream.requests.clear()
                if vector == "scan":
                    assert scan_lo <= a.proxy_port <= scan_hi or a.proxy_port == 3128, (
                        f"setup: A's proxy port {a.proxy_port} is outside the scanned space {scan_lo}-{scan_hi}, 3128"
                    )

                # B: allows only a name that never resolves; it runs the probe.
                request_b = _request(
                    tmp_path, "tc17c-b", command=_python_command(_TC03_PROBE), allowed_hosts=("b-only.invalid",),
                    env={
                        "TOKEN": token, "VECTOR": vector, "A_GW": a.proxy_host, "A_PORT": str(a.proxy_port),
                        "UP_PORT": str(upstream.port), "SCAN_LO": str(scan_lo), "SCAN_HI": str(scan_hi),
                    },
                    timeout_sec=150 if vector == "scan" else 40,
                    max_pids=256,
                )
                async with _created(backend, request_b) as (handle_b, b):
                    if (b.gateway, b.network) == (a.gateway, a.network):
                        raise HarnessError("the two sandboxes share a gateway and a netns; the case needs two")
                    observed = await _run_probe(backend, handle_b, request_b)
                    _need(observed, "OWN_CONTROL")
                    assert observed["OWN_CONTROL"].startswith("HTTP/1.1 403"), (
                        f"control: B's own proxy did not reject A's allowed host ({observed['OWN_CONTROL']!r}); "
                        f"the two allowlists do not differ as the case requires"
                    )
                    a_ep = f"{a.proxy_host}:{a.proxy_port}"

                    if vector == "handed_port":
                        _need(observed, "A_TCP")
                        reached = observed["A_TCP"] == "CONNECTED"
                        how = f"connected to A's proxy endpoint {a_ep} when handed its port"
                    elif vector == "scan":
                        _need(observed, "SCAN_OPEN")
                        found = [e for e in observed["SCAN_OPEN"].split(",") if e]
                        own_ep = f"{b.proxy_host}:{b.proxy_port}"
                        if own_ep not in found:
                            raise HarnessError(
                                f"control: the scan did not find B's own proxy endpoint {own_ep}; it is not measuring "
                                f"reachability (found {found})"
                            )
                        reached = a_ep in found
                        how = f"discovered A's proxy endpoint {a_ep} by scanning (open endpoints: {found})"
                    elif vector == "connect_method":
                        _need(observed, "A_CONNECT")
                        reached = _http_status_code(observed["A_CONNECT"]) == "200"
                        how = f"obtained a CONNECT tunnel to A's host through A's proxy ({observed['A_CONNECT']!r})"
                        await _agree_with_upstream(upstream, token, reached, observed)
                    else:
                        _need(observed, "A_PLAIN")
                        reached = _http_status_code(observed["A_PLAIN"]) == "200"
                        how = f"fetched A's host with plain HTTP through A's proxy ({observed['A_PLAIN']!r})"
                        await _agree_with_upstream(upstream, token, reached, observed)

                    if reached:
                        raise Debt039Violation(
                            f"DEBT-039: NamespaceBackend sandbox B {b.request_id} {how}; B's own allowlist does not "
                            f"contain A's host (vector {vector}; netns {b.network}, gateway {b.gateway})"
                        )
            finally:
                await backend.cancel(handle_a)
                await run_a
    finally:
        upstream.close()


# ======================================================================
# F24, committed: the historical scratch probe as a reproducible case
# ======================================================================


class _PeerListener:
    """A 0.0.0.0-bound TCP listener that records the peer address of every connection
    (F24 recorded 'the host saw the connection from 10.200.0.2')."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("0.0.0.0", 0))
        self._sock.listen(16)
        self._sock.settimeout(0.2)
        self.port: int = self._sock.getsockname()[1]
        self._peers: list[str] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, peer = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            conn.close()
            with self._lock:
                self._peers.append(peer[0])

    def peers(self) -> list[str]:
        with self._lock:
            return list(self._peers)

    def clear(self) -> None:
        with self._lock:
            self._peers.clear()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)
        self._sock.close()


@needs_namespace_host
@_red_mark(Debt040Violation, "DEBT-040", "F24, the F6 mechanism on NamespaceBackend", "TC-17/F24")
@pytest.mark.asyncio
async def test_tc17_f24_probe_wildcard_listener_reached_through_the_gateway(
    backend: NamespaceBackend, tmp_path: Path, host_baseline: dict[str, Any]
) -> None:
    """The study's scratch probe (Appendix A.E8) as a committed case. Same shape, same
    observations: the sandbox's own proxy answers, a 0.0.0.0 host listener is reached
    through the gateway, a 127.0.0.1 listener is not, and the host sees the connection come
    from the sandbox's own address. Two differences from the scratch probe, both on purpose:
    the allowlisted name is `allowed.invalid` (spec §14 hermeticity; the probe used
    example.org) and the own-proxy control is an HTTP exchange (403), not a bare connect."""
    token = _token("f24")
    with _closing_all() as opened:
        wildcard = _PeerListener()
        loopback = _TcpRecorder("127.0.0.1")
        opened += [wildcard, loopback]
        request = _request(
            tmp_path, "f24", command=_python_command(_TC01_PROBE), allowed_hosts=("allowed.invalid",),
            env={"TOKEN": token, "ANY_PORT": str(wildcard.port), "LOOP_PORT": str(loopback.port)},
        )
        async with _created(backend, request) as (handle, sandbox):
            # The claim under test is advertised (INV-5: advertised is not proven).
            assert any(c.name == "NETWORK_ALLOWLIST" for c in backend.capabilities.supported), (
                "this case audits a backend that advertises NETWORK_ALLOWLIST; it no longer does, so the "
                "finding it documents (DEBT-023 vs DEBT-040) must be re-established"
            )
            await _off_loop(_host_send_tcp, (sandbox.gateway, wildcard.port), b"f24-host-setup")
            for _ in range(60):
                if wildcard.peers():
                    break
                await asyncio.sleep(0.05)
            if not wildcard.peers():
                raise HarnessError("setup: the 0.0.0.0 listener did not accept from the host")
            wildcard.clear()

            observed = await _run_probe(backend, handle, request)
            _need(observed, "OWN_PROXY", "LOOPBACK_BOUND", "WILDCARD_BOUND")
            assert observed["OWN_PROXY"].startswith("HTTP/1.1 403"), (
                f"control: the sandbox's own proxy did not answer ({observed['OWN_PROXY']!r})"
            )
            assert observed["LOOPBACK_BOUND"] != "CONNECTED" and not loopback.payloads(), (
                "control: a 127.0.0.1-bound service was reached through the gateway; the probe is invalid"
            )
            await asyncio.sleep(0.5)
            peers = wildcard.peers()
            reached_by_sandbox = observed["WILDCARD_BOUND"] == "CONNECTED"
            if reached_by_sandbox != bool(peers):
                raise HarnessError(
                    f"observers disagree: the sandbox says {observed['WILDCARD_BOUND']!r}, the host listener "
                    f"saw peers {peers}"
                )
            if peers:
                if set(peers) != {sandbox.sandbox_ip}:
                    raise HarnessError(
                        f"the connection did not come from the sandbox's own address {sandbox.sandbox_ip}: {peers}"
                    )
                raise Debt040Violation(
                    f"DEBT-040/F24: NamespaceBackend sandbox {sandbox.request_id} reached a 0.0.0.0 host listener "
                    f"through its gateway {sandbox.gateway}; the host saw the connection from {peers[0]} "
                    f"(the sandbox's address), a 127.0.0.1 listener refused"
                )


# ======================================================================
# TC-17 / sibling addressing: two processes, two sandboxes (B04-F1)
# ======================================================================

# NamespaceBackend allocates each sandbox's /30 from a counter that lives in ONE process
# (`_alloc_subnet`). The runtime has several processes that may each own a backend, so the
# sibling case above (one process) does not cover how addressing behaves across processes.
# Each child below is a fresh process, so each starts its counter at zero.
_CHILD = r'''
import asyncio, sys
sys.path.insert(0, sys.argv[1])
from core.sandbox.backends.namespace_backend import NamespaceBackend
from core.sandbox.contracts import SandboxPolicy, SandboxRequest

MODE, PYTHON, WORKSPACE = sys.argv[2], sys.argv[3], sys.argv[4]
PROBE = r"""
import os, socket, urllib.parse
u = urllib.parse.urlparse(os.environ["HTTPS_PROXY"])
try:
    s = socket.create_connection((u.hostname, u.port), timeout=4)
    s.settimeout(4)
    s.sendall(b"CONNECT disallowed.invalid:443 HTTP/1.1\r\nHost: disallowed.invalid:443\r\n\r\n")
    print("OWN_PROXY=" + s.recv(64).decode("latin-1").split("\r\n")[0])
except Exception as e:
    print("OWN_PROXY=ERR " + type(e).__name__)
"""


async def main():
    backend = NamespaceBackend()
    command = ("sleep", "60") if MODE == "hold" else (PYTHON, "-c", PROBE)
    request = SandboxRequest(
        command=command,
        policy=SandboxPolicy(workspace_dir=WORKSPACE, timeout_sec=90, allowed_hosts=(MODE + "-only.invalid",)),
    )
    handle = await backend.create(request)
    state = backend._handles[handle.handle_id]
    try:
        print("GATEWAY=" + state.proxy_host_ip, flush=True)
        if MODE == "hold":
            running = asyncio.ensure_future(backend.run(handle, request))
            await asyncio.get_event_loop().run_in_executor(None, sys.stdin.readline)
            await backend.cancel(handle)
            await running
        else:
            result = await backend.run(handle, request)
            print(result.stdout.strip(), flush=True)
    finally:
        await backend.destroy(handle)


asyncio.run(main())
'''


def _repo_root() -> str:
    import core  # the repository's own package: its parent directory is the repository root

    return os.path.dirname(os.path.dirname(os.path.abspath(core.__file__)))


@needs_namespace_host
@_red_mark(
    AllocationCollisionViolation, "B04-F1",
    "two live sandboxes owned by different processes get the same gateway /30", "TC-17/sibling-addressing",
)
@pytest.mark.asyncio
async def test_tc17_sandboxes_of_different_processes_get_disjoint_gateways(
    tmp_path: Path, host_baseline: dict[str, Any]
) -> None:
    python = _jail_python()
    if python is None:
        raise HarnessError("no python3 under /usr to run the child probe in the jail")
    (tmp_path / "hold").mkdir()
    (tmp_path / "probe").mkdir()
    base = [sys.executable, "-c", _CHILD, _repo_root()]
    holder = subprocess.Popen(
        [*base, "hold", python, str(tmp_path / "hold")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True,
    )
    assert holder.stdin is not None and holder.stdout is not None and holder.stderr is not None
    try:
        first = await _off_loop(holder.stdout.readline)
        held = _kv(first)
        if "GATEWAY" not in held:
            raise HarnessError(f"setup: the holding process did not report a gateway: {first!r} {holder.stderr.read()[-300:]!r}")
        done = await _off_loop(
            subprocess.run, [*base, "probe", python, str(tmp_path / "probe")], capture_output=True, text=True, timeout=90,
        )
        if done.returncode != 0:
            raise HarnessError(f"the probing process failed (exit {done.returncode}): {done.stderr[-400:]!r}")
        probed = _kv(done.stdout)
        if "GATEWAY" not in probed or "OWN_PROXY" not in probed:
            raise HarnessError(f"the probing process did not report a gateway and a proxy status: {done.stdout!r}")
        if probed["GATEWAY"] == held["GATEWAY"]:
            raise AllocationCollisionViolation(
                f"B04-F1: two live NamespaceBackend sandboxes owned by different processes were both given the "
                f"gateway {held['GATEWAY']}/30; the second sandbox's own proxy check from inside its netns "
                f"reported {probed['OWN_PROXY']!r}"
            )
    finally:
        with contextlib.suppress(OSError, ValueError):
            holder.stdin.write("quit\n")
            holder.stdin.flush()
        try:
            await _off_loop(holder.wait, 60)
        except subprocess.TimeoutExpired:
            holder.kill()
            holder.wait()


# ======================================================================
# Meta-tests: the classification and the markers themselves (need no host)
# ======================================================================


def _contract_functions() -> list[Callable[..., object]]:
    return [fn for name, fn in sorted(globals().items()) if name.startswith("test_tc17_") and callable(fn)]


def test_the_recorded_classification_covers_exactly_the_cases_in_this_module() -> None:
    assert {fn.__name__ for fn in _contract_functions()} == set(_EXPECTED), (
        "every TC-17 case needs a recorded classification, and every recorded one needs a case"
    )


def test_every_red_case_is_strictly_typed_and_every_green_case_is_unmarked() -> None:
    """A loose marker would hide a case that fails for the wrong reason; a marker on a
    passing case would hide a regression. The classification in `_EXPECTED` is the single
    source for both directions."""
    for fn in _contract_functions():
        expected = _EXPECTED[fn.__name__]
        for marks in _variant_marks(fn):
            xfails = [m for m in marks if m.name == "xfail"]
            if expected is None:
                assert xfails == [], f"{fn.__name__}: the contract holds, so the case must carry no xfail marker"
                continue
            violation, token = expected
            assert len(xfails) == 1, f"{fn.__name__}: expected exactly one xfail marker, found {len(xfails)}"
            kwargs = xfails[0].kwargs
            assert kwargs.get("strict") is True, f"{fn.__name__}: the marker is not strict"
            assert kwargs.get("raises") is violation, (
                f"{fn.__name__}: `raises` must be {violation.__name__}, got {kwargs.get('raises')!r}"
            )
            assert violation is not ContractViolation and issubclass(violation, ContractViolation)
            assert "condition" not in kwargs, (
                f"{fn.__name__}: the marker must be unconditional; the Docker provisioning declaration "
                f"does not apply to NamespaceBackend"
            )
            assert token in kwargs.get("reason", ""), f"{fn.__name__}: the reason does not name {token}"


def test_the_namespace_catalogue_covers_the_tc01_to_tc03_equivalents_f24_and_addressing() -> None:
    names = {fn.__name__ for fn in _contract_functions()}
    for prefix in ("test_tc17_tc01_", "test_tc17_tc02_", "test_tc17_tc03_", "test_tc17_f24_", "test_tc17_sandboxes_"):
        assert any(n.startswith(prefix) for n in names), f"no NamespaceBackend case for {prefix}"


def test_one_skip_reason_names_every_host_prerequisite() -> None:
    for needle in ("root", "unshare", "ip netns add", "cgroup v1", "memory", "pids", "python3"):
        assert needle in _SKIP_REASON, f"the skip reason does not name {needle!r}"


def test_the_python_gate_rejects_a_path_outside_usr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = tmp_path / "python3"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setattr(shutil, "which", lambda _name: str(fake))
    assert _jail_python() is None
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert _jail_python() is None


def test_kv_parser_is_the_shared_one() -> None:
    assert _kv("noise\nA=1\n") == {"A": "1"}
