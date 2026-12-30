"""Batch B12 of `sandbox-network-isolation`: the fixed proxy port and the
fail-closed canary (specification sections 4.1, 7 and 10; TC-06, TC-07, TC-09,
TC-12), without a Docker daemon.

What these show: the canary's verdict, its shell script (run by the host's own
`sh` against real loopback sockets) and what `create()` does with each outcome,
against the fake daemon of `test_docker_backend.py`. What they do NOT show:
that host firewall rules block anything. That needs a provisioned host.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

import core.sandbox.backends.docker_backend as docker_backend
from core.sandbox.backends._sandbox_network import (
    SANDBOX_CANARY_IMAGE,
    SANDBOX_PROXY_PORT,
    canary_command,
    canary_problem,
)

from .test_docker_backend import (  # noqa: F401 - `fake` and `stub_proxies` are fixtures
    _assert_baseline,
    _b11_request,
    _fake_backend,
    fake,
    stub_proxies,
)

ROOT = Path(__file__).resolve().parents[3]
_GOOD = "ocbrain-canary positive=0 negative=1\n"


def test_the_canary_image_is_pinned_by_digest_and_ci_provisions_the_same_one() -> None:
    assert re.fullmatch(r"busybox@sha256:[0-9a-f]{64}", SANDBOX_CANARY_IMAGE)
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.findall(r"busybox@sha256:[0-9a-f]+", workflow) == [SANDBOX_CANARY_IMAGE]


@pytest.mark.parametrize(
    ("exit_code", "stdout", "accepted", "expected"),
    [
        (0, _GOOD, False, None),
        (0, "noise\nocbrain-canary positive=0 negative=1\n", False, None),
        # killed by the outer timeout while still running: it did not fail to connect
        (0, "ocbrain-canary positive=0 negative=124\n", False, "could not run"),
        (0, "ocbrain-canary positive=0 negative=143\n", False, "could not run"),
        (0, "ocbrain-canary positive=1 negative=1\n", False, "positive control failed"),
        (0, "ocbrain-canary positive=0 negative=0\n", False, "not enforced"),
        (0, _GOOD, True, "not enforced"),  # the listener saw it even though nc failed
        (0, "ocbrain-canary positive=0 negative=127\n", False, "could not run"),
        (1, _GOOD, False, "did not report"),
        (0, "", False, "did not report"),
        (0, _GOOD + "trailing\n", False, "did not report"),
    ],
)
def test_tc07_only_a_reached_proxy_and_an_unreached_listener_count_as_enforced(
    exit_code: int, stdout: str, accepted: bool, expected: str | None
) -> None:
    problem = canary_problem(exit_code=exit_code, stdout=stdout, negative_accepted=accepted)
    if expected is None:
        assert problem is None
    else:
        assert problem is not None and expected in problem


@pytest.mark.skipif(
    not (shutil.which("sh") and shutil.which("nc") and shutil.which("timeout")),
    reason="needs sh, nc and timeout on the host",
)
def test_tc07_the_script_reports_what_it_could_reach() -> None:
    """Real sockets: an open port reads as 0, a closed one as non-zero."""
    with socket.socket() as open_one, socket.socket() as closed_one:
        open_one.bind(("127.0.0.1", 0))
        open_one.listen(4)
        closed_one.bind(("127.0.0.1", 0))  # bound, never listening: refused
        ports = (open_one.getsockname()[1], closed_one.getsockname()[1])
        for first, second, want in ((ports[0], ports[1], (True, False)), (ports[1], ports[0], (False, True))):
            done = subprocess.run(
                canary_command(gateway="127.0.0.1", proxy_port=first, negative_port=second),
                capture_output=True, text=True, timeout=30,
            )
            match = re.search(r"positive=(\d+) negative=(\d+)", done.stdout)
            assert match, (done.stdout, done.stderr)
            assert (match.group(1) == "0", match.group(2) == "0") == want, done.stdout


@pytest.mark.asyncio
async def test_a_networked_create_runs_the_canary_after_the_proxy_and_before_the_container(
    fake, stub_proxies, tmp_path
) -> None:
    seen: dict[str, object] = {}

    def during(argv: list[str]) -> None:
        seen["argv"] = argv
        seen["proxy_running"] = stub_proxies[0].running
        seen["workload"] = bool(fake.calls_matching("create"))

    fake.on_canary = during
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path))
    argv = seen["argv"]
    assert seen["proxy_running"] is True and seen["workload"] is False
    assert stub_proxies[0].requested_port == SANDBOX_PROXY_PORT
    assert "ocbrain.sandbox=true" in argv  # the label every sandbox container carries
    assert argv[argv.index("--pull") + 1] == "never"
    for flag, value in (("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges"), ("--entrypoint", "")):
        assert argv[argv.index(flag) + 1] == value
    assert "--read-only" in argv and "--privileged" not in argv and "--cap-add" not in argv
    assert SANDBOX_CANARY_IMAGE in argv and str(SANDBOX_PROXY_PORT) in argv
    assert not any(n.startswith("ocbrain-sbxcanary-") for n in fake.container_names())  # removed again
    workload = fake.calls_matching("create")[0]
    assert any(f":{43128}" in a for a in workload if a.startswith("HTTP_PROXY="))
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_an_unnetworked_sandbox_runs_no_canary(fake, tmp_path) -> None:
    backend = _fake_backend(tmp_path)
    handle = await backend.create(_b11_request(tmp_path, networked=False))
    assert not fake.calls_matching("run") and not fake.calls_matching("image", "inspect")
    await backend.destroy(handle)


@pytest.mark.parametrize(
    ("setting", "value", "reason"),
    [
        ("canary_image_present", False, "not provisioned"),
        ("canary_output", "ocbrain-canary positive=0 negative=0\n", "not enforced"),
        ("canary_output", "ocbrain-canary positive=1 negative=1\n", "positive control failed"),
        ("canary_exit", 125, "did not report"),
    ],
)
@pytest.mark.asyncio
async def test_tc06_a_canary_that_does_not_show_enforcement_refuses_and_leaves_nothing(
    fake, stub_proxies, tmp_path, setting: str, value: object, reason: str
) -> None:
    setattr(fake, setting, value)
    backend = _fake_backend(tmp_path)
    with pytest.raises(docker_backend.DockerBackendEnforcementError, match=reason):
        await backend.create(_b11_request(tmp_path))
    assert not fake.calls_matching("create") and fake.containers == {}
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc07_a_listener_reached_from_the_canary_refuses_whatever_the_canary_says(
    fake, stub_proxies, tmp_path
) -> None:
    def reach(argv: list[str]) -> None:
        with socket.create_connection(("127.0.0.1", int(argv[-1])), timeout=5):
            pass

    fake.on_canary = reach
    backend = _fake_backend(tmp_path)
    with pytest.raises(docker_backend.DockerBackendEnforcementError, match="not enforced"):
        await backend.create(_b11_request(tmp_path))
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.parametrize("output", [_GOOD, "ocbrain-canary positive=0 negative=0\n"])
@pytest.mark.asyncio
async def test_a_canary_that_cannot_be_removed_holds_the_slot_and_is_retried(
    fake, stub_proxies, tmp_path, output: str
) -> None:
    fake.canary_output = output
    fake.refuse_canary_rm = True
    backend = _fake_backend(tmp_path, probe=2)
    with pytest.raises(docker_backend.DockerBackendError):
        await backend.create(_b11_request(tmp_path))
    assert [n for n in fake.container_names() if n.startswith("ocbrain-sbxcanary-")], "premise: it is still there"
    assert len(backend._stranded) == 1, "an unconfirmed removal must be recorded, not forgotten"
    assert backend._limiter is not None and backend._limiter.in_use == 1, "its slot must stay held"
    fake.refuse_canary_rm = False
    fake.canary_output = _GOOD
    handle = await backend.create(_b11_request(tmp_path, "next"))
    assert backend._stranded == {} and backend._limiter.in_use == 1
    assert not [n for n in fake.container_names() if n.startswith("ocbrain-sbxcanary-")]
    await backend.destroy(handle)
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc07_the_canary_is_bounded_in_time(fake, stub_proxies, tmp_path, monkeypatch) -> None:
    real = docker_backend._docker

    async def hang(*args: str):
        if args[0] == "run":
            await real(*args)  # the container exists, as it would
            await asyncio.sleep(60)
        return await real(*args)

    monkeypatch.setattr(docker_backend, "_docker", hang)
    monkeypatch.setattr(docker_backend, "_CANARY_TIMEOUT_SEC", 0.2)
    backend = _fake_backend(tmp_path)
    with pytest.raises(docker_backend.DockerBackendEnforcementError, match="did not finish"):
        await backend.create(_b11_request(tmp_path))
    _assert_baseline(fake, backend, stub_proxies)


@pytest.mark.asyncio
async def test_tc09_a_create_cancelled_during_the_canary_leaves_nothing(fake, stub_proxies, tmp_path, monkeypatch) -> None:
    real = docker_backend._docker
    running = asyncio.Event()

    async def hang(*args: str):
        if args[0] == "run":
            await real(*args)
            running.set()
            await asyncio.sleep(60)
        return await real(*args)

    monkeypatch.setattr(docker_backend, "_docker", hang)
    backend = _fake_backend(tmp_path)
    task = asyncio.create_task(backend.create(_b11_request(tmp_path)))
    await asyncio.wait_for(running.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    _assert_baseline(fake, backend, stub_proxies)
