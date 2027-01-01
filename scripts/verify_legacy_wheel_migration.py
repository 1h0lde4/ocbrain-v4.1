#!/usr/bin/env python3
"""Prove a pre-PR wheel installation migrates through the native service startup."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import venv

RECEIPT = ".ocbrain-migrations/legacy-wheel-state-v1.json"
TOKEN = "ocbrain-migration-fixture-token-0123456789abcdef"
WAL_VALUE = "committed-in-prior-wheel-wal"


def run_checked(command: list[str], *, cwd: Path | None = None) -> str:
    result = subprocess.run(
        command, cwd=str(cwd) if cwd else None, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {command!r}\n{result.stdout[-12000:]}"
        )
    return result.stdout


def require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise AssertionError(f"missing {label}: {path}")


def create_legacy_install(
    source: Path, base_sha: str, workspace: Path
) -> tuple[Path, Path, sqlite3.Connection]:
    actual_sha = run_checked(["git", "rev-parse", "HEAD"], cwd=source).strip()
    if actual_sha.lower() != base_sha.lower():
        raise RuntimeError(f"wrong legacy source: expected {base_sha}, got {actual_sha}")

    wheel_dir = workspace / "wheels"
    wheel_dir.mkdir()
    print(f"[legacy-wheel-migration] building wheel from exact base {actual_sha}")
    run_checked(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation",
         "--outdir", str(wheel_dir), "."],
        cwd=source,
    )
    wheels = sorted(wheel_dir.glob("ocbrain-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"expected exactly one OCBrain wheel, found {len(wheels)}")

    venv_dir = workspace / "old-wheel-venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(str(venv_dir))
    python = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run_checked(
        [str(python), "-m", "pip", "install", "--disable-pip-version-check",
         "--no-deps", "--no-index", str(wheels[0])]
    )
    package_root = Path(
        run_checked(
            [str(python), "-c",
             "import sysconfig; print(sysconfig.get_paths()['purelib'])"]
        ).strip()
    ).resolve()

    require_file(package_root / "core/runtime/state.py", "pre-PR wheel state marker")
    require_file(package_root / "core/orchestrator.py", "pre-PR wheel orchestrator marker")
    if (package_root / "core/runtime/paths.py").exists():
        raise AssertionError("base wheel unexpectedly contains the PR-added paths.py")

    # Simulate mutable user/runtime files historically written beneath site-packages.
    config = package_root / "config/settings.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        '[global]\nollama_host = "http://127.0.0.1:11434"\n'
        '[legacy_migration_fixture]\nsource = "pre-pr-wheel"\n',
        encoding="utf-8",
    )

    model = package_root / "modules/coding/weights/active/adapter.bin"
    model.parent.mkdir(parents=True, exist_ok=True)
    model.write_bytes(b"pre-pr-wheel-model-artifact\x00\x01")

    data = package_root / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "brain_state.json").write_text(
        json.dumps({"schema_version": 2, "total_queries_handled": 41}),
        encoding="utf-8",
    )
    (data / "memory").mkdir()
    (data / "memory/vault.json").write_text(
        '[{"id":"legacy-wheel-memory","fact":"preserve across native install"}]',
        encoding="utf-8",
    )
    token = data / "api_token"
    token.write_text(TOKEN, encoding="utf-8")
    try:
        token.chmod(0o600)
    except OSError:
        pass
    (data / "api_token.revoked").write_text(
        json.dumps({"version": 1, "revoked": [
            {"sha256": "a" * 64, "at": "2026-01-01T00:00:00Z",
             "reason": "migration-fixture"}
        ]}),
        encoding="utf-8",
    )

    # Keep a committed SQLite row in the old live WAL while native startup imports it.
    stream_db = package_root / ".data/events/stream.db"
    stream_db.parent.mkdir(parents=True, exist_ok=True)
    writer = sqlite3.connect(stream_db)
    writer.execute("PRAGMA journal_mode=WAL")
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("CREATE TABLE records (value TEXT NOT NULL)")
    writer.execute("INSERT INTO records(value) VALUES (?)", (WAL_VALUE,))
    writer.commit()
    wal = Path(str(stream_db) + "-wal")
    if not wal.is_file() or wal.stat().st_size <= 32:
        writer.close()
        raise AssertionError("fixture did not retain its committed SQLite WAL")
    return package_root, model, writer


def process_environment(runtime_root: Path, legacy_root: Path) -> dict[str, str]:
    env = os.environ.copy()
    if os.name == "nt":
        env["LOCALAPPDATA"] = str(runtime_root.parent)
    elif sys.platform == "darwin":
        home = runtime_root.parents[2]
        if runtime_root != home / "Library/Application Support/OCBrain":
            raise ValueError(f"unexpected macOS runtime root: {runtime_root}")
        home.mkdir(parents=True, exist_ok=True)
        env["HOME"] = str(home)
    else:
        raise RuntimeError("this end-to-end migration check supports Windows and macOS")
    env["OCBRAIN_LEGACY_ROOT"] = str(legacy_root)
    env["OCBRAIN_STATE_DIR"] = str(runtime_root / ".data")
    return env


def stop_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=10)


def verify_result(
    runtime_root: Path, legacy_root: Path, model: Path, log_path: Path
) -> None:
    receipt = runtime_root / RECEIPT
    require_file(receipt, "migration receipt written by native startup")
    manifest = json.loads(receipt.read_text(encoding="utf-8"))
    for key, expected in {
        "legacy_root": str(legacy_root),
        "status": "complete",
        "conflict_count": 0,
        "source_retained": True,
    }.items():
        if manifest.get(key) != expected:
            raise AssertionError(
                f"receipt {key}: expected {expected!r}, got {manifest.get(key)!r}"
            )

    config = runtime_root / "config/settings.toml"
    require_file(config, "migrated settings.toml")
    if "[legacy_migration_fixture]" not in config.read_text(encoding="utf-8"):
        raise AssertionError("legacy config contents were not preserved")

    migrated_model = runtime_root / "modules/coding/weights/active/adapter.bin"
    if migrated_model.read_bytes() != model.read_bytes():
        raise AssertionError("legacy module weight artifact was not preserved")

    brain = json.loads((runtime_root / "data/brain_state.json").read_text(encoding="utf-8"))
    if brain.get("total_queries_handled") != 41:
        raise AssertionError("legacy brain state was not preserved")

    vault = json.loads(
        (runtime_root / ".data/memory/vault.json").read_text(encoding="utf-8")
    )
    if not vault or vault[0].get("id") != "legacy-wheel-memory":
        raise AssertionError("legacy memory vault was not preserved")

    if (runtime_root / "api_token").read_text(encoding="utf-8") != TOKEN:
        raise AssertionError("legacy API token was not preserved")
    ledger = json.loads(
        (runtime_root / "api_token.revoked").read_text(encoding="utf-8")
    )
    if ledger.get("revoked", [{}])[0].get("sha256") != "a" * 64:
        raise AssertionError("legacy token revocation ledger was not preserved")

    migrated_db = runtime_root / ".data/events/stream.db"
    require_file(migrated_db, "migrated SQLite event stream")
    with sqlite3.connect(migrated_db) as connection:
        rows = connection.execute("SELECT value FROM records").fetchall()
    if rows != [(WAL_VALUE,)]:
        raise AssertionError(f"committed WAL row was lost: {rows!r}")

    # Migration copies; it must not delete or rewrite the previous installation.
    for path in (
        legacy_root / "config/settings.toml",
        legacy_root / "modules/coding/weights/active/adapter.bin",
        legacy_root / "data/memory/vault.json",
        legacy_root / "data/api_token",
        legacy_root / ".data/events/stream.db",
    ):
        require_file(path, "retained legacy source")

    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    if "Legacy wheel-state migration finished" not in log_text:
        raise AssertionError("native service did not log legacy migration completion")
    if "Running persistent-data schema migrations" not in log_text:
        raise AssertionError("native service did not proceed beyond the legacy import")
    print(
        "[legacy-wheel-migration] PASS: actual base wheel -> native service first start; "
        "config, model artifact, brain state, memory, token, revocation ledger and "
        "committed SQLite WAL copied; old installation retained"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-source", type=Path, required=True)
    parser.add_argument("--expected-base-sha", required=True)
    parser.add_argument("--service-binary", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    args = parser.parse_args()

    if len(args.expected_base_sha) != 40 or any(
        char not in "0123456789abcdefABCDEF" for char in args.expected_base_sha
    ):
        raise ValueError("expected-base-sha must be a full Git commit SHA")
    source = args.legacy_source.resolve(strict=True)
    service = args.service_binary.resolve(strict=True)
    runtime_root = args.runtime_root.resolve(strict=True)
    if not service.is_file():
        raise FileNotFoundError(f"native service executable missing: {service}")

    sentinel = runtime_root / ".f08-package-lifecycle-sentinel"
    require_file(sentinel, "isolated runtime sentinel")
    unexpected = sorted(
        entry.name for entry in runtime_root.iterdir() if entry.name != sentinel.name
    )
    if unexpected:
        raise RuntimeError(f"refusing to migrate into non-empty runtime root: {unexpected}")

    with tempfile.TemporaryDirectory(prefix="ocbrain-legacy-wheel-e2e-") as temp:
        workspace = Path(temp)
        cwd = workspace / "new-working-directory"
        cwd.mkdir()
        legacy_root, model, writer = create_legacy_install(
            source, args.expected_base_sha, workspace
        )
        log_path = workspace / "native-service.log"
        env = process_environment(runtime_root, legacy_root)
        receipt = runtime_root / RECEIPT
        if receipt.exists():
            writer.close()
            raise RuntimeError(f"migration receipt already exists: {receipt}")

        log_stream = log_path.open("w", encoding="utf-8")
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                [str(service)], cwd=str(cwd), env=env,
                stdout=log_stream, stderr=subprocess.STDOUT,
                creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0),
                start_new_session=(os.name != "nt"),
            )
            deadline = time.monotonic() + args.timeout_seconds
            while True:
                log_stream.flush()
                output = log_path.read_text(encoding="utf-8", errors="replace")
                if receipt.is_file() and "Running persistent-data schema migrations" in output:
                    break
                if process.poll() is not None:
                    raise RuntimeError(
                        f"native service exited before migration startup completed "
                        f"(exit={process.returncode})\n{output[-12000:]}"
                    )
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        f"native startup timed out after {args.timeout_seconds}s\n"
                        f"{output[-12000:]}"
                    )
                time.sleep(0.25)
        finally:
            if process is not None:
                stop_tree(process)
            writer.close()
            log_stream.flush()
            log_stream.close()

        verify_result(runtime_root, legacy_root, model, log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
