"""
install/build.py — CI packaging script.
Run by GitHub Actions on every tagged release.
Builds .deb, .rpm, PKGBUILD, .exe (NSIS), .pkg (macOS) from one script.
"""
import base64
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path, PurePosixPath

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
    # The release workflow generates this file from the current platform's
    # resolved license inventory in dist/. Never overwrite that fresh report
    # with the tracked root snapshot, which may describe another environment.
    third_party_notice = DIST / "NOTICE.thirdparty"
    target_notice = destination / "NOTICE.thirdparty"
    if third_party_notice.is_file() and third_party_notice.resolve() != target_notice.resolve():
        shutil.copy2(third_party_notice, target_notice)


def require_generated_third_party_notice(platform_name):
    """Require the current platform's generated third-party NOTICE sidecar."""
    notice = DIST / "NOTICE.thirdparty"
    if not notice.is_file() or notice.stat().st_size == 0:
        raise FileNotFoundError(
            f"Required generated {platform_name} third-party NOTICE is missing or empty: {notice}"
        )
    return notice


def _normalize_notice_texts(record, index):
    """Return real third-party NOTICE texts, rejecting malformed placeholders."""
    value = record.get("NoticeText")
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        return [] if not stripped or stripped.upper() in {"UNKNOWN", "NOASSERTION"} else [value]
    if not isinstance(value, list):
        raise ValueError(f"Malformed verbatim notice text for third-party record {index}")
    if any(not isinstance(item, str) for item in value):
        raise ValueError(f"Malformed verbatim notice text for third-party record {index}")
    placeholders = [
        not item.strip() or item.strip().upper() in {"UNKNOWN", "NOASSERTION"}
        for item in value
    ]
    if any(placeholders) and not all(placeholders):
        raise ValueError(f"Mixed placeholder and verbatim notice text for third-party record {index}")
    return [] if all(placeholders) else value


def _normalize_license_texts(record, index):
    """Validate a record's LicenseTexts shape and return its usable texts."""
    name = record.get("Name")
    label = f"third-party package {name}" if isinstance(name, str) and name.strip() else f"record {index}"

    license_texts = record.get("LicenseTexts", [])
    if isinstance(license_texts, str):
        if license_texts.strip().upper() in {"UNKNOWN", "NOASSERTION"}:
            license_texts = []
        else:
            license_texts = [license_texts]
    if not isinstance(license_texts, list):
        raise ValueError(
            f"Malformed verbatim license text for {label}"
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
            f"Malformed verbatim license text for {label}"
        )
    return list(license_texts)


COMMON_LICENSE_PATHS = {
    "Apache-2.0": "/usr/share/common-licenses/Apache-2.0",
}


def _load_license_inventory(report_path):
    """Load and validate a nonempty pip-licenses JSON record list."""
    report_path = Path(report_path)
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
        _normalize_license_texts(record, index)
    return records


def _validate_license_text_coverage(records):
    """Require verbatim text for every record except the Debian fallback."""
    for index, record in enumerate(records):
        if _normalize_license_texts(record, index):
            continue
        name = record["Name"]
        version = record["Version"]
        license_value = record["License"]
        license_names = [
            value.strip() for value in license_value.split(";") if value.strip()
        ]
        if not license_names or any(
            value not in COMMON_LICENSE_PATHS for value in license_names
        ):
            raise ValueError(
                f"Missing verbatim license text for third-party package "
                f"{name} ({version}); declared license: {license_value}"
            )


def require_build_environment_license_report(platform):
    """Return a validated platform license inventory or fail before packaging."""
    report = DIST / f"third-party-licenses-{platform}.json"
    if not report.is_file():
        raise FileNotFoundError(
            f"Required {platform} build-environment license report is missing: {report}"
        )
    records = _load_license_inventory(report)
    _validate_license_text_coverage(records)
    return report


def copy_build_environment_license_report(platform, destination):
    """Install the platform build-environment license inventory in a package."""
    source = require_build_environment_license_report(platform)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / source.name
    shutil.copy2(source, target)
    # pip-licenses may create its JSON output with owner-only permissions.
    # Bundled license inventory must remain readable by non-root users.
    os.chmod(target, 0o644)


