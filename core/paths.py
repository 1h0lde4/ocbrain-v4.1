"""Canonical filesystem roots for source and installed OCBrain runs.

A source checkout keeps its historical repository-local layout. A wheel or
PyInstaller build writes mutable state under the current user's data directory
instead of site-packages or PyInstaller's temporary extraction directory.
"""
from __future__ import annotations

import os
import shutil
import sys
import warnings
from pathlib import Path
from typing import Mapping

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
APP_ROOT = Path(getattr(sys, "_MEIPASS", PACKAGE_ROOT)).resolve()
IS_FROZEN = bool(getattr(sys, "frozen", False))


def is_source_checkout(root: Path = PACKAGE_ROOT) -> bool:
    """Return True only for a working tree that owns its project config."""
    return (
        (root / "pyproject.toml").is_file()
        and (root / "config" / "settings.toml").is_file()
    )


def resolve_data_dir(
    *,
    installed: bool | None = None,
    platform: str | None = None,
    env: Mapping[str, str] | None = None,
    home: str | Path | None = None,
    package_root: Path = PACKAGE_ROOT,
) -> Path:
    """Resolve OCBrain's persistent, user-writable data directory."""
    env = os.environ if env is None else env
    override = env.get("OCBRAIN_DATA_DIR")
    if override:
        return Path(override).expanduser()

    if installed is None:
        installed = IS_FROZEN or not is_source_checkout(package_root)
    if not installed:
        return package_root / "data"

    platform = platform or sys.platform
    home_path = Path(home).expanduser() if home is not None else Path.home()

    if platform.startswith("win"):
        base = Path(env.get("LOCALAPPDATA") or home_path / "AppData" / "Local")
        return base.expanduser() / "OCBrain"
    if platform == "darwin":
        return home_path / "Library" / "Application Support" / "OCBrain"

    base = Path(env.get("XDG_DATA_HOME") or home_path / ".local" / "share")
    return base.expanduser() / "ocbrain"


def resolve_runtime_dir(
    *,
    installed: bool | None = None,
    platform: str | None = None,
    env: Mapping[str, str] | None = None,
    home: str | Path | None = None,
    package_root: Path = PACKAGE_ROOT,
) -> Path:
    """Resolve runtime databases/logical state, sharing the installed data root."""
    env = os.environ if env is None else env
    override = env.get("OCBRAIN_RUNTIME_DIR")
    if override:
        return Path(override).expanduser()

    if installed is None:
        installed = IS_FROZEN or not is_source_checkout(package_root)
    if not installed:
        return Path(".data")

    return resolve_data_dir(
        installed=True,
        platform=platform,
        env=env,
        home=home,
        package_root=package_root,
    )


IS_SOURCE_CHECKOUT = is_source_checkout()
IS_INSTALLED = IS_FROZEN or not IS_SOURCE_CHECKOUT
DATA_DIR = resolve_data_dir()
RUNTIME_DIR = resolve_runtime_dir()
MODULES_DIR = APP_ROOT / "modules"
# User-created module source must not be written into read-only site-packages
# or PyInstaller's one-file extraction directory. Its durable state is stored
# separately under DATA_DIR/modules/<name>.
USER_MODULES_DIR = MODULES_DIR if IS_SOURCE_CHECKOUT else DATA_DIR / "custom_modules"
MODULE_CODE_DIRS = (
    (MODULES_DIR,)
    if IS_SOURCE_CHECKOUT
    else (MODULES_DIR, USER_MODULES_DIR)
)
MODULE_DATA_DIR = MODULES_DIR if IS_SOURCE_CHECKOUT else DATA_DIR / "modules"
APP_VERSION_FILE = APP_ROOT / "version.txt"


def module_code_dir(name: str, *, required: bool = True) -> Path:
    """Resolve module source in bundled code first, then user-created modules."""
    from core.module_paths import module_child

    for root in MODULE_CODE_DIRS:
        candidate = module_child(root, name)
        if candidate.is_dir():
            return candidate
    if required:
        raise FileNotFoundError(f"Module '{name}' not found.")
    return module_child(USER_MODULES_DIR, name)


def _migrate_legacy_data() -> None:
    """Copy legacy package-local data into the persistent per-user directory once."""
    if not IS_INSTALLED:
        return
    legacy_dir = APP_ROOT / "data"
    if not legacy_dir.is_dir():
        return
    try:
        if legacy_dir.resolve() == DATA_DIR.resolve():
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        for source in legacy_dir.iterdir():
            target = DATA_DIR / source.name
            if target.exists():
                continue
            if source.is_dir():
                shutil.copytree(source, target)
            elif source.is_file():
                shutil.copy2(source, target)
    except OSError as exc:
        warnings.warn(
            f"Could not migrate legacy OCBrain data from {legacy_dir}: {exc}",
            RuntimeWarning,
            stacklevel=2,
        )


_migrate_legacy_data()


def data_path(*parts: str) -> Path:
    """Return a path beneath the persistent user data directory."""
    return DATA_DIR.joinpath(*parts)


def runtime_path(*parts: str) -> Path:
    """Return a path beneath the runtime database directory."""
    return RUNTIME_DIR.joinpath(*parts)
