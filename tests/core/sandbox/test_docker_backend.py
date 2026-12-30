"""tests/core/sandbox/test_docker_backend.py — Sandbox Fabric, DockerBackend
(DEBT-021).

Architecture Sources:
    core/sandbox/backends/docker_backend.py
    sandbox-fabric-dockerbackend-implementation-prompt.md (`d53b164`)
    sandbox-fabric-dockerbackend-implementation-prompt-addendum.md
    sandbox-fabric-dockerbackend-implementation-checklist.md

Two tiers here, gated differently on purpose:

  - Pure-logic tests (env construction, create-arg construction, the A5
    non-enforcement invariant, capabilities/admission) need no Docker
    daemon at all and run unconditionally below. These ARE real,
    executable verification, in exactly the kind of environment this
    file was written in — not aspirational.

  - Everything that needs an actual container (create/run/cancel/
    destroy/inspect against a live daemon) is individually decorated
    with `@_needs_docker` rather than gated by a single whole-file
    `pytestmark`. That is a deliberate, disclosed deviation from the
    base prompt's Phase 6 wording ("a `_docker_available()` guard...
    skip the whole file") — made so the pure-logic coverage above isn't
    needlessly skipped alongside tests that genuinely need a daemon.
    See the reconciliation doc's addendum for the full accounting.

    Every daemon-gated test below is currently SKIPPED, not passing, in
    every environment this has been run in so far (none has had a
    reachable Docker daemon). They are written to mirror
    NamespaceBackend's own adversarial suite where the mechanism
    allows, per Phase 6 — a representative subset, not yet the full
    one-for-one 28-item parity the checklist ultimately wants. That is
    explicitly left to the actual host-verification session, not
    attempted blind here (checklist B1: capabilities/passes are
    reported honestly, not assumed).
"""
import asyncio
import glob
import hashlib
import http.server
import ipaddress
import json
import sys
import os
import pathlib
import re
import shutil
import signal
import socket
import tempfile
import subprocess
import threading
import time
import uuid

import pytest

from core.sandbox.admission import check_admission
from core.sandbox.backends import docker_backend as _docker_backend_module
from core.sandbox.backends._net_proxy import AllowlistProxy
from core.sandbox.backends._sandbox_network import (
    BridgeIpv6Facts,
    Ipv6Sources,
    OwnerLease,
    lease_dir_for_daemon,
    validate_network_topology,
)
from core.sandbox.backends.docker_backend import (
    _SANDBOX_NETWORK_NAME,
    DockerBackend,
    DockerBackendCapacityError,
    DockerBackendError,
    DockerBackendIPv6RefusedError,
    _build_container_env,
    _build_create_args,
)
from core.sandbox.contracts import (
    SandboxHandle,
    SandboxPolicy,
    SandboxRequest,
    SandboxState,
    TerminationReason,
)


def _docker_available() -> bool:
    try:
        r = subprocess.run(["docker", "version"], capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False


_needs_docker = pytest.mark.skipif(
    not _docker_available(), reason="requires a reachable Docker daemon"
)


# B11: every networked create() now runs the section 8-10 guards first
# (IPv6, capacity, topology). The tests that need a networked sandbox for
# some OTHER property (tunnel, isolation, cleanup...) build their backend
# through `_networked_backend`, which injects an IPv6-off view of the host,
# a fixed capacity and a private lease directory, so they do not depend on
# the IPv6 configuration of whichever machine runs them and do not spend
# minutes probing the daemon's address pools once per test. The guards
# themselves are tested against the real procfs, the real probe and the real
# daemon in the "B11" section at the end of this file, never through this
# helper.
_STATE_DIR_HOLDER: list[str] = []


def _test_state_dir() -> str:
    if not _STATE_DIR_HOLDER:
        import atexit

        path = tempfile.mkdtemp(prefix="ocbrain-test-sbxstate-")
        atexit.register(shutil.rmtree, path, True)
        _STATE_DIR_HOLDER.append(path)
    return _STATE_DIR_HOLDER[0]


_OFF_SOURCES = Ipv6Sources(
    sysctl_net_present=lambda: True,
    ipv6_dir_present=lambda: False,
    read_disable_ipv6=lambda scope: "1",
)


def _no_ipv6_bridge_facts(bridge: str) -> BridgeIpv6Facts:
    return BridgeIpv6Facts(visible=True, procfs_readable=True, ipv6_stack=False, disable_ipv6=None)


async def _fixed_capacity() -> int:
    return 16


def _networked_backend(image_ref: str, **overrides: object) -> DockerBackend:
    kwargs: dict[str, object] = dict(
        ipv6_sources=_OFF_SOURCES,
        capacity_probe=_fixed_capacity,
        state_dir=_test_state_dir(),
        bridge_facts=_no_ipv6_bridge_facts,
    )
    # A host without registry access (the disposable VM) names a locally built
    # canary image here; unset, the pinned product image is used.
    local_canary = os.environ.get("OCBRAIN_TEST_CANARY_IMAGE")
    if local_canary:
        kwargs["canary_image"] = local_canary
    kwargs.update(overrides)
    return DockerBackend(image_ref=image_ref, **kwargs)  # type: ignore[arg-type]

_COMMON_ARGS = dict(
    container_name="t",
    request_id="req-test",
    image_digest="example/image@sha256:" + "a" * 64,
    command=("true",),
    env={},
    workspace_dir="/tmp/ws",
    read_only_paths=(),
    memory_limit_mb=64,
    max_pids=32,
)


# ======================================================================
# Pure-logic tests — no Docker daemon required. Run for real, right now.
# ======================================================================


def test_capabilities_reflect_exactly_the_evidence_backed_set():
    # Reconciliation §21 (B02): eight values, each with its own runtime
    # evidence — not "whatever Docker configuration implies". (NETWORK_
    # ALLOWLIST and NET_NAMESPACE were claimed as of §16 and withdrawn in
    # §17 / §17.8; NET_NAMESPACE alone was re-earned by TC-16 in B02 and
    # means namespace separation only, not network isolation.)
    from core.sandbox.contracts import SandboxCapability

    backend = DockerBackend(image_ref="example/image:tag")
    expected = frozenset(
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
    )
    assert backend.capabilities.supported == expected
    # Deliberately absent, each for a stated reason (see _CAPS's own
    # comment): USER_NAMESPACE (no userns-remap on this daemon),
    # SECCOMP (A9's bypass is real and unmitigated), NETWORK_DENY_DEFAULT
    # (admission.py never actually consults it), NETWORK_ALLOWLIST
    # (WITHDRAWN, §17: one sandbox can use another's egress proxy; it
    # stays withdrawn — B02 re-earned NET_NAMESPACE alone).
    for absent in (
        SandboxCapability.USER_NAMESPACE,
        SandboxCapability.SECCOMP,
        SandboxCapability.NETWORK_DENY_DEFAULT,
        SandboxCapability.NETWORK_ALLOWLIST,
    ):
        assert absent not in backend.capabilities.supported


def test_admission_boundary_admits_a_realistic_request_now():
    # What used to be test_empty_capabilities_means_admission_gate_
    # rejects_everything, updated because the premise changed: capabilities
    # is no longer empty, so this is the opposite claim, checked against
    # the real, unmodified check_admission() (addendum B3) — not
    # reimplemented here.
    backend = DockerBackend(image_ref="example/image:tag")
    policy = SandboxPolicy(workspace_dir="/tmp/whatever")
    request = SandboxRequest(command=("echo", "hi"), policy=policy)
    decision = check_admission(request, backend.capabilities)
    assert decision.allowed is True


def test_admission_boundary_rejects_a_networked_request_because_the_claim_is_withdrawn():
    # Expected result CHANGED (was: admitted) because the contract changed:
    # NETWORK_ALLOWLIST was withdrawn in reconciliation §17 after a
    # concurrent A/B test showed one sandbox using another's egress proxy.
    # Fail-closed: a request naming allowed_hosts must be rejected at
    # admission, by the real, unmodified check_admission() (addendum B3).
    backend = DockerBackend(image_ref="example/image:tag")
    policy = SandboxPolicy(workspace_dir="/tmp/whatever", allowed_hosts=("example.com",))
    request = SandboxRequest(command=("echo", "hi"), policy=policy)
    decision = check_admission(request, backend.capabilities)
    assert decision.allowed is False
    assert "allowed_hosts" in decision.reason


def test_admission_boundary_rejects_when_a_required_capability_is_missing():
    # The negative half of the same boundary: an otherwise-identical
    # capability set missing just CGROUP_PIDS must still be rejected —
    # proves the admitted cases above aren't admitted unconditionally.
    from core.sandbox.contracts import RuntimeCapabilities, SandboxCapability

    incomplete = RuntimeCapabilities(
        backend_name="docker",
        supported=frozenset(
            {SandboxCapability.FILESYSTEM_JAIL, SandboxCapability.CGROUP_MEMORY}
        ),
    )
    policy = SandboxPolicy(workspace_dir="/tmp/whatever")
    request = SandboxRequest(command=("echo", "hi"), policy=policy)
    decision = check_admission(request, incomplete)
    assert decision.allowed is False


def test_constructor_requires_an_image_reference():
    # A3 — backend-private config, fails at construction, not silently
    # deferred to the first create() call.
    prior = os.environ.pop("OCBRAIN_SANDBOX_DOCKER_IMAGE", None)
    try:
        with pytest.raises(ValueError):
            DockerBackend()
    finally:
        if prior is not None:
            os.environ["OCBRAIN_SANDBOX_DOCKER_IMAGE"] = prior


def test_sandbox_request_has_no_image_field():
    # A3's other half: callers cannot inject an image via the public
    # request type at all — there is no field to set.
    assert not hasattr(SandboxRequest, "image")
    policy = SandboxPolicy(workspace_dir="/tmp/whatever")
    request = SandboxRequest(command=("true",), policy=policy)
    assert not hasattr(request, "image")


def test_build_container_env_is_not_full_host_inheritance():
    # A4 — explicit minimal base + request.env, deliberately NOT
    # dict(os.environ) the way NamespaceBackend's own precedent is.
    env = _build_container_env({"FOO": "bar"}, base_env={"PATH": "/bin"})
    assert env == {"PATH": "/bin", "FOO": "bar"}


def test_build_container_env_forces_proxy_after_request_env_in_allowlist_mode():
    # A4's actual invariant: request.env's own HTTP_PROXY must not win
    # once a proxy is enforced.
    env = _build_container_env(
        {"HTTP_PROXY": "http://attacker.example:1"},
        base_env={},
        proxy_url="http://127.0.0.1:9999",
    )
    assert env["HTTP_PROXY"] == "http://127.0.0.1:9999"
    assert env["http_proxy"] == "http://127.0.0.1:9999"
    assert env["HTTPS_PROXY"] == "http://127.0.0.1:9999"
    assert env["https_proxy"] == "http://127.0.0.1:9999"


def test_build_container_env_no_proxy_forcing_outside_allowlist_mode():
    env = _build_container_env(
        {"HTTP_PROXY": "http://whatever.example:1"}, base_env={}, proxy_url=None
    )
    assert env["HTTP_PROXY"] == "http://whatever.example:1"  # untouched — no proxy in play


def test_create_args_never_include_privileged_or_host_namespaces():
    # A6, construction-time half of the gate only: proves the ARGUMENT
    # LIST never asks for any of these. Does NOT prove Docker's daemon
    # actually honors it at runtime — that needs `docker inspect` on a
    # live container (see the daemon-gated tests below).
    args = _build_create_args(**_COMMON_ARGS)
    assert "--privileged" not in args
    assert "--cap-add" not in args
    assert "--device" not in args
    for flag in ("--pid=host", "--ipc=host", "--uts=host", "--network=host"):
        assert flag not in args
    assert "--read-only" in args
    idx = args.index("--security-opt")
    assert args[idx + 1] == "no-new-privileges"


def test_create_args_ignores_allowed_imports():
    # A5's decision, proven structurally: allowed_imports isn't even a
    # parameter of _build_create_args, so two otherwise-identical
    # policies differing only in allowed_imports produce byte-identical
    # args. Forbidden shortcut this avoids: Docker-only cosmetic
    # filtering that looks like enforcement without restricting anything.
    args_a = _build_create_args(**_COMMON_ARGS)
    args_b = _build_create_args(**_COMMON_ARGS)
    assert args_a == args_b


def test_create_args_maps_read_only_paths_as_ro_binds():
    args = _build_create_args(**{**_COMMON_ARGS, "read_only_paths": ("/data/ref",)})
    assert "/data/ref:/data/ref:ro" in args


def test_create_args_workspace_is_the_writable_mount():
    args = _build_create_args(**_COMMON_ARGS)
    assert f"{_COMMON_ARGS['workspace_dir']}:/workspace:rw" in args


def test_create_args_names_and_labels_for_cleanup():
    # D4 — identity/cleanup lives in Docker's own name+label, not a new
    # SandboxHandle field (D12).
    args = _build_create_args(**_COMMON_ARGS)
    assert "--name" in args
    assert args[args.index("--name") + 1] == "t"
    assert "ocbrain.sandbox=true" in args


def test_no_new_contracts_py_enum_members_added():
    # D12: every value _CAPS claims already existed in SandboxCapability
    # before this work — the claimed set grew, but no new enum member
    # was added to earn it (checked against the live enum, not a
    # hardcoded copy of it).
    from core.sandbox.contracts import SandboxCapability

    backend = DockerBackend(image_ref="example/image:tag")
    assert backend.capabilities.supported.issubset(set(SandboxCapability))
    assert len(backend.capabilities.supported) == 8


def test_a1_network_allowlist_requires_net_namespace_currently_holds():
    # A1 — NETWORK_ALLOWLIST is withdrawn (reconciliation §17), so this
    # holds trivially: nothing is claimed that needs the pairing. (Its
    # prerequisite, NET_NAMESPACE, has been claimed again since B02, §21,
    # on namespace-separation evidence only; that does not change this.)
    # The mechanism itself is unchanged and stays enforced at import
    # time. Real value is
    # test_a1_invariant_actually_fires_when_violated below: a
    # fail-closed check that's never observed firing isn't actually
    # verified.
    from core.sandbox.backends.docker_backend import _check_a1_paired_capability_invariant

    backend = DockerBackend(image_ref="example/image:tag")
    _check_a1_paired_capability_invariant(backend.capabilities)  # must not raise


def test_a1_invariant_actually_fires_when_violated():
    # A1's whole point, proven directly: claiming NETWORK_ALLOWLIST
    # without NET_NAMESPACE must be rejected, not silently accepted.
    from core.sandbox.backends.docker_backend import _check_a1_paired_capability_invariant
    from core.sandbox.contracts import RuntimeCapabilities, SandboxCapability

    bad = RuntimeCapabilities(
        backend_name="docker", supported=frozenset({SandboxCapability.NETWORK_ALLOWLIST})
    )
    with pytest.raises(AssertionError):
        _check_a1_paired_capability_invariant(bad)


def test_a1_net_namespace_alone_is_fine():
    # NET_NAMESPACE without NETWORK_ALLOWLIST is a legitimate
    # intermediate state — it is the state DockerBackend is in since B02
    # (reconciliation §21) — A1 only constrains the NETWORK_ALLOWLIST
    # direction.
    from core.sandbox.backends.docker_backend import _check_a1_paired_capability_invariant
    from core.sandbox.contracts import RuntimeCapabilities, SandboxCapability

    ok = RuntimeCapabilities(
        backend_name="docker", supported=frozenset({SandboxCapability.NET_NAMESPACE})
    )
    _check_a1_paired_capability_invariant(ok)  # must not raise


# ======================================================================
# Daemon-dependent tests — each individually skipped in every
# environment this has been run in so far. Representative subset, not
# yet full parity with NamespaceBackend's adversarial suite (Phase 6) —
# left to the actual host-verification session.
# ======================================================================


@pytest.fixture
def backend():
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    return _networked_backend(image)


@_needs_docker
@pytest.mark.asyncio
async def test_echo_hello_runs_and_returns_output(backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("echo", "Hello"), policy=policy)
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
        assert result.termination_reason == TerminationReason.COMPLETED
        assert "Hello" in result.stdout
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_root_filesystem_is_read_only(backend, tmp_path):
    # D3 — a write outside the workspace mount must fail.
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sh", "-c", "echo x > /etc/should-fail"), policy=policy)
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
        assert result.exit_code != 0
    finally:
        await backend.destroy(handle)


# The grandchild's heartbeat is written ATOMICALLY (temp file, then rename). A bare
# `date > heartbeat` truncates the file before writing it, so a host-side read can
# land in that gap and see an empty file (measured at about 0.8% of reads), which made
# the D7 tests flaky. A rename replaces the file in one step, so a reader sees the
# previous value or the new one, never an empty file.
_HEARTBEAT_LOOP = (
    "while true; do date +%s%N > /workspace/.heartbeat.tmp "
    "&& mv -f /workspace/.heartbeat.tmp /workspace/heartbeat; sleep 0.2; done"
)


@_needs_docker
@pytest.mark.asyncio
async def test_cancel_kills_full_process_tree(backend, tmp_path):
    # D7 — the specific failure mode this must NOT reproduce: a child or
    # grandchild surviving because only the top-level process was
    # signaled. Spawns a background grandchild that writes a heartbeat
    # file every 0.2s; after cancel(), the heartbeat must stop advancing.
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30)
    script = f"sh -c '(sh -c \"{_HEARTBEAT_LOOP}\" &) ; sleep 30'"
    request = SandboxRequest(command=("sh", "-c", script), policy=policy)
    handle = await backend.create(request)
    import asyncio

    run_task = asyncio.ensure_future(backend.run(handle, request))
    heartbeat_path = tmp_path / "heartbeat"
    # Wait for the grandchild itself instead of assuming a `docker start`
    # latency (a fixed sleep made this pass vacuously when the grandchild
    # never started, and fail when the daemon was merely slow -- §19.2).
    for _ in range(300):
        if heartbeat_path.exists():
            break
        await asyncio.sleep(0.05)
    assert heartbeat_path.exists(), "vacuous: the grandchild never started"
    await backend.cancel(handle)
    # cancel() does not wait for the kill to land (and must not); run() ends when it has.
    await asyncio.wait_for(run_task, timeout=15)
    reading_1 = heartbeat_path.read_text() if heartbeat_path.exists() else None
    await asyncio.sleep(1.0)
    reading_2 = heartbeat_path.read_text() if heartbeat_path.exists() else None
    run_task.cancel()
    await backend.destroy(handle)
    assert reading_1 == reading_2  # no descendant still writing after cancel()


@_needs_docker
@pytest.mark.asyncio
async def test_oom_kill_reported_as_resource_exceeded_not_inferred_from_exit_code(backend, tmp_path):
    # C1 — must come from State.OOMKilled, not from exit_code == 137
    # alone (a cancel() also produces 137).
    policy = SandboxPolicy(workspace_dir=str(tmp_path), memory_limit_mb=16, timeout_sec=15)
    request = SandboxRequest(
        command=("sh", "-c", "python3 -c \"'x'*10**9\" 2>/dev/null || : $(yes | head -c 200000000)"),
        policy=policy,
    )
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
        assert result.termination_reason == TerminationReason.RESOURCE_EXCEEDED
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_artifacts_collected_with_real_sha256(backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sh", "-c", "echo hi > out.txt"), policy=policy)
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
        names = [f[0] for f in result.artifacts.files]
        assert "out.txt" in names
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_double_destroy_is_idempotent(backend, tmp_path):
    # D6 — double-destroy must not raise.
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("true",), policy=policy)
    handle = await backend.create(request)
    await backend.destroy(handle)
    await backend.destroy(handle)  # must not raise


@_needs_docker
@pytest.mark.asyncio
async def test_inspect_is_side_effect_free(backend, tmp_path):
    # D8 — repeated inspect() calls must not start/restart/alter state.
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("true",), policy=policy)
    handle = await backend.create(request)
    try:
        s1 = await backend.inspect(handle)
        s2 = await backend.inspect(handle)
        s3 = await backend.inspect(handle)
        assert s1 == s2 == s3
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_two_concurrent_sandboxes_do_not_collide(tmp_path):
    # D4 — distinct container names/handles under real concurrency.
    import asyncio

    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    b1, b2 = DockerBackend(image_ref=image), DockerBackend(image_ref=image)
    p1 = SandboxPolicy(workspace_dir=str(tmp_path / "a"))
    p2 = SandboxPolicy(workspace_dir=str(tmp_path / "b"))
    r1 = SandboxRequest(command=("true",), policy=p1)
    r2 = SandboxRequest(command=("true",), policy=p2)
    h1, h2 = await asyncio.gather(b1.create(r1), b2.create(r2))
    try:
        assert h1.handle_id != h2.handle_id
    finally:
        await asyncio.gather(b1.destroy(h1), b2.destroy(h2))


# ======================================================================
# A2 — MOUNT/PID/UTS_NAMESPACE have no defined gate in the base prompt;
# these are that gate, tested directly against a real container rather
# than inferred from HostConfig (the addendum's own wording: "container
# doesn't share the host mount namespace; can't see or signal host
# PIDs; hostname/domainname changes stay container-local").
# ======================================================================


def _host_root_prefix() -> list[str]:
    """The argv prefix that runs a command with root privileges on the HOST: ``[]`` for root, else ``sudo -n``.

    The A2 mount test must create a mount in the host's own mount namespace, which needs
    CAP_SYS_ADMIN.  A hosted GitHub runner job is a non-root user with passwordless sudo, where a
    bare ``mount`` fails ("must be superuser to use mount").  If neither root nor passwordless sudo
    is available the precondition FAILS the test with a message that says so; it is never turned
    into a skip, because that would let the test pass without having tested anything.
    """
    if os.geteuid() == 0:
        return []
    try:
        probe = subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        pytest.fail(f"the host-mount precondition is unmet: not root and `sudo -n` is unusable ({exc!r})")
    if probe.returncode != 0:
        pytest.fail("the host-mount precondition is unmet: not root and passwordless `sudo -n` is refused")
    return ["sudo", "-n"]


