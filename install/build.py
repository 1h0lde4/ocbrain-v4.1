"""
install/build.py — Build OCBrain's native distribution artifacts.

Targets:
  binary   PyInstaller CLI and long-running service
  deb      Debian/Ubuntu package (requires Linux + dpkg-deb)
  windows  NSIS installer script (requires makensis to produce the setup EXE)
  macos    macOS package (requires macOS + pkgbuild)
  homebrew Homebrew cask definition for the macOS package
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = (ROOT / "version.txt").read_text(encoding="utf-8").strip()
DIST = ROOT / "dist"


def clean(target: str = "all") -> None:
    if target == "all":
        shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir(parents=True, exist_ok=True)


def _run_pyinstaller(entrypoint: Path, name: str, include_web: bool = False) -> None:
    """Build an independent executable for one public entry point."""
    separator = os.pathsep
    # The runtime registry scans this directory and imports modules dynamically.
    # Bundle module source files, but never ship user-trained weights or databases.
    module_bundle = DIST / "_runtime_modules"
    shutil.rmtree(module_bundle, ignore_errors=True)
    shutil.copytree(
        ROOT / "modules",
        module_bundle,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "weights", "knowledge.db"),
    )
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--name",
        name,
        "--paths",
        str(ROOT),
        "--add-data",
        f"{ROOT / 'config'}{separator}config",
        "--add-data",
        f"{module_bundle}{separator}modules",
        "--add-data",
        f"{ROOT / 'version.txt'}{separator}.",
        "--collect-submodules",
        "modules",
    ]
    if include_web:
        command.extend(
            [
                "--add-data",
                f"{ROOT / 'interface' / 'web'}{separator}interface/web",
            ]
        )
    subprocess.run(command + [str(entrypoint)], check=True, cwd=ROOT)


def build_binary() -> None:
    """Produce separate CLI and daemon binaries."""
    print("[build] Building OCBrain service...")
    _run_pyinstaller(ROOT / "main.py", "ocbrain-start", include_web=True)
    print("[build] Building OCBrain CLI...")
    _run_pyinstaller(ROOT / "interface" / "cli.py", "ocbrain")
    print("[build] Both executables are ready.")


def debian_user_service_unit() -> str:
    """Return a user service that follows the user's XDG data directory."""
    return """[Unit]
Description=OCBrain local cognitive service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/ocbrain-start
WorkingDirectory=%h
Restart=on-failure
RestartSec=5
UMask=0077

[Install]
WantedBy=default.target
"""


def build_deb() -> Path:
    """Build an amd64/arm64 Debian package containing the CLI and user service."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Debian packages must be built on Linux.")

    machine = os.uname().machine.lower()
    architectures = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }
    architecture = architectures.get(machine)
    if architecture is None:
        raise RuntimeError(f"Unsupported Debian package architecture: {machine}")
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+:~-]*", VERSION):
        raise RuntimeError(f"Invalid Debian package version: {VERSION!r}")

    cli_binary = DIST / "ocbrain"
    service_binary = DIST / "ocbrain-start"
    if not cli_binary.is_file() or not service_binary.is_file():
        raise FileNotFoundError("Run 'python install/build.py binary' before building the .deb.")
    if not shutil.which("dpkg-deb"):
        raise RuntimeError("dpkg-deb is required to build Debian packages.")

    package_root = DIST / f"ocbrain_{VERSION}_{architecture}"
    if package_root.exists():
        shutil.rmtree(package_root)

    bin_dir = package_root / "usr" / "bin"
    unit_dir = package_root / "usr" / "lib" / "systemd" / "user"
    control_dir = package_root / "DEBIAN"
    for directory in (bin_dir, unit_dir, control_dir):
        directory.mkdir(parents=True, exist_ok=True)

    shutil.copy2(cli_binary, bin_dir / "ocbrain")
    shutil.copy2(service_binary, bin_dir / "ocbrain-start")
    os.chmod(bin_dir / "ocbrain", 0o755)
    os.chmod(bin_dir / "ocbrain-start", 0o755)

    (unit_dir / "ocbrain.service").write_text(
        debian_user_service_unit(),
        encoding="utf-8",
    )

    (control_dir / "control").write_text(
        f"""Package: ocbrain
