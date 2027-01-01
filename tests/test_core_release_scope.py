"""The OCBrain core release pipeline must not include Android release paths."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE_RELEASE_PATHS = (
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    ".github/workflows/release-publish.yml",
    "install.sh",
    "setup.sh",
    "install/build.py",
    "scripts/build_and_verify_arch_package.sh",
    "scripts/complete_license_inventory.py",
    "scripts/generate_third_party_notice.py",
    "scripts/verify_cpu_release_build.py",
    "scripts/verify_linux_package_lifecycle.py",
    "scripts/verify_macos_package_lifecycle.sh",
    "scripts/verify_python_distributions.py",
    "scripts/verify_release_assets.py",
    "scripts/verify_windows_installer_lifecycle.ps1",
)
ANDROID_RELEASE_REFERENCE = re.compile(
    r"\b(?:android|termux|apk|python-for-android|p4a|fdroid)\b",
    re.IGNORECASE,
)


def test_core_workflows_and_packaging_scripts_have_no_android_release_paths():
    for relative_path in CORE_RELEASE_PATHS:
        path = ROOT / relative_path
        source = path.read_text(encoding="utf-8")
        for line_number, line in enumerate(source.splitlines(), start=1):
            assert not ANDROID_RELEASE_REFERENCE.search(line), (
                f"{relative_path}:{line_number} retains an Android-specific "
                f"core release reference: {line.strip()}"
            )