@_needs_docker
@pytest.mark.asyncio
async def test_a2_mount_namespace_does_not_see_a_host_mount_created_after_start(backend, tmp_path):
    host_root = _host_root_prefix()  # checked first, so an unmet precondition leaks no container
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sleep", "10"), policy=policy)
    handle = await backend.create(request)
    container_id = backend._handles[handle.handle_id].container_id
    subprocess.run(["docker", "start", container_id], check=True, capture_output=True)
    mount_point = "/tmp/a2-pytest-host-only-mount"
    try:
        subprocess.run(["mkdir", "-p", mount_point], check=True)
        subprocess.run([*host_root, "mount", "-t", "tmpfs", "tmpfs", mount_point], check=True)
        # The host really has the mount (otherwise the assertion below would be vacuous).
        host_mounts = pathlib.Path("/proc/self/mountinfo").read_text(encoding="utf-8")
        assert "a2-pytest-host-only-mount" in host_mounts
        out = subprocess.run(
            ["docker", "exec", container_id, "cat", "/proc/self/mountinfo"],
            capture_output=True, text=True,
        )
        assert out.returncode == 0 and out.stdout, "the container's mountinfo must be readable"
        assert "a2-pytest-host-only-mount" not in out.stdout
    finally:
        subprocess.run([*host_root, "umount", mount_point], check=False)
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_a2_pid_namespace_cannot_signal_or_see_a_real_host_pid(backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sleep", "10"), policy=policy)
    handle = await backend.create(request)
    container_id = backend._handles[handle.handle_id].container_id
    subprocess.run(["docker", "start", container_id], check=True, capture_output=True)
    host_proc = subprocess.Popen(["sleep", "30"])
    try:
        result = subprocess.run(
            ["docker", "exec", container_id, "sh", "-c", f"kill -0 {host_proc.pid}"],
            capture_output=True, text=True,
        )
        assert result.returncode != 0  # the host PID does not resolve inside the container
        ls_out = subprocess.run(
            ["docker", "exec", container_id, "sh", "-c", f"ls /proc | grep -c '^{host_proc.pid}$' || true"],
            capture_output=True, text=True,
        )
        assert ls_out.stdout.strip() == "0"
    finally:
        host_proc.kill()
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_a2_uts_namespace_container_hostname_is_independent_of_host(backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sleep", "10"), policy=policy)
    handle = await backend.create(request)
    container_id = backend._handles[handle.handle_id].container_id
    subprocess.run(["docker", "start", container_id], check=True, capture_output=True)
    try:
        host_hostname = subprocess.run(["hostname"], capture_output=True, text=True).stdout.strip()
        container_hostname = subprocess.run(
            ["docker", "exec", container_id, "hostname"], capture_output=True, text=True
        ).stdout.strip()
        assert container_hostname != host_hostname
        assert container_hostname == container_id[:12]  # Docker's default: short container ID
        # And: no CAP_SYS_ADMIN inside means it can't even attempt to
        # change it at runtime either — a stronger property than A2
        # strictly asks for, but directly a consequence of A6.
        change_attempt = subprocess.run(
            ["docker", "exec", container_id, "hostname", "should-not-be-settable"],
            capture_output=True, text=True,
        )
        assert change_attempt.returncode != 0
    finally:
        await backend.destroy(handle)


# ======================================================================
# B02 / TC-16 — NET_NAMESPACE, gate G2 (master specification §14, §16 B02;
# reconciliation §17.8 set the requirement and §21 records the evidence).
#
# What this gate proves, and ONLY this: every sandbox the backend creates
# runs in a network namespace of its own, different from the host's and
# from every other sandbox running at the same time. It is NOT evidence
# that a sandbox is isolated from the host or from its siblings: sandboxes
# with allowed_hosts shared ONE bridge network when this gate was written
# (B11 gave each its own; per-sandbox egress is still not demonstrated:
# B12/B13), reach the host's gateway and
# can use each other's proxies (DEBT-039, DEBT-040), and the B01 contract
# suite (test_network_isolation_contract.py) stays red for exactly that.
# Passing this gate re-earns NET_NAMESPACE alone; it does not resurrect
# NETWORK_ALLOWLIST or C2, and an allowed_hosts request is still rejected
# at admission.
#
# Two independent observers read each sandbox's namespace identity
# (`net:[<inode>]`): the sandbox itself (`readlink /proc/self/ns/net`
# through `docker exec`) and the host's /proc/<container pid>/ns/net. A
# control makes the probe prove it can see sameness: a container started
# with `--network host` must report the host's identity. The host's own
# identity is read from this process, from pid 1 and from dockerd, every one
# that is readable.
#
# Nothing in this section pulls an image (addendum A3: the backend's image
# is a local, digest-resolved artifact, never fetched implicitly). The
# `--network host` control runs with `--pull never` and first asserts that
# the image is already present locally, so a missing image is a loud
# harness failure with an explicit message, not a silent network fetch
# (`docker run` pulls a missing image by default).
# ======================================================================

_NETNS_IDENTITY = re.compile(r"^net:\[\d+\]$")


def _netns_link(path: str) -> str | None:
    """The identity (`net:[<inode>]`) behind a /proc/<pid>/ns/net link, or
    None when it cannot be read from this process."""
    try:
        return os.readlink(path)
    except OSError:
        return None


def _host_netns_identities() -> dict[str, str]:
    """Every reading of the HOST's network namespace this process can make,
    by source. Never empty on a normal host: this process's own is always
    readable."""
    found: dict[str, str] = {}
    sources = {"this test process": "/proc/self/ns/net", "pid 1": "/proc/1/ns/net"}
    try:
        pids = subprocess.run(
            ["pgrep", "-x", "dockerd"], capture_output=True, text=True, timeout=5
        ).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        pids = []
    if pids:
        sources["dockerd"] = f"/proc/{pids[0]}/ns/net"
    for name, path in sources.items():
        identity = _netns_link(path)
        if identity is not None:
            found[name] = identity
    return found


def _netns_inside(container: str) -> str:
    """What the sandbox itself reports for its own network namespace."""
    r = subprocess.run(
        ["docker", "exec", container, "readlink", "/proc/self/ns/net"],
        capture_output=True, text=True, timeout=30,
    )
    identity = r.stdout.strip()
    assert r.returncode == 0 and _NETNS_IDENTITY.match(identity), (
        f"harness: the in-sandbox probe did not report a network namespace "
        f"(exit {r.returncode}, stdout {r.stdout!r}, stderr {r.stderr!r}); "
        f"the test image needs `readlink`"
    )
    return identity


def _require_local_image(image: str) -> None:
    """TC-16 never pulls: the image must already be present locally."""
    r = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0 and r.stdout.strip(), (
        f"harness: the image {image!r} is not present locally and TC-16 never pulls "
        f"images (addendum A3); load or build it first "
        f"(inspect exit {r.returncode}, stderr {r.stderr.strip()!r})"
    )


def _netns_of_host_network_container(image: str) -> str:
    """What a container that IS in the host's network namespace reports
    (Docker's own `--network host`): the control for the probe. Never pulls
    (`--pull never`, after an explicit local-presence check)."""
    _require_local_image(image)
    name = f"b02-tc16-host-{uuid.uuid4().hex[:8]}"
    try:
        r = subprocess.run(
            ["docker", "run", "--pull", "never", "--rm", "--name", name, "--network", "host",
             "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
             image, "readlink", "/proc/self/ns/net"],
            capture_output=True, text=True, timeout=60,
        )
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
    identity = r.stdout.strip()
    assert r.returncode == 0 and _NETNS_IDENTITY.match(identity), (
        f"harness: the host-network control container did not report a namespace "
        f"(exit {r.returncode}, stdout {r.stdout!r}, stderr {r.stderr!r})"
    )
    return identity


@_needs_docker
def test_tc16_the_probe_reports_the_hosts_identity_for_a_host_network_container():
    # The control behind TC-16: if this probe could not tell "same as the
    # host" from "different", "differs from the host" would prove nothing.
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    host = _host_netns_identities()
    assert host, "harness: no host network namespace identity is readable from this process"
    reported = _netns_of_host_network_container(image)
    assert reported in host.values(), (
        f"the --network host control reported {reported}, which matches none of the host "
        f"readings {host}: the probe cannot be related to the host, so TC-16 cannot be trusted"
    )


@_needs_docker
@pytest.mark.asyncio
async def test_tc16_every_concurrent_sandbox_has_a_network_namespace_of_its_own(backend, tmp_path):
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    host = _host_netns_identities()
    assert host, "harness: no host network namespace identity is readable from this process"
    # Two sandboxes without network (`--network none`) and two with
    # allowed_hosts (each on a network of its own since B11): the claim must hold for both
    # shapes, and among all four at once. The names never resolve and are
    # never dialed (hermetic); the proxy each networked sandbox starts only
    # listens on the gateway.
    specs = (
        ("no_network_a", ()),
        ("no_network_b", ()),
        ("networked_a", ("tc16-a.invalid",)),
        ("networked_b", ("tc16-b.invalid",)),
    )
    requests = [
        SandboxRequest(
            command=("sleep", "120"),
            policy=SandboxPolicy(workspace_dir=str(tmp_path / label), allowed_hosts=hosts),
        )
        for label, hosts in specs
    ]
    results = await asyncio.gather(*(backend.create(r) for r in requests), return_exceptions=True)
    handles = [r for r in results if isinstance(r, SandboxHandle)]
    try:
        failures = [r for r in results if isinstance(r, BaseException)]
        assert not failures, f"harness: create() failed for {len(failures)} of {len(requests)}: {failures}"
        container_ids = [backend._handles[h.handle_id].container_id for h in handles]
        for cid in container_ids:
            subprocess.run(["docker", "start", cid], check=True, capture_output=True)

        def running_pid(cid: str) -> int:
            out = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Running}} {{.State.Pid}}", cid],
                capture_output=True, text=True, timeout=30,
            ).stdout.split()
            assert out and out[0] == "true" and int(out[1]) > 0, (
                f"harness: container {cid[:12]} is not running (inspect said {out})"
            )
            return int(out[1])

        pids = {label: running_pid(cid) for (label, _), cid in zip(specs, container_ids)}
        inside = {label: _netns_inside(cid) for (label, _), cid in zip(specs, container_ids)}
        # The second observer: the host's own view of the container's init
        # process. Where this process can read it, the two must agree.
        outside = {label: _netns_link(f"/proc/{pid}/ns/net") for label, pid in pids.items()}
        for label, seen in outside.items():
            if seen is not None:
                assert seen == inside[label], (
                    f"the two observers disagree for {label}: the sandbox reports "
                    f"{inside[label]}, the host reads {seen}"
                )
        # Every sandbox was still running (same init pid) after all probes:
        # the comparison was between simultaneously live namespaces.
        for (label, _), cid in zip(specs, container_ids):
            assert running_pid(cid) == pids[label]

        reference = _netns_of_host_network_container(image)
        assert reference in host.values(), (
            f"harness: the --network host control reported {reference}, matching none of "
            f"the host readings {host}"
        )
        for label, identity in inside.items():
            for source, host_identity in {**host, "a --network host container": reference}.items():
                assert identity != host_identity, (
                    f"sandbox {label} is in the host's network namespace ({identity}, "
                    f"the same as {source})"
                )
        assert len(set(inside.values())) == len(inside), (
            f"concurrently running sandboxes share a network namespace: {inside}"
        )
    finally:
        await asyncio.gather(*(backend.destroy(h) for h in handles), return_exceptions=True)


def test_tc16_net_namespace_alone_does_not_admit_a_networked_request():
    # The separation rule (reconciliation §17.8): NET_NAMESPACE is claimed,
    # NETWORK_ALLOWLIST is still withdrawn, so an allowed_hosts request is
    # rejected by the real, unmodified check_admission() on the
    # NETWORK_ALLOWLIST check (not on the "cannot isolate network at all"
    # one it used to fail first). TC-16 re-earns the namespace claim only.
    from core.sandbox.contracts import SandboxCapability

    backend = DockerBackend(image_ref="example/image:tag")
    assert SandboxCapability.NET_NAMESPACE in backend.capabilities.supported
    assert SandboxCapability.NETWORK_ALLOWLIST not in backend.capabilities.supported
    policy = SandboxPolicy(workspace_dir="/tmp/whatever", allowed_hosts=("example.com",))
    decision = check_admission(SandboxRequest(command=("echo", "hi"), policy=policy), backend.capabilities)
    assert decision.allowed is False
    assert "does not enforce" in decision.reason
    assert "cannot isolate network at all" not in decision.reason


# ======================================================================
# A9/C3 — the AF_VSOCK `socketcall` bypass, as a required security
# assertion (H-D12, H-D14). The test used to characterise the bypass
# ("open when no LSM is active"); it now requires verified mitigation,
# so it FAILS wherever the container's deny rule cannot be verified, and
# that is by design: a merge gate must not turn green because its
# required security property is hard to verify.
#
# What "verified" means is defined and implemented in
# scripts/ci_a9_verifier.py (spec 4A, H-D13): four runs of one 32-bit
# static probe in the product's own `docker create` argv (S, the control
# C that differs only by removing the LSM, and the baselines B1/B2), and
# a classification that is a pure function of the observations. This
# test only wires the product's argv into that method, writes the
# evidence record BEFORE asserting (so a failing run still leaves its
# evidence), and asserts MITIGATION_VERIFIED. It has no skip: a missing
# Docker daemon, compiler or 32-bit execution is an INFRASTRUCTURE_ERROR
# record and a red test, never a pass-by-skip (H-R2-1).
# ======================================================================


def _a9_record_path(tmp_path) -> pathlib.Path:
    """Where the evidence record goes: CI sets OCBRAIN_A9_OBSERVATION_PATH
    so the artifact step can find it; a local run keeps it in tmp_path."""
    configured = os.environ.get("OCBRAIN_A9_OBSERVATION_PATH")
    return pathlib.Path(configured) if configured else tmp_path / "a9-observation.json"


@pytest.mark.asyncio
async def test_a9_af_vsock_socketcall_bypass_is_mitigated_by_the_container_deny_rule(tmp_path):
    """Requires `MITIGATION_VERIFIED` from the H-D13 method, on this host,
    for the image CI actually uses (`_closeout_image()`), through the
    argv `DockerBackend` actually builds. AF_VSOCK=40, SOCK_STREAM=1; see
    docker_backend.py's `_lsm_active()` docstring for why a seccomp
    profile cannot close the 32-bit `socketcall` path and only an LSM
    hook (`security_socket_create`) does.

    Not asserted: that `_lsm_active()` is true or false (that helper only
    reports presence and is not consulted here), or anything about a
    host other than the one this ran on. A pass is a measurement of this
    host at this time, with the evidence in the record.
    """
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "scripts"))
    import ci_a9_verifier as a9
    from core.sandbox.backends.docker_backend import _build_container_env, _build_create_args

    image_ref = _closeout_image()
    probe_dir = tmp_path / "probe"
    workspace = tmp_path / "workspace"
    probe_dir.mkdir()
    workspace.mkdir()

    # The product pins containers to a resolved digest; do the same. If resolution fails the
    # runs below fail too and are recorded as an infrastructure error; the cause is kept and
    # reported in the assertion message, not swallowed.
    resolve_error = None
    try:
        image_digest = await DockerBackend(image_ref=image_ref)._resolve_image_digest()
    except Exception as exc:  # noqa: BLE001 - recorded and reported below, never ignored
        image_digest, resolve_error = image_ref, f"{type(exc).__name__}: {exc}"

    def product_argv(container_name, command):
        return _build_create_args(
            container_name=container_name,
            request_id="a9-observation",
            image_digest=image_digest,
            command=command,
            env=_build_container_env({}),
            workspace_dir=str(workspace),
            read_only_paths=(str(probe_dir),),
            memory_limit_mb=256,
            max_pids=64,
        )

    # collect() runs blocking subprocesses: keep them off the event loop.
    observations, invocation_id = await asyncio.to_thread(
        a9.collect, a9.subprocess_runner, argv_builder=product_argv, image_ref=image_ref, workdir=probe_dir
    )
    record = a9.build_record(observations, invocation_id=invocation_id, image_ref=image_ref)
    out = _a9_record_path(tmp_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    problems = a9.validate_record(record, expect_invocation_id=invocation_id)
    assert not problems, f"the A9 evidence record is invalid: {problems} (record: {out})"
    detail = (
        f"A9 classification {record['classification']} ({', '.join(record['reasons']) or 'no reason'}); "
        f"lsm_backend={record['lsm_backend']}, deny_rule={record['deny_rule']}; "
        f"image resolution error: {resolve_error}; record: {out}"
    )
    assert record["classification"] == a9.MITIGATION_VERIFIED, detail


# ======================================================================
# C2 — the network gate's real bypass paths, against the actual
# isolated network create() builds for each networked sandbox (B11: an
# --internal Docker network of its own, ICC disabled), not the "bridge"
# placeholder.
#
# Hermetic by design (ruling of October 8 2026; master specification,
# "Hermeticity rule"): a test that needs an upstream starts a
# deterministic host-local loopback server and allowlists that address.
# It never resolves or dials an external name, so its verdict cannot
# depend on the test host's DNS or egress layer (study finding F10). The
# tests below that still mention example.com / example.org only use them
# as names: an allowlist entry that is never dialed, or a request the
# proxy must reject with 403 before it dials anything.
# ======================================================================


@pytest.fixture
def net_backend():
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    return _networked_backend(image)


class _RecordingUpstream:
    """A real HTTP server on the host's loopback that records every request
    target it receives and answers `upstream-saw:<target>`. It is the
    deterministic stand-in for "the real server" in the C2 tunnel test: the
    AllowlistProxy runs on the host, so it can dial this loopback address,
    and the recorded requests prove that the bytes really crossed the
    tunnel (a proxy that fabricated a 200 would leave `requests` empty)."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        seen = self.requests

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                seen.append(self.path)
                body = f"upstream-saw:{self.path}".encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port: int = self._server.server_port
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


@pytest.fixture
def loopback_upstream():
    upstream = _RecordingUpstream()
    upstream.start()
    try:
        yield upstream
    finally:
        upstream.close()


@pytest.fixture
def no_name_resolution(monkeypatch):
    """Make the hermeticity of a test enforced rather than assumed: any
    attempt, in this process (the AllowlistProxy runs here, in threads), to
    resolve a non-numeric host name fails like a dead resolver and is
    recorded. The returned list must be empty at the end of the test."""
    attempts: list[str] = []
    real_getaddrinfo = socket.getaddrinfo

    def guarded(host, *args, **kwargs):
        name = host.decode("ascii", "replace") if isinstance(host, bytes) else host
        if name not in (None, ""):
            try:
                ipaddress.ip_address(name)
            except ValueError:
                attempts.append(name)
                raise socket.gaierror(socket.EAI_NONAME, "name resolution is disabled by this test")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", guarded)
    return attempts


# Runs inside the sandbox. Opens a CONNECT tunnel through the proxy named by
# the sandbox's own HTTPS_PROXY (so the proxy wiring is exercised too), then
# sends one real HTTP request through the tunnel and reads the answer to EOF
# (never a single recv()).
_C2_TUNNEL_PROBE = """
import os, socket, sys, urllib.parse
host, port, path = sys.argv[1], sys.argv[2], sys.argv[3]
proxy = urllib.parse.urlsplit(os.environ["HTTPS_PROXY"])
s = socket.create_connection((proxy.hostname, proxy.port), timeout=8)
s.sendall(f"CONNECT {host}:{port} HTTP/1.1\\r\\nHost: {host}:{port}\\r\\n\\r\\n".encode())
head = b""
while b"\\r\\n\\r\\n" not in head:
    chunk = s.recv(4096)
    if not chunk:
        break
    head += chunk
status = head.split(b"\\r\\n", 1)[0].decode("latin-1")
if " 200 " not in status:
    print("TUNNEL_FAILED", status)
    sys.exit(0)
s.sendall(f"GET {path} HTTP/1.1\\r\\nHost: {host}:{port}\\r\\nConnection: close\\r\\n\\r\\n".encode())
buf = b""
while True:
    chunk = s.recv(4096)
    if not chunk:
        break
    buf += chunk
print("OK", buf.split(b"\\r\\n", 1)[0].decode("latin-1"), buf.split(b"\\r\\n\\r\\n", 1)[-1].decode("latin-1"))
"""


@_needs_docker
@pytest.mark.asyncio
async def test_c2_allowed_host_reaches_the_real_server_through_the_tunnel(
    net_backend, tmp_path, loopback_upstream, no_name_resolution
):
    path = "/c2-tunnel-probe"
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_hosts=("127.0.0.1",), timeout_sec=15)
    request = SandboxRequest(
        command=("python3", "-c", _C2_TUNNEL_PROBE, "127.0.0.1", str(loopback_upstream.port), path),
        policy=policy,
    )
    handle = await net_backend.create(request)
    try:
        result = await net_backend.run(handle, request)
        assert result.stdout.strip().startswith("OK"), result.stdout + result.stderr
        assert f"upstream-saw:{path}" in result.stdout, result.stdout + result.stderr
        assert loopback_upstream.requests == [path]
        assert no_name_resolution == [], f"the test tried to resolve names: {no_name_resolution}"
    finally:
        await net_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c2_disallowed_host_is_rejected_at_the_tunnel(net_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_hosts=("example.com",), timeout_sec=15)
    request = SandboxRequest(command=("python3", "-c", """
import urllib.request, urllib.error, ssl
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
try:
    urllib.request.urlopen('https://example.org/', timeout=8, context=ctx)
    print('BYPASS')
except urllib.error.URLError as e:
    print('REJECTED', e.reason)
"""), policy=policy)
    handle = await net_backend.create(request)
    try:
        result = await net_backend.run(handle, request)
        assert result.stdout.strip().startswith("REJECTED"), result.stdout + result.stderr
        assert "403" in result.stdout
    finally:
        await net_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c2_direct_connection_cannot_bypass_the_proxy(net_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_hosts=("example.com",), timeout_sec=15)
    request = SandboxRequest(command=("python3", "-c", """
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(5)
try:
    s.connect(('93.184.215.14', 80))
    print('BYPASS')
except OSError as e:
    print('BLOCKED', e)
"""), policy=policy)
    handle = await net_backend.create(request)
    try:
        result = await net_backend.run(handle, request)
        assert result.stdout.strip().startswith("BLOCKED"), result.stdout + result.stderr
    finally:
        await net_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c2_docker_gateway_has_no_route_to_the_internet(net_backend, tmp_path):
    # The gateway IS the proxy's own bind address (by design), but
    # nothing else routes through it -- confirm a DIFFERENT port on the
    # gateway (nothing listening there) fails the same way a real
    # internet destination would, not by falling through to some
    # forwarding path.
    # The gateway is the host part of the sandbox's own HTTPS_PROXY (the
    # proxy binds the gateway of THIS sandbox's network, B11), so the probe
    # reads it from its environment instead of from a shared network.
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_hosts=("example.com",), timeout_sec=15)
    request = SandboxRequest(command=("python3", "-c", """
import os, socket, urllib.parse
gateway_ip = urllib.parse.urlsplit(os.environ['HTTPS_PROXY']).hostname
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(3)
try:
    s.connect((gateway_ip, 65432))
    print('unexpected: connected')
except OSError as e:
    print('correctly refused:', e)
"""), policy=policy)
    handle = await net_backend.create(request)
    try:
        result = await net_backend.run(handle, request)
        assert "correctly refused" in result.stdout, result.stdout + result.stderr
    finally:
        await net_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c2_sibling_sandbox_container_is_unreachable(net_backend, tmp_path):
    # "another reachable container acting as a bridge" -- two sandboxes,
    # each on an internal network of its own (B11, enable_icc=false), must
    # not be able to reach each other directly.
    policy_a = SandboxPolicy(workspace_dir=str(tmp_path / "a"), allowed_hosts=("example.com",), timeout_sec=15)
    policy_b = SandboxPolicy(workspace_dir=str(tmp_path / "b"), allowed_hosts=("example.com",), timeout_sec=15)
    listener_req = SandboxRequest(command=("python3", "-c", """
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('0.0.0.0', 9999)); s.listen(1)
s.settimeout(6)
try:
    c, _ = s.accept()
    print('BYPASS: sibling connected')
