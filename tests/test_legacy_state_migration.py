import json
import sqlite3
from pathlib import Path

import pytest

from core.runtime.legacy_migration import (
    MIGRATION_ID,
    LegacyStateMigrationError,
    migrate_legacy_install_state,
)


def _migrate(legacy_root: Path | None, runtime_root: Path):
    return migrate_legacy_install_state(
        legacy_root=legacy_root,
        runtime_root=runtime_root,
        config_dir=runtime_root / "config",
        modules_dir=runtime_root / "modules",
        data_dir=runtime_root / "data",
        state_dir=runtime_root / ".data",
        memory_dir=runtime_root / ".data" / "memory",
        enabled=True,
        token_file=runtime_root / "api_token",
    )


def _create_sqlite(path: Path, *, keep_open: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA wal_autocheckpoint=0")
    connection.execute("CREATE TABLE records (value TEXT NOT NULL)")
    connection.execute("INSERT INTO records(value) VALUES ('committed-from-wal')")
    connection.commit()
    if keep_open:
        return connection
    connection.close()
    return None


def test_legacy_site_packages_state_migrates_before_new_runtime_uses_it(tmp_path, monkeypatch):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    new_working_directory = tmp_path / "new-working-directory"
    new_working_directory.mkdir()
    monkeypatch.chdir(new_working_directory)

    legacy_config = legacy / "config" / "settings.toml"
    legacy_config.parent.mkdir(parents=True)
    legacy_config.write_text("[global]\nollama_host = 'http://old-host:11434'\n", encoding="utf-8")

    module_root = legacy / "modules" / "coding"
    module_root.mkdir(parents=True)
    (module_root / "module.py").write_text("CUSTOM_MODULE = True\n", encoding="utf-8")
    (module_root / "weights" / "active").mkdir(parents=True)
    (module_root / "weights" / "active" / "adapter.bin").write_bytes(b"legacy-weights")
    _create_sqlite(module_root / "knowledge.db")

    (legacy / "data" / "raw" / "coding").mkdir(parents=True)
    (legacy / "data" / "raw" / "coding" / "pair.json").write_text(
        '{"query":"legacy question","answer":"legacy answer"}', encoding="utf-8"
    )
    (legacy / "data").mkdir(exist_ok=True)
    (legacy / "data" / "brain_state.json").write_text(
        '{"schema_version":2,"total_queries_handled":41}', encoding="utf-8"
    )
    (legacy / "data" / "memory").mkdir(parents=True)
    (legacy / "data" / "memory" / "vault.json").write_text(
        '[{"id":"legacy-entry","fact":"persist this memory"}]', encoding="utf-8"
    )
    token = legacy / "data" / "api_token"
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("legacy-api-token-value-0123456789abcdef", encoding="utf-8")
    token.chmod(0o600)
    ledger = token.with_name("api_token.revoked")
    ledger.write_text(
        json.dumps({"version": 1, "revoked": [{"sha256": "a" * 64, "at": "2026-01-01T00:00:00Z", "reason": "legacy"}]}),
        encoding="utf-8",
    )

    # Keep the old writer open so the committed WAL contents must be captured by
    # SQLite's backup API rather than copying only the main database file.
    old_stream = legacy / ".data" / "events" / "stream.db"
    writer = _create_sqlite(old_stream, keep_open=True)
    try:
        manifest = _migrate(legacy, runtime)
        migrated_stream = runtime / ".data" / "events" / "stream.db"
        with sqlite3.connect(migrated_stream) as connection:
            rows = connection.execute("SELECT value FROM records").fetchall()
    finally:
        writer.close()

    assert manifest["status"] == "complete"
    assert manifest["conflict_count"] == 0
    assert (runtime / "config" / "settings.toml").read_text(encoding="utf-8") == legacy_config.read_text(encoding="utf-8")
    assert (runtime / "modules" / "coding" / "module.py").read_text(encoding="utf-8") == "CUSTOM_MODULE = True\n"
    assert (runtime / "modules" / "coding" / "weights" / "active" / "adapter.bin").read_bytes() == b"legacy-weights"
    assert (runtime / "modules" / "coding" / "knowledge.db").is_file()
    assert (runtime / "data" / "raw" / "coding" / "pair.json").is_file()
    assert json.loads((runtime / "data" / "brain_state.json").read_text(encoding="utf-8"))["total_queries_handled"] == 41
    vault = json.loads((runtime / ".data" / "memory" / "vault.json").read_text(encoding="utf-8"))
    assert vault[0]["id"] == "legacy-entry"
    assert rows == [("committed-from-wal",)]
    assert (runtime / "api_token").read_text(encoding="utf-8") == "legacy-api-token-value-0123456789abcdef"
    migrated_ledger = json.loads((runtime / "api_token.revoked").read_text(encoding="utf-8"))
    assert migrated_ledger["revoked"][0]["sha256"] == "a" * 64
    assert not (runtime / "data" / "api_token").exists()
    assert not (runtime / "data" / "api_token.revoked").exists()

    # The old install tree and its source files remain in place as recovery data.
    assert legacy_config.is_file()
    assert (legacy / "data" / "memory" / "vault.json").is_file()
    assert (legacy / "data" / "api_token").is_file()
    assert (legacy / "data" / "api_token.revoked").is_file()
    assert old_stream.is_file()
    assert not (runtime / "data" / "memory" / "vault.json").exists()
    receipt = runtime / ".ocbrain-migrations" / f"{MIGRATION_ID}.json"
    assert json.loads(receipt.read_text(encoding="utf-8"))["source_retained"] is True


def test_legacy_migration_is_idempotent_and_preserves_conflicting_destination(tmp_path, monkeypatch):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    new_working_directory = tmp_path / "new-working-directory"
    new_working_directory.mkdir()
    monkeypatch.chdir(new_working_directory)
    source = legacy / "config" / "settings.toml"
    source.parent.mkdir(parents=True)
    source.write_text("legacy-user-config = true\n", encoding="utf-8")

    destination = runtime / "config" / "settings.toml"
    destination.parent.mkdir(parents=True)
    destination.write_text("newer-user-config = true\n", encoding="utf-8")

    first = _migrate(legacy, runtime)
    backup = (
        runtime / ".data" / "legacy-migration-conflicts"
        / "site-packages-config" / "settings.toml"
    )
    assert first["status"] == "complete_with_conflicts"
    assert first["conflict_count"] == 1
    assert destination.read_text(encoding="utf-8") == "newer-user-config = true\n"
    assert backup.read_text(encoding="utf-8") == "legacy-user-config = true\n"

    source.write_text("changed-after-migration\n", encoding="utf-8")
    second = _migrate(legacy, runtime)

    assert second == first
    assert backup.read_text(encoding="utf-8") == "legacy-user-config = true\n"
    assert destination.read_text(encoding="utf-8") == "newer-user-config = true\n"


def test_known_working_directory_legacy_paths_are_discovered_without_copying_arbitrary_data(
    tmp_path, monkeypatch
):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    old_cwd = tmp_path / "old-working-directory"
    (old_cwd / ".data" / "memory").mkdir(parents=True)
    (old_cwd / ".data" / "memory" / "vault.json").write_text(
        '[{"id":"cwd-memory"}]', encoding="utf-8"
    )
    (old_cwd / "data" / "memory").mkdir(parents=True)
    (old_cwd / "data" / "memory" / "vault.json").write_text(
        '[{"id":"cwd-data-memory"}]', encoding="utf-8"
    )
    (old_cwd / ".data" / "unrelated").mkdir(parents=True)
    (old_cwd / ".data" / "unrelated" / "private.txt").write_text(
        "not a known OCBrain marker", encoding="utf-8"
    )
    monkeypatch.chdir(old_cwd)

    manifest = _migrate(legacy, runtime)

    memory = runtime / ".data" / "memory" / "vault.json"
    assert json.loads(memory.read_text(encoding="utf-8"))[0]["id"] == "cwd-memory"
    assert manifest["status"] == "complete_with_conflicts"
    assert manifest["conflict_count"] == 1
    # Once an old OCBrain marker is found, the entire old .data tree is retained.
    assert (runtime / ".data" / "unrelated" / "private.txt").read_text(encoding="utf-8") == "not a known OCBrain marker"
    assert (old_cwd / ".data" / "unrelated" / "private.txt").is_file()


def test_legacy_migration_fails_closed_on_symlinks_and_does_not_write_receipt(tmp_path, monkeypatch):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    new_working_directory = tmp_path / "new-working-directory"
    new_working_directory.mkdir()
    monkeypatch.chdir(new_working_directory)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "module.py").write_text("OUTSIDE = True\n", encoding="utf-8")
    (legacy / "modules").mkdir(parents=True)
    (legacy / "modules" / "coding").symlink_to(outside, target_is_directory=True)

    with pytest.raises(LegacyStateMigrationError, match="symlink"):
        _migrate(legacy, runtime)

    receipt = runtime / ".ocbrain-migrations" / f"{MIGRATION_ID}.json"
    assert not receipt.exists()
    assert (legacy / "modules" / "coding").is_symlink()
    assert (outside / "module.py").read_text(encoding="utf-8") == "OUTSIDE = True\n"