def append_debian_third_party_license_texts(copyright_path, license_report_path):
    """Append scanned third-party license texts to Debian copyright.

    Debian Policy requires distribution license texts to be represented in the
    copyright file. pip-licenses 6.x emits plural LicenseTexts and NoticeText
    fields in JSON when the corresponding file-content flags are enabled.
    """
    report_path = Path(license_report_path)
    records = _load_license_inventory(report_path)
    _validate_license_text_coverage(records)
    common_license_paths = COMMON_LICENSE_PATHS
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
        name = record["Name"]
        version = record["Version"]
        license_value = record["License"]
        license_texts = _normalize_license_texts(record, index)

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
            for license_name in license_names:
                sections.append(
                    f"License text for {license_name} is provided by the Debian "
                    f"system file {common_license_paths[license_name]}."
                )
            sections.append("")

        notice_texts = _normalize_notice_texts(record, index)
        if notice_texts:
            sections.extend(
                [
                    f"Third-party NOTICE texts reported for {name} {version}:",
                    "",
                ]
            )
            for notice_index, notice_text in enumerate(notice_texts, start=1):
                sections.append(f"NOTICE text {notice_index}:")
                sections.append("")
                sections.append(notice_text)
                if not notice_text.endswith("\n"):
                    sections.append("")
                sections.append("")

        notice_sources = record.get("NoticeTextSources", [])
        if not isinstance(notice_sources, list):
            raise ValueError(
                f"Malformed NOTICE source list for third-party package {name} {version}"
            )
        if notice_sources:
            sections.append(f"RECORD-verified NOTICE source files for {name} {version}:")
            for source in notice_sources:
                if not isinstance(source, dict):
                    raise ValueError(
                        f"Malformed NOTICE source record for third-party package {name} {version}"
                    )
                source_path = source.get("path")
                source_sha256 = source.get("sha256")
                record_hash = source.get("recordHash")
                source_bytes = source.get("bytes")
                relative = PurePosixPath(source_path) if isinstance(source_path, str) else PurePosixPath(".")
                if (
                    not isinstance(source_path, str)
                    or not source_path.strip()
                    or "\\" in source_path
                    or relative.is_absolute()
                    or ".." in relative.parts
                    or not relative.parts
                    or not isinstance(source_sha256, str)
                    or len(source_sha256) != 64
                    or any(character not in "0123456789abcdef" for character in source_sha256)
                    or not isinstance(record_hash, str)
                    or record_hash != "sha256=" + base64.urlsafe_b64encode(
                        bytes.fromhex(source_sha256)
                    ).rstrip(b"=").decode("ascii")
                    or isinstance(source_bytes, bool)
                    or not isinstance(source_bytes, int)
                    or source_bytes <= 0
                ):
                    raise ValueError(
                        f"Malformed NOTICE source identity for third-party package {name} {version}"
                    )
                sections.append(f"  {source_path} (SHA-256: {source_sha256})")
            sections.append("")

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


def stage_pyinstaller_modules(destination):
    """Copy only source files from modules/ for PyInstaller's dynamic loader.

    module_registry.py loads modules from the filesystem at runtime, so the
    module source tree must travel with the binary.  Tracked/generated state
    (knowledge.db stores, HNSW/pickle artifacts, weight directories, bytecode)
    must never be bundled.
    """
    source_root = Path(ROOT) / "modules"
    if not source_root.is_dir():
        raise FileNotFoundError(f"Required modules source directory is missing: {source_root}")

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    copied = 0
    skipped_parts = {"__pycache__", "knowledge.db", "weights"}
    for source in sorted(source_root.rglob("*.py")):
        relative = source.relative_to(source_root)
        if any(part in skipped_parts for part in relative.parts):
            continue
        if source.is_symlink():
            raise RuntimeError(f"Refusing to stage a symlinked module source: {source}")
        if not source.is_file():
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    if copied == 0:
        raise FileNotFoundError(f"No module source files found under {source_root}")
    return destination


