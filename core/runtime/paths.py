"""Installation-aware resource and writable-state paths.

Source checkouts retain repository-local resource/config/module/data paths.
Their writable runtime-state root defaults to repository-local .data, but can
be redirected with an absolute OCBRAIN_STATE_DIR. Frozen and wheel installs use
per-user application data, never the PyInstaller extraction directory or
site-packages, for mutable configuration, module sources/state, and databases.
"""
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from core.runtime.legacy_migration import migrate_legacy_install_state

PROJECT_ROOT = Path(__file__).resolve().parents[2]
IS_FROZEN = bool(getattr(sys, "frozen", False))
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)).resolve()
IS_SOURCE_CHECKOUT = (
    not IS_FROZEN
    and (PROJECT_ROOT / "version.txt").is_file()
    and (PROJECT_ROOT / "config").is_dir()
)


def _absolute_env(var: str) -> Optional[Path]:
    """Resolve an environment variable to an absolute path, or None when unset.

    A relative value would place runtime state under a working-directory-relative
    root, so it is rejected instead of silently producing cwd-dependent storage
    paths.
    """
    value = os.environ.get(var)
    if value is None:
        return None
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise ValueError(f"{var} must be an absolute path; got {value!r}")
    return candidate


def _legacy_wheel_root() -> Optional[Path]:
    """Use the running wheel root or one explicitly supplied to a frozen build."""
    if not IS_FROZEN:
        return PROJECT_ROOT
    configured = _absolute_env("OCBRAIN_LEGACY_ROOT")
    if configured is None:
        return None
    if configured.is_symlink():
        raise ValueError("OCBRAIN_LEGACY_ROOT must not be a symlink")
    try:
        root = configured.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"OCBRAIN_LEGACY_ROOT does not exist: {configured}") from exc
    package_dirs = (root / "core", root / "core" / "runtime")
    markers = (
        root / "core" / "runtime" / "state.py",
        root / "core" / "orchestrator.py",
    )
    if any(path.is_symlink() for path in (*package_dirs, *markers)):
        raise ValueError("OCBRAIN_LEGACY_ROOT contains symlinked package markers")
    if not root.is_dir() or not all(path.is_file() for path in markers):
        raise ValueError(
            "OCBRAIN_LEGACY_ROOT must point to an OCBrain wheel package root "
            "containing core/runtime/state.py and core/orchestrator.py"
        )
    return root


def _user_data_root(platform: Optional[str] = None) -> Path:
    home = Path.home()
    platform = platform or sys.platform
    if platform.startswith("win"):
        base = _absolute_env("LOCALAPPDATA") or home / "AppData" / "Local"
        return base / "OCBrain"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "OCBrain"
    base = _absolute_env("XDG_DATA_HOME") or home / ".local" / "share"
    return base / "ocbrain"


LEGACY_WHEEL_ROOT = _legacy_wheel_root()

RUNTIME_ROOT = PROJECT_ROOT if IS_SOURCE_CHECKOUT else _user_data_root(sys.platform)


def _state_dir(runtime_root: Path) -> Path:
    """Resolve persistent runtime state, rejecting cwd-dependent overrides."""
    override = os.environ.get("OCBRAIN_STATE_DIR")
    if override is None:
        return runtime_root / ".data"
    candidate = Path(override).expanduser()
    if not candidate.is_absolute():
        raise ValueError("OCBRAIN_STATE_DIR must be an absolute path")
    return candidate.resolve()


DATA_DIR = RUNTIME_ROOT / "data"
STATE_DIR = _state_dir(RUNTIME_ROOT)
MEMORY_DIR = STATE_DIR / "memory"
CONFIG_DIR = RUNTIME_ROOT / "config"
MODULES_DIR = RUNTIME_ROOT / "modules"
SOURCE_MODULES_DIR = RESOURCE_ROOT / "modules"
_RESOURCE_CONFIG_DIR = RESOURCE_ROOT / "config"
_PACKAGED_DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent.parent / "defaults" / "config"
_REQUIRED_CONFIG_FILES = {
    "models.toml", "settings.toml", "settings.yaml",
    "sources.toml", "user_prefs.yaml",
}
DEFAULT_CONFIG_DIR = (
    _RESOURCE_CONFIG_DIR
    if _RESOURCE_CONFIG_DIR.is_dir()
    and _REQUIRED_CONFIG_FILES <= {path.name for path in _RESOURCE_CONFIG_DIR.iterdir()}
    else _PACKAGED_DEFAULT_CONFIG_DIR
)


def _copy_default_config() -> None:
    if IS_SOURCE_CHECKOUT:
        return
    if not DEFAULT_CONFIG_DIR.is_dir():
        raise FileNotFoundError(
            f"Packaged OCBrain default configuration is missing: {DEFAULT_CONFIG_DIR}"
        )
    if CONFIG_DIR.is_symlink():
        raise RuntimeError(f"Refusing to use configuration directory symlink: {CONFIG_DIR}")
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
    if MODULES_DIR.is_symlink():
        raise RuntimeError(f"Refusing to use module storage directory symlink: {MODULES_DIR}")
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
            root = MODULES_DIR.resolve()
            target = root
            for part in relative.parts[:-1]:
                target = target / part
                if target.is_symlink():
                    raise RuntimeError(f"Refusing to traverse module source symlink: {target}")
                target.mkdir(parents=False, exist_ok=True)
                if not target.resolve().is_relative_to(root):
                    raise RuntimeError(f"Module source target escapes persistent root: {target}")
            target = target / relative.name
            if target.is_symlink():
                raise RuntimeError(f"Refusing to overwrite module source symlink: {target}")
            if not target.exists() or source.read_bytes() != target.read_bytes():
                temporary = target.with_name(target.name + ".ocbrain-tmp")
                shutil.copy2(source, temporary)
                os.replace(temporary, target)


def prepare_runtime_layout() -> None:
    """Import deprecated install-layout state, then seed packaged resources.

    This one-time compatibility import is separate from the normal, versioned
    data-schema migrations executed by core.migrator during application startup.
    """
    if IS_SOURCE_CHECKOUT:
        # A source checkout keeps its current config, modules, data and token
        # paths, but older checkouts stored the MemoryVault under data/memory.
        # Import only marker-bounded legacy state from the checkout root before
        # MemoryVault initializes; never search unrelated working directories.
        migrate_legacy_install_state(
            legacy_root=None,
            runtime_root=STATE_DIR,
            config_dir=CONFIG_DIR,
            modules_dir=MODULES_DIR,
            data_dir=DATA_DIR,
            state_dir=STATE_DIR,
            memory_dir=MEMORY_DIR,
            enabled=True,
            token_file=DATA_DIR / "api_token",
            working_directory=PROJECT_ROOT,
        )
        return
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)

    # One-time bridge from the deprecated site-packages layout. Run it before
    # defaults or mutable stores initialize. Ordinary update migrations are
    # versioned separately in core.migrator and run during application startup.
    migrate_legacy_install_state(
        legacy_root=LEGACY_WHEEL_ROOT,
        runtime_root=RUNTIME_ROOT,
        config_dir=CONFIG_DIR,
        modules_dir=MODULES_DIR,
        data_dir=DATA_DIR,
        state_dir=STATE_DIR,
        memory_dir=MEMORY_DIR,
        enabled=True,
        token_file=RUNTIME_ROOT / "api_token",
    )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _copy_default_config()
    _sync_module_sources()


prepare_runtime_layout()
