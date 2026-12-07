"""Regression tests for writable paths in Python and frozen distributions."""

from pathlib import Path

from core.runtime.state import default_state_db_path


def test_source_checkout_keeps_existing_state_database_location():
    assert default_state_db_path(frozen=False) == Path(".data/runtime_state.sqlite")


def test_frozen_linux_state_database_uses_xdg_data_home():
    path = default_state_db_path(
        frozen=True,
        platform="linux",
        env={"XDG_DATA_HOME": "/var/tmp/user-data"},
        home="/home/alice",
    )
    assert path == Path("/var/tmp/user-data/ocbrain/runtime_state.sqlite")


def test_frozen_windows_state_database_uses_local_app_data():
    path = default_state_db_path(
        frozen=True,
        platform="win32",
        env={"LOCALAPPDATA": r"C:\Users\alice\AppData\Local"},
        home=r"C:\Users\alice",
    )
    assert str(path) == r"C:\Users\alice\AppData\Local\OCBrain\runtime_state.sqlite"


def test_frozen_macos_state_database_uses_application_support():
    path = default_state_db_path(
        frozen=True,
        platform="darwin",
        env={},
        home="/Users/alice",
    )
    assert path == Path(
        "/Users/alice/Library/Application Support/OCBrain/runtime_state.sqlite"
    )


def test_explicit_data_dir_overrides_frozen_default():
    path = default_state_db_path(
        frozen=True,
        platform="linux",
        env={"OCBRAIN_DATA_DIR": "/srv/ocbrain-data"},
        home="/home/alice",
    )
    assert path == Path("/srv/ocbrain-data/runtime_state.sqlite")


def test_packaging_entry_points_are_synchronous():
    import tomllib

    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    scripts = pyproject["project"]["scripts"]
    assert scripts["ocbrain"] == "interface.cli:cli"
    assert scripts["ocbrain-start"] == "main:service_main"


def test_default_config_is_shipped_as_a_python_package():
    pyproject = __import__("tomllib").loads(
        Path("pyproject.toml").read_text(encoding="utf-8")
    )
    assert "config*" in pyproject["tool"]["setuptools"]["packages"]["find"]["include"]
    assert Path("config/__init__.py").is_file()
    for filename in ("settings.toml", "sources.toml", "models.toml"):
        assert (Path("config") / filename).is_file()


def test_installed_config_is_seeded_once_and_user_changes_are_preserved(monkeypatch, tmp_path):
    import core.config as config_module

    user_config = tmp_path / "xdg-config" / "ocbrain"
    monkeypatch.setenv("OCBRAIN_CONFIG_DIR", str(user_config))

    resolved = config_module._resolve_config_dir()
    assert resolved == user_config
    settings = resolved / "settings.toml"
    assert settings.is_file()

    settings.write_text("# user-owned configuration\\n", encoding="utf-8")
    assert config_module._resolve_config_dir() == user_config
    assert settings.read_text(encoding="utf-8") == "# user-owned configuration\\n"
