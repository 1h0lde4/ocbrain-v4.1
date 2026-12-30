"""Installation-aware resource and writable-state paths.

Source checkouts retain repository-local paths. Frozen and wheel installs use
per-user application data, never the PyInstaller extraction directory or
site-packages, for mutable configuration, module sources/state, and databases.
"""
import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
IS_FROZEN = bool(getattr(sys, "frozen", False))
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)).resolve()
IS_SOURCE_CHECKOUT = (
    not IS_FROZEN
    and (PROJECT_ROOT / "version.txt").is_file()
    and (PROJECT_ROOT / "config").is_dir()
)


def _user_data_root() -> Path:
    home = Path.home()
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        return base / "OCBrain"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "OCBrain"
    base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "ocbrain"


RUNTIME_ROOT = PROJECT_ROOT if IS_SOURCE_CHECKOUT else _user_data_root()
DATA_DIR = RUNTIME_ROOT / "data"
CONFIG_DIR = RUNTIME_ROOT / "config"
MODULES_DIR = RUNTIME_ROOT / "modules"
SOURCE_MODULES_DIR = RESOURCE_ROOT / "modules"
DEFAULT_CONFIG_DIR = (
    RESOURCE_ROOT / "config"
    if (RESOURCE_ROOT / "config").is_dir()
    else Path(__file__).resolve().parent.parent / "defaults" / "config"
)


def _copy_default_config() -> None:
    if IS_SOURCE_CHECKOUT:
        return
    if not DEFAULT_CONFIG_DIR.is_dir():
        raise FileNotFoundError(
            f"Packaged OCBrain default configuration is missing: {DEFAULT_CONFIG_DIR}"
        )
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for source in sorted(DEFAULT_CONFIG_DIR.iterdir()):
        if source.suffix not in {".toml", ".yaml", ".yml"} or not source.is_file():
            continue
        target = CONFIG_DIR / source.name
        if target.is_symlink():
            raise RuntimeError(f"Refusing to write through configuration symlink: {target}")
        if not target.exists():
            shutil.copy2(source, target)


def _sync_module_sources() -> None:
    if IS_SOURCE_CHECKOUT:
        return
    if not SOURCE_MODULES_DIR.is_dir():
        raise FileNotFoundError(
            f"Packaged OCBrain module sources are missing: {SOURCE_MODULES_DIR}"
        )
    MODULES_DIR.mkdir(parents=True, exist_ok=True)
    for current, directory_names, file_names in os.walk(SOURCE_MODULES_DIR, followlinks=False):
        current_path = Path(current)
        directory_names[:] = [
            name for name in directory_names
            if name != "__pycache__" and not (current_path / name).is_symlink()
        ]
        for name in sorted(file_names):
            if not name.endswith(".py"):
                continue
            source = current_path / name
            if source.is_symlink() or not source.is_file():
                raise RuntimeError(f"Refusing to stage symlinked module source: {source}")
            relative = source.relative_to(SOURCE_MODULES_DIR)
            target = MODULES_DIR / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                raise RuntimeError(f"Refusing to overwrite module source symlink: {target}")
            if not target.exists() or source.read_bytes() != target.read_bytes():
                temporary = target.with_name(target.name + ".ocbrain-tmp")
                shutil.copy2(source, temporary)
                os.replace(temporary, target)


def prepare_runtime_layout() -> None:
    """Create writable roots and seed packaged defaults/source without deleting user state."""
    if IS_SOURCE_CHECKOUT:
        return
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _copy_default_config()
    _sync_module_sources()


prepare_runtime_layout()