except socket.timeout:
    print('no connection arrived (expected)')
"""), policy=policy_a)
    listener_handle = await net_backend.create(listener_req)
    listener_container_id = net_backend._handles[listener_handle.handle_id].container_id
    import subprocess as _sp
    _sp.run(["docker", "start", listener_container_id], check=True, capture_output=True)
    import asyncio as _asyncio
    await _asyncio.sleep(0.5)
    insp = _sp.run(
        ["docker", "inspect", listener_container_id, "--format",
         "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"],
        capture_output=True, text=True,
    )
    listener_ip = insp.stdout.strip()

    other_backend = _networked_backend(net_backend._image_ref)
    connector_req = SandboxRequest(command=("python3", "-c", f"""
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(4)
try:
    s.connect(('{listener_ip}', 9999))
    print('BYPASS: reached sibling')
except OSError as e:
    print('correctly blocked from sibling:', e)
"""), policy=policy_b)
    connector_handle = await other_backend.create(connector_req)
    try:
        result = await other_backend.run(connector_handle, connector_req)
        assert "correctly blocked" in result.stdout, result.stdout + result.stderr
    finally:
        await other_backend.destroy(connector_handle)
        # listener_handle was started manually (bypassing run()) purely to
        # get it into RUNNING state for this probe -- destroy() still
        # tears it down correctly regardless of how it got there.
        await net_backend.destroy(listener_handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c2_env_cannot_redirect_the_enforced_proxy(net_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_hosts=("example.com",), timeout_sec=15)
    request = SandboxRequest(
        command=("python3", "-c", "import os; print(os.environ.get('HTTP_PROXY'))"),
        policy=policy,
        env={"HTTP_PROXY": "http://10.255.255.1:9"},
    )
    handle = await net_backend.create(request)
    try:
        result = await net_backend.run(handle, request)
        assert "10.255.255.1" not in result.stdout
        assert result.stdout.strip().startswith("http://")
    finally:
        await net_backend.destroy(handle)


# ======================================================================
# D11 -- the checklist's actual race pairs, run for real rather than
# reasoned about: run()+cancel(), run()+destroy(), cancel()+destroy(),
# repeated cancel()/destroy(), inspect() mid-transition. No per-handle
# lock exists (see reconciliation doc); these confirm what asyncio's
# single-threaded event loop's own atomicity does and doesn't cover,
# rather than assuming either way.
# ======================================================================


@pytest.fixture
def conc_backend():
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    return DockerBackend(image_ref=image)


@_needs_docker
@pytest.mark.asyncio
async def test_d11_run_plus_cancel_concurrently(conc_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30)
    request = SandboxRequest(command=("sleep", "20"), policy=policy)
    handle = await conc_backend.create(request)
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await asyncio.sleep(1.0)
    await conc_backend.cancel(handle)
    result = await run_task
    assert result.termination_reason == TerminationReason.CANCELLED
    await conc_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d11_run_plus_destroy_concurrently_no_hang_no_orphan(conc_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30)
    request = SandboxRequest(command=("sleep", "20"), policy=policy)
    handle = await conc_backend.create(request)
    container_id = conc_backend._handles[handle.handle_id].container_id
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await asyncio.sleep(0.5)
    await conc_backend.destroy(handle)  # must not raise
    result = await asyncio.wait_for(run_task, timeout=10)  # must not hang
    assert result.termination_reason == TerminationReason.ERROR
    check = subprocess.run(["docker", "ps", "-aq", "--filter", f"id={container_id}"], capture_output=True, text=True)
    assert check.stdout.strip() == ""  # no orphan left behind


@_needs_docker
@pytest.mark.asyncio
async def test_d11_cancel_plus_destroy_concurrently(conc_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30)
    request = SandboxRequest(command=("sleep", "20"), policy=policy)
    handle = await conc_backend.create(request)
    container_id = conc_backend._handles[handle.handle_id].container_id
    subprocess.run(["docker", "start", container_id], check=True, capture_output=True)
    results = await asyncio.gather(
        conc_backend.cancel(handle), conc_backend.destroy(handle), return_exceptions=True
    )
    assert all(r is None for r in results), results  # neither raised
    check = subprocess.run(["docker", "ps", "-aq", "--filter", f"id={container_id}"], capture_output=True, text=True)
    assert check.stdout.strip() == ""


@_needs_docker
@pytest.mark.asyncio
async def test_d11_repeated_cancel_and_destroy_including_after_destroy(conc_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30)
    request = SandboxRequest(command=("sleep", "20"), policy=policy)
    handle = await conc_backend.create(request)
    await conc_backend.cancel(handle)
    await conc_backend.cancel(handle)  # repeated cancel
    await conc_backend.destroy(handle)
    await conc_backend.cancel(handle)  # cancel after destroy -- must not raise
    await conc_backend.destroy(handle)  # double destroy -- must not raise


@_needs_docker
@pytest.mark.asyncio
async def test_d11_inspect_mid_run_does_not_block_or_mutate(conc_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=15)
    request = SandboxRequest(command=("sleep", "6"), policy=policy)
    handle = await conc_backend.create(request)
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await asyncio.sleep(1.0)
    states = [await conc_backend.inspect(handle) for _ in range(3)]
    assert states == [SandboxState.RUNNING] * 3
    result = await run_task
    assert result.termination_reason == TerminationReason.COMPLETED
    await conc_backend.destroy(handle)


# ======================================================================
# Closing the three remaining capability-evidence gaps before _CAPS
# claims anything: NO_NEW_PRIVS (runtime, not just the create request),
# CGROUP_PIDS (adversarial, bounded so a failure can't consume real
# host resources), FILESYSTEM_JAIL (the actual attack surface, not just
# ReadonlyRootfs=true).
# ======================================================================


@pytest.fixture
def cap_backend():
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    return DockerBackend(image_ref=image)


@_needs_docker
@pytest.mark.asyncio
async def test_no_new_privs_runtime_proc_status(cap_backend, tmp_path):
    # The base prompt's own Phase 2 method: /proc/self/status on the
    # RUNNING container, not HostConfig.SecurityOpt on the request.
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    request = SandboxRequest(command=("sh", "-c", "grep NoNewPrivs /proc/self/status"), policy=policy)
    handle = await cap_backend.create(request)
    try:
        result = await cap_backend.run(handle, request)
        assert result.stdout.strip() == "NoNewPrivs:\t1"
    finally:
        await cap_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_cgroup_pids_enforced_and_container_stays_controllable(cap_backend, tmp_path):
    # Deliberately low ceiling -- a failure here can't consume real
    # host resources. Proves: burst reaches the ceiling, further
    # creation fails, the container is still exec-able WHILE still
    # under pressure (not just before or after), and destroy() is
    # clean with no host-side leak.
    policy = SandboxPolicy(workspace_dir=str(tmp_path), max_pids=8, timeout_sec=20)
    script = (
        "import subprocess, time\n"
        "spawned = 0\n"
        "for i in range(200):\n"
        "    try:\n"
        "        subprocess.Popen(['sleep', '15'])\n"
        "        spawned += 1\n"
        "    except OSError:\n"
        "        break\n"
        "print('spawned:', spawned)\n"
        "time.sleep(4)\n"
    )
    request = SandboxRequest(command=("python3", "-c", script), policy=policy)
    handle = await cap_backend.create(request)
    container_id = cap_backend._handles[handle.handle_id].container_id
    run_task = asyncio.ensure_future(cap_backend.run(handle, request))
    await asyncio.sleep(2.0)
    probe = subprocess.run(
        ["docker", "exec", container_id, "echo", "still-controllable"], capture_output=True, text=True
    )
    assert probe.returncode == 0
    assert "still-controllable" in probe.stdout
    result = await run_task
    # max_pids=8 includes PID 1 itself, so at most 7 children succeed
    assert "spawned: 7" in result.stdout, result.stdout
    await cap_backend.destroy(handle)
    leftover = subprocess.run(["pgrep", "-f", "sleep 15"], capture_output=True, text=True)
    assert leftover.stdout.strip() == ""  # no host-side leak


@_needs_docker
@pytest.mark.asyncio
async def test_filesystem_jail_full_attack_surface(cap_backend, tmp_path):
    policy = SandboxPolicy(workspace_dir=str(tmp_path))
    script = r"""
import os, errno
results = {}
def attempt(label, fn):
    try:
        fn(); results[label] = 'OK'
    except OSError as e:
        results[label] = errno.errorcode.get(e.errno, e.errno)

attempt('workspace', lambda: open('/workspace/ok.txt', 'w').write('hi'))
attempt('root_etc', lambda: open('/etc/should-fail.txt', 'w').write('x'))
attempt('other_path', lambda: open('/usr/should-fail.txt', 'w').write('x'))
attempt('traversal', lambda: open('/workspace/../etc/passwd', 'w').write('x'))
os.symlink('/etc/passwd', '/workspace/evil_link')
attempt('symlink_escape', lambda: open('/workspace/evil_link', 'w').write('x'))
attempt('workspace_after', lambda: open('/workspace/ok2.txt', 'w').write('still fine'))
import json
print(json.dumps(results))
"""
    request = SandboxRequest(command=("python3", "-c", script), policy=policy)
    handle = await cap_backend.create(request)
    try:
        result = await cap_backend.run(handle, request)
        import json

        r = json.loads(result.stdout.strip())
        assert r["workspace"] == "OK"
        assert r["root_etc"] == "EROFS"
        assert r["other_path"] == "EROFS"
        assert r["traversal"] == "EROFS"
        assert r["symlink_escape"] == "EROFS"
        assert r["workspace_after"] == "OK"
    finally:
        await cap_backend.destroy(handle)


# ======================================================================
# D10 -- failure-path cleanup (checklist D10, "one test per failure
# point, each asserting no leftover labeled resource"; forbidden
# shortcut: "testing only the happy-path destroy() after a successful
# run").
#
# Invariant under test: every resource acquired before a failure is
# EITHER cleaned immediately OR retained in a handle that is still
# destroyable -- never neither.
#
# HONESTY NOTE on the injected failures below. They are SIMULATED at the
# boundary where this backend calls the docker CLI (asyncio.create_
# subprocess_exec is patched for specific invocations). They exercise
# the backend's own cleanup invariant. They do NOT claim that Docker or
# its daemon produced these failures, and a passing test here is not
# evidence about daemon behavior. Every injecting test asserts the
# injection actually fired (`.hits`), so it cannot pass vacuously.
#
# B11 settled what this section used to leave open: a networked sandbox's
# network is its own and is removed with it (spec section 10, DEC-4). What
# is asserted here is that NO per-sandbox network (label ocbrain.sandbox=1)
# and no container outlives a failed or finished sandbox.
# ======================================================================


class _SimulatedFailedProcess:
    """Stands in for a docker CLI invocation that exits nonzero."""

    returncode = 1

    async def communicate(self) -> tuple[bytes, bytes]:
        return b"", b"simulated docker failure"

    async def wait(self) -> int:
        return 1


class _FailsAfterRealSuccess:
    """Wraps a REAL, already-spawned docker process: lets it finish (so
    e.g. the container genuinely exists), then raises -- modelling a
    failure (or cancellation) that lands after docker did its work but
    before the backend recorded a handle for it."""

    def __init__(self, real_proc, exc_type):
        self._real = real_proc
        self._exc_type = exc_type

    @property
    def returncode(self):
        return self._real.returncode

    async def communicate(self):
        await self._real.communicate()
        raise self._exc_type("simulated: failure after the docker command had already succeeded")

    async def wait(self):
        return await self._real.wait()


class _DockerFailureInjector:
    """mode: "spawn_error" (the CLI cannot be spawned at all), "nonzero_
    exit" (the CLI runs and fails), or "fail_after_success" (the command
    really ran, then the caller-side await fails). `active` may be
    flipped off mid-test to model the failure clearing."""

    def __init__(self, monkeypatch, matches, mode, exc_type=RuntimeError, delay=0.0):
        self.active = True
        self.hits = 0
        real_exec = asyncio.create_subprocess_exec

        async def fake(*argv, **kwargs):
            if self.active and matches(argv):
                self.hits += 1
                if delay:
                    await asyncio.sleep(delay)  # widens the window so interleavings are deterministic
                if mode == "slow":
                    return await real_exec(*argv, **kwargs)  # the real command, just late
                if mode == "spawn_error":
                    raise FileNotFoundError("simulated: docker CLI could not be spawned")
                if mode == "nonzero_exit":
                    return _SimulatedFailedProcess()
                if mode == "fail_after_success":
                    return _FailsAfterRealSuccess(await real_exec(*argv, **kwargs), exc_type)
                raise AssertionError(f"unknown injection mode {mode!r}")
            return await real_exec(*argv, **kwargs)

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake)


def _docker_cmd(*prefix):
    return lambda argv: tuple(argv[: len(prefix) + 1]) == ("docker", *prefix)


def _any_docker(argv):
    return bool(argv) and argv[0] == "docker"


def _sandbox_network_names() -> set:
    """Every per-sandbox network the daemon holds (B11: label
    `ocbrain.sandbox=1`, which only sandbox networks carry)."""
    r = subprocess.run(
        ["docker", "network", "ls", "--filter", "label=ocbrain.sandbox=1", "--format", "{{.Name}}"],
        capture_output=True, text=True, check=True,
    )
    return set(r.stdout.split())


def _d10_snapshot() -> dict:
    ps = subprocess.run(
        ["docker", "ps", "-aq", "--no-trunc", "--filter", "label=ocbrain.sandbox=true"],
        capture_output=True, text=True, check=True,
    )
    return {
        "containers": set(ps.stdout.split()),
        "sandbox_networks": _sandbox_network_names(),
        "artifact_tmpdirs": set(glob.glob(os.path.join(tempfile.gettempdir(), "ocbrain-docker-artifacts-*"))),
    }


def _assert_nothing_leaked(before: dict) -> None:
    after = _d10_snapshot()
    for key in before:
        assert after[key] - before[key] == set(), f"D10: leaked {key}: {after[key] - before[key]}"


@pytest.fixture
def d10_backend():
    image = os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")
    return _networked_backend(image)


@pytest.fixture
def started_proxies(monkeypatch):
    """Records (bind_ip, port) of every AllowlistProxy started during the
    test, through the REAL start(). Listener liveness is then checked
    black-box, by connecting -- not by reading proxy internals."""
    started: list = []
    real_start = AllowlistProxy.start

    def recording_start(self, port=0):
        bound = real_start(self, port)
        started.append((self._bind_ip, bound))
        return bound

    monkeypatch.setattr(AllowlistProxy, "start", recording_start)
    return started


def _assert_no_live_listener(started: list) -> None:
    for ip, port in started:
        with pytest.raises(OSError):
            socket.create_connection((ip, port), timeout=1).close()


def _d10_request(tmp_path, command, *, networked=True, timeout_sec=20):
    policy = SandboxPolicy(
        workspace_dir=str(tmp_path / "ws"),  # does not exist yet: create() makes it
        allowed_hosts=("example.com",) if networked else (),
        timeout_sec=timeout_sec,
    )
    return SandboxRequest(command=command, policy=policy)


# ---- creation failure ------------------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_creation_failure_docker_create_exits_nonzero(d10_backend, started_proxies, monkeypatch, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("create"), "nonzero_exit")
    with pytest.raises(DockerBackendError):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert started_proxies, "vacuous: this scenario must have started a proxy"
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir), "workspace dir created by the failed create() leaked"
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_creation_failure_spawn_error_leaves_no_live_proxy_listener(d10_backend, started_proxies, monkeypatch, tmp_path):
    """The specific reproduced defect: proxy.start() succeeded, then the
    docker-create subprocess could not even be spawned."""
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("create"), "spawn_error")
    with pytest.raises(OSError):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert started_proxies, "vacuous: this scenario must have started a proxy"
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
@pytest.mark.parametrize("exc_type", [RuntimeError, asyncio.CancelledError])
async def test_d10_failure_after_container_really_exists_removes_it_by_label(
    d10_backend, started_proxies, monkeypatch, tmp_path, exc_type
):
    """`docker create` genuinely succeeded (a real container exists), then
    the caller-side await failed/was cancelled before any handle was
    recorded. With no handle, the only way to find it is the per-run
    label."""
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("create"), "fail_after_success", exc_type)
    with pytest.raises(exc_type):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert started_proxies
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)  # includes: the really-created container is gone


@_needs_docker
@pytest.mark.asyncio
async def test_d10_pre_existing_workspace_is_not_deleted_by_a_failed_create(d10_backend, monkeypatch, tmp_path):
    """Safety guard on the fix itself: failed-create cleanup may only
    remove a workspace directory THIS call created, never a caller-owned
    one that was already there."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "caller_data.txt").write_text("keep me")
    request = _d10_request(tmp_path, ("true",), networked=False)
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("create"), "nonzero_exit")
    with pytest.raises(DockerBackendError):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert (ws / "caller_data.txt").read_text() == "keep me"


# ---- network-setup failure ------------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_network_setup_failure_leaves_nothing(d10_backend, started_proxies, monkeypatch, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    # Every `docker network ...` call fails, so the sandbox's own network
    # cannot be claimed and create() must unwind with nothing left.
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("network"), "nonzero_exit")
    with pytest.raises(DockerBackendError):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert started_proxies == [], "network setup failed first: no proxy should exist yet"
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


# ---- container start failure / execution failure --------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_container_start_failure_then_destroy_leaves_nothing(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("/nonexistent-binary-d10",))
    handle = await d10_backend.create(request)
    result = await d10_backend.run(handle, request)
    assert result.exit_code != 0  # the container could not run its command
    await d10_backend.destroy(handle)
    assert started_proxies
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_execution_failure_then_destroy_leaves_nothing(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("sh", "-c", "exit 3"))
    handle = await d10_backend.create(request)
    result = await d10_backend.run(handle, request)
    assert result.exit_code == 3
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


# ---- timeout / cancellation -----------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_timeout_kills_the_workload_then_destroy_leaves_nothing(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("sleep", "30"), timeout_sec=1)
    handle = await d10_backend.create(request)
    container_id = d10_backend._handles[handle.handle_id].container_id
    result = await d10_backend.run(handle, request)
    assert result.termination_reason == TerminationReason.TIMEOUT
    running = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Running}}", container_id], capture_output=True, text=True
    )
    assert running.stdout.strip() == "false", "timeout returned but the workload is still running"
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_cancellation_then_destroy_leaves_nothing(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("sleep", "30"), timeout_sec=30)
    handle = await d10_backend.create(request)
    run_task = asyncio.ensure_future(d10_backend.run(handle, request))
    await asyncio.sleep(1.0)
    await d10_backend.cancel(handle)
    result = await asyncio.wait_for(run_task, timeout=15)
    assert result.termination_reason == TerminationReason.CANCELLED
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


# ---- external disappearance -----------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_container_removed_externally_mid_run(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("sleep", "30"), timeout_sec=30)
    handle = await d10_backend.create(request)
    container_id = d10_backend._handles[handle.handle_id].container_id
    run_task = asyncio.ensure_future(d10_backend.run(handle, request))
    await asyncio.sleep(1.0)
    subprocess.run(["docker", "rm", "-f", container_id], check=True, capture_output=True)  # not via the backend
    await asyncio.wait_for(run_task, timeout=15)  # must not hang
    await d10_backend.destroy(handle)  # must not raise: already-gone is already-clean
    assert started_proxies
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_container_removed_externally_before_run(d10_backend, started_proxies, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    handle = await d10_backend.create(request)
    container_id = d10_backend._handles[handle.handle_id].container_id
    subprocess.run(["docker", "rm", "-f", container_id], check=True, capture_output=True)
    result = await d10_backend.run(handle, request)
    assert result.termination_reason == TerminationReason.ERROR
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


# ---- daemon / API failure -------------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d10_daemon_unreachable_during_destroy_keeps_the_handle_destroyable(
    d10_backend, started_proxies, monkeypatch, tmp_path
):
    """Simulated: EVERY docker CLI call fails to spawn while destroy() runs.
    destroy() cannot remove or even verify the container, so it must NOT
    report clean and must NOT drop the handle -- otherwise the container
    is orphaned with no way to retry. Once the failure clears, a second
    destroy() must finish the job."""
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    handle = await d10_backend.create(request)
    container_id = d10_backend._handles[handle.handle_id].container_id
    await d10_backend.run(handle, request)

    inj = _DockerFailureInjector(monkeypatch, _any_docker, "spawn_error")
    with pytest.raises(DockerBackendError):
        await d10_backend.destroy(handle)
    assert inj.hits >= 1
    assert handle.handle_id in d10_backend._handles, "handle dropped although the container was not confirmed gone"
    assert container_id in _d10_snapshot()["containers"], "test premise: the container must still exist here"
    _assert_no_live_listener(started_proxies)  # the host-side listener does not wait on the daemon

    inj.active = False  # the failure clears
    await d10_backend.destroy(handle)  # retry succeeds
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_daemon_failure_during_run_start_keeps_the_handle_destroyable(
    d10_backend, started_proxies, monkeypatch, tmp_path
):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    handle = await d10_backend.create(request)
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("start"), "spawn_error")
    with pytest.raises(OSError):
        await d10_backend.run(handle, request)
    assert inj.hits >= 1
    assert handle.handle_id in d10_backend._handles
    inj.active = False
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    assert d10_backend._handles == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d10_artifact_copy_failure_leaks_no_host_tmpdir(d10_backend, started_proxies, monkeypatch, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    handle = await d10_backend.create(request)
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("cp"), "nonzero_exit")
    result = await d10_backend.run(handle, request)
    assert inj.hits >= 1
    assert result.artifacts.files == ()
    inj.active = False
    await d10_backend.destroy(handle)
    _assert_no_live_listener(started_proxies)
    _assert_nothing_leaked(before)  # includes artifact_tmpdirs


