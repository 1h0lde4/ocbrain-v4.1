#!/usr/bin/env python3
"""Validate platform release audit reports."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from complete_license_inventory import license_texts_are_missing

PLATFORMS = ("linux", "windows")
MACOS_ARCHITECTURES = ("amd64", "arm64")
SENTINELS = {"UNKNOWN", "NOASSERTION"}
COMMON_LICENSE_FALLBACKS = {"Apache-2.0"}


def _load_json(path: Path):
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"required JSON asset is missing or empty: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"asset is not valid UTF-8 JSON: {path}: {exc}") from exc


def validate_sbom(path: Path) -> None:
    data = _load_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"SBOM is not a JSON object: {path}")
    if data.get("bomFormat") != "CycloneDX":
        raise ValueError(f"SBOM is not a CycloneDX document: {path}")
    components = data.get("components")
    if not isinstance(components, list) or not components:
        raise ValueError(f"SBOM has no component inventory: {path}")
    for index, component in enumerate(components):
        if not isinstance(component, dict) or not str(component.get("name", "")).strip():
            raise ValueError(f"SBOM component {index} is malformed: {path}")


def validate_license_report(path: Path) -> None:
    records = _load_json(path)
    if not isinstance(records, list) or not records:
        raise ValueError(f"license inventory is empty or malformed: {path}")
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"license record {index} is malformed in {path}")
        if "LicenseFiles" in record or "NoticeFiles" in record:
            raise ValueError(
                f"license record {index} contains suppressed path fields in {path}"
            )
        name = record.get("Name")
        version = record.get("Version")
        license_value = record.get("License")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"license record {index} has no package name in {path}")
        if not isinstance(version, str) or not version.strip():
            raise ValueError(f"license record {index} has no version in {path}")
        if (
            not isinstance(license_value, str)
            or not license_value.strip()
            or license_value.strip().upper() in SENTINELS
        ):
            raise ValueError(f"license record {index} has no identified license in {path}")
        try:
            missing = license_texts_are_missing(record, f"{name} {version}")
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        if missing:
            names = [
                value.strip() for value in license_value.split(";") if value.strip()
            ]
            if not names or any(value not in COMMON_LICENSE_FALLBACKS for value in names):
                raise ValueError(
                    f"missing verbatim license text for {name} {version} in {path}"
                )


def validate_freeze(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"freeze snapshot is missing or empty: {path}")
    try:
        lines = [
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"cannot read freeze snapshot {path}: {exc}") from exc
    if not lines or not any("==" in line for line in lines):
        raise ValueError(f"freeze snapshot has no pinned package records: {path}")


def validate_release_directory(release_dir: Path | str) -> None:
    directory = Path(release_dir)
    if not directory.is_dir():
        raise ValueError(f"release asset directory is missing: {directory}")
    for platform in PLATFORMS:
        validate_sbom(directory / f"build-environment-{platform}.sbom.cdx.json")
        validate_freeze(directory / f"build-environment-{platform}.freeze.txt")
        validate_license_report(directory / f"third-party-licenses-{platform}.json")

    for architecture in MACOS_ARCHITECTURES:
        validate_sbom(directory / f"build-environment-macos-{architecture}.sbom.cdx.json")
        validate_freeze(directory / f"build-environment-macos-{architecture}.freeze.txt")
        validate_license_report(directory / f"third-party-licenses-macos-{architecture}.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "release_dir",
        type=Path,
        help="directory containing downloaded release assets",
    )
    args = parser.parse_args(argv)

    try:
        validate_release_directory(args.release_dir)
    except ValueError as exc:
        print(f"[release-assets] ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"[release-assets] OK: validated platform audit reports in {args.release_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
