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

def test_installed_data_directory_uses_xdg_and_honors_override():
    from core.paths import resolve_data_dir

    assert resolve_data_dir(
        installed=True,
        platform="linux",
        env={"XDG_DATA_HOME": "/var/tmp/xdg-data"},
        home="/home/alice",
    ) == Path("/var/tmp/xdg-data/ocbrain")
    assert resolve_data_dir(
        installed=True,
        platform="linux",
        env={"OCBRAIN_DATA_DIR": "/srv/ocbrain"},
        home="/home/alice",
    ) == Path("/srv/ocbrain")


def test_installed_runtime_directory_shares_persistent_data_root():
    from core.paths import resolve_runtime_dir

    assert resolve_runtime_dir(
        installed=True,
        platform="linux",
        env={"XDG_DATA_HOME": "/var/tmp/xdg-data"},
        home="/home/alice",
    ) == Path("/var/tmp/xdg-data/ocbrain")
    assert resolve_runtime_dir(
        installed=True,
        platform="linux",
        env={"OCBRAIN_RUNTIME_DIR": "/srv/ocbrain-runtime"},
        home="/home/alice",
    ) == Path("/srv/ocbrain-runtime")


def test_source_checkout_keeps_module_code_and_data_together():
    from core.paths import MODULE_DATA_DIR, MODULES_DIR

    assert MODULE_DATA_DIR == MODULES_DIR


def test_state_database_honors_explicit_runtime_directory():
    path = default_state_db_path(
        frozen=True,
        platform="linux",
        env={"OCBRAIN_RUNTIME_DIR": "/srv/ocbrain-runtime"},
        home="/home/alice",
    )
    assert path == Path("/srv/ocbrain-runtime/runtime_state.sqlite")


def test_pyinstaller_bundles_dynamic_module_sources_and_version(monkeypatch):
    import os
    from install import build as build_module

    captured = {}
    monkeypatch.setattr(build_module.shutil, "rmtree", lambda *args, **kwargs: None)
    monkeypatch.setattr(build_module.shutil, "copytree", lambda *args, **kwargs: None)

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs

    monkeypatch.setattr(build_module.subprocess, "run", fake_run)
    build_module._run_pyinstaller(
        build_module.ROOT / "main.py",
        "ocbrain-start",
        include_web=True,
    )

    command = captured["command"]
    assert "--collect-submodules" in command
    assert command[command.index("--collect-submodules") + 1] == "modules"
    assert f"{build_module.DIST / '_runtime_modules'}{os.pathsep}modules" in command
    assert f"{build_module.ROOT / 'version.txt'}{os.pathsep}." in command
    assert f"{build_module.ROOT / 'config'}{os.pathsep}config" in command
    assert f"{build_module.ROOT / 'interface' / 'web'}{os.pathsep}interface/web" in command

def test_source_runtime_directory_retains_existing_relative_location():
    from core.paths import resolve_runtime_dir

    assert resolve_runtime_dir(installed=False) == Path(".data")

def test_debian_user_service_respects_xdg_data_directory():
    from install.build import debian_user_service_unit

    unit = debian_user_service_unit()
    assert "ExecStart=/usr/bin/ocbrain-start" in unit
    assert "WorkingDirectory=%h" in unit
    assert "OCBRAIN_DATA_DIR=" not in unit