def test_disabled_legacy_migration_does_not_touch_source_or_target(tmp_path):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    (legacy / "config").mkdir(parents=True)
    (legacy / "config" / "settings.toml").write_text("legacy\n", encoding="utf-8")

    result = migrate_legacy_install_state(
        legacy_root=legacy,
        runtime_root=runtime,
        config_dir=runtime / "config",
        modules_dir=runtime / "modules",
        data_dir=runtime / "data",
        state_dir=runtime / ".data",
        memory_dir=runtime / ".data" / "memory",
        enabled=False,
    )

    assert result is None
    assert not runtime.exists()
    assert (legacy / "config" / "settings.toml").is_file()


def test_unmarked_working_directory_data_is_not_migrated(tmp_path, monkeypatch):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    old_cwd = tmp_path / "unrelated-project"
    (old_cwd / ".data" / "private").mkdir(parents=True)
    (old_cwd / ".data" / "private" / "notes.txt").write_text(
        "not OCBrain state", encoding="utf-8"
    )
    monkeypatch.chdir(old_cwd)

    manifest = _migrate(legacy, runtime)

    assert manifest["status"] == "complete"
    assert not (runtime / ".data" / "private" / "notes.txt").exists()
    assert (old_cwd / ".data" / "private" / "notes.txt").is_file()


