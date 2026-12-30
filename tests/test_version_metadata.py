"""Runtime version resolution for source, frozen, and wheel installations."""

from core import brain_version
from interface import updater


def test_brain_version_manager_uses_distribution_metadata_without_version_file(tmp_path, monkeypatch):
    missing = tmp_path / "version.txt"
    monkeypatch.setattr(brain_version, "APP_VERSION_PATH", missing)
    monkeypatch.setattr(
        brain_version, "distribution_version", lambda name: "1.0.0"
    )
    manager = object.__new__(brain_version.BrainVersionManager)

    assert manager.app_version == "1.0.0"


def test_updater_uses_distribution_metadata_without_version_file(tmp_path, monkeypatch):
    missing = tmp_path / "version.txt"
    monkeypatch.setattr(updater, "VERSION_FILE", missing)
    monkeypatch.setattr(
        updater, "distribution_version", lambda name: "1.0.0"
    )

    assert updater.current_version() == "1.0.0"


def test_source_version_file_takes_precedence_over_distribution_metadata(tmp_path, monkeypatch):
    version_file = tmp_path / "version.txt"
    version_file.write_text("1.0.0", encoding="utf-8")
    monkeypatch.setattr(updater, "VERSION_FILE", version_file)

    def unexpected_metadata_lookup(name):
        raise AssertionError("distribution metadata should not override the source version file")

    monkeypatch.setattr(updater, "distribution_version", unexpected_metadata_lookup)

    assert updater.current_version() == "1.0.0"

def test_brain_state_defaults_to_the_current_app_version(tmp_path, monkeypatch):
    version_file = tmp_path / "version.txt"
    version_file.write_text("1.0.0", encoding="utf-8")
    monkeypatch.setattr(brain_version, "APP_VERSION_PATH", version_file)

    state = brain_version.BrainState()

    assert state.app_version == "1.0.0"
