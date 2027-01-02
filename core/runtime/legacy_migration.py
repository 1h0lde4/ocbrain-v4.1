"""One-time importer for mutable files from the deprecated legacy wheel layout.

The old wheel architecture wrote configuration, module stores, and training
data inside site-packages. The current architecture stores them in a per-user
application root. This module imports that obsolete layout once, before runtime
initialization, leaves old files untouched, and records conflicts in a durable
recovery directory rather than overwriting either copy.

This is deliberately separate from ordinary application-update schema
migrations, which are versioned and maintained in core.migrator. A routine
release does not rerun this importer after its completion receipt exists.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

log = logging.getLogger("ocbrain.runtime.legacy_migration")

MIGRATION_ID = "legacy-wheel-state-v1"
_SQLITE_HEADER = b"SQLite format 3\x00"
_IGNORED_DIRS = {".git", "__pycache__"}
_IGNORED_SUFFIXES = {".pyc", ".pyo"}
_SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
_CWD_STATE_MARKERS = (
    "events/stream.db",
    "events/workflow_claims.db",
    "runtime_state.sqlite",
    "memory/vault.json",
    "memory/cognitive/vault_v4.json",
    "memory/unified.db",
    "memory/archive.db",
    "learning/quarantine.jsonl",
    "learning/shadow_dataset.jsonl",
    "shadow/collector.jsonl",
)

# A wheel installed beside unrelated distributions shares one site-packages
# root. Only entries OCBrain's historical in-package layout actually owned may
# be imported; generic names such as config/data/modules/.data are otherwise
# indistinguishable from another package's files.
_LEGACY_CONFIG_FILES = frozenset({
    "models.toml",
    "settings.toml",
    "settings.yaml",
    "sources.toml",
    "user_prefs.yaml",
})
_LEGACY_DATA_ENTRIES = frozenset({
    "brain_state.json",
    "context.sqlite",
    "raw",
    "chunks",
    "evals",
    "gaps",
    "exports",
})
_LEGACY_MEMORY_ENTRIES = frozenset({
    "vault.json",
    "cognitive",
    "unified.db",
    "archive.db",
    "graph.db",
})
_LEGACY_HIDDEN_STATE_ENTRIES = frozenset({
    "events",
    "memory",
    "learning",
    "shadow",
    "runtime_state.sqlite",
})
_LEGACY_TOP_LEVEL_MODULE_FILES = frozenset({
    "__init__.py",
    "base.py",
    "embedding_fn.py",
})
_LEGACY_BUILTIN_MODULE_DIRS = frozenset({
    "_template",
    "coding",
    "empty_test",
    "knowledge",
    "mock",
    "system_ctrl",
    "web_search",
})


class LegacyStateMigrationError(RuntimeError):
    """The legacy state tree cannot be copied without risking user data."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_sqlite(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER
    except OSError as exc:
        raise LegacyStateMigrationError(
            f"cannot inspect legacy state file {path}: {exc}"
        ) from exc


def _has_vault_marker(path: Path) -> bool:
    for relative in ("vault.json", "cognitive/vault_v4.json"):
        candidate = path / relative
        if candidate.is_file() and not candidate.is_symlink():
            return True
    return False


def _has_cwd_state_marker(path: Path) -> bool:
    for relative in _CWD_STATE_MARKERS:
        candidate = path / relative
        if not candidate.is_file() or candidate.is_symlink():
            continue
        if candidate.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
            if _is_sqlite(candidate):
                return True
        elif candidate.name.endswith(".json"):
            try:
                value = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if isinstance(value, (dict, list)):
                return True
        else:
            return True
    return False


def _root_entry_allowed(name: str, allowed: Iterable[str]) -> bool:
    if name in allowed:
        return True
    for suffix in _SIDECAR_SUFFIXES:
        if not name.endswith(suffix):
            continue
        primary = name[:-len(suffix)]
        if primary in allowed and primary.lower().endswith((".db", ".sqlite", ".sqlite3")):
            return True
    return False


