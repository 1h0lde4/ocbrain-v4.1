"""core/sandbox/backends/docker_backend.py — Docker-daemon sandbox backend
(Sandbox Fabric, DEBT-021).

Architecture references:
    docs/architecture/sandbox-fabric-dockerbackend-implementation-prompt.md
        (`d53b164` — committed, frozen, not edited by this work)
    sandbox-fabric-dockerbackend-implementation-prompt-addendum.md
        (frozen — 9 verified gaps (A1-A9), 4 carried-forward rules
        (B1-B4), 3 gate extensions (C1-C3), 12 implementation
        requirements (D1-D12); not yet committed to this repo as of
        this session — see reconciliation §10)
    sandbox-fabric-dockerbackend-implementation-checklist.md
        (frozen — per-item file/symbol/invariant/test/forbidden-shortcut
        mapping of the addendum; not yet committed to this repo either)

STATUS — history, then current state. This file was first written
(2026-09-21) with no Docker daemon reachable at all — every method
existed only to satisfy the interface, `capabilities` was `frozenset()`,
and "implemented" explicitly did not mean "verified" anywhere in it. A
later session in the same kind of environment installed `docker.io`
(Ubuntu's own package; Docker's own repo isn't reachable either) and
got a real daemon running, which changed what was possible: reconciliation
§§11-16 record, in order, real Phase 0 host inventory, A3/D-lifecycle
verification against a live daemon, the A9 seccomp-bypass finding (real,
reproducible, NOT mitigated — see `_lsm_active()` below), C2's full
network-isolation implementation and bypass testing, D11's concurrency
races, and finally the three remaining capability-evidence gaps
(NO_NEW_PRIVS/CGROUP_PIDS/FILESYSTEM_JAIL) closed with real adversarial
tests against the running container. `_CAPS` below reflects that, as
amended by reconciliation §17 and §21 — eight of the twelve
`SandboxCapability` values, each with its own runtime evidence, not a
Docker configuration knob assumed to imply one. `NETWORK_ALLOWLIST`,
claimed as of §16, was WITHDRAWN in §17: a concurrent A/B test showed one
sandbox can obtain egress through another sandbox's proxy on the shared
gateway, so per-sandbox egress enforcement is not demonstrated, and it
stays withdrawn. `NET_NAMESPACE` was withdrawn too (§17.8) because it had
no direct test of its own; B02 re-earned it ALONE (§21, TC-16). It means
exactly one thing: each sandbox runs in a network namespace of its own,
different from the host's and from every other sandbox running at the
same time. It is NOT evidence that a sandbox is network-isolated from the
host or from other sandboxes (DEBT-039/DEBT-040 are open and the B01
contract suite is deliberately red for them). Read `_CAPS`'s own comment
before trusting any individual claim; read reconciliation §16, §17 and
§21 for the full evidence trail.

One consequence worth stating plainly, since it's a real behavior
change and not just a documentation update: `AdmissionGate.
check_admission()` requires `FILESYSTEM_JAIL`/`CGROUP_MEMORY`/
`CGROUP_PIDS` unconditionally, so a realistic non-networked
`SandboxRequest` is admitted through the normal admission-gated path.
A request that sets `allowed_hosts` additionally requires
`NET_NAMESPACE` and `NETWORK_ALLOWLIST`; `NETWORK_ALLOWLIST` stays
withdrawn (§17), so such a request is still REJECTED at admission (now on
the NETWORK_ALLOWLIST check, since `NET_NAMESPACE` is claimed again, §21).
Both directions of that boundary are tested, not just asserted here.

Still genuinely open, not silently treated as closed: A1/A2/A6's
runtime halves are covered, but A9 (the socketcall(2)/AF_VSOCK seccomp
bypass) was investigated and NOT mitigated — this host has no AppArmor
or SELinux, and the seccomp-only mitigation this session tried does
not work (see `_lsm_active()`'s own docstring for the full account).
`SECCOMP` is deliberately absent from `_CAPS` for exactly that reason.
C2 is a FAIL, not a pass (§17): one sandbox can reach another's proxy,
and the host's own services, through the shared gateway (DEBT-039,
DEBT-040); the B01 contract suite is red for exactly that, and
`NETWORK_ALLOWLIST` stays withdrawn until a redesign passes it. C3's
32-bit-compat regression question (moot without an attempted fix) also
remains unaddressed. `USER_NAMESPACE` is absent because this daemon has no
userns-remap configured — claiming it would misrepresent the host, not
just this code.

B11 (workstream `sandbox-network-isolation`, reconciliation section 25):
a sandbox with `allowed_hosts` now gets a Docker network of its own (spec
section 4.1) instead of the one shared network, which is retired and never
touched. The create/destroy paths acquire and release, in the order of spec
section 10: IPv6 guard, capacity slot, the network (claimed by slot name, so
the daemon arbitrates across processes), the proxy on that network's gateway,
the container; and the reverse, with a slot released only after its network's
removal is confirmed. Every container carries an owner label and every
networked backend instance holds an owner lease, so `reap_orphans()` can
remove what a provably dead controller left and nothing else. B12 adds the
fixed proxy port and the fail-closed canary (rule installation stays outside
this process). NOT here: the gate evidence (B13) and any capability claim (B21): `NETWORK_ALLOWLIST` stays withdrawn and per-sandbox
egress enforcement is still not demonstrated.

Scope discipline (addendum B4 / base prompt Definition of Done): this
file, its own small private helpers, tests/core/sandbox/
test_docker_backend.py, and additive-only SandboxCapability entries in
contracts.py (none added — every value `_CAPS` claims below already
existed) are the whole authorized surface. SandboxBackend,
NamespaceBackend, _ns_init.py, _seccomp.py, and _net_proxy.py are read
from (imported, in _net_proxy's case — addendum B3) but never modified.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import shutil
import socket
import tempfile
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import NoReturn

from core.sandbox.backend import SandboxBackend
from core.sandbox.backends._net_proxy import AllowlistProxy
from core.sandbox.backends._sandbox_network import (
    CANARY_NAME_PREFIX,
    LABEL_HANDLE,
    LABEL_OWNER,
    LABEL_PROBE,
    LABEL_SANDBOX,
    LABEL_SANDBOX_VALUE,
    MAX_CONCURRENT_SANDBOX_NETWORKS,
    PROBE_NAME_PREFIX,
    SANDBOX_CANARY_IMAGE,
    SANDBOX_PROXY_PORT,
    BridgeIpv6Facts,
    Ipv6Sources,
    NetworkSlot,
    NetworkSlotLimiter,
    OwnerLease,
    SandboxIPv6RefusedError,
    SandboxNetworkCapacityError,
    SandboxNetworkGuardError,
    SandboxNetworkTopologyError,
    bridge_ipv6_problem,
    bridge_name_for_handle,
    canary_command,
    canary_problem,
    default_state_dir,
    effective_limit,
    emit_network_event,
    enforce_ipv6_guard,
    lease_dir_for_daemon,
    list_lease_owner_ids,
    network_labels,
    proc_ipv6_sources,
    read_bridge_ipv6_facts,
    slot_network_name,
    try_take_dead_lease,
    validate_network_topology,
)
from core.sandbox.contracts import (
    ArtifactManifest,
    RuntimeCapabilities,
    SandboxCapability,
    SandboxHandle,
    SandboxRequest,
    SandboxResult,
    SandboxState,
    TerminationReason,
)

# Addendum B2: each value here requires its own passing gate,
# individually — not Docker configuration knobs, demonstrated security
# properties. As of reconciliation §21 (B02), eight of the twelve
# SandboxCapability values have real runtime evidence (see §12, §16,
# §17 and §21 for the full account; this comment is the short form):
#   MOUNT_NAMESPACE, PID_NAMESPACE, UTS_NAMESPACE  -- §12 (A2): a host
#       mount made after the container starts is invisible inside it;
#       a real host PID can't be signaled or seen; the container's
#       hostname is independent and can't be changed from inside.
#   CGROUP_MEMORY -- §12 (C1): a real OOM kill is distinguishable from
#       an ordinary SIGKILL via State.OOMKilled, not inferred from the
#       exit code.
#   NO_NEW_PRIVS -- §16: /proc/self/status on the running container
#       itself (the base prompt's actual Phase 2 method), not just the
#       create request's HostConfig.
#   CGROUP_PIDS -- §16: a bounded process-creation burst reaches the
#       configured ceiling, further creation fails, the container
#       stays exec-able while still under pressure, destroy() is
#       clean, no host-side process leak.
#   FILESYSTEM_JAIL -- §16: the actual attack surface, not just
#       ReadonlyRootfs=true — workspace write succeeds; root
#       filesystem write, an unrelated path, a `..` traversal, and a
#       symlink pointing out of the workspace are all denied
#       (EROFS); the workspace remains writable afterward.
#   NET_NAMESPACE -- §21 (B02, TC-16), re-earned alone after the §17.8
#       withdrawal: each sandbox's network-namespace identity differs
#       from the host's, and concurrently running sandboxes (with and
#       without allowed_hosts) have pairwise-distinct identities, read by
#       two independent observers with a --network host control. This is
#       NAMESPACE SEPARATION ONLY. It is NOT isolation evidence: sandboxes
#       with allowed_hosts still share one bridge network and the host's
#       gateway (DEBT-039, DEBT-040), and nothing here means a sandbox
#       cannot reach the host or another sandbox. It does not make
#       NETWORK_ALLOWLIST or C2 true; do not cite it for either.
#       (B11 has since given each networked sandbox a network of its own,
#       and that is a topology change, not enforcement evidence: no claim
#       here changes until B13/B21 earn it.)
#
# Deliberately NOT claimed:
#   NETWORK_ALLOWLIST -- WITHDRAWN (it was claimed as of §16). §17:
#       with two concurrent sandboxes holding different allowlists,
#       sandbox B obtained a tunnel to a host only A's allowlist
#       permits, by connecting to A's proxy on the shared gateway.
#       Per-sandbox egress enforcement is not demonstrated. Re-earn it
#       only with a concurrent A/B regression test that passes.
#   USER_NAMESPACE -- no userns-remap configured on this daemon (§11);
#       claiming it would misrepresent the host, not just this code.
#   SECCOMP -- claiming it would imply protection against the
#       specific CVE-2026-31431 bypass this session found and did NOT
#       close (§13); B1's own rule is exactly that SECCOMP must never
#       be claimed to imply that.
#   NETWORK_DENY_DEFAULT -- admission.py never actually consults it
#       (checked directly before adding anything here), and the
#       addendum's own D12 test for a new claim is a demonstrated
#       cross-backend need, not "Docker can also do this."
_CAPS = RuntimeCapabilities(
    backend_name="docker",
    supported=frozenset(
        {
            SandboxCapability.MOUNT_NAMESPACE,
            SandboxCapability.PID_NAMESPACE,
            SandboxCapability.UTS_NAMESPACE,
            SandboxCapability.CGROUP_MEMORY,
            SandboxCapability.NO_NEW_PRIVS,
            SandboxCapability.CGROUP_PIDS,
            SandboxCapability.FILESYSTEM_JAIL,
            SandboxCapability.NET_NAMESPACE,
        }
    ),
)


def _check_a1_paired_capability_invariant(caps: RuntimeCapabilities) -> None:
    """Addendum A1. admission.py's check_admission() runs two independent
    fail-closed checks for a request with allowed_hosts set: NET_NAMESPACE
    must be supported ("backend cannot isolate network at all") *and*
    NETWORK_ALLOWLIST must be supported ("only supports deny-all network
    policy") — checked separately, so claiming one without the other
    leaves allowed_hosts functionally broken even though both this
    module's own tests and Phase 5's own suite might otherwise pass.

    Enforced here at import time, not only in a test that could bit-rot:
    if a future change ever adds NETWORK_ALLOWLIST to _CAPS without
    NET_NAMESPACE alongside it, importing this module raises immediately
    rather than shipping a backend that silently can't do what it claims.
    """
    if SandboxCapability.NETWORK_ALLOWLIST in caps.supported:
        if SandboxCapability.NET_NAMESPACE not in caps.supported:
            raise AssertionError(
                "addendum A1: NETWORK_ALLOWLIST claimed without NET_NAMESPACE — "
                "admission.py's check_admission() would reject every "
                "allowed_hosts request regardless of what NETWORK_ALLOWLIST "
                "itself does; add NET_NAMESPACE to _CAPS alongside it"
            )


_check_a1_paired_capability_invariant(_CAPS)

# Addendum A3: image reference is backend-private configuration, never a
# field on SandboxRequest. Environment variable, not a hardcoded default —
# there is no globally-correct default image for arbitrary sandboxed
# workloads, and guessing one would be exactly the kind of silent
# assumption PI LAW 4 (Determinism Over Magic) rules out.
_IMAGE_REF_ENV_VAR = "OCBRAIN_SANDBOX_DOCKER_IMAGE"

# B11: the label that names the controller instance that made a container.
_CONTAINER_OWNER_LABEL = "ocbrain.owner"

# The container-visible mountpoint for SandboxPolicy.workspace_dir.
_WORKSPACE_MOUNT = "/workspace"


class DockerBackendError(RuntimeError):
    """Raised for any docker_backend.py failure. Deliberately not a new
    exception hierarchy mirrored anywhere else — callers already handle
    SandboxResult's own TerminationReason.ERROR for run()-time failures;
    this is only raised for create()/inspect()-time failures that have no
    SandboxResult to carry them, matching where NamespaceBackend lets
    exceptions propagate rather than swallowing them (PI's "no silent
    exception swallowing")."""


class DockerBackendCapacityError(DockerBackendError):
    """No sandbox network can be had: the effective limit is reached, every
    slot is held by a live owner, or the daemon's address pools are
    exhausted (INV-7, spec section 8). Raised before any resource of the
    refused sandbox exists. Retrying later may succeed."""


class DockerBackendIPv6RefusedError(DockerBackendError):
    """A networked sandbox was refused on IPv6 grounds (INV-8, spec
    section 9): the host reading is not "off", or the created bridge's own
    IPv6 state is not. Retrying will not help until the host changes."""


# --------------------------------------------------------------------
# Pure functions — no Docker daemon required. Real, run-now tests live
# in tests/core/sandbox/test_docker_backend.py.
# --------------------------------------------------------------------


class DockerBackendEnforcementError(DockerBackendError):
    """A networked sandbox was refused because enforcement could not be shown
    (INV-3, spec section 7): the canary image is not provisioned, or the canary
    did not report "enforced". Retrying will not help until the host is
    provisioned."""


def _build_container_env(
    request_env: dict[str, str],
    *,
    base_env: dict[str, str] | None = None,
    proxy_url: str | None = None,
) -> dict[str, str]:
    """Addendum A4.

    Deliberately NOT `dict(os.environ); env.update(request.env)` —
    NamespaceBackend's own precedent (confirmed by reading it directly),
    carried here only as a documented, deliberate NON-choice: a
    container is a different trust boundary than a namespace on the
    same host, so full host-process-environment inheritance is not
    something to copy silently. Starts from an explicit minimal base
    (a bare PATH, if the caller doesn't override it), layers
    `request_env` on top, then — only when `proxy_url` is given (i.e.
    only in allowlist mode) — forces every case-variant of the HTTP(S)
    proxy variables to `proxy_url` AFTER `request_env` has already been
    applied. That ordering is the entire point: a request cannot smuggle
    its own HTTP_PROXY value past this and redirect egress around the
    enforced proxy (checklist A4's actual test).
    """
    env: dict[str, str] = (
        dict(base_env)
        if base_env is not None
        else {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"}
    )
    env.update(request_env)
    if proxy_url is not None:
        for key in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
            env[key] = proxy_url
    return env


def _build_create_args(
    *,
    container_name: str,
    request_id: str,
    image_digest: str,
    command: tuple[str, ...],
    env: dict[str, str],
    workspace_dir: str,
    read_only_paths: tuple[str, ...],
    memory_limit_mb: int,
    max_pids: int,
    network_mode: str = "none",
    owner_id: str | None = None,
) -> list[str]:
    """`docker create` argv. Addendum A6 / D2 / D3 / D4 — and A5's
    decision is structural here, not a comment: `SandboxPolicy.
    allowed_imports` is not a parameter of this function at all, so it
    is physically impossible for it to influence the generated args
    (checklist A5's chosen option: preserve NamespaceBackend's existing
    non-enforcement, unchanged, rather than inventing Docker-only
    filtering that would just look like enforcement).

    A6 — never present, on principle, not by omission: `--privileged`,
    `--pid=host`, `--ipc=host`, `--uts=host`, `--network=host`,
    `--cap-add`, `--device`, any Docker/container-runtime socket mount.
    `network_mode` defaults to `"none"` — the caller must explicitly ask
    for anything else; `create()` only does so when `allowed_hosts` is
    set, and then names the sandbox's own network (B11).
    D3 — image root filesystem stays read-only (`--read-only`); the
    workspace bind mount is the one explicit writable path.
    D2 — each `read_only_paths` entry becomes its own `:ro` bind at the
    same in-container path.
    D4 — `container_name` (backend-private, derived from a uuid4 by the
    caller) becomes both the Docker container name and an
    `ocbrain.sandbox=true` label, and the request's `request_id` becomes
    an `ocbrain.request_id` label, so an abandoned container is
    enumerable for cleanup by backend or by request without
    SandboxHandle needing a new field (D12).

    Construction-time only: this proves the ARGUMENT LIST never asks for
    any of the above. It does not prove Docker's daemon actually honors
    every one of them at runtime; that is asserted from `docker inspect`
    on a live container by test_a6_runtime_inspect_shows_no_privilege_or_
    host_sharing (reconciliation §18).
    """
    args = [
        "docker",
        "create",
        "--name",
        container_name,
        "--label",
        "ocbrain.sandbox=true",
        "--label",
        f"ocbrain.container_name={container_name}",
        "--label",
        f"ocbrain.request_id={request_id}",
    ]
    if owner_id is not None:
        # B11 (decision record DR-6): which controller instance made this
        # container, so a reaper can tell a dead owner's containers from a
        # live peer's. Without it a container is never reaped.
        args += ["--label", f"{_CONTAINER_OWNER_LABEL}={owner_id}"]
    args += [
        "--read-only",
        "--network",
        network_mode,
        "--memory",
        f"{memory_limit_mb}m",
        "--pids-limit",
        str(max_pids),
        "--security-opt",
        "no-new-privileges",
        "-v",
        f"{workspace_dir}:{_WORKSPACE_MOUNT}:rw",
        "-w",
        _WORKSPACE_MOUNT,
    ]
    for path in read_only_paths:
        args += ["-v", f"{path}:{path}:ro"]
    for key, value in env.items():
        args += ["-e", f"{key}={value}"]
    args.append(image_digest)
    args.extend(command)
    return args


def _sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _lsm_active() -> bool:
    """Addendum A9/C3 — host precondition, not a mitigation this file can
    implement itself.

    Direct `socket(AF_VSOCK, ...)` is blocked by Docker's own default
    seccomp profile. It is NOT the only way to ask the kernel for that
    socket: the legacy 32-bit `socketcall(2)` compat entry point
    (reachable from a 64-bit container via `int $0x80`) can still
    create one. This was reproduced and verified directly (real socket,
    confirmed via `/proc/self/fd` showing `socket:[inode]`, not a
    plausible-looking return value) — see reconciliation doc §12/§13.

    A custom seccomp profile removing "socketcall" from the allow-list
    was tried here and does NOT close this: the profile genuinely loads
    and enforces (confirmed by using the identical mechanism to block
    an ordinary 64-bit syscall, `mkdir`, successfully) — it just does
    not reach the IA32-compat path for this syscall specifically on
    this host, for reasons not fully isolated (see §13's account of
    what was and wasn't ruled out; it is not simply a missing
    `architectures` declaration -- that was tried too). Root cause
    aside, the empirical result is unambiguous: seccomp alone, via
    Docker's `--security-opt seccomp=`, is not a reliable mitigation
    for this specific bypass on this host, and this file does not ship
    one that only *looks* like it works.

    Upstream Docker's own fix for the equivalent AF_ALG case (and,
    later, this exact AF_VSOCK case — moby/moby#53551, Engine 29.8.0)
    is an LSM policy rule (AppArmor's `deny network alg`-style rule, or
    an SELinux `vsock_socket` deny), specifically because an LSM hooks
    `security_socket_create()` — which fires regardless of which
    syscall ABI reached it — rather than filtering syscall arguments
    the way seccomp/BPF does. That is the only mitigation this
    investigation found to actually work, and it requires a real LSM.

    This function is the resulting precondition: any future capability
    claim whose safety depends on the AF_VSOCK bypass being closed
    (there are none yet — see B2) MUST check this first, not merely
    confirm the Docker version is new enough. It checks for AppArmor or
    SELinux being active on the *host* at all -- it does NOT confirm
    the specific deny rule is actually loaded in the profile a given
    container runs under, which would need a real Phase-0 session to
    verify against an actual deployment target. Treat a True return
    here as "an LSM is present, worth checking further," not as "this
    bypass is closed."
    """
    try:
        with open("/sys/module/apparmor/parameters/enabled") as f:
            if f.read().strip() == "Y":
                return True
    except OSError:
        pass
    try:
        import subprocess as _subprocess

        out = _subprocess.run(["getenforce"], capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip() in ("Enforcing", "Permissive"):
            return True
    except (OSError, FileNotFoundError):
        pass
    return False


# RETIRED by B11 (DEC-4, spec section 4.1): the one network every networked
# sandbox used to share. No sandbox uses it any more and nothing here creates
# it. The name is kept only so that a pre-existing instance can be recognised
# and LEFT ALONE: the controller does not delete it without a ruling.
_SANDBOX_NETWORK_NAME = "ocbrain-sandbox-net"
# How often run() re-sends `docker kill` once a cancel has been requested and the
# container has not died yet (it may not have started: reconciliation §19.2).
_CANCEL_ENFORCE_INTERVAL_SEC = 0.05
# `docker network rm` can lose a race with the endpoint teardown of a container
# that was just removed; a bounded retry makes "removed" an observed fact.
_NETWORK_REMOVE_ATTEMPTS = 4
_NETWORK_REMOVE_RETRY_SEC = 0.15
# How long a cancelled create() keeps waiting for its own unwind. The unwind is
# never cancelled; past this bound the caller stops waiting and the unwind
# finishes on its own (see `_run_unwind`).
_UNWIND_WAIT_SEC = 60.0
# The whole canary run (container start included; 2.3 s measured, study F22).
_CANARY_TIMEOUT_SEC = 30.0
_logger = logging.getLogger("ocbrain.sandbox.network")


async def _docker(*args: str) -> tuple[int, str, str]:
    """Run ``docker <args>`` and return (exit code, stdout, stderr). The one
    place the B11 network code talks to the CLI, through
    ``asyncio.create_subprocess_exec`` so the D10 tests can inject failures at
    this boundary. If the awaiting task is cancelled or fails, the client
    process is killed and reaped before the exception leaves (it must not
    outlive the cleanup that follows). A missing CLI is an ``OSError``."""
    proc = await asyncio.create_subprocess_exec(
        "docker", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await proc.communicate()
    except BaseException:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
        raise
    return (
        proc.returncode if proc.returncode is not None else 1,
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
    )


def _is_name_conflict(stderr: str) -> bool:
    """``docker network create`` refused because that name is taken (a peer
    claimed the slot first). The attempt created nothing."""
    text = stderr.lower()
    return "network with name" in text and "already exists" in text


def _is_pool_exhausted(stderr: str) -> bool:
    """The daemon has no address range left for another network (study F8):
    the host's real capacity, as opposed to any other failure."""
    text = stderr.lower()
    return "address pool" in text or "fully subnetted" in text


# --------------------------------------------------------------------
# Backend-private bookkeeping (mirrors NamespaceBackend's _RunState —
# never one of the frozen public contracts; never leaves this file).
# --------------------------------------------------------------------


@dataclass
class _DockerRunState:
    container_id: str
    container_name: str
    workspace_dir: str
    state: SandboxState = SandboxState.PENDING
    cancel_requested: bool = False
    # D11 (reconciliation §19.1): set when destroy() is called while this handle is
    # RUNNING, before destroy()'s first await. It is the CAUSE of the container's
    # death, so run()'s classification no longer depends on whether its exit-code
    # read lands before the removal (exit 137) or after it (nothing to read).
    destroy_requested: bool = False
    proxy: AllowlistProxy | None = None
    # D11: serializes the multi-await sequences that must not interleave
    # (today: destroy()'s remove -> confirm -> stop proxy -> forget).
    # PER HANDLE, never global: destroying one sandbox must not wait on
    # another (test_d11_destroying_one_sandbox_does_not_wait_for_another).
    # cancel() and run() deliberately do NOT take it: cancelling a run, or
    # destroying a running sandbox, has to be able to interrupt it.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # D7/D11 (§19.2): set by cancel() on a RUNNING handle. run() owns
    # enforcement from then on, so a cancel that lands while `docker start`
    # is still in flight cannot be escaped by the workload starting later.
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    # B11 (spec section 10): the sandbox's own network and the capacity slot
    # held for it. Both are None for a sandbox without ``allowed_hosts``. The
    # slot is released only after the network's removal is confirmed.
    network_name: str | None = None
    network_slot: NetworkSlot | None = None


@dataclass
class _NetworkAcquisition:
    """What ``create()`` has taken for a networked sandbox so far (D10). One
    object filled step by step, so the single unwind path knows exactly what
    to give back, whatever step failed."""

    handle_id: str
    limiter: NetworkSlotLimiter | None = None
    slot: NetworkSlot | None = None
    # Set BEFORE the create command is sent: from then on a network carrying
    # this handle's label may exist, even if the command was cancelled or its
    # outcome is unknown.
    network_attempted: bool = False
    network_name: str | None = None
    gateway: str | None = None
    # Set BEFORE the canary is started, for the same reason.
    canary_name: str | None = None


@dataclass
class _StrandedNetwork:
    """A network whose removal could not be confirmed after a failed
    ``create()``, so no handle exists to retain it. The slot stays held; every
    later networked create retries the removal before it takes a slot (the
    reaper does not: it only reaps other, dead owners)."""

    container_name: str
    limiter: NetworkSlotLimiter | None
    slot: NetworkSlot | None
    canary_name: str | None = None


@dataclass
class ReapReport:
    """What one ``reap_orphans()`` pass did (TC-11 asserts on it)."""

    reaped_owners: list[str] = field(default_factory=list)
    removed_containers: int = 0
    removed_networks: int = 0
    alive_owners: int = 0
    unknown_owner_networks: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


class DockerBackend(SandboxBackend):
    """Docker-daemon SandboxBackend. See the module docstring and
    `_CAPS`'s own comment before trusting any individual capability
    claim — eight of twelve are backed by real runtime evidence (and
    NET_NAMESPACE, re-earned in §21, is namespace separation only, not
    network isolation), three were never earned, NETWORK_ALLOWLIST was
    withdrawn in §17 and stays withdrawn, and A9's seccomp bypass is
    real and unmitigated (`_lsm_active()`)."""

    def __init__(
        self,
        image_ref: str | None = None,
        *,
        ipv6_sources: Ipv6Sources | None = None,
        capacity_probe: Callable[[], Awaitable[int]] | None = None,
        state_dir: str | None = None,
        bridge_facts: Callable[[str], BridgeIpv6Facts] | None = None,
        canary_image: str = SANDBOX_CANARY_IMAGE,
    ) -> None:
        """`image_ref` is backend-private configuration (addendum A3),
        never read from SandboxRequest. Fails at construction time if no
        image is configured, rather than silently deferring the failure
        to the first create() call.

        The keyword-only arguments are injection points for tests of the
        network guards; production passes none of them, and each default
        is the real thing: the host's procfs for ``ipv6_sources``, a probe that
        creates networks on the daemon for ``capacity_probe``, a private
        directory under the temporary directory (or
        ``$OCBRAIN_SANDBOX_STATE_DIR``) for ``state_dir``, the host's sysfs and
        procfs for ``bridge_facts``, the pinned ``SANDBOX_CANARY_IMAGE`` for
        ``canary_image``. None of them is read from a request or from the
        environment, and there is no way to switch the canary off."""
        resolved_ref = image_ref or os.environ.get(_IMAGE_REF_ENV_VAR)
        if not resolved_ref:
            raise ValueError(
                "DockerBackend needs an image reference: pass image_ref= "
                f"or set {_IMAGE_REF_ENV_VAR}"
            )
        self._image_ref: str = resolved_ref
        self._resolved_digest: str | None = None
        self._handles: dict[str, _DockerRunState] = {}
        # B11. This instance's identity for labels and for the lease: 32 hex
        # digits, never reused. Every container and network it makes carries it.
        self._owner_id: str = uuid.uuid4().hex
        self._ipv6_sources = ipv6_sources
        self._capacity_probe = capacity_probe
        self._state_dir = state_dir
        self._bridge_facts = bridge_facts
        self._canary_image = canary_image
        self._daemon_id: str | None = None
        self._lease: OwnerLease | None = None
        self._lease_dir: str | None = None
        self._limiter: NetworkSlotLimiter | None = None
        # Taken only across the one-time initialisation (lease, reaper, probe);
        # never while a handle lock is held, and never by the reaper itself.
        self._net_init_lock = asyncio.Lock()
        self._reaper_lock = asyncio.Lock()
        # A leaf: serialises taking the lease, which the reaper and the first
        # networked create both do. Nothing is awaited under it but the daemon
        # id, and nothing takes another lock while holding it.
        self._lease_lock = asyncio.Lock()
        # Unwinds of cancelled creates that outlived their caller's patience.
        self._detached_unwinds: set[asyncio.Task[None]] = set()
        # Handle ids of networked creates that have reserved or may reserve a
        # slot but have not produced a handle yet, and of unconfirmed removals.
        self._creating: set[str] = set()
        self._stranded: dict[str, _StrandedNetwork] = {}

    @property
    def capabilities(self) -> RuntimeCapabilities:
        return _CAPS

    # -- A3: image resolution -------------------------------------

    async def _resolve_image_digest(self) -> str:
        """Addendum A3. Resolves the backend-private image reference to
        an immutable digest via `docker inspect`, once, and caches it —
        checklist A3's own test is "two create() calls resolve to the
        identical digest". Requires the image to already carry
        RepoDigests locally — verified this way in reconciliation §11:
        `docker import` (used there in place of a registry pull, none
        being reachable in that environment) populates RepoDigests for
        a locally-tagged image too, contrary to what this docstring
        originally assumed. `docker build`'s RepoDigests behavior
        remains untested — this constraint stays documented rather
        than silently resolved to something floating for that path.

        Verified: resolves correctly and caches (identical digest on a
        second call) against a real daemon — reconciliation §11.
        """
        if self._resolved_digest is not None:
            return self._resolved_digest
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "inspect",
            "--format",
            "{{index .RepoDigests 0}}",
            self._image_ref,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise DockerBackendError(
                f"could not resolve digest for {self._image_ref!r}: "
                f"{stderr.decode('utf-8', errors='replace').strip()}"
            )
        digest = stdout.decode("utf-8", errors="replace").strip()
        if not digest or digest == "<no value>":
            raise DockerBackendError(
                f"{self._image_ref!r} has no local RepoDigests — pull it "
                "by digest before configuring it here rather than "
                "resolving a floating tag at sandbox-creation time"
            )
        self._resolved_digest = digest
        return digest

    # -- B11: per-sandbox networks (spec sections 4.1, 8, 9, 10) -----
    #
    # Who is the arbiter. A sandbox network is a daemon object named by SLOT
    # (`slot_network_name(i)`, i below the limit), so creating it is an atomic
    # claim on the Docker daemon: a second claimant of the name is refused by
    # the daemon. Count, reservation and creation are therefore one operation
    # shared by every process that talks to the daemon (decision record DR-6).
    # The in-process `NetworkSlotLimiter` is a local fast gate and the record
    # of which handle holds which slot; it is not the source of truth.
    #
    # Locks, and why none of them can deadlock: the limiter's lock is a
    # threading.Lock around O(1) code with no I/O and no await; the claim scan
    # takes no lock at all; `_net_init_lock` is held across the one-time
    # initialisation and nothing inside it takes a handle lock;
    # `_reaper_lock` is taken inside it and never the other way round;
    # `_lease_lock` is a leaf taken inside either of those and holds nothing
    # else; the per-handle lock is taken only by destroy(), which takes none of
    # the others. There is no cycle.

    async def _daemon_id_of(self) -> str:
        if self._daemon_id is not None:
            return self._daemon_id
        try:
            code, out, err = await _docker("info", "--format", "{{.ID}}")
        except OSError as exc:
            raise DockerBackendError(f"could not ask docker for the daemon id: {exc}") from exc
        daemon_id = out.strip()
        if code != 0 or not daemon_id:
            raise DockerBackendError(f"could not read the docker daemon id: {err.strip() or 'empty answer'}")
        self._daemon_id = daemon_id
        return daemon_id

    async def _ensure_lease(self) -> str:
        """Hold this instance's owner lease (once) and return its directory.
        Without a lease no peer can ever prove this controller dead, so
        networked sandboxes are refused (fail closed)."""
        if self._lease is not None and self._lease.held and self._lease_dir is not None:
            return self._lease_dir
        async with self._lease_lock:
            # Re-checked under the lock: the reaper and the first networked
            # create can both arrive here, and the second must find the lease
            # the first took rather than try to take it again.
            if self._lease is not None and self._lease.held and self._lease_dir is not None:
                return self._lease_dir
            daemon_id = await self._daemon_id_of()
            try:
                lease_dir = lease_dir_for_daemon(self._state_dir or default_state_dir(), daemon_id)
                self._lease = OwnerLease.acquire(lease_dir=lease_dir, owner_id=self._owner_id)
            except SandboxNetworkGuardError as exc:
                raise DockerBackendError(f"networked sandboxes refused: {exc}") from exc
            self._lease_dir = lease_dir
            emit_network_event(
                logging.INFO, "sandbox_network_lease_held", owner=self._owner_id, daemon=daemon_id, lease_dir=lease_dir
            )
            return lease_dir

    async def _enforce_ipv6_guard(self, handle_id: str) -> None:
        """Spec section 10, step 2, run first (see create()). A pure read of
        procfs, so it runs in a thread: a cancelled await leaves nothing
        behind. The reading is a precheck, not proof (decision record DR-5)."""
        sources = self._ipv6_sources if self._ipv6_sources is not None else proc_ipv6_sources()
        try:
            await asyncio.to_thread(enforce_ipv6_guard, sources)
        except SandboxIPv6RefusedError as exc:
            raise DockerBackendIPv6RefusedError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - any guard failure refuses the sandbox; the cause is chained
            raise DockerBackendError(f"the IPv6 guard failed for {handle_id}: {type(exc).__name__}: {exc}") from exc

    async def _ensure_network_limiter(self) -> NetworkSlotLimiter:
        """One-time: lease, reaper, capacity probe, limiter. Nothing is cached
        on failure, so the next networked create tries again."""
        if self._limiter is not None:
            return self._limiter
        async with self._net_init_lock:
            if self._limiter is not None:
                return self._limiter
            await self._ensure_lease()
            await self.reap_orphans()
            try:
                if self._capacity_probe is not None:
                    raw: object = await self._capacity_probe()
                else:
                    raw = await self._probe_capacity()
                limit = effective_limit(raw)
            except SandboxNetworkGuardError as exc:
                raise DockerBackendError(f"networked sandboxes refused: {exc}") from exc
            except DockerBackendError:
                raise
            except Exception as exc:  # noqa: BLE001 - an injected probe or a daemon call failed: refuse, cause chained
                raise DockerBackendError(
                    f"networked sandboxes refused: the capacity probe failed: {type(exc).__name__}: {exc}"
                ) from exc
            self._limiter = NetworkSlotLimiter(limit)
            emit_network_event(
                logging.INFO,
                "sandbox_network_limiter_ready",
                owner=self._owner_id,
                probe_result=raw,
                ceiling=MAX_CONCURRENT_SANDBOX_NETWORKS,
                effective_limit=limit,
            )
            return self._limiter

    async def _probe_capacity(self) -> int:
        """The real capacity probe (spec section 8): the number of sandbox
        networks the daemon holds now plus the number of further internal
        networks it will actually create, up to the ceiling. Probe networks
        carry the probe label (never the sandbox label) and are removed, and
        their removal confirmed, before the result is returned. A failure of
        any kind other than the daemon running out of address ranges is an
        error: a limit measured through a failing daemon is not assumed."""
        existing = await self._labeled_network_ids(f"{LABEL_SANDBOX}={LABEL_SANDBOX_VALUE}")
        if existing is None:
            raise DockerBackendError("capacity probe: could not list the existing sandbox networks")
        created = 0
        probe_label = f"{LABEL_PROBE}={self._owner_id}"
        try:
            for index in range(max(0, MAX_CONCURRENT_SANDBOX_NETWORKS - len(existing))):
                name = f"{PROBE_NAME_PREFIX}{self._owner_id[:8]}-{index:02d}"
                code, _out, err = await _docker("network", "create", "--internal", "--label", probe_label, name)
                if code != 0:
                    if _is_pool_exhausted(err):
                        break
                    raise DockerBackendError(f"capacity probe: could not create a probe network: {err.strip()}")
                created += 1
        finally:
            removed = await asyncio.shield(self._remove_labeled_networks_confirmed(probe_label))
        if not removed:
            raise DockerBackendError(
                "capacity probe: its temporary networks could not be confirmed removed "
                "(they carry the probe label and the reaper will remove them)"
            )
        result = len(existing) + created
        emit_network_event(
            logging.INFO,
            "sandbox_network_capacity_probed",
            owner=self._owner_id,
            existing=len(existing),
            created=created,
            result=result,
        )
        return result

    def _live_slot_owners(self) -> set[str]:
        return set(self._creating) | set(self._handles) | set(self._stranded)

    def _reserve_slot(self, limiter: NetworkSlotLimiter, handle_id: str) -> NetworkSlot:
        """Take a local slot. Called directly, never through a thread: a
        cancelled caller must not leave a slot it never received. If the local
        limiter is full, slots whose owner is no longer live are returned once
        (B03's reservation window, closed) before the refusal stands."""
        try:
            try:
                return limiter.reserve(handle_id)
            except SandboxNetworkCapacityError:
                if limiter.reclaim_unowned(self._live_slot_owners()) == 0:
                    raise
                return limiter.reserve(handle_id)
        except SandboxNetworkCapacityError as exc:
            raise DockerBackendCapacityError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - e.g. a logging hook that raises: the slot was already given back
            raise DockerBackendError(f"the capacity guard failed for {handle_id}: {type(exc).__name__}: {exc}") from exc

    async def _acquire_sandbox_network(self, acq: _NetworkAcquisition) -> None:
        """Spec section 10, steps 1 to 3, in this order: IPv6 guard, local
        capacity slot, network claimed by slot name and validated. (The spec
        lists capacity first; both refusals happen before any resource of the
        sandbox exists, and checking IPv6 first spares a host that will refuse
        anyway the probe's temporary networks. Recorded in reconciliation
        section 25.) On any failure what was taken so far is in ``acq`` and
        the caller's unwind gives it back."""
        await self._enforce_ipv6_guard(acq.handle_id)
        limiter = await self._ensure_network_limiter()
        acq.limiter = limiter
        await self._retry_stranded_networks()
        acq.slot = self._reserve_slot(limiter, acq.handle_id)
        await self._claim_network(acq, limiter)
        await self._validate_claimed_network(acq)

    async def _existing_network_names(self) -> set[str]:
        try:
            code, out, err = await _docker("network", "ls", "--format", "{{.Name}}")
        except OSError as exc:
            raise DockerBackendError(f"could not list docker networks: {exc}") from exc
        if code != 0:
            raise DockerBackendError(f"could not list docker networks: {err.strip()}")
        return set(out.split())

    async def _claim_network(self, acq: _NetworkAcquisition, limiter: NetworkSlotLimiter) -> None:
        """Claim the first free slot below the limit by creating the network
        under its name. A name the daemon refuses as taken was claimed by a
        peer an instant earlier: nothing was created, try the next. If none is
        free, dead owners' networks are reaped once and the scan repeats."""
        bridge = bridge_name_for_handle(acq.handle_id)
        labels = network_labels(handle_id=acq.handle_id, owner_id=self._owner_id)
        reaped = False
        last_pass = ReapReport()
        while True:
            taken = await self._existing_network_names()
            free = [slot_network_name(i) for i in range(limiter.limit) if slot_network_name(i) not in taken]
            for name in free:
                acq.network_attempted = True
                argv = [
                    "network",
                    "create",
                    "--driver",
                    "bridge",
                    "--internal",
                    "--ipv6=false",
                    "-o",
                    "com.docker.network.bridge.enable_icc=false",
                    "-o",
                    f"com.docker.network.bridge.name={bridge}",
                ]
                for key, value in labels.items():
                    argv += ["--label", f"{key}={value}"]
                argv.append(name)
                try:
                    code, _out, err = await _docker(*argv)
                except OSError as exc:
                    raise DockerBackendError(f"docker network create could not run: {exc}") from exc
                if code == 0:
                    acq.network_name = name
                    emit_network_event(
                        logging.INFO,
                        "sandbox_network_created",
                        handle=acq.handle_id,
                        network=name,
                        bridge=bridge,
                        owner=self._owner_id,
                    )
                    return
                if _is_name_conflict(err):
                    continue
                if _is_pool_exhausted(err):
                    raise DockerBackendCapacityError(
                        f"the docker daemon has no address range left for another sandbox network ({err.strip()})"
                    )
                raise DockerBackendError(f"docker network create failed: {err.strip()}")
            if reaped:
                break
            reaped = True
            last_pass = await self.reap_orphans()
        in_use = await self._labeled_network_ids(f"{LABEL_SANDBOX}={LABEL_SANDBOX_VALUE}")
        refusal = SandboxNetworkCapacityError(
            limit=limiter.limit, in_use=len(in_use) if in_use is not None else limiter.in_use, owner=acq.handle_id
        )
        emit_network_event(
            logging.WARNING,
            "sandbox_network_capacity_refused_by_daemon",
            handle=acq.handle_id,
            limit=limiter.limit,
            in_use=refusal.in_use,
            unknown_owner_networks=last_pass.unknown_owner_networks,
        )
        message = str(refusal)
        if last_pass.unknown_owner_networks:
            # Not provably dead, so never removed here; but an operator must be
            # able to see why a host that runs nothing refuses sandboxes.
            message += (
                f"; {len(last_pass.unknown_owner_networks)} of the held slots belong to networks whose owner left no "
                f"lease ({', '.join(last_pass.unknown_owner_networks)}): the reaper cannot show their owner dead and "
                "never removes them; if no controller still uses them, remove them with `docker network rm`"
            )
        raise DockerBackendCapacityError(message) from refusal

    async def _validate_claimed_network(self, acq: _NetworkAcquisition) -> None:
        """TC-08: nothing starts on a network that is not the one section 4.1
        describes. Reads what the daemon reports, then the bridge's own IPv6
        state in the controller's namespace (register Q34-3, layer 3)."""
        assert acq.network_name is not None
        bridge = bridge_name_for_handle(acq.handle_id)
        labels = network_labels(handle_id=acq.handle_id, owner_id=self._owner_id)
        try:
            code, out, err = await _docker("network", "inspect", acq.network_name)
        except OSError as exc:
            raise DockerBackendError(f"docker network inspect could not run: {exc}") from exc
        if code != 0:
            raise DockerBackendError(f"could not inspect {acq.network_name!r}: {err.strip()}")
        try:
            parsed = json.loads(out)
        except ValueError as exc:
            raise DockerBackendError(f"docker network inspect returned unreadable output: {exc}") from exc
        element = parsed[0] if isinstance(parsed, list) and len(parsed) == 1 else None
        try:
            gateway = validate_network_topology(
                element, network_name=acq.network_name, bridge_name=bridge, labels=labels
            )
        except SandboxNetworkTopologyError as exc:
            emit_network_event(
                logging.ERROR,
                "sandbox_network_topology_rejected",
                handle=acq.handle_id,
                network=acq.network_name,
                problems=exc.problems,
            )
            raise DockerBackendError(str(exc)) from exc
        reader = self._bridge_facts if self._bridge_facts is not None else read_bridge_ipv6_facts
        try:
            facts = await asyncio.to_thread(reader, bridge)
        except Exception as exc:  # noqa: BLE001 - an unreadable bridge state refuses the sandbox
            raise DockerBackendError(f"could not read the IPv6 state of bridge {bridge!r}: {exc}") from exc
        problem = bridge_ipv6_problem(facts)
        if problem is not None:
            emit_network_event(
                logging.ERROR, "sandbox_network_bridge_ipv6_rejected", handle=acq.handle_id, bridge=bridge, reason=problem
            )
            error_type = DockerBackendIPv6RefusedError if facts.visible else DockerBackendError
            raise error_type(f"sandbox network {acq.network_name!r} rejected: {problem}")
        acq.gateway = gateway
        emit_network_event(
            logging.DEBUG,
            "sandbox_network_topology_ok",
            handle=acq.handle_id,
            network=acq.network_name,
            gateway=gateway,
        )

    async def _run_canary(self, acq: _NetworkAcquisition) -> None:
        """Spec section 10, step 5 (section 7.3): on the sandbox's own network,
        with the proxy already listening, one throwaway container must reach the
        proxy port and must NOT reach a listener this method binds to 0.0.0.0.
        Anything else raises. It runs on every networked create; nothing is
        cached, so this is also the re-run policy of v1 (no timer)."""
        assert acq.network_name is not None and acq.gateway is not None
        try:
            code, _out, err = await _docker("image", "inspect", "--format", "{{.Id}}", self._canary_image)
        except OSError as exc:
            raise DockerBackendError(f"docker image inspect could not run: {exc}") from exc
        if code != 0:
            self._refuse_canary(
                acq, f"the canary image {self._canary_image!r} is not provisioned on this daemon: {err.strip()}"
            )

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        accepted = False
        try:
            listener.bind(("0.0.0.0", 0))
            listener.listen(4)
            listener.setblocking(False)
            negative_port = int(listener.getsockname()[1])
            if negative_port == SANDBOX_PROXY_PORT:
                self._refuse_canary(acq, "the negative probe listener was given the proxy port")
            acq.canary_name = f"{CANARY_NAME_PREFIX}{acq.handle_id}"
            args = [
                "run", "--name", acq.canary_name, "--pull", "never",
                "--network", acq.network_name,
                "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--memory", "32m", "--pids-limit", "16",
                # "true" is what every sandbox CONTAINER carries (networks carry
                # LABEL_SANDBOX_VALUE), so leak checks and cleanup see the canary.
                "--label", f"{LABEL_SANDBOX}=true",
                "--label", f"ocbrain.container_name={acq.canary_name}",
                "--label", f"{_CONTAINER_OWNER_LABEL}={self._owner_id}",
                "--entrypoint", "",
                self._canary_image,
                *canary_command(gateway=acq.gateway, proxy_port=SANDBOX_PROXY_PORT, negative_port=negative_port),
            ]
            try:
                code, out, err = await asyncio.wait_for(_docker(*args), _CANARY_TIMEOUT_SEC)
            except asyncio.TimeoutError:
                self._refuse_canary(acq, f"the canary did not finish within {_CANARY_TIMEOUT_SEC:.0f}s")
            except OSError as exc:
                raise DockerBackendError(f"the canary could not be run: {exc}") from exc
            # The listener's own view: a completed handshake is queued even
            # though nothing has accepted it yet.
            with contextlib.suppress(BlockingIOError):
                connection, _peer = listener.accept()
                connection.close()
                accepted = True
        finally:
            listener.close()
        problem = canary_problem(exit_code=code, stdout=out, negative_accepted=accepted)
        if problem is not None:
            detail = f" ({err.strip()})" if code != 0 and err.strip() else ""
            self._refuse_canary(acq, problem + detail)
        if not await self._remove_container(acq.canary_name):
            raise DockerBackendError(f"could not confirm removal of the canary container {acq.canary_name!r}")
        acq.canary_name = None
        emit_network_event(
            logging.INFO, "sandbox_network_canary_enforced", handle=acq.handle_id, network=acq.network_name
        )

    def _refuse_canary(self, acq: _NetworkAcquisition, reason: str) -> NoReturn:
        emit_network_event(
            logging.ERROR, "sandbox_network_canary_refused", handle=acq.handle_id, network=acq.network_name, reason=reason
        )
        raise DockerBackendEnforcementError(f"refusing the networked sandbox {acq.handle_id}: {reason}")

    async def _labeled_network_ids(self, label: str) -> list[str] | None:
        """Ids of every network carrying ``label`` (``key=value``), or None
        when that could not be determined: "nothing there" and "could not
        look" are never confused (D10)."""
        try:
            code, out, _err = await _docker("network", "ls", "-q", "--no-trunc", "--filter", f"label={label}")
        except OSError:
            return None
        if code != 0:
            return None
        return out.split()

    async def _remove_labeled_networks_confirmed(self, label: str) -> bool:
        """Remove every network carrying ``label`` and return True only if a
        later listing shows none left. ``docker network rm``'s own exit status
        is not what decides that (D10)."""
        for attempt in range(_NETWORK_REMOVE_ATTEMPTS):
            ids = await self._labeled_network_ids(label)
            if ids is None:
                return False
            if not ids:
                return True
            for network_id in ids:
                with contextlib.suppress(OSError):
                    await _docker("network", "rm", network_id)
            ids = await self._labeled_network_ids(label)
            if ids == []:
                return True
            if attempt + 1 < _NETWORK_REMOVE_ATTEMPTS:
                await asyncio.sleep(_NETWORK_REMOVE_RETRY_SEC)
        return False

    async def _remove_network_confirmed(self, handle_id: str) -> bool:
        return await self._remove_labeled_networks_confirmed(f"{LABEL_HANDLE}={handle_id}")

    async def _release_acquisition(self, acq: _NetworkAcquisition, *, container_name: str) -> None:
        """Give back what ``create()`` took, in the order of spec section 10's
        teardown: canary and network removed and confirmed, THEN the slot
        released. If either removal cannot be confirmed there is no handle to
        retain, so both are recorded as stranded and the slot stays held until a
        later pass removes them."""
        gone = True
        if acq.canary_name is not None:
            # Before the network: a running, attached container blocks its
            # removal. An exited one does not, so this is confirmed on its own.
            gone = await self._remove_container(acq.canary_name)
        if acq.network_attempted:
            gone = await self._remove_network_confirmed(acq.handle_id) and gone
        if gone:
            if acq.slot is not None and acq.limiter is not None:
                acq.limiter.release(acq.slot)
            return
        self._stranded[acq.handle_id] = _StrandedNetwork(container_name, acq.limiter, acq.slot, acq.canary_name)
        emit_network_event(
            logging.ERROR,
            "sandbox_network_stranded",
            handle=acq.handle_id,
            network=acq.network_name,
            note="removal could not be confirmed; the slot stays held and the removal is retried",
        )

    async def _retry_stranded_networks(self) -> None:
        for handle_id, stranded in list(self._stranded.items()):
            if not await self._remove_container(stranded.container_name):
                continue
            if stranded.canary_name is not None and not await self._remove_container(stranded.canary_name):
                continue
            if not await self._remove_network_confirmed(handle_id):
                continue
            self._stranded.pop(handle_id, None)
            if stranded.slot is not None and stranded.limiter is not None:
                stranded.limiter.release(stranded.slot)
            emit_network_event(logging.INFO, "sandbox_network_stranded_cleared", handle=handle_id)

    async def reap_orphans(self) -> ReapReport:
        """The reaper (spec section 10, TC-11): remove the containers and
        networks of controller instances that are provably dead, and nothing
        else.

        Proof of death is the owner's lease: its lock is free. An owner whose
        lease is held is alive and untouched; one with no lease file is
        unknown and untouched (it may live on another host's filesystem);
        this instance's own resources are never touched; a network or
        container without an owner label, and the retired shared network, are
        never touched. Runs once when the first networked sandbox is
        created, again when no slot is free, and on demand. A failure to
        remove something is reported and logged, not raised: the next pass
        retries."""
        report = ReapReport()
        async with self._reaper_lock:
            lease_dir = await self._ensure_lease()
            try:
                lease_owners = list_lease_owner_ids(lease_dir)
            except SandboxNetworkGuardError as exc:
                raise DockerBackendError(f"the reaper could not list the leases: {exc}") from exc
            for owner in lease_owners:
                if owner == self._owner_id:
                    continue
                fd = try_take_dead_lease(lease_dir, owner)
                if fd is None:
                    report.alive_owners += 1
                    continue
                try:
                    if await self._reap_owner(owner, report):
                        with contextlib.suppress(OSError):
                            os.unlink(os.path.join(lease_dir, owner + ".lease"))
                        report.reaped_owners.append(owner)
                finally:
                    os.close(fd)
            try:
                known = set(list_lease_owner_ids(lease_dir))
            except SandboxNetworkGuardError as exc:
                raise DockerBackendError(f"the reaper could not list the leases: {exc}") from exc
            owners = await self._network_owner_labels()
            for name, owner in owners.items():
                if owner != self._owner_id and owner not in known:
                    report.unknown_owner_networks.append(name)
        level = logging.WARNING if (report.failures or report.unknown_owner_networks) else logging.INFO
        emit_network_event(
            level,
            "sandbox_network_reaper_pass",
            owner=self._owner_id,
            reaped_owners=report.reaped_owners,
            removed_containers=report.removed_containers,
            removed_networks=report.removed_networks,
            alive_owners=report.alive_owners,
            unknown_owner_networks=report.unknown_owner_networks,
            failures=report.failures,
        )
        return report

    async def _network_owner_labels(self) -> dict[str, str]:
        """Network name -> owner label, for sandbox networks. Empty if the
        daemon cannot be asked (the unknown-owner list is informational)."""
        try:
            code, out, _err = await _docker(
                "network",
                "ls",
                "--filter",
                f"label={LABEL_SANDBOX}={LABEL_SANDBOX_VALUE}",
                "--format",
                '{{.Name}} {{.Label "' + LABEL_OWNER + '"}}',
            )
        except OSError:
            return {}
        if code != 0:
            return {}
        pairs: dict[str, str] = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) == 2:
                pairs[parts[0]] = parts[1]
        return pairs

    async def _reap_owner(self, owner: str, report: ReapReport) -> bool:
        """Remove everything a dead ``owner`` left, containers first. True only
        if both listings are empty afterwards."""
        container_label = f"{_CONTAINER_OWNER_LABEL}={owner}"
        ids = await self._labeled_container_ids(container_label)
        if ids is None:
            report.failures.append(f"{owner}: containers could not be listed")
            return False
        for container_id in ids:
            with contextlib.suppress(OSError):
                await _docker("rm", "-f", container_id)
        remaining = await self._labeled_container_ids(container_label)
        if remaining != []:
            report.failures.append(f"{owner}: containers could not be confirmed removed")
            return False
        report.removed_containers += len(ids)
        ok = True
        for label in (f"{LABEL_OWNER}={owner}", f"{LABEL_PROBE}={owner}"):
            network_ids = await self._labeled_network_ids(label)
            if network_ids is None:
                report.failures.append(f"{owner}: networks could not be listed")
                return False
            if await self._remove_labeled_networks_confirmed(label):
                report.removed_networks += len(network_ids)
            else:
                report.failures.append(f"{owner}: networks could not be confirmed removed")
                ok = False
        return ok

    async def _labeled_container_ids(self, label: str) -> list[str] | None:
        try:
            code, out, _err = await _docker("ps", "-a", "-q", "--no-trunc", "--filter", f"label={label}")
        except OSError:
            return None
        if code != 0:
            return None
        return out.split()


    # -- SandboxBackend interface -----------------------------------

    async def create(self, request: SandboxRequest) -> SandboxHandle:
        """Verified against a real daemon (reconciliation §§11, 14, 16, 17):
        the full create()/run()/inspect()/destroy() lifecycle and
        failure-path cleanup (D10). A request with `allowed_hosts` is
        NOT admitted through AdmissionGate — NETWORK_ALLOWLIST is
        withdrawn (§17) — so calling create() directly with
        `allowed_hosts` bypasses that gate. Since B11 such a sandbox gets
        a network of its own (spec section 4.1) and the guards of
        sections 8 to 10 run first; since B12 the proxy binds the fixed
        port and a canary must show the host rules hold, or create() refuses.
        The gate evidence (B13) is not recorded yet, so the capability stays
        withdrawn. See the module docstring for what's still open (A9).

        For a networked sandbox the order is spec section 10's, except that
        the IPv6 guard runs before the capacity slot (both refuse before
        any resource exists): IPv6 guard, capacity slot, network claimed
        and validated, proxy started on that network's own gateway, canary,
        then the container. Teardown (the `except` below, and destroy()) goes
        in reverse, and the slot is released only after the network's
        removal is confirmed."""
        handle_id = f"docker-{uuid.uuid4().hex[:12]}"
        container_name = f"ocbrain-sandbox-{handle_id}"
        workspace_dir = request.policy.workspace_dir
        # Only a directory THIS call creates may be removed if create()
        # fails; a caller-owned, pre-existing workspace is never touched.
        workspace_created_here = not os.path.exists(workspace_dir)
        proxy: AllowlistProxy | None = None
        acquisition: _NetworkAcquisition | None = None
        if request.policy.allowed_hosts:
            acquisition = _NetworkAcquisition(handle_id)
            # Registered before the first await that can reserve a slot, so
            # `_live_slot_owners()` never sees this create's slot as unowned.
            self._creating.add(handle_id)

        # D10 invariant: every resource acquired below is either cleaned
        # immediately (the except branch) or, on success, retained in a
        # handle that stays destroyable (`self._handles`). Never neither.
        try:
            try:
                os.makedirs(workspace_dir, exist_ok=True)

                image_digest = await self._resolve_image_digest()

                proxy_url: str | None = None
                network_mode = "none"
                if acquisition is not None:
                    # Addendum B3: the EXISTING AllowlistProxy, never a parallel
                    # proxy or policy mechanism. It binds the gateway of THIS
                    # sandbox's own network (B11), on the one fixed port the host
                    # rules accept (B12), and the canary shows they hold.
                    await self._acquire_sandbox_network(acquisition)
                    assert acquisition.gateway is not None and acquisition.network_name is not None
                    proxy = AllowlistProxy(bind_ip=acquisition.gateway, allowed_hosts=request.policy.allowed_hosts)
                    try:
                        port = proxy.start(SANDBOX_PROXY_PORT)
                    except OSError as exc:
                        raise DockerBackendError(
                            f"the proxy could not bind {acquisition.gateway}:{SANDBOX_PROXY_PORT}: {exc}"
                        ) from exc
                    await self._run_canary(acquisition)
                    proxy_url = f"http://{acquisition.gateway}:{port}"
                    network_mode = acquisition.network_name

                env = _build_container_env(request.env, proxy_url=proxy_url)
                args = _build_create_args(
                    container_name=container_name,
                    request_id=request.request_id,
                    image_digest=image_digest,
                    command=request.command,
                    env=env,
                    workspace_dir=workspace_dir,
                    read_only_paths=request.policy.read_only_paths,
                    memory_limit_mb=request.policy.memory_limit_mb,
                    max_pids=request.policy.max_pids,
                    network_mode=network_mode,
                    owner_id=self._owner_id,
                )

                proc = await asyncio.create_subprocess_exec(
                    *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )
                try:
                    stdout, stderr = await proc.communicate()
                except BaseException:
                    # Cancelled or failed mid-create: don't leave the docker
                    # client running (it could still finish creating the
                    # container after the cleanup below has looked for it).
                    if proc.returncode is None:
                        with contextlib.suppress(ProcessLookupError):
                            proc.kill()
                        await proc.wait()
                    raise
                if proc.returncode != 0:
                    raise DockerBackendError(
                        f"docker create failed: {stderr.decode('utf-8', errors='replace').strip()}"
                    )
                container_id = stdout.decode("utf-8", errors="replace").strip()
            except BaseException:
                await self._run_unwind(
                    self._abort_create(
                        container_name=container_name,
                        proxy=proxy,
                        created_workspace=workspace_dir if workspace_created_here else None,
                        acquisition=acquisition,
                    )
                )
                raise

            # No await from here to the end of the block: the handle is
            # registered, and the create is no longer "in flight", in one step.
            self._handles[handle_id] = _DockerRunState(
                container_id=container_id,
                container_name=container_name,
                workspace_dir=workspace_dir,
                state=SandboxState.PROVISIONING,
                proxy=proxy,
                network_name=acquisition.network_name if acquisition is not None else None,
                network_slot=acquisition.slot if acquisition is not None else None,
            )
        finally:
            self._creating.discard(handle_id)
        return SandboxHandle(
            handle_id=handle_id,
            request_id=request.request_id,
            backend_name="docker",
            state=SandboxState.PROVISIONING,
        )

    async def run(self, handle: SandboxHandle, request: SandboxRequest) -> SandboxResult:
        """Verified end to end against a real daemon — echo/exit-code,
        timeout, real HTTPS traffic through the network-isolation path,
        and the D11 concurrency races (reconciliation §§11, 14, 15)."""
        state = self._handles.get(handle.handle_id)
        if state is None:
            raise DockerBackendError(
                f"run() called for unknown handle {handle.handle_id!r} — create() first"
            )
        if state.state is not SandboxState.PROVISIONING:
            # D6: `docker start` on an exited container silently re-executes
            # the command, so a second run() must be an error, not a re-run.
            raise DockerBackendError(
                f"run() called on handle {handle.handle_id!r} in state "
                f"{state.state.name}; a handle can be run at most once"
            )
        state.state = SandboxState.RUNNING
        started = time.monotonic()

        enforcer = asyncio.ensure_future(self._enforce_cancellation(state))
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "start",
                "-a",
                state.container_id,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            timed_out = False
            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(), timeout=request.policy.timeout_sec
                )
            except asyncio.TimeoutError:
                timed_out = True
                await self._kill_container(state.container_id)
                stdout, stderr = b"", b""
        finally:
            enforcer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await enforcer

        state.state = SandboxState.TERMINATED
        artifacts = await self._collect_artifacts(state)

        if timed_out:
            return SandboxResult(
                handle_id=handle.handle_id,
                exit_code=None,
                stdout="",
                stderr="sandbox timed out",
                termination_reason=TerminationReason.TIMEOUT,
                duration_sec=time.monotonic() - started,
                artifacts=artifacts,
            )

        exit_code = await self._inspect_exit_code(state.container_id)
        reason = await self._classify(state, exit_code)
        return SandboxResult(
            handle_id=handle.handle_id,
            exit_code=exit_code,
            stdout=stdout.decode("utf-8", errors="replace"),
            stderr=stderr.decode("utf-8", errors="replace"),
            termination_reason=reason,
            duration_sec=time.monotonic() - started,
            artifacts=artifacts,
        )

    async def cancel(self, handle: SandboxHandle) -> None:
        """Addendum D7. `docker kill` signals PID 1 in the container;
        Docker's own cgroup teardown reaches descendants. Verified
        directly against a real parent/child/grandchild process tree
        (reconciliation §11) — the checklist's specific concern (a
        descendant surviving because only the top-level PID was
        signaled) does not reproduce. Also exercised concurrently with
        run() and destroy() (D11, §15) — see this class's docstring
        before assuming anything beyond what those sections cover."""
        state = self._handles.get(handle.handle_id)
        if state is None:
            return
        if state.state is SandboxState.RUNNING:
            # D6: only a run that is actually running can be cancelled. A
            # flag set before run() would later mislabel a run that finished
            # normally as CANCELLED. The kill below stays unconditional and
            # harmless when nothing is running (D11 depends on it).
            state.cancel_requested = True
            # D7/D11 (§19.2): the kill below finds nothing to kill if the
            # container has not started yet. Recording the intent hands
            # enforcement to run(); cancel() itself never waits for start.
            state.cancel_event.set()
        await self._kill_container(state.container_id)

    async def destroy(self, handle: SandboxHandle) -> None:
        """Idempotent: an unknown handle, or a container that is already
        gone, is already-clean and is not an error (checklist D6/D10's
        double-destroy requirement).

        D11: the handle's record is KEPT until the container's removal is
        confirmed, so there is never a container without a record (the
        checklist's invariant) and inspect() keeps reporting the real
        state while the removal is in flight. Concurrent destroy() calls
        on one handle are serialized by its own lock (never a global one);
        a caller that waited re-checks that the record is still there and
        returns if the earlier destroy() already finished, so it neither
        repeats the removal nor returns before it is done. If the earlier
        attempt failed, the record is still there and the waiting caller
        makes -- and reports -- its own attempt.

        D10: "already gone" is CONFIRMED (a label query that succeeds and
        finds nothing), never inferred from `docker rm` having been
        called or having exited. If removal cannot be confirmed -- the
        daemon or CLI failed -- the record is retained and
        DockerBackendError is raised, so a later destroy() can finish the
        job. The host-side proxy listener is stopped either way (it
        depends on nothing in the daemon); the workspace is removed only
        once the container is confirmed gone. If this coroutine is
        cancelled part-way, the record is likewise never forgotten.

        Verified against a real daemon, including under deterministic
        latency injection (D11 tests, reconciliation §19) and injected CLI
        failure (D10 tests -- simulated at the CLI-call boundary, so
        evidence about this backend's cleanup logic, not about daemon
        behavior)."""
        state = self._handles.get(handle.handle_id)
        if state is None:
            return
        if state.state is SandboxState.RUNNING:
            # D11 (§19.1): record WHY the container is about to die, before the first
            # await. Only a run that is actually running can be affected (the D6
            # lesson, as for cancel): a destroy() that fails on a sandbox that never
            # ran must not turn a later, normal run into an error.
            state.destroy_requested = True
        async with state.lock:
            if self._handles.get(handle.handle_id) is not state:
                return  # an earlier destroy() finished while this one waited
            gone = await self._remove_container(state.container_name)
            if state.proxy is not None:
                state.proxy.stop()
                state.proxy = None
            if not gone:
                raise DockerBackendError(
                    f"could not confirm removal of container {state.container_name!r}; "
                    "the handle is retained -- call destroy() again once docker is reachable"
                )
            if state.network_name is not None and not await self._remove_network_confirmed(handle.handle_id):
                # B11 (spec section 10): an unconfirmed network removal retains the
                # handle and keeps the slot held, exactly as an unconfirmed container
                # removal does. A later destroy() retries both.
                raise DockerBackendError(
                    f"could not confirm removal of network {state.network_name!r}; "
                    "the handle is retained and its capacity slot stays held -- "
                    "call destroy() again once docker is reachable"
                )
            self._handles.pop(handle.handle_id, None)  # only now: container and network are confirmed gone
            if state.network_slot is not None:
                state.network_slot.limiter.release(state.network_slot)  # no await between the pop and this
            shutil.rmtree(state.workspace_dir, ignore_errors=True)

    async def inspect(self, handle: SandboxHandle) -> SandboxState:
        """Read-only by construction (D8) — only ever reads the local
        bookkeeping dict, the same shape as NamespaceBackend's own
        inspect(). Never calls anything capable of starting, restarting,
        or mutating a container."""
        state = self._handles.get(handle.handle_id)
        return state.state if state else SandboxState.PENDING

    # -- private helpers ---------------------------------------------

    async def _enforce_cancellation(self, state: _DockerRunState) -> None:
        """D7/D11 (§19.2). cancel() may land while `docker start` is still
        in flight, when its single `docker kill` finds a container that is
        not running yet and does nothing. Once cancel intent exists, keep
        killing until run() has finished with the container (run() cancels
        this task in a `finally`), so the workload cannot escape
        cancellation by starting afterwards. Costs nothing until a cancel
        is requested; never holds the handle lock, so it cannot serialize
        anything (D11)."""
        await state.cancel_event.wait()
        while True:
            with contextlib.suppress(OSError):
                await self._kill_container(state.container_id)
            await asyncio.sleep(_CANCEL_ENFORCE_INTERVAL_SEC)

    async def _container_ids_for(self, container_name: str) -> list[str] | None:
        """Ids of every container, in ANY state, carrying this run's
        `ocbrain.container_name` label (D4). Returns None -- not [] --
        when that could not be determined, so "nothing there" and "could
        not look" are never confused (D10)."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "ps",
                "-a",
                "-q",
                "--no-trunc",
                "--filter",
                f"label=ocbrain.container_name={container_name}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _stderr = await proc.communicate()
        except OSError:
            return None
        if proc.returncode != 0:
            return None
        return stdout.decode("utf-8", errors="replace").split()

    async def _remove_container(self, container_name: str) -> bool:
        """Removes the container by its backend-private name (which is
        known before any docker call, so this works even when create()
        was interrupted before an id came back) and returns True iff its
        absence is CONFIRMED afterwards. `docker rm`'s own exit status is
        deliberately not what decides that."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                container_name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await proc.wait()
        except OSError:
            pass  # not a decision point: confirmation below settles it
        return await self._container_ids_for(container_name) == []

    async def _run_unwind(self, unwind: Awaitable[None]) -> None:
        """Run a create()'s cleanup so that a further cancellation of the
        caller cannot cut it short. The cleanup runs as its own task and the
        caller waits for it; a cancel that arrives meanwhile is remembered and
        raised once the cleanup has finished, so no network, slot or container
        is left behind by a second cancel. The wait is bounded
        (``_UNWIND_WAIT_SEC``): if the daemon hangs, the caller stops waiting,
        the cleanup carries on in the background (held in
        ``_detached_unwinds``) and the cancel is raised. An exception of the
        cleanup itself propagates, as before."""
        task = asyncio.ensure_future(unwind)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _UNWIND_WAIT_SEC
        cancelled = False
        while not task.done():
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                await asyncio.wait({task}, timeout=remaining)
            except asyncio.CancelledError:
                cancelled = True
        if task.done():
            task.result()
        else:
            self._detached_unwinds.add(task)
            task.add_done_callback(self._detached_unwind_finished)
            emit_network_event(
                logging.ERROR,
                "sandbox_create_unwind_detached",
                owner=self._owner_id,
                note=f"the cleanup of a failed create() did not finish within {_UNWIND_WAIT_SEC:.0f}s and continues in the background",
            )
        if cancelled:
            raise asyncio.CancelledError

    def _detached_unwind_finished(self, task: asyncio.Task[None]) -> None:
        self._detached_unwinds.discard(task)
        if not task.cancelled() and task.exception() is not None:
            emit_network_event(
                logging.ERROR,
                "sandbox_create_unwind_failed",
                owner=self._owner_id,
                error=f"{type(task.exception()).__name__}: {task.exception()}",
            )

    async def _abort_create(
        self,
        *,
        container_name: str,
        proxy: AllowlistProxy | None,
        created_workspace: str | None,
        acquisition: _NetworkAcquisition | None = None,
    ) -> None:
        """Best-effort unwind of a create() that failed part-way (D10), in the
        reverse of the acquisition order: proxy, container, then (B11) the
        network, whose removal must be confirmed before its slot is released.
        Residual limit, stated rather than hidden: if the daemon is
        unreachable during this unwind itself, a container that was
        already created cannot be confirmed removed and has no handle to
        retain it in -- it stays enumerable through the
        `ocbrain.sandbox=true` label, which is what D4 put it there for.
        A network in the same position is recorded as stranded (slot held,
        removal retried by later creates), and carries the owner label the
        reaper uses."""
        if proxy is not None:
            proxy.stop()
        await self._remove_container(container_name)
        if acquisition is not None:
            await self._release_acquisition(acquisition, container_name=container_name)
        if created_workspace is not None:
            shutil.rmtree(created_workspace, ignore_errors=True)

    async def _kill_container(self, container_id: str) -> None:
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "kill",
            "--signal",
            "SIGKILL",
            container_id,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()

    async def _docker_inspect_format(self, container_id: str, fmt: str) -> str:
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "inspect",
            "--format",
            fmt,
            container_id,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _stderr = await proc.communicate()
        return stdout.decode("utf-8", errors="replace")

    async def _inspect_exit_code(self, container_id: str) -> int | None:
        out = (await self._docker_inspect_format(container_id, "{{.State.ExitCode}}")).strip()
        return int(out) if out.lstrip("-").isdigit() else None

    async def _inspect_oom_killed(self, container_id: str) -> bool:
        out = await self._docker_inspect_format(container_id, "{{.State.OOMKilled}}")
        return out.strip() == "true"

    async def _classify(self, state: _DockerRunState, exit_code: int | None) -> TerminationReason:
        """Addendum C1. Checks the container's own OOMKilled field FIRST,
        before looking at exit_code shape at all — exit code 137
        (SIGKILL) is produced by a genuine OOM kill AND by an ordinary
        cancel()/timeout kill, and the two are not distinguishable from
        the exit code alone (checklist's explicit forbidden shortcut:
        `if exit_code == 137: return RESOURCE_EXCEEDED`). Verified
        directly, independent of pytest (reconciliation §12): a real
        OOM gives OOMKilled=true/ExitCode=137; an ordinary SIGKILL gives
        OOMKilled=false/ExitCode=137 — same exit code, opposite flag,
        confirming exit code alone genuinely cannot carry this.

        Precedence is causal and fixed (D11, §19.1): OOM kill, then a
        requested cancel, then a requested destroy of this running handle
        (-> ERROR, whatever exit code the racing read saw), then a missing
        exit code (-> ERROR), then a normal completion."""
        if await self._inspect_oom_killed(state.container_id):
            return TerminationReason.RESOURCE_EXCEEDED
        if state.cancel_requested:
            return TerminationReason.CANCELLED
        if state.destroy_requested:
            # D11 (§19.1): destroy() killed the container this run was waiting on.
            # The exit code may be 137 (the read landed before the removal) or absent
            # (it landed after); the outcome is decided by the cause, not by timing.
            return TerminationReason.ERROR
        if exit_code is None:
            return TerminationReason.ERROR
        return TerminationReason.COMPLETED

    async def _collect_artifacts(self, state: _DockerRunState) -> ArtifactManifest:
        """Addendum D5. `docker cp` out to a host temp dir, then
        normalize/hash on the host side — never trusts a
        container-reported file list, and rejects (does not follow) any
        entry whose resolved real path escapes the copied root, so a
        symlink written inside the sandbox can't point the collector at
        an arbitrary host path. `docker cp`'s own behavior here is
        exercised in every real test run in reconciliation §§11-16.
        Adversarially targeted in §18 with absolute, relative, nested and
        directory symlinks and a FIFO: absolute/directory symlinks are
        rejected here by the containment check; a relative symlink that
        escapes makes `docker cp` itself refuse (`invalid symlink`), which
        yields an EMPTY manifest -- nothing escapes, but every artifact is
        lost silently (recorded in §18, not treated as a pass of anything
        beyond the no-escape invariant). Not attacked: extraction races,
        hard links, or workspace size."""
        tmp_root = tempfile.mkdtemp(prefix="ocbrain-docker-artifacts-")
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "cp",
                f"{state.container_id}:{_WORKSPACE_MOUNT}/.",
                tmp_root,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await proc.wait()
            if proc.returncode != 0:
                return ArtifactManifest()

            files: list[tuple[str, str, int]] = []
            real_root = os.path.realpath(tmp_root)
            for root, _dirs, names in os.walk(tmp_root, followlinks=False):
                for name in names:
                    path = os.path.join(root, name)
                    real_path = os.path.realpath(path)
                    if os.path.commonpath([real_root, real_path]) != real_root:
                        continue  # symlink resolves outside the copied root — reject
                    if not os.path.isfile(real_path):
                        # A FIFO/socket/device the sandbox created: opening it to
                        # hash it blocks (a FIFO with no writer blocks forever),
                        # and a synchronous open() here would stall the whole
                        # event loop. Only regular files are artifacts.
                        continue
                    try:
                        rel = os.path.relpath(path, tmp_root)
                        files.append((rel, _sha256_of(path), os.path.getsize(path)))
                    except OSError:
                        continue
            return ArtifactManifest(files=tuple(files))
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)
