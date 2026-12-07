"""
install/build.py — CI packaging script.
Run by GitHub Actions on every tagged release.
Builds .deb, .rpm, PKGBUILD, .exe (NSIS), .pkg (macOS) from one script.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT    = Path(__file__).parent.parent
VERSION = (ROOT / "version.txt").read_text().strip() if (ROOT / "version.txt").exists() else "1.0.0"
DIST    = ROOT / "dist"


def clean(target="all"):
    if target == "all":
        if DIST.exists():
            shutil.rmtree(DIST)
        DIST.mkdir(parents=True)
    else:
        DIST.mkdir(parents=True, exist_ok=True)


def _run_pyinstaller(entrypoint: Path, name: str, include_web: bool = False) -> None:
    """Build one frozen entry point without conflating the CLI and server."""
    sep = os.pathsep
    command = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--clean", "--noconfirm",
        "--name", name,
        "--paths", str(ROOT),
        "--add-data", f"{ROOT / 'config'}{sep}config",
    ]
    if include_web:
        command.extend([
            "--add-data", f"{ROOT / 'interface' / 'web'}{sep}interface/web",
        ])
    subprocess.run(command + [str(entrypoint)], check=True, cwd=ROOT)


def build_binary():
    """Build the interactive client and the long-running service separately."""
    print("[build] Building OCBrain service binary...")
    _run_pyinstaller(ROOT / "main.py", "ocbrain-start", include_web=True)
    print("[build] Building OCBrain CLI binary...")
    _run_pyinstaller(ROOT / "interface" / "cli.py", "ocbrain")
    print("[build] CLI and service binaries built.")


def build_deb():
    """Build a Debian package containing the CLI, service binary, and user unit."""
    print("[build] Building .deb...")
    machine = os.uname().machine.lower()
    architectures = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    architecture = architectures.get(machine)
    if architecture is None:
        raise RuntimeError(f"Unsupported Debian package architecture: {machine}")

    if not re.fullmatch(r"[0-9][A-Za-z0-9.+:~\\-]*", VERSION):
        raise RuntimeError(f"Invalid Debian package version: {VERSION!r}")

    cli_binary = DIST / ("ocbrain.exe" if os.name == "nt" else "ocbrain")
    service_binary = DIST / ("ocbrain-start.exe" if os.name == "nt" else "ocbrain-start")
    if not cli_binary.is_file() or not service_binary.is_file():
        raise FileNotFoundError("Build both 'ocbrain' and 'ocbrain-start' binaries before building the .deb")

    pkg_dir = DIST / f"ocbrain_{VERSION}_{architecture}"
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    bin_dir = pkg_dir / "usr" / "bin"
    unit_dir = pkg_dir / "usr" / "lib" / "systemd" / "user"
    bin_dir.mkdir(parents=True, exist_ok=True)
    unit_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(cli_binary, bin_dir / "ocbrain")
    shutil.copy2(service_binary, bin_dir / "ocbrain-start")
    os.chmod(bin_dir / "ocbrain", 0o755)
    os.chmod(bin_dir / "ocbrain-start", 0o755)

    (unit_dir / "ocbrain.service").write_text("""[Unit]
Description=OCBrain local cognitive service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/ocbrain-start
WorkingDirectory=%h
Environment=OCBRAIN_DATA_DIR=%h/.local/share/ocbrain
Restart=on-failure
RestartSec=5
UMask=0077

[Install]
WantedBy=default.target
""", encoding="utf-8")

    control_dir = pkg_dir / "DEBIAN"
    control_dir.mkdir(parents=True, exist_ok=True)
    (control_dir / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Section: utils
Priority: optional
Architecture: {architecture}
Maintainer: OCBrain Team <hello@ocbrain.io>
Depends: libc6 (>= 2.35), libstdc++6, libgcc-s1, libgomp1, ca-certificates
Description: OCBrain local-first cognitive system
 OCBrain is a local-first cognitive runtime with a command-line client
 and a separate user-scoped background service.
""", encoding="utf-8")

    output = DIST / f"ocbrain_{VERSION}_{architecture}.deb"
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(pkg_dir), str(output)],
        check=True,
    )
    print(f"[build] .deb built: {output}")

