"""
install/build.py — CI packaging script.
Run by GitHub Actions on every tagged release.
Builds .deb, .rpm, PKGBUILD, .exe (NSIS), .pkg (macOS) from one script.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent


def read_project_version(version_file):
    """Read the canonical project version; never invent a fallback release version."""
    version_file = Path(version_file)
    if not version_file.is_file():
        raise FileNotFoundError(f"Required project version file is missing: {version_file}")
    version = version_file.read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError(f"Required project version file is empty: {version_file}")
    return version


VERSION = read_project_version(ROOT / "version.txt")
DIST = ROOT / "dist"


def copy_license_documents(destination):
    """Copy the project license and notice into a distributable artifact."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for filename in ("LICENSE", "NOTICE"):
        source = ROOT / filename
        if not source.is_file():
            raise FileNotFoundError(
                f"Required licensing document is missing: {source}"
            )
        shutil.copy2(source, destination / filename)


def require_build_environment_license_report(platform):
    """Return the platform license inventory or fail before packaging."""
    report = DIST / f"third-party-licenses-{platform}.json"
    if not report.is_file():
        raise FileNotFoundError(
            f"Required {platform} build-environment license report is missing: {report}"
        )
    return report


def copy_build_environment_license_report(platform, destination):
    """Install the platform build-environment license inventory in a package."""
    source = require_build_environment_license_report(platform)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination / source.name)


def append_debian_third_party_license_texts(copyright_path, license_report_path):
    """Append scanned third-party license and NOTICE texts to Debian copyright.

    Debian Policy requires distribution license texts to be represented in the
    copyright file. pip-licenses 6.x emits plural LicenseTexts and NoticeText
    fields in JSON when the corresponding file-content flags are enabled.
    """
    report_path = Path(license_report_path)
    try:
        records = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Cannot read a valid third-party license inventory: {report_path}"
        ) from exc

    if not isinstance(records, list) or not records:
        raise ValueError(
            f"Third-party license inventory is empty or malformed: {report_path}"
        )

    common_license_paths = {
        "Apache-2.0": "/usr/share/common-licenses/Apache-2.0",
    }
    sections = [
        "",
        "Third-party distribution license texts",
        "========================================",
        "",
        "The following verbatim license text(s) were reported for Python",
        "distributions present in the Linux build environment. They are",
        "included here for the corresponding package records; this inventory",
        "does not identify every native or other non-Python component embedded",
        "in the application binary.",
        "",
    ]

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Malformed third-party license record at index {index}"
            )

        name = record.get("Name")
        version = record.get("Version")
        license_value = record.get("License")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Third-party license record {index} has no package name"
            )
        if not isinstance(version, str) or not version.strip():
            raise ValueError(
                f"Third-party license record for {name!r} has no version"
            )
        if (
            not isinstance(license_value, str)
            or not license_value.strip()
            or license_value.strip().upper() in {"UNKNOWN", "NOASSERTION"}
        ):
            raise ValueError(
                f"Third-party license record for {name} has no identified license"
            )

        license_texts = record.get("LicenseTexts", [])
        if isinstance(license_texts, str):
            if license_texts.strip().upper() in {"UNKNOWN", "NOASSERTION"}:
                license_texts = []
            else:
                license_texts = [license_texts]
        if not isinstance(license_texts, list):
            raise ValueError(
                f"Malformed verbatim license text for third-party package {name}"
            )
        if license_texts and all(
            isinstance(value, str)
            and value.strip().upper() in {"UNKNOWN", "NOASSERTION"}
            for value in license_texts
        ):
            license_texts = []
        elif any(
            not isinstance(value, str)
            or not value.strip()
            or value.strip().upper() in {"UNKNOWN", "NOASSERTION"}
            for value in license_texts
        ):
            raise ValueError(
                f"Malformed verbatim license text for third-party package {name}"
            )

        sections.extend(
            [
                f"Package: {name}",
                f"Version: {version}",
                f"License identifier(s): {license_value}",
                "",
            ]
        )

        if license_texts:
            for text_index, license_text in enumerate(license_texts, start=1):
                sections.append(
                    f"Verbatim license text {text_index} for {name} {version}:"
                )
                sections.append("")
                sections.append(license_text)
                if not license_text.endswith("\n"):
                    sections.append("")
                sections.append("")
        else:
            license_names = [
                value.strip() for value in license_value.split(";") if value.strip()
            ]
            if not license_names or any(
                value not in common_license_paths for value in license_names
            ):
                raise ValueError(
                    f"Missing verbatim license text for third-party package "
                    f"{name} ({version}); declared license: {license_value}"
                )
            for license_name in license_names:
                sections.append(
                    f"License text for {license_name} is provided by the Debian "
                    f"system file {common_license_paths[license_name]}."
                )
            sections.append("")

        # pip-licenses 6.0.2 emits a singular NoticeText output field. Its
        # formatter selects the first value from the distribution's notice
        # list, so it cannot establish a complete set of third-party NOTICE
        # texts. Keep the report as a sidecar; do not treat that field as
        # exhaustive NOTICE preservation in the Debian copyright file.

    copyright_file = Path(copyright_path)
    with copyright_file.open("a", encoding="utf-8", newline="") as stream:
        stream.write("\n".join(sections))
        stream.write("\n")


