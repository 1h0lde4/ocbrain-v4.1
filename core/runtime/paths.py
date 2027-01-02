"""Installation-aware resource and writable-state paths.

Source checkouts retain repository-local resource/config/module/data paths.
Their writable runtime-state root defaults to repository-local .data, but can
be redirected with an absolute OCBRAIN_STATE_DIR. Frozen and wheel installs use
per-user application data, never the PyInstaller extraction directory or
site-packages, for mutable configuration, module sources/state, and databases.
"""
import hashlib
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Optional

from core.runtime.legacy_migration import migrate_legacy_install_state

log = logging.getLogger("ocbrain.runtime.paths")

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


_MODULE_SYNC_MANIFEST = ".ocbrain-managed-sources.json"
_MODULE_SYNC_CONFLICTS = ".ocbrain-sync-conflicts"
_MODULE_SYNC_QUARANTINE = ".ocbrain-quarantine"
_MODULE_SYNC_SCHEMA = 1


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest_relative(key: str) -> Path:
    if not isinstance(key, str) or not key or "\\" in key:
        raise RuntimeError(f"Module source manifest contains an unsafe path: {key!r}")
    pure = PurePosixPath(key)
    if (
        pure.is_absolute()
        or pure.as_posix() != key
        or any(part in ("", ".", "..") for part in pure.parts)
    ):
        raise RuntimeError(f"Module source manifest contains an unsafe path: {key!r}")
    return Path(*pure.parts)


def _load_module_source_manifest(path: Path) -> dict:
    if path.is_symlink():
        raise RuntimeError(f"Refusing to use module source manifest symlink: {path}")
    if not path.exists():
        return {"schema": _MODULE_SYNC_SCHEMA, "files": {}}
    if not path.is_file():
        raise RuntimeError(f"Module source manifest is not a regular file: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Module source manifest cannot be read: {path}: {exc}") from exc
    if (
        not isinstance(data, dict)
        or data.get("schema") != _MODULE_SYNC_SCHEMA
        or not isinstance(data.get("files"), dict)
    ):
        raise RuntimeError(f"Module source manifest is malformed: {path}")
    files: dict[str, str] = {}
    for key, digest in data["files"].items():
        if not isinstance(key, str) or not isinstance(digest, str):
            raise RuntimeError(f"Module source manifest is malformed: {path}")
        _manifest_relative(key)
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise RuntimeError(f"Module source manifest is malformed: {path}")
        files[key] = digest
    return {"schema": _MODULE_SYNC_SCHEMA, "files": files}