# ======================================================================
# Closeout audit (reconciliation §18) -- evidence the frozen checklist
# literally requires, which earlier passes either only asserted in prose
# or covered with a weaker test (e.g. test_artifacts_collected_with_real_
# sha256 never checked a hash; the D7 heartbeat test would pass
# vacuously if the grandchild never started; D2/D4/D6 had no runtime
# tests of the specified cases; A3/A6 had construction-level tests
# only). Each test below asserts EFFECTIVE state (docker inspect,
# in-container behavior, host filesystem), not the request that was built.
# ======================================================================


def _inspect_container(container_id: str) -> dict:
    out = subprocess.run(["docker", "inspect", container_id], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)[0]


def _closeout_image() -> str:
    return os.environ.get("OCBRAIN_SANDBOX_DOCKER_IMAGE", "alpine:3")


# ---- A3: image identity ---------------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_a3_independent_backends_resolve_the_identical_immutable_digest(tmp_path):
    b1, b2 = DockerBackend(image_ref=_closeout_image()), DockerBackend(image_ref=_closeout_image())
    d1, d2 = await b1._resolve_image_digest(), await b2._resolve_image_digest()
    assert d1 == d2 and "@sha256:" in d1  # two fresh resolutions, not one cached value
    handles = []
    try:
        for i, b in enumerate((b1, b2)):
            request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path / f"w{i}")))
            h = await b.create(request)
            handles.append((b, h))
            info = _inspect_container(b._handles[h.handle_id].container_id)
            assert info["Config"]["Image"] == d1  # the container is pinned to the digest, not a tag
    finally:
        for b, h in handles:
            await b.destroy(h)