def build_rpm_spec():
    """Generate .spec file for RPM build (Fedora/RHEL/COPR)."""
    print("[build] Generating .spec for RPM...")
    spec = DIST / "ocbrain.spec"
    spec.write_text(f"""Name:    ocbrain
Version: {VERSION}
Release: 1%{{?dist}}
Summary: Local AI assistant with self-learning modules
License: MIT
URL:     https://github.com/1h0lde4/ocbrain-v4.1

%description
OCBrain is a local self-learning AI brain for OpenClaw.

%install
mkdir -p %{{buildroot}}/usr/local/bin
install -m 755 ocbrain %{{buildroot}}/usr/local/bin/ocbrain

%files
/usr/local/bin/ocbrain

%changelog
* $(date '+%a %b %d %Y') OCBrain Team - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_pkgbuild():
    """Generate PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"
    pb.write_text(f"""# Maintainer: OCBrain Team <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/ocbrain-v4.1"
license=('MIT')
depends=('python>=3.11')
source=("https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-linux-amd64")
sha256sums=('SKIP')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/local/bin/ocbrain"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")


def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
    nsi = DIST / "ocbrain_installer.nsi"
    nsi.write_text(f"""!define APP_NAME "OCBrain"
!define APP_VERSION "{VERSION}"
!define INSTALL_DIR "$PROGRAMFILES64\\OCBrain"

Name "${{APP_NAME}} ${{APP_VERSION}}"
OutFile "dist\\ocbrain-{VERSION}-setup.exe"
InstallDir "${{INSTALL_DIR}}"
RequestExecutionLevel admin

Section "Install"
  SetOutPath "$INSTDIR"
  File "dist\\ocbrain.exe"
  File "dist\\ocbrain-start.exe"
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain-start.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain-start.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
  Delete "$INSTDIR\\ocbrain-start.exe"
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
  <key>ProgramArguments</key>  <array><string>/usr/local/bin/ocbrain-start</string></array>
  <key>RunAtLoad</key>         <true/>
  <key>KeepAlive</key>         <true/>
  <key>StandardOutPath</key>   <string>/tmp/ocbrain.log</string>
  <key>StandardErrorPath</key> <string>/tmp/ocbrain.err</string>
</dict>
</plist>
""")
    print("[build] macOS LaunchAgent plist written.")

    # Also build usr/local/bin structure for the binary if it was already built
    bin_dir = pkg_dir / "usr" / "local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for binary_name in ("ocbrain", "ocbrain-start"):
        src_bin = DIST / binary_name
        if src_bin.exists():
            shutil.copy2(src_bin, bin_dir / binary_name)
            os.chmod(bin_dir / binary_name, 0o755)
            print(f"[build] macOS {binary_name} binary copied to package root.")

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


def build_homebrew_formula():
    """Update Homebrew tap formula."""
    print("[build] Generating Homebrew formula...")
    formula = DIST / "ocbrain.rb"
    formula.write_text(f"""cask "ocbrain" do
  version "{VERSION}"
  url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-macos.pkg"
  name "OCBrain"
  desc "Local-first cognitive runtime"
  homepage "https://github.com/1h0lde4/ocbrain-v4.1"
  pkg "ocbrain-macos.pkg"
  uninstall pkgutil: "io.ocbrain"
end
""")
    print(f"[build] Homebrew formula written: {formula}")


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
        "homebrew":  build_homebrew_formula,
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
"""
install/build.py — CI packaging script.
Run by GitHub Actions on every tagged release.
Builds .deb, .rpm, PKGBUILD, .exe (NSIS), .pkg (macOS) from one script.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT    = Path(__file__).parent.parent
VERSION = (ROOT / "version.txt").read_text().strip() if (ROOT / "version.txt").exists() else "1.0.0"
DIST    = ROOT / "dist"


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
    print("[build] Binary built.")


def build_deb():
    """Build .deb package for Debian/Ubuntu."""
    print("[build] Building .deb...")
    pkg_dir = DIST / f"ocbrain_{VERSION}_amd64"
    for sub in ["DEBIAN", "usr/local/bin", "lib/systemd/user",
                "usr/share/applications"]:
        (pkg_dir / sub).mkdir(parents=True, exist_ok=True)

    # Control file
    (pkg_dir / "DEBIAN" / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Architecture: amd64
Maintainer: OCBrain Team <hello@ocbrain.io>
Depends: python3 (>= 3.11)
Description: OCBrain — local self-learning AI brain for OpenClaw
""")

    # Binary
    shutil.copy(ROOT / "dist" / "ocbrain", pkg_dir / "usr/local/bin/ocbrain")
    os.chmod(pkg_dir / "usr/local/bin/ocbrain", 0o755)

    # Systemd user service
    (pkg_dir / "lib/systemd/user/ocbrain.service").write_text("""[Unit]
Description=OCBrain
After=network.target

[Service]
ExecStart=/usr/local/bin/ocbrain
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")

    # Desktop entry
    (pkg_dir / "usr/share/applications/ocbrain.desktop").write_text("""[Desktop Entry]
Name=OCBrain
Exec=/usr/local/bin/ocbrain
Icon=ocbrain
Type=Application
Categories=Utility;
""")

    subprocess.run(["dpkg-deb", "--build", str(pkg_dir)], check=True)
    print(f"[build] .deb built: {pkg_dir}.deb")


def build_rpm_spec():
    """Generate .spec file for RPM build (Fedora/RHEL/COPR)."""
    print("[build] Generating .spec for RPM...")
    spec = DIST / "ocbrain.spec"
    spec.write_text(f"""Name:    ocbrain
Version: {VERSION}
Release: 1%{{?dist}}
Summary: Local AI assistant with self-learning modules
License: MIT
URL:     https://github.com/1h0lde4/OCBrain

%description
OCBrain is a local self-learning AI brain for OpenClaw.

%install
mkdir -p %{{buildroot}}/usr/local/bin
install -m 755 ocbrain %{{buildroot}}/usr/local/bin/ocbrain

%files
/usr/local/bin/ocbrain

%changelog
* $(date '+%a %b %d %Y') OCBrain Team - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_pkgbuild():
    """Generate PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"
    pb.write_text(f"""# Maintainer: OCBrain Team <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/OCBrain"
license=('MIT')
depends=('python>=3.11')
source=("https://github.com/1h0lde4/OCBrain/releases/download/v{VERSION}/ocbrain-linux-amd64")
sha256sums=('SKIP')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/local/bin/ocbrain"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")


def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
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
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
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


def build_homebrew_formula():
    """Update Homebrew tap formula."""
    print("[build] Generating Homebrew formula...")
    formula = DIST / "ocbrain.rb"
    formula.write_text(f"""cask "ocbrain" do
  version "{VERSION}"
  url "https://github.com/1h0lde4/OCBrain/releases/download/v{VERSION}/ocbrain-macos.pkg"
  name "OCBrain"
  desc "Local AI assistant with self-learning expert modules"
  homepage "https://ocbrain.io"
  app "OCBrain.app"
end
""")
    print(f"[build] Homebrew formula written: {formula}")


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
        "homebrew":  build_homebrew_formula,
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