def test_release_workflow_uses_android_artifact_subdirectory():
    workflow = Path(".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "release-dist/dist/android/ocbrain-android-termux.tar.gz" in workflow
    assert "release-dist/android/ocbrain-android-termux.tar.gz" not in workflow
    assert "release-dist/ocbrain-android-termux.tar.gz" not in workflow
    assert "Validate release asset sizes" in workflow
    assert "max_asset_bytes=2147483647" in workflow


def test_apt_publisher_requires_signing_fingerprint_pin():
    workflow = Path(".github/workflows/apt-publish.yml").read_text(encoding="utf-8")
    assert 'if [[ -z "$APT_GPG_FINGERPRINT" ]]' in workflow
    assert 'if [[ "$FINGERPRINT" != "$expected" ]]' in workflow
    assert 'APT_GPG_PRIVATE_KEY is not configured' in workflow


def test_apt_publisher_only_hosts_selected_release_and_guards_pages_size():
    workflow = Path(".github/workflows/apt-publish.yml").read_text(encoding="utf-8")
    assert "Download the selected Debian package release" in workflow
    assert 'gh release download "$RELEASE_TAG"' in workflow
    assert "gh release list --repo \"$GITHUB_REPOSITORY\" --limit 1000" not in workflow
    assert "max_package_size=900000000" in workflow
    assert "GitHub Pages" in workflow


def test_installed_module_factory_separates_source_from_writable_weights(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from core import module_factory

    bundled_modules = tmp_path / "bundle" / "modules"
    custom_modules = tmp_path / "user-data" / "custom_modules"
    module_data = tmp_path / "user-data" / "modules"
    template = bundled_modules / "_template"
    template.mkdir(parents=True)
    (template / "module.py").write_text(
        "NAME = {{NAME}}\nDESCRIPTION = {{DESC}}\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(module_factory, "MODULES_DIR", bundled_modules)
    monkeypatch.setattr(module_factory, "MODULE_CODE_DIRS", (bundled_modules, custom_modules))
    monkeypatch.setattr(module_factory, "USER_MODULES_DIR", custom_modules)
    monkeypatch.setattr(module_factory, "MODULE_DATA_DIR", module_data)
    monkeypatch.setattr(module_factory, "TEMPLATE_DIR", template)
    monkeypatch.setattr(
        module_factory,
        "config",
        SimpleNamespace(get=lambda key, default=None: True, register_module=lambda *args: None),
    )

    created = module_factory.create(
        name="finance_helper",
        desc="Persistent test module",
        model="local-test",
        keywords=[],
        sources=[],
    )

    assert created == custom_modules / "finance_helper"
    assert (created / "module.py").is_file()
    assert not (created / "weights").exists()
    for subdir in ("active", "previous", "pending"):
        assert (module_data / "finance_helper" / "weights" / subdir).is_dir()

def test_installed_custom_module_code_uses_writable_data_directory():
    from core.paths import resolve_data_dir

    data_dir = resolve_data_dir(
        installed=True,
        platform="linux",
        env={"XDG_DATA_HOME": "/var/tmp/ocbrain-data"},
        home="/home/alice",
    )
    assert data_dir / "custom_modules" == Path(
        "/var/tmp/ocbrain-data/ocbrain/custom_modules"
    )


def test_installed_api_token_follows_explicit_data_directory(monkeypatch, tmp_path):
    from interface.auth import default_token_path

    monkeypatch.setenv("OCBRAIN_DATA_DIR", str(tmp_path / "ocbrain-state"))
    assert default_token_path(
        frozen=True,
        platform="linux",
        env={"OCBRAIN_DATA_DIR": str(tmp_path / "ocbrain-state")},
        home="/home/alice",
    ) == tmp_path / "ocbrain-state" / "api_token"

def test_installed_python_token_follows_explicit_data_directory(tmp_path):
    from interface.auth import default_token_path

    assert default_token_path(
        frozen=False,
        platform="linux",
        env={"OCBRAIN_DATA_DIR": str(tmp_path / "ocbrain-state")},
        home="/home/alice",
    ) == tmp_path / "ocbrain-state" / "api_token"



def test_debian_package_supports_libssl3_and_t64_runtime_names(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from install import build as build_module

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "ocbrain").write_bytes(b"cli")
    (dist / "ocbrain-start").write_bytes(b"service")

    monkeypatch.setattr(build_module, "DIST", dist)
    monkeypatch.setattr(build_module.sys, "platform", "linux")
    monkeypatch.setattr(
        build_module.os,
        "uname",
        lambda: SimpleNamespace(machine="x86_64"),
    )
    monkeypatch.setattr(build_module.shutil, "which", lambda name: "/usr/bin/dpkg-deb")
    monkeypatch.setattr(build_module.subprocess, "run", lambda *args, **kwargs: None)

    package = build_module.build_deb()
    control = (package.parent / "DEBIAN" / "control").read_text(encoding="utf-8")

    assert "libssl3 | libssl3t64" in control


def test_debian_package_supports_the_openssl_t64_transition():
    builder = Path("install/build.py").read_text(encoding="utf-8")
    assert "libssl3 | libssl3t64" in builder

def test_frozen_windows_entrypoint_handles_multiprocessing_before_runtime_imports():
    source = Path("main.py").read_text(encoding="utf-8")
    assert "multiprocessing.freeze_support()" in source
    assert source.index("multiprocessing.freeze_support()") < source.index("import uvicorn")
    assert '"--check-install"' in source
    assert "install.windows_diagnostics" in source


def test_windows_tray_quit_uses_python_signal_handler_for_cleanup():
    source = Path("interface/tray.py").read_text(encoding="utf-8")
    assert "signal.raise_signal(signal.SIGTERM)" in source
    assert "os.kill(os.getpid(), signal.SIGTERM)" in source


def test_frozen_windows_diagnostics_checks_real_packaged_modules_and_api():
    source = Path("install/windows_diagnostics.py").read_text(encoding="utf-8")
    for required in (
        "sys.frozen",
        "config/settings.toml",
        "version.txt",
        "sqlite3.connect",
        "interface.api",
        "modules.",
        "Dynamically discovered expert modules",
    ):
        assert required in source


def test_readme_documents_non_circular_apt_signing_key_bootstrap():
    readme = Path("README.md").read_text(encoding="utf-8")
    assert "gh secret set APT_GPG_PRIVATE_KEY" in readme
    assert "gh variable set APT_GPG_FINGERPRINT" in readme
    assert 'export OCBRAIN_APT_KEY_FINGERPRINT="$FINGERPRINT"' in readme


def test_windows_sqlite_diagnostic_closes_connection_before_removing_probe_files(
    monkeypatch, tmp_path
):
    from install import windows_diagnostics

    class FakeConnection:
        closed = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def execute(self, statement):
            return self

        def fetchone(self):
            return (1,)

        def close(self):
            self.closed = True

    connection = FakeConnection()
    monkeypatch.setattr(
        windows_diagnostics.sqlite3,
        "connect",
        lambda path: connection,
    )

    original_unlink = Path.unlink

    def unlink_only_after_close(path, *args, **kwargs):
        assert connection.closed, "SQLite handle must close before database cleanup"
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink_only_after_close)

    windows_diagnostics._check_sqlite_roundtrip(tmp_path)

    assert connection.closed
    assert not list(tmp_path.glob(".ocbrain-sqlite-check-*"))