Version: {VERSION}
Section: utils
Priority: optional
Architecture: {architecture}
Maintainer: OCBrain Team <hello@ocbrain.io>
Homepage: https://github.com/1h0lde4/ocbrain-v4.1
Depends: libc6 (>= 2.35), libstdc++6, libgcc-s1, libgomp1, libssl3 | libssl3t64, libffi8, libsqlite3-0, libbz2-1.0, liblzma5, zlib1g, ca-certificates
Description: OCBrain local-first cognitive system
 OCBrain is a local-first cognitive runtime with a command-line client
 and a separate user-scoped background service.
""",
        encoding="utf-8",
    )

    output = DIST / f"ocbrain_{VERSION}_{architecture}.deb"
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(package_root), str(output)],
        check=True,
    )
    print(f"[build] Debian package created: {output}")
    return output


def build_windows() -> Path:
    """Generate an NSIS installer script; the release job runs makensis."""
    nsi = DIST / "ocbrain_installer.nsi"
    nsi.write_text(
        f"""Name "OCBrain {VERSION}"
OutFile "dist\\ocbrain-{VERSION}-setup.exe"
InstallDir "$PROGRAMFILES64\\OCBrain"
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
""",
        encoding="utf-8",
    )
    print(f"[build] NSIS installer script created: {nsi}")
    return nsi


def build_macos() -> Path:
    """Stage both binaries and a per-user LaunchAgent into a macOS .pkg."""
    if sys.platform != "darwin":
        raise RuntimeError("The macOS .pkg must be built on macOS.")
    if not shutil.which("pkgbuild"):
        raise RuntimeError("pkgbuild is required to create the macOS package.")

    package_root = DIST / "ocbrain-macos"
    if package_root.exists():
        shutil.rmtree(package_root)

    bin_dir = package_root / "usr" / "local" / "bin"
    agent_dir = package_root / "Library" / "LaunchAgents"
    bin_dir.mkdir(parents=True, exist_ok=True)
    agent_dir.mkdir(parents=True, exist_ok=True)

    for binary_name in ("ocbrain", "ocbrain-start"):
        source = DIST / binary_name
        if not source.is_file():
            raise FileNotFoundError(f"Missing {source}; build binaries first.")
        shutil.copy2(source, bin_dir / binary_name)
        os.chmod(bin_dir / binary_name, 0o755)

    (agent_dir / "io.ocbrain.plist").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>io.ocbrain</string>
  <key>ProgramArguments</key>
  <array><string>/usr/local/bin/ocbrain-start</string></array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/tmp/ocbrain.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/ocbrain.err</string>
</dict>
</plist>
""",
        encoding="utf-8",
    )

    output = DIST / "ocbrain-macos.pkg"
    subprocess.run(
        [
            "pkgbuild",
            "--identifier",
            "io.ocbrain",
            "--version",
            VERSION,
            "--root",
            str(package_root),
            str(output),
        ],
        check=True,
    )
    print(f"[build] macOS package created: {output}")
    return output


def build_homebrew_cask() -> Path:
    """Generate a cask definition for the macOS installer."""
    formula = DIST / "ocbrain.rb"
    formula.write_text(
        f"""cask "ocbrain" do
  version "{VERSION}"
  url "https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v{VERSION}/ocbrain-macos.pkg"
  name "OCBrain"
  desc "Local-first cognitive runtime"
  homepage "https://github.com/1h0lde4/ocbrain-v4.1"
  pkg "ocbrain-macos.pkg"
  uninstall pkgutil: "io.ocbrain"
end
""",
        encoding="utf-8",
    )
    print(f"[build] Homebrew cask written: {formula}")
    return formula


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    clean(target)

    builders = {
        "binary": build_binary,
        "deb": build_deb,
        "windows": build_windows,
        "macos": build_macos,
        "homebrew": build_homebrew_cask,
    }
    if target == "all":
        build_binary()
        if sys.platform.startswith("linux"):
            build_deb()
        elif sys.platform == "win32":
            build_windows()
        elif sys.platform == "darwin":
            build_macos()
            build_homebrew_cask()
        return 0
    builder = builders.get(target)
    if builder is None:
        print(f"Unknown target: {target}. Available: {', '.join(builders)}", file=sys.stderr)
        return 2
    builder()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