def test_frozen_first_start_imports_marked_cwd_and_later_imports_explicit_wheel_root(tmp_path, monkeypatch):
    runtime = tmp_path / 'user-data'
    old_cwd = tmp_path / 'old-working-directory'
    vault = old_cwd / '.data' / 'memory' / 'vault.json'
    vault.parent.mkdir(parents=True)
    vault.write_text('[{"id":"frozen-cwd-memory"}]', encoding="utf-8")
    monkeypatch.chdir(old_cwd)

    first = _migrate(None, runtime)
    assert first["legacy_root"] is None
    assert json.loads((runtime / ".data" / "memory" / "vault.json").read_text(encoding="utf-8"))[0]["id"] == "frozen-cwd-memory"

    legacy = tmp_path / 'old-venv' / 'site-packages' / 'ocbrain'
    old_config = legacy / 'config' / 'settings.toml'
    old_config.parent.mkdir(parents=True)
    old_config.write_text("[legacy]\nwheel = true\n", encoding="utf-8")

    second = _migrate(legacy, runtime)
    assert second["legacy_root"] == str(legacy)
    assert (runtime / "config" / "settings.toml").read_text(encoding="utf-8") == old_config.read_text(encoding="utf-8")
    assert vault.is_file() and old_config.is_file()


def test_legacy_api_token_is_migrated_from_previous_working_directory(tmp_path, monkeypatch):
    legacy = tmp_path / "site-packages"
    runtime = tmp_path / "user-data"
    old_cwd = tmp_path / "old-working-directory"
    token = old_cwd / "data" / "api_token"
    token.parent.mkdir(parents=True)
    token.write_text("legacy-cwd-api-token-value-0123456789abcdef", encoding="utf-8")
    ledger = token.with_name("api_token.revoked")
    ledger.write_text('{"version":1,"revoked":[{"sha256":"b"}]}', encoding="utf-8")
    monkeypatch.chdir(old_cwd)

    manifest = _migrate(legacy, runtime)

    assert (runtime / "api_token").read_text(encoding="utf-8") == (
        "legacy-cwd-api-token-value-0123456789abcdef"
    )
    assert json.loads((runtime / "api_token.revoked").read_text(encoding="utf-8"))["revoked"][0]["sha256"] == "b"
    assert token.is_file()
    assert ledger.is_file()
    assert manifest["status"] == "complete"
