"""Batch B30 of `sandbox-network-isolation`, finding B04-F2: the environment
`NamespaceBackend` hands to the sandbox process.

`Popen` is replaced, so no namespace is created and these run on any host. They
show what the backend passes on, not what code inside the jail can otherwise
reach (the jail's completeness is NOT TESTED).
"""
from __future__ import annotations

import asyncio
import os
import types

import pytest

import core.sandbox.backends.namespace_backend as namespace_backend
from core.sandbox.contracts import SandboxHandle, SandboxPolicy, SandboxRequest

_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")


class _FinishedProcess:
    returncode = 0

    def __init__(self) -> None:
        self.pid = os.getpid()

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        return b"", b""


def _environment_passed(monkeypatch, tmp_path, request_env: dict[str, str], *, networked: bool) -> dict[str, str]:
    seen: dict[str, dict[str, str]] = {}

    def popen(argv, **kwargs):
        seen["env"] = dict(kwargs["env"])
        return _FinishedProcess()

    backend = namespace_backend.NamespaceBackend()
    state = namespace_backend._RunState(
        mem_cgroup=str(tmp_path / "mem"), pids_cgroup=str(tmp_path / "pids"), workspace_dir=str(tmp_path)
    )
    if networked:
        state.netns_name, state.proxy_host_ip = "netns", "10.200.0.1"
        state.proxy = types.SimpleNamespace(port=4242)  # type: ignore[assignment]
    backend._handles["ns-t"] = state
    handle = SandboxHandle(handle_id="ns-t", request_id="r", backend_name="namespace")
    request = SandboxRequest(command=("true",), env=request_env, policy=SandboxPolicy(workspace_dir=str(tmp_path)))
    monkeypatch.setattr(namespace_backend.subprocess, "Popen", popen)
    asyncio.run(backend.run(handle, request))
    return seen["env"]


@pytest.mark.parametrize("networked", [False, True])
def test_b04_f2_the_controllers_environment_is_not_passed_on(monkeypatch, tmp_path, networked: bool) -> None:
    monkeypatch.setenv("OCBRAIN_TEST_CONTROLLER_ONLY", "not-for-the-sandbox")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    env = _environment_passed(monkeypatch, tmp_path, {}, networked=networked)
    assert set(env) == {"PATH", *(_PROXY_VARS if networked else ())}
    assert env["PATH"] == _PATH


def test_the_request_environment_is_passed_and_cannot_replace_the_proxy(monkeypatch, tmp_path) -> None:
    asked = {"GREETING": "hello", "HTTP_PROXY": "http://elsewhere:1"}
    env = _environment_passed(monkeypatch, tmp_path, asked, networked=True)
    assert env["GREETING"] == "hello"
    assert env["HTTP_PROXY"] == "http://10.200.0.1:4242"
