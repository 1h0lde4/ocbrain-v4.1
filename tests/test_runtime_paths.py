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