def clean(target="all"):
    if target == "all":
        if DIST.exists():
            shutil.rmtree(DIST)
        DIST.mkdir(parents=True)
    else:
        DIST.mkdir(parents=True, exist_ok=True)


def build_binary():
    """PyInstaller → single self-contained binary (no Python needed on target)."""
    print("[build] Building binary with PyInstaller...")
    sep = os.pathsep
    subprocess.run([
        "pyinstaller",
        "--onefile",
        "--name", "ocbrain",
        "--add-data", f"{ROOT / 'config'}{sep}config",
        "--add-data", f"{ROOT / 'interface' / 'web'}{sep}interface/web",
        str(ROOT / "main.py"),
    ], check=True)
    copy_license_documents(DIST)
    print("[build] Binary built.")


def build_deb():
    """Build .deb package for Debian/Ubuntu."""
    print("[build] Building .deb...")
    pkg_dir = DIST / f"ocbrain_{VERSION}_amd64"
    for sub in ["DEBIAN", "usr/bin", "usr/lib/systemd/user",
                "usr/share/applications", "usr/share/doc/ocbrain"]:
        (pkg_dir / sub).mkdir(parents=True, exist_ok=True)

    # Control file
    (pkg_dir / "DEBIAN" / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Architecture: amd64
Maintainer: Moncif <hello@ocbrain.io>
Depends: python3 (>= 3.11)
Description: OCBrain — local self-learning AI assistant
""")

    # Binary
    shutil.copy(ROOT / "dist" / "ocbrain", pkg_dir / "usr/bin/ocbrain")
    os.chmod(pkg_dir / "usr/bin/ocbrain", 0o755)

    # Systemd user service
    (pkg_dir / "usr/lib/systemd/user/ocbrain.service").write_text("""[Unit]
Description=OCBrain
After=network.target

[Service]
ExecStart=/usr/bin/ocbrain
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")

    # Desktop entry
    (pkg_dir / "usr/share/applications/ocbrain.desktop").write_text("""[Desktop Entry]
Name=OCBrain
Exec=/usr/bin/ocbrain
Icon=ocbrain
Type=Application
Categories=Utility;
""")

    docs_dir = pkg_dir / "usr/share/doc/ocbrain"
    copy_license_documents(docs_dir)

    # Debian Policy 12.5 expects copyright and license information at the
    # exact path /usr/share/doc/ocbrain/copyright. Keep this human-readable:
    # the PyInstaller executable may include separately licensed components,
    # so a blanket DEP5 Files: * Apache-2.0 claim would be too broad.
    (docs_dir / "copyright").write_text(
        """OCBrain — Debian package copyright and license information

Upstream source: https://github.com/1h0lde4/ocbrain-v4.1
Upstream contact: Moncif <hello@ocbrain.io>

Project copyright:
Copyright 2026 Moncif (N4Z / 1h0lde4), for original project materials to which he holds the relevant rights.
See /usr/share/doc/ocbrain/NOTICE for the full attribution scope and historical
correction. The claim does not cover third-party materials.

Project license:
Those original OCBrain materials are licensed under the Apache License,
Version 2.0. The full license text is available in
/usr/share/common-licenses/Apache-2.0 and in
/usr/share/doc/ocbrain/LICENSE.

Third-party materials:
Third-party software, dependencies, assets, models, datasets, and other
separately licensed materials are not relicensed by the project Apache
license. They retain their own applicable copyright and license terms.
The companion third-party-licenses-linux.json records the source
inventory, including NOTICE information reported by the scanner. The 6.0.2
scanner output exposes NOTICE text through a singular field and does not
establish a complete set of NOTICE files; that part of third-party notice
preservation remains an explicit release obligation. This inventory is not
a file-level determination of which components PyInstaller embeds, and it
does not establish clearance for every native library or other non-Python
item in the application binary.
""",
        encoding="utf-8",
    )

    # The release workflow generates this inventory before package assembly.
    copy_build_environment_license_report("linux", docs_dir)
    append_debian_third_party_license_texts(
        docs_dir / "copyright",
        docs_dir / "third-party-licenses-linux.json",
    )

    subprocess.run(["dpkg-deb", "--build", str(pkg_dir)], check=True)
    print(f"[build] .deb built: {pkg_dir}.deb")


def build_rpm_spec():
    """Generate .spec file for RPM build (Fedora/RHEL/COPR)."""
    print("[build] Generating .spec for RPM...")
    spec = DIST / "ocbrain.spec"
    today = date.today()
    weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    changelog_date = f"{weekdays[today.weekday()]} {months[today.month - 1]} {today.day:02d} {today.year}"
    spec.write_text(f"""Name:    ocbrain
Version: {VERSION}
Release: 1%{{?dist}}
Summary: Local AI assistant with self-learning modules
License: Apache-2.0
URL:     https://github.com/1h0lde4/ocbrain-v4.1
Source0: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-linux-amd64
Source1: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE
Source2: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE
Source3: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/third-party-licenses-linux.json

%description
OCBrain is a local self-learning AI assistant.

%install
install -D -m 755 %{{SOURCE0}} %{{buildroot}}%{{_bindir}}/ocbrain
install -D -m 644 %{{SOURCE1}} %{{buildroot}}/usr/share/licenses/ocbrain/LICENSE
install -D -m 644 %{{SOURCE2}} %{{buildroot}}/usr/share/licenses/ocbrain/NOTICE
install -D -m 644 %{{SOURCE3}} %{{buildroot}}/usr/share/doc/ocbrain/third-party-licenses-linux.json

%files
%{{_bindir}}/ocbrain
%license /usr/share/licenses/ocbrain/LICENSE
%license /usr/share/licenses/ocbrain/NOTICE
/usr/share/doc/ocbrain/third-party-licenses-linux.json

%changelog
* {changelog_date} Moncif <hello@ocbrain.io> - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_pkgbuild():
    """Generate a verifiable PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"

    # The Linux release workflow builds the binary before invoking this generator.
    # Hash the exact bytes that will be uploaded, plus both required legal documents.
    binary_path = DIST / "ocbrain"
    license_path = ROOT / "LICENSE"
    notice_path = ROOT / "NOTICE"
    license_report_path = require_build_environment_license_report("linux")
    for source_path in (binary_path, license_path, notice_path, license_report_path):
        if not source_path.is_file():
            raise FileNotFoundError(
                f"Cannot generate verified PKGBUILD; required source is missing: {source_path}"
            )

    binary_sha256 = hashlib.sha256(binary_path.read_bytes()).hexdigest()
    license_sha256 = hashlib.sha256(license_path.read_bytes()).hexdigest()
    notice_sha256 = hashlib.sha256(notice_path.read_bytes()).hexdigest()
    license_report_sha256 = hashlib.sha256(license_report_path.read_bytes()).hexdigest()

    pb.write_text(f"""# Maintainer: Moncif <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/ocbrain-v4.1"
license=('Apache-2.0')
depends=('python>=3.11')
source=(
  "ocbrain-linux-amd64::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-linux-amd64"
  "LICENSE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE"
  "NOTICE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE"
  "third-party-licenses-linux.json::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/third-party-licenses-linux.json"
)
sha256sums=('{binary_sha256}' '{license_sha256}' '{notice_sha256}' '{license_report_sha256}')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/bin/ocbrain"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/ocbrain/LICENSE"
  install -Dm644 "$srcdir/NOTICE" "$pkgdir/usr/share/licenses/ocbrain/NOTICE"
  install -Dm644 "$srcdir/third-party-licenses-linux.json" "$pkgdir/usr/share/doc/ocbrain/third-party-licenses-linux.json"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")

def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
    copy_license_documents(DIST)
    require_build_environment_license_report("windows")
    nsi = DIST / "ocbrain_installer.nsi"
    nsi.write_text(f"""!define APP_NAME "OCBrain"
!define APP_VERSION "{VERSION}"
!define INSTALL_DIR "$PROGRAMFILES64\\OCBrain"

Name "${{APP_NAME}} ${{APP_VERSION}}"
OutFile "ocbrain-{VERSION}-setup.exe"
InstallDir "${{INSTALL_DIR}}"
RequestExecutionLevel admin

Section "Install"
  SetOutPath "$INSTDIR"
  File "ocbrain.exe"
  File "LICENSE"
  File "NOTICE"
  File "third-party-licenses-windows.json"
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
  Delete "$INSTDIR\\LICENSE"
  Delete "$INSTDIR\\NOTICE"
  Delete "$INSTDIR\\third-party-licenses-windows.json"
  Delete "$DESKTOP\\OCBrain.lnk"
  DeleteRegValue HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain"
  RMDir "$INSTDIR"
SectionEnd
""")
    print(f"[build] NSIS script written: {nsi}")


def build_macos_pkg():
    """Generate macOS LaunchAgent plist + package structure."""
    print("[build] Generating macOS package structure...")
    pkg_dir = DIST / "ocbrain-macos"
    la_dir  = pkg_dir / "Library" / "LaunchAgents"
    la_dir.mkdir(parents=True, exist_ok=True)

    (la_dir / "io.ocbrain.plist").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>             <string>io.ocbrain</string>
  <key>ProgramArguments</key>  <array><string>/usr/local/bin/ocbrain</string></array>
  <key>RunAtLoad</key>         <true/>
  <key>KeepAlive</key>         <true/>
  <key>StandardOutPath</key>   <string>/tmp/ocbrain.log</string>
  <key>StandardErrorPath</key> <string>/tmp/ocbrain.err</string>
</dict>
</plist>
""")
    print("[build] macOS LaunchAgent plist written.")
    docs_dir = pkg_dir / "usr/share/doc/ocbrain"
    copy_license_documents(docs_dir)
    copy_build_environment_license_report("macos", docs_dir)

    # Also build usr/local/bin structure for the binary if it was already built
    bin_dir = pkg_dir / "usr" / "local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    src_bin = DIST / "ocbrain"
    if src_bin.exists():
        shutil.copy(src_bin, bin_dir / "ocbrain")
        os.chmod(bin_dir / "ocbrain", 0o755)
        print("[build] macOS binary copied to package root.")

    # Check if pkgbuild tool is available, and run it to produce .pkg
    if shutil.which("pkgbuild"):
        print("[build] Building macOS package installer (.pkg) with pkgbuild...")
        subprocess.run([
            "pkgbuild",
            "--identifier", "io.ocbrain",
            "--version", VERSION,
            "--root", str(pkg_dir),
            str(DIST / "ocbrain-macos.pkg")
        ], check=True)
        print(f"[build] macOS .pkg built at {DIST / 'ocbrain-macos.pkg'}")
    else:
        print("[build] pkgbuild not found in PATH, skipping macOS .pkg creation (expected on non-macOS host).")


def build_homebrew_cask():
    """Generate a Homebrew Cask for the actual macOS installer package."""
    print("[build] Generating Homebrew Cask...")
    package = DIST / "ocbrain-macos.pkg"
    if not package.is_file():
        raise FileNotFoundError(
            f"Cannot generate Homebrew Cask; macOS package is missing: {package}"
        )
    package_sha256 = hashlib.sha256(package.read_bytes()).hexdigest()

    cask = DIST / "ocbrain.rb"
    cask.write_text(f"""cask "ocbrain" do
  version "{VERSION}"
  sha256 "{package_sha256}"
  url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-macos.pkg"
  name "OCBrain"
  desc "Local AI assistant with self-learning expert modules"
  homepage "https://github.com/1h0lde4/ocbrain-v4.1"
  pkg "ocbrain-macos.pkg"
  uninstall launchctl: "io.ocbrain", pkgutil: "io.ocbrain"
end
""")
    print(f"[build] Homebrew Cask written: {cask}")

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    clean(target)

    builders = {
        "binary":    build_binary,
        "deb":       build_deb,
        "rpm":       build_rpm_spec,
        "arch":      build_pkgbuild,
        "windows":   build_nsis,
        "macos":     build_macos_pkg,
        "homebrew":  build_homebrew_cask,
    }

    if target == "all":
        for name, fn in builders.items():
            try:
                fn()
            except Exception as e:
                print(f"[build] {name} failed: {e}")
    elif target in builders:
        builders[target]()
    else:
        print(f"Unknown target: {target}. Available: {list(builders.keys())}")