def build_binary():
    """Build separate CLI and long-running service executables."""
    print("[build] Building CLI and service binaries with PyInstaller...")
    for required in (
        ROOT / "config",
        ROOT / "interface" / "web",
        ROOT / "version.txt",
        ROOT / "main.py",
        ROOT / "interface" / "cli.py",
    ):
        if not required.exists():
            raise FileNotFoundError(f"Required PyInstaller input is missing: {required}")

    sep = os.pathsep
    with tempfile.TemporaryDirectory(prefix="ocbrain-pyinstaller-") as temporary:
        temp_root = Path(temporary)
        staged_modules = stage_pyinstaller_modules(temp_root / "modules")
        shared_data = [
            "--add-data", f"{ROOT / 'config'}{sep}config",
            "--add-data", f"{ROOT / 'interface' / 'web'}{sep}interface/web",
            "--add-data", f"{staged_modules}{sep}modules",
            "--add-data", f"{ROOT / 'version.txt'}{sep}.",
        ]

        def build_entrypoint(name, entrypoint, *, collect_modules):
            command = [
                "pyinstaller", "--noconfirm", "--onefile",
                "--name", name,
                "--distpath", str(DIST),
                "--workpath", str(temp_root / f"work-{name}"),
                "--specpath", str(temp_root / f"spec-{name}"),
                "--paths", str(ROOT),
                *shared_data,
            ]
            # Core imports are reached through production entrypoints' runtime
            # functions (not only module-level imports). Collect the package
            # explicitly so frozen executables contain the migration, config,
            # state, governance and orchestration modules they import at startup.
            command.extend(["--collect-submodules", "core"])
            if collect_modules:
                command.extend(["--collect-submodules", "modules"])
            command.append(str(ROOT / entrypoint))
            subprocess.run(command, check=True, cwd=str(ROOT))

        build_entrypoint("ocbrain", Path("interface") / "cli.py", collect_modules=False)
        build_entrypoint("ocbrain-start", Path("main.py"), collect_modules=True)

    suffix = ".exe" if os.name == "nt" else ""
    for name in ("ocbrain", "ocbrain-start"):
        binary = DIST / f"{name}{suffix}"
        if not binary.is_file():
            raise FileNotFoundError(f"PyInstaller did not produce the expected binary: {binary}")
    copy_license_documents(DIST)
    print("[build] CLI and service binaries built.")


