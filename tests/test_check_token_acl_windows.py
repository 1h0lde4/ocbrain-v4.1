"""
tests/test_check_token_acl_windows.py -- the decision logic of the Windows second-account probe.

Logic only.  Nothing here is Windows evidence: the account creation, the logon, the
impersonation and the reads run in the ``token-acl-windows`` CI job.  What is pinned here is
the part that could make that job pass without proving anything.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_token_acl_windows.py"


@pytest.fixture(scope="module")
def probe():
    spec = importlib.util.spec_from_file_location("check_token_acl_windows", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass needs it
    spec.loader.exec_module(module)
    return module


class TestWhenTheProbeRuns:
    """It creates a local user account, so it must never do that on a machine by surprise,
    and on the CI runner it must never be skippable."""

    @pytest.mark.parametrize("env", [
        {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"},
        {"GITHUB_ACTIONS": "true"},                       # variable absent: still required
        {"OCBRAIN_ACL_SECOND_ACCOUNT": "1"},              # explicit opt-in
    ])
    def test_runs(self, probe, env):
        assert probe.second_account_requested(env)[0] is True

    @pytest.mark.parametrize("env", [
        {},
        {"CI": "true"},                                   # local suites set CI=true
        {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "self-hosted"},
        {"OCBRAIN_ACL_SECOND_ACCOUNT": "0"},
    ])
    def test_does_not_run(self, probe, env):
        requested, reason = probe.second_account_requested(env)
        assert requested is False and "OCBRAIN_ACL_SECOND_ACCOUNT" in reason


class TestRaceVerdict:
    def test_refused_every_time_passes(self, probe):
        ok, _ = probe.race_verdict(probe.Race(denied=40))
        assert ok

    def test_any_successful_open_fails_even_if_the_file_was_still_empty(self, probe):
        # a handle opened before the ACL is tightened stays valid afterwards
        ok, detail = probe.race_verdict(probe.Race(denied=40, opens=1, token_reads=0))
        assert not ok and "opened 1" in detail

    def test_a_token_read_is_reported(self, probe):
        ok, detail = probe.race_verdict(probe.Race(opens=3, token_reads=2))
        assert not ok and "token read 2" in detail

    def test_never_meeting_the_file_is_vacuous_not_a_pass(self, probe):
        ok, detail = probe.race_verdict(probe.Race(absent=1000))
        assert not ok and "vacuous" in detail

    def test_unexpected_errors_fail(self, probe):
        ok, detail = probe.race_verdict(probe.Race(denied=5, errors=["OSError: boom"]))
        assert not ok and "boom" in detail

    def test_a_failing_product_operation_fails(self, probe):
        ok, detail = probe.race_verdict(probe.Race(denied=5, operation_errors=["PermissionError: x"]))
        assert not ok and "operation" in detail


class TestOpenOutcome:
    """Only an access refusal may count as 'denied'."""

    @pytest.mark.parametrize("exc,outcome", [
        (PermissionError(13, "denied"), "denied"),
        (FileNotFoundError(2, "gone"), "absent"),
        (OSError(22, "other"), "error"),
        (ValueError("bug"), "error"),
    ])
    def test_classification(self, probe, exc, outcome):
        assert probe.open_outcome(exc) == outcome


def test_outside_windows_the_script_does_nothing(probe, monkeypatch, capsys):
    monkeypatch.setattr(probe.os, "name", "posix")
    assert probe.main() == 0
    assert "Not Windows" in capsys.readouterr().out