def _looks_like_ocbrain_modules_root(path: Path) -> bool:
    """Return whether ``path`` contains OCBrain's historical modules package."""
    if path.is_symlink() or not path.is_dir():
        return False
    candidates: list[Path] = [path / "base.py"]
    try:
        candidates.extend(
            child / "module.py"
            for child in path.iterdir()
            if not child.is_symlink() and child.is_dir()
        )
    except OSError:
        return False
    for candidate in candidates:
        if candidate.is_symlink() or not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "BaseModule" in text:
            return True
    return False


def _looks_like_ocbrain_memory_root(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    if _has_vault_marker(path):
        return True
    for name in ("unified.db", "archive.db", "graph.db"):
        candidate = path / name
        if candidate.is_file() and not candidate.is_symlink() and _is_sqlite(candidate):
            return True
    return False


def _legacy_module_root_entries(path: Path) -> frozenset[str]:
    entries = set(_LEGACY_TOP_LEVEL_MODULE_FILES) | set(_LEGACY_BUILTIN_MODULE_DIRS)
    try:
        children = list(path.iterdir())
    except OSError:
        return frozenset(entries)
    for child in children:
        if child.is_symlink() or not child.is_dir():
            continue
        if (child / "module.py").is_file() and not (child / "module.py").is_symlink():
            entries.add(child.name)
    return frozenset(entries)


def _skipped_result(source: Path, destination: Path, reason: str) -> dict:
    return {
        "source": str(source),
        "destination": str(destination),
        "copied": 0,
        "identical": 0,
        "conflicts": [],
        "skipped_sidecars": 0,
        "skipped_unowned": True,
        "skip_reason": reason,
    }


def _collect_files(
    source_root: Path,
    *,
    exclude_root_dirs: Iterable[str] = (),
    include_root_entries: Iterable[str] | None = None,
) -> list[Path]:
    """Preflight the complete source tree before copying any of its files."""
    if source_root.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to migrate a symlinked legacy root: {source_root}"
        )
    try:
        source_root = source_root.resolve(strict=True)
    except OSError as exc:
        raise LegacyStateMigrationError(
            f"cannot resolve legacy state root {source_root}: {exc}"
        ) from exc
    if not source_root.is_dir():
        raise LegacyStateMigrationError(
            f"legacy state root is not a directory: {source_root}"
        )

    excluded_root = set(exclude_root_dirs)
    included_root = (
        set(include_root_entries) if include_root_entries is not None else None
    )
    files: list[Path] = []
    for current, directory_names, file_names in os.walk(
        source_root, topdown=True, followlinks=False
    ):
        current_path = Path(current)
        relative_directory = current_path.relative_to(source_root)
        at_root = not relative_directory.parts
        for name in list(directory_names):
            child = current_path / name
            if at_root:
                if name in excluded_root:
                    directory_names.remove(name)
                    continue
                if included_root is not None and not _root_entry_allowed(name, included_root):
                    directory_names.remove(name)
                    continue
            if child.is_symlink():
                raise LegacyStateMigrationError(
                    f"refusing to follow legacy directory symlink: {child}"
                )
            if name in _IGNORED_DIRS:
                directory_names.remove(name)
                continue

        for name in sorted(file_names):
            if at_root:
                if name in excluded_root:
                    continue
                if included_root is not None and not _root_entry_allowed(name, included_root):
                    continue
            candidate = current_path / name
            if candidate.is_symlink():
                raise LegacyStateMigrationError(
                    f"refusing to copy legacy file symlink: {candidate}"
                )
            if candidate.suffix.lower() in _IGNORED_SUFFIXES:
                continue
            if not candidate.is_file():
                raise LegacyStateMigrationError(
                    f"unsupported non-regular item in legacy state: {candidate}"
                )
            files.append(candidate)

    return sorted(files, key=lambda item: item.relative_to(source_root).as_posix())


