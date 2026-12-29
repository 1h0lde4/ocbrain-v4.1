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
    for sub in ["DEBIAN", "usr/local/bin", "lib/systemd/user",
                "usr/share/applications", "usr/share/doc/ocbrain"]:
        (pkg_dir / sub).mkdir(parents=True, exist_ok=True)

    # Control file
    (pkg_dir / "DEBIAN" / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Architecture: amd64
Maintainer: Moncif <hello@ocbrain.io>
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

    copy_license_documents(pkg_dir / "usr/share/doc/ocbrain")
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
License: Apache-2.0
URL:     https://github.com/1h0lde4/OCBrain
Source0: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE
Source1: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE

%description
OCBrain is a local self-learning AI brain for OpenClaw.

%install
mkdir -p %{{buildroot}}/usr/local/bin
install -m 755 ocbrain %{{buildroot}}/usr/local/bin/ocbrain
install -D -m 644 %{{SOURCE0}} %{{buildroot}}/usr/share/licenses/ocbrain/LICENSE
install -D -m 644 %{{SOURCE1}} %{{buildroot}}/usr/share/licenses/ocbrain/NOTICE

%files
/usr/local/bin/ocbrain
%license /usr/share/licenses/ocbrain/LICENSE
%license /usr/share/licenses/ocbrain/NOTICE

%changelog
* $(date '+%a %b %d %Y') Moncif - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_pkgbuild():
    """Generate PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"
    pb.write_text(f"""# Maintainer: Moncif <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/OCBrain"
license=('Apache')
depends=('python>=3.11')
source=(
  "ocbrain-linux-amd64::https://github.com/1h0lde4/OCBrain/releases/download/v{VERSION}/ocbrain-linux-amd64"
  "LICENSE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE"
  "NOTICE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE"
)
sha256sums=('SKIP' 'SKIP' 'SKIP')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/local/bin/ocbrain"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/ocbrain/LICENSE"
  install -Dm644 "$srcdir/NOTICE" "$pkgdir/usr/share/licenses/ocbrain/NOTICE"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")


def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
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
  File "LICENSE"
  File "NOTICE"
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
  Delete "$INSTDIR\\LICENSE"
  Delete "$INSTDIR\\NOTICE"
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
    copy_license_documents(pkg_dir / "usr/share/doc/ocbrain")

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
  license "Apache-2.0"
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
    for sub in ["DEBIAN", "usr/local/bin", "lib/systemd/user",
                "usr/share/applications", "usr/share/doc/ocbrain"]:
        (pkg_dir / sub).mkdir(parents=True, exist_ok=True)

    # Control file
    (pkg_dir / "DEBIAN" / "control").write_text(f"""Package: ocbrain
Version: {VERSION}
Architecture: amd64
Maintainer: Moncif <hello@ocbrain.io>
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

    copy_license_documents(pkg_dir / "usr/share/doc/ocbrain")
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
License: Apache-2.0
URL:     https://github.com/1h0lde4/OCBrain
Source0: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE
Source1: https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE

%description
OCBrain is a local self-learning AI brain for OpenClaw.

%install
mkdir -p %{{buildroot}}/usr/local/bin
install -m 755 ocbrain %{{buildroot}}/usr/local/bin/ocbrain
install -D -m 644 %{{SOURCE0}} %{{buildroot}}/usr/share/licenses/ocbrain/LICENSE
install -D -m 644 %{{SOURCE1}} %{{buildroot}}/usr/share/licenses/ocbrain/NOTICE

%files
/usr/local/bin/ocbrain
%license /usr/share/licenses/ocbrain/LICENSE
%license /usr/share/licenses/ocbrain/NOTICE

%changelog
* $(date '+%a %b %d %Y') Moncif - {VERSION}-1
- Release {VERSION}
""")
    print(f"[build] .spec written: {spec}")


def build_pkgbuild():
    """Generate PKGBUILD for AUR (Arch Linux)."""
    print("[build] Generating PKGBUILD for AUR...")
    pb = DIST / "PKGBUILD"
    pb.write_text(f"""# Maintainer: Moncif <hello@ocbrain.io>
pkgname=ocbrain
pkgver={VERSION}
pkgrel=1
pkgdesc="Local AI assistant with self-learning expert modules"
arch=('x86_64')
url="https://github.com/1h0lde4/OCBrain"
license=('Apache')
depends=('python>=3.11')
source=(
  "ocbrain-linux-amd64::https://github.com/1h0lde4/OCBrain/releases/download/v{VERSION}/ocbrain-linux-amd64"
  "LICENSE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/LICENSE"
  "NOTICE::https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v{VERSION}/NOTICE"
)
sha256sums=('SKIP' 'SKIP' 'SKIP')

package() {{
  install -Dm755 "$srcdir/ocbrain-linux-amd64" "$pkgdir/usr/local/bin/ocbrain"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/ocbrain/LICENSE"
  install -Dm644 "$srcdir/NOTICE" "$pkgdir/usr/share/licenses/ocbrain/NOTICE"
}}
""")
    print(f"[build] PKGBUILD written: {pb}")


def build_nsis():
    """Generate NSIS installer script for Windows."""
    print("[build] Generating NSIS script for Windows...")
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
  File "LICENSE"
  File "NOTICE"
  CreateShortCut "$DESKTOP\\OCBrain.lnk" "$INSTDIR\\ocbrain.exe"
  WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Run" "OCBrain" "$INSTDIR\\ocbrain.exe"
  WriteUninstaller "$INSTDIR\\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\\ocbrain.exe"
  Delete "$INSTDIR\\LICENSE"
  Delete "$INSTDIR\\NOTICE"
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
    copy_license_documents(pkg_dir / "usr/share/doc/ocbrain")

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
  license "Apache-2.0"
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
