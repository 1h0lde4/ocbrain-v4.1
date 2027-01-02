"""
interface/updater.py — OCBrain update system.
Update path: git pull → pip install -e . → restart.
Works for git clone installs (primary) and pip-URL installs (fallback).
"""
import asyncio
import logging
import os
import subprocess
import sys
import uuid
from importlib.metadata import PackageNotFoundError, version as distribution_version
from dataclasses import dataclass, field
from typing import Optional

import requests

from core.runtime.paths import IS_FROZEN, IS_SOURCE_CHECKOUT, PROJECT_ROOT, RESOURCE_ROOT

log = logging.getLogger("ocbrain")

GITHUB_REPO   = "1h0lde4/ocbrain-v4.1"
VERSION_FILE  = RESOURCE_ROOT / "version.txt"
ROLLBACK_FILE = PROJECT_ROOT / ".rollback_commit"
FROZEN_UPDATE_MESSAGE = (
    "In-app updates are not available for packaged OCBrain installations. "
    f"Download the latest release from https://github.com/{GITHUB_REPO}/releases "
    "and reinstall using your platform package manager or installer."
)

# No wheel is attached to GitHub releases, so pip installs upgrade from git.
# `pip install --upgrade` alone keeps the old code when the version is unchanged.
NON_GIT_UPDATE_MESSAGE = (
    "In-app updates are not available for wheel installations, and GitHub releases "
    "do not include a wheel. Upgrade with pip: "
    f"pip install --force-reinstall --no-deps git+https://github.com/{GITHUB_REPO}.git "
    f"then: pip install git+https://github.com/{GITHUB_REPO}.git (adds any new dependencies)."
)


# ── Version helpers ───────────────────────────────────────────────────────────

def current_version() -> str:
    """Read the source/frozen version file, then installed wheel metadata."""
    try:
        value = VERSION_FILE.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    try:
        return distribution_version("ocbrain")
    except PackageNotFoundError:
        return "0.0.0"


def current_git_commit() -> Optional[str]:
    if not is_git_repo():
        return None
    try:
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5,
        )
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def is_git_repo() -> bool:
    return IS_SOURCE_CHECKOUT and (PROJECT_ROOT / ".git").exists()


def self_update_supported() -> bool:
    """Whether this installation can apply an in-app update/restart.

    Source checkouts (git clones) support full in-app updates via git pull.
    Wheel/frozen installations do not support self-update through pip install
    of a git URL — that path requires git, network access, a writable Python
    environment, and does not provide a reliable rollback. Those installations
    should use native platform package managers or download the new installer
    from GitHub Releases.
    """
    return IS_SOURCE_CHECKOUT


def _version_gt(a: str, b: str) -> bool:
    try:
        return (
            tuple(int(x) for x in a.split("."))
            > tuple(int(x) for x in b.split("."))
        )
    except Exception:
        return False


def _pip() -> list[str]:
    """
    Return pip command as a list safe for subprocess.run().
    NEVER returns a space-joined string — that breaks subprocess list args.
    Frozen executables have no Python interpreter behind sys.executable, so
    invoking them as ``-m pip`` would launch OCBrain instead of pip.
    """
    if IS_FROZEN:
        raise RuntimeError("pip is unavailable in a frozen OCBrain executable")
    return [sys.executable, "-m", "pip"]


# ── Result dataclasses ────────────────────────────────────────────────────────

@dataclass
class UpdateResult:
    available:    bool
    version:      str  = field(default_factory=current_version)
    current:      str  = field(default_factory=current_version)
    changelog:    str  = ""
    download_url: str  = ""
    check_failed: bool = False
    check_error:  str  = ""


@dataclass
class InstallResult:
    success:          bool
    message:          str
    restart_required: bool = False


# ── Check ─────────────────────────────────────────────────────────────────────

def _log_and_ref(context: str, exc: BaseException) -> str:
    """Log exc (message + traceback) under a fresh id; return only the id.

    Same shape as core/error_ref.log_and_ref. Kept file-local so this module
    does not depend on a helper that lives on a different branch/PR; unify
    later if both land."""
    ref = str(uuid.uuid4())
    log.error("%s failed; error_id=%s", context, ref, exc_info=exc)
    return ref


def check() -> UpdateResult:
    cv = current_version()
    try:
        resp = requests.get(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            timeout=10,
            headers={"Accept": "application/vnd.github.v3+json"},
        )
        if resp.status_code == 404:
            return _check_via_commits(cv)
        resp.raise_for_status()
        data   = resp.json()
        latest = data.get("tag_name", "v0.0.0").lstrip("v")
        if _version_gt(latest, cv):
            return UpdateResult(
                available=True,  version=latest, current=cv,
                changelog=data.get("body", "")[:500],
                download_url=data.get("html_url", ""),
            )
        return UpdateResult(available=False, version=latest, current=cv)
    except requests.RequestException as e:
        # check_error is returned verbatim by GET /updates and
        # POST /update/install. requests' messages carry the connection
        # target (proxy host/port, resolver errors, URLs), so the detail goes
        # to the log under a ref and the caller gets the class + ref only.
        ref = _log_and_ref("[updater] GitHub release check", e)
        return UpdateResult(
            available=False, current=cv,
            check_failed=True,
            check_error=f"Could not reach GitHub: {type(e).__name__} (ref {ref})",
        )
    except Exception as e:
        ref = _log_and_ref("[updater] update check", e)
        return UpdateResult(
            available=False, current=cv,
            check_failed=True,
            check_error=f"Update check failed: {type(e).__name__} (ref {ref})",
        )