def _stage_file(source: Path, target_parent: Path) -> Path:
    """Create a stable staged copy, using SQLite's backup API for database files."""
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".ocbrain-migration-", dir=str(target_parent)
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        if _is_sqlite(source):
            source_uri = source.resolve(strict=True).as_uri() + "?mode=ro"
            with closing(sqlite3.connect(
                source_uri, uri=True, timeout=30.0
            )) as source_connection:
                with closing(sqlite3.connect(str(temporary), timeout=30.0)) as target_connection:
                    source_connection.backup(
                        target_connection, pages=256, sleep=0.05
                    )
                    check = target_connection.execute("PRAGMA quick_check").fetchone()
                    if not check or check[0] != "ok":
                        raise LegacyStateMigrationError(
                            f"SQLite integrity check failed for legacy database {source}"
                        )
            shutil.copystat(source, temporary)
        else:
            before = _sha256(source)
            shutil.copyfile(source, temporary)
            shutil.copystat(source, temporary)
            after = _sha256(source)
            staged = _sha256(temporary)
            if before != after or before != staged:
                raise LegacyStateMigrationError(
                    f"legacy file changed while being copied; stop old OCBrain processes and retry: {source}"
                )
        return temporary
    except LegacyStateMigrationError:
        temporary.unlink(missing_ok=True)
        raise
    except (OSError, sqlite3.Error) as exc:
        temporary.unlink(missing_ok=True)
        raise LegacyStateMigrationError(
            f"failed to take a safe copy of legacy state file {source}: {exc}"
        ) from exc


def _ensure_safe_parent(root: Path, relative: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to write through migration destination symlink: {root}"
        )
    resolved_root = root.resolve()
    parent = root
    for part in relative.parts[:-1]:
        parent = parent / part
        if parent.is_symlink():
            raise LegacyStateMigrationError(
                f"refusing to traverse migration destination symlink: {parent}"
            )
        parent.mkdir(exist_ok=True)
        if not parent.resolve().is_relative_to(resolved_root):
            raise LegacyStateMigrationError(
                f"migration destination escapes its root: {parent}"
            )
    return parent


def _copy_exclusively(staged: Path, destination: Path) -> bool:
    """Publish by exclusive creation for filesystems without hard-link support.

    ``O_CREAT | O_EXCL`` (Python's ``"xb"`` mode) preserves the same
    no-overwrite contract as ``os.link``: a concurrent creator is observed as
    FileExistsError instead of replacing its file. The copy is flushed and
    fsynced before reporting success, and an interrupted copy removes its own
    partial destination so a later run can retry cleanly.
    """
    try:
        stream = destination.open("xb")
    except FileExistsError:
        return False
    try:
        with stream:
            with staged.open("rb") as source:
                shutil.copyfileobj(source, stream, length=1024 * 1024)
            stream.flush()
            os.fsync(stream.fileno())
        shutil.copystat(staged, destination)
    except BaseException:
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return True


def _publish_without_overwrite(staged: Path, destination: Path) -> bool:
    """Atomically create destination; return False if another file won the race.

    Hard links are preferred because they are atomic on POSIX and NTFS. Some
    supported data volumes (for example FAT32/exFAT or network filesystems)
    reject hard links; fall back to an exclusive-create copy there instead of
    making the entire application fail at import time.
    """
    try:
        os.link(staged, destination)
        return True
    except FileExistsError:
        return False
    except OSError as link_error:
        try:
            return _copy_exclusively(staged, destination)
        except FileExistsError:
            return False
        except OSError as copy_error:
            raise LegacyStateMigrationError(
                f"filesystem cannot safely publish migrated file {destination}: "
                f"hard link failed ({link_error}); exclusive copy failed ({copy_error})"
            ) from copy_error


