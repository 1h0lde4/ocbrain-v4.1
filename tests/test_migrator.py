import sqlite3
from types import SimpleNamespace

import pytest

from core import migrator


def _version_manager(schema_version):
    calls = []

    def bump(version):
        calls.append(version)
        manager.schema_version = version

    manager = SimpleNamespace(schema_version=schema_version, bump_schema=bump)
    return manager, calls


def test_normal_schema_migrations_run_in_order_and_advance_each_successful_step(monkeypatch):
    manager, bumps = _version_manager(1)
    events = []
    monkeypatch.setattr(migrator, "brain_version_manager", manager)
    monkeypatch.setattr(migrator, "CURRENT_SCHEMA_VERSION", 3)
    monkeypatch.setattr(
        migrator,
        "_MIGRATIONS",
        [
            {"version": 3, "name": "third", "fn": lambda: events.append("v3")},
            {"version": 2, "name": "second", "fn": lambda: events.append("v2")},
        ],
    )

    migrator.run_migrations()

    assert events == ["v2", "v3"]
    assert bumps == [2, 3]
    assert manager.schema_version == 3
    migrator.run_migrations()
    assert events == ["v2", "v3"]


def test_failed_schema_migration_does_not_advance_marker_or_run_later_steps(monkeypatch):
    manager, bumps = _version_manager(1)
    events = []

    def fail():
        events.append("v2")
        raise sqlite3.DatabaseError("fixture migration failure")

    monkeypatch.setattr(migrator, "brain_version_manager", manager)
    monkeypatch.setattr(migrator, "CURRENT_SCHEMA_VERSION", 3)
    monkeypatch.setattr(
        migrator,
        "_MIGRATIONS",
        [
            {"version": 2, "name": "failing", "fn": fail},
            {"version": 3, "name": "must-not-run", "fn": lambda: events.append("v3")},
        ],
    )

    with pytest.raises(sqlite3.DatabaseError, match="fixture migration failure"):
        migrator.run_migrations()
    assert events == ["v2"]
    assert bumps == []
    assert manager.schema_version == 1


def test_migrator_rejects_a_persisted_schema_newer_than_this_build(monkeypatch):
    manager, bumps = _version_manager(4)
    monkeypatch.setattr(migrator, "brain_version_manager", manager)
    monkeypatch.setattr(migrator, "CURRENT_SCHEMA_VERSION", 3)
    monkeypatch.setattr(
        migrator, "_MIGRATIONS",
        [{"version": 2, "name": "v2", "fn": lambda: None},
         {"version": 3, "name": "v3", "fn": lambda: None}],
    )

    with pytest.raises(RuntimeError, match="newer than this OCBrain build"):
        migrator.run_migrations()
    assert bumps == []


@pytest.mark.parametrize("versions", [[2, 2], [3], [2, 4]])
def test_migrator_rejects_duplicate_or_missing_schema_steps(monkeypatch, versions):
    manager, bumps = _version_manager(1)
    monkeypatch.setattr(migrator, "brain_version_manager", manager)
    monkeypatch.setattr(migrator, "CURRENT_SCHEMA_VERSION", 3)
    monkeypatch.setattr(
        migrator,
        "_MIGRATIONS",
        [{"version": version, "name": str(version), "fn": lambda: None}
         for version in versions],
    )

    with pytest.raises(RuntimeError, match="must contain each version exactly once"):
        migrator.run_migrations()
    assert bumps == []


def test_v2_context_database_failure_is_not_swallowed(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "context.sqlite").write_text("not a sqlite database", encoding="utf-8")
    monkeypatch.setattr(migrator, "DATA", data_dir)
    monkeypatch.setattr(migrator, "MODULES", tmp_path / "modules")
    monkeypatch.setattr(migrator, "IS_SOURCE_CHECKOUT", False)

    with pytest.raises(sqlite3.DatabaseError):
        migrator._migrate_v2()
