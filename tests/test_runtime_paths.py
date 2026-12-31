from pathlib import Path

import pytest

from core.runtime import paths


def test_wheel_layout_copies_packaged_config_without_overwriting_user_changes(tmp_path, monkeypatch):
    defaults = tmp_path / "defaults"
    defaults.mkdir()
    (defaults / "settings.toml").write_text("[global]\nweb_ui_port = 7437\n", encoding="utf-8")
    (defaults / "user_prefs.yaml").write_text("user:\n  language: en\n", encoding="utf-8")

    target = tmp_path / "user-data" / "config"
    target.mkdir(parents=True)
    custom = target / "settings.toml"
    custom.write_text("[global]\nweb_ui_port = 9999\n", encoding="utf-8")

    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "DEFAULT_CONFIG_DIR", defaults)
    monkeypatch.setattr(paths, "CONFIG_DIR", target)

    paths._copy_default_config()

    assert custom.read_text(encoding="utf-8") == "[global]\nweb_ui_port = 9999\n"
    assert (target / "user_prefs.yaml").is_file()


def test_frozen_and_wheel_module_sources_are_seeded_into_persistent_storage(tmp_path, monkeypatch):
    source = tmp_path / "resources" / "modules"
    module = source / "coding"
    module.mkdir(parents=True)
    (module / "module.py").write_text("SOURCE_REVISION = 2\n", encoding="utf-8")
    (module / "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
    (module / "knowledge.db").mkdir()
    (module / "knowledge.db" / "must-not-be-copied").write_text("state", encoding="utf-8")

    target = tmp_path / "user-data" / "modules"
    existing_state = target / "coding" / "knowledge.db"
    existing_state.mkdir(parents=True)
    (existing_state / "persistent.sqlite").write_text("preserve", encoding="utf-8")

    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "SOURCE_MODULES_DIR", source)
    monkeypatch.setattr(paths, "MODULES_DIR", target)

    paths._sync_module_sources()

    assert (target / "coding" / "module.py").read_text(encoding="utf-8") == "SOURCE_REVISION = 2\n"
    assert (target / "coding" / "helper.py").is_file()
    assert (existing_state / "persistent.sqlite").read_text(encoding="utf-8") == "preserve"
    assert not (existing_state / "must-not-be-copied").exists()


def test_module_source_sync_refuses_to_overwrite_a_symlink(tmp_path, monkeypatch):
    source = tmp_path / "resources" / "modules"
    (source / "coding").mkdir(parents=True)
    (source / "coding" / "module.py").write_text("VALUE = 1\n", encoding="utf-8")

    target = tmp_path / "user-data" / "modules"
    (target / "coding").mkdir(parents=True)
    outside = tmp_path / "outside.py"
    outside.write_text("VALUE = 0\n", encoding="utf-8")
    (target / "coding" / "module.py").symlink_to(outside)

    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "SOURCE_MODULES_DIR", source)
    monkeypatch.setattr(paths, "MODULES_DIR", target)

    with pytest.raises(RuntimeError, match="symlink"):
        paths._sync_module_sources()

def test_packaged_config_defaults_track_source_config_with_version_alignment():
    root = paths.PROJECT_ROOT
    for name in ("models.toml", "settings.toml", "sources.toml", "user_prefs.yaml"):
        source = (root / "config" / name).read_text(encoding="utf-8")
        packaged = (root / "core" / "defaults" / "config" / name).read_text(encoding="utf-8")
        assert packaged == source

    source_yaml = (root / "config" / "settings.yaml").read_text(encoding="utf-8")
    packaged_yaml = (root / "core" / "defaults" / "config" / "settings.yaml").read_text(encoding="utf-8")
    assert source_yaml.replace('version: "0.1.0"', 'version: "1.0.0"') == packaged_yaml

def test_memory_vault_defaults_to_shared_persistent_memory_root(tmp_path, monkeypatch):
    from core.memory import mem_vault

    expected = tmp_path / ".data" / "memory"
    monkeypatch.setattr(mem_vault, "MEMORY_DIR", expected)

    vault = mem_vault.MemoryVault()

    assert Path(vault.storage_dir) == expected
    assert expected.is_dir()


def test_runtime_state_root_accepts_an_absolute_override(monkeypatch, tmp_path):
    override = tmp_path / "isolated-state"
    monkeypatch.setenv("OCBRAIN_STATE_DIR", str(override))

    resolved = paths._state_dir(tmp_path / "checkout")

    assert resolved == override.resolve()
    assert resolved != (tmp_path / "checkout" / ".data")


def test_runtime_state_root_rejects_a_relative_override(monkeypatch):
    monkeypatch.setenv("OCBRAIN_STATE_DIR", ".test-state")

    with pytest.raises(ValueError, match="must be an absolute path"):
        paths._state_dir(paths.PROJECT_ROOT)


def test_secondary_runtime_writers_use_the_shared_state_root(tmp_path, monkeypatch):
    from core.shadow import collector as collector_module
    from core.shadow import shadow_learner as learner_module
    from core.web_learning import quarantine as quarantine_module
    from core.workflow import instance_guard

    expected = tmp_path / ".data"
    monkeypatch.setattr(collector_module, "STATE_DIR", expected)
    monkeypatch.setattr(learner_module, "STATE_DIR", expected)
    monkeypatch.setattr(quarantine_module, "STATE_DIR", expected)
    monkeypatch.setattr(instance_guard, "DEFAULT_CLAIM_DB_PATH", str(expected / "events" / "workflow_claims.db"))

    collector = collector_module.ShadowCollector()
    learner = learner_module.ShadowLearner()
    quarantine = quarantine_module.KnowledgeQuarantine()
    claim_store = instance_guard.SqliteClaimStore()

    assert Path(collector.log_dir) == expected / "shadow"
    assert Path(learner.storage_path) == expected / "learning" / "shadow_dataset.jsonl"
    assert Path(quarantine.storage_path) == expected / "learning" / "quarantine.jsonl"
    assert Path(claim_store.db_path) == expected / "events" / "workflow_claims.db"
    assert (expected / "events" / "workflow_claims.db").is_file()


def test_unified_memory_factory_defaults_to_shared_memory_root(tmp_path, monkeypatch):
    from core.memory import unified_memory

    expected = tmp_path / ".data" / "memory"
    monkeypatch.setattr(unified_memory, "MEMORY_DIR", expected)
    monkeypatch.setattr(unified_memory, "_unified_memory", None)

    memory = unified_memory.get_unified_memory()

    assert Path(memory._storage.db_path) == expected / "unified.db"
    assert Path(memory._archive.db_path) == expected / "archive.db"
    assert (expected / "unified.db").is_file()