def _copy_tree(
    source_root: Path,
    destination_root: Path,
    conflict_root: Path,
    label: str,
    *,
    exclude_root_dirs: Iterable[str] = (),
    include_root_entries: Iterable[str] | None = None,
) -> dict:
    if source_root.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to migrate through a symlinked legacy root: {source_root}"
        )
    if not source_root.exists():
        return {
            "source": str(source_root),
            "destination": str(destination_root),
            "copied": 0,
            "identical": 0,
            "conflicts": [],
            "skipped_sidecars": 0,
        }
    files = _collect_files(
        source_root,
        exclude_root_dirs=exclude_root_dirs,
        include_root_entries=include_root_entries,
    )
    source_root = source_root.resolve(strict=True)
    destination_root.mkdir(parents=True, exist_ok=True)
    if destination_root.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to write through migration destination symlink: {destination_root}"
        )
    if destination_root.resolve() == source_root:
        return {
            "source": str(source_root),
            "destination": str(destination_root),
            "copied": 0,
            "identical": 0,
            "conflicts": [],
            "skipped_sidecars": 0,
            "skipped_same_path": True,
        }

    relative_files = {
        path.relative_to(source_root): path for path in files
    }
    sidecars: set[Path] = set()
    for relative, source in relative_files.items():
        for suffix in _SIDECAR_SUFFIXES:
            if source.name.endswith(suffix):
                primary = source.with_name(source.name[:-len(suffix)])
                if primary not in files or not _is_sqlite(primary):
                    raise LegacyStateMigrationError(
                        f"legacy SQLite sidecar has no readable primary database: {source}"
                    )
                sidecars.add(relative)
                break

    result = {
        "source": str(source_root),
        "destination": str(destination_root),
        "copied": 0,
        "identical": 0,
        "conflicts": [],
        "skipped_sidecars": len(sidecars),
    }

    for relative, source in relative_files.items():
        if relative in sidecars:
            continue
        if source.is_symlink() or not source.is_file():
            raise LegacyStateMigrationError(
                f"legacy state file changed during migration preflight: {source}"
            )
        parent = _ensure_safe_parent(destination_root, relative)
        destination = parent / relative.name
        staged = _stage_file(source, parent)
        try:
            if destination.is_symlink():
                raise LegacyStateMigrationError(
                    f"refusing to overwrite migration destination symlink: {destination}"
                )
            if destination.exists():
                if not destination.is_file():
                    raise LegacyStateMigrationError(
                        f"migration destination is not a regular file: {destination}"
                    )
                if _sha256(destination) == _sha256(staged):
                    result["identical"] += 1
                    continue
                backup_relative = Path(label) / relative
                backup_parent = _ensure_safe_parent(
                    conflict_root, backup_relative
                )
                backup = backup_parent / backup_relative.name
                source_hash = _sha256(staged)
                if backup.exists():
                    if backup.is_symlink() or not backup.is_file():
                        raise LegacyStateMigrationError(
                            f"migration recovery path is not a regular file: {backup}"
                        )
                    if _sha256(backup) != source_hash:
                        backup = backup.with_name(
                            backup.name + ".sha256-" + source_hash[:12]
                        )
                if not backup.exists():
                    if not _publish_without_overwrite(staged, backup):
                        if _sha256(backup) != source_hash:
                            raise LegacyStateMigrationError(
                                f"could not preserve conflicting legacy file: {source}"
                            )
                result["conflicts"].append({
                    "legacy": str(source),
                    "active": str(destination),
                    "recovery_copy": str(backup),
                    "sha256": source_hash,
                })
                continue

            if _publish_without_overwrite(staged, destination):
                result["copied"] += 1
                continue

            # A concurrent process created the destination after the existence check.
            if destination.is_symlink() or not destination.is_file():
                raise LegacyStateMigrationError(
                    f"migration destination changed during copy: {destination}"
                )
            if _sha256(destination) == _sha256(staged):
                result["identical"] += 1
                continue
            backup_relative = Path(label) / relative
            backup_parent = _ensure_safe_parent(conflict_root, backup_relative)
            backup = backup_parent / backup_relative.name
            source_hash = _sha256(staged)
            if backup.exists():
                if backup.is_symlink() or not backup.is_file():
                    raise LegacyStateMigrationError(
                        f"migration recovery path is not a regular file: {backup}"
                    )
                if _sha256(backup) != source_hash:
                    backup = backup.with_name(
                        backup.name + ".sha256-" + source_hash[:12]
                    )
            if not backup.exists() and not _publish_without_overwrite(staged, backup):
                if backup.is_symlink() or not backup.is_file() or _sha256(backup) != source_hash:
                    raise LegacyStateMigrationError(
                        f"could not preserve concurrent legacy conflict: {source}"
                    )
            result["conflicts"].append({
                "legacy": str(source),
                "active": str(destination),
                "recovery_copy": str(backup),
                "sha256": source_hash,
            })
        finally:
            staged.unlink(missing_ok=True)

    return result