@_needs_docker
@pytest.mark.asyncio
async def test_a3_image_like_env_cannot_change_what_runs(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    hostile = {k: "attacker/evil:latest" for k in ("OCBRAIN_SANDBOX_DOCKER_IMAGE", "DOCKER_IMAGE", "IMAGE", "image")}
    request = SandboxRequest(command=("true",), env=hostile, policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        expected = await backend._resolve_image_digest()
        info = _inspect_container(backend._handles[handle.handle_id].container_id)
        assert info["Config"]["Image"] == expected
        assert "attacker" not in info["Config"]["Image"]
    finally:
        await backend.destroy(handle)


# ---- A6: privilege surface, as the daemon actually holds it ----------


@_needs_docker
@pytest.mark.asyncio
@pytest.mark.parametrize("networked", [False, True])
async def test_a6_runtime_inspect_shows_no_privilege_or_host_sharing(tmp_path, networked):
    backend = _networked_backend(_closeout_image())
    policy = SandboxPolicy(workspace_dir=str(tmp_path / "ws"), allowed_hosts=("example.com",) if networked else ())
    handle = await backend.create(SandboxRequest(command=("true",), policy=policy))
    try:
        info = _inspect_container(backend._handles[handle.handle_id].container_id)
        hc = info["HostConfig"]
        assert hc["Privileged"] is False
        assert not hc.get("CapAdd")
        assert hc.get("PidMode") in ("", None)
        assert hc.get("IpcMode") in ("", None, "private")
        assert hc.get("UTSMode") in ("", None)
        assert hc["NetworkMode"] != "host"
        assert not hc.get("Devices")
        assert hc["ReadonlyRootfs"] is True
        assert any("no-new-privileges" in o for o in (hc.get("SecurityOpt") or []))
        for m in info["Mounts"]:
            assert ".sock" not in m["Source"], f"runtime socket mounted: {m}"
            assert m["Source"] != "/"
    finally:
        await backend.destroy(handle)


# ---- C1: exit code 137 alone must never decide the classification ----


@_needs_docker
@pytest.mark.asyncio
async def test_c1_ordinary_sigkill_with_exit_137_is_not_resource_exceeded(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("sh", "-c", "sh -c 'kill -9 $$'; exit $?"), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
        assert result.exit_code == 137  # the same code a real OOM kill produces ...
        assert result.termination_reason != TerminationReason.RESOURCE_EXCEEDED  # ... and it is not one
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_c1_cancel_with_exit_137_is_cancelled_not_resource_exceeded(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("sleep", "30"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await backend.create(request)
    try:
        run_task = asyncio.ensure_future(backend.run(handle, request))
        await asyncio.sleep(1.0)
        await backend.cancel(handle)
        result = await asyncio.wait_for(run_task, timeout=15)
        assert result.exit_code == 137
        assert result.termination_reason == TerminationReason.CANCELLED
    finally:
        await backend.destroy(handle)


# ---- D2: read_only_paths, at runtime ---------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d2_read_only_path_rejects_write_delete_create_and_symlink_escape(tmp_path):
    ro = tmp_path / "ro"
    ro.mkdir()
    (ro / "existing.txt").write_text("original")
    secret = tmp_path / "secret.txt"
    secret.write_text("HOSTSECRET-d2")
    os.symlink(str(secret), ro / "abs_link")  # absolute host path
    os.symlink("../secret.txt", ro / "rel_link")  # relative climb out of the mount
    backend = DockerBackend(image_ref=_closeout_image())
    script = (
        f"echo w > {ro}/new.txt 2>/dev/null; echo new=$?; "
        f"echo w > {ro}/existing.txt 2>/dev/null; echo mod=$?; "
        f"rm {ro}/existing.txt 2>/dev/null; echo rm=$?; "
        f"cat {ro}/abs_link 2>/dev/null; echo abs=$?; "
        f"cat {ro}/rel_link 2>/dev/null; echo rel=$?; "
        f"cat {ro}/existing.txt"
    )
    policy = SandboxPolicy(workspace_dir=str(tmp_path / "ws"), read_only_paths=(str(ro),))
    request = SandboxRequest(command=("sh", "-c", script), policy=policy)
    handle = await backend.create(request)
    try:
        out = (await backend.run(handle, request)).stdout
    finally:
        await backend.destroy(handle)
    for op in ("new", "mod", "rm", "abs", "rel"):
        assert f"{op}=0" not in out, f"{op} unexpectedly succeeded inside the read-only path:\n{out}"
    assert "HOSTSECRET-d2" not in out  # neither symlink reached the host secret
    assert out.rstrip().endswith("original")  # the path is readable, just not writable
    assert (ro / "existing.txt").read_text() == "original"  # host side untouched
    assert not (ro / "new.txt").exists()


# ---- D4: identity and label-based cleanup ----------------------------


def test_d4_create_args_label_carries_the_request_id():
    args = _build_create_args(**{**_COMMON_ARGS, "request_id": "req-d4-1234"})
    assert "ocbrain.request_id=req-d4-1234" in args


@_needs_docker
@pytest.mark.asyncio
async def test_d4_abandoned_labeled_container_is_found_and_removed_by_a_cleanup_pass(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    container_id = backend._handles[handle.handle_id].container_id
    del backend, handle  # abandoned: nothing in-process still refers to it

    def ids(label: str) -> set:
        r = subprocess.run(["docker", "ps", "-aq", "--no-trunc", "--filter", f"label={label}"],
                           capture_output=True, text=True, check=True)
        return set(r.stdout.split())

    try:
        assert container_id in ids(f"ocbrain.request_id={request.request_id}")  # by request identity
        assert container_id in ids("ocbrain.sandbox=true")  # by the generic backend label
    finally:
        subprocess.run(["docker", "rm", "-f", container_id], capture_output=True)  # the cleanup pass
    assert container_id not in ids("ocbrain.sandbox=true")


# ---- D5: artifacts ----------------------------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d5_manifest_hash_and_size_match_an_independent_recomputation(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    script = "printf 'hello-d5' > out.bin && mkdir sub && printf 'deep' > sub/deep.txt"
    request = SandboxRequest(command=("sh", "-c", script), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        files = {name: (sha, size) for name, sha, size in (await backend.run(handle, request)).artifacts.files}
    finally:
        await backend.destroy(handle)
    assert files["out.bin"] == (hashlib.sha256(b"hello-d5").hexdigest(), 8)
    assert files["sub/deep.txt"] == (hashlib.sha256(b"deep").hexdigest(), 4)  # normalized relative path


@_needs_docker
@pytest.mark.asyncio
async def test_d5_absolute_symlinks_are_rejected_while_legitimate_artifacts_survive(tmp_path):
    secret = tmp_path / "host_secret.txt"
    secret.write_text("HOSTSECRET-d5")
    secret_sha = hashlib.sha256(secret.read_bytes()).hexdigest()
    backend = DockerBackend(image_ref=_closeout_image())
    script = f"ln -s {secret} leak_abs; ln -s /etc leak_dir; echo ok > legit.txt"
    request = SandboxRequest(command=("sh", "-c", script), policy=SandboxPolicy(workspace_dir=str(tmp_path / "ws")))
    handle = await backend.create(request)
    try:
        files = (await backend.run(handle, request)).artifacts.files
    finally:
        await backend.destroy(handle)
    names = [f[0] for f in files]
    assert "legit.txt" in names  # the collector rejects the links, not the workspace
    assert not [n for n in names if "leak_" in n], names
    assert secret_sha not in [f[1] for f in files]  # the host file was never hashed into the manifest


@_needs_docker
@pytest.mark.asyncio
async def test_d5_relative_escaping_symlinks_never_reach_the_manifest(tmp_path):
    """Recorded behavior, not an endorsement: a RELATIVE symlink that climbs
    out of the workspace makes `docker cp` itself refuse (`invalid symlink`),
    so the manifest comes back empty -- nothing escapes, but the sandbox's
    legitimate artifacts are lost silently. The invariant asserted is the
    D5 one: no manifest entry resolves outside the artifact root."""
    backend = DockerBackend(image_ref=_closeout_image())
    script = "ln -s ../../../../../etc/hostname leak_rel; mkdir sub; ln -s ../../../../etc/hostname sub/leak_nested; echo ok > legit.txt"
    request = SandboxRequest(command=("sh", "-c", script), policy=SandboxPolicy(workspace_dir=str(tmp_path / "ws")))
    handle = await backend.create(request)
    try:
        files = (await backend.run(handle, request)).artifacts.files
    finally:
        await backend.destroy(handle)
    assert not [f[0] for f in files if "leak_" in f[0]], files


@_needs_docker
def test_d5_non_regular_files_neither_hang_collection_nor_enter_the_manifest(tmp_path):
    """Run in a subprocess with a hard timeout on purpose: hashing a FIFO
    would block the event loop thread itself (synchronous open()), so an
    in-process wait_for could never fire and a failure would hang the
    whole suite instead of failing this test."""
    repo_root = pathlib.Path(__file__).resolve().parents[3]
    ws = tmp_path / "ws"
    script = f"""
import asyncio, sys
sys.path.insert(0, {str(repo_root)!r})
from core.sandbox.backends.docker_backend import DockerBackend
from core.sandbox.contracts import SandboxPolicy, SandboxRequest
async def main():
    be = DockerBackend(image_ref={_closeout_image()!r})
    req = SandboxRequest(command=("sh", "-c", "mkfifo pipe; echo ok > legit.txt"),
                         policy=SandboxPolicy(workspace_dir={str(ws)!r}))
    h = await be.create(req)
    try:
        r = await be.run(h, req)
        print("NAMES=" + ",".join(sorted(f[0] for f in r.artifacts.files)))
    finally:
        await be.destroy(h)
asyncio.run(main())
"""
    before = _d10_snapshot()["containers"]
    try:
        proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        pytest.fail("artifact collection hung on a non-regular file (FIFO) the sandbox created")
    finally:
        for cid in _d10_snapshot()["containers"] - before:
            subprocess.run(["docker", "rm", "-f", cid], capture_output=True)  # never leave a hung run's container
    assert proc.returncode == 0, proc.stderr
    names = proc.stdout.split("NAMES=")[1].strip().split(",")
    assert names == ["legit.txt"], names


# ---- D6: invalid and repeated lifecycle calls -------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d6_run_before_create_is_a_defined_error():
    backend = DockerBackend(image_ref=_closeout_image())
    ghost = SandboxHandle(handle_id="docker-never-created", request_id="r", backend_name="docker", state=SandboxState.PENDING)
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir="/tmp/unused"))
    with pytest.raises(DockerBackendError):
        await backend.run(ghost, request)


@_needs_docker
@pytest.mark.asyncio
async def test_d6_double_run_is_a_defined_error_not_a_second_execution(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("sh", "-c", "echo x >> /workspace/count"),
                             policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        await backend.run(handle, request)
        with pytest.raises(DockerBackendError):
            await backend.run(handle, request)
        assert (tmp_path / "count").read_text().count("x") == 1, "the command was executed a second time"
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d6_cancel_before_run_is_a_no_op_that_does_not_taint_the_later_run(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("echo", "hi"), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        await backend.cancel(handle)  # nothing is running: must not raise, must not linger as a flag
        result = await backend.run(handle, request)
        assert result.termination_reason == TerminationReason.COMPLETED, "a run that finished normally was reported as cancelled"
        assert "hi" in result.stdout
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d6_cancel_after_terminate_is_a_no_op(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        await backend.run(handle, request)
        await backend.cancel(handle)  # must not raise
        assert await backend.inspect(handle) == SandboxState.TERMINATED  # and must not change the state
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d6_inspect_after_destroy_reports_a_defined_sandbox_state(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    await backend.destroy(handle)
    state = await backend.inspect(handle)
    assert isinstance(state, SandboxState)  # a contract enum member, never a raw docker string
    assert state == SandboxState.PENDING  # unknown-handle behavior, same shape as NamespaceBackend


# ---- D7 / D8, strengthened evidence -----------------------------------


@_needs_docker
@pytest.mark.asyncio
async def test_d7_cancel_reaches_a_grandchild_that_was_provably_alive_before(tmp_path):
    """The older heartbeat test compares two readings taken AFTER cancel, so
    it also passes if the grandchild never started (None == None). This one
    first proves the grandchild was alive and advancing, then that it stopped."""
    backend = DockerBackend(image_ref=_closeout_image())
    script = f"(sh -c '{_HEARTBEAT_LOOP}' &); sleep 30"
    request = SandboxRequest(command=("sh", "-c", script), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await backend.create(request)
    container_id = backend._handles[handle.handle_id].container_id
    hb = tmp_path / "heartbeat"
    try:
        run_task = asyncio.ensure_future(backend.run(handle, request))
        for _ in range(300):  # wait for the grandchild itself, not for a guessed start latency
            if hb.exists() and hb.read_text().strip():
                break
            await asyncio.sleep(0.05)
        before_1 = hb.read_text().strip() if hb.exists() else ""
        await asyncio.sleep(0.6)
        before_2 = hb.read_text().strip() if hb.exists() else ""
        assert before_1 and before_2 and before_1 != before_2, "vacuous: the grandchild was not alive and advancing before cancel()"
        await backend.cancel(handle)
        await asyncio.wait_for(run_task, timeout=15)
        after_1 = hb.read_text().strip()
        await asyncio.sleep(1.0)
        assert hb.read_text().strip() == after_1, "a descendant kept writing after cancel() returned"
        running = subprocess.run(["docker", "inspect", "--format", "{{.State.Running}}", container_id],
                                 capture_output=True, text=True)
        assert running.stdout.strip() == "false"
    finally:
        await backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d8_inspect_never_touches_the_container_itself(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    cid = backend._handles[handle.handle_id].container_id
    try:
        def docker_view() -> tuple:
            st = _inspect_container(cid)["State"]
            return (st["Status"], st["StartedAt"], st["FinishedAt"], _inspect_container(cid)["RestartCount"])

        created = docker_view()
        assert created[0] == "created"
        for _ in range(5):
            await backend.inspect(handle)
        assert docker_view() == created  # a created container is still created, never started
        await backend.run(handle, request)
        finished = docker_view()
        assert finished[0] == "exited"
        for _ in range(5):
            await backend.inspect(handle)
        assert docker_view() == finished  # an exited container is still exited, never restarted
    finally:
        await backend.destroy(handle)


# ---- A4 / A5: effective state inside the container ---------------------


@_needs_docker
@pytest.mark.asyncio
async def test_a4_host_only_env_var_is_absent_and_request_env_is_present_in_the_container(tmp_path, monkeypatch):
    monkeypatch.setenv("OCBRAIN_HOST_ONLY_A4", "leak-me")
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(
        command=("printenv",),
        env={"OCBRAIN_REQ_A4": "visible"},
        policy=SandboxPolicy(workspace_dir=str(tmp_path)),
    )
    handle = await backend.create(request)
    try:
        out = (await backend.run(handle, request)).stdout
    finally:
        await backend.destroy(handle)
    assert "OCBRAIN_HOST_ONLY_A4" not in out and "leak-me" not in out  # no host-process env var reached the container
    assert "OCBRAIN_REQ_A4=visible" in out  # what the request asked for did


@_needs_docker
@pytest.mark.asyncio
async def test_a5_a_restrictive_allowed_imports_value_still_runs_unimpeded(tmp_path):
    """Documents A5's chosen option (a): DockerBackend, like NamespaceBackend,
    does NOT enforce `allowed_imports`. A documentation test, not a security
    property: it would start failing only if someone added Docker-only import
    filtering, which is exactly the second policy surface A5/B3 forbid."""
    backend = DockerBackend(image_ref=_closeout_image())
    policy = SandboxPolicy(workspace_dir=str(tmp_path), allowed_imports=("json",))
    request = SandboxRequest(command=("python3", "-c", "import socket, os, sys; print('imports-ok')"), policy=policy)
    handle = await backend.create(request)
    try:
        result = await backend.run(handle, request)
    finally:
        await backend.destroy(handle)
    assert "imports-ok" in result.stdout


# ======================================================================
# D11 (reconciliation §19): the record and the lock.
#
# Checklist D11's invariant: "no interleaving produces two internal
# records for one handle, OR A CONTAINER WITH NONE"; its forbidden
# shortcut: "a lock so coarse it serializes unrelated sandboxes, or no
# lock at all". The earlier D11 tests fire the named pairs and pass, but
# they never widen the window inside destroy(), so they could not see
# that destroy() removed the handle's record BEFORE awaiting the
# container's removal. These tests widen that window deterministically
# (the real `docker rm`, just delayed) and assert the invariant directly.
# ======================================================================


def _slow_rm_of(container_name, delay):
    return lambda argv: _docker_cmd("rm")(argv) and container_name in argv


async def _created_and_run(backend, tmp_path, name="ws"):
    request = SandboxRequest(command=("true",), policy=SandboxPolicy(workspace_dir=str(tmp_path / name)))
    handle = await backend.create(request)
    await backend.run(handle, request)
    return handle, backend._handles[handle.handle_id]


@_needs_docker
@pytest.mark.asyncio
async def test_d11_a_container_always_has_a_record_while_destroy_is_in_flight(tmp_path, monkeypatch):
    backend = DockerBackend(image_ref=_closeout_image())
    handle, state = await _created_and_run(backend, tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _slow_rm_of(state.container_name, 0.8), "slow", delay=0.8)
    task = asyncio.ensure_future(backend.destroy(handle))
    await asyncio.sleep(0.3)  # the removal is now in flight
    assert inj.hits >= 1
    assert state.container_id in _d10_snapshot()["containers"]  # the container still exists ...
    assert handle.handle_id in backend._handles, "a container with no internal record"  # ... so its record must too
    assert await backend.inspect(handle) == SandboxState.TERMINATED  # and inspect() must still see the real state
    await task
    assert handle.handle_id not in backend._handles
    assert state.container_id not in _d10_snapshot()["containers"]


@_needs_docker
@pytest.mark.asyncio
async def test_d11_a_second_destroy_does_not_return_until_the_container_is_gone(tmp_path, monkeypatch):
    backend = DockerBackend(image_ref=_closeout_image())
    handle, state = await _created_and_run(backend, tmp_path)
    _DockerFailureInjector(monkeypatch, _slow_rm_of(state.container_name, 0.8), "slow", delay=0.8)
    first = asyncio.ensure_future(backend.destroy(handle))
    await asyncio.sleep(0.2)
    await backend.destroy(handle)  # the second caller
    assert state.container_id not in _d10_snapshot()["containers"], "destroy() returned while the removal was still in flight"
    await first


@_needs_docker
@pytest.mark.asyncio
async def test_d11_concurrent_destroys_under_failure_report_failure_to_every_caller(tmp_path, monkeypatch):
    before = _d10_snapshot()
    backend = DockerBackend(image_ref=_closeout_image())
    handle, state = await _created_and_run(backend, tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _any_docker, "spawn_error", delay=0.3)
    results = await asyncio.gather(backend.destroy(handle), backend.destroy(handle), return_exceptions=True)
    assert inj.hits >= 1
    assert all(isinstance(r, DockerBackendError) for r in results), f"a caller was told success while removal had failed: {results}"
    assert handle.handle_id in backend._handles  # retained, so a retry is possible
    inj.active = False
    await backend.destroy(handle)
    assert backend._handles == {}
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_d11_concurrent_destroys_on_one_handle_are_serialized_not_repeated(tmp_path, monkeypatch):
    backend = DockerBackend(image_ref=_closeout_image())
    handle, state = await _created_and_run(backend, tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _slow_rm_of(state.container_name, 0.6), "slow", delay=0.6)
    await asyncio.gather(backend.destroy(handle), backend.destroy(handle))
    assert inj.hits == 1, "the second destroy() repeated the removal instead of observing the first one's completion"
    assert backend._handles == {}


@_needs_docker
@pytest.mark.asyncio
async def test_d11_destroying_one_sandbox_does_not_wait_for_another(tmp_path, monkeypatch):
    """The other half of the forbidden shortcut: a lock so coarse that it
    serializes unrelated sandboxes."""
    backend = DockerBackend(image_ref=_closeout_image())
    handle_a, state_a = await _created_and_run(backend, tmp_path, "a")
    handle_b, _ = await _created_and_run(backend, tmp_path, "b")
    _DockerFailureInjector(monkeypatch, _slow_rm_of(state_a.container_name, 1.5), "slow", delay=1.5)
    slow = asyncio.ensure_future(backend.destroy(handle_a))
    await asyncio.sleep(0.2)
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    await backend.destroy(handle_b)
    assert loop.time() - t0 < 1.0, "destroying B waited on A's removal"
    await slow


@_needs_docker
@pytest.mark.asyncio
async def test_d11_two_concurrent_runs_on_one_handle_execute_exactly_once(tmp_path):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("sh", "-c", "echo x >> /workspace/count"),
                             policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    handle = await backend.create(request)
    try:
        results = await asyncio.gather(backend.run(handle, request), backend.run(handle, request), return_exceptions=True)
        assert len([r for r in results if isinstance(r, DockerBackendError)]) == 1, results
        assert (tmp_path / "count").read_text().count("x") == 1
    finally:
        await backend.destroy(handle)


# ======================================================================
# D7 / D11 (reconciliation §19.2): a cancel() that lands while `docker
# start` is still in flight.
#
# Intended state machine. The public SandboxState is fixed by D12
# (PENDING, PROVISIONING, RUNNING, TERMINATED), so "starting" and
# "cancelling" can only be PRIVATE phases of RUNNING:
#   PROVISIONING --run()--> RUNNING [start in flight -> container running]
#                           --exit or kill--> TERMINATED
# cancel() on a RUNNING handle must (a) not block on the start, (b) record
# intent, and (c) guarantee the workload cannot run to completion: the
# container is killed as soon as it is running and run() ends CANCELLED.
# cancel() is NOT serialized behind start (that would reintroduce the
# coarse serialization D11 forbids); run() owns enforcement.
# ======================================================================


def _container_status(container_id: str) -> str:
    return _inspect_container(container_id)["State"]["Status"]


@_needs_docker
@pytest.mark.asyncio
async def test_d7_cancel_during_an_in_flight_start_cannot_be_escaped_by_the_workload(tmp_path, monkeypatch):
    backend = DockerBackend(image_ref=_closeout_image())
    request = SandboxRequest(command=("sleep", "30"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await backend.create(request)
    cid = backend._handles[handle.handle_id].container_id
    start = _DockerFailureInjector(monkeypatch, _docker_cmd("start"), "slow", delay=1.5)  # the real start, 1.5s late
    kill = _DockerFailureInjector(monkeypatch, _docker_cmd("kill"), "slow")  # pass-through, counts kill attempts
    loop = asyncio.get_running_loop()
    try:
        run_task = asyncio.ensure_future(backend.run(handle, request))
        for _ in range(40):  # fact 1: `docker start` is blocked before completion ...
            if start.hits:
                break
            await asyncio.sleep(0.05)
        assert start.hits >= 1 and not run_task.done()
        assert _container_status(cid) == "created"  # ... and the container has not started

        t0 = loop.time()
        await backend.cancel(handle)  # fact 2: cancel() is invoked during the blocked interval
        assert loop.time() - t0 < 1.0, "cancel() blocked on the in-flight start"  # not serialized behind it
        assert kill.hits >= 1 and not run_task.done()  # fact 3: the cancel path ran while start was still pending,
        assert _container_status(cid) == "created"  # against a container that had not started

        await asyncio.sleep(1.5 + 1.0)  # let the start complete, with margin
        running = _inspect_container(cid)["State"]["Running"]
        # facts 4 and 5: on the unfixed code the start completes afterwards and the workload is running
        assert running is False, "the start completed after cancel() and the workload is still running"

        result = await asyncio.wait_for(run_task, timeout=10)  # fact 6: what the contract promises
        assert result.termination_reason == TerminationReason.CANCELLED
        assert result.exit_code == 137  # it was killed, not allowed to finish
        assert await backend.inspect(handle) == SandboxState.TERMINATED
    finally:
        await backend.destroy(handle)


# ======================================================================
# D11 outcome determinism (reconciliation §19.1: defect found October 6 2026)
#
# destroy() killing a container that run() is waiting on must give ONE
# outcome, decided by what CAUSED the death, not by whether run()'s exit-code
# read lands before or after the removal. The interleavings below are FORCED
# with events (never with sleeps), and every test asserts that the
# interleaving it names really happened, so none can pass vacuously.
# ======================================================================


async def _wait_container_running(container_id: str, timeout: float = 20.0) -> None:
    """Bounded readiness wait: poll until docker reports the container Running."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        proc = await asyncio.create_subprocess_exec(
            "docker", "inspect", "-f", "{{.State.Running}}", container_id,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await proc.communicate()
        if out.decode().strip() == "true":
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"container {container_id} never reached Running")


async def _docker_sigkill(container_id: str) -> None:
    proc = await asyncio.create_subprocess_exec(
        "docker", "kill", "--signal", "SIGKILL", container_id,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    await proc.wait()


@_needs_docker
@pytest.mark.asyncio
async def test_d11_destroy_during_run_is_error_when_run_reads_exit_137_before_the_removal(conc_backend, tmp_path):
    """Interleaving 1, the one that used to return COMPLETED: the container is
    killed, run() reads exit 137 while the container still exists, and only
    then is it removed."""
    request = SandboxRequest(command=("sleep", "20"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await conc_backend.create(request)
    container_id = conc_backend._handles[handle.handle_id].container_id
    inspected = asyncio.Event()
    read: dict[str, int | None] = {}
    real_inspect = conc_backend._inspect_exit_code
    real_remove = conc_backend._remove_container

    async def spy_inspect(cid):
        code = await real_inspect(cid)
        read["exit_code"] = code
        inspected.set()
        return code

    async def kill_then_remove_after_the_read(name):
        await _docker_sigkill(container_id)  # dead, but not yet removed
        await asyncio.wait_for(inspected.wait(), timeout=20)  # run() reads while the container exists
        return await real_remove(name)

    conc_backend._inspect_exit_code = spy_inspect
    conc_backend._remove_container = kill_then_remove_after_the_read
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await _wait_container_running(container_id)
    await conc_backend.destroy(handle)
    result = await asyncio.wait_for(run_task, timeout=20)
    assert read["exit_code"] == 137, "the forced interleaving did not happen (vacuous)"
    assert result.exit_code == 137
    assert result.termination_reason == TerminationReason.ERROR


@_needs_docker
@pytest.mark.asyncio
async def test_d11_destroy_during_run_is_error_when_the_removal_lands_before_run_reads_the_exit_code(conc_backend, tmp_path):
    """Interleaving 2: the removal completes first, so run() finds nothing to read."""
    request = SandboxRequest(command=("sleep", "20"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await conc_backend.create(request)
    container_id = conc_backend._handles[handle.handle_id].container_id
    removed = asyncio.Event()
    read: dict[str, int | None] = {}
    real_inspect = conc_backend._inspect_exit_code
    real_remove = conc_backend._remove_container

    async def spy_remove(name):
        ok = await real_remove(name)
        removed.set()
        return ok

    async def held_inspect(cid):
        await asyncio.wait_for(removed.wait(), timeout=20)  # not before the removal is done
        code = await real_inspect(cid)
        read["exit_code"] = code
        return code

    conc_backend._remove_container = spy_remove
    conc_backend._inspect_exit_code = held_inspect
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await _wait_container_running(container_id)
    await conc_backend.destroy(handle)
    result = await asyncio.wait_for(run_task, timeout=20)
    assert removed.is_set() and read["exit_code"] is None, "the forced interleaving did not happen (vacuous)"
    assert result.exit_code is None
    assert result.termination_reason == TerminationReason.ERROR


@_needs_docker
@pytest.mark.asyncio
async def test_d11_a_workload_that_exits_137_by_itself_is_completed_not_error(conc_backend, tmp_path):
    """Exit 137 alone decides nothing: with no destroy and no cancel, a process
    that SIGKILLs itself is an ordinary completion (and not an error)."""
    request = SandboxRequest(command=("sh", "-c", "sh -c 'kill -9 $$'; exit $?"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await conc_backend.create(request)
    try:
        result = await conc_backend.run(handle, request)
        assert result.exit_code == 137
        assert result.termination_reason == TerminationReason.COMPLETED
    finally:
        await conc_backend.destroy(handle)


@_needs_docker
@pytest.mark.asyncio
async def test_d11_destroying_one_sandbox_does_not_change_another_sandboxs_outcome(conc_backend, tmp_path):
    """The marker is per handle: B is destroyed while A, which ends by its own
    SIGKILL with exit 137 a few seconds later, is still running."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    req_a = SandboxRequest(command=("sh", "-c", "sleep 4; sh -c 'kill -9 $$'; exit $?"), policy=SandboxPolicy(workspace_dir=str(tmp_path / "a"), timeout_sec=30))
    req_b = SandboxRequest(command=("sleep", "30"), policy=SandboxPolicy(workspace_dir=str(tmp_path / "b"), timeout_sec=30))
    handle_a = await conc_backend.create(req_a)
    handle_b = await conc_backend.create(req_b)
    try:
        task_a = asyncio.ensure_future(conc_backend.run(handle_a, req_a))
        task_b = asyncio.ensure_future(conc_backend.run(handle_b, req_b))
        await _wait_container_running(conc_backend._handles[handle_a.handle_id].container_id)
        await _wait_container_running(conc_backend._handles[handle_b.handle_id].container_id)
        await conc_backend.destroy(handle_b)
        assert not task_a.done(), "A must still be running when B is destroyed (vacuous otherwise)"
        result_b = await asyncio.wait_for(task_b, timeout=20)
        result_a = await asyncio.wait_for(task_a, timeout=30)
        assert result_b.termination_reason == TerminationReason.ERROR
        assert result_a.exit_code == 137
        assert result_a.termination_reason == TerminationReason.COMPLETED
    finally:
        await conc_backend.destroy(handle_a)
        await conc_backend.destroy(handle_b)


@_needs_docker
@pytest.mark.asyncio
async def test_d11_cancel_then_destroy_during_run_is_cancelled(conc_backend, tmp_path):
    """Precedence is causal and fixed: OOM, then cancel, then destroy, then a
    missing exit code, then a normal completion. The read is held until the
    removal is done so that both flags are set when run() classifies."""
    request = SandboxRequest(command=("sleep", "20"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await conc_backend.create(request)
    container_id = conc_backend._handles[handle.handle_id].container_id
    removed = asyncio.Event()
    real_inspect = conc_backend._inspect_exit_code
    real_remove = conc_backend._remove_container

    async def spy_remove(name):
        ok = await real_remove(name)
        removed.set()
        return ok

    async def held_inspect(cid):
        await asyncio.wait_for(removed.wait(), timeout=20)
        return await real_inspect(cid)

    conc_backend._remove_container = spy_remove
    conc_backend._inspect_exit_code = held_inspect
    run_task = asyncio.ensure_future(conc_backend.run(handle, request))
    await _wait_container_running(container_id)
    await conc_backend.cancel(handle)
    await conc_backend.destroy(handle)
    result = await asyncio.wait_for(run_task, timeout=20)
    assert removed.is_set()
    assert result.termination_reason == TerminationReason.CANCELLED


@_needs_docker
@pytest.mark.asyncio
async def test_d11_a_destroy_that_fails_before_any_run_does_not_mislabel_a_later_run(conc_backend, tmp_path):
    """The marker records a destroy of a RUNNING sandbox only (the D6 lesson,
    as for cancel): a failed destroy of a sandbox that never ran must not turn
    a later, perfectly normal run into an error."""
    request = SandboxRequest(command=("sh", "-c", "exit 0"), policy=SandboxPolicy(workspace_dir=str(tmp_path), timeout_sec=30))
    handle = await conc_backend.create(request)
    real_remove = conc_backend._remove_container

    async def cannot_confirm(name):
        return False  # "removal could not be confirmed": the record is retained

    conc_backend._remove_container = cannot_confirm
    with pytest.raises(DockerBackendError):
        await conc_backend.destroy(handle)
    conc_backend._remove_container = real_remove
    try:
        result = await conc_backend.run(handle, request)
        assert result.exit_code == 0
        assert result.termination_reason == TerminationReason.COMPLETED
    finally:
        await conc_backend.destroy(handle)


# ======================================================================
# B11 -- per-sandbox network lifecycle (master specification sections 4.1,
# 8, 9, 10 and 14; TC-08 to TC-11, TC-13, TC-14).
#
# Two tiers, as everywhere in this file.
#
#   (1) A FAKE DAEMON. `_FakeDaemon` replaces the docker CLI at the same
#       boundary the D10 injector uses (`asyncio.create_subprocess_exec`)
#       with an in-memory model of exactly the commands the backend sends:
#       info, inspect (image digest), network ls/create/inspect/rm, create,
#       ps, rm. It needs no Docker, so these tests run everywhere, in the
#       hosted CI too. HONESTY NOTE, as for D10: a test on the fake proves
#       THIS BACKEND'S LOGIC (the order of steps, what it gives back, what it
#       retains, what the reaper may touch). It is no evidence about what a
#       real daemon does; that is what tier 2 is for. The fake refuses what
#       the real daemon refuses and that the backend relies on: a duplicate
#       network name, a network with an attached container, an exhausted
#       address pool.
#
#   (2) A REAL DAEMON (`@_needs_docker`): the topology the daemon really
#       builds, the capacity probe against its real address pools, real
#       concurrent create/destroy, a real controller process killed with
#       SIGKILL and reaped by a peer, and TC-14 against the real procfs.
#
# The lease holder processes in the reaper tests are real processes killed
# with a real SIGKILL: the proof of death the reaper uses is the kernel
# releasing a lock, and a mock of that would test nothing.
# ======================================================================

import hashlib  # noqa: E402  (kept next to the harness that uses it)

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SBX_LABEL = "ocbrain.sandbox"
_SLOT_PREFIX = "ocbrain-sbxnet-"


class _FakeProc:
    def __init__(self, code: int = 0, out: str = "", err: str = "") -> None:
        self.returncode = code
        self._out = out.encode()
        self._err = err.encode()

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._out, self._err

    async def wait(self) -> int:
        return self.returncode

    def kill(self) -> None:
        pass


def _split_label(spec: str) -> tuple[str, str | None]:
    key, sep, value = spec.partition("=")
    return key, (value if sep else None)


class _FakeDaemon:
    """In-memory model of the docker CLI commands DockerBackend sends. Replaces
    `asyncio.create_subprocess_exec` for every `docker ...` call (anything else
    is passed through), and yields to the event loop on each call so concurrent
    tasks really interleave."""

    DIGEST = "example/image@sha256:" + "a" * 64

    def __init__(self, monkeypatch, *, pool_limit: int | None = None, daemon_id: str = "FAKE:DAEMON:ID") -> None:
        self.daemon_id = daemon_id
        self.pool_limit = pool_limit  # None: unlimited; else the most networks the daemon will hold
        self.networks: dict[str, dict] = {}
        self.containers: dict[str, dict] = {}
        self.calls: list[tuple[str, ...]] = []
        self.refuse_network_rm = False
        self.inspect_mutator = None  # callable(element) applied to `network inspect` output only
        self.after_name_listing = None  # callable() run once after a bare `network ls --format {{.Name}}`
        self.canary_image_present = True
        self.refuse_canary_rm = False
        self.canary_exit = 0
        self.canary_output = "ocbrain-canary positive=0 negative=1\n"
        self.on_canary = None  # callable(argv) run while the canary "runs"
        self.peak_sandbox_networks = 0
        self._serial = 0
        real_exec = asyncio.create_subprocess_exec

        async def fake_exec(*argv, **kwargs):
            if not argv or argv[0] != "docker":
                return await real_exec(*argv, **kwargs)
            await asyncio.sleep(0)
            self.calls.append(tuple(argv[1:]))
            return self._dispatch(list(argv[1:]))

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    # -- model helpers ------------------------------------------------

    def _next(self) -> int:
        self._serial += 1
        return self._serial

    def _ident(self, kind: str, name: str, serial: int) -> str:
        return hashlib.sha256(f"{kind}:{name}:{serial}".encode()).hexdigest()

    def add_network(self, name: str, labels: dict[str, str] | None = None, options: dict[str, str] | None = None,
                    internal: bool = True, ipv6: bool = False, driver: str = "bridge") -> str:
        serial = self._next()
        subnet = f"172.{20 + serial // 250}.{serial % 250}"
        self.networks[name] = {
            "Name": name,
            "Id": self._ident("net", name, serial),
            "Driver": driver,
            "Internal": internal,
            "EnableIPv6": ipv6,
            "Options": dict(options or {}),
            "Labels": dict(labels or {}),
            "IPAM": {"Config": [{"Subnet": f"{subnet}.0/24", "Gateway": f"{subnet}.1"}]},
            "Containers": {},
        }
        self.peak_sandbox_networks = max(self.peak_sandbox_networks, len(self.sandbox_networks()))
        return name

    def add_container(self, name: str, labels: dict[str, str] | None = None, network: str = "none") -> str:
        serial = self._next()
        cid = self._ident("ctr", name, serial)
        self.containers[cid] = {"id": cid, "name": name, "labels": dict(labels or {}), "network": network}
        return cid

    def sandbox_networks(self) -> set[str]:
        return {n for n, rec in self.networks.items() if rec["Labels"].get(_SBX_LABEL) == "1"}

    def probe_networks(self) -> set[str]:
        return {n for n, rec in self.networks.items() if "ocbrain.sandbox.probe" in rec["Labels"]}

    def container_names(self) -> set[str]:
        return {rec["name"] for rec in self.containers.values()}

    def calls_matching(self, *prefix: str) -> list[tuple[str, ...]]:
        return [c for c in self.calls if c[: len(prefix)] == prefix]

    # -- the CLI ------------------------------------------------------

    def _dispatch(self, argv: list[str]) -> _FakeProc:
        head = argv[0] if argv else ""
        if head == "info":
            return _FakeProc(out=self.daemon_id + "\n")
        if head == "inspect":
            if "{{index .RepoDigests 0}}" in argv:
                return _FakeProc(out=self.DIGEST + "\n")
            return _FakeProc(1, "", "fake daemon: container inspect is not modelled")
        if head == "network":
            return self._network(argv[1:])
        if argv[:2] == ["image", "inspect"]:
            if not self.canary_image_present:
                return _FakeProc(1, "", "Error response from daemon: No such image")
            return _FakeProc(out="sha256:" + "b" * 64 + "\n")
        if head == "run":
            return self._run_canary(argv[1:])
        if head == "create":
            return self._create_container(argv[1:])
        if head == "ps":
            return self._ps(argv[1:])
        if head == "rm":
            return self._rm_container(argv[1:])
        return _FakeProc(1, "", f"fake daemon: unsupported command {argv!r}")

    def _matches(self, labels: dict[str, str], filters: list[str]) -> bool:
        for spec in filters:
            key, value = _split_label(spec)
            if key not in labels or (value is not None and labels[key] != value):
                return False
        return True

    def _network(self, a: list[str]) -> _FakeProc:
        verb = a[0] if a else ""
        rest = a[1:]
        if verb == "ls":
            return self._network_ls(rest)
        if verb == "create":
            return self._network_create(rest)
        if verb == "inspect":
            rec = self.networks.get(rest[-1])
            if rec is None:
                return _FakeProc(1, "", f"Error response from daemon: network {rest[-1]} not found")
            element = json.loads(json.dumps(rec))
            if self.inspect_mutator is not None:
                self.inspect_mutator(element)
            return _FakeProc(out=json.dumps([element]))
        if verb == "rm":
            return self._network_rm(rest[-1])
        return _FakeProc(1, "", f"fake daemon: unsupported network command {a!r}")

    def _network_ls(self, a: list[str]) -> _FakeProc:
        quiet = "-q" in a
        filters: list[str] = []
        fmt = None
        i = 0
        while i < len(a):
            if a[i] == "--filter":
                kind, _, spec = a[i + 1].partition("=")
                assert kind == "label", a[i + 1]
                filters.append(spec)
                i += 2
            elif a[i] == "--format":
                fmt = a[i + 1]
                i += 2
            else:
                i += 1
        chosen = [rec for rec in self.networks.values() if self._matches(rec["Labels"], filters)]
        if quiet:
            return _FakeProc(out="".join(rec["Id"] + "\n" for rec in chosen))
        if fmt == "{{.Name}}":
            proc = _FakeProc(out="".join(rec["Name"] + "\n" for rec in chosen))
            if not filters and self.after_name_listing is not None:
                hook, self.after_name_listing = self.after_name_listing, None
                hook()
            return proc
        if fmt is not None and fmt.startswith("{{.Name}} {{.Label"):
            return _FakeProc(out="".join(f'{rec["Name"]} {rec["Labels"].get("ocbrain.sandbox.owner", "")}\n' for rec in chosen))
        return _FakeProc(1, "", f"fake daemon: unsupported network ls {a!r}")

    def _network_create(self, a: list[str]) -> _FakeProc:
        driver, internal, ipv6 = "bridge", False, False
        options: dict[str, str] = {}
        labels: dict[str, str] = {}
        name = None
        i = 0
        while i < len(a):
            x = a[i]
            if x == "--driver":
                driver = a[i + 1]
                i += 2
            elif x == "--internal":
                internal = True
                i += 1
            elif x == "--ipv6=false":
                ipv6 = False
                i += 1
            elif x == "-o":
                k, _, v = a[i + 1].partition("=")
                options[k] = v
                i += 2
            elif x == "--label":
                k, _, v = a[i + 1].partition("=")
                labels[k] = v
                i += 2
            elif x.startswith("-"):
                return _FakeProc(1, "", f"fake daemon: unsupported network create flag {x!r}")
            else:
                name = x
                i += 1
        if name is None:
            return _FakeProc(1, "", "fake daemon: network create without a name")
        if name in self.networks:
            return _FakeProc(1, "", f"Error response from daemon: network with name {name} already exists")
        if self.pool_limit is not None and len(self.networks) >= self.pool_limit:
            return _FakeProc(
                1, "", "Error response from daemon: all predefined address pools have been fully subnetted"
            )
        self.add_network(name, labels, options, internal, ipv6, driver)
        return _FakeProc(out=self.networks[name]["Id"] + "\n")

    def _network_rm(self, target: str) -> _FakeProc:
        if self.refuse_network_rm:
            return _FakeProc(1, "", "Error response from daemon: simulated: network removal refused")
        name = next((n for n, rec in self.networks.items() if target in (n, rec["Id"])), None)
        if name is None:
            return _FakeProc(1, "", f"Error response from daemon: network {target} not found")
        # An exited container does not keep a network busy on a real daemon.
        if any(c["network"] == name and c.get("running", True) for c in self.containers.values()):
            return _FakeProc(1, "", f"Error response from daemon: error while removing network: network {name} has active endpoints")
        del self.networks[name]
        return _FakeProc(out=target + "\n")

    def _create_container(self, a: list[str]) -> _FakeProc:
        with_arg = {"--name", "--label", "--network", "--memory", "--pids-limit", "--security-opt", "-v", "-w", "-e"}
        name, network = None, "none"
        labels: dict[str, str] = {}
        i = 0
        while i < len(a):
            x = a[i]
            if x in with_arg:
                value = a[i + 1]
                if x == "--name":
                    name = value
                elif x == "--network":
                    network = value
                elif x == "--label":
                    k, _, v = value.partition("=")
                    labels[k] = v
                i += 2
            elif x.startswith("-"):
                i += 1
            else:
                break
        if name is None:
            return _FakeProc(1, "", "fake daemon: container create without a name")
        if network != "none" and network not in self.networks:
            return _FakeProc(1, "", f"Error response from daemon: network {network} not found")
        if any(c["name"] == name for c in self.containers.values()):
            return _FakeProc(1, "", f"Error response from daemon: Conflict. The container name {name} is already in use")
        return _FakeProc(out=self.add_container(name, labels, network) + "\n")

    def _run_canary(self, a: list[str]) -> _FakeProc:
        """`docker run` is only ever the canary. Like the real CLI without
        `--rm`, the container stays until it is removed."""
        name = a[a.index("--name") + 1]
        network = a[a.index("--network") + 1]
        labels = dict(a[i + 1].partition("=")[::2] for i, x in enumerate(a) if x == "--label")
        if network not in self.networks:
            return _FakeProc(125, "", f"Error response from daemon: network {network} not found")
        cid = self.add_container(name, labels, network)
        if self.on_canary is not None:
            self.on_canary(a)
        if cid in self.containers:
            self.containers[cid]["running"] = False  # a foreground run returns once it has exited
        return _FakeProc(self.canary_exit, self.canary_output)

    def _ps(self, a: list[str]) -> _FakeProc:
        filters = [a[i + 1].partition("=")[2] for i, x in enumerate(a) if x == "--filter"]
        ids = [cid for cid, rec in self.containers.items() if self._matches(rec["labels"], filters)]
        return _FakeProc(out="".join(i + "\n" for i in ids))

    def _rm_container(self, a: list[str]) -> _FakeProc:
        target = a[-1]
        cid = next((i for i, rec in self.containers.items() if target in (i, rec["name"])), None)
        if cid is None:
            return _FakeProc(1, "", f"Error: No such container: {target}")
        if self.refuse_canary_rm and self.containers[cid]["name"].startswith("ocbrain-sbxcanary-"):
            return _FakeProc(1, "", "Error response from daemon: simulated: removal refused")
        del self.containers[cid]
        return _FakeProc(out=target + "\n")


class _StubProxy:
    """Stands in for AllowlistProxy where the bind address is a fake gateway
    that no interface carries. Records what the backend asked for."""


@pytest.fixture
def stub_proxies(monkeypatch):
    made: list = []

    class Stub(_StubProxy):
        def __init__(self, bind_ip, allowed_hosts):
            self.bind_ip = bind_ip
            self.allowed_hosts = allowed_hosts
            self.running = False
            made.append(self)

        def start(self, port=0):
            self.running = True
            self.requested_port = port
            return 43128

        def stop(self):
            self.running = False

    monkeypatch.setattr(_docker_backend_module, "AllowlistProxy", Stub)
    return made


@pytest.fixture
def fake(monkeypatch):
    return _FakeDaemon(monkeypatch)


@pytest.fixture(autouse=True)
def _no_removal_retry_sleep(monkeypatch):
    # Bounded retries are tested for what they decide, not for how long they wait.
    monkeypatch.setattr(_docker_backend_module, "_NETWORK_REMOVE_RETRY_SEC", 0.0)


def _fake_backend(tmp_path, *, probe=8, state_name="state", **overrides) -> DockerBackend:
    """A backend wired like production except for the injection points: IPv6
    off, a fixed capacity (`probe=None` uses the real probe), a lease
    directory under `tmp_path`."""

    async def fixed() -> int:
        return probe

    kwargs: dict[str, object] = dict(
        ipv6_sources=_OFF_SOURCES,
        capacity_probe=fixed if probe is not None else None,
        state_dir=str(tmp_path / state_name),
        bridge_facts=_no_ipv6_bridge_facts,
    )
    kwargs.update(overrides)
    return DockerBackend(image_ref="example/image:tag", **kwargs)  # type: ignore[arg-type]


def _b11_request(tmp_path, name="ws", *, networked=True, command=("true",)) -> SandboxRequest:
    return SandboxRequest(
        command=command,
        policy=SandboxPolicy(
            workspace_dir=str(tmp_path / name),
            allowed_hosts=("example.com",) if networked else (),
            timeout_sec=20,
        ),
    )


def _assert_baseline(fake: _FakeDaemon, backend: DockerBackend, proxies: list) -> None:
    """Nothing of any sandbox is left: no network, no container, no handle, no
    slot, no running proxy, nothing in flight."""
    assert fake.sandbox_networks() == set()
    assert fake.container_names() == set()
    assert backend._handles == {}
    assert backend._creating == set()
    assert backend._stranded == {}
    if backend._limiter is not None:
        assert backend._limiter.in_use == 0
    assert [p.bind_ip for p in proxies if p.running] == []


def _lease_dir_of(tmp_path, fake: _FakeDaemon, state_name="state") -> str:
    return lease_dir_for_daemon(str(tmp_path / state_name), fake.daemon_id)


_HOLDER_SCRIPT = (
    "import sys, time\n"
    "from core.sandbox.backends._sandbox_network import OwnerLease\n"
    "lease = OwnerLease.acquire(lease_dir=sys.argv[1], owner_id=sys.argv[2])  # referenced: a dropped lease is released\n"
    "print('held', flush=True)\n"
    "time.sleep(300)\n"
)


def _spawn_lease_holder(lease_dir: str, owner: str) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, "-c", _HOLDER_SCRIPT, lease_dir, owner],
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(_REPO_ROOT)},
        cwd=str(_REPO_ROOT),
    )
    assert proc.stdout is not None and proc.stdout.readline().strip() == "held"
    return proc


def _kill(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGKILL)
    proc.wait(timeout=30)
    if proc.stdout is not None:
        proc.stdout.close()


def _owner_labels(owner: str, handle: str = "docker-000000000001") -> dict[str, str]:
    return {_SBX_LABEL: "1", "ocbrain.sandbox.handle": handle, "ocbrain.sandbox.owner": owner}


from core.sandbox.backends import _sandbox_network as _sn  # noqa: E402


# ---- the lifecycle of one networked sandbox (spec sections 4.1 and 10) ----


@pytest.mark.asyncio
async def test_b11_a_networked_sandbox_gets_a_network_of_its_own_and_gives_it_back(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    request = _b11_request(tmp_path)
    handle = await backend.create(request)
    state = backend._handles[handle.handle_id]
    name = state.network_name
    assert name == _SLOT_PREFIX + "00"
    record = fake.networks[name]
    # The network is the one section 4.1 describes, as judged by the same
    # validator the backend uses (an independent call, on the daemon's record).
    bridge = _sn.bridge_name_for_handle(handle.handle_id)
    labels = _sn.network_labels(handle_id=handle.handle_id, owner_id=backend._owner_id)
    gateway = _sn.validate_network_topology(
        json.loads(json.dumps(record)), network_name=name, bridge_name=bridge, labels=labels
    )
    assert record["Options"]["com.docker.network.bridge.name"] == bridge and bridge.startswith("ocbsbx")
    # The container is attached to it and to nothing else, and carries the owner.
    (container,) = fake.containers.values()
    assert container["network"] == name
    assert container["labels"]["ocbrain.owner"] == backend._owner_id
    # The proxy listens on THIS network's gateway, and nowhere else.
    (proxy,) = stub_proxies
    assert proxy.bind_ip == gateway and proxy.running
    assert backend._limiter is not None and backend._limiter.in_use == 1
    # The retired shared network was neither created nor touched.
    assert _SANDBOX_NETWORK_NAME not in fake.networks
    assert not any(_SANDBOX_NETWORK_NAME in " ".join(c) for c in fake.calls)

    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)
    rm_container = next(i for i, c in enumerate(fake.calls) if c[:2] == ("rm", "-f") and c[2] == state.container_name)
    rm_network = next(i for i, c in enumerate(fake.calls) if c[:2] == ("network", "rm"))
    assert rm_container < rm_network, "the network was removed before the container that is attached to it"
    assert not os.path.exists(request.policy.workspace_dir)


@pytest.mark.asyncio
async def test_b11_each_concurrent_sandbox_has_a_different_network_bridge_and_gateway(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    handles = [await backend.create(_b11_request(tmp_path, f"w{i}")) for i in range(3)]
    states = [backend._handles[h.handle_id] for h in handles]
    names = [s.network_name for s in states]
    bridges = [fake.networks[n]["Options"]["com.docker.network.bridge.name"] for n in names]
    gateways = [p.bind_ip for p in stub_proxies]
    for values in (names, bridges, gateways):
        assert len(set(values)) == 3, values
    for h in handles:
        await backend.destroy(h)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_b11_a_sandbox_without_allowed_hosts_touches_no_network_and_takes_no_lease(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path, networked=False))
    (container,) = fake.containers.values()
    assert container["network"] == "none"
    assert not any(c[0] in ("network", "info") for c in fake.calls), fake.calls
    assert backend._lease is None and backend._limiter is None and stub_proxies == []
    assert not (tmp_path / "state").exists(), "a sandbox without a network must not create lease state"
    await backend.destroy(handle)
    assert fake.container_names() == set()


# ---- TC-08: nothing starts on a network that is not the one in section 4.1 ----


def _icc_on(e):
    e["Options"]["com.docker.network.bridge.enable_icc"] = "true"


def _other_bridge(e):
    e["Options"]["com.docker.network.bridge.name"] = "docker0"


_TC08_MUTATIONS = {
    "not-internal": lambda e: e.__setitem__("Internal", False),
    "ipv6-enabled": lambda e: e.__setitem__("EnableIPv6", True),
    "ipv6-flag-missing": lambda e: e.pop("EnableIPv6"),
    "wrong-driver": lambda e: e.__setitem__("Driver", "macvlan"),
    "icc-on": _icc_on,
    "other-bridge-name": _other_bridge,
    "labels-stripped": lambda e: e.__setitem__("Labels", {}),
    "ipv6-subnet-added": lambda e: e["IPAM"]["Config"].append({"Subnet": "fd00::/64", "Gateway": "fd00::1"}),
    "containers-attached": lambda e: e.__setitem__("Containers", {"abc": {"Name": "intruder"}}),
    "ipam-missing": lambda e: e.pop("IPAM"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("which", sorted(_TC08_MUTATIONS))
async def test_tc08_a_network_that_does_not_match_the_topology_is_refused_and_removed(fake, stub_proxies, tmp_path, which):
    backend = _fake_backend(tmp_path)
    fake.inspect_mutator = _TC08_MUTATIONS[which]
    request = _b11_request(tmp_path)
    with pytest.raises(DockerBackendError, match="topology|rejected|not match|expected"):
        await backend.create(request)
    assert fake.calls_matching("network", "inspect"), "vacuous: the network was never inspected"
    assert stub_proxies == [], "a proxy was started on a network that failed validation"
    assert fake.containers == {}, "a container was created on a network that failed validation"
    _assert_baseline(fake, backend, stub_proxies)
    assert not os.path.exists(request.policy.workspace_dir)


@pytest.mark.asyncio
async def test_tc08_a_daemon_that_returns_unreadable_inspect_output_is_refused(fake, stub_proxies, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path)
    real_dispatch = fake._dispatch

    def garbled(argv):
        if argv[:2] == ["network", "inspect"]:
            return _FakeProc(out="this is not json")
        return real_dispatch(argv)

    monkeypatch.setattr(fake, "_dispatch", garbled)
    with pytest.raises(DockerBackendError, match="unreadable"):
        await backend.create(_b11_request(tmp_path))
    _assert_baseline(fake, backend, stub_proxies)


# ---- the IPv6 guard through the backend (spec section 9, TC-14) ----


def _sources(disable_all: str, disable_default: str, *, ipv6_dir=True) -> Ipv6Sources:
    values = {"all": disable_all, "default": disable_default}
    return Ipv6Sources(lambda: True, lambda: ipv6_dir, lambda scope: values[scope])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "sources",
    [
        pytest.param(_sources("0", "0"), id="on"),
        pytest.param(_sources("1", "0"), id="default-on"),
        pytest.param(_sources("0", "1"), id="all-on"),
        pytest.param(_sources("", ""), id="unrecognised"),
        pytest.param(Ipv6Sources(lambda: False, lambda: False, lambda s: "1"), id="procfs-unreadable"),
    ],
)
async def test_tc14_a_host_with_ipv6_on_or_unknown_refuses_a_networked_sandbox_before_creating_anything(
    fake, stub_proxies, tmp_path, sources
):
    backend = _fake_backend(tmp_path, ipv6_sources=sources)
    with pytest.raises(DockerBackendIPv6RefusedError) as excinfo:
        await backend.create(_b11_request(tmp_path))
    assert isinstance(excinfo.value, DockerBackendError)
    assert not any(c[0] in ("network", "info", "create") for c in fake.calls), fake.calls
    assert stub_proxies == [] and fake.containers == {} and fake.networks == {}
    _assert_baseline(fake, backend, stub_proxies)
    # A sandbox with no network is not affected by IPv6 at all.
    handle = await backend.create(_b11_request(tmp_path, "plain", networked=False))
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc14_a_guard_that_itself_fails_refuses_the_sandbox(fake, stub_proxies, tmp_path):
    def broken() -> bool:
        raise RuntimeError("procfs exploded")

    backend = _fake_backend(tmp_path, ipv6_sources=Ipv6Sources(broken, lambda: False, lambda s: "1"))
    with pytest.raises(DockerBackendError):
        await backend.create(_b11_request(tmp_path))
    assert fake.networks == {} and stub_proxies == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "facts, error_type",
    [
        pytest.param(BridgeIpv6Facts(True, True, True, "0", None), DockerBackendIPv6RefusedError, id="bridge-ipv6-on"),
        pytest.param(BridgeIpv6Facts(True, True, True, None, "PermissionError: denied"), DockerBackendIPv6RefusedError, id="bridge-unreadable"),
        pytest.param(BridgeIpv6Facts(False, True, False, None), DockerBackendError, id="bridge-not-visible"),
        pytest.param(BridgeIpv6Facts(True, False, False, None), DockerBackendError, id="procfs-unreadable"),
    ],
)
async def test_tc14_a_bridge_whose_own_ipv6_state_is_not_off_is_refused_and_removed(
    fake, stub_proxies, tmp_path, facts, error_type
):
    backend = _fake_backend(tmp_path, bridge_facts=lambda bridge: facts)
    with pytest.raises(error_type):
        await backend.create(_b11_request(tmp_path))
    assert fake.calls_matching("network", "create"), "vacuous: the network was never created"
    assert stub_proxies == []
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc14_the_bridge_facts_reader_is_asked_for_the_sandbox_bridge_name(fake, stub_proxies, tmp_path):
    asked: list[str] = []

    def reader(bridge: str) -> BridgeIpv6Facts:
        asked.append(bridge)
        return _no_ipv6_bridge_facts(bridge)

    backend = _fake_backend(tmp_path, bridge_facts=reader)
    handle = await backend.create(_b11_request(tmp_path))
    assert asked == [_sn.bridge_name_for_handle(handle.handle_id)]
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc14_without_injection_the_backend_reads_the_real_procfs(tmp_path):
    """No daemon needed: the guard alone, with the real sources. The expected
    answer is computed here, independently, from the same files."""
    backend = DockerBackend(image_ref="example/image:tag", state_dir=str(tmp_path / "state"))
    net, ipv6 = "/proc/sys/net", "/proc/sys/net/ipv6"
    if not os.path.isdir(net):
        expect_refused = True
    elif not os.path.isdir(ipv6):
        expect_refused = False
    else:
        values = []
        for scope in ("all", "default"):
            try:
                with open(f"{ipv6}/conf/{scope}/disable_ipv6", encoding="ascii") as fh:
                    values.append(fh.read().strip())
            except OSError:
                values.append("unreadable")
        expect_refused = values != ["1", "1"]
    if expect_refused:
        with pytest.raises(DockerBackendIPv6RefusedError):
            await backend._enforce_ipv6_guard("docker-000000000000")
    else:
        await backend._enforce_ipv6_guard("docker-000000000000")


# ---- TC-13: capacity (spec section 8) ----


@pytest.mark.asyncio
async def test_tc13_the_limit_is_the_probe_result_and_a_full_host_refuses_without_creating_anything(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=3)
    handles = [await backend.create(_b11_request(tmp_path, f"w{i}")) for i in range(3)]
    assert backend._limiter is not None and backend._limiter.limit == 3
    before = set(fake.networks)
    refused = _b11_request(tmp_path, "w3")
    with pytest.raises(DockerBackendCapacityError) as excinfo:
        await backend.create(refused)
    assert isinstance(excinfo.value, DockerBackendError)
    assert set(fake.networks) == before and len(fake.containers) == 3
    assert not os.path.exists(refused.policy.workspace_dir)
    assert backend._creating == set()
    # Freeing one sandbox frees exactly one slot, and its name is reused.
    freed = backend._handles[handles[1].handle_id].network_name
    await backend.destroy(handles[1])
    again = await backend.create(_b11_request(tmp_path, "w4"))
    assert backend._handles[again.handle_id].network_name == freed
    for h in (handles[0], handles[2], again):
        await backend.destroy(h)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc13_a_host_that_can_hold_no_sandbox_network_refuses_every_networked_sandbox(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=0)
    with pytest.raises(DockerBackendCapacityError):
        await backend.create(_b11_request(tmp_path))
    assert fake.networks == {} and stub_proxies == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["many", None, -1, True, 2.5])
async def test_tc13_a_probe_that_returns_nonsense_is_an_error_never_the_ceiling(fake, stub_proxies, tmp_path, bad):
    async def probe():
        return bad

    backend = _fake_backend(tmp_path, capacity_probe=probe)
    with pytest.raises(DockerBackendError, match="refused"):
        await backend.create(_b11_request(tmp_path))
    assert backend._limiter is None and fake.networks == {}


@pytest.mark.asyncio
async def test_tc13_a_probe_that_raises_refuses_and_is_tried_again_by_the_next_create(fake, stub_proxies, tmp_path):
    attempts = []

    async def probe():
        attempts.append(1)
        if len(attempts) == 1:
            raise _sn.SandboxNetworkCapacityProbeError("simulated: the daemon did not answer")
        return 4

    backend = _fake_backend(tmp_path, capacity_probe=probe)
    with pytest.raises(DockerBackendError):
        await backend.create(_b11_request(tmp_path))
    handle = await backend.create(_b11_request(tmp_path, "second"))  # a failed measurement is not cached
    assert len(attempts) == 2 and backend._limiter is not None and backend._limiter.limit == 4
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc13_the_probe_runs_once_per_backend_not_once_per_sandbox(fake, stub_proxies, tmp_path):
    attempts = []

    async def probe():
        attempts.append(1)
        return 4

    backend = _fake_backend(tmp_path, capacity_probe=probe)
    handles = await asyncio.gather(*(backend.create(_b11_request(tmp_path, f"w{i}")) for i in range(3)))
    assert len(attempts) == 1
    for h in handles:
        await backend.destroy(h)


@pytest.mark.asyncio
async def test_tc13_the_real_probe_measures_the_address_pool_and_leaves_no_trace(fake, stub_proxies, tmp_path):
    # A daemon whose pool holds 6 networks, one of which is somebody else's.
    fake.pool_limit = 6
    fake.add_network("user-network", {}, internal=False)
    backend = _fake_backend(tmp_path, probe=None)
    handle = await backend.create(_b11_request(tmp_path))
    assert backend._limiter is not None and backend._limiter.limit == 5  # 6 minus the user's, none of ours yet
    assert fake.probe_networks() == set(), "the probe left networks behind"
    assert "user-network" in fake.networks
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc13_the_real_probe_is_capped_at_the_ceiling_and_counts_existing_sandbox_networks(fake, stub_proxies, tmp_path):
    first = _fake_backend(tmp_path, probe=29, state_name="state")
    held = [await first.create(_b11_request(tmp_path, f"a{i}")) for i in range(2)]
    second = _fake_backend(tmp_path, probe=None, state_name="state")
    handle = await second.create(_b11_request(tmp_path, "b0"))
    # 2 sandbox networks exist, the daemon would create 27 more probes: 29, the ceiling.
    assert second._limiter is not None and second._limiter.limit == _sn.MAX_CONCURRENT_SANDBOX_NETWORKS == 29
    assert fake.probe_networks() == set()
    for h in held:
        await first.destroy(h)
    await second.destroy(handle)
    _assert_baseline(fake, first, stub_proxies)
    _assert_baseline(fake, second, stub_proxies)


@pytest.mark.asyncio
async def test_tc13_a_probe_that_fails_for_any_reason_but_a_full_pool_is_an_error(fake, stub_proxies, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path, probe=None)
    inj = _DockerFailureInjector(monkeypatch, lambda argv: argv[1:3] == ("network", "create") and any("sbxprobe" in a for a in argv), "nonzero_exit")
    with pytest.raises(DockerBackendError, match="probe"):
        await backend.create(_b11_request(tmp_path))
    assert inj.hits >= 1 and backend._limiter is None
    assert fake.probe_networks() == set() and fake.sandbox_networks() == set()


@pytest.mark.asyncio
async def test_tc13_probe_networks_that_cannot_be_confirmed_removed_refuse_the_sandbox(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=None)
    fake.pool_limit = 3
    fake.refuse_network_rm = True
    with pytest.raises(DockerBackendError, match="confirmed removed"):
        await backend.create(_b11_request(tmp_path))
    assert fake.probe_networks(), "premise: the probe networks are still there"
    assert fake.sandbox_networks() == set(), "probe networks must never carry the sandbox label (they would be counted as capacity)"
    assert backend._limiter is None


@pytest.mark.asyncio
async def test_tc13_the_daemons_own_refusal_for_lack_of_address_space_is_a_capacity_refusal(fake, stub_proxies, tmp_path):
    # The local count says there is room; the daemon has none left.
    backend = _fake_backend(tmp_path, probe=5)
    fake.pool_limit = 0
    with pytest.raises(DockerBackendCapacityError):
        await backend.create(_b11_request(tmp_path))
    _assert_baseline(fake, backend, stub_proxies)


# ---- the reservation window (B03's open edge, closed here) ----


def test_b11_a_slot_reserved_and_never_received_is_reclaimed_once_before_refusing(tmp_path):
    backend = _fake_backend(tmp_path)
    limiter = _sn.NetworkSlotLimiter(1)
    limiter.reserve("docker-ghost")  # reserved by a create that was cancelled before it received the slot
    slot = backend._reserve_slot(limiter, "docker-new")
    assert limiter.held_owners() == {"docker-new"} and slot.owner == "docker-new"


def test_b11_a_slot_whose_create_is_still_in_flight_is_never_reclaimed(tmp_path):
    backend = _fake_backend(tmp_path)
    limiter = _sn.NetworkSlotLimiter(1)
    limiter.reserve("docker-busy")
    backend._creating.add("docker-busy")
    with pytest.raises(DockerBackendCapacityError):
        backend._reserve_slot(limiter, "docker-new")
    assert limiter.held_owners() == {"docker-busy"}


@pytest.mark.asyncio
async def test_b11_a_cancelled_create_leaves_no_slot_behind(fake, stub_proxies, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path, probe=1)
    # Hold create() at the inspection of its network, which exists by then.
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("network", "inspect"), "slow", delay=30.0)
    task = asyncio.ensure_future(backend.create(_b11_request(tmp_path)))
    for _ in range(5000):
        await asyncio.sleep(0.001)
        if inj.hits:
            break
    assert inj.hits and fake.sandbox_networks(), "vacuous: create() was not held with its network in place"
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    _assert_baseline(fake, backend, stub_proxies)
    inj.active = False
    handle = await backend.create(_b11_request(tmp_path, "after"))  # the single slot is usable again
    await backend.destroy(handle)


async def _hold_create_then_cancel_twice(fake, backend, stub_proxies, tmp_path, monkeypatch, *, rm_delay):
    """create() is held at the inspection of its network (which exists by then),
    cancelled once, and cancelled AGAIN while its own cleanup is in the middle
    of removing that network (`docker network rm` held for `rm_delay`)."""
    inspect_hold = _DockerFailureInjector(monkeypatch, _docker_cmd("network", "inspect"), "slow", delay=30.0)
    rm_hold = _DockerFailureInjector(monkeypatch, _docker_cmd("network", "rm"), "slow", delay=rm_delay)
    task = asyncio.ensure_future(backend.create(_b11_request(tmp_path)))
    for _ in range(5000):
        await asyncio.sleep(0.001)
        if inspect_hold.hits:
            break
    assert inspect_hold.hits and fake.sandbox_networks(), "vacuous: create() was not held with its network in place"
    task.cancel()
    for _ in range(5000):
        await asyncio.sleep(0.001)
        if rm_hold.hits:
            break
    assert rm_hold.hits and fake.sandbox_networks(), "vacuous: the cleanup was not in the middle of removing the network"
    task.cancel()
    return task


@pytest.mark.asyncio
async def test_b11_a_second_cancel_during_the_cleanup_cannot_leave_the_network_behind(fake, stub_proxies, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path, probe=1)
    task = await _hold_create_then_cancel_twice(fake, backend, stub_proxies, tmp_path, monkeypatch, rm_delay=0.3)
    with pytest.raises(asyncio.CancelledError):
        await task
    _assert_baseline(fake, backend, stub_proxies)  # the cleanup ran to the end although it was cancelled again
    assert backend._detached_unwinds == set()
    handle = await backend.create(_b11_request(tmp_path, "after"))  # the one slot is free again
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_b11_a_cleanup_that_outlasts_the_wait_finishes_in_the_background(fake, stub_proxies, tmp_path, monkeypatch):
    monkeypatch.setattr(_docker_backend_module, "_UNWIND_WAIT_SEC", 0.2)
    backend = _fake_backend(tmp_path, probe=1)
    task = await _hold_create_then_cancel_twice(fake, backend, stub_proxies, tmp_path, monkeypatch, rm_delay=1.0)
    started = time.monotonic()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert time.monotonic() - started < 0.9, "the caller stayed for the whole cleanup although that time is bounded"
    assert len(backend._detached_unwinds) == 1, "the unfinished cleanup must be held, not dropped"
    await asyncio.gather(*backend._detached_unwinds)
    await asyncio.sleep(0)
    assert backend._detached_unwinds == set()
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_b11_two_callers_of_the_lease_take_it_once(fake, tmp_path):
    backend = _fake_backend(tmp_path)
    first, second = await asyncio.gather(backend._ensure_lease(), backend._ensure_lease())
    assert first == second and backend._lease is not None and backend._lease.held
    assert len([n for n in os.listdir(first) if n.endswith(".lease")]) == 1


@pytest.mark.asyncio
async def test_b11_the_reaper_and_the_first_networked_create_do_not_race_for_the_lease(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    report, handle = await asyncio.gather(backend.reap_orphans(), backend.create(_b11_request(tmp_path)))
    assert report.failures == []
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_b11_a_capacity_probe_that_raises_refuses_with_a_backend_error_and_caches_nothing(fake, stub_proxies, tmp_path):
    async def broken() -> int:
        raise ValueError("the probe is broken")

    backend = _fake_backend(tmp_path, capacity_probe=broken)
    with pytest.raises(DockerBackendError, match="capacity probe failed.*ValueError"):
        await backend.create(_b11_request(tmp_path))
    assert backend._limiter is None, "a failed measurement must not be cached"
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_b11_a_lease_directory_that_cannot_be_listed_is_a_backend_error(fake, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path)

    def unreadable(_directory: str) -> list[str]:
        raise _sn.SandboxNetworkLeaseError("cannot list the lease directory: PermissionError")

    monkeypatch.setattr(_docker_backend_module, "list_lease_owner_ids", unreadable)
    with pytest.raises(DockerBackendError, match="could not list the leases"):
        await backend.reap_orphans()


# ---- TC-09: a failure at each step restores the baseline ----

_TC09_STEPS = {
    "daemon-id": lambda argv: argv[1:2] == ("info",),
    "list-networks": lambda argv: argv[1:3] == ("network", "ls") and "{{.Name}}" in argv,
    "network-create": lambda argv: argv[1:3] == ("network", "create"),
    "network-inspect": lambda argv: argv[1:3] == ("network", "inspect"),
    "container-create": lambda argv: argv[1:2] == ("create",),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["nonzero_exit", "spawn_error"])
@pytest.mark.parametrize("step", sorted(_TC09_STEPS))
async def test_tc09_a_failure_at_any_step_of_create_restores_the_baseline(fake, stub_proxies, tmp_path, monkeypatch, step, mode):
    backend = _fake_backend(tmp_path)
    request = _b11_request(tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _TC09_STEPS[step], mode)
    with pytest.raises((DockerBackendError, OSError)):
        await backend.create(request)
    assert inj.hits >= 1, "vacuous: the injected step never ran"
    _assert_baseline(fake, backend, stub_proxies)
    assert not os.path.exists(request.policy.workspace_dir)
    inj.active = False
    handle = await backend.create(_b11_request(tmp_path, "after"))  # and the backend is still usable
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
@pytest.mark.parametrize("exc_type", [RuntimeError, asyncio.CancelledError])
@pytest.mark.parametrize("step", ["network-create", "container-create"])
async def test_tc09_a_failure_after_the_daemon_really_did_the_work_is_still_unwound(
    fake, stub_proxies, tmp_path, monkeypatch, step, exc_type
):
    backend = _fake_backend(tmp_path)
    request = _b11_request(tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _TC09_STEPS[step], "fail_after_success", exc_type)
    with pytest.raises(exc_type):
        await backend.create(request)
    assert inj.hits >= 1
    if step == "network-create":
        assert fake.calls_matching("network", "create"), "vacuous"
    _assert_baseline(fake, backend, stub_proxies)
    assert not os.path.exists(request.policy.workspace_dir)


@pytest.mark.asyncio
async def test_tc09_a_proxy_that_cannot_start_leaves_no_network_behind(fake, stub_proxies, tmp_path, monkeypatch):
    backend = _fake_backend(tmp_path)

    def cannot_bind(self, port=0):
        raise OSError(99, "Cannot assign requested address")

    monkeypatch.setattr(_docker_backend_module.AllowlistProxy, "start", cannot_bind)
    with pytest.raises(DockerBackendError, match="could not bind"):
        await backend.create(_b11_request(tmp_path))
    assert fake.containers == {}
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc09_a_network_that_cannot_be_confirmed_removed_after_a_failed_create_keeps_its_slot_and_is_retried(
    fake, stub_proxies, tmp_path, monkeypatch
):
    backend = _fake_backend(tmp_path, probe=2)
    fake.refuse_network_rm = True
    inj = _DockerFailureInjector(monkeypatch, _TC09_STEPS["container-create"], "nonzero_exit")
    with pytest.raises(DockerBackendError):
        await backend.create(_b11_request(tmp_path))
    assert inj.hits >= 1
    assert len(fake.sandbox_networks()) == 1, "premise: the network could not be removed"
    assert len(backend._stranded) == 1, "an unconfirmed removal must be recorded, not forgotten"
    assert backend._limiter is not None and backend._limiter.in_use == 1, "its slot must stay held"
    assert [p for p in stub_proxies if p.running] == [] and fake.containers == {}
    # The failure clears; the next networked create removes it before it takes a slot of its own.
    inj.active = False
    fake.refuse_network_rm = False
    handle = await backend.create(_b11_request(tmp_path, "next"))
    assert backend._stranded == {}
    assert len(fake.sandbox_networks()) == 1 and backend._limiter.in_use == 1
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)


# ---- destroy() (spec section 10, teardown order) ----


@pytest.mark.asyncio
async def test_b11_destroy_retains_the_handle_and_the_slot_until_the_network_removal_is_confirmed(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=2)
    request = _b11_request(tmp_path)
    handle = await backend.create(request)
    fake.refuse_network_rm = True
    with pytest.raises(DockerBackendError, match="network"):
        await backend.destroy(handle)
    assert handle.handle_id in backend._handles, "the handle was dropped before the network was confirmed gone"
    assert backend._limiter is not None and backend._limiter.in_use == 1, "the slot was released early"
    assert fake.container_names() == set(), "the container is gone; only the network is left"
    assert os.path.exists(request.policy.workspace_dir), "the workspace is removed only after everything else is confirmed"
    assert [p for p in stub_proxies if p.running] == [], "the listener does not depend on the daemon"
    fake.refuse_network_rm = False
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)
    assert not os.path.exists(request.policy.workspace_dir)


@pytest.mark.asyncio
async def test_tc10_a_double_destroy_removes_once_and_returns_the_slot_once(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=2)
    handle = await backend.create(_b11_request(tmp_path))
    await asyncio.gather(backend.destroy(handle), backend.destroy(handle), backend.destroy(handle))
    await backend.destroy(handle)  # and once more, sequentially
    _assert_baseline(fake, backend, stub_proxies)
    assert len(fake.calls_matching("network", "rm")) == 1
    removed = [c[2] for c in fake.calls if c[:2] == ("rm", "-f")]
    assert [n.startswith("ocbrain-sbxcanary-") for n in removed] == [True, False]  # the canary, then the sandbox, once each
    # The limit did not open up: it is still 2.
    held = [await backend.create(_b11_request(tmp_path, f"w{i}")) for i in range(2)]
    with pytest.raises(DockerBackendCapacityError):
        await backend.create(_b11_request(tmp_path, "w2"))
    for h in held:
        await backend.destroy(h)


# ---- TC-10: concurrency ----


@pytest.mark.asyncio
async def test_tc10_ten_concurrent_create_destroy_cycles_leave_nothing(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=16)

    async def cycle(i: int) -> str:
        handle = await backend.create(_b11_request(tmp_path, f"w{i}"))
        name = backend._handles[handle.handle_id].network_name
        await asyncio.sleep(0)
        await backend.destroy(handle)
        return name

    for _ in range(3):
        names = await asyncio.gather(*(cycle(i) for i in range(10)))
        assert fake.peak_sandbox_networks <= 10
        assert len(names) == 10
        _assert_baseline(fake, backend, stub_proxies)
    assert len(set(p.bind_ip for p in stub_proxies)) >= 10


@pytest.mark.asyncio
async def test_tc10_concurrent_creates_beyond_the_limit_get_exactly_the_limit(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path, probe=5)
    results = await asyncio.gather(
        *(backend.create(_b11_request(tmp_path, f"w{i}")) for i in range(12)), return_exceptions=True
    )
    handles = [r for r in results if isinstance(r, SandboxHandle)]
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(handles) == 5, results
    assert all(isinstance(e, DockerBackendCapacityError) for e in errors) and len(errors) == 7, errors
    assert fake.peak_sandbox_networks <= 5
    assert len(fake.sandbox_networks()) == 5 == backend._limiter.in_use
    names = {backend._handles[h.handle_id].network_name for h in handles}
    assert names == {_SLOT_PREFIX + f"{i:02d}" for i in range(5)}
    await asyncio.gather(*(backend.destroy(h) for h in handles))
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
@pytest.mark.parametrize("round_", range(6))
async def test_tc10_destroy_racing_create_at_the_limit_never_overshoots_and_never_leaks(fake, stub_proxies, tmp_path, round_):
    backend = _fake_backend(tmp_path, probe=2)
    a = await backend.create(_b11_request(tmp_path, "a"))
    b = await backend.create(_b11_request(tmp_path, "b"))
    for _ in range(round_):  # a different alignment of the two tasks each round
        await asyncio.sleep(0)
    results = await asyncio.gather(backend.create(_b11_request(tmp_path, "c")), backend.destroy(a), return_exceptions=True)
    created, destroyed = results
    assert destroyed is None
    assert fake.peak_sandbox_networks <= 2
    assert isinstance(created, (SandboxHandle, DockerBackendCapacityError)), created
    assert len(fake.sandbox_networks()) == len(backend._handles) == backend._limiter.in_use
    survivors = [h for h in (b, created) if isinstance(h, SandboxHandle)]
    for h in survivors:
        await backend.destroy(h)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc10_two_controllers_on_one_daemon_never_hold_more_than_the_limit_between_them(fake, stub_proxies, tmp_path):
    a = _fake_backend(tmp_path, probe=3)
    b = _fake_backend(tmp_path, probe=3)
    results = await asyncio.gather(
        *(be.create(_b11_request(tmp_path, f"w{i}")) for i, be in enumerate([a, b] * 3)), return_exceptions=True
    )
    handles = [r for r in results if isinstance(r, SandboxHandle)]
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(handles) == 3 and len(errors) == 3, results
    assert all(isinstance(e, DockerBackendCapacityError) for e in errors), errors
    assert fake.peak_sandbox_networks == 3
    assert len(fake.sandbox_networks()) == 3
    assert a._limiter.in_use == len(a._handles) and b._limiter.in_use == len(b._handles)
    for be in (a, b):
        for hid in list(be._handles):
            await be.destroy(SandboxHandle(handle_id=hid, request_id="r", backend_name="docker", state=SandboxState.PROVISIONING))
    _assert_baseline(fake, a, stub_proxies)
    _assert_baseline(fake, b, stub_proxies)


@pytest.mark.asyncio
async def test_tc10_a_slot_a_peer_claims_an_instant_earlier_is_skipped_not_stolen(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    peer = uuid.uuid4().hex
    fake.after_name_listing = lambda: fake.add_network(_SLOT_PREFIX + "00", _owner_labels(peer, "docker-00000000beef"))
    handle = await backend.create(_b11_request(tmp_path))
    assert backend._handles[handle.handle_id].network_name == _SLOT_PREFIX + "01"
    created = [c[-1] for c in fake.calls_matching("network", "create")]
    assert created == [_SLOT_PREFIX + "00", _SLOT_PREFIX + "01"]
    assert fake.networks[_SLOT_PREFIX + "00"]["Labels"]["ocbrain.sandbox.owner"] == peer, "the peer's network was touched"
    await backend.destroy(handle)
    assert _SLOT_PREFIX + "00" in fake.networks


# ---- the owner lease fails closed (register Q34-4, decision record DR-6) ----


@pytest.mark.asyncio
async def test_b11_a_lease_directory_that_cannot_be_used_refuses_networked_sandboxes_and_only_those(fake, stub_proxies, tmp_path):
    not_a_directory = tmp_path / "state-is-a-file"
    not_a_directory.write_text("x")
    backend = _fake_backend(tmp_path, state_dir=str(not_a_directory))
    with pytest.raises(DockerBackendError, match="networked sandboxes refused"):
        await backend.create(_b11_request(tmp_path))
    assert fake.networks == {} and fake.containers == {} and stub_proxies == []
    handle = await backend.create(_b11_request(tmp_path, "plain", networked=False))  # no network, no lease needed
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_b11_the_owner_lease_is_held_for_the_life_of_the_backend_and_names_its_daemon(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path))
    lease_dir = _lease_dir_of(tmp_path, fake)
    assert _sn.list_lease_owner_ids(lease_dir) == [backend._owner_id]
    assert _sn.try_take_dead_lease(lease_dir, backend._owner_id) is None, "a live owner's lease must not be takeable"
    await backend.destroy(handle)
    assert _sn.list_lease_owner_ids(lease_dir) == [backend._owner_id], "the lease outlives individual sandboxes"


# ---- TC-11: the reaper (spec section 10) ----


def _populate(fake: _FakeDaemon, owner: str, slot: str, handle: str) -> str:
    network = _SLOT_PREFIX + slot
    fake.add_network(network, _owner_labels(owner, handle))
    fake.add_container(f"ocbrain-sandbox-{handle}", {"ocbrain.sandbox": "true", "ocbrain.owner": owner}, network=network)
    return network


@pytest.mark.asyncio
async def test_tc11_the_reaper_removes_exactly_what_a_dead_controller_left_and_nothing_else(fake, stub_proxies, tmp_path):
    lease_dir = _lease_dir_of(tmp_path, fake)
    dead, live, unknown = uuid.uuid4().hex, uuid.uuid4().hex, uuid.uuid4().hex
    dead_proc = _spawn_lease_holder(lease_dir, dead)
    live_proc = _spawn_lease_holder(lease_dir, live)
    try:
        _kill(dead_proc)  # SIGKILL: no cleanup code ran, the lease FILE remains, its lock is free
        assert os.path.exists(os.path.join(lease_dir, dead + ".lease"))
        dead_net = _populate(fake, dead, "05", "docker-00000000dead")
        fake.add_network(f"ocbrain-sbxprobe-{dead[:8]}-00", {"ocbrain.sandbox.probe": dead})
        live_net = _populate(fake, live, "06", "docker-00000000live")
        unknown_net = _populate(fake, unknown, "07", "docker-0000000000nk")
        fake.add_network(_SANDBOX_NETWORK_NAME, {}, internal=True)  # the retired shared network: unlabeled
        fake.add_network("some-user-net", {}, internal=False)
        fake.add_container("user-database", {"com.example.team": "data"})

        backend = _fake_backend(tmp_path)
        report = await backend.reap_orphans()

        assert report.reaped_owners == [dead]
        assert (report.removed_containers, report.removed_networks) == (1, 2)
        assert report.alive_owners == 1 and report.failures == []
        assert report.unknown_owner_networks == [unknown_net], "an owner with no lease is reported, not reaped"
        assert set(fake.networks) == {live_net, unknown_net, _SANDBOX_NETWORK_NAME, "some-user-net"}
        assert fake.container_names() == {"ocbrain-sandbox-docker-00000000live", "ocbrain-sandbox-docker-0000000000nk", "user-database"}
        assert not os.path.exists(os.path.join(lease_dir, dead + ".lease")), "a reaped owner's lease file is removed"
        assert os.path.exists(os.path.join(lease_dir, live + ".lease"))
        # The container went before its network: the fake refuses a network with an endpoint.
        assert dead_net not in fake.networks

        # The live peer dies; the next pass takes it and still nothing else.
        _kill(live_proc)
        second = await backend.reap_orphans()
        assert second.reaped_owners == [live] and second.alive_owners == 0
        assert set(fake.networks) == {unknown_net, _SANDBOX_NETWORK_NAME, "some-user-net"}
        assert fake.container_names() == {"ocbrain-sandbox-docker-0000000000nk", "user-database"}
    finally:
        _kill(dead_proc)
        _kill(live_proc)


@pytest.mark.asyncio
async def test_tc11_the_reaper_runs_before_the_first_networked_sandbox_gets_its_network(fake, stub_proxies, tmp_path):
    lease_dir = _lease_dir_of(tmp_path, fake)
    dead = uuid.uuid4().hex
    _kill(_spawn_lease_holder(lease_dir, dead))
    leftover = _populate(fake, dead, "00", "docker-00000000dead")
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path))
    assert backend._handles[handle.handle_id].network_name == leftover, "the dead owner's slot was freed and reused"
    assert "ocbrain-sandbox-docker-00000000dead" not in fake.container_names()
    reap = next(i for i, c in enumerate(fake.calls) if c[:2] == ("network", "rm"))
    claim = next(i for i, c in enumerate(fake.calls) if c[:2] == ("network", "create"))
    assert reap < claim
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc11_a_controller_killed_with_a_sandbox_in_flight_is_reaped_by_its_peer(fake, stub_proxies, tmp_path):
    """The kill, in this process: the dying controller's lock is released the way
    the kernel releases it (its descriptor closes) and nothing else is cleaned up."""
    victim = _fake_backend(tmp_path)
    await victim.create(_b11_request(tmp_path, "v"))
    victim_net = next(iter(fake.sandbox_networks()))
    survivor = _fake_backend(tmp_path)
    mine = await survivor.create(_b11_request(tmp_path, "s"))
    my_net = survivor._handles[mine.handle_id].network_name
    assert my_net != victim_net

    assert victim._lease is not None and victim._lease._fd is not None
    os.close(victim._lease._fd)
    victim._lease._fd = None

    report = await survivor.reap_orphans()
    assert report.reaped_owners == [victim._owner_id]
    assert (report.removed_containers, report.removed_networks) == (1, 1)
    assert fake.sandbox_networks() == {my_net}
    assert len(fake.containers) == 1 and next(iter(fake.containers.values()))["labels"]["ocbrain.owner"] == survivor._owner_id
    again = await survivor.reap_orphans()
    assert again.reaped_owners == [] and (again.removed_containers, again.removed_networks) == (0, 0)
    await survivor.destroy(mine)


@pytest.mark.asyncio
async def test_tc11_a_full_host_reaps_a_peer_that_died_after_this_controller_started_and_then_succeeds(fake, stub_proxies, tmp_path):
    victim = _fake_backend(tmp_path, probe=2)
    await victim.create(_b11_request(tmp_path, "v"))          # slot 00
    survivor = _fake_backend(tmp_path, probe=2)
    kept = await survivor.create(_b11_request(tmp_path, "s1"))  # slot 01: the host is now full
    assert fake.sandbox_networks() == {_SLOT_PREFIX + "00", _SLOT_PREFIX + "01"}
    assert victim._lease is not None and victim._lease._fd is not None
    os.close(victim._lease._fd)
    victim._lease._fd = None
    fresh = await survivor.create(_b11_request(tmp_path, "s2"))  # no free name: reap once, then claim
    assert survivor._handles[fresh.handle_id].network_name == _SLOT_PREFIX + "00"
    assert not any(rec["labels"].get("ocbrain.owner") == victim._owner_id for rec in fake.containers.values())
    for h in (kept, fresh):
        await survivor.destroy(h)


@pytest.mark.asyncio
async def test_tc11_a_host_that_stays_full_after_reaping_is_a_capacity_refusal_that_creates_nothing(fake, stub_proxies, tmp_path):
    other = _fake_backend(tmp_path, probe=1)
    await other.create(_b11_request(tmp_path, "o"))
    mine = _fake_backend(tmp_path, probe=1)
    with pytest.raises(DockerBackendCapacityError):
        await mine.create(_b11_request(tmp_path, "m"))
    assert len(fake.sandbox_networks()) == 1 and len(fake.containers) == 1
    assert mine._limiter is not None and mine._limiter.in_use == 0 and mine._creating == set()


@pytest.mark.asyncio
async def test_tc11_networks_with_no_lease_are_never_reaped_but_a_refusal_names_them(fake, stub_proxies, tmp_path):
    """What a host reboot used to do to a temporary lease directory (section
    25.5): networks of an owner that left no lease hold their slots for good.
    They must survive the reaper, and the refusal must say why the host that
    runs nothing is full, so an operator can act."""
    orphans = [_populate(fake, uuid.uuid4().hex, f"{i:02d}", f"docker-00000000000{i}") for i in range(2)]
    backend = _fake_backend(tmp_path, probe=2)
    with pytest.raises(DockerBackendCapacityError) as excinfo:
        await backend.create(_b11_request(tmp_path))
    message = str(excinfo.value)
    assert all(name in message for name in orphans), message
    assert "docker network rm" in message and "left no lease" in message, message
    assert set(fake.networks) == set(orphans), "a network whose owner cannot be shown dead was removed"
    assert len(fake.containers) == 2
    _assert_baseline_of_own(backend)


def _assert_baseline_of_own(backend: DockerBackend) -> None:
    assert backend._handles == {} and backend._creating == set() and backend._stranded == {}
    assert backend._limiter is not None and backend._limiter.in_use == 0


@pytest.mark.asyncio
async def test_tc11_a_removal_that_fails_is_reported_keeps_the_lease_and_is_retried_by_the_next_pass(fake, stub_proxies, tmp_path):
    lease_dir = _lease_dir_of(tmp_path, fake)
    dead = uuid.uuid4().hex
    _kill(_spawn_lease_holder(lease_dir, dead))
    _populate(fake, dead, "03", "docker-00000000dead")
    backend = _fake_backend(tmp_path)
    fake.refuse_network_rm = True
    report = await backend.reap_orphans()  # must not raise
    assert report.reaped_owners == [] and report.failures and "networks" in report.failures[0]
    assert os.path.exists(os.path.join(lease_dir, dead + ".lease")), "the proof of death must survive a failed pass"
    fake.refuse_network_rm = False
    retry = await backend.reap_orphans()
    assert retry.reaped_owners == [dead] and retry.failures == []
    assert fake.networks == {} and fake.containers == {}


@pytest.mark.asyncio
async def test_tc11_a_daemon_that_cannot_be_listed_is_a_failed_pass_not_a_clean_one(fake, stub_proxies, tmp_path, monkeypatch):
    lease_dir = _lease_dir_of(tmp_path, fake)
    dead = uuid.uuid4().hex
    _kill(_spawn_lease_holder(lease_dir, dead))
    _populate(fake, dead, "03", "docker-00000000dead")
    backend = _fake_backend(tmp_path)
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("ps"), "nonzero_exit")
    report = await backend.reap_orphans()
    assert inj.hits >= 1 and report.reaped_owners == [] and report.failures
    assert fake.container_names() and fake.networks, "nothing may be removed on the strength of a failed listing"
    assert os.path.exists(os.path.join(lease_dir, dead + ".lease"))


@pytest.mark.asyncio
async def test_tc11_the_reaper_never_touches_this_controllers_own_sandboxes(fake, stub_proxies, tmp_path):
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path))
    network = backend._handles[handle.handle_id].network_name
    report = await backend.reap_orphans()
    assert report.reaped_owners == [] and (report.removed_containers, report.removed_networks) == (0, 0)
    assert report.alive_owners == 0, "the reaper looked at its own lease as if it were a peer's"
    assert network in fake.networks and len(fake.containers) == 1
    await backend.destroy(handle)


@pytest.mark.asyncio
async def test_tc11_a_peer_that_holds_its_lease_is_alive_however_many_networks_it_holds(fake, stub_proxies, tmp_path):
    lease_dir = _lease_dir_of(tmp_path, fake)
    peer = uuid.uuid4().hex
    proc = _spawn_lease_holder(lease_dir, peer)
    try:
        for i in range(4):
            _populate(fake, peer, f"{i:02d}", f"docker-0000000000p{i}")
        backend = _fake_backend(tmp_path)
        report = await backend.reap_orphans()
        assert report.reaped_owners == [] and report.alive_owners == 1
        assert len(fake.sandbox_networks()) == 4 and len(fake.containers) == 4
    finally:
        _kill(proc)


# ---- observability (INV-9) ----


@pytest.mark.asyncio
async def test_b11_every_network_decision_leaves_a_structured_record(fake, stub_proxies, tmp_path, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path))
    fake.inspect_mutator = _TC08_MUTATIONS["icc-on"]
    with pytest.raises(DockerBackendError):
        await backend.create(_b11_request(tmp_path, "bad"))
    await backend.destroy(handle)
    events = [r.sandbox_network_event for r in caplog.records if hasattr(r, "sandbox_network_event")]
    names = [e["event"] for e in events]
    for expected in (
        "sandbox_network_lease_held",
        "sandbox_network_reaper_pass",
        "sandbox_network_limiter_ready",
        "sandbox_network_created",
        "sandbox_network_topology_ok",
        "sandbox_network_topology_rejected",
    ):
        assert expected in names, (expected, names)
    created = next(e for e in events if e["event"] == "sandbox_network_created")
    assert created["handle"] == handle.handle_id and created["owner"] == backend._owner_id
    assert created["bridge"] == _sn.bridge_name_for_handle(handle.handle_id)
    rejected = next(e for e in events if e["event"] == "sandbox_network_topology_rejected")
    assert any("enable_icc" in p for p in rejected["problems"])


# ======================================================================
# B11, tier 2 -- the real daemon.
# ======================================================================


def _docker_json(*args: str):
    return json.loads(subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout)


def _network_exists(name: str) -> bool:
    return subprocess.run(["docker", "network", "inspect", name], capture_output=True).returncode == 0


def _networked_request(tmp_path, name="ws", command=("sleep", "30")) -> SandboxRequest:
    return SandboxRequest(
        command=command,
        policy=SandboxPolicy(workspace_dir=str(tmp_path / name), allowed_hosts=("example.com",), timeout_sec=30),
    )


@_needs_docker
@pytest.mark.asyncio
async def test_b11_real_a_networked_sandbox_gets_the_network_the_specification_describes(net_backend, tmp_path):
    retired_before = _network_exists(_SANDBOX_NETWORK_NAME)
    before = _d10_snapshot()
    handle = await net_backend.create(_networked_request(tmp_path))
    try:
        state = net_backend._handles[handle.handle_id]
        (element,) = _docker_json("network", "inspect", state.network_name)
        bridge = _sn.bridge_name_for_handle(handle.handle_id)
        gateway = validate_network_topology(
            element,
            network_name=state.network_name,
            bridge_name=bridge,
            labels=_sn.network_labels(handle_id=handle.handle_id, owner_id=net_backend._owner_id),
        )
        assert state.network_name.startswith(_SLOT_PREFIX)
        assert element["Internal"] is True and element["EnableIPv6"] is False
        assert os.path.lexists(f"/sys/class/net/{bridge}"), "the bridge must be visible to the controller (the proxy binds its gateway)"
        info = _inspect_container(state.container_id)
        assert set(info["NetworkSettings"]["Networks"]) == {state.network_name}
        assert info["HostConfig"]["NetworkMode"] == state.network_name
        assert info["Config"]["Labels"]["ocbrain.owner"] == net_backend._owner_id
        assert state.proxy is not None and state.proxy._bind_ip == gateway
        assert f"HTTPS_PROXY=http://{gateway}:" in " ".join(info["Config"]["Env"])
    finally:
        await net_backend.destroy(handle)
    _assert_nothing_leaked(before)
    assert _network_exists(_SANDBOX_NETWORK_NAME) == retired_before, "the retired shared network was created or removed"


@_needs_docker
@pytest.mark.asyncio
async def test_b11_real_two_networked_sandboxes_have_two_networks_and_two_bridges(net_backend, tmp_path):
    before = _d10_snapshot()
    handles = [await net_backend.create(_networked_request(tmp_path, f"w{i}")) for i in range(2)]
    try:
        states = [net_backend._handles[h.handle_id] for h in handles]
        assert states[0].network_name != states[1].network_name
        bridges = [
            _docker_json("network", "inspect", s.network_name)[0]["Options"]["com.docker.network.bridge.name"] for s in states
        ]
        assert bridges[0] != bridges[1]
        gateways = [s.proxy._bind_ip for s in states]
        assert gateways[0] != gateways[1]
    finally:
        for h in handles:
            await net_backend.destroy(h)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_tc13_real_the_probe_result_is_what_the_daemon_really_creates(tmp_path):
    backend = _networked_backend(_closeout_image(), capacity_probe=None)
    existing = len(_sandbox_network_names())
    result = await backend._probe_capacity()
    assert existing <= result <= _sn.MAX_CONCURRENT_SANDBOX_NETWORKS
    leftover = subprocess.run(
        ["docker", "network", "ls", "-q", "--filter", "label=ocbrain.sandbox.probe"], capture_output=True, text=True, check=True
    ).stdout.split()
    assert leftover == [], f"the probe left networks behind: {leftover}"
    # The daemon will really create that many more internal networks, all at once ...
    tag = uuid.uuid4().hex[:10]
    made: list[str] = []
    try:
        for i in range(result - existing):
            name = f"ocbrain-test-capacity-{tag}-{i:02d}"
            created = subprocess.run(
                ["docker", "network", "create", "--internal", "--label", f"ocbrain.test.capacity={tag}", name],
                capture_output=True, text=True,
            )
            assert created.returncode == 0, f"network {i + 1} of {result - existing} was refused: {created.stderr.strip()}"
            made.append(name)
    finally:
        for name in made:
            subprocess.run(["docker", "network", "rm", name], capture_output=True)
    left = subprocess.run(
        ["docker", "network", "ls", "-q", "--filter", f"label=ocbrain.test.capacity={tag}"], capture_output=True, text=True, check=True
    ).stdout.split()
    assert left == [], "harness: this test left networks behind"
    assert len(_sandbox_network_names()) == existing


@_needs_docker
def test_b11_real_the_daemon_refuses_all_but_one_of_many_concurrent_creates_of_one_network_name():
    """The claim by name (DR-6) rests on this: when many CLI processes create the
    same network name at once, the daemon makes exactly one and refuses the rest
    with the message `_is_name_conflict` recognises. A fake daemon cannot show
    that; only a real one can."""
    tag = uuid.uuid4().hex[:10]
    name = f"ocbrain-test-namerace-{tag}"
    label = f"ocbrain.test.namerace={tag}"
    attempts = 12
    barrier = threading.Barrier(attempts)
    results: list[subprocess.CompletedProcess] = []

    def attempt() -> None:
        barrier.wait(timeout=60)
        results.append(
            subprocess.run(["docker", "network", "create", "--internal", "--label", label, name], capture_output=True, text=True)
        )

    threads = [threading.Thread(target=attempt) for _ in range(attempts)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=180)
        assert len(results) == attempts, "harness: not every attempt finished"
        made = [r for r in results if r.returncode == 0]
        refused = [r for r in results if r.returncode != 0]
        assert len(made) == 1, f"{len(made)} of {attempts} concurrent creates of one name succeeded"
        assert all(_docker_backend_module._is_name_conflict(r.stderr) for r in refused), [r.stderr.strip() for r in refused]
        named = subprocess.run(
            ["docker", "network", "ls", "-q", "--filter", f"label={label}"], capture_output=True, text=True, check=True
        ).stdout.split()
        assert len(named) == 1, f"the daemon holds {len(named)} networks named {name}"
    finally:
        ids = subprocess.run(
            ["docker", "network", "ls", "-q", "--filter", f"label={label}"], capture_output=True, text=True
        ).stdout.split()
        for network_id in ids:
            subprocess.run(["docker", "network", "rm", network_id], capture_output=True)


@_needs_docker
@pytest.mark.asyncio
async def test_tc10_real_two_controllers_racing_for_the_last_slot_never_exceed_it(started_proxies, tmp_path):
    """Two backends (two owners, one daemon, one lease directory) each believe
    one slot is free and create at the same moment: exactly one gets it, the
    other is refused with a capacity error, and the daemon never holds more
    sandbox networks than the limit."""

    async def one() -> int:
        return 1

    first = _networked_backend(_closeout_image(), capacity_probe=one)
    second = _networked_backend(_closeout_image(), capacity_probe=one)
    before = _d10_snapshot()
    handles: list[tuple[DockerBackend, object]] = []
    outcomes = await asyncio.gather(
        first.create(_d10_request(tmp_path / "a", ("true",))),
        second.create(_d10_request(tmp_path / "b", ("true",))),
        return_exceptions=True,
    )
    try:
        for backend, outcome in zip((first, second), outcomes):
            if not isinstance(outcome, BaseException):
                handles.append((backend, outcome))
        refused = [o for o in outcomes if isinstance(o, DockerBackendCapacityError)]
        unexpected = [o for o in outcomes if isinstance(o, BaseException) and not isinstance(o, DockerBackendCapacityError)]
        assert unexpected == [], unexpected
        assert len(handles) == 1 and len(refused) == 1, f"{len(handles)} created, {len(refused)} refused"
        assert len(_sandbox_network_names() - before["sandbox_networks"]) == 1
    finally:
        for backend, handle in handles:
            await backend.destroy(handle)  # type: ignore[arg-type]
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
@pytest.mark.parametrize("exc_type", [RuntimeError, asyncio.CancelledError])
async def test_b11_real_a_failure_after_the_network_really_exists_removes_it(d10_backend, started_proxies, monkeypatch, tmp_path, exc_type):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("network", "create"), "fail_after_success", exc_type)
    with pytest.raises(exc_type):
        await d10_backend.create(request)
    assert inj.hits >= 1
    assert d10_backend._handles == {} and d10_backend._stranded == {}
    assert not os.path.exists(request.policy.workspace_dir)
    _assert_nothing_leaked(before)  # includes sandbox_networks: the really-created network is gone


@_needs_docker
@pytest.mark.asyncio
async def test_b11_real_a_failure_to_inspect_the_new_network_removes_it(d10_backend, started_proxies, monkeypatch, tmp_path):
    before = _d10_snapshot()
    request = _d10_request(tmp_path, ("true",))
    inj = _DockerFailureInjector(monkeypatch, _docker_cmd("network", "inspect"), "nonzero_exit")
    with pytest.raises(DockerBackendError):
        await d10_backend.create(request)
    assert inj.hits >= 1 and started_proxies == []
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_tc10_real_eight_concurrent_create_destroy_cycles_leave_nothing(net_backend, tmp_path):
    before = _d10_snapshot()

    async def cycle(i: int) -> tuple[str, str]:
        handle = await net_backend.create(_networked_request(tmp_path, f"w{i}"))
        state = net_backend._handles[handle.handle_id]
        seen = (state.network_name, state.proxy._bind_ip)
        await net_backend.destroy(handle)
        return seen

    for _ in range(2):
        seen = await asyncio.gather(*(cycle(i) for i in range(8)))
        assert len(seen) == 8
        _assert_nothing_leaked(before)
        assert net_backend._handles == {} and net_backend._limiter.in_use == 0


@_needs_docker
@pytest.mark.asyncio
async def test_tc10_real_a_double_destroy_and_a_destroy_racing_a_create(tmp_path):
    async def two():
        return 2

    backend = _networked_backend(_closeout_image(), capacity_probe=two)
    before = _d10_snapshot()
    a = await backend.create(_networked_request(tmp_path, "a"))
    await asyncio.gather(backend.destroy(a), backend.destroy(a))
    await backend.destroy(a)
    assert backend._limiter.in_use == 0
    held = [await backend.create(_networked_request(tmp_path, f"h{i}")) for i in range(2)]
    results = await asyncio.gather(
        backend.create(_networked_request(tmp_path, "c")), backend.destroy(held[0]), return_exceptions=True
    )
    created = results[0]
    assert isinstance(created, (SandboxHandle, DockerBackendCapacityError)), created
    assert len(_sandbox_network_names() - before["sandbox_networks"]) == len(backend._handles) == backend._limiter.in_use
    for h in [held[1], created]:
        if isinstance(h, SandboxHandle):
            await backend.destroy(h)
    _assert_nothing_leaked(before)


_CRASHING_CONTROLLER = """
import asyncio, sys
from core.sandbox.backends._sandbox_network import BridgeIpv6Facts, Ipv6Sources
from core.sandbox.backends.docker_backend import DockerBackend
from core.sandbox.contracts import SandboxPolicy, SandboxRequest

async def probe():
    return 16

async def main():
    backend = DockerBackend(
        image_ref=sys.argv[1],
        ipv6_sources=Ipv6Sources(lambda: True, lambda: False, lambda scope: "1"),
        capacity_probe=probe,
        state_dir=sys.argv[2],
        bridge_facts=lambda bridge: BridgeIpv6Facts(True, True, False, None),
    )
    request = SandboxRequest(
        command=("sleep", "300"),
        policy=SandboxPolicy(workspace_dir=sys.argv[3], allowed_hosts=("example.com",)),
    )
    handle = await backend.create(request)
    print("READY", backend._owner_id, handle.handle_id, flush=True)
    await asyncio.sleep(300)

asyncio.run(main())
"""


@_needs_docker
@pytest.mark.asyncio
async def test_tc11_real_a_controller_killed_with_a_sandbox_in_place_is_reaped_by_its_peer(tmp_path):
    peer = _networked_backend(_closeout_image())
    before = _d10_snapshot()
    mine = await peer.create(_networked_request(tmp_path, "mine"))  # the survivor's own sandbox must survive the reaping
    child = subprocess.Popen(
        [sys.executable, "-c", _CRASHING_CONTROLLER, _closeout_image(), _test_state_dir(), str(tmp_path / "child-ws")],
        stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": str(_REPO_ROOT)}, cwd=str(_REPO_ROOT),
    )
    try:
        assert child.stdout is not None
        line = await asyncio.get_running_loop().run_in_executor(None, child.stdout.readline)
        parts = line.split()
        assert parts[:1] == ["READY"], f"the child controller did not come up: {line!r}"
        child_owner = parts[1]
        listed = subprocess.run(
            ["docker", "network", "ls", "--filter", f"label=ocbrain.sandbox.owner={child_owner}", "--format", "{{.Name}}"],
            capture_output=True, text=True, check=True,
        ).stdout.split()
        containers = subprocess.run(
            ["docker", "ps", "-aq", "--no-trunc", "--filter", f"label=ocbrain.owner={child_owner}"], capture_output=True, text=True, check=True
        ).stdout.split()
        assert len(listed) == 1 and len(containers) == 1, "premise: the child holds one network and one container"
        assert (await peer.reap_orphans()).reaped_owners == [], "the child is alive: nothing may be reaped"
        child.send_signal(signal.SIGKILL)
        child.wait(timeout=30)
        report = await peer.reap_orphans()
        assert report.reaped_owners == [child_owner]
        assert (report.removed_containers, report.removed_networks) == (1, 1)
        assert not _network_exists(listed[0])
        gone = subprocess.run(
            ["docker", "ps", "-aq", "--no-trunc", "--filter", f"label=ocbrain.owner={child_owner}"], capture_output=True, text=True, check=True
        ).stdout.split()
        assert gone == []
        assert peer._handles[mine.handle_id].network_name in _sandbox_network_names(), "the survivor's own network was reaped"
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGKILL)
        child.wait(timeout=30)
        if child.stdout is not None:
            child.stdout.close()
        await peer.destroy(mine)
        shutil.rmtree(tmp_path / "child-ws", ignore_errors=True)
    _assert_nothing_leaked(before)


@_needs_docker
@pytest.mark.asyncio
async def test_tc14_real_the_backends_own_guards_agree_with_the_hosts_real_ipv6_state(tmp_path):
    """No IPv6 injection: the real procfs, the real daemon, the real bridge. The
    expected verdict is computed here, independently, from the host's files; on
    a host where IPv6 is on the sandbox must be refused, where it is off it must
    be created and then validated, bridge included."""
    backend = DockerBackend(
        image_ref=_closeout_image(), state_dir=_test_state_dir(), capacity_probe=_fixed_capacity
    )
    before = _d10_snapshot()
    ipv6 = "/proc/sys/net/ipv6"
    if not os.path.isdir("/proc/sys/net"):
        expect_off = False
    elif not os.path.isdir(ipv6):
        expect_off = True
    else:
        expect_off = all(
            pathlib.Path(f"{ipv6}/conf/{s}/disable_ipv6").read_text(encoding="ascii").strip() == "1" for s in ("all", "default")
        )
    request = _networked_request(tmp_path)
    if not expect_off:
        with pytest.raises(DockerBackendIPv6RefusedError):
            await backend.create(request)
    else:
        handle = await backend.create(request)
        try:
            bridge = _sn.bridge_name_for_handle(handle.handle_id)
            assert _sn.bridge_ipv6_problem(_sn.read_bridge_ipv6_facts(bridge)) is None
        finally:
            await backend.destroy(handle)
    _assert_nothing_leaked(before)
