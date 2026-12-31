"""Regression tests for the release packaging metadata generators."""

import ast
import hashlib
import json
import importlib.util
import os
import re
import subprocess
import shutil
import sys
import tomllib
from pathlib import Path

import pytest


BUILDER_PATH = Path(__file__).resolve().parents[1] / "install" / "build.py"
SPEC = importlib.util.spec_from_file_location("ocbrain_release_builder", BUILDER_PATH)
assert SPEC is not None and SPEC.loader is not None
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)

LIFECYCLE_PATH = BUILDER_PATH.parents[1] / "scripts" / "verify_linux_package_lifecycle.py"
LIFECYCLE_SPEC = importlib.util.spec_from_file_location("ocbrain_linux_package_lifecycle", LIFECYCLE_PATH)
assert LIFECYCLE_SPEC is not None and LIFECYCLE_SPEC.loader is not None
LINUX_LIFECYCLE = importlib.util.module_from_spec(LIFECYCLE_SPEC)
LIFECYCLE_SPEC.loader.exec_module(LINUX_LIFECYCLE)


@pytest.fixture
def build_tree(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    dist = root / "dist"
    root.mkdir()
    dist.mkdir()
    (root / "LICENSE").write_bytes(b"Apache License 2.0 test fixture\n")
    (root / "NOTICE").write_bytes(b"OCBrain notice test fixture\n")
    license_record = {
        "Name": "dependency-fixture",
        "Version": "1.2.3",
        "License": "MIT",
        "LicenseTexts": ["MIT verbatim license fixture text.\nSecond line."],
        "NoticeText": ["Third-party notice fixture."],
    }
    for platform in ("linux", "windows", "macos"):
        (dist / f"third-party-licenses-{platform}.json").write_text(
            json.dumps([license_record], indent=2), encoding="utf-8"
        )
    monkeypatch.setattr(BUILDER, "ROOT", root)
    monkeypatch.setattr(BUILDER, "DIST", dist)
    monkeypatch.setattr(BUILDER, "VERSION", "9.8.7")
    return root, dist




def test_binary_builder_emits_separate_cli_and_service_executables(build_tree, monkeypatch):
    root, dist = build_tree
    for relative in (
        "config",
        "interface/web",
        "interface/cli.py",
        "main.py",
        "version.txt",
    ):
        path = root / relative
        if relative.endswith(".py") or relative.endswith(".txt"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# fixture\n", encoding="utf-8")
        else:
            path.mkdir(parents=True, exist_ok=True)

    commands = []

    def stage_modules(destination):
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
        return destination

    def fake_run(command, check, cwd):
        commands.append(command)
        name = command[command.index("--name") + 1]
        suffix = ".exe" if os.name == "nt" else ""
        (dist / f"{name}{suffix}").write_bytes(f"binary:{name}".encode("utf-8"))

    monkeypatch.setattr(BUILDER, "stage_pyinstaller_modules", stage_modules)
    monkeypatch.setattr(BUILDER.subprocess, "run", fake_run)

    BUILDER.build_binary()

    suffix = ".exe" if os.name == "nt" else ""
    assert (dist / f"ocbrain{suffix}").read_bytes() == b"binary:ocbrain"
    assert (dist / f"ocbrain-start{suffix}").read_bytes() == b"binary:ocbrain-start"
    assert len(commands) == 2
    assert commands[0][-1].replace("\\", "/").endswith("interface/cli.py")
    assert commands[1][-1].endswith("main.py")
    assert "--collect-submodules" not in commands[0]
    assert "--collect-submodules" in commands[1]


def test_debian_package_uses_usr_bin_and_usr_lib_for_managed_files(build_tree, monkeypatch):
    root, dist = build_tree
    binary = dist / "ocbrain"
    binary.write_bytes(b"fixture-linux-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-linux-service")
    license_report = dist / "third-party-licenses-linux.json"
    license_report.write_text(
        """[
  {
    "Name": "dependency-fixture",
    "Version": "1.2.3",
    "License": "MIT",
    "LicenseTexts": ["MIT verbatim license fixture text.\\nSecond line."],
    "NoticeText": ["Third-party notice fixture."]
  }
]""",
        encoding="utf-8",
    )

    commands = []
    monkeypatch.setattr(
        BUILDER.subprocess,
        "run",
        lambda command, check: commands.append((command, check)),
    )

    BUILDER.build_deb()

    package = dist / "ocbrain_9.8.7_amd64"
    assert (package / "usr/bin/ocbrain").is_file()
    assert (package / "usr/bin/ocbrain-start").is_file()
    assert (package / "usr/lib/systemd/user/ocbrain.service").is_file()
    assert not (package / "usr/local").exists()
    service = (package / "usr/lib/systemd/user/ocbrain.service").read_text()
    desktop = (package / "usr/share/applications/ocbrain.desktop").read_text()
    assert "ExecStart=/usr/bin/ocbrain-start" in service
    assert "Exec=/usr/bin/ocbrain-start" in desktop

    docs = package / "usr/share/doc/ocbrain"
    assert (docs / "LICENSE").read_bytes() == (root / "LICENSE").read_bytes()
    assert (docs / "NOTICE").read_bytes() == (root / "NOTICE").read_bytes()
    copyright_text = (docs / "copyright").read_text(encoding="utf-8")
    assert "Upstream source: https://github.com/1h0lde4/ocbrain-v4.1" in copyright_text
    assert "Upstream contact: Moncif <hello@ocbrain.io>" in copyright_text
    assert "Copyright 2026 Moncif (N4Z / 1h0lde4), for original project materials to which he holds the relevant rights." in copyright_text
    assert "The claim does not cover third-party materials." in copyright_text
    assert "/usr/share/common-licenses/Apache-2.0" in copyright_text
    assert "Package: dependency-fixture" in copyright_text
    assert "License identifier(s): MIT" in copyright_text
    assert "MIT verbatim license fixture text.\nSecond line." in copyright_text
    assert "Third-party notice fixture." not in copyright_text
    inventory = json.loads((docs / license_report.name).read_text(encoding="utf-8"))
    assert inventory[0]["Name"] == "dependency-fixture"
    assert inventory[0]["NoticeText"] == ["Third-party notice fixture."]

    assert commands == [(["dpkg-deb", "--build", str(package)], True)]


def test_debian_copyright_fails_closed_without_verbatim_dependency_license_text(tmp_path):
    copyright_file = tmp_path / "copyright"
    copyright_file.write_text("OCBrain project license reference\\n", encoding="utf-8")
    inventory = tmp_path / "third-party-licenses-linux.json"
    inventory.write_text(
        """[
  {
    "Name": "dependency-without-license-text",
    "Version": "2.0",
    "License": "MIT",
    "LicenseTexts": ["UNKNOWN"]
  }
]""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Missing verbatim license text"):
        BUILDER.append_debian_third_party_license_texts(copyright_file, inventory)

    assert "Package: dependency-without-license-text" not in copyright_file.read_text(
        encoding="utf-8"
    )


def test_debian_copyright_references_debian_common_license_when_text_is_not_embedded(tmp_path):
    copyright_file = tmp_path / "copyright"
    copyright_file.write_text("OCBrain project license reference\\n", encoding="utf-8")
    inventory = tmp_path / "third-party-licenses-linux.json"
    inventory.write_text(
        """[
  {
    "Name": "apache-fixture",
    "Version": "1.0",
    "License": "Apache-2.0"
  }
]""",
        encoding="utf-8",
    )

    BUILDER.append_debian_third_party_license_texts(copyright_file, inventory)

    text = copyright_file.read_text(encoding="utf-8")
    assert "Package: apache-fixture" in text
    assert "/usr/share/common-licenses/Apache-2.0" in text


def test_macos_installer_uses_the_versioned_release_cask_not_an_unpublished_tap():
    root = BUILDER_PATH.parents[1]
    installer = (root / "install.sh").read_text(encoding="utf-8")
    assert 'brew install --cask "$cask_url"' in installer
    assert 'releases/download/v${VERSION}/ocbrain.rb' in installer
    assert 'brew tap "1h0lde4/ocbrain-v4.1"' not in installer
    assert 'service_executable="$(command -v ocbrain-start || true)"' in installer
    assert '"ProgramArguments": [executable]' in installer
    assert '<array><string>ocbrain-start</string></array>' not in installer


def test_active_install_and_project_urls_use_the_current_repository():
    root = BUILDER_PATH.parents[1]
    canonical = "1h0lde4/ocbrain-v4.1"
    for relative in ("install.sh", "pyproject.toml", "interface/updater.py", "install/build.py"):
        source = (root / relative).read_text(encoding="utf-8")
        assert canonical in source, f"{relative} does not reference the current repository"
        assert "1h0lde4/OCBrain" not in source, f"{relative} still references the stale repository slug"


def test_requirements_cover_all_project_core_dependencies():
    root = BUILDER_PATH.parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    declared = {
        re.match(r"^([A-Za-z0-9_.-]+)", item).group(1).lower().replace("_", "-")
        for item in project["project"]["dependencies"]
    }
    installed = {
        re.match(r"^([A-Za-z0-9_.-]+)", line).group(1).lower().replace("_", "-")
        for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert declared <= installed, f"requirements.txt omits project core dependencies: {sorted(declared - installed)}"


def test_service_console_script_is_a_synchronous_entrypoint():
    root = BUILDER_PATH.parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["scripts"]["ocbrain"] == "interface.cli:cli"
    assert project["project"]["scripts"]["ocbrain-start"] == "main:cli_start"
    main_source = (root / "main.py").read_text(encoding="utf-8")
    assert "def cli_start() -> None:" in main_source
    assert "asyncio.run(main())" in main_source


def test_builder_has_one_executable_entry_point():
    source = BUILDER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    main_guards = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and isinstance(node.test.left, ast.Name)
        and node.test.left.id == "__name__"
        and len(node.test.comparators) == 1
        and isinstance(node.test.comparators[0], ast.Constant)
        and node.test.comparators[0].value == "__main__"
    ]
    assert len(main_guards) == 1


def test_arch_recipe_uses_spdx_and_hashes_exact_source_bytes(build_tree):
    root, dist = build_tree
    binary = dist / "ocbrain"
    binary.write_bytes(b"fixture-linux-cli\x00\x01")
    (dist / "ocbrain-start").write_bytes(b"fixture-linux-service\x00\x01")
    license_report = dist / "third-party-licenses-linux.json"
    expected_hashes = [
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (binary, dist / "ocbrain-start", root / "LICENSE", root / "NOTICE", license_report)
    ]

    BUILDER.build_pkgbuild()

    recipe = (dist / "PKGBUILD").read_text(encoding="utf-8")
    assert "license=('Apache-2.0')" in recipe
    assert "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain-linux-amd64" in recipe
    assert "third-party-licenses-linux.json::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/third-party-licenses-linux.json" in recipe
    assert "ocbrain-start-linux-amd64" in recipe
    assert f"sha256sums=('{expected_hashes[0]}' '{expected_hashes[1]}' '{expected_hashes[2]}' '{expected_hashes[3]}' '{expected_hashes[4]}')" in recipe
    assert "SKIP" not in recipe
    assert 'install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/bin/ocbrain"' in recipe
    assert 'install -Dm755 "$srcdir/ocbrain-start-linux-amd64" "$pkgdir/usr/bin/ocbrain-start"' in recipe
    assert "/usr/local/bin/ocbrain" not in recipe
    assert 'install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/ocbrain/LICENSE"' in recipe
    assert 'install -Dm644 "$srcdir/NOTICE" "$pkgdir/usr/share/licenses/ocbrain/NOTICE"' in recipe
    assert 'install -Dm644 "$srcdir/third-party-licenses-linux.json" "$pkgdir/usr/share/doc/ocbrain/third-party-licenses-linux.json"' in recipe


def test_arch_recipe_fails_closed_when_a_required_source_is_missing(build_tree):
    _, dist = build_tree
    with pytest.raises(FileNotFoundError, match="required source is missing"):
        BUILDER.build_pkgbuild()
    assert not (dist / "PKGBUILD").exists()


def test_nsis_installer_includes_the_windows_license_inventory(build_tree):
    _, dist = build_tree
    (dist / "ocbrain.exe").write_bytes(b"fixture-windows-cli")
    (dist / "ocbrain-start.exe").write_bytes(b"fixture-windows-service")
    BUILDER.build_nsis()

    script = (dist / "ocbrain_installer.nsi").read_text(encoding="utf-8")
    assert 'File "third-party-licenses-windows.json"' in script
    assert 'File "ocbrain-start.exe"' in script
    assert 'ocbrain-start.exe' in script
    assert 'Delete "$INSTDIR\\ocbrain-start.exe"' in script
    assert 'Delete "$INSTDIR\\uninstall.exe"' in script
    assert 'Delete "$INSTDIR\\third-party-licenses-windows.json"' in script


@pytest.mark.parametrize(("architecture", "suffix"), [("x86_64", "amd64"), ("arm64", "arm64")])
def test_macos_pkg_stages_license_inventory_and_names_native_architecture(
    build_tree, monkeypatch, architecture, suffix
):
    _, dist = build_tree
    (dist / "ocbrain").write_bytes(b"fixture-macos-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-macos-service")
    fake_pkgbuild = dist / "fake-pkgbuild"
    fake_pkgbuild.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

    def fake_which(name):
        return str(fake_pkgbuild) if name == "pkgbuild" else None

    def fake_run(command, *args, **kwargs):
        command = list(command)
        if any("pkgbuild" in str(part).lower() for part in command):
            (dist / f"ocbrain-macos-{suffix}.pkg").write_bytes(b"fixture-macos-package")
        return None

    monkeypatch.setenv("OCBRAIN_MACOS_ARCH", architecture)
    monkeypatch.setattr(BUILDER.platform, "machine", lambda: architecture)
    monkeypatch.setattr(BUILDER.shutil, "which", fake_which)
    monkeypatch.setattr(BUILDER.subprocess, "run", fake_run)

    BUILDER.build_macos_pkg()

    docs = dist / f"ocbrain-macos-{suffix}-root/Library/Application Support/OCBrain"
    assert (docs / "LICENSE").is_file()
    assert not (dist / f"ocbrain-macos-{suffix}-root/usr/share/doc/ocbrain").exists()
    assert (docs / "NOTICE").is_file()
    inventory = json.loads((docs / "third-party-licenses-macos.json").read_text(encoding="utf-8"))
    assert inventory[0]["Name"] == "dependency-fixture"
    assert (dist / f"ocbrain-macos-{suffix}.pkg").is_file()


def test_macos_package_builder_rejects_cross_architecture_label(build_tree, monkeypatch):
    _, dist = build_tree
    (dist / "ocbrain").write_bytes(b"fixture-macos-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-macos-service")
    monkeypatch.setenv("OCBRAIN_MACOS_ARCH", "arm64")
    monkeypatch.setattr(BUILDER.platform, "machine", lambda: "x86_64")

    with pytest.raises(RuntimeError, match="Refusing cross-architecture"):
        BUILDER.build_macos_pkg()


def test_macos_pkg_fails_closed_when_pkgbuild_is_missing(build_tree, monkeypatch):
    _, dist = build_tree
    (dist / "ocbrain").write_bytes(b"fixture-macos-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-macos-service")
    monkeypatch.setattr(BUILDER.shutil, "which", lambda name: None)

    with pytest.raises(RuntimeError, match="pkgbuild is required"):
        BUILDER.build_macos_pkg()
    assert not (dist / "ocbrain-macos-amd64.pkg").exists()
    assert not (dist / "ocbrain-macos-arm64.pkg").exists()


def test_homebrew_cask_selects_both_native_packages_and_hashes(build_tree):
    _, dist = build_tree
    packages = {
        "amd64": dist / "ocbrain-macos-amd64.pkg",
        "arm64": dist / "ocbrain-macos-arm64.pkg",
    }
    expected = {}
    for architecture, package in packages.items():
        package.write_bytes(f"fixture-{architecture}-package".encode())
        expected[architecture] = hashlib.sha256(package.read_bytes()).hexdigest()

    BUILDER.build_homebrew_cask()

    cask = (dist / "ocbrain.rb").read_text(encoding="utf-8")
    assert 'cask "ocbrain" do' in cask
    assert 'version "9.8.7"' in cask
    assert "on_intel do" in cask and "on_arm do" in cask
    assert f'sha256 "{expected["amd64"]}"' in cask
    assert f'sha256 "{expected["arm64"]}"' in cask
    assert 'url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain-macos-amd64.pkg"' in cask
    assert 'url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain-macos-arm64.pkg"' in cask
    assert 'pkg "ocbrain-macos-amd64.pkg"' in cask
    assert 'pkg "ocbrain-macos-arm64.pkg"' in cask
    assert "Apple Silicon Macs" in cask
    assert 'uninstall launchctl: "io.ocbrain",' in cask
    assert 'pkgutil: "io.ocbrain",' in cask
    assert 'delete: [' in cask
    assert '"/usr/local/bin/ocbrain"' in cask
    assert '"/usr/local/bin/ocbrain-start"' in cask
    assert '"/Library/LaunchAgents/io.ocbrain.plist"' in cask
    assert '"/Library/Application Support/OCBrain"' in cask
    assert '"/usr/share/doc/ocbrain"' not in cask
    assert "depends_on arch: :intel" not in cask
    assert 'app "OCBrain.app"' not in cask


def test_homebrew_cask_fails_closed_when_the_pkg_is_missing(build_tree):
    _, dist = build_tree
    with pytest.raises(FileNotFoundError, match="macOS package is missing"):
        BUILDER.build_homebrew_cask()
    assert not (dist / "ocbrain.rb").exists()


def test_rpm_builder_stages_release_sources_and_emits_an_installable_package(build_tree, monkeypatch):
    root, dist = build_tree
    (dist / "ocbrain").write_bytes(b"fixture-linux-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-linux-service")
    observed = {}
    monkeypatch.setattr(BUILDER.shutil, "which", lambda name: "/usr/bin/rpmbuild" if name == "rpmbuild" else None)

    def fake_rpmbuild(command, check, cwd):
        topdir = Path(command[command.index("--define") + 1].split(" ", 1)[1])
        sources = topdir / "SOURCES"
        observed["staged"] = {path.name: path.read_bytes() for path in sources.iterdir()}
        output_dir = topdir / "RPMS" / "x86_64"
        output_dir.mkdir(parents=True)
        (output_dir / "ocbrain-9.8.7-1.x86_64.rpm").write_bytes(b"rpm-fixture")
        observed["command"] = command

    monkeypatch.setattr(BUILDER.subprocess, 'run', fake_rpmbuild)
    BUILDER.build_rpm_package()

    assert set(observed["staged"]) == {
        "ocbrain-linux-amd64", "ocbrain-start-linux-amd64", "LICENSE", "NOTICE",
        "third-party-licenses-linux.json",
    }
    assert observed["staged"]["ocbrain-linux-amd64"] == b"fixture-linux-cli"
    assert observed["staged"]["ocbrain-start-linux-amd64"] == b"fixture-linux-service"
    assert (dist / "ocbrain-9.8.7-1.x86_64.rpm").read_bytes() == b"rpm-fixture"
    assert observed["command"][1:3] == ["-bb", "--define"]


def test_rpm_builder_fails_closed_without_rpmbuild(build_tree, monkeypatch):
    _, dist = build_tree
    (dist / "ocbrain").write_bytes(b"fixture-linux-cli")
    (dist / "ocbrain-start").write_bytes(b"fixture-linux-service")
    monkeypatch.setattr(BUILDER.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="rpmbuild is required"):
        BUILDER.build_rpm_package()
    assert not list(dist.glob("*.rpm"))

def test_rpm_spec_declares_and_installs_its_binary_and_legal_sources(build_tree):
    _, dist = build_tree

    BUILDER.build_rpm_spec()

    spec = (dist / "ocbrain.spec").read_text(encoding="utf-8")
    assert "License: Apache-2.0" in spec
    assert "BuildArch: x86_64" in spec
    assert "Source0: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain-linux-amd64" in spec
    assert "Source1: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain-start-linux-amd64" in spec
    assert "Source2: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v9.8.7/LICENSE" in spec
    assert "Source3: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v9.8.7/NOTICE" in spec
    assert "Source4: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/third-party-licenses-linux.json" in spec
    assert "install -D -m 755 %{SOURCE0} %{buildroot}%{_bindir}/ocbrain" in spec
    assert "install -D -m 755 %{SOURCE1} %{buildroot}%{_bindir}/ocbrain-start" in spec
    assert "install -D -m 644 %{SOURCE2} %{buildroot}/usr/share/licenses/ocbrain/LICENSE" in spec
    assert "install -D -m 644 %{SOURCE3} %{buildroot}/usr/share/licenses/ocbrain/NOTICE" in spec
    assert "install -D -m 644 %{SOURCE4} %{buildroot}/usr/share/doc/ocbrain/third-party-licenses-linux.json" in spec
    assert "/usr/share/doc/ocbrain/third-party-licenses-linux.json" in spec
    assert "%files\n%{_bindir}/ocbrain\n%{_bindir}/ocbrain-start" in spec
    assert "/usr/local/" not in spec
    assert "$(date" not in spec
    changelog_headers = [line for line in spec.splitlines() if line.startswith("* ")]
    assert len(changelog_headers) == 1
    parts = changelog_headers[0].split()
    assert len(parts) == 9
    assert parts[1] in {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
    assert parts[2] in {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}
    assert parts[3].isdigit() and 1 <= int(parts[3]) <= 31
    assert parts[4].isdigit() and len(parts[4]) == 4
    assert parts[5] == "Moncif"
    assert parts[6] == "<hello@ocbrain.io>"
    assert parts[7:] == ["-", "9.8.7-1"]


def test_macos_native_package_lifecycle_verifier_is_wired():
    root = BUILDER_PATH.parents[1]
    script = (root / "scripts" / "verify_macos_package_lifecycle.sh").read_text(encoding="utf-8")
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "installer -pkg" in script and "pkgutil --forget io.ocbrain" in script
    assert 'docs_root="/Library/Application Support/OCBrain"' in script
    assert "/usr/share/doc/ocbrain" not in script
    assert "verify_package_documents()" in script
    assert 'cmp -s "$ROOT/LICENSE" "$docs_root/LICENSE"' in script
    assert 'cmp -s "$ROOT/NOTICE" "$docs_root/NOTICE"' in script
    assert "Application Support/OCBrain" in script and ".f08-package-lifecycle-sentinel" in script
    assert "OCBRAIN_MACOS_ARCH" in script and "version: $VERSION.1" in script
    assert "verify_macos_package_lifecycle.sh" in workflow


def test_windows_installer_lifecycle_verifier_is_wired():
    root = BUILDER_PATH.parents[1]
    script = (root / "scripts" / "verify_windows_installer_lifecycle.ps1").read_text(encoding="utf-8")
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "Start-Process" in script and "uninstall.exe" in script
    assert "if ($null -ne $upgradeInstaller)" in script
    assert String.raw`$appVersionPattern = '(?m)^!define APP_VERSION "[^"]+"\r?    assert '$upgradeVersion = "$version.1"' in script
    assert "ocbrain_installer_upgrade.nsi" in script and "makensis.exe" in script
    assert "LOCALAPPDATA" in script and ".f08-package-lifecycle-sentinel" in script
    assert "verify_windows_installer_lifecycle.ps1" in workflow

def test_linux_package_lifecycle_sentinel_requires_content_identity(tmp_path):
    marker = tmp_path / ".f08-package-lifecycle-sentinel"
    marker.write_text(LINUX_LIFECYCLE.SENTINEL_CONTENT, encoding="utf-8")

    LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.write_text("modified user state\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sentinel was modified"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.unlink()
    with pytest.raises(RuntimeError, match="sentinel was removed"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)


def test_linux_native_package_lifecycle_verifiers_cover_install_upgrade_and_removal():
    root = BUILDER_PATH.parents[1]
    deb_rpm = (root / "scripts" / "verify_linux_package_lifecycle.py").read_text(encoding="utf-8")
    arch = (root / "scripts" / "build_and_verify_arch_package.sh").read_text(encoding="utf-8")
    assert '"dpkg", "-i"' in deb_rpm
    assert '"dpkg", "--purge"' in deb_rpm
    assert '"rpm", "-U"' in deb_rpm
    assert '"rpm", "-e"' in deb_rpm
    assert "makepkg --noconfirm" in arch
    assert "pacman -U --noconfirm" in arch
    assert "pacman -R --noconfirm ocbrain" in arch
    assert "docker run --rm -i --platform linux/amd64" in arch
    assert "--entrypoint /usr/bin/bash" in arch
    assert "Refusing to alter pre-existing Arch user state" in arch
    assert "printf '%s\\n' 'preserve this user state'" in arch
    assert ".f08-package-lifecycle-sentinel" in deb_rpm and ".f08-package-lifecycle-sentinel" in arch

def test_debian_installer_falls_back_when_apt_metadata_refresh_fails():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^install_deb\(\) \{\n.*?^\}", source)
    assert match is not None, "could not extract install_deb() for the fallback test"
    function_body = match.group(0)

    for failed_update in (1, 2):
        harness = f"""
set -euo pipefail
APT_REPO="https://apt.invalid/ocbrain"
GPG_KEY_URL="https://keys.invalid/ocbrain.gpg"
FAIL_UPDATE={failed_update}
UPDATE_COUNT=0

info() {{ :; }}
ok() {{ :; }}
warn() {{ printf 'WARN:%s\\n' "$*"; }}
curl() {{ printf 'fixture-key'; }}
install_pip() {{ printf 'PIP_FALLBACK\\n'; }}
_post_install_linux() {{ printf 'POST_INSTALL\\n'; }}

sudo() {{
    if [[ "$1" == "apt-get" && "$2" == "update" ]]; then
        UPDATE_COUNT=$((UPDATE_COUNT + 1))
        if [[ "$UPDATE_COUNT" -eq "$FAIL_UPDATE" ]]; then return 42; fi
        return 0
    fi
    if [[ "$1" == "apt-get" && "$2" == "install" ]]; then return 0; fi
    if [[ "$1" == "gpg" || "$1" == "tee" ]]; then cat >/dev/null; return 0; fi
    if [[ "$1" == "rm" ]]; then printf 'REMOVED_APT_SOURCE\\n'; return 0; fi
    printf 'unexpected sudo command: %s\\n' "$*" >&2
    return 2
}}

{function_body}
install_deb
"""
        result = subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", harness],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "PIP_FALLBACK" in result.stdout
        assert "POST_INSTALL" in result.stdout
        if failed_update == 2:
            assert "REMOVED_APT_SOURCE" in result.stdout


def test_install_sh_apt_host_matches_gpg_host():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    apt_match = re.search(r'^APT_REPO="([^"]+)"', source, re.MULTILINE)
    gpg_match = re.search(r'^GPG_KEY_URL="([^"]+)"', source, re.MULTILINE)
    assert apt_match and gpg_match
    apt_host = apt_match.group(1).split("/")[2]
    gpg_host = gpg_match.group(1).split("/")[2]
    assert apt_host == gpg_host, f"APT host {apt_host} != GPG host {gpg_host}"


def test_install_sh_check_python_accepts_python4(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^check_python\(\) \{\n.*?^\}", source)
    assert match is not None
    function_body = match.group(0)

    harness = f"""
ok() {{ :; }}
die() {{ echo "DIE:$*" >&2; return 1; }}
{function_body}
check_python
"""
    # Python 3.14 should pass (>= 3.11).
    result = subprocess.run(
        ["bash", "-e", "-c", harness],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_install_sh_version_fallback_is_not_stale():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert '|| echo "2.0.0"' not in source, "install.sh still has stale 2.0.0 fallback"
    assert '|| echo "1.0.0"' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source


def test_install_sh_copr_slug_uses_github_repo():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'dnf copr enable -y "$GITHUB_REPO"' in source
    assert '${GITHUB_REPO/\\//\\/}' not in source


def test_install_sh_macos_uses_versioned_release_cask():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'YOUR_USERNAME/ocbrain' not in source
    assert 'local cask_url="https://github.com/${GITHUB_REPO}/releases/download/v${VERSION}/ocbrain.rb"' in source
    assert 'brew install --cask "$cask_url"' in source
    assert 'brew tap "1h0lde4/ocbrain-v4.1"' not in source



@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="macOS installer fixture requires bash")
def test_install_sh_macos_uses_package_launchagent_for_cask_and_absolute_path_for_pip(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    start = source.index("install_macos() {")
    end = source.index("\n}", start) + 2
    function = source[start:end]

    cask_success = function.index('ok "Installed via the versioned Homebrew Cask"')
    cask_return = function.index("return", cask_success)
    fallback = function.index('warn "Versioned Homebrew Cask is not published')
    assert cask_success < cask_return < fallback
    assert "The macOS package installs its own LaunchAgent" in function
    assert 'service_executable="$(command -v ocbrain-start || true)"' in function
    assert 'if [[ -z "$service_executable" ]]' in function
    assert '"ProgramArguments": [executable]' in function
    assert 'launchctl bootstrap "gui/$(id -u)" "$plist"' in function
    assert "launchctl bootout" in function
    assert '<array><string>ocbrain-start</string></array>' not in function

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    service = fake_bin / "ocbrain-start"
    service.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    service.chmod(0o755)

    def run_install(case, *, cask_succeeds):
        home = tmp_path / case
        home.mkdir()
        launch_log = home / "launchctl.log"
        if not cask_succeeds:
            legacy_dir = home / "Library" / "LaunchAgents"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "io.ocbrain.plist").write_text(
                '<plist><dict><key>Label</key><string>io.ocbrain</string>'
                '<key>ProgramArguments</key><array><string>ocbrain-start</string></array>'
                '</dict></plist>',
                encoding="utf-8",
            )
        harness = f"""
VERSION="9.8.7"
ok() {{ :; }}
warn() {{ :; }}
info() {{ :; }}
brew() {{ return {0 if cask_succeeds else 1}; }}
install_pip() {{ :; }}
launchctl() {{ printf '%s\\n' "$*" >> "$LAUNCHCTL_LOG"; return 0; }}
{function}
install_macos
"""
        return subprocess.run(
            ["bash", "-e", "-c", harness],
            cwd=home,
            env={
                **os.environ,
                "HOME": str(home),
                "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
                "LAUNCHCTL_LOG": str(launch_log),
            },
            capture_output=True,
            text=True,
            check=False,
        ), home, launch_log

    cask, cask_home, _ = run_install("cask", cask_succeeds=True)
    assert cask.returncode == 0, cask.stderr
    assert not (cask_home / "Library" / "LaunchAgents" / "io.ocbrain.plist").exists()

    fallback, fallback_home, launch_log = run_install("pip", cask_succeeds=False)
    assert fallback.returncode == 0, fallback.stderr
    plist_path = fallback_home / "Library" / "LaunchAgents" / "io.ocbrain.plist"
    assert plist_path.is_file()
    import plistlib
    with plist_path.open("rb") as stream:
        plist = plistlib.load(stream)
    assert plist["Label"] == "io.ocbrain"
    assert plist["ProgramArguments"] == [str(service)]
    launch_commands = launch_log.read_text(encoding="utf-8")
    assert "bootout gui/" in launch_commands
    assert "bootstrap gui/" in launch_commands

def test_install_sh_banner_version_is_dynamic():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'v${VERSION}' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source
    assert "version.txt" not in source


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="stdin installer regression requires bash")
def test_install_sh_from_stdin_uses_latest_release_version_without_source_checkout(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    # Override platform detection so the stdin execution is portable across CI runners.
    original_source = source
    source = source.replace('\nmain "$@"', '\ndetect_os() { echo "macos"; }\nmain "$@"')
    assert source != original_source
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    brew_log = tmp_path / "brew.log"

    curl = fake_bin / "curl"
    curl.write_text(
        """#!/bin/sh
echo '{"tag_name":"v9.8.7"}'
""",
        encoding="utf-8",
    )
    curl.chmod(0o755)

    brew = fake_bin / "brew"
    brew.write_text(
        """#!/bin/sh
printf '%s\\n' "$*" >> "$BREW_LOG"
""",
        encoding="utf-8",
    )
    brew.chmod(0o755)

    ollama = fake_bin / "ollama"
    ollama.write_text(
        """#!/bin/sh
if [ "$1" = list ]; then echo 'NAME ID SIZE MODIFIED'; echo 'mistral:latest'; fi
exit 0
""",
        encoding="utf-8",
    )
    ollama.chmod(0o755)

    result = subprocess.run(
        ["bash", "-s"],
        input=source,
        cwd=tmp_path,
        env={
            **os.environ,
            "OSTYPE": "darwin",
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "BREW_LOG": str(brew_log),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "version.txt").exists()
    assert "Installer  v9.8.7" in result.stdout
    invocation = brew_log.read_text(encoding="utf-8")
    assert "install --cask https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain.rb" in invocation


def test_tray_helpers_import_without_a_gui_display():
    root = BUILDER_PATH.parents[1]
    env = os.environ.copy()
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from interface import tray; assert callable(tray._ui_url)",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_release_requires_desktop_assets_without_android_deliverables(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    release_job = workflow.split("  publish-release:", 1)[1]

    assert "Verify required release assets" in release_job
    assert "check_release_group()" in release_job
    assert "path: ${{ runner.temp }}/release-dist" in release_job
    assert 'cd "$RUNNER_TEMP"' in release_job
    assert 'python3 "$GITHUB_WORKSPACE/scripts/verify_release_assets.py" release-dist' in release_job
    assert "path: release-dist" not in release_job
    for required in (
        "release-dist/ocbrain-linux-amd64",
        "release-dist/ocbrain-windows-amd64.exe",
        "release-dist/ocbrain-macos-amd64",
        "release-dist/ocbrain-start-macos-amd64",
        "release-dist/ocbrain-macos-arm64",
        "release-dist/ocbrain-start-macos-arm64",
        "release-dist/ocbrain-macos-amd64.pkg",
        "release-dist/ocbrain-macos-arm64.pkg",
        "release-dist/LICENSE",
        "release-dist/NOTICE",
        "release-dist/PKGBUILD",
        "release-dist/*.deb",
        "release-dist/*.spec",
        "release-dist/ocbrain-*-setup.exe",
        "release-dist/*.pkg",
        "release-dist/*.rb",
        "release-dist/build-environment-linux.sbom.cdx.json",
        "release-dist/build-environment-linux.freeze.txt",
        "release-dist/third-party-licenses-linux.json",
        "release-dist/build-environment-windows.sbom.cdx.json",
        "release-dist/build-environment-windows.freeze.txt",
        "release-dist/third-party-licenses-windows.json",
        "release-dist/build-environment-macos-amd64.sbom.cdx.json",
        "release-dist/build-environment-macos-amd64.freeze.txt",
        "release-dist/third-party-licenses-macos-amd64.json",
        "release-dist/build-environment-macos-arm64.sbom.cdx.json",
        "release-dist/build-environment-macos-arm64.freeze.txt",
        "release-dist/third-party-licenses-macos-arm64.json",
    ):
        assert required in release_job, f"release preflight omits required asset: {required}"

    build_workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "build-android" not in build_workflow
    assert "android-artifacts" not in release_job
    assert "Download Android Artifacts" not in release_job
    assert "ocbrain-android-termux.tar.gz" not in release_job
    assert "fail_on_unmatched_files: true" in release_job

    upload_files = release_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]
    assert "working_directory: ${{ runner.temp }}/release-dist" in release_job
    assert "ocbrain-windows-amd64.exe" in upload_files
    assert "ocbrain-*-setup.exe" in upload_files
    assert "release-dist/*.exe" not in upload_files

    step_start = release_job.index("      - name: Verify required release assets")
    run_start = release_job.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = release_job.index("\n      - name: Verify release source commit and tag", run_start)
    raw_script = release_job[run_start:run_end].splitlines()
    # The report-shape validation is covered by dedicated script tests; keep the
    # preflight simulation focused on the asset-presence and group checks.
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_script
        if "verify_release_assets.py" not in line
    )

    def run_preflight(case, omit=()):
        case_root = tmp_path / case
        release_dir = case_root / "release-dist"
        release_dir.mkdir(parents=True)
        asset_names = (
            "ocbrain-linux-amd64",
            "ocbrain-start-linux-amd64",
            "ocbrain-windows-amd64.exe",
            "ocbrain-start-windows-amd64.exe",
            "ocbrain-macos-amd64",
            "ocbrain-start-macos-amd64",
            "ocbrain-macos-arm64",
            "ocbrain-start-macos-arm64",
            "ocbrain-macos-amd64.pkg",
            "ocbrain-macos-arm64.pkg",
            "LICENSE",
            "NOTICE",
            "PKGBUILD",
            "ocbrain_1.0.0_amd64.deb",
            "ocbrain-1.0.0-1.x86_64.rpm",
            "ocbrain.spec",
            "ocbrain-1.0.0-1-x86_64.pkg.tar.zst",
            "ocbrain-1.0.0-setup.exe",
            "ocbrain.rb",
            "build-environment-linux.sbom.cdx.json",
            "build-environment-linux.freeze.txt",
            "third-party-licenses-linux.json",
            "build-environment-windows.sbom.cdx.json",
            "build-environment-windows.freeze.txt",
            "third-party-licenses-windows.json",
            "build-environment-macos-amd64.sbom.cdx.json",
            "build-environment-macos-amd64.freeze.txt",
            "third-party-licenses-macos-amd64.json",
            "build-environment-macos-arm64.sbom.cdx.json",
            "build-environment-macos-arm64.freeze.txt",
            "third-party-licenses-macos-arm64.json",
        )
        for asset in asset_names:
            if asset not in omit:
                (release_dir / asset).write_bytes(b"fixture")
        return subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", shell_script],
            cwd=case_root,
            env={**os.environ, "RUNNER_TEMP": str(case_root)},
            capture_output=True,
            text=True,
            check=False,
        )

    all_present = run_preflight("all-present")
    assert all_present.returncode == 0, all_present.stderr

    missing_arm64_pkg = run_preflight("missing-macos-arm64-pkg", omit=("ocbrain-macos-arm64.pkg",))
    assert missing_arm64_pkg.returncode != 0
    assert "Required release asset missing or empty" in missing_arm64_pkg.stdout

    missing_rpm = run_preflight("missing-rpm", omit=("ocbrain-1.0.0-1.x86_64.rpm",))
    assert missing_rpm.returncode != 0
    assert "Required release asset group is empty: RPM package" in missing_rpm.stdout

    missing_arch = run_preflight("missing-arch", omit=("ocbrain-1.0.0-1-x86_64.pkg.tar.zst",))
    assert missing_arch.returncode != 0
    assert "Required release asset group is empty: Arch package" in missing_arch.stdout

    missing_windows = run_preflight("missing-windows", omit=("ocbrain-windows-amd64.exe",))
    assert missing_windows.returncode != 0
    assert "Required release asset missing or empty" in missing_windows.stdout

    missing_setup = run_preflight("missing-nsis", omit=("ocbrain-1.0.0-setup.exe",))
    assert missing_setup.returncode != 0
    assert "Required release asset group is empty: Windows NSIS installer" in missing_setup.stdout


def test_release_asset_verifier_requires_both_macos_architecture_reports(tmp_path):
    root = BUILDER_PATH.parents[1]
    release_dir = tmp_path / "release"
    release_dir.mkdir()

    report_targets = ["linux", "windows", "macos-amd64", "macos-arm64"]
    for target in report_targets:
        (release_dir / f"build-environment-{target}.sbom.cdx.json").write_text(
            json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "fixture"}]}),
            encoding="utf-8",
        )
        (release_dir / f"build-environment-{target}.freeze.txt").write_text(
            "fixture==1.0\n", encoding="utf-8"
        )
        (release_dir / f"third-party-licenses-{target}.json").write_text(
            json.dumps([{
                "Name": "fixture", "Version": "1.0", "License": "MIT",
                "LicenseTexts": ["MIT fixture license text"],
            }]),
            encoding="utf-8",
        )

    script = root / "scripts" / "verify_release_assets.py"
    valid = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert valid.returncode == 0, valid.stderr

    (release_dir / "third-party-licenses-macos-arm64.json").unlink()
    missing_arm = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert missing_arm.returncode != 0
    assert "third-party-licenses-macos-arm64.json" in missing_arm.stderr


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="release guard fixture requires bash")
def test_release_tag_guard_creates_and_verifies_exact_remote_commit(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    step_start = workflow.index("      - name: Verify release source commit and tag")
    run_start = workflow.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = workflow.index("\n      - name: Create Release and Upload Assets", run_start)
    raw_lines = workflow[run_start:run_end].splitlines()
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_lines
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_TAG_STATE"])
mode = os.environ.get("FAKE_TAG_MODE", "none")
log = pathlib.Path(os.environ["FAKE_GIT_LOG"])
with log.open("a", encoding="utf-8") as stream:
    stream.write(" ".join(sys.argv[1:]) + "\\n")

if sys.argv[1] == "ls-remote":
    ref = sys.argv[-1]
    if state.exists():
        sha, kind = state.read_text(encoding="utf-8").splitlines()
        if ref.endswith("^{}"):
            if kind == "annotated":
                print(sha, ref, sep="\\t")
        elif kind == "lightweight":
            print(sha, ref, sep="\\t")
    raise SystemExit(0)

if sys.argv[1] == "push":
    source_sha = sys.argv[-1].split(":", 1)[0]
    if mode == "race":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nrace\\n", encoding="utf-8")
        raise SystemExit(1)
    if mode == "wrong-after-push":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nlightweight\\n", encoding="utf-8")
        raise SystemExit(0)
    if state.exists():
        raise SystemExit(1)
    state.write_text(source_sha + "\\nlightweight\\n", encoding="utf-8")
    raise SystemExit(0)

raise SystemExit(2)
""",
        encoding="utf-8",
    )
    fake_git.chmod(0o755)

    build_sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    other_sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    def run_guard(name, *, mode="none", initial=None, ref="refs/heads/main", tag="v2.1.1"):
        case = tmp_path / name
        case.mkdir()
        state = case / "tag.state"
        log = case / "git.log"
        if initial is not None:
            state.write_text(initial[0] + "\n" + initial[1] + "\n", encoding="utf-8")
        env = {
            **os.environ,
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_TAG_STATE": str(state),
            "FAKE_GIT_LOG": str(log),
            "FAKE_TAG_MODE": mode,
            "REPOSITORY_URL": "https://github.com/example/ocbrain.git",
            "RELEASE_REF": ref,
            "RELEASE_SHA": build_sha,
            "RELEASE_TAG": tag,
        }
        result = subprocess.run(
            ["bash", "-e", "-c", shell_script],
            cwd=case,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return result, state, log

    created, state, log = run_guard("create-missing")
    assert created.returncode == 0, created.stderr
    assert state.read_text(encoding="utf-8").splitlines() == [build_sha, "lightweight"]
    assert "push origin" in log.read_text(encoding="utf-8")

    for kind in ("lightweight", "annotated"):
        reused, state, log = run_guard(f"reuse-{kind}", initial=(build_sha, kind))
        assert reused.returncode == 0, reused.stderr
        assert " push " not in f" {log.read_text(encoding='utf-8')} "

    mismatch, _, _ = run_guard("mismatch", initial=(other_sha, "lightweight"))
    assert mismatch.returncode != 0
    assert "already points to" in mismatch.stdout

    non_main, _, log = run_guard("non-main", ref="refs/heads/release")
    assert non_main.returncode != 0
    assert not log.exists()

    prerelease, _, log = run_guard("prerelease", tag="v2.1.1-rc.1")
    assert prerelease.returncode != 0
    assert not log.exists()

    unprefixed, _, log = run_guard("unprefixed", tag="2.1.1")
    assert unprefixed.returncode != 0
    assert not log.exists()

    race, state, _ = run_guard("concurrent-create-race", mode="race")
    assert race.returncode != 0
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

    wrong_after_push, state, _ = run_guard("wrong-after-push", mode="wrong-after-push")
    assert wrong_after_push.returncode != 0
    assert "resolved to" in wrong_after_push.stdout
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

def test_release_tag_guard_uses_shell_newlines_for_remote_ref_parsing():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    guard = workflow.split("      - name: Verify release source commit and tag", 1)[1]
    guard = guard.split("      - name: Create Release and Upload Assets", 1)[0]

    # A literal backslash-n in printf output would become part of the commit SHA
    # and make the exact-ref comparison fail for every existing or newly-created tag.
    assert "printf '%s\\\\n'" not in guard
    assert guard.count("printf '%s\\n'") == 4


def test_builder_requires_a_nonempty_canonical_version_file(tmp_path):
    missing = tmp_path / "missing-version.txt"
    with pytest.raises(FileNotFoundError, match="version file is missing"):
        BUILDER.read_project_version(missing)

    empty = tmp_path / "empty-version.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="version file is empty"):
        BUILDER.read_project_version(empty)

    valid = tmp_path / "version.txt"
    valid.write_text("2.1.1", encoding="utf-8")
    assert BUILDER.read_project_version(valid) == "2.1.1"


def test_setup_installer_fails_closed_when_version_file_is_missing_or_empty(tmp_path):
    source = (BUILDER_PATH.parents[1] / "setup.sh").read_text(encoding="utf-8")
    start = source.index("step_project() {")
    end = source.index(chr(10) + "}", start) + 2
    function_body = source[start:end]

    harness = f"""
die() {{ printf 'DIE:%s\\\\n' "$*" >&2; return 1; }}
pip_install() {{ printf 'PIP_INSTALL\\\\n'; return 0; }}
{function_body}
step_project
"""
    missing = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode != 0
    assert "version.txt is missing or empty" in missing.stderr
    assert "PIP_INSTALL" not in missing.stdout

    (tmp_path / "version.txt").write_text("  ", encoding="utf-8")
    empty = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert empty.returncode != 0
    assert "version.txt is missing or empty" in empty.stderr
    assert "PIP_INSTALL" not in empty.stdout

    (tmp_path / "version.txt").write_text("2.1.1\\n", encoding="utf-8")
    valid = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert valid.returncode == 0, valid.stderr
    assert "PIP_INSTALL" in valid.stdout


def test_project_version_and_stage_are_formalized_as_pre_alpha():
    root = BUILDER_PATH.parents[1]
    assert (root / "version.txt").read_text(encoding="utf-8").strip() == "1.0.0"
    assert (root / "DEVELOPMENT_STAGE").read_text(encoding="utf-8").strip() == "Pre-Alpha"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "Development Status :: 2 - Pre-Alpha" in project["project"]["classifiers"]
    assert "Development Status :: 4 - Beta" not in project["project"]["classifiers"]


def test_release_build_and_publisher_have_separate_trust_boundaries():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "name: Release Build" in build
    assert "workflow_dispatch:" in build
    assert "pull_request:" in build
    assert 'paths:' in build
    assert "contents: read" in build
    assert "contents: write" not in build
    assert "Create Release and Upload Assets" not in build
    assert "Write version file" not in build
    assert "  release:" not in build

    assert 'workflows: ["Release Build"]' in publisher
    assert "workflow_id == 272537042" in publisher
    assert "EXPECTED_WORKFLOW_ID: '272537042'" in publisher
    assert "types: [completed]" in publisher
    assert "branches: [main]" in publisher
    assert "github.event.workflow_run.event == 'workflow_dispatch'" in publisher
    assert "github.event.workflow_run.head_branch == 'main'" in publisher
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in publisher
    assert "DEVELOPMENT_STAGE" in publisher
    assert '[[ "$stage" != "Stable" ]]' in publisher
    assert "publish_allowed == 'true'" in publisher
    assert "contents: write" in publisher
    assert "fetch-depth: 0" in publisher

def test_release_publisher_uses_canonical_version_file():
    root = BUILDER_PATH.parents[1]
    version = (root / "version.txt").read_text(encoding="utf-8").strip()
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "inputs:" not in build
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert "version.txt" in publisher
    assert 'echo "release_tag=v$version" >> "$GITHUB_OUTPUT"' in publisher
    assert "v1.0.0" not in publisher
    assert version == "1.0.0"

def test_release_version_is_read_from_checked_out_source_not_dispatch_input():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert build.count("Checkout exact event commit") == 4
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert publisher.count("ref: ${{ github.event.workflow_run.head_sha }}") == 2
    assert r'[[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]' in publisher
    assert 'version="$(sed -e' in publisher

def test_all_release_build_jobs_checkout_the_event_commit():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    lines = workflow.splitlines()

    for job_name in ("build-linux", "build-windows", "build-macos", "build-macos-cask"):
        start = lines.index(f"  {job_name}:")
        end = next(
            (index for index in range(start + 1, len(lines))
             if lines[index].startswith("  ") and not lines[index].startswith("    ")),
            len(lines),
        )
        job_lines = lines[start:end]
        checkout = job_lines.index("      - name: Checkout exact event commit")
        next_step = next(
            (index for index in range(checkout + 1, len(job_lines))
             if job_lines[index].startswith("      - name:")),
            len(job_lines),
        )
        checkout_block = "\n".join(job_lines[checkout:next_step])
        assert "ref: $" + "{{ github.sha }}" in checkout_block




def test_macos_release_disables_hnswlib_native_cpu_flag():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    macos_job = workflow.split("  build-macos:", 1)[1].split("\n  build-macos-cask:", 1)[0]
    install_step = macos_job.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
    assert "HNSWLIB_NO_NATIVE: ${{ matrix.architecture == 'x86_64' && '1' || '' }}" in install_step

def test_native_release_builds_use_platform_appropriate_cpu_torch_on_all_platforms():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    verifier = (root / "scripts" / "verify_cpu_release_build.py").read_text(encoding="utf-8")
    assert "torch.version.cuda is not None" in verifier
    assert 'name.startswith(("nvidia-", "cuda-"))' in verifier
    for job_name, next_job in (("build-linux", "build-windows"), ("build-windows", "build-macos"), ("build-macos", "build-macos-cask")):
        section = workflow.split(f"  {job_name}:", 1)[1].split(f"\n  {next_job}:", 1)[0]
        install = section.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
        assert "python scripts/verify_cpu_release_build.py" in install
        if job_name == "build-macos":
            assert "pip install torch --index-url" not in install
            assert "python -m pip install torch\n" in install
        else:
            assert "torch --index-url https://download.pytorch.org/whl/cpu" in install
        assert install.index("pip install torch") < install.index("pip install -r requirements.txt")

def test_release_workflow_uses_least_privilege_token_permissions():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    build_header = build.split("jobs:", 1)[0]
    publisher_header = publisher.split("jobs:", 1)[0]
    assert "permissions:\n  contents: read" in build_header
    assert "contents: write" not in build
    assert "permissions:\n  contents: read" in publisher_header
    assert "contents: write" not in publisher_header
    assert "rpm_files=(release-dist/*.rpm)" in publisher
    assert "arch_files=(release-dist/*.pkg.tar.zst)" in publisher
    assert 'check_release_group "RPM package"' in publisher
    assert 'check_release_group "Arch package"' in publisher

    validator = publisher.split("  validate-source:", 1)[1].split("\n  publish-release:", 1)[0]
    publisher_job = publisher.split("  publish-release:", 1)[1]
    assert "permissions:\n      contents: read" in validator
    assert "permissions:\n      actions: read\n      contents: write" in publisher_job
    assert "contents: write" not in validator
    assert "*.rpm" in publisher_job
    assert "*.pkg.tar.zst" in publisher_job

def test_release_workflow_generates_and_publishes_platform_audit_reports():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_assets = publish_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]

    assert build.count('"cyclonedx-bom==9.0.2" "pip-licenses==6.0.2"') == 3
    assert build.count('TARGET_PYTHON="$(python -c \'import sys; print(sys.executable)\')"') == 3
    assert build.count("--gather-license-texts") == 3
    assert build.count("--with-license-files --with-notices --with-notice-files --with-urls --with-authors --without-paths") == 3

    for platform in ("linux", "windows"):
        sbom = f"build-environment-{platform}.sbom.cdx.json"
        freeze = f"build-environment-{platform}.freeze.txt"
        licenses = f"third-party-licenses-{platform}.json"
        assert f"Generate {platform} build-environment SBOM and license report" in build
        assert f"dist/{sbom}" in build
        assert f"dist/{freeze}" in build
        assert f"dist/{licenses}" in build
        assert f"release-dist/{sbom}" in publish_job
        assert f"release-dist/{freeze}" in publish_job
        assert f"release-dist/{licenses}" in publish_job
        assert sbom in release_assets
        assert freeze in release_assets
        assert licenses in release_assets

    macos_reports = [
        "build-environment-macos-amd64.sbom.cdx.json",
        "build-environment-macos-amd64.freeze.txt",
        "third-party-licenses-macos-amd64.json",
        "build-environment-macos-arm64.sbom.cdx.json",
        "build-environment-macos-arm64.freeze.txt",
        "third-party-licenses-macos-arm64.json",
    ]
    for report in macos_reports:
        assert f"release-dist/{report}" in publish_job
        assert report in release_assets
        assert f"dist/{report}" in build

    linux = build.split("  build-linux:", 1)[1].split("  build-windows:", 1)[0]
    windows = build.split("  build-windows:", 1)[1].split("  build-macos:", 1)[0]
    macos = build.split("  build-macos:", 1)[1].split("  build-macos-cask:", 1)[0]
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build RPM Spec & PKGBUILD")
    assert linux.index("Build RPM Spec & PKGBUILD") < linux.index("Verify Debian and RPM install, upgrade, and removal")
    assert linux.index("Verify Debian and RPM install, upgrade, and removal") < linux.index("Build and verify Arch package install, upgrade, and removal")
    assert "dist/*.rpm" in linux and "dist/*.pkg.tar.zst" in linux
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build Debian Package")
    assert windows.index("Generate windows build-environment SBOM and license report") < windows.index("Build Windows Installer")
    assert macos.index("Generate macOS build-environment SBOM and license report") < macos.index("Build native macOS package")

def test_release_tag_is_bound_to_the_exact_main_build_commit():
    root = BUILDER_PATH.parents[1]
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_action = publish_job.split("      - name: Create Release and Upload Assets", 1)[1]

    checkout = publish_job.split("      - name: Checkout exact release source commit", 1)[1].split(
        "      - name: Download Linux Artifacts", 1
    )[0]
    assert "actions/checkout@" in checkout
    assert "ref: ${{ github.event.workflow_run.head_sha }}" in checkout
    assert "persist-credentials: true" in checkout
    assert "fetch-depth: 0" in checkout
    assert "Verify release source commit and tag" in publish_job
    assert 'RELEASE_REF: refs/heads/${{ github.event.workflow_run.head_branch }}' in publish_job
    assert 'RELEASE_SHA: ${{ github.event.workflow_run.head_sha }}' in publish_job
    assert 'RELEASE_TAG: ${{ needs.validate-source.outputs.release_tag }}' in publish_job
    assert 'if [[ "$RELEASE_REF" != "refs/heads/main" ]]' in publish_job
    assert 'if [[ ! "$RELEASE_TAG" =~ ^v[0-9]+\\.[0-9]+\\.[0-9]+$ ]]' in publish_job
    assert 'git ls-remote "$REPOSITORY_URL" "${tag_ref}^{}"' in publish_job
    assert 'existing_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'git push origin "$RELEASE_SHA:$tag_ref"' in publish_job
    assert 'actual_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'target_commitish: ${{ github.event.workflow_run.head_sha }}' in release_action
    assert 'tag_name: ${{ needs.validate-source.outputs.release_tag }}' in release_action

` in script
    assert String.raw`$outFilePattern = '(?m)^OutFile "ocbrain-[^"]+-setup\.exe"\r?    assert '$upgradeVersion = "$version.1"' in script
    assert "ocbrain_installer_upgrade.nsi" in script and "makensis.exe" in script
    assert "LOCALAPPDATA" in script and ".f08-package-lifecycle-sentinel" in script
    assert "verify_windows_installer_lifecycle.ps1" in workflow

def test_linux_package_lifecycle_sentinel_requires_content_identity(tmp_path):
    marker = tmp_path / ".f08-package-lifecycle-sentinel"
    marker.write_text(LINUX_LIFECYCLE.SENTINEL_CONTENT, encoding="utf-8")

    LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.write_text("modified user state\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sentinel was modified"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.unlink()
    with pytest.raises(RuntimeError, match="sentinel was removed"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)


def test_linux_native_package_lifecycle_verifiers_cover_install_upgrade_and_removal():
    root = BUILDER_PATH.parents[1]
    deb_rpm = (root / "scripts" / "verify_linux_package_lifecycle.py").read_text(encoding="utf-8")
    arch = (root / "scripts" / "build_and_verify_arch_package.sh").read_text(encoding="utf-8")
    assert '"dpkg", "-i"' in deb_rpm
    assert '"dpkg", "--purge"' in deb_rpm
    assert '"rpm", "-U"' in deb_rpm
    assert '"rpm", "-e"' in deb_rpm
    assert "makepkg --noconfirm" in arch
    assert "pacman -U --noconfirm" in arch
    assert "pacman -R --noconfirm ocbrain" in arch
    assert "docker run --rm -i --platform linux/amd64" in arch
    assert "--entrypoint /usr/bin/bash" in arch
    assert "Refusing to alter pre-existing Arch user state" in arch
    assert "printf '%s\\n' 'preserve this user state'" in arch
    assert ".f08-package-lifecycle-sentinel" in deb_rpm and ".f08-package-lifecycle-sentinel" in arch

def test_debian_installer_falls_back_when_apt_metadata_refresh_fails():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^install_deb\(\) \{\n.*?^\}", source)
    assert match is not None, "could not extract install_deb() for the fallback test"
    function_body = match.group(0)

    for failed_update in (1, 2):
        harness = f"""
set -euo pipefail
APT_REPO="https://apt.invalid/ocbrain"
GPG_KEY_URL="https://keys.invalid/ocbrain.gpg"
FAIL_UPDATE={failed_update}
UPDATE_COUNT=0

info() {{ :; }}
ok() {{ :; }}
warn() {{ printf 'WARN:%s\\n' "$*"; }}
curl() {{ printf 'fixture-key'; }}
install_pip() {{ printf 'PIP_FALLBACK\\n'; }}
_post_install_linux() {{ printf 'POST_INSTALL\\n'; }}

sudo() {{
    if [[ "$1" == "apt-get" && "$2" == "update" ]]; then
        UPDATE_COUNT=$((UPDATE_COUNT + 1))
        if [[ "$UPDATE_COUNT" -eq "$FAIL_UPDATE" ]]; then return 42; fi
        return 0
    fi
    if [[ "$1" == "apt-get" && "$2" == "install" ]]; then return 0; fi
    if [[ "$1" == "gpg" || "$1" == "tee" ]]; then cat >/dev/null; return 0; fi
    if [[ "$1" == "rm" ]]; then printf 'REMOVED_APT_SOURCE\\n'; return 0; fi
    printf 'unexpected sudo command: %s\\n' "$*" >&2
    return 2
}}

{function_body}
install_deb
"""
        result = subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", harness],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "PIP_FALLBACK" in result.stdout
        assert "POST_INSTALL" in result.stdout
        if failed_update == 2:
            assert "REMOVED_APT_SOURCE" in result.stdout


def test_install_sh_apt_host_matches_gpg_host():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    apt_match = re.search(r'^APT_REPO="([^"]+)"', source, re.MULTILINE)
    gpg_match = re.search(r'^GPG_KEY_URL="([^"]+)"', source, re.MULTILINE)
    assert apt_match and gpg_match
    apt_host = apt_match.group(1).split("/")[2]
    gpg_host = gpg_match.group(1).split("/")[2]
    assert apt_host == gpg_host, f"APT host {apt_host} != GPG host {gpg_host}"


def test_install_sh_check_python_accepts_python4(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^check_python\(\) \{\n.*?^\}", source)
    assert match is not None
    function_body = match.group(0)

    harness = f"""
ok() {{ :; }}
die() {{ echo "DIE:$*" >&2; return 1; }}
{function_body}
check_python
"""
    # Python 3.14 should pass (>= 3.11).
    result = subprocess.run(
        ["bash", "-e", "-c", harness],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_install_sh_version_fallback_is_not_stale():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert '|| echo "2.0.0"' not in source, "install.sh still has stale 2.0.0 fallback"
    assert '|| echo "1.0.0"' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source


def test_install_sh_copr_slug_uses_github_repo():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'dnf copr enable -y "$GITHUB_REPO"' in source
    assert '${GITHUB_REPO/\\//\\/}' not in source


def test_install_sh_macos_uses_versioned_release_cask():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'YOUR_USERNAME/ocbrain' not in source
    assert 'local cask_url="https://github.com/${GITHUB_REPO}/releases/download/v${VERSION}/ocbrain.rb"' in source
    assert 'brew install --cask "$cask_url"' in source
    assert 'brew tap "1h0lde4/ocbrain-v4.1"' not in source



@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="macOS installer fixture requires bash")
def test_install_sh_macos_uses_package_launchagent_for_cask_and_absolute_path_for_pip(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    start = source.index("install_macos() {")
    end = source.index("\n}", start) + 2
    function = source[start:end]

    cask_success = function.index('ok "Installed via the versioned Homebrew Cask"')
    cask_return = function.index("return", cask_success)
    fallback = function.index('warn "Versioned Homebrew Cask is not published')
    assert cask_success < cask_return < fallback
    assert "The macOS package installs its own LaunchAgent" in function
    assert 'service_executable="$(command -v ocbrain-start || true)"' in function
    assert 'if [[ -z "$service_executable" ]]' in function
    assert '"ProgramArguments": [executable]' in function
    assert 'launchctl bootstrap "gui/$(id -u)" "$plist"' in function
    assert "launchctl bootout" in function
    assert '<array><string>ocbrain-start</string></array>' not in function

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    service = fake_bin / "ocbrain-start"
    service.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    service.chmod(0o755)

    def run_install(case, *, cask_succeeds):
        home = tmp_path / case
        home.mkdir()
        launch_log = home / "launchctl.log"
        if not cask_succeeds:
            legacy_dir = home / "Library" / "LaunchAgents"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "io.ocbrain.plist").write_text(
                '<plist><dict><key>Label</key><string>io.ocbrain</string>'
                '<key>ProgramArguments</key><array><string>ocbrain-start</string></array>'
                '</dict></plist>',
                encoding="utf-8",
            )
        harness = f"""
VERSION="9.8.7"
ok() {{ :; }}
warn() {{ :; }}
info() {{ :; }}
brew() {{ return {0 if cask_succeeds else 1}; }}
install_pip() {{ :; }}
launchctl() {{ printf '%s\\n' "$*" >> "$LAUNCHCTL_LOG"; return 0; }}
{function}
install_macos
"""
        return subprocess.run(
            ["bash", "-e", "-c", harness],
            cwd=home,
            env={
                **os.environ,
                "HOME": str(home),
                "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
                "LAUNCHCTL_LOG": str(launch_log),
            },
            capture_output=True,
            text=True,
            check=False,
        ), home, launch_log

    cask, cask_home, _ = run_install("cask", cask_succeeds=True)
    assert cask.returncode == 0, cask.stderr
    assert not (cask_home / "Library" / "LaunchAgents" / "io.ocbrain.plist").exists()

    fallback, fallback_home, launch_log = run_install("pip", cask_succeeds=False)
    assert fallback.returncode == 0, fallback.stderr
    plist_path = fallback_home / "Library" / "LaunchAgents" / "io.ocbrain.plist"
    assert plist_path.is_file()
    import plistlib
    with plist_path.open("rb") as stream:
        plist = plistlib.load(stream)
    assert plist["Label"] == "io.ocbrain"
    assert plist["ProgramArguments"] == [str(service)]
    launch_commands = launch_log.read_text(encoding="utf-8")
    assert "bootout gui/" in launch_commands
    assert "bootstrap gui/" in launch_commands

def test_install_sh_banner_version_is_dynamic():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'v${VERSION}' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source
    assert "version.txt" not in source


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="stdin installer regression requires bash")
def test_install_sh_from_stdin_uses_latest_release_version_without_source_checkout(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    # Override platform detection so the stdin execution is portable across CI runners.
    original_source = source
    source = source.replace('\nmain "$@"', '\ndetect_os() { echo "macos"; }\nmain "$@"')
    assert source != original_source
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    brew_log = tmp_path / "brew.log"

    curl = fake_bin / "curl"
    curl.write_text(
        """#!/bin/sh
echo '{"tag_name":"v9.8.7"}'
""",
        encoding="utf-8",
    )
    curl.chmod(0o755)

    brew = fake_bin / "brew"
    brew.write_text(
        """#!/bin/sh
printf '%s\\n' "$*" >> "$BREW_LOG"
""",
        encoding="utf-8",
    )
    brew.chmod(0o755)

    ollama = fake_bin / "ollama"
    ollama.write_text(
        """#!/bin/sh
if [ "$1" = list ]; then echo 'NAME ID SIZE MODIFIED'; echo 'mistral:latest'; fi
exit 0
""",
        encoding="utf-8",
    )
    ollama.chmod(0o755)

    result = subprocess.run(
        ["bash", "-s"],
        input=source,
        cwd=tmp_path,
        env={
            **os.environ,
            "OSTYPE": "darwin",
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "BREW_LOG": str(brew_log),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "version.txt").exists()
    assert "Installer  v9.8.7" in result.stdout
    invocation = brew_log.read_text(encoding="utf-8")
    assert "install --cask https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain.rb" in invocation


def test_tray_helpers_import_without_a_gui_display():
    root = BUILDER_PATH.parents[1]
    env = os.environ.copy()
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from interface import tray; assert callable(tray._ui_url)",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_release_requires_desktop_assets_without_android_deliverables(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    release_job = workflow.split("  publish-release:", 1)[1]

    assert "Verify required release assets" in release_job
    assert "check_release_group()" in release_job
    assert "path: ${{ runner.temp }}/release-dist" in release_job
    assert 'cd "$RUNNER_TEMP"' in release_job
    assert 'python3 "$GITHUB_WORKSPACE/scripts/verify_release_assets.py" release-dist' in release_job
    assert "path: release-dist" not in release_job
    for required in (
        "release-dist/ocbrain-linux-amd64",
        "release-dist/ocbrain-windows-amd64.exe",
        "release-dist/ocbrain-macos-amd64",
        "release-dist/ocbrain-start-macos-amd64",
        "release-dist/ocbrain-macos-arm64",
        "release-dist/ocbrain-start-macos-arm64",
        "release-dist/ocbrain-macos-amd64.pkg",
        "release-dist/ocbrain-macos-arm64.pkg",
        "release-dist/LICENSE",
        "release-dist/NOTICE",
        "release-dist/PKGBUILD",
        "release-dist/*.deb",
        "release-dist/*.spec",
        "release-dist/ocbrain-*-setup.exe",
        "release-dist/*.pkg",
        "release-dist/*.rb",
        "release-dist/build-environment-linux.sbom.cdx.json",
        "release-dist/build-environment-linux.freeze.txt",
        "release-dist/third-party-licenses-linux.json",
        "release-dist/build-environment-windows.sbom.cdx.json",
        "release-dist/build-environment-windows.freeze.txt",
        "release-dist/third-party-licenses-windows.json",
        "release-dist/build-environment-macos-amd64.sbom.cdx.json",
        "release-dist/build-environment-macos-amd64.freeze.txt",
        "release-dist/third-party-licenses-macos-amd64.json",
        "release-dist/build-environment-macos-arm64.sbom.cdx.json",
        "release-dist/build-environment-macos-arm64.freeze.txt",
        "release-dist/third-party-licenses-macos-arm64.json",
    ):
        assert required in release_job, f"release preflight omits required asset: {required}"

    build_workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "build-android" not in build_workflow
    assert "android-artifacts" not in release_job
    assert "Download Android Artifacts" not in release_job
    assert "ocbrain-android-termux.tar.gz" not in release_job
    assert "fail_on_unmatched_files: true" in release_job

    upload_files = release_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]
    assert "working_directory: ${{ runner.temp }}/release-dist" in release_job
    assert "ocbrain-windows-amd64.exe" in upload_files
    assert "ocbrain-*-setup.exe" in upload_files
    assert "release-dist/*.exe" not in upload_files

    step_start = release_job.index("      - name: Verify required release assets")
    run_start = release_job.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = release_job.index("\n      - name: Verify release source commit and tag", run_start)
    raw_script = release_job[run_start:run_end].splitlines()
    # The report-shape validation is covered by dedicated script tests; keep the
    # preflight simulation focused on the asset-presence and group checks.
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_script
        if "verify_release_assets.py" not in line
    )

    def run_preflight(case, omit=()):
        case_root = tmp_path / case
        release_dir = case_root / "release-dist"
        release_dir.mkdir(parents=True)
        asset_names = (
            "ocbrain-linux-amd64",
            "ocbrain-start-linux-amd64",
            "ocbrain-windows-amd64.exe",
            "ocbrain-start-windows-amd64.exe",
            "ocbrain-macos-amd64",
            "ocbrain-start-macos-amd64",
            "ocbrain-macos-arm64",
            "ocbrain-start-macos-arm64",
            "ocbrain-macos-amd64.pkg",
            "ocbrain-macos-arm64.pkg",
            "LICENSE",
            "NOTICE",
            "PKGBUILD",
            "ocbrain_1.0.0_amd64.deb",
            "ocbrain-1.0.0-1.x86_64.rpm",
            "ocbrain.spec",
            "ocbrain-1.0.0-1-x86_64.pkg.tar.zst",
            "ocbrain-1.0.0-setup.exe",
            "ocbrain.rb",
            "build-environment-linux.sbom.cdx.json",
            "build-environment-linux.freeze.txt",
            "third-party-licenses-linux.json",
            "build-environment-windows.sbom.cdx.json",
            "build-environment-windows.freeze.txt",
            "third-party-licenses-windows.json",
            "build-environment-macos-amd64.sbom.cdx.json",
            "build-environment-macos-amd64.freeze.txt",
            "third-party-licenses-macos-amd64.json",
            "build-environment-macos-arm64.sbom.cdx.json",
            "build-environment-macos-arm64.freeze.txt",
            "third-party-licenses-macos-arm64.json",
        )
        for asset in asset_names:
            if asset not in omit:
                (release_dir / asset).write_bytes(b"fixture")
        return subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", shell_script],
            cwd=case_root,
            env={**os.environ, "RUNNER_TEMP": str(case_root)},
            capture_output=True,
            text=True,
            check=False,
        )

    all_present = run_preflight("all-present")
    assert all_present.returncode == 0, all_present.stderr

    missing_arm64_pkg = run_preflight("missing-macos-arm64-pkg", omit=("ocbrain-macos-arm64.pkg",))
    assert missing_arm64_pkg.returncode != 0
    assert "Required release asset missing or empty" in missing_arm64_pkg.stdout

    missing_rpm = run_preflight("missing-rpm", omit=("ocbrain-1.0.0-1.x86_64.rpm",))
    assert missing_rpm.returncode != 0
    assert "Required release asset group is empty: RPM package" in missing_rpm.stdout

    missing_arch = run_preflight("missing-arch", omit=("ocbrain-1.0.0-1-x86_64.pkg.tar.zst",))
    assert missing_arch.returncode != 0
    assert "Required release asset group is empty: Arch package" in missing_arch.stdout

    missing_windows = run_preflight("missing-windows", omit=("ocbrain-windows-amd64.exe",))
    assert missing_windows.returncode != 0
    assert "Required release asset missing or empty" in missing_windows.stdout

    missing_setup = run_preflight("missing-nsis", omit=("ocbrain-1.0.0-setup.exe",))
    assert missing_setup.returncode != 0
    assert "Required release asset group is empty: Windows NSIS installer" in missing_setup.stdout


def test_release_asset_verifier_requires_both_macos_architecture_reports(tmp_path):
    root = BUILDER_PATH.parents[1]
    release_dir = tmp_path / "release"
    release_dir.mkdir()

    report_targets = ["linux", "windows", "macos-amd64", "macos-arm64"]
    for target in report_targets:
        (release_dir / f"build-environment-{target}.sbom.cdx.json").write_text(
            json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "fixture"}]}),
            encoding="utf-8",
        )
        (release_dir / f"build-environment-{target}.freeze.txt").write_text(
            "fixture==1.0\n", encoding="utf-8"
        )
        (release_dir / f"third-party-licenses-{target}.json").write_text(
            json.dumps([{
                "Name": "fixture", "Version": "1.0", "License": "MIT",
                "LicenseTexts": ["MIT fixture license text"],
            }]),
            encoding="utf-8",
        )

    script = root / "scripts" / "verify_release_assets.py"
    valid = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert valid.returncode == 0, valid.stderr

    (release_dir / "third-party-licenses-macos-arm64.json").unlink()
    missing_arm = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert missing_arm.returncode != 0
    assert "third-party-licenses-macos-arm64.json" in missing_arm.stderr


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="release guard fixture requires bash")
def test_release_tag_guard_creates_and_verifies_exact_remote_commit(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    step_start = workflow.index("      - name: Verify release source commit and tag")
    run_start = workflow.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = workflow.index("\n      - name: Create Release and Upload Assets", run_start)
    raw_lines = workflow[run_start:run_end].splitlines()
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_lines
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_TAG_STATE"])
mode = os.environ.get("FAKE_TAG_MODE", "none")
log = pathlib.Path(os.environ["FAKE_GIT_LOG"])
with log.open("a", encoding="utf-8") as stream:
    stream.write(" ".join(sys.argv[1:]) + "\\n")

if sys.argv[1] == "ls-remote":
    ref = sys.argv[-1]
    if state.exists():
        sha, kind = state.read_text(encoding="utf-8").splitlines()
        if ref.endswith("^{}"):
            if kind == "annotated":
                print(sha, ref, sep="\\t")
        elif kind == "lightweight":
            print(sha, ref, sep="\\t")
    raise SystemExit(0)

if sys.argv[1] == "push":
    source_sha = sys.argv[-1].split(":", 1)[0]
    if mode == "race":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nrace\\n", encoding="utf-8")
        raise SystemExit(1)
    if mode == "wrong-after-push":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nlightweight\\n", encoding="utf-8")
        raise SystemExit(0)
    if state.exists():
        raise SystemExit(1)
    state.write_text(source_sha + "\\nlightweight\\n", encoding="utf-8")
    raise SystemExit(0)

raise SystemExit(2)
""",
        encoding="utf-8",
    )
    fake_git.chmod(0o755)

    build_sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    other_sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    def run_guard(name, *, mode="none", initial=None, ref="refs/heads/main", tag="v2.1.1"):
        case = tmp_path / name
        case.mkdir()
        state = case / "tag.state"
        log = case / "git.log"
        if initial is not None:
            state.write_text(initial[0] + "\n" + initial[1] + "\n", encoding="utf-8")
        env = {
            **os.environ,
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_TAG_STATE": str(state),
            "FAKE_GIT_LOG": str(log),
            "FAKE_TAG_MODE": mode,
            "REPOSITORY_URL": "https://github.com/example/ocbrain.git",
            "RELEASE_REF": ref,
            "RELEASE_SHA": build_sha,
            "RELEASE_TAG": tag,
        }
        result = subprocess.run(
            ["bash", "-e", "-c", shell_script],
            cwd=case,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return result, state, log

    created, state, log = run_guard("create-missing")
    assert created.returncode == 0, created.stderr
    assert state.read_text(encoding="utf-8").splitlines() == [build_sha, "lightweight"]
    assert "push origin" in log.read_text(encoding="utf-8")

    for kind in ("lightweight", "annotated"):
        reused, state, log = run_guard(f"reuse-{kind}", initial=(build_sha, kind))
        assert reused.returncode == 0, reused.stderr
        assert " push " not in f" {log.read_text(encoding='utf-8')} "

    mismatch, _, _ = run_guard("mismatch", initial=(other_sha, "lightweight"))
    assert mismatch.returncode != 0
    assert "already points to" in mismatch.stdout

    non_main, _, log = run_guard("non-main", ref="refs/heads/release")
    assert non_main.returncode != 0
    assert not log.exists()

    prerelease, _, log = run_guard("prerelease", tag="v2.1.1-rc.1")
    assert prerelease.returncode != 0
    assert not log.exists()

    unprefixed, _, log = run_guard("unprefixed", tag="2.1.1")
    assert unprefixed.returncode != 0
    assert not log.exists()

    race, state, _ = run_guard("concurrent-create-race", mode="race")
    assert race.returncode != 0
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

    wrong_after_push, state, _ = run_guard("wrong-after-push", mode="wrong-after-push")
    assert wrong_after_push.returncode != 0
    assert "resolved to" in wrong_after_push.stdout
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

def test_release_tag_guard_uses_shell_newlines_for_remote_ref_parsing():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    guard = workflow.split("      - name: Verify release source commit and tag", 1)[1]
    guard = guard.split("      - name: Create Release and Upload Assets", 1)[0]

    # A literal backslash-n in printf output would become part of the commit SHA
    # and make the exact-ref comparison fail for every existing or newly-created tag.
    assert "printf '%s\\\\n'" not in guard
    assert guard.count("printf '%s\\n'") == 4


def test_builder_requires_a_nonempty_canonical_version_file(tmp_path):
    missing = tmp_path / "missing-version.txt"
    with pytest.raises(FileNotFoundError, match="version file is missing"):
        BUILDER.read_project_version(missing)

    empty = tmp_path / "empty-version.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="version file is empty"):
        BUILDER.read_project_version(empty)

    valid = tmp_path / "version.txt"
    valid.write_text("2.1.1", encoding="utf-8")
    assert BUILDER.read_project_version(valid) == "2.1.1"


def test_setup_installer_fails_closed_when_version_file_is_missing_or_empty(tmp_path):
    source = (BUILDER_PATH.parents[1] / "setup.sh").read_text(encoding="utf-8")
    start = source.index("step_project() {")
    end = source.index(chr(10) + "}", start) + 2
    function_body = source[start:end]

    harness = f"""
die() {{ printf 'DIE:%s\\\\n' "$*" >&2; return 1; }}
pip_install() {{ printf 'PIP_INSTALL\\\\n'; return 0; }}
{function_body}
step_project
"""
    missing = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode != 0
    assert "version.txt is missing or empty" in missing.stderr
    assert "PIP_INSTALL" not in missing.stdout

    (tmp_path / "version.txt").write_text("  ", encoding="utf-8")
    empty = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert empty.returncode != 0
    assert "version.txt is missing or empty" in empty.stderr
    assert "PIP_INSTALL" not in empty.stdout

    (tmp_path / "version.txt").write_text("2.1.1\\n", encoding="utf-8")
    valid = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert valid.returncode == 0, valid.stderr
    assert "PIP_INSTALL" in valid.stdout


def test_project_version_and_stage_are_formalized_as_pre_alpha():
    root = BUILDER_PATH.parents[1]
    assert (root / "version.txt").read_text(encoding="utf-8").strip() == "1.0.0"
    assert (root / "DEVELOPMENT_STAGE").read_text(encoding="utf-8").strip() == "Pre-Alpha"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "Development Status :: 2 - Pre-Alpha" in project["project"]["classifiers"]
    assert "Development Status :: 4 - Beta" not in project["project"]["classifiers"]


def test_release_build_and_publisher_have_separate_trust_boundaries():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "name: Release Build" in build
    assert "workflow_dispatch:" in build
    assert "pull_request:" in build
    assert 'paths:' in build
    assert "contents: read" in build
    assert "contents: write" not in build
    assert "Create Release and Upload Assets" not in build
    assert "Write version file" not in build
    assert "  release:" not in build

    assert 'workflows: ["Release Build"]' in publisher
    assert "workflow_id == 272537042" in publisher
    assert "EXPECTED_WORKFLOW_ID: '272537042'" in publisher
    assert "types: [completed]" in publisher
    assert "branches: [main]" in publisher
    assert "github.event.workflow_run.event == 'workflow_dispatch'" in publisher
    assert "github.event.workflow_run.head_branch == 'main'" in publisher
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in publisher
    assert "DEVELOPMENT_STAGE" in publisher
    assert '[[ "$stage" != "Stable" ]]' in publisher
    assert "publish_allowed == 'true'" in publisher
    assert "contents: write" in publisher
    assert "fetch-depth: 0" in publisher

def test_release_publisher_uses_canonical_version_file():
    root = BUILDER_PATH.parents[1]
    version = (root / "version.txt").read_text(encoding="utf-8").strip()
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "inputs:" not in build
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert "version.txt" in publisher
    assert 'echo "release_tag=v$version" >> "$GITHUB_OUTPUT"' in publisher
    assert "v1.0.0" not in publisher
    assert version == "1.0.0"

def test_release_version_is_read_from_checked_out_source_not_dispatch_input():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert build.count("Checkout exact event commit") == 4
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert publisher.count("ref: ${{ github.event.workflow_run.head_sha }}") == 2
    assert r'[[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]' in publisher
    assert 'version="$(sed -e' in publisher

def test_all_release_build_jobs_checkout_the_event_commit():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    lines = workflow.splitlines()

    for job_name in ("build-linux", "build-windows", "build-macos", "build-macos-cask"):
        start = lines.index(f"  {job_name}:")
        end = next(
            (index for index in range(start + 1, len(lines))
             if lines[index].startswith("  ") and not lines[index].startswith("    ")),
            len(lines),
        )
        job_lines = lines[start:end]
        checkout = job_lines.index("      - name: Checkout exact event commit")
        next_step = next(
            (index for index in range(checkout + 1, len(job_lines))
             if job_lines[index].startswith("      - name:")),
            len(job_lines),
        )
        checkout_block = "\n".join(job_lines[checkout:next_step])
        assert "ref: $" + "{{ github.sha }}" in checkout_block




def test_macos_release_disables_hnswlib_native_cpu_flag():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    macos_job = workflow.split("  build-macos:", 1)[1].split("\n  build-macos-cask:", 1)[0]
    install_step = macos_job.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
    assert "HNSWLIB_NO_NATIVE: ${{ matrix.architecture == 'x86_64' && '1' || '' }}" in install_step

def test_native_release_builds_use_platform_appropriate_cpu_torch_on_all_platforms():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    verifier = (root / "scripts" / "verify_cpu_release_build.py").read_text(encoding="utf-8")
    assert "torch.version.cuda is not None" in verifier
    assert 'name.startswith(("nvidia-", "cuda-"))' in verifier
    for job_name, next_job in (("build-linux", "build-windows"), ("build-windows", "build-macos"), ("build-macos", "build-macos-cask")):
        section = workflow.split(f"  {job_name}:", 1)[1].split(f"\n  {next_job}:", 1)[0]
        install = section.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
        assert "python scripts/verify_cpu_release_build.py" in install
        if job_name == "build-macos":
            assert "pip install torch --index-url" not in install
            assert "python -m pip install torch\n" in install
        else:
            assert "torch --index-url https://download.pytorch.org/whl/cpu" in install
        assert install.index("pip install torch") < install.index("pip install -r requirements.txt")

def test_release_workflow_uses_least_privilege_token_permissions():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    build_header = build.split("jobs:", 1)[0]
    publisher_header = publisher.split("jobs:", 1)[0]
    assert "permissions:\n  contents: read" in build_header
    assert "contents: write" not in build
    assert "permissions:\n  contents: read" in publisher_header
    assert "contents: write" not in publisher_header
    assert "rpm_files=(release-dist/*.rpm)" in publisher
    assert "arch_files=(release-dist/*.pkg.tar.zst)" in publisher
    assert 'check_release_group "RPM package"' in publisher
    assert 'check_release_group "Arch package"' in publisher

    validator = publisher.split("  validate-source:", 1)[1].split("\n  publish-release:", 1)[0]
    publisher_job = publisher.split("  publish-release:", 1)[1]
    assert "permissions:\n      contents: read" in validator
    assert "permissions:\n      actions: read\n      contents: write" in publisher_job
    assert "contents: write" not in validator
    assert "*.rpm" in publisher_job
    assert "*.pkg.tar.zst" in publisher_job

def test_release_workflow_generates_and_publishes_platform_audit_reports():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_assets = publish_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]

    assert build.count('"cyclonedx-bom==9.0.2" "pip-licenses==6.0.2"') == 3
    assert build.count('TARGET_PYTHON="$(python -c \'import sys; print(sys.executable)\')"') == 3
    assert build.count("--gather-license-texts") == 3
    assert build.count("--with-license-files --with-notices --with-notice-files --with-urls --with-authors --without-paths") == 3

    for platform in ("linux", "windows"):
        sbom = f"build-environment-{platform}.sbom.cdx.json"
        freeze = f"build-environment-{platform}.freeze.txt"
        licenses = f"third-party-licenses-{platform}.json"
        assert f"Generate {platform} build-environment SBOM and license report" in build
        assert f"dist/{sbom}" in build
        assert f"dist/{freeze}" in build
        assert f"dist/{licenses}" in build
        assert f"release-dist/{sbom}" in publish_job
        assert f"release-dist/{freeze}" in publish_job
        assert f"release-dist/{licenses}" in publish_job
        assert sbom in release_assets
        assert freeze in release_assets
        assert licenses in release_assets

    macos_reports = [
        "build-environment-macos-amd64.sbom.cdx.json",
        "build-environment-macos-amd64.freeze.txt",
        "third-party-licenses-macos-amd64.json",
        "build-environment-macos-arm64.sbom.cdx.json",
        "build-environment-macos-arm64.freeze.txt",
        "third-party-licenses-macos-arm64.json",
    ]
    for report in macos_reports:
        assert f"release-dist/{report}" in publish_job
        assert report in release_assets
        assert f"dist/{report}" in build

    linux = build.split("  build-linux:", 1)[1].split("  build-windows:", 1)[0]
    windows = build.split("  build-windows:", 1)[1].split("  build-macos:", 1)[0]
    macos = build.split("  build-macos:", 1)[1].split("  build-macos-cask:", 1)[0]
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build RPM Spec & PKGBUILD")
    assert linux.index("Build RPM Spec & PKGBUILD") < linux.index("Verify Debian and RPM install, upgrade, and removal")
    assert linux.index("Verify Debian and RPM install, upgrade, and removal") < linux.index("Build and verify Arch package install, upgrade, and removal")
    assert "dist/*.rpm" in linux and "dist/*.pkg.tar.zst" in linux
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build Debian Package")
    assert windows.index("Generate windows build-environment SBOM and license report") < windows.index("Build Windows Installer")
    assert macos.index("Generate macOS build-environment SBOM and license report") < macos.index("Build native macOS package")

def test_release_tag_is_bound_to_the_exact_main_build_commit():
    root = BUILDER_PATH.parents[1]
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_action = publish_job.split("      - name: Create Release and Upload Assets", 1)[1]

    checkout = publish_job.split("      - name: Checkout exact release source commit", 1)[1].split(
        "      - name: Download Linux Artifacts", 1
    )[0]
    assert "actions/checkout@" in checkout
    assert "ref: ${{ github.event.workflow_run.head_sha }}" in checkout
    assert "persist-credentials: true" in checkout
    assert "fetch-depth: 0" in checkout
    assert "Verify release source commit and tag" in publish_job
    assert 'RELEASE_REF: refs/heads/${{ github.event.workflow_run.head_branch }}' in publish_job
    assert 'RELEASE_SHA: ${{ github.event.workflow_run.head_sha }}' in publish_job
    assert 'RELEASE_TAG: ${{ needs.validate-source.outputs.release_tag }}' in publish_job
    assert 'if [[ "$RELEASE_REF" != "refs/heads/main" ]]' in publish_job
    assert 'if [[ ! "$RELEASE_TAG" =~ ^v[0-9]+\\.[0-9]+\\.[0-9]+$ ]]' in publish_job
    assert 'git ls-remote "$REPOSITORY_URL" "${tag_ref}^{}"' in publish_job
    assert 'existing_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'git push origin "$RELEASE_SHA:$tag_ref"' in publish_job
    assert 'actual_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'target_commitish: ${{ github.event.workflow_run.head_sha }}' in release_action
    assert 'tag_name: ${{ needs.validate-source.outputs.release_tag }}' in release_action

` in script
    assert '$upgradeVersion = "$version.1"' in script
    assert "ocbrain_installer_upgrade.nsi" in script and "makensis.exe" in script
    assert "LOCALAPPDATA" in script and ".f08-package-lifecycle-sentinel" in script
    assert "verify_windows_installer_lifecycle.ps1" in workflow

def test_linux_package_lifecycle_sentinel_requires_content_identity(tmp_path):
    marker = tmp_path / ".f08-package-lifecycle-sentinel"
    marker.write_text(LINUX_LIFECYCLE.SENTINEL_CONTENT, encoding="utf-8")

    LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.write_text("modified user state\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sentinel was modified"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)

    marker.unlink()
    with pytest.raises(RuntimeError, match="sentinel was removed"):
        LINUX_LIFECYCLE._assert_sentinel_preserved(marker)


def test_linux_native_package_lifecycle_verifiers_cover_install_upgrade_and_removal():
    root = BUILDER_PATH.parents[1]
    deb_rpm = (root / "scripts" / "verify_linux_package_lifecycle.py").read_text(encoding="utf-8")
    arch = (root / "scripts" / "build_and_verify_arch_package.sh").read_text(encoding="utf-8")
    assert '"dpkg", "-i"' in deb_rpm
    assert '"dpkg", "--purge"' in deb_rpm
    assert '"rpm", "-U"' in deb_rpm
    assert '"rpm", "-e"' in deb_rpm
    assert "makepkg --noconfirm" in arch
    assert "pacman -U --noconfirm" in arch
    assert "pacman -R --noconfirm ocbrain" in arch
    assert "docker run --rm -i --platform linux/amd64" in arch
    assert "--entrypoint /usr/bin/bash" in arch
    assert "Refusing to alter pre-existing Arch user state" in arch
    assert "printf '%s\\n' 'preserve this user state'" in arch
    assert ".f08-package-lifecycle-sentinel" in deb_rpm and ".f08-package-lifecycle-sentinel" in arch

def test_debian_installer_falls_back_when_apt_metadata_refresh_fails():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^install_deb\(\) \{\n.*?^\}", source)
    assert match is not None, "could not extract install_deb() for the fallback test"
    function_body = match.group(0)

    for failed_update in (1, 2):
        harness = f"""
set -euo pipefail
APT_REPO="https://apt.invalid/ocbrain"
GPG_KEY_URL="https://keys.invalid/ocbrain.gpg"
FAIL_UPDATE={failed_update}
UPDATE_COUNT=0

info() {{ :; }}
ok() {{ :; }}
warn() {{ printf 'WARN:%s\\n' "$*"; }}
curl() {{ printf 'fixture-key'; }}
install_pip() {{ printf 'PIP_FALLBACK\\n'; }}
_post_install_linux() {{ printf 'POST_INSTALL\\n'; }}

sudo() {{
    if [[ "$1" == "apt-get" && "$2" == "update" ]]; then
        UPDATE_COUNT=$((UPDATE_COUNT + 1))
        if [[ "$UPDATE_COUNT" -eq "$FAIL_UPDATE" ]]; then return 42; fi
        return 0
    fi
    if [[ "$1" == "apt-get" && "$2" == "install" ]]; then return 0; fi
    if [[ "$1" == "gpg" || "$1" == "tee" ]]; then cat >/dev/null; return 0; fi
    if [[ "$1" == "rm" ]]; then printf 'REMOVED_APT_SOURCE\\n'; return 0; fi
    printf 'unexpected sudo command: %s\\n' "$*" >&2
    return 2
}}

{function_body}
install_deb
"""
        result = subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", harness],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "PIP_FALLBACK" in result.stdout
        assert "POST_INSTALL" in result.stdout
        if failed_update == 2:
            assert "REMOVED_APT_SOURCE" in result.stdout


def test_install_sh_apt_host_matches_gpg_host():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    apt_match = re.search(r'^APT_REPO="([^"]+)"', source, re.MULTILINE)
    gpg_match = re.search(r'^GPG_KEY_URL="([^"]+)"', source, re.MULTILINE)
    assert apt_match and gpg_match
    apt_host = apt_match.group(1).split("/")[2]
    gpg_host = gpg_match.group(1).split("/")[2]
    assert apt_host == gpg_host, f"APT host {apt_host} != GPG host {gpg_host}"


def test_install_sh_check_python_accepts_python4(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^check_python\(\) \{\n.*?^\}", source)
    assert match is not None
    function_body = match.group(0)

    harness = f"""
ok() {{ :; }}
die() {{ echo "DIE:$*" >&2; return 1; }}
{function_body}
check_python
"""
    # Python 3.14 should pass (>= 3.11).
    result = subprocess.run(
        ["bash", "-e", "-c", harness],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_install_sh_version_fallback_is_not_stale():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert '|| echo "2.0.0"' not in source, "install.sh still has stale 2.0.0 fallback"
    assert '|| echo "1.0.0"' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source


def test_install_sh_copr_slug_uses_github_repo():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'dnf copr enable -y "$GITHUB_REPO"' in source
    assert '${GITHUB_REPO/\\//\\/}' not in source


def test_install_sh_macos_uses_versioned_release_cask():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'YOUR_USERNAME/ocbrain' not in source
    assert 'local cask_url="https://github.com/${GITHUB_REPO}/releases/download/v${VERSION}/ocbrain.rb"' in source
    assert 'brew install --cask "$cask_url"' in source
    assert 'brew tap "1h0lde4/ocbrain-v4.1"' not in source



@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="macOS installer fixture requires bash")
def test_install_sh_macos_uses_package_launchagent_for_cask_and_absolute_path_for_pip(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    start = source.index("install_macos() {")
    end = source.index("\n}", start) + 2
    function = source[start:end]

    cask_success = function.index('ok "Installed via the versioned Homebrew Cask"')
    cask_return = function.index("return", cask_success)
    fallback = function.index('warn "Versioned Homebrew Cask is not published')
    assert cask_success < cask_return < fallback
    assert "The macOS package installs its own LaunchAgent" in function
    assert 'service_executable="$(command -v ocbrain-start || true)"' in function
    assert 'if [[ -z "$service_executable" ]]' in function
    assert '"ProgramArguments": [executable]' in function
    assert 'launchctl bootstrap "gui/$(id -u)" "$plist"' in function
    assert "launchctl bootout" in function
    assert '<array><string>ocbrain-start</string></array>' not in function

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    service = fake_bin / "ocbrain-start"
    service.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    service.chmod(0o755)

    def run_install(case, *, cask_succeeds):
        home = tmp_path / case
        home.mkdir()
        launch_log = home / "launchctl.log"
        if not cask_succeeds:
            legacy_dir = home / "Library" / "LaunchAgents"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "io.ocbrain.plist").write_text(
                '<plist><dict><key>Label</key><string>io.ocbrain</string>'
                '<key>ProgramArguments</key><array><string>ocbrain-start</string></array>'
                '</dict></plist>',
                encoding="utf-8",
            )
        harness = f"""
VERSION="9.8.7"
ok() {{ :; }}
warn() {{ :; }}
info() {{ :; }}
brew() {{ return {0 if cask_succeeds else 1}; }}
install_pip() {{ :; }}
launchctl() {{ printf '%s\\n' "$*" >> "$LAUNCHCTL_LOG"; return 0; }}
{function}
install_macos
"""
        return subprocess.run(
            ["bash", "-e", "-c", harness],
            cwd=home,
            env={
                **os.environ,
                "HOME": str(home),
                "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
                "LAUNCHCTL_LOG": str(launch_log),
            },
            capture_output=True,
            text=True,
            check=False,
        ), home, launch_log

    cask, cask_home, _ = run_install("cask", cask_succeeds=True)
    assert cask.returncode == 0, cask.stderr
    assert not (cask_home / "Library" / "LaunchAgents" / "io.ocbrain.plist").exists()

    fallback, fallback_home, launch_log = run_install("pip", cask_succeeds=False)
    assert fallback.returncode == 0, fallback.stderr
    plist_path = fallback_home / "Library" / "LaunchAgents" / "io.ocbrain.plist"
    assert plist_path.is_file()
    import plistlib
    with plist_path.open("rb") as stream:
        plist = plistlib.load(stream)
    assert plist["Label"] == "io.ocbrain"
    assert plist["ProgramArguments"] == [str(service)]
    launch_commands = launch_log.read_text(encoding="utf-8")
    assert "bootout gui/" in launch_commands
    assert "bootstrap gui/" in launch_commands

def test_install_sh_banner_version_is_dynamic():
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    assert 'v${VERSION}' in source
    assert 'VERSION="$(get_latest_version)"' in source
    assert "INSTALLER_VERSION" not in source
    assert "version.txt" not in source


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="stdin installer regression requires bash")
def test_install_sh_from_stdin_uses_latest_release_version_without_source_checkout(tmp_path):
    source = (BUILDER_PATH.parents[1] / "install.sh").read_text(encoding="utf-8")
    # Override platform detection so the stdin execution is portable across CI runners.
    original_source = source
    source = source.replace('\nmain "$@"', '\ndetect_os() { echo "macos"; }\nmain "$@"')
    assert source != original_source
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    brew_log = tmp_path / "brew.log"

    curl = fake_bin / "curl"
    curl.write_text(
        """#!/bin/sh
echo '{"tag_name":"v9.8.7"}'
""",
        encoding="utf-8",
    )
    curl.chmod(0o755)

    brew = fake_bin / "brew"
    brew.write_text(
        """#!/bin/sh
printf '%s\\n' "$*" >> "$BREW_LOG"
""",
        encoding="utf-8",
    )
    brew.chmod(0o755)

    ollama = fake_bin / "ollama"
    ollama.write_text(
        """#!/bin/sh
if [ "$1" = list ]; then echo 'NAME ID SIZE MODIFIED'; echo 'mistral:latest'; fi
exit 0
""",
        encoding="utf-8",
    )
    ollama.chmod(0o755)

    result = subprocess.run(
        ["bash", "-s"],
        input=source,
        cwd=tmp_path,
        env={
            **os.environ,
            "OSTYPE": "darwin",
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "BREW_LOG": str(brew_log),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "version.txt").exists()
    assert "Installer  v9.8.7" in result.stdout
    invocation = brew_log.read_text(encoding="utf-8")
    assert "install --cask https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v9.8.7/ocbrain.rb" in invocation


def test_tray_helpers_import_without_a_gui_display():
    root = BUILDER_PATH.parents[1]
    env = os.environ.copy()
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from interface import tray; assert callable(tray._ui_url)",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_release_requires_desktop_assets_without_android_deliverables(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    release_job = workflow.split("  publish-release:", 1)[1]

    assert "Verify required release assets" in release_job
    assert "check_release_group()" in release_job
    assert "path: ${{ runner.temp }}/release-dist" in release_job
    assert 'cd "$RUNNER_TEMP"' in release_job
    assert 'python3 "$GITHUB_WORKSPACE/scripts/verify_release_assets.py" release-dist' in release_job
    assert "path: release-dist" not in release_job
    for required in (
        "release-dist/ocbrain-linux-amd64",
        "release-dist/ocbrain-windows-amd64.exe",
        "release-dist/ocbrain-macos-amd64",
        "release-dist/ocbrain-start-macos-amd64",
        "release-dist/ocbrain-macos-arm64",
        "release-dist/ocbrain-start-macos-arm64",
        "release-dist/ocbrain-macos-amd64.pkg",
        "release-dist/ocbrain-macos-arm64.pkg",
        "release-dist/LICENSE",
        "release-dist/NOTICE",
        "release-dist/PKGBUILD",
        "release-dist/*.deb",
        "release-dist/*.spec",
        "release-dist/ocbrain-*-setup.exe",
        "release-dist/*.pkg",
        "release-dist/*.rb",
        "release-dist/build-environment-linux.sbom.cdx.json",
        "release-dist/build-environment-linux.freeze.txt",
        "release-dist/third-party-licenses-linux.json",
        "release-dist/build-environment-windows.sbom.cdx.json",
        "release-dist/build-environment-windows.freeze.txt",
        "release-dist/third-party-licenses-windows.json",
        "release-dist/build-environment-macos-amd64.sbom.cdx.json",
        "release-dist/build-environment-macos-amd64.freeze.txt",
        "release-dist/third-party-licenses-macos-amd64.json",
        "release-dist/build-environment-macos-arm64.sbom.cdx.json",
        "release-dist/build-environment-macos-arm64.freeze.txt",
        "release-dist/third-party-licenses-macos-arm64.json",
    ):
        assert required in release_job, f"release preflight omits required asset: {required}"

    build_workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "build-android" not in build_workflow
    assert "android-artifacts" not in release_job
    assert "Download Android Artifacts" not in release_job
    assert "ocbrain-android-termux.tar.gz" not in release_job
    assert "fail_on_unmatched_files: true" in release_job

    upload_files = release_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]
    assert "working_directory: ${{ runner.temp }}/release-dist" in release_job
    assert "ocbrain-windows-amd64.exe" in upload_files
    assert "ocbrain-*-setup.exe" in upload_files
    assert "release-dist/*.exe" not in upload_files

    step_start = release_job.index("      - name: Verify required release assets")
    run_start = release_job.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = release_job.index("\n      - name: Verify release source commit and tag", run_start)
    raw_script = release_job[run_start:run_end].splitlines()
    # The report-shape validation is covered by dedicated script tests; keep the
    # preflight simulation focused on the asset-presence and group checks.
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_script
        if "verify_release_assets.py" not in line
    )

    def run_preflight(case, omit=()):
        case_root = tmp_path / case
        release_dir = case_root / "release-dist"
        release_dir.mkdir(parents=True)
        asset_names = (
            "ocbrain-linux-amd64",
            "ocbrain-start-linux-amd64",
            "ocbrain-windows-amd64.exe",
            "ocbrain-start-windows-amd64.exe",
            "ocbrain-macos-amd64",
            "ocbrain-start-macos-amd64",
            "ocbrain-macos-arm64",
            "ocbrain-start-macos-arm64",
            "ocbrain-macos-amd64.pkg",
            "ocbrain-macos-arm64.pkg",
            "LICENSE",
            "NOTICE",
            "PKGBUILD",
            "ocbrain_1.0.0_amd64.deb",
            "ocbrain-1.0.0-1.x86_64.rpm",
            "ocbrain.spec",
            "ocbrain-1.0.0-1-x86_64.pkg.tar.zst",
            "ocbrain-1.0.0-setup.exe",
            "ocbrain.rb",
            "build-environment-linux.sbom.cdx.json",
            "build-environment-linux.freeze.txt",
            "third-party-licenses-linux.json",
            "build-environment-windows.sbom.cdx.json",
            "build-environment-windows.freeze.txt",
            "third-party-licenses-windows.json",
            "build-environment-macos-amd64.sbom.cdx.json",
            "build-environment-macos-amd64.freeze.txt",
            "third-party-licenses-macos-amd64.json",
            "build-environment-macos-arm64.sbom.cdx.json",
            "build-environment-macos-arm64.freeze.txt",
            "third-party-licenses-macos-arm64.json",
        )
        for asset in asset_names:
            if asset not in omit:
                (release_dir / asset).write_bytes(b"fixture")
        return subprocess.run(
            ["bash", "-e", "-u", "-o", "pipefail", "-c", shell_script],
            cwd=case_root,
            env={**os.environ, "RUNNER_TEMP": str(case_root)},
            capture_output=True,
            text=True,
            check=False,
        )

    all_present = run_preflight("all-present")
    assert all_present.returncode == 0, all_present.stderr

    missing_arm64_pkg = run_preflight("missing-macos-arm64-pkg", omit=("ocbrain-macos-arm64.pkg",))
    assert missing_arm64_pkg.returncode != 0
    assert "Required release asset missing or empty" in missing_arm64_pkg.stdout

    missing_rpm = run_preflight("missing-rpm", omit=("ocbrain-1.0.0-1.x86_64.rpm",))
    assert missing_rpm.returncode != 0
    assert "Required release asset group is empty: RPM package" in missing_rpm.stdout

    missing_arch = run_preflight("missing-arch", omit=("ocbrain-1.0.0-1-x86_64.pkg.tar.zst",))
    assert missing_arch.returncode != 0
    assert "Required release asset group is empty: Arch package" in missing_arch.stdout

    missing_windows = run_preflight("missing-windows", omit=("ocbrain-windows-amd64.exe",))
    assert missing_windows.returncode != 0
    assert "Required release asset missing or empty" in missing_windows.stdout

    missing_setup = run_preflight("missing-nsis", omit=("ocbrain-1.0.0-setup.exe",))
    assert missing_setup.returncode != 0
    assert "Required release asset group is empty: Windows NSIS installer" in missing_setup.stdout


def test_release_asset_verifier_requires_both_macos_architecture_reports(tmp_path):
    root = BUILDER_PATH.parents[1]
    release_dir = tmp_path / "release"
    release_dir.mkdir()

    report_targets = ["linux", "windows", "macos-amd64", "macos-arm64"]
    for target in report_targets:
        (release_dir / f"build-environment-{target}.sbom.cdx.json").write_text(
            json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "fixture"}]}),
            encoding="utf-8",
        )
        (release_dir / f"build-environment-{target}.freeze.txt").write_text(
            "fixture==1.0\n", encoding="utf-8"
        )
        (release_dir / f"third-party-licenses-{target}.json").write_text(
            json.dumps([{
                "Name": "fixture", "Version": "1.0", "License": "MIT",
                "LicenseTexts": ["MIT fixture license text"],
            }]),
            encoding="utf-8",
        )

    script = root / "scripts" / "verify_release_assets.py"
    valid = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert valid.returncode == 0, valid.stderr

    (release_dir / "third-party-licenses-macos-arm64.json").unlink()
    missing_arm = subprocess.run(
        [sys.executable, str(script), str(release_dir)],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert missing_arm.returncode != 0
    assert "third-party-licenses-macos-arm64.json" in missing_arm.stderr


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="release guard fixture requires bash")
def test_release_tag_guard_creates_and_verifies_exact_remote_commit(tmp_path):
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    step_start = workflow.index("      - name: Verify release source commit and tag")
    run_start = workflow.index("        run: |\n", step_start) + len("        run: |\n")
    run_end = workflow.index("\n      - name: Create Release and Upload Assets", run_start)
    raw_lines = workflow[run_start:run_end].splitlines()
    shell_script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in raw_lines
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_TAG_STATE"])
mode = os.environ.get("FAKE_TAG_MODE", "none")
log = pathlib.Path(os.environ["FAKE_GIT_LOG"])
with log.open("a", encoding="utf-8") as stream:
    stream.write(" ".join(sys.argv[1:]) + "\\n")

if sys.argv[1] == "ls-remote":
    ref = sys.argv[-1]
    if state.exists():
        sha, kind = state.read_text(encoding="utf-8").splitlines()
        if ref.endswith("^{}"):
            if kind == "annotated":
                print(sha, ref, sep="\\t")
        elif kind == "lightweight":
            print(sha, ref, sep="\\t")
    raise SystemExit(0)

if sys.argv[1] == "push":
    source_sha = sys.argv[-1].split(":", 1)[0]
    if mode == "race":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nrace\\n", encoding="utf-8")
        raise SystemExit(1)
    if mode == "wrong-after-push":
        state.write_text("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\\nlightweight\\n", encoding="utf-8")
        raise SystemExit(0)
    if state.exists():
        raise SystemExit(1)
    state.write_text(source_sha + "\\nlightweight\\n", encoding="utf-8")
    raise SystemExit(0)

raise SystemExit(2)
""",
        encoding="utf-8",
    )
    fake_git.chmod(0o755)

    build_sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    other_sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    def run_guard(name, *, mode="none", initial=None, ref="refs/heads/main", tag="v2.1.1"):
        case = tmp_path / name
        case.mkdir()
        state = case / "tag.state"
        log = case / "git.log"
        if initial is not None:
            state.write_text(initial[0] + "\n" + initial[1] + "\n", encoding="utf-8")
        env = {
            **os.environ,
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_TAG_STATE": str(state),
            "FAKE_GIT_LOG": str(log),
            "FAKE_TAG_MODE": mode,
            "REPOSITORY_URL": "https://github.com/example/ocbrain.git",
            "RELEASE_REF": ref,
            "RELEASE_SHA": build_sha,
            "RELEASE_TAG": tag,
        }
        result = subprocess.run(
            ["bash", "-e", "-c", shell_script],
            cwd=case,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return result, state, log

    created, state, log = run_guard("create-missing")
    assert created.returncode == 0, created.stderr
    assert state.read_text(encoding="utf-8").splitlines() == [build_sha, "lightweight"]
    assert "push origin" in log.read_text(encoding="utf-8")

    for kind in ("lightweight", "annotated"):
        reused, state, log = run_guard(f"reuse-{kind}", initial=(build_sha, kind))
        assert reused.returncode == 0, reused.stderr
        assert " push " not in f" {log.read_text(encoding='utf-8')} "

    mismatch, _, _ = run_guard("mismatch", initial=(other_sha, "lightweight"))
    assert mismatch.returncode != 0
    assert "already points to" in mismatch.stdout

    non_main, _, log = run_guard("non-main", ref="refs/heads/release")
    assert non_main.returncode != 0
    assert not log.exists()

    prerelease, _, log = run_guard("prerelease", tag="v2.1.1-rc.1")
    assert prerelease.returncode != 0
    assert not log.exists()

    unprefixed, _, log = run_guard("unprefixed", tag="2.1.1")
    assert unprefixed.returncode != 0
    assert not log.exists()

    race, state, _ = run_guard("concurrent-create-race", mode="race")
    assert race.returncode != 0
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

    wrong_after_push, state, _ = run_guard("wrong-after-push", mode="wrong-after-push")
    assert wrong_after_push.returncode != 0
    assert "resolved to" in wrong_after_push.stdout
    assert state.read_text(encoding="utf-8").splitlines()[0] == other_sha

def test_release_tag_guard_uses_shell_newlines_for_remote_ref_parsing():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    guard = workflow.split("      - name: Verify release source commit and tag", 1)[1]
    guard = guard.split("      - name: Create Release and Upload Assets", 1)[0]

    # A literal backslash-n in printf output would become part of the commit SHA
    # and make the exact-ref comparison fail for every existing or newly-created tag.
    assert "printf '%s\\\\n'" not in guard
    assert guard.count("printf '%s\\n'") == 4


def test_builder_requires_a_nonempty_canonical_version_file(tmp_path):
    missing = tmp_path / "missing-version.txt"
    with pytest.raises(FileNotFoundError, match="version file is missing"):
        BUILDER.read_project_version(missing)

    empty = tmp_path / "empty-version.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="version file is empty"):
        BUILDER.read_project_version(empty)

    valid = tmp_path / "version.txt"
    valid.write_text("2.1.1", encoding="utf-8")
    assert BUILDER.read_project_version(valid) == "2.1.1"


def test_setup_installer_fails_closed_when_version_file_is_missing_or_empty(tmp_path):
    source = (BUILDER_PATH.parents[1] / "setup.sh").read_text(encoding="utf-8")
    start = source.index("step_project() {")
    end = source.index(chr(10) + "}", start) + 2
    function_body = source[start:end]

    harness = f"""
die() {{ printf 'DIE:%s\\\\n' "$*" >&2; return 1; }}
pip_install() {{ printf 'PIP_INSTALL\\\\n'; return 0; }}
{function_body}
step_project
"""
    missing = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode != 0
    assert "version.txt is missing or empty" in missing.stderr
    assert "PIP_INSTALL" not in missing.stdout

    (tmp_path / "version.txt").write_text("  ", encoding="utf-8")
    empty = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert empty.returncode != 0
    assert "version.txt is missing or empty" in empty.stderr
    assert "PIP_INSTALL" not in empty.stdout

    (tmp_path / "version.txt").write_text("2.1.1\\n", encoding="utf-8")
    valid = subprocess.run(
        ["bash", "-u", "-c", harness],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert valid.returncode == 0, valid.stderr
    assert "PIP_INSTALL" in valid.stdout


def test_project_version_and_stage_are_formalized_as_pre_alpha():
    root = BUILDER_PATH.parents[1]
    assert (root / "version.txt").read_text(encoding="utf-8").strip() == "1.0.0"
    assert (root / "DEVELOPMENT_STAGE").read_text(encoding="utf-8").strip() == "Pre-Alpha"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "Development Status :: 2 - Pre-Alpha" in project["project"]["classifiers"]
    assert "Development Status :: 4 - Beta" not in project["project"]["classifiers"]


def test_release_build_and_publisher_have_separate_trust_boundaries():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "name: Release Build" in build
    assert "workflow_dispatch:" in build
    assert "pull_request:" in build
    assert 'paths:' in build
    assert "contents: read" in build
    assert "contents: write" not in build
    assert "Create Release and Upload Assets" not in build
    assert "Write version file" not in build
    assert "  release:" not in build

    assert 'workflows: ["Release Build"]' in publisher
    assert "workflow_id == 272537042" in publisher
    assert "EXPECTED_WORKFLOW_ID: '272537042'" in publisher
    assert "types: [completed]" in publisher
    assert "branches: [main]" in publisher
    assert "github.event.workflow_run.event == 'workflow_dispatch'" in publisher
    assert "github.event.workflow_run.head_branch == 'main'" in publisher
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in publisher
    assert "DEVELOPMENT_STAGE" in publisher
    assert '[[ "$stage" != "Stable" ]]' in publisher
    assert "publish_allowed == 'true'" in publisher
    assert "contents: write" in publisher
    assert "fetch-depth: 0" in publisher

def test_release_publisher_uses_canonical_version_file():
    root = BUILDER_PATH.parents[1]
    version = (root / "version.txt").read_text(encoding="utf-8").strip()
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert "inputs:" not in build
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert "version.txt" in publisher
    assert 'echo "release_tag=v$version" >> "$GITHUB_OUTPUT"' in publisher
    assert "v1.0.0" not in publisher
    assert version == "1.0.0"

def test_release_version_is_read_from_checked_out_source_not_dispatch_input():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    assert build.count("Checkout exact event commit") == 4
    assert "github.event.inputs.version" not in build
    assert "github.event.inputs.version" not in publisher
    assert publisher.count("ref: ${{ github.event.workflow_run.head_sha }}") == 2
    assert r'[[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]' in publisher
    assert 'version="$(sed -e' in publisher

def test_all_release_build_jobs_checkout_the_event_commit():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    lines = workflow.splitlines()

    for job_name in ("build-linux", "build-windows", "build-macos", "build-macos-cask"):
        start = lines.index(f"  {job_name}:")
        end = next(
            (index for index in range(start + 1, len(lines))
             if lines[index].startswith("  ") and not lines[index].startswith("    ")),
            len(lines),
        )
        job_lines = lines[start:end]
        checkout = job_lines.index("      - name: Checkout exact event commit")
        next_step = next(
            (index for index in range(checkout + 1, len(job_lines))
             if job_lines[index].startswith("      - name:")),
            len(job_lines),
        )
        checkout_block = "\n".join(job_lines[checkout:next_step])
        assert "ref: $" + "{{ github.sha }}" in checkout_block




def test_macos_release_disables_hnswlib_native_cpu_flag():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    macos_job = workflow.split("  build-macos:", 1)[1].split("\n  build-macos-cask:", 1)[0]
    install_step = macos_job.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
    assert "HNSWLIB_NO_NATIVE: ${{ matrix.architecture == 'x86_64' && '1' || '' }}" in install_step

def test_native_release_builds_use_platform_appropriate_cpu_torch_on_all_platforms():
    root = BUILDER_PATH.parents[1]
    workflow = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    verifier = (root / "scripts" / "verify_cpu_release_build.py").read_text(encoding="utf-8")
    assert "torch.version.cuda is not None" in verifier
    assert 'name.startswith(("nvidia-", "cuda-"))' in verifier
    for job_name, next_job in (("build-linux", "build-windows"), ("build-windows", "build-macos"), ("build-macos", "build-macos-cask")):
        section = workflow.split(f"  {job_name}:", 1)[1].split(f"\n  {next_job}:", 1)[0]
        install = section.split("      - name: Install dependencies\n", 1)[1].split("\n      - name:", 1)[0]
        assert "python scripts/verify_cpu_release_build.py" in install
        if job_name == "build-macos":
            assert "pip install torch --index-url" not in install
            assert "python -m pip install torch\n" in install
        else:
            assert "torch --index-url https://download.pytorch.org/whl/cpu" in install
        assert install.index("pip install torch") < install.index("pip install -r requirements.txt")

def test_release_workflow_uses_least_privilege_token_permissions():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")

    build_header = build.split("jobs:", 1)[0]
    publisher_header = publisher.split("jobs:", 1)[0]
    assert "permissions:\n  contents: read" in build_header
    assert "contents: write" not in build
    assert "permissions:\n  contents: read" in publisher_header
    assert "contents: write" not in publisher_header
    assert "rpm_files=(release-dist/*.rpm)" in publisher
    assert "arch_files=(release-dist/*.pkg.tar.zst)" in publisher
    assert 'check_release_group "RPM package"' in publisher
    assert 'check_release_group "Arch package"' in publisher

    validator = publisher.split("  validate-source:", 1)[1].split("\n  publish-release:", 1)[0]
    publisher_job = publisher.split("  publish-release:", 1)[1]
    assert "permissions:\n      contents: read" in validator
    assert "permissions:\n      actions: read\n      contents: write" in publisher_job
    assert "contents: write" not in validator
    assert "*.rpm" in publisher_job
    assert "*.pkg.tar.zst" in publisher_job

def test_release_workflow_generates_and_publishes_platform_audit_reports():
    root = BUILDER_PATH.parents[1]
    build = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_assets = publish_job.split("          files: |", 1)[1].split("\n          draft:", 1)[0]

    assert build.count('"cyclonedx-bom==9.0.2" "pip-licenses==6.0.2"') == 3
    assert build.count('TARGET_PYTHON="$(python -c \'import sys; print(sys.executable)\')"') == 3
    assert build.count("--gather-license-texts") == 3
    assert build.count("--with-license-files --with-notices --with-notice-files --with-urls --with-authors --without-paths") == 3

    for platform in ("linux", "windows"):
        sbom = f"build-environment-{platform}.sbom.cdx.json"
        freeze = f"build-environment-{platform}.freeze.txt"
        licenses = f"third-party-licenses-{platform}.json"
        assert f"Generate {platform} build-environment SBOM and license report" in build
        assert f"dist/{sbom}" in build
        assert f"dist/{freeze}" in build
        assert f"dist/{licenses}" in build
        assert f"release-dist/{sbom}" in publish_job
        assert f"release-dist/{freeze}" in publish_job
        assert f"release-dist/{licenses}" in publish_job
        assert sbom in release_assets
        assert freeze in release_assets
        assert licenses in release_assets

    macos_reports = [
        "build-environment-macos-amd64.sbom.cdx.json",
        "build-environment-macos-amd64.freeze.txt",
        "third-party-licenses-macos-amd64.json",
        "build-environment-macos-arm64.sbom.cdx.json",
        "build-environment-macos-arm64.freeze.txt",
        "third-party-licenses-macos-arm64.json",
    ]
    for report in macos_reports:
        assert f"release-dist/{report}" in publish_job
        assert report in release_assets
        assert f"dist/{report}" in build

    linux = build.split("  build-linux:", 1)[1].split("  build-windows:", 1)[0]
    windows = build.split("  build-windows:", 1)[1].split("  build-macos:", 1)[0]
    macos = build.split("  build-macos:", 1)[1].split("  build-macos-cask:", 1)[0]
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build RPM Spec & PKGBUILD")
    assert linux.index("Build RPM Spec & PKGBUILD") < linux.index("Verify Debian and RPM install, upgrade, and removal")
    assert linux.index("Verify Debian and RPM install, upgrade, and removal") < linux.index("Build and verify Arch package install, upgrade, and removal")
    assert "dist/*.rpm" in linux and "dist/*.pkg.tar.zst" in linux
    assert linux.index("Generate linux build-environment SBOM and license report") < linux.index("Build Debian Package")
    assert windows.index("Generate windows build-environment SBOM and license report") < windows.index("Build Windows Installer")
    assert macos.index("Generate macOS build-environment SBOM and license report") < macos.index("Build native macOS package")

def test_release_tag_is_bound_to_the_exact_main_build_commit():
    root = BUILDER_PATH.parents[1]
    publisher = (root / ".github" / "workflows" / "release-publish.yml").read_text(encoding="utf-8")
    publish_job = publisher.split("  publish-release:", 1)[1]
    release_action = publish_job.split("      - name: Create Release and Upload Assets", 1)[1]

    checkout = publish_job.split("      - name: Checkout exact release source commit", 1)[1].split(
        "      - name: Download Linux Artifacts", 1
    )[0]
    assert "actions/checkout@" in checkout
    assert "ref: ${{ github.event.workflow_run.head_sha }}" in checkout
    assert "persist-credentials: true" in checkout
    assert "fetch-depth: 0" in checkout
    assert "Verify release source commit and tag" in publish_job
    assert 'RELEASE_REF: refs/heads/${{ github.event.workflow_run.head_branch }}' in publish_job
    assert 'RELEASE_SHA: ${{ github.event.workflow_run.head_sha }}' in publish_job
    assert 'RELEASE_TAG: ${{ needs.validate-source.outputs.release_tag }}' in publish_job
    assert 'if [[ "$RELEASE_REF" != "refs/heads/main" ]]' in publish_job
    assert 'if [[ ! "$RELEASE_TAG" =~ ^v[0-9]+\\.[0-9]+\\.[0-9]+$ ]]' in publish_job
    assert 'git ls-remote "$REPOSITORY_URL" "${tag_ref}^{}"' in publish_job
    assert 'existing_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'git push origin "$RELEASE_SHA:$tag_ref"' in publish_job
    assert 'actual_tag_commit" != "$RELEASE_SHA"' in publish_job
    assert 'target_commitish: ${{ github.event.workflow_run.head_sha }}' in release_action
    assert 'tag_name: ${{ needs.validate-source.outputs.release_tag }}' in release_action