def build_deb():
    """Build .deb package for Debian/Ubuntu."""
    print("[build] Building .deb...")
    require_build_environment_license_report("linux")
    require_generated_third_party_notice("Linux")
    cli_binary = DIST / "ocbrain"
    service_binary = DIST / "ocbrain-start"
    for binary in (cli_binary, service_binary):
        if not binary.is_file():
            raise FileNotFoundError(f"Required Linux binary is missing: {binary}")
    pkg_dir = DIST / f"ocbrain_{VERSION}_amd64"
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    for sub in ["DEBIAN", "usr/bin", "usr/lib/systemd/user",
                "usr/share/applications", "usr/share/doc/ocbrain"]:
        (pkg_dir / sub).mkdir(parents=True, exist_ok=True)

    # Control file. The PyInstaller binary is standalone; it does not require
    # a system Python runtime.
    (pkg_dir / "DEBIAN" / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Architecture: amd64
Maintainer: Mounsif <hello@ocbrain.io>
Description: OCBrain — local self-learning AI assistant
""")

    # Binary
    shutil.copy(cli_binary, pkg_dir / "usr/bin/ocbrain")
    shutil.copy(service_binary, pkg_dir / "usr/bin/ocbrain-start")
    os.chmod(pkg_dir / "usr/bin/ocbrain", 0o755)
    os.chmod(pkg_dir / "usr/bin/ocbrain-start", 0o755)

    # Systemd user service
    (pkg_dir / "usr/lib/systemd/user/ocbrain.service").write_text("""[Unit]
Description=OCBrain
After=network.target

[Service]
ExecStart=/usr/bin/ocbrain-start
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")

    # Desktop entry
    (pkg_dir / "usr/share/applications/ocbrain.desktop").write_text("""[Desktop Entry]
Name=OCBrain
Exec=/usr/bin/ocbrain-start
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
Upstream contact: Mounsif <hello@ocbrain.io>

Project copyright:
Copyright 2026 Mounsif (N4Z / 1h0lde4), for original project materials to which he holds the relevant rights.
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
The companion third-party-licenses-linux.json records the Python
distribution inventory, pip-reported NOTICE text, and a bounded scan of
conventional NOTICE filenames listed in installed distribution RECORD files.
RECORD-verified NOTICE source paths and SHA-256 digests are recorded separately.
A result with no matching conventional filename is not proof that no other
NOTICE or attribution obligation exists. This inventory is not a file-level
determination of which components PyInstaller embeds, and it does not establish
clearance for every native library or other non-Python item in the application
binary.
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
    require_build_environment_license_report("linux")
    third_party_notice = require_generated_third_party_notice("Linux")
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
BuildArch: x86_64
URL:     https://github.com/1h0lde4/ocbrain-v4.1
Source0: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-linux-amd64
Source1: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-start-linux-amd64
Source2: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE
Source3: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE
Source4: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/third-party-licenses-linux.json
Source5: https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/NOTICE.thirdparty

%description
OCBrain is a local self-learning AI assistant.

%install
install -D -m 755 %{{SOURCE0}} %{{buildroot}}%{{_bindir}}/ocbrain
install -D -m 755 %{{SOURCE1}} %{{buildroot}}%{{_bindir}}/ocbrain-start
install -D -m 644 %{{SOURCE2}} %{{buildroot}}/usr/share/licenses/ocbrain/LICENSE
install -D -m 644 %{{SOURCE3}} %{{buildroot}}/usr/share/licenses/ocbrain/NOTICE
install -D -m 644 %{{SOURCE4}} %{{buildroot}}/usr/share/doc/ocbrain/third-party-licenses-linux.json
install -D -m 644 %{{SOURCE5}} %{{buildroot}}/usr/share/doc/ocbrain/NOTICE.thirdparty

%files
%{{_bindir}}/ocbrain
%{{_bindir}}/ocbrain-start
%license /usr/share/licenses/ocbrain/LICENSE
%license /usr/share/licenses/ocbrain/NOTICE
/usr/share/doc/ocbrain/third-party-licenses-linux.json
/usr/share/doc/ocbrain/NOTICE.thirdparty

%changelog
* {changelog_date} Mounsif <hello@ocbrain.io> - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_rpm_package():
    """Build an installable RPM from the exact local release binaries and audit inventory."""
    print("[build] Building installable RPM...")
    build_rpm_spec()
    rpmbuild = shutil.which("rpmbuild")
    if not rpmbuild:
        raise RuntimeError("rpmbuild is required to produce the Linux RPM package")

    sources = {
        "ocbrain-linux-amd64": DIST / "ocbrain",
        "ocbrain-start-linux-amd64": DIST / "ocbrain-start",
        "LICENSE": ROOT / "LICENSE",
        "NOTICE": ROOT / "NOTICE",
        "third-party-licenses-linux.json": require_build_environment_license_report("linux"),
        "NOTICE.thirdparty": DIST / "NOTICE.thirdparty",
    }
    for name, source in sources.items():
        if not source.is_file():
            raise FileNotFoundError(f"Required RPM source is missing: {source}")

    with tempfile.TemporaryDirectory(prefix="ocbrain-rpmbuild-") as temporary:
        topdir = Path(temporary) / 'rpmbuild'
        for directory in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (topdir / directory).mkdir(parents=True, exist_ok=True)
        for name, source in sources.items():
            shutil.copy2(source, topdir / "SOURCES" / name)
        spec = DIST / 'ocbrain.spec'
        command = [
            rpmbuild, '-bb', '--define', f'_topdir {topdir}', str(spec)
        ]
        subprocess.run(command, check=True, cwd=str(ROOT))
        packages = sorted((topdir / "RPMS").rglob("*.rpm"))
        if len(packages) != 1 or not packages[0].is_file():
            raise RuntimeError(
                f"rpmbuild produced {len(packages)} RPM files; expected exactly one"
            )
        output = DIST / packages[0].name
        shutil.copy2(packages[0], output)
    print(f"[build] Installable RPM built: {output}")

def build_pkgbuild():
    """Generate a verifiable PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"

    # The Linux release workflow builds the binary before invoking this generator.
    # Hash the exact bytes that will be uploaded, plus both required legal documents.
    binary_path = DIST / "ocbrain"
    service_binary_path = DIST / "ocbrain-start"
    license_path = ROOT / "LICENSE"
    notice_path = ROOT / "NOTICE"
    license_report_path = require_build_environment_license_report("linux")
    third_party_notice_path = require_generated_third_party_notice("Linux")
    for source_path in (
        binary_path, service_binary_path, license_path, notice_path,
        license_report_path, third_party_notice_path,
    ):
        if not source_path.is_file():
            raise FileNotFoundError(
                f"Cannot generate verified PKGBUILD; required source is missing: {source_path}"
            )

    binary_sha256 = hashlib.sha256(binary_path.read_bytes()).hexdigest()
    service_binary_sha256 = hashlib.sha256(service_binary_path.read_bytes()).hexdigest()
    license_sha256 = hashlib.sha256(license_path.read_bytes()).hexdigest()
    notice_sha256 = hashlib.sha256(notice_path.read_bytes()).hexdigest()
    license_report_sha256 = hashlib.sha256(license_report_path.read_bytes()).hexdigest()
    third_party_notice_sha256 = hashlib.sha256(third_party_notice_path.read_bytes()).hexdigest()

    pb.write_text(f"""# Maintainer: Mounsif <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/ocbrain-v4.1"
license=('Apache-2.0')
source=(
  "ocbrain-linux-amd64::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-linux-amd64"
  "ocbrain-start-linux-amd64::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-start-linux-amd64"
  "LICENSE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE"
  "NOTICE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE"
  "third-party-licenses-linux.json::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/third-party-licenses-linux.json"
  "NOTICE.thirdparty::https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/NOTICE.thirdparty"
)
sha256sums=('{binary_sha256}' '{service_binary_sha256}' '{license_sha256}' '{notice_sha256}' '{license_report_sha256}' '{third_party_notice_sha256}')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/bin/ocbrain"
  install -Dm755 "$srcdir/ocbrain-start-linux-amd64" "$pkgdir/usr/bin/ocbrain-start"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/ocbrain/LICENSE"
  install -Dm644 "$srcdir/NOTICE" "$pkgdir/usr/share/licenses/ocbrain/NOTICE"
  install -Dm644 "$srcdir/third-party-licenses-linux.json" "$pkgdir/usr/share/licenses/ocbrain/third-party-licenses-linux.json"
  install -Dm644 "$srcdir/NOTICE.thirdparty" "$pkgdir/usr/share/licenses/ocbrain/NOTICE.thirdparty"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")

def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
    cli_binary = DIST / "ocbrain.exe"
    service_binary = DIST / "ocbrain-start.exe"
    for binary in (cli_binary, service_binary):
        if not binary.is_file():
            raise FileNotFoundError(f"Required Windows binary is missing: {binary}")
    require_build_environment_license_report("windows")
    require_generated_third_party_notice("Windows")
    copy_license_documents(DIST)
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
  File "ocbrain-start.exe"
  File "LICENSE"
  File "NOTICE"
  File "NOTICE.thirdparty"
  File "third-party-licenses-windows.json"
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain-start.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain-start.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
  Delete "$INSTDIR\\ocbrain-start.exe"
  Delete "$INSTDIR\\LICENSE"
  Delete "$INSTDIR\\NOTICE"
  Delete "$INSTDIR\\NOTICE.thirdparty"
  Delete "$INSTDIR\\third-party-licenses-windows.json"
  Delete "$DESKTOP\\OCBrain.lnk"
  DeleteRegValue HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain"
  Delete "$INSTDIR\\uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
""")
    print(f"[build] NSIS script written: {nsi}")


def _macos_build_architecture():
    """Return the verified native build architecture and release asset suffix."""
    machine = platform.machine().lower()
    aliases = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }
    actual = aliases.get(machine)
    if actual is None:
        raise RuntimeError(f"Unsupported macOS build architecture: {machine!r}")

    requested = os.environ.get("OCBRAIN_MACOS_ARCH")
    if requested:
        requested = aliases.get(requested.strip().lower())
        if requested is None:
            raise ValueError("OCBRAIN_MACOS_ARCH must be x86_64 or arm64")
        if requested != actual:
            raise RuntimeError(
                f"Refusing cross-architecture macOS package: requested {requested}, "
                f"but the build interpreter is running on {actual}"
            )
    else:
        requested = actual

    return requested, ("amd64" if requested == "x86_64" else "arm64")


def build_macos_pkg():
    """Build a native macOS PKG; never label one CPU architecture as another."""
    architecture, suffix = _macos_build_architecture()
    print(f"[build] Generating native macOS package for {architecture}...")
    cli_bin = DIST / "ocbrain"
    service_bin = DIST / "ocbrain-start"
    for binary in (cli_bin, service_bin):
        if not binary.is_file():
            raise FileNotFoundError(f"Required macOS binary is missing: {binary}")
    pkgbuild = shutil.which("pkgbuild")
    if not pkgbuild:
        raise RuntimeError(
            "pkgbuild is required to build the macOS package; refusing to emit an incomplete staging tree"
        )
    require_build_environment_license_report("macos")
    require_generated_third_party_notice("macOS")

    pkg_dir = DIST / f"ocbrain-macos-{suffix}-root"
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    la_dir = pkg_dir / "Library" / "LaunchAgents"
    la_dir.mkdir(parents=True, exist_ok=True)

    (la_dir / "io.ocbrain.plist").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>             <string>io.ocbrain</string>
  <key>ProgramArguments</key>  <array><string>/usr/local/bin/ocbrain-start</string></array>
  <key>RunAtLoad</key>         <true/>
  <key>KeepAlive</key>         <true/>
  <key>StandardOutPath</key>   <string>/tmp/ocbrain.log</string>
  <key>StandardErrorPath</key> <string>/tmp/ocbrain.err</string>
</dict>
</plist>
""")
    print("[build] macOS LaunchAgent plist written.")
    # macOS reserves /usr (except /usr/local) for the sealed system volume.
    # Keep package-owned legal documents on the writable Data volume instead.
    docs_dir = pkg_dir / "Library" / "Application Support" / "OCBrain"
    copy_license_documents(docs_dir)
    copy_build_environment_license_report("macos", docs_dir)

    bin_dir = pkg_dir / "usr" / "local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(cli_bin, bin_dir / "ocbrain")
    shutil.copy(service_bin, bin_dir / "ocbrain-start")
    os.chmod(bin_dir / "ocbrain", 0o755)
    os.chmod(bin_dir / "ocbrain-start", 0o755)
    print(f"[build] {architecture} macOS binaries copied to package root.")

    package = DIST / f"ocbrain-macos-{suffix}.pkg"
    print(f"[build] Building macOS package installer: {package}")
    subprocess.run([
        pkgbuild,
        "--identifier", "io.ocbrain",
        "--version", VERSION,
        "--root", str(pkg_dir),
        str(package),
    ], check=True)
    if not package.is_file():
        raise FileNotFoundError(
            f"pkgbuild did not produce the expected package: {package}"
        )
    print(f"[build] macOS .pkg built at {package}")


def build_homebrew_cask():
    """Generate an architecture-selecting Homebrew Cask for both native PKGs."""
    print("[build] Generating dual-architecture Homebrew Cask...")
    packages = {
        "amd64": DIST / "ocbrain-macos-amd64.pkg",
        "arm64": DIST / "ocbrain-macos-arm64.pkg",
    }
    for label, package in packages.items():
        if not package.is_file():
            raise FileNotFoundError(
                f"Cannot generate Homebrew Cask; {label} macOS package is missing: {package}"
            )
    hashes = {
        label: hashlib.sha256(package.read_bytes()).hexdigest()
        for label, package in packages.items()
    }
    amd64_sha256 = hashes["amd64"]
    arm64_sha256 = hashes["arm64"]

    cask = DIST / "ocbrain.rb"
    cask.write_text(f"""cask "ocbrain" do
  version "{VERSION}"
  name "OCBrain"
  desc "Local-first OCBrain runtime for Intel and Apple Silicon Macs"
  homepage "https://github.com/1h0lde4/ocbrain-v4.1"

  on_intel do
    url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-macos-amd64.pkg"
    sha256 "{amd64_sha256}"
    pkg "ocbrain-macos-amd64.pkg"
  end

  on_arm do
    url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-macos-arm64.pkg"
    sha256 "{arm64_sha256}"
    pkg "ocbrain-macos-arm64.pkg"
  end

  uninstall launchctl: "io.ocbrain",
            pkgutil: "io.ocbrain",
            delete: [
              "/usr/local/bin/ocbrain",
              "/usr/local/bin/ocbrain-start",
              "/Library/LaunchAgents/io.ocbrain.plist",
              "/Library/Application Support/OCBrain",
            ]
end
""")
    print(f"[build] Homebrew Cask written: {cask}")

BUILDERS = {
    "binary":    build_binary,
    "deb":       build_deb,
    "rpm":       build_rpm_package,
    "rpm-spec":  build_rpm_spec,
    "arch":      build_pkgbuild,
    "windows":   build_nsis,
    "macos":     build_macos_pkg,
    "homebrew":  build_homebrew_cask,
}


def run_builder(target, builders=None):
    """Run one target (or all targets), returning a non-zero status on failure."""
    builders = BUILDERS if builders is None else builders
    if target == "all":
        clean("all")
        failed = []
        for name, builder in builders.items():
            try:
                builder()
            except Exception as exc:
                print(f"[build] {name} failed: {exc}", file=sys.stderr)
                failed.append(name)
        if failed:
            print(
                f"[build] Failed targets: {', '.join(failed)}",
                file=sys.stderr,
            )
            return 1
        return 0
    if target not in builders:
        print(
            f"Unknown target: {target}. Available: {list(builders.keys())}",
            file=sys.stderr,
        )
        return 2
    clean(target)
    try:
        builders[target]()
    except Exception as exc:
        print(
            f"[build] {target} failed: {exc}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    raise SystemExit(run_builder(target))
