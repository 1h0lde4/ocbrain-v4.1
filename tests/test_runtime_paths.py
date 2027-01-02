import json
import sys
from pathlib import Path
from types import SimpleNamespace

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

def test_module_source_sync_updates_managed_files_backs_up_edits_and_removes_stale_managed_files(
    tmp_path, monkeypatch
):
    source = tmp_path / "resources" / "modules"
    coding = source / "coding"
    coding.mkdir(parents=True)
    (coding / "module.py").write_text("VERSION = 1\n", encoding="utf-8")
    (coding / "helper.py").write_text("HELPER = 1\n", encoding="utf-8")
    (coding / "removed.py").write_text("REMOVED = 1\n", encoding="utf-8")
    (coding / "modified_stale.py").write_text("STALE = 1\n", encoding="utf-8")

    target = tmp_path / "user-data" / "modules"
    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "SOURCE_MODULES_DIR", source)
    monkeypatch.setattr(paths, "MODULES_DIR", target)

    paths._sync_module_sources()

    target_coding = target / "coding"
    assert (target_coding / "module.py").read_text(encoding="utf-8") == "VERSION = 1\n"
    assert (target_coding / "removed.py").is_file()
    assert (target_coding / "modified_stale.py").is_file()

    # Simulate local edits to managed files and a user-owned extra file.
    (target_coding / "module.py").write_text("LOCAL_EDIT = True\n", encoding="utf-8")
    (target_coding / "modified_stale.py").write_text(
        "USER_EDIT_OF_REMOVED_FILE = True\n", encoding="utf-8"
    )
    (target_coding / "custom.py").write_text("USER_EXTRA = True\n", encoding="utf-8")

    (coding / "module.py").write_text("VERSION = 2\n", encoding="utf-8")
    (coding / "helper.py").write_text("HELPER = 2\n", encoding="utf-8")
    (coding / "removed.py").unlink()
    (coding / "modified_stale.py").unlink()

    paths._sync_module_sources()

    assert (target_coding / "module.py").read_text(encoding="utf-8") == "VERSION = 2\n"
    assert (target_coding / "helper.py").read_text(encoding="utf-8") == "HELPER = 2\n"
    assert not (target_coding / "removed.py").exists()
    # A stale file changed locally is preserved instead of being deleted.
    assert (target_coding / "modified_stale.py").read_text(encoding="utf-8") == (
        "USER_EDIT_OF_REMOVED_FILE = True\n"
    )
    # User-owned files inside a managed module directory are never touched.
    assert (target_coding / "custom.py").read_text(encoding="utf-8") == "USER_EXTRA = True\n"
    backups = list((target / ".ocbrain-sync-conflicts").rglob("*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "LOCAL_EDIT = True\n"

    # A second sync with no upstream changes is idempotent and creates no new backups.
    paths._sync_module_sources()
    assert list((target / ".ocbrain-sync-conflicts").rglob("*.bak")) == backups


def test_module_source_sync_backs_up_an_unmanaged_target_before_replacing(tmp_path, monkeypatch):
    source = tmp_path / "resources" / "modules"
    (source / "coding").mkdir(parents=True)
    (source / "coding" / "module.py").write_text("PACKAGED = True\n", encoding="utf-8")
    target = tmp_path / "user-data" / "modules"
    (target / "coding").mkdir(parents=True)
    (target / "coding" / "module.py").write_text(
        "PREEXISTING_USER_CODE = True\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "SOURCE_MODULES_DIR", source)
    monkeypatch.setattr(paths, "MODULES_DIR", target)

    paths._sync_module_sources()

    assert (target / "coding" / "module.py").read_text(encoding="utf-8") == "PACKAGED = True\n"
    backups = list((target / ".ocbrain-sync-conflicts").rglob("*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "PREEXISTING_USER_CODE = True\n"


def test_module_source_sync_quarantines_removed_modules_without_touching_user_modules(
    tmp_path, monkeypatch
):
    source = tmp_path / "resources" / "modules"
    (source / "classic").mkdir(parents=True)
    (source / "classic" / "module.py").write_text("CLASSIC = 1\n", encoding="utf-8")
    target = tmp_path / "user-data" / "modules"
    (target / "user_module").mkdir(parents=True)
    (target / "user_module" / "module.py").write_text(
        "USER_MODULE = True\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "SOURCE_MODULES_DIR", source)
    monkeypatch.setattr(paths, "MODULES_DIR", target)

    paths._sync_module_sources()

    classic = target / "classic"
    (classic / "weights" / "active").mkdir(parents=True)
    (classic / "weights" / "active" / "adapter.bin").write_bytes(b"trained-weights")
    (classic / "knowledge.db").mkdir()
    (classic / "knowledge.db" / "chroma.sqlite3").write_bytes(b"knowledge")
    (classic / "custom_notes.txt").write_text("keep custom data\n", encoding="utf-8")

    (source / "classic" / "module.py").unlink()
    (source / "classic").rmdir()

    paths._sync_module_sources()

    assert not classic.exists()
    quarantined = target / ".ocbrain-quarantine" / "classic"
    assert (quarantined / "module.py").read_text(encoding="utf-8") == "CLASSIC = 1\n"
    assert (quarantined / "weights" / "active" / "adapter.bin").read_bytes() == b"trained-weights"
    assert (quarantined / "knowledge.db" / "chroma.sqlite3").read_bytes() == b"knowledge"
    assert (quarantined / "custom_notes.txt").read_text(encoding="utf-8") == "keep custom data\n"
    # A module that was never packaged is left completely alone.
    assert (target / "user_module" / "module.py").read_text(encoding="utf-8") == (
        "USER_MODULE = True\n"
    )
    assert not (target / ".ocbrain-quarantine" / "user_module").exists()
    manifest = json.loads(
        (target / ".ocbrain-managed-sources.json").read_text(encoding="utf-8")
    )
    assert manifest["files"] == {}

    # Repeated startup does not create duplicate quarantine directories.
    paths._sync_module_sources()
    assert sorted(path.name for path in (target / ".ocbrain-quarantine").iterdir()) == [
        "classic"
    ]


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


def test_source_checkout_migrates_legacy_data_memory_into_state_root(tmp_path, monkeypatch):
    project = tmp_path / "checkout"
    legacy_memory = project / "data" / "memory"
    legacy_memory.mkdir(parents=True)
    legacy_vault = legacy_memory / "vault.json"
    legacy_vault.write_text(
        '[{"id":"source-checkout-legacy","fact":"preserve this memory"}]',
        encoding="utf-8",
    )
    legacy_token = project / "data" / "api_token"
    legacy_token.write_text("source-checkout-token-value-0123456789abcdef", encoding="utf-8")

    state_root = tmp_path / "persistent-state"
    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", True)
    monkeypatch.setattr(paths, "PROJECT_ROOT", project)
    monkeypatch.setattr(paths, "RUNTIME_ROOT", project)
    monkeypatch.setattr(paths, "LEGACY_WHEEL_ROOT", None)
    monkeypatch.setattr(paths, "DATA_DIR", project / "data")
    monkeypatch.setattr(paths, "CONFIG_DIR", project / "config")
    monkeypatch.setattr(paths, "MODULES_DIR", project / "modules")
    monkeypatch.setattr(paths, "STATE_DIR", state_root)
    monkeypatch.setattr(paths, "MEMORY_DIR", state_root / "memory")

    paths.prepare_runtime_layout()

    migrated_vault = state_root / "memory" / "vault.json"
    assert json.loads(migrated_vault.read_text(encoding="utf-8"))[0]["id"] == "source-checkout-legacy"
    assert legacy_vault.read_text(encoding="utf-8") == (
        '[{"id":"source-checkout-legacy","fact":"preserve this memory"}]'
    )
    assert legacy_token.read_text(encoding="utf-8") == "source-checkout-token-value-0123456789abcdef"

    receipt = state_root / ".ocbrain-migrations" / "legacy-wheel-state-v1.json"
    manifest = json.loads(receipt.read_text(encoding="utf-8"))
    assert manifest["legacy_root"] is None
    assert manifest["source_retained"] is True
    memory_mapping = next(
        item for item in manifest["mappings"]
        if Path(item["source"]).as_posix().endswith("data/memory")
    )
    assert memory_mapping["copied"] == 1


def test_frozen_legacy_wheel_root_accepts_the_pre_pr_wheel_layout(monkeypatch, tmp_path):
    package = tmp_path / 'venv' / 'lib' / 'site-packages'
    state_marker = package / 'core' / 'runtime' / 'state.py'
    orchestrator_marker = package / 'core' / 'orchestrator.py'
    state_marker.parent.mkdir(parents=True)
    state_marker.write_text("# present in the pre-PR package layout\\n", encoding="utf-8")
    orchestrator_marker.write_text("# present in the pre-PR package layout\\n", encoding="utf-8")
    # This path was added by the current PR and must not be required in the old wheel.
    assert not (package / 'core' / 'runtime' / 'paths.py').exists()

    monkeypatch.setattr(paths, 'IS_FROZEN', True)
    monkeypatch.setenv('OCBRAIN_LEGACY_ROOT', str(package))

    assert paths._legacy_wheel_root() == package.resolve()


def test_frozen_legacy_wheel_root_rejects_a_partial_package_layout(monkeypatch, tmp_path):
    package = tmp_path / 'partial-wheel'
    marker = package / 'core' / 'runtime' / 'state.py'
    marker.parent.mkdir(parents=True)
    marker.write_text("# only one package marker\\n", encoding="utf-8")
    monkeypatch.setattr(paths, 'IS_FROZEN', True)
    monkeypatch.setenv('OCBRAIN_LEGACY_ROOT', str(package))

    with pytest.raises(ValueError, match='core/runtime/state.py and core/orchestrator.py'):
        paths._legacy_wheel_root()


def test_frozen_legacy_wheel_root_rejects_relative_and_unmarked_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, 'IS_FROZEN', True)
    monkeypatch.setenv('OCBRAIN_LEGACY_ROOT', 'relative/site-packages/ocbrain')
    with pytest.raises(ValueError, match='must be an absolute path'):
        paths._legacy_wheel_root()
    unmarked_root = tmp_path / 'not-ocbrain'
    unmarked_root.mkdir()
    monkeypatch.setenv('OCBRAIN_LEGACY_ROOT', str(unmarked_root))
    with pytest.raises(ValueError, match='must point to an OCBrain wheel package root'):
        paths._legacy_wheel_root()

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


def test_learning_pipeline_data_constants_use_persistent_data_root():
    from learning import cleaner, distiller, evaluator, finetuner, gap_detector, trainer

    assert trainer.DATA_RAW == paths.DATA_DIR / "raw"
    assert trainer.DATA_CHUNKS == paths.DATA_DIR / "chunks"
    assert cleaner.DATA_RAW == paths.DATA_DIR / "raw"
    assert cleaner.DATA_CHUNKS == paths.DATA_DIR / "chunks"
    assert distiller.DATA_RAW == paths.DATA_DIR / "raw"
    assert gap_detector.DATA_RAW == paths.DATA_DIR / "raw"
    assert gap_detector.DATA_GAPS == paths.DATA_DIR / "gaps"
    assert evaluator.EVAL_DIR == paths.DATA_DIR / "evals"
    assert finetuner.MODULES_DIR == paths.MODULES_DIR

    pytest.importorskip("trafilatura")
    from learning import crawler

    assert crawler.DATA_RAW == paths.DATA_DIR / "raw"


def test_base_module_training_pairs_use_persistent_data_root(tmp_path, monkeypatch):
    pytest.importorskip("chromadb")
    from core import privacy as privacy_module
    from modules import base

    monkeypatch.setattr(base, "DATA_DIR", tmp_path)
    monkeypatch.setattr(privacy_module.privacy, "can_save_training", lambda: True)

    base.BaseModule.save_training_pair(SimpleNamespace(name="coding"), "question", "answer")

    files = list((tmp_path / "raw" / "coding").glob("*.json"))
    assert len(files) == 1
    pair = json.loads(files[0].read_text(encoding="utf-8"))
    assert pair["query"] == "question"
    assert pair["answer"] == "answer"


def test_privacy_wipes_data_from_shared_runtime_data_root(tmp_path, monkeypatch):
    from core import privacy as privacy_module

    monkeypatch.setattr(privacy_module, "DATA_DIR", tmp_path)
    raw = tmp_path / "raw" / "coding"
    chunks = tmp_path / "chunks" / "coding"
    raw.mkdir(parents=True)
    chunks.mkdir(parents=True)
    (raw / "pair.json").write_text("{}", encoding="utf-8")
    (chunks / "chunk.json").write_text("{}", encoding="utf-8")

    privacy_module.PrivacyGuard().wipe_module_data("coding")

    assert not raw.exists()
    assert not chunks.exists()


def test_migrator_uses_runtime_paths_and_skips_package_tree_in_packaged_install(
    tmp_path, monkeypatch
):
    from core import migrator

    data_dir = tmp_path / "data"
    modules_dir = tmp_path / "modules"
    (modules_dir / "coding").mkdir(parents=True)
    site_packages = tmp_path / "site-packages"
    monkeypatch.setattr(migrator, "DATA", data_dir)
    monkeypatch.setattr(migrator, "MODULES", modules_dir)
    monkeypatch.setattr(migrator, "ROOT", site_packages)
    monkeypatch.setattr(migrator, "IS_SOURCE_CHECKOUT", False)

    migrator._migrate_v2()

    assert (data_dir / "evals").is_dir()
    assert (modules_dir / "coding" / "weights" / "active").is_dir()
    assert not site_packages.exists()


def test_wheel_install_token_path_uses_per_user_directory(monkeypatch, tmp_path):
    from interface import auth

    monkeypatch.setattr(auth, "IS_SOURCE_CHECKOUT", False)
    platform = sys.platform
    if platform.startswith("win"):
        env = {"LOCALAPPDATA": str(tmp_path)}
        expected = tmp_path / "OCBrain" / "api_token"
    elif platform == "darwin":
        env = {}
        expected = (
            tmp_path / "Library" / "Application Support" / "OCBrain" / "api_token"
        )
    else:
        env = {"XDG_DATA_HOME": str(tmp_path)}
        expected = tmp_path / "ocbrain" / "api_token"

    path = auth.default_token_path(
        frozen=False,
        platform=platform,
        env=env,
        home=str(tmp_path),
    )
    assert path == expected


def test_absolute_env_returns_none_when_unset(monkeypatch):
    monkeypatch.delenv("OCBRAIN_TEST_VAR", raising=False)
    assert paths._absolute_env("OCBRAIN_TEST_VAR") is None


def test_absolute_env_returns_absolute_path(monkeypatch, tmp_path):
    monkeypatch.setenv("OCBRAIN_TEST_VAR", str(tmp_path))
    assert paths._absolute_env("OCBRAIN_TEST_VAR") == tmp_path.resolve()


def test_absolute_env_rejects_relative_path(monkeypatch):
    monkeypatch.setenv("OCBRAIN_TEST_VAR", ".relative/path")
    with pytest.raises(ValueError, match="must be an absolute path"):
        paths._absolute_env("OCBRAIN_TEST_VAR")


def test_user_data_root_rejects_relative_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", ".relative")
    with pytest.raises(ValueError, match="LOCALAPPDATA must be an absolute path"):
        paths._user_data_root(platform="win32")


def test_user_data_root_rejects_relative_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", "relative/path")
    with pytest.raises(ValueError, match="XDG_DATA_HOME must be an absolute path"):
        paths._user_data_root(platform="linux")


def test_user_data_root_uses_absolute_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local-app-data"))
    expected = (tmp_path / "local-app-data") / "OCBrain"
    assert paths._user_data_root(platform="win32") == expected


def test_user_data_root_uses_absolute_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    expected = (tmp_path / "xdg-data") / "ocbrain"
    assert paths._user_data_root(platform="linux") == expected


def test_frozen_runtime_runs_marker_bounded_import_without_guessing_wheel_root(tmp_path, monkeypatch):
    events = []
    runtime_root = tmp_path / 'user-data'
    monkeypatch.setattr(paths, 'IS_SOURCE_CHECKOUT', False)
    monkeypatch.setattr(paths, 'IS_FROZEN', True)
    monkeypatch.setattr(paths, 'LEGACY_WHEEL_ROOT', None)
    monkeypatch.setattr(paths, 'RUNTIME_ROOT', runtime_root)
    monkeypatch.setattr(paths, 'CONFIG_DIR', runtime_root / 'config')
    monkeypatch.setattr(paths, 'MODULES_DIR', runtime_root / 'modules')
    monkeypatch.setattr(paths, 'DATA_DIR', runtime_root / 'data')
    monkeypatch.setattr(paths, 'STATE_DIR', runtime_root / '.data')
    monkeypatch.setattr(paths, 'MEMORY_DIR', runtime_root / '.data' / 'memory')

    def migrate(**kwargs):
        events.append('legacy-import')
        assert kwargs['legacy_root'] is None
        assert kwargs['enabled'] is True

    monkeypatch.setattr(paths, 'migrate_legacy_install_state', migrate)
    monkeypatch.setattr(paths, '_copy_default_config', lambda: events.append('config'))
    monkeypatch.setattr(paths, '_sync_module_sources', lambda: events.append('modules'))

    paths.prepare_runtime_layout()

    assert events == ['legacy-import', 'config', 'modules']
    assert (runtime_root / 'data').is_dir()

def test_prepare_runtime_layout_migrates_before_defaults_and_module_sync(tmp_path, monkeypatch):
    events = []
    runtime_root = tmp_path / "user-data"
    legacy_root = tmp_path / "site-packages"
    data_dir = runtime_root / "data"

    monkeypatch.setattr(paths, "IS_SOURCE_CHECKOUT", False)
    monkeypatch.setattr(paths, "IS_FROZEN", False)
    monkeypatch.setattr(paths, "PROJECT_ROOT", legacy_root)
    monkeypatch.setattr(paths, "LEGACY_WHEEL_ROOT", legacy_root)
    monkeypatch.setattr(paths, "RUNTIME_ROOT", runtime_root)
    monkeypatch.setattr(paths, "CONFIG_DIR", runtime_root / "config")
    monkeypatch.setattr(paths, "MODULES_DIR", runtime_root / "modules")
    monkeypatch.setattr(paths, "DATA_DIR", data_dir)
    monkeypatch.setattr(paths, "STATE_DIR", runtime_root / ".data")
    monkeypatch.setattr(paths, "MEMORY_DIR", runtime_root / ".data" / "memory")

    def migrate(**kwargs):
        events.append("legacy-import")
        assert kwargs["legacy_root"] == legacy_root
        assert kwargs["runtime_root"] == runtime_root
        assert kwargs["enabled"] is True
        assert kwargs["token_file"] == runtime_root / "api_token"
        assert runtime_root.is_dir()
        assert not data_dir.exists()

    monkeypatch.setattr(paths, "migrate_legacy_install_state", migrate)
    monkeypatch.setattr(paths, "_copy_default_config", lambda: events.append("config"))
    monkeypatch.setattr(paths, "_sync_module_sources", lambda: events.append("modules"))

    paths.prepare_runtime_layout()

    assert events == ["legacy-import", "config", "modules"]
    assert data_dir.is_dir()


@pytest.mark.parametrize("launched_from_checkout", [True, False])
def test_state_left_in_the_launch_directory_is_reported(
    tmp_path, monkeypatch, caplog, launched_from_checkout
):
    checkout = tmp_path / "checkout"
    elsewhere = checkout if launched_from_checkout else tmp_path / "elsewhere"
    (elsewhere / ".data").mkdir(parents=True)
    (elsewhere / ".data" / "runtime_state.sqlite").write_bytes(b"state")
    monkeypatch.delenv("OCBRAIN_STATE_DIR", raising=False)
    monkeypatch.setattr(paths, "STATE_DIR", checkout / ".data")
    monkeypatch.chdir(elsewhere)

    paths._warn_about_state_left_in_launch_directory()

    assert ("OCBRAIN_STATE_DIR=" in caplog.text) is not launched_from_checkout


def test_brain_state_survives_an_interrupted_save(tmp_path, monkeypatch):
    from core import brain_version

    target = tmp_path / "brain_state.json"
    monkeypatch.setattr(brain_version, "BRAIN_STATE_PATH", target)
    manager = brain_version.BrainVersionManager()
    manager._save()
    original = target.read_bytes()

    def interrupted(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(brain_version.os, "replace", interrupted)
    with pytest.raises(OSError, match="disk full"):
        manager._save()

    assert target.read_bytes() == original
    assert list(tmp_path.iterdir()) == [target]
