"""Smoke checks for a frozen OCBrain installation.

Run with `ocbrain-start.exe --check-install`. This deliberately avoids starting
Ollama, downloading embedding models, binding a port, or starting background
services. It validates the frozen resources and the import/path operations that
the regular service needs before it starts serving requests.
"""
from __future__ import annotations

import importlib
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


def _probe_writable(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".ocbrain-write-check-", dir=directory)
    os.close(fd)
    Path(name).unlink()


def _check_sqlite_roundtrip(runtime_dir: Path) -> None:
    """Verify SQLite writes and close the handle before deleting its files.

    sqlite3.Connection's context manager commits or rolls back a transaction;
    it does not close the connection. Windows refuses to unlink an open
    database, so explicitly close it before cleaning up the probe files.
    """
    runtime_dir.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix=".ocbrain-sqlite-check-",
        suffix=".db",
        dir=runtime_dir,
    )
    os.close(fd)
    path = Path(name)
    connection = None
    try:
        connection = sqlite3.connect(path)
        with connection:
            connection.execute("CREATE TABLE smoke_check (value INTEGER NOT NULL)")
            connection.execute("INSERT INTO smoke_check VALUES (1)")
            value = connection.execute(
                "SELECT value FROM smoke_check"
            ).fetchone()[0]
            if value != 1:
                raise RuntimeError(
                    "SQLite read-after-write returned an unexpected value"
                )
    finally:
        try:
            if connection is not None:
                connection.close()
        finally:
            for suffix in ("", "-wal", "-shm"):
                try:
                    Path(f"{path}{suffix}").unlink()
                except FileNotFoundError:
                    pass


def main() -> int:
    errors: list[str] = []

    def check(label: str, action) -> None:
        try:
            action()
            print(f"[OK] {label}")
        except Exception as exc:
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
            print(f"[FAIL] {label}: {type(exc).__name__}: {exc}")

    def check_frozen_resources() -> None:
        if not getattr(sys, "frozen", False):
            raise RuntimeError("This diagnostic must run from the frozen executable")
        bundle_root = Path(getattr(sys, "_MEIPASS", ""))
        if not bundle_root.is_dir():
            raise FileNotFoundError(f"PyInstaller extraction directory missing: {bundle_root}")
        for relative in (
            Path("config") / "settings.toml",
            Path("config") / "sources.toml",
            Path("config") / "models.toml",
            Path("modules") / "__init__.py",
            Path("version.txt"),
        ):
            target = bundle_root / relative
            if not target.is_file():
                raise FileNotFoundError(f"Bundled resource missing: {relative}")

    check("PyInstaller frozen resources", check_frozen_resources)

    def check_user_paths() -> None:
        from core.paths import APP_VERSION_FILE, DATA_DIR, RUNTIME_DIR, MODULES_DIR, MODULE_CODE_DIRS
        from core.config import CONFIG_DIR

        for name, path in (
            ("data", DATA_DIR),
            ("runtime", RUNTIME_DIR),
            ("config", CONFIG_DIR),
        ):
            _probe_writable(Path(path))
            print(f"     {name}: {path}")

        if not MODULES_DIR.is_dir():
            raise FileNotFoundError(f"Bundled modules directory missing: {MODULES_DIR}")
        for root in MODULE_CODE_DIRS:
            if root == MODULES_DIR:
                continue
            Path(root).mkdir(parents=True, exist_ok=True)

        version = Path(APP_VERSION_FILE)
        if not version.is_file():
            raise FileNotFoundError(f"Version file missing: {version}")

    check("Persistent Windows data/config paths", check_user_paths)

    def check_sqlite() -> None:
        from core.paths import RUNTIME_DIR

        _check_sqlite_roundtrip(Path(RUNTIME_DIR))

    check("SQLite create/write/read/delete", check_sqlite)

    def check_runtime_imports() -> None:
        for module_name in (
            "uvicorn",
            "chromadb",
            "fastapi",
            "PIL",
            "interface.api",
            "interface.tray",
            "interface.auth",
            "core.module_registry",
            "core.runtime.state",
        ):
            importlib.import_module(module_name)

    check("Core runtime and API imports", check_runtime_imports)

    def check_offline_embedding_fallback() -> None:
        from unittest.mock import patch
        from chromadb.utils import embedding_functions
        from modules import embedding_fn

        embedding_fn._cache.clear()
        try:
            with patch.object(
                embedding_functions,
                "SentenceTransformerEmbeddingFunction",
                side_effect=OSError("offline smoke test"),
            ):
                embedder = embedding_fn.get_embedding_function("coding")
                if not isinstance(embedder, embedding_fn.HashEmbeddingFunction):
                    raise RuntimeError("offline model failure did not select the hash embedder")
                vector = embedder(["offline startup check"])[0]
                if len(vector) != 384:
                    raise RuntimeError("hash embedding returned an unexpected vector size")
        finally:
            embedding_fn._cache.clear()

    check("Offline embedding-model fallback", check_offline_embedding_fallback)

    def check_dynamic_expert_modules() -> None:
        from core.paths import MODULES_DIR, MODULE_CODE_DIRS

        package = importlib.import_module("modules")
        for root in MODULE_CODE_DIRS:
            value = str(root)
            if value not in package.__path__:
                package.__path__.append(value)

        discovered: list[str] = []
        seen: set[str] = set()
        for root in MODULE_CODE_DIRS:
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if (
                    not folder.is_dir()
                    or folder.name.startswith("_")
                    or folder.name in {"base", "__pycache__"}
                    or folder.name in seen
                    or not (folder / "module.py").is_file()
                ):
                    continue
                seen.add(folder.name)
                importlib.import_module(f"modules.{folder.name}.module")
                discovered.append(folder.name)

        if not discovered:
            raise RuntimeError(f"No expert module source files found below {MODULES_DIR}")
        print(f"     expert modules imported: {', '.join(discovered)}")

    check("Dynamically discovered expert modules", check_dynamic_expert_modules)

    if errors:
        print("\nOCBrain Windows package check FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1

    print("\nOCBrain Windows package check PASSED.")
    print("No server, model download, or Ollama request was started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