def _check_via_commits(cv: str) -> UpdateResult:
    """Fallback: compare local vs remote main when no GitHub releases exist."""
    if not is_git_repo():
        return UpdateResult(available=False, current=cv)
    try:
        subprocess.run(
            ["git", "fetch", "origin", "main"],
            cwd=PROJECT_ROOT, capture_output=True, timeout=15,
        )
        local  = current_git_commit() or ""
        r      = subprocess.run(
            ["git", "rev-parse", "origin/main"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5,
        )
        remote = r.stdout.strip()
        if remote and local != remote:
            return UpdateResult(
                available=True, version="latest", current=cv,
                changelog="New commits available on main branch.",
                download_url=f"https://github.com/{GITHUB_REPO}/commits/main",
            )
    except Exception:
        pass
    return UpdateResult(available=False, current=cv)


# ── Install ───────────────────────────────────────────────────────────────────

def _unsupported_install() -> InstallResult:
    return InstallResult(False, FROZEN_UPDATE_MESSAGE)


def _unsupported_non_git() -> InstallResult:
    return InstallResult(False, NON_GIT_UPDATE_MESSAGE)


def install(version: str) -> InstallResult:
    if IS_FROZEN:
        return _unsupported_install()
    if IS_SOURCE_CHECKOUT:
        return _install_via_git(version)
    # Non-git wheel installations: in-app update via pip+git URL is not
    # supported. It requires git, network, writable Python env, and lacks
    # a reliable rollback. Use native platform upgrade instead.
    return _unsupported_non_git()


def _install_via_git(version: str) -> InstallResult:
    # 1. Save rollback point
    commit = current_git_commit()
    if commit:
        ROLLBACK_FILE.write_text(commit)
        log.info(f"[updater] Rollback saved: {commit[:12]}")

    # 2. git fetch
    r = subprocess.run(
        ["git", "fetch", "origin"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0:
        return InstallResult(False, f"git fetch failed:\n{r.stderr}")

    # 3. git pull or checkout tag
    if version and version not in ("latest", "") and version[0].isdigit():
        cmd = ["git", "checkout", f"v{version}"]
    else:
        cmd = ["git", "pull", "origin", "main"]

    log.info(f"[updater] {' '.join(cmd)}")
    r = subprocess.run(
        cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60,
    )
    if r.returncode != 0:
        return InstallResult(False, f"git pull failed:\n{r.stderr}")

    # 4. pip install -e . to pick up new deps
    log.info("[updater] Updating dependencies...")
    subprocess.run(
        _pip() + ["install", "-e", ".", "--quiet", "--timeout", "120"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=180,
    )  # non-fatal if this has warnings

    return InstallResult(
        success=True,
        message=f"Updated to {current_version()}. Restart OCBrain to apply.",
        restart_required=True,
    )


def _install_via_pip(version: str) -> InstallResult:
    # Retained for tests that explicitly monkeypatch is_git_repo.
    if IS_FROZEN:
        return _unsupported_install()
    if version and version != "latest":
        url = f"git+https://github.com/{GITHUB_REPO}.git@v{version}"
    else:
        url = f"git+https://github.com/{GITHUB_REPO}.git"

    log.info(f"[updater] pip install --upgrade {url}")
    r = subprocess.run(
        _pip() + ["install", "--upgrade", url, "--quiet", "--timeout", "120"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=300,
    )
    if r.returncode != 0:
        return InstallResult(False, f"pip upgrade failed:\n{r.stderr}")

    return InstallResult(
        success=True,
        message="Updated via pip. Restart OCBrain to apply.",
        restart_required=True,
    )


# ── Async wrapper ─────────────────────────────────────────────────────────────

async def install_async(version: str) -> InstallResult:
    """Non-blocking install for FastAPI — git/pip run in executor."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, install, version)


# ── Rollback ──────────────────────────────────────────────────────────────────

def rollback() -> InstallResult:
    if not is_git_repo():
        return InstallResult(False, "Rollback only works for git-cloned installs.")
    if not ROLLBACK_FILE.exists():
        return InstallResult(
            False,
            "No rollback point found. No update has been applied via OCBrain yet."
        )
    prev_commit = ROLLBACK_FILE.read_text().strip()
    if not prev_commit:
        return InstallResult(False, "Rollback file is empty.")

    log.info(f"[updater] Rolling back to {prev_commit[:12]}...")
    r = subprocess.run(
        ["git", "checkout", prev_commit],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0:
        return InstallResult(False, f"git checkout failed:\n{r.stderr}")

    subprocess.run(
        _pip() + ["install", "-e", ".", "--quiet"],
        cwd=PROJECT_ROOT, timeout=120,
    )
    ROLLBACK_FILE.unlink(missing_ok=True)

    return InstallResult(
        success=True,
        message=f"Rolled back to {prev_commit[:12]}. Restart OCBrain to apply.",
        restart_required=True,
    )


# ── Restart ───────────────────────────────────────────────────────────────────

def _restart_command() -> list[str]:
    """Build a relaunch command for source, wheel, and frozen installations."""
    if IS_FROZEN:
        return [sys.executable, *sys.argv[1:]]
    main_script = PROJECT_ROOT / "main.py"
    if main_script.is_file():
        return [sys.executable, str(main_script)]
    return [sys.executable, "-m", "main"]


def restart():
    """Re-exec the current process in-place — applies updated code immediately."""
    log.info("[updater] Restarting...")
    command = _restart_command()
    os.execv(command[0], command)