def _copy_single_file(
    source: Path,
    destination: Path,
    conflict_root: Path,
    label: str,
) -> dict:
    result = {
        "source": str(source),
        "destination": str(destination),
        "copied": 0,
        "identical": 0,
        "conflicts": [],
        "skipped_sidecars": 0,
    }
    if source.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to migrate a symlinked legacy file: {source}"
        )
    if not source.exists():
        return result
    if not source.is_file():
        raise LegacyStateMigrationError(
            f"refusing to migrate a non-regular legacy file: {source}"
        )
    parent = _ensure_safe_parent(destination.parent, Path(destination.name))
    destination = parent / destination.name
    staged = _stage_file(source, parent)
    try:
        if destination.is_symlink():
            raise LegacyStateMigrationError(
                f"refusing to overwrite migration destination symlink: {destination}"
            )
        source_hash = _sha256(staged)
        if destination.exists():
            if not destination.is_file():
                raise LegacyStateMigrationError(
                    f"migration destination is not a regular file: {destination}"
                )
            if _sha256(destination) == source_hash:
                result["identical"] += 1
                return result
        elif _publish_without_overwrite(staged, destination):
            result["copied"] += 1
            return result
        elif destination.is_symlink() or not destination.is_file():
            raise LegacyStateMigrationError(
                f"migration destination changed during copy: {destination}"
            )
        elif _sha256(destination) == source_hash:
            result["identical"] += 1
            return result

        backup_relative = Path(label) / source.name
        backup_parent = _ensure_safe_parent(conflict_root, backup_relative)
        backup = backup_parent / backup_relative.name
        if backup.exists():
            if backup.is_symlink() or not backup.is_file():
                raise LegacyStateMigrationError(
                    f"migration recovery path is not a regular file: {backup}"
                )
            if _sha256(backup) != source_hash:
                backup = backup.with_name(
                    backup.name + ".sha256-" + source_hash[:12]
                )
        if not backup.exists() and not _publish_without_overwrite(staged, backup):
            if backup.is_symlink() or not backup.is_file() or _sha256(backup) != source_hash:
                raise LegacyStateMigrationError(
                    f"could not preserve conflicting legacy token file: {source}"
                )
        result["conflicts"].append({
            "legacy": str(source),
            "active": str(destination),
            "recovery_copy": str(backup),
            "sha256": source_hash,
        })
        return result
    finally:
        staged.unlink(missing_ok=True)


def _load_completed_manifest(path: Path) -> dict | None:
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise LegacyStateMigrationError(
            f"legacy migration manifest is not a regular file: {path}"
        )
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LegacyStateMigrationError(
            f"legacy migration manifest cannot be read: {path}: {exc}"
        ) from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("migration_id") != MIGRATION_ID
        or manifest.get("status") not in {"complete", "complete_with_conflicts"}
    ):
        raise LegacyStateMigrationError(
            f"legacy migration manifest is malformed or unsupported: {path}"
        )
    return manifest