def _write_module_source_manifest(path: Path, manifest: dict) -> None:
    if path.is_symlink():
        raise RuntimeError(f"Refusing to overwrite module source manifest symlink: {path}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".ocbrain-module-manifest-", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _module_target(root: Path, relative: Path) -> Path:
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
    if target.exists() and not target.is_file():
        raise RuntimeError(f"Module source target is not a regular file: {target}")
    return target


def _write_module_source_bytes(target: Path, data: bytes) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".ocbrain-tmp", dir=str(target.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _ensure_module_control_dir(root: Path, name: str) -> Path:
    path = root / name
    if path.is_symlink():
        raise RuntimeError(f"Refusing to use module sync control symlink: {path}")
    path.mkdir(exist_ok=True)
    if not path.resolve().is_relative_to(root):
        raise RuntimeError(f"Module sync control directory escapes persistent root: {path}")
    return path


def _backup_module_conflict(root: Path, relative: Path, data: bytes) -> Path:
    conflict_root = _ensure_module_control_dir(root, _MODULE_SYNC_CONFLICTS)
    backup_parent = conflict_root
    for part in relative.parts[:-1]:
        backup_parent = backup_parent / part
        if backup_parent.is_symlink():
            raise RuntimeError(f"Refusing to traverse module conflict symlink: {backup_parent}")
        backup_parent.mkdir(exist_ok=True)
        if not backup_parent.resolve().is_relative_to(root):
            raise RuntimeError(f"Module conflict path escapes persistent root: {backup_parent}")
    digest = _sha256_bytes(data)
    backup = backup_parent / f"{relative.name}.{digest[:12]}.bak"
    if backup.is_symlink():
        raise RuntimeError(f"Refusing to overwrite module conflict backup symlink: {backup}")
    if not backup.exists():
        _write_module_source_bytes(backup, data)
    elif not backup.is_file() or backup.read_bytes() != data:
        raise RuntimeError(f"Module conflict backup is not a regular matching file: {backup}")
    return backup


def _quarantine_module_directory(root: Path, module_name: str) -> None:
    source = root / module_name
    if source.is_symlink():
        raise RuntimeError(f"Refusing to quarantine symlinked module directory: {source}")
    if not source.exists():
        return
    quarantine_root = _ensure_module_control_dir(root, _MODULE_SYNC_QUARANTINE)
    destination = quarantine_root / module_name
    suffix = 2
    while destination.exists() or destination.is_symlink():
        destination = quarantine_root / f"{module_name}-{suffix}"
        suffix += 1
    os.replace(source, destination)
    log.warning("Quarantined removed managed module directory %s at %s", source, destination)


def _prune_empty_module_parents(root: Path, relative: Path) -> None:
    parent = (root / relative).parent
    while parent != root:
        if parent.is_symlink():
            break
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent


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
    root = MODULES_DIR.resolve()
    manifest_path = root / _MODULE_SYNC_MANIFEST
    previous_manifest = _load_module_source_manifest(manifest_path)
    previous_files = previous_manifest["files"]

    sources: dict[str, bytes] = {}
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
            sources[relative.as_posix()] = source.read_bytes()

    current_modules = {
        PurePosixPath(key).parts[0]
        for key in sources
        if len(PurePosixPath(key).parts) > 1
    }
    previous_modules = {
        PurePosixPath(key).parts[0]
        for key in previous_files
        if len(PurePosixPath(key).parts) > 1
    }

    # A module directory removed from the packaged release is moved aside as a
    # whole so learned weights, knowledge stores and local edits survive while
    # the removed code stops loading.
    for module_name in sorted(previous_modules - current_modules):
        _quarantine_module_directory(root, module_name)

    managed_files: dict[str, str] = {}
    for key in sorted(sources):
        data = sources[key]
        source_hash = _sha256_bytes(data)
        relative = _manifest_relative(key)
        target = _module_target(root, relative)
        if not target.exists():
            _write_module_source_bytes(target, data)
            managed_files[key] = source_hash
            continue
        target_data = target.read_bytes()
        if target_data == data:
            managed_files[key] = source_hash
            continue
        target_hash = _sha256_bytes(target_data)
        previous_hash = previous_files.get(key)
        if previous_hash is None or target_hash != previous_hash:
            # Never discard a local edit or a pre-existing file that was not
            # installed by this manifest. Preserve it before replacing.
            backup = _backup_module_conflict(root, relative, target_data)
            log.warning("Preserved module source conflict for %s at %s", key, backup)
        _write_module_source_bytes(target, data)
        managed_files[key] = source_hash

    for key in sorted(set(previous_files) - set(sources)):
        parts = PurePosixPath(key).parts
        if len(parts) > 1 and parts[0] in (previous_modules - current_modules):
            continue
        relative = _manifest_relative(key)
        target = root
        missing_parent = False
        for part in relative.parts[:-1]:
            target = target / part
            if target.is_symlink():
                raise RuntimeError(f"Refusing to traverse module source symlink: {target}")
            if not target.exists():
                missing_parent = True
                break
            if not target.is_dir():
                missing_parent = True
                break
        if missing_parent:
            continue
        target = target / relative.name
        if target.is_symlink():
            raise RuntimeError(f"Refusing to remove stale module source symlink: {target}")
        if not target.exists():
            continue
        if not target.is_file():
            continue
        if _sha256_bytes(target.read_bytes()) == previous_files[key]:
            target.unlink()
            _prune_empty_module_parents(root, relative)
            continue
        log.warning(
            "Preserved locally modified stale module source %s after upstream removal",
            target,
        )

    manifest = {"schema": _MODULE_SYNC_SCHEMA, "files": managed_files}
    if manifest != previous_manifest:
        _write_module_source_manifest(manifest_path, manifest)


def _warn_about_state_left_in_launch_directory() -> None:
    """Earlier releases kept .data under whichever directory OCBrain was started from."""
    if os.environ.get("OCBRAIN_STATE_DIR") is not None:
        return
    try:
        candidate = Path.cwd() / ".data"
        if candidate.resolve() == STATE_DIR.resolve():
            return
        markers = ("runtime_state.sqlite", "memory/unified.db", "events/stream.db")
        if not any((candidate / marker).is_file() for marker in markers):
            return
    except OSError:
        return
    log.warning(
        "Found OCBrain state in %s, which is not read: state now lives in %s. "
        "To keep using the older state, set OCBRAIN_STATE_DIR=%s",
        candidate, STATE_DIR, candidate,
    )


def prepare_runtime_layout() -> None:
    """Import deprecated install-layout state, then seed packaged resources.

    This one-time compatibility import is separate from the normal, versioned
    data-schema migrations executed by core.migrator during application startup.
    """
    if IS_SOURCE_CHECKOUT:
        _warn_about_state_left_in_launch_directory()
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
