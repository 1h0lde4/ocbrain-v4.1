#!/usr/bin/env python3
"""Exercise native Debian/RPM package install, upgrade, and removal on a disposable CI runner."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def _run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if check and result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {command!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def _assert_present(paths: list[Path]) -> None:
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise RuntimeError(f"package install omitted required files: {missing}")
    for binary in paths[:2]:
        if not os.access(binary, os.X_OK):
            raise RuntimeError(f"installed executable is not executable: {binary}")


def _assert_removed(paths: list[Path]) -> None:
    remaining = [str(path) for path in paths if path.exists()]
    if remaining:
        raise RuntimeError(f"package removal left managed files behind: {remaining}")


SENTINEL_CONTENT = "must survive package install, upgrade, and removal\n"


def _assert_sentinel_preserved(marker: Path) -> None:
    if not marker.is_file():
        raise RuntimeError(f"pre-existing user state sentinel was removed: {marker}")
    try:
        content = marker.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"pre-existing user state sentinel cannot be read: {marker}") from exc
    if content != SENTINEL_CONTENT:
        raise RuntimeError(f"pre-existing user state sentinel was modified: {marker}")


def _ensure_uninstalled() -> None:
    if _run(["dpkg-query", "-W", "ocbrain"], check=False).returncode == 0:
        raise RuntimeError("OCBrain Debian package is already installed on the CI runner")
    if _run(["rpm", "-q", "ocbrain"], check=False).returncode == 0:
        raise RuntimeError("OCBrain RPM package is already installed on the CI runner")


def _verify_deb(dist: Path, marker: Path) -> None:
    packages = sorted(dist.glob("*.deb"))
    payloads = sorted(path for path in dist.glob("ocbrain_*_amd64") if path.is_dir())
    if len(packages) != 1 or len(payloads) != 1:
        raise RuntimeError(f"expected one Debian package and payload tree, got {packages} / {payloads}")
    payload = payloads[0]
    control_path = payload / "DEBIAN" / "control"
    control = control_path.read_text(encoding="utf-8")
    match = re.search(r"(?m)^Version:\s*(\S+)\s*$", control)
    if not match:
        raise RuntimeError("Debian control file does not declare a Version")
    upgrade_version = match.group(1) + "+f08upgrade1"
    upgraded_control = re.sub(r"(?m)^Version:\s*\S+\s*$", f"Version: {upgrade_version}", control, count=1)
    with tempfile.TemporaryDirectory(prefix="ocbrain-deb-upgrade-") as temporary:
        upgrade_root = Path(temporary) / "payload"
        shutil.copytree(payload, upgrade_root)
        (upgrade_root / "DEBIAN" / "control").write_text(upgraded_control, encoding="utf-8")
        upgrade_package = Path(temporary) / "ocbrain-upgrade.deb"
        _run(["dpkg-deb", "--build", str(upgrade_root), str(upgrade_package)])
        _run(["sudo", "-n", "dpkg", "-i", str(packages[0])])
        deb_files = [
            Path("/usr/bin/ocbrain"), Path("/usr/bin/ocbrain-start"),
            Path("/usr/lib/systemd/user/ocbrain.service"),
            Path("/usr/share/applications/ocbrain.desktop"),
            Path("/usr/share/doc/ocbrain/LICENSE"), Path("/usr/share/doc/ocbrain/NOTICE"),
            Path("/usr/share/doc/ocbrain/copyright"),
            Path("/usr/share/doc/ocbrain/third-party-licenses-linux.json"),
            Path("/usr/share/doc/ocbrain/NOTICE.thirdparty"),
        ]
        _assert_present(deb_files)
        _run(["sudo", "-n", "dpkg", "-i", str(upgrade_package)])
        installed_version = _run(["dpkg-query", "-W", "-f=${Version}", "ocbrain"]).stdout.strip()
        if installed_version != upgrade_version:
            raise RuntimeError(f"Debian upgrade did not select {upgrade_version}: {installed_version}")
        _assert_present(deb_files)
        _assert_sentinel_preserved(marker)
        _run(["sudo", "-n", "dpkg", "--purge", "ocbrain"])
        _assert_removed(deb_files)
        _assert_sentinel_preserved(marker)
    print('[package-lifecycle] Debian install -> upgrade -> purge PASS')


def _build_rpm_upgrade(spec_path: Path, dist: Path, repo_root: Path, temporary: Path) -> Path:
    spec_text = spec_path.read_text(encoding="utf-8")
    if "Release: 1%{?dist}" not in spec_text:
        raise RuntimeError("RPM spec does not have the expected initial release number")
    version_match = re.search(r"(?m)^Version:\s*(\S+)\s*$", spec_text)
    if not version_match:
        raise RuntimeError("RPM spec does not declare Version")
    version = version_match.group(1)
    upgraded = spec_text.replace("Release: 1%{?dist}", "Release: 2%{?dist}", 1)
    changelog_pattern = re.compile(r"(?m)^(\* .* - )" + re.escape(version) + r"-1$")
    upgraded, count = changelog_pattern.subn(lambda match: match.group(1) + version + "-2", upgraded, count=1)
    if count != 1:
        raise RuntimeError("could not advance the RPM upgrade test changelog release")
    topdir = temporary / "rpmbuild"
    for name in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
        (topdir / name).mkdir(parents=True, exist_ok=True)
    upgrade_spec = topdir / "SPECS" / "ocbrain-upgrade.spec"
    upgrade_spec.write_text(upgraded, encoding="utf-8")
    sources = {
        "ocbrain-linux-amd64": dist / "ocbrain",
        "ocbrain-start-linux-amd64": dist / "ocbrain-start",
        "LICENSE": repo_root / "LICENSE",
        "NOTICE": repo_root / "NOTICE",
        "third-party-licenses-linux.json": dist / "third-party-licenses-linux.json",
        "NOTICE.thirdparty": dist / "NOTICE.thirdparty",
    }
    for name, source in sources.items():
        if not source.is_file():
            raise FileNotFoundError(f"RPM upgrade source is missing: {source}")
        shutil.copy2(source, topdir / "SOURCES" / name)
    _run(["rpmbuild", "-bb", "--define", f"_topdir {topdir}", str(upgrade_spec)])
    packages = sorted((topdir / "RPMS").rglob("*.rpm"))
    if len(packages) != 1:
        raise RuntimeError(f"RPM upgrade build produced {len(packages)} packages, expected one")
    return packages[0]


def _verify_rpm(dist: Path, repo_root: Path, marker: Path) -> None:
    packages = sorted(dist.glob("*.rpm"))
    if len(packages) != 1:
        raise RuntimeError(f"expected exactly one release RPM, found {packages}")
    with tempfile.TemporaryDirectory(prefix="ocbrain-rpm-upgrade-") as temporary_name:
        upgrade_package = _build_rpm_upgrade(
            dist / "ocbrain.spec", dist, repo_root, Path(temporary_name)
        )
        _run(["sudo", "-n", "rpm", "-i", "--nodeps", str(packages[0])])
        rpm_files = [
            Path("/usr/bin/ocbrain"), Path("/usr/bin/ocbrain-start"),
            Path("/usr/share/licenses/ocbrain/LICENSE"),
            Path("/usr/share/licenses/ocbrain/NOTICE"),
            Path("/usr/share/doc/ocbrain/third-party-licenses-linux.json"),
            Path("/usr/share/doc/ocbrain/NOTICE.thirdparty"),
        ]
        _assert_present(rpm_files)
        _run(["sudo", "-n", "rpm", "-U", "--nodeps", str(upgrade_package)])
        installed_version = _run(["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", "ocbrain"]).stdout.strip()
        spec_text = (dist / "ocbrain.spec").read_text(encoding="utf-8")
        version_match = re.search(r"(?m)^Version:\s*(\S+)\s*$", spec_text)
        expected_upgrade = f"{version_match.group(1)}-2" if version_match else None
        if expected_upgrade is None or not installed_version.startswith(expected_upgrade):
            raise RuntimeError(f"RPM upgrade did not select {expected_upgrade}: {installed_version}")
        _assert_present(rpm_files)
        _assert_sentinel_preserved(marker)
        _run(["sudo", "-n", "rpm", "-e", "ocbrain"])
        _assert_removed(rpm_files)
        _assert_sentinel_preserved(marker)
    print('[package-lifecycle] RPM install -> upgrade -> erase PASS')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    args = parser.parse_args()
    dist = args.dist.resolve()
    repo_root = args.repo_root.resolve()
    for tool in ("sudo", "dpkg", "dpkg-deb", "dpkg-query", "rpm", "rpmbuild"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"required native package verification tool is missing: {tool}")
    _ensure_uninstalled()
    state_root = Path.home() / ".local" / "share" / "ocbrain"
    state_root.mkdir(parents=True, exist_ok=True)
    marker = state_root / ".f08-package-lifecycle-sentinel"
    if marker.exists():
        raise RuntimeError(f"refusing to overwrite pre-existing user-state fixture: {marker}")
    marker.write_text(SENTINEL_CONTENT, encoding="utf-8")
    try:
        _verify_deb(dist, marker)
        _assert_sentinel_preserved(marker)
        _verify_rpm(dist, repo_root, marker)
        _assert_sentinel_preserved(marker)
        print("[package-lifecycle] Debian + RPM native package lifecycle PASS")
        return 0
    finally:
        _run(["sudo", "-n", "dpkg", "--purge", "ocbrain"], check=False)
        _run(["sudo", "-n", "rpm", "-e", "ocbrain"], check=False)
        marker.unlink(missing_ok=True)
        try:
            state_root.rmdir()
            state_root.parent.rmdir()
            state_root.parent.parent.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