def _write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to overwrite migration manifest symlink: {path}"
        )
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".ocbrain-migration-manifest-", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise LegacyStateMigrationError(
            f"could not persist legacy migration receipt {path}: {exc}"
        ) from exc



def _perform_migration(
    *,
    legacy_root: Path | None,
    runtime_root: Path,
    config_dir: Path,
    modules_dir: Path,
    data_dir: Path,
    state_dir: Path,
    memory_dir: Path,
    token_file: Path | None,
    working_directory: Path | None,
    manifest_path: Path,
) -> dict:
    mappings: list[dict] = []
    if legacy_root is not None:
        mappings.extend([
            {
                "label": "site-packages-hidden-state",
                "source": legacy_root / ".data",
                "destination": state_dir,
                "excludes": (),
                "include_root_entries": _LEGACY_HIDDEN_STATE_ENTRIES,
                "ownership": "state",
                "package_root": True,
            },
            {
                "label": "site-packages-data-memory",
                "source": legacy_root / "data" / "memory",
                "destination": memory_dir,
                "excludes": (),
                "include_root_entries": _LEGACY_MEMORY_ENTRIES,
                "ownership": "memory",
                "package_root": True,
            },
            {
                "label": "site-packages-data",
                "source": legacy_root / "data",
                "destination": data_dir,
                "excludes": ("memory", "api_token", "api_token.revoked"),
                "include_root_entries": _LEGACY_DATA_ENTRIES,
                "ownership": None,
                "package_root": True,
            },
            {
                "label": "site-packages-config",
                "source": legacy_root / "config",
                "destination": config_dir,
                "excludes": (),
                "include_root_entries": _LEGACY_CONFIG_FILES,
                "ownership": None,
                "package_root": True,
            },
            {
                "label": "site-packages-modules",
                "source": legacy_root / "modules",
                "destination": modules_dir,
                "excludes": (),
                "include_root_entries": None,
                "ownership": "modules",
                "package_root": True,
            },
        ])

    cwd = Path.cwd() if working_directory is None else Path(working_directory)
    if cwd.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to inspect a symlinked legacy working directory: {cwd}"
        )
    try:
        cwd = cwd.resolve(strict=True)
    except OSError as exc:
        raise LegacyStateMigrationError(
            f"cannot resolve legacy working directory {cwd}: {exc}"
        ) from exc
    if not cwd.is_dir():
        raise LegacyStateMigrationError(
            f"legacy working directory is not a directory: {cwd}"
        )
    cwd_hidden_state = cwd / ".data"
    if (
        (legacy_root is None or cwd_hidden_state != legacy_root / ".data")
        and _has_cwd_state_marker(cwd_hidden_state)
    ):
        mappings.insert(
            1,
            {
                "label": "working-directory-hidden-state",
                "source": cwd_hidden_state,
                "destination": state_dir,
                "excludes": (),
                "include_root_entries": None,
                "ownership": None,
                "package_root": False,
            },
        )
    cwd_data_memory = cwd / "data" / "memory"
    if (
        (legacy_root is None or cwd_data_memory != legacy_root / "data" / "memory")
        and _has_vault_marker(cwd_data_memory)
    ):
        mappings.insert(
            3,
            {
                "label": "working-directory-data-memory",
                "source": cwd_data_memory,
                "destination": memory_dir,
                "excludes": (),
                "include_root_entries": None,
                "ownership": None,
                "package_root": False,
            },
        )

    conflict_root = state_dir / "legacy-migration-conflicts"
    results: list[dict] = []
    for mapping in mappings:
        label = mapping["label"]
        source = mapping["source"]
        destination = mapping["destination"]
        excludes = mapping["excludes"]
        if mapping["package_root"]:
            if source.is_symlink():
                results.append(
                    _skipped_result(source, destination, "symlinked_root")
                )
                continue
            if not source.exists():
                results.append(
                    _copy_tree(
                        source,
                        destination,
                        conflict_root,
                        label,
                        exclude_root_dirs=excludes,
                        include_root_entries=mapping["include_root_entries"],
                    )
                )
                continue
            if not source.is_dir():
                results.append(
                    _skipped_result(source, destination, "not_directory")
                )
                continue
            ownership = mapping["ownership"]
            if ownership == "state" and not _has_cwd_state_marker(source):
                results.append(
                    _skipped_result(source, destination, "no_ownership_marker")
                )
                continue
            if ownership == "memory" and not _looks_like_ocbrain_memory_root(source):
                results.append(
                    _skipped_result(source, destination, "no_ownership_marker")
                )
                continue
            if ownership == "modules" and not _looks_like_ocbrain_modules_root(source):
                results.append(
                    _skipped_result(source, destination, "no_ownership_marker")
                )
                continue
        else:
            if source.is_symlink():
                raise LegacyStateMigrationError(
                    f"refusing to migrate through a symlinked legacy root: {source}"
                )
        if source.exists():
            try:
                if source.resolve() == destination.resolve():
                    continue
            except OSError as exc:
                raise LegacyStateMigrationError(
                    f"cannot resolve legacy migration mapping {source}: {exc}"
                ) from exc
        include_root_entries = mapping["include_root_entries"]
        if label == "site-packages-modules":
            include_root_entries = _legacy_module_root_entries(source)
        results.append(
            _copy_tree(
                source,
                destination,
                conflict_root,
                label,
                exclude_root_dirs=excludes,
                include_root_entries=include_root_entries,
            )
        )

    if token_file is not None:
        package_data = legacy_root / "data" if legacy_root is not None else None
        package_token = package_data / "api_token" if package_data is not None else None
        package_ledger = package_data / "api_token.revoked" if package_data is not None else None
        cwd_data = cwd / "data"
        cwd_token = cwd_data / "api_token"
        cwd_ledger = cwd_data / "api_token.revoked"

        def candidate_exists(path: Path | None) -> bool:
            return path is not None and (path.exists() or path.is_symlink())

        legacy_token = (
            package_token
            if package_token is not None and (
                candidate_exists(package_token) or not candidate_exists(cwd_token)
            )
            else cwd_token
        )
        token_label = "site-packages-token" if legacy_token == package_token else "working-directory-token"
        legacy_ledger = (
            package_ledger
            if package_ledger is not None and (
                candidate_exists(package_ledger) or not candidate_exists(cwd_ledger)
            )
            else cwd_ledger
        )
        ledger_label = "site-packages-token-ledger" if legacy_ledger == package_ledger else "working-directory-token-ledger"
        results.append(
            _copy_single_file(
                legacy_token,
                Path(token_file),
                conflict_root,
                token_label,
            )
        )
        results.append(
            _copy_single_file(
                legacy_ledger,
                Path(str(token_file) + ".revoked"),
                conflict_root,
                ledger_label,
            )
        )

    conflicts = [
        conflict
        for result in results
        for conflict in result["conflicts"]
    ]
    manifest = {
        "migration_id": MIGRATION_ID,
        "status": "complete_with_conflicts" if conflicts else "complete",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "legacy_root": str(legacy_root) if legacy_root is not None else None,
        "runtime_root": str(runtime_root),
        "mappings": results,
        "conflict_count": len(conflicts),
        "conflicts": conflicts[:500],
        "conflicts_truncated": len(conflicts) > 500,
        "source_retained": True,
    }
    _write_manifest(manifest_path, manifest)

    copied = sum(item["copied"] for item in results)
    identical = sum(item["identical"] for item in results)
    log.info(
        "Legacy wheel-state migration finished: %d files copied, %d already present; "
        "legacy sources retained; receipt=%s",
        copied, identical, manifest_path,
    )
    if conflicts:
        log.warning(
            "Legacy wheel-state migration preserved %d conflicting file(s) in %s. "
            "The active destination was not overwritten; inspect the migration receipt.",
            len(conflicts), conflict_root,
        )
    return manifest


