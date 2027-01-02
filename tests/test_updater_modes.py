"""In-app update behavior for frozen, source-checkout, and wheel installs."""

import sys
from types import SimpleNamespace

import pytest

import interface.api as api_module
import interface.updater as updater


def _fail_subprocess(*args, **kwargs):
    raise AssertionError("frozen/non-git modes must not run the updater subprocess")


def test_frozen_build_never_uses_its_own_executable_as_pip(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(updater, "IS_FROZEN", True)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(updater.subprocess, "run", _fail_subprocess)

    assert updater.is_git_repo() is False
    assert updater.current_git_commit() is None
    assert updater.self_update_supported() is False
    with pytest.raises(RuntimeError, match="frozen"):
        updater._pip()

    result = updater.install("9.9.9")

    assert result.success is False
    assert result.restart_required is False
    assert "releases" in result.message and "reinstall" in result.message


def test_wheel_install_does_not_support_in_app_update(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(updater.subprocess, "run", _fail_subprocess)

    assert updater.is_git_repo() is False
    assert updater.current_git_commit() is None
    assert updater.self_update_supported() is False

    result = updater.install("2.3.4")

    assert result.success is False
    assert result.restart_required is False
    assert "releases" in result.message and "reinstall" in result.message


def test_commit_fallback_is_disabled_outside_a_source_checkout(monkeypatch):
    monkeypatch.setattr(updater, "is_git_repo", lambda: False)
    monkeypatch.setattr(updater.subprocess, "run", _fail_subprocess)

    result = updater._check_via_commits("1.0.0")

    assert result.available is False
    assert result.current == "1.0.0"


def test_source_checkout_install_uses_the_running_interpreter_pip(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    foreign_pip = tmp_path / ".venv" / "bin" / "pip"
    foreign_pip.parent.mkdir(parents=True)
    foreign_pip.write_text("#!/bin/sh\n", encoding="utf-8")
    rollback = tmp_path / ".rollback_commit"

    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", True)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(updater, "ROLLBACK_FILE", rollback)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        stdout = "0123456789abcdef" if command[:2] == ["git", "rev-parse"] else ""
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    monkeypatch.setattr(updater.subprocess, "run", run)

    result = updater.install("latest")

    assert result.success is True
    assert result.restart_required is True
    assert rollback.read_text(encoding="utf-8") == "0123456789abcdef"
    assert calls[1:3] == [["git", "fetch", "origin"], ["git", "pull", "origin", "main"]]
    assert calls[3][:5] == [sys.executable, "-m", "pip", "install", "-e"]
    assert all(str(foreign_pip) not in call for call in calls)


def test_non_git_install_upgrades_with_the_running_interpreter_pip(monkeypatch, tmp_path):
    # Explicitly tests the legacy _install_via_pip path when is_git_repo is
    # monkeypatched to True. The default install() now returns unsupported.
    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(updater, "is_git_repo", lambda: True)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(updater.subprocess, "run", run)

    result = updater._install_via_pip("2.3.4")

    assert result.success is True
    assert len(calls) == 1
    assert calls[0][:5] == [sys.executable, "-m", "pip", "install", "--upgrade"]
    assert calls[0][5] == f"git+https://github.com/{updater.GITHUB_REPO}.git@v2.3.4"


def test_restart_command_relaunches_the_installed_main_script(monkeypatch, tmp_path):
    (tmp_path / "main.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "bin" / "ocbrain-start")])

    assert updater._restart_command() == [sys.executable, str(tmp_path / "main.py")]


def test_restart_command_falls_back_to_module_execution(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "bin" / "ocbrain-start")])

    assert updater._restart_command() == [sys.executable, "-m", "main"]


def test_restart_command_does_not_duplicate_the_frozen_executable(monkeypatch):
    monkeypatch.setattr(updater, "IS_FROZEN", True)
    monkeypatch.setattr(sys, "executable", "/opt/ocbrain/ocbrain-start")
    monkeypatch.setattr(sys, "argv", ["/opt/ocbrain/ocbrain-start"])

    assert updater._restart_command() == ["/opt/ocbrain/ocbrain-start"]


@pytest.mark.asyncio
async def test_frozen_api_offers_external_upgrade_instead_of_self_install(monkeypatch):
    monkeypatch.setattr(updater, "IS_FROZEN", True)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(updater, "current_version", lambda: "1.0.0")

    def release_response(*args, **kwargs):
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {
                "tag_name": "v9.9.9",
                "body": "release notes",
                "html_url": "https://github.com/1h0lde4/ocbrain-v4.1/releases/tag/v9.9.9",
            },
        )

    monkeypatch.setattr(updater.requests, "get", release_response)

    updates = await api_module.check_updates()
    assert updates["available"] is True
    assert updates["self_update_supported"] is False
    assert "releases" in updates["self_update_message"]

    install = await api_module.install_update()
    assert install == {"status": "unsupported", "message": updater.FROZEN_UPDATE_MESSAGE}


@pytest.mark.asyncio
async def test_wheel_api_offers_external_upgrade_instead_of_self_install(monkeypatch):
    monkeypatch.setattr(updater, "IS_FROZEN", False)
    monkeypatch.setattr(updater, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(updater, "current_version", lambda: "1.0.0")

    def release_response(*args, **kwargs):
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {
                "tag_name": "v9.9.9",
                "body": "release notes",
                "html_url": "https://github.com/1h0lde4/ocbrain-v4.1/releases/tag/v9.9.9",
            },
        )

    monkeypatch.setattr(updater.requests, "get", release_response)

    updates = await api_module.check_updates()
    assert updates["available"] is True
    assert updates["self_update_supported"] is False
    # Releases carry no wheel, so the instruction must be a pip command that
    # really replaces the code even when the version number has not changed.
    assert "pip install --force-reinstall --no-deps git+" in updates["self_update_message"]

    install = await api_module.install_update()
    assert install == {"status": "unsupported", "message": updater.NON_GIT_UPDATE_MESSAGE}