def migrate_legacy_install_state(
    *,
    legacy_root: Path | None,
    runtime_root: Path,
    config_dir: Path,
    modules_dir: Path,
    data_dir: Path,
    state_dir: Path,
    memory_dir: Path,
    enabled: bool,
    token_file: Path | None = None,
    working_directory: Path | None = None,
) -> dict | None:
    """Import the deprecated wheel layout once; never delete legacy files.

    This is not the normal data-schema migration path for daily application
    updates. That versioned path is implemented in core.migrator.

    Recognized historical locations:
      * an explicitly supplied old wheel package root (frozen installs never search Python environments)
      * <site-packages>/config   -> per-user config
      * <site-packages>/modules  -> per-user modules and module knowledge/weights
      * <site-packages>/data     -> per-user data (except legacy memory/token)
      * <site-packages>/data/memory -> per-user .data/memory
      * <site-packages>/data/api_token -> per-user api_token file
      * <site-packages>/data/api_token.revoked -> per-user token exposure ledger
      * <site-packages>/.data   -> per-user .data
      * a supplied working directory's known OCBrain .data/data-memory roots,
        or the process working directory when none is supplied, but only when a
        known OCBrain state marker is present.

    SQLite files are copied with SQLite's online backup API (including committed
    WAL contents); companion non-SQLite files are copied only when stable during
    the copy. The old installation must be stopped during the upgrade. Conflicting
    destination files are never overwritten: the legacy version is preserved under
    legacy-migration-conflicts and recorded in a durable receipt.
    """
    if not enabled:
        return None

    if legacy_root is not None:
        legacy_root = Path(legacy_root)
    runtime_root = Path(runtime_root)
    state_dir = Path(state_dir)
    manifest_path = runtime_root / ".ocbrain-migrations" / f"{MIGRATION_ID}.json"
    if legacy_root is not None and Path(legacy_root).is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to migrate through a symlinked legacy root: {legacy_root}"
        )
    if runtime_root.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to migrate through runtime-root symlink: {runtime_root}"
        )
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = manifest_path.with_suffix(".lock.sqlite")
    if manifest_path.parent.is_symlink() or lock_path.is_symlink():
        raise LegacyStateMigrationError(
            f"refusing to use a symlinked migration-control path: {manifest_path.parent}"
        )

    # Hold a SQLite writer reservation for the whole migration. A second process
    # cannot race the file copy, and a crashed process releases the lock naturally.
    try:
        with closing(sqlite3.connect(str(lock_path), timeout=30.0)) as lock:
            lock.execute("PRAGMA busy_timeout=30000")
            lock.execute("BEGIN IMMEDIATE")
            try:
                completed = _load_completed_manifest(manifest_path)
                if completed is not None and (
                    legacy_root is None or completed.get("legacy_root") is not None
                ):
                    lock.execute("COMMIT")
                    return completed
                # If an earlier frozen start imported only marked CWD state, a
                # later explicit wheel root can add the old package tree safely.
                manifest = _perform_migration(
                    legacy_root=legacy_root,
                    runtime_root=runtime_root,
                    config_dir=Path(config_dir),
                    modules_dir=Path(modules_dir),
                    data_dir=Path(data_dir),
                    state_dir=state_dir,
                    memory_dir=Path(memory_dir),
                    token_file=Path(token_file) if token_file is not None else None,
                    working_directory=(
                        Path(working_directory) if working_directory is not None else None
                    ),
                    manifest_path=manifest_path,
                )
                lock.execute("COMMIT")
                return manifest
            except BaseException:
                try:
                    lock.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
    except sqlite3.Error as exc:
        raise LegacyStateMigrationError(
            f"could not acquire or complete the one-time legacy-state migration lock "
            f"{lock_path}: {exc}"
        ) from exc
