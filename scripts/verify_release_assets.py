#!/usr/bin/env python3
"""Validate platform release audit reports."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath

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


def validate_notice_scan(record: dict, label: str, path: Path) -> None:
    scan = record.get("NoticeFileScan")
    if not isinstance(scan, dict):
        raise ValueError(f"{label} has no bounded NOTICE scan receipt in {path}")
    status = scan.get("status")
    allowed = {
        "verified-record-listed-notice-files",
        "no-record-listed-notice-files",
        "record-unavailable",
        "distribution-unavailable",
    }
    if status not in allowed:
        raise ValueError(f"{label} has an unsupported NOTICE scan status in {path}: {status!r}")

    record_entries = scan.get("recordEntries")
    matched_files = scan.get("matchedFiles")
    if isinstance(matched_files, bool) or not isinstance(matched_files, int) or matched_files < 0:
        raise ValueError(f"{label} has an invalid NOTICE matchedFiles count in {path}")
    sources = record.get("NoticeTextSources")
    if not isinstance(sources, list):
        raise ValueError(f"{label} has no NOTICE source list in {path}")

    notice_text = record.get("NoticeText")
    if isinstance(notice_text, str):
        notice_texts = [] if notice_text.strip().upper() in SENTINELS or not notice_text.strip() else [notice_text]
    elif notice_text is None:
        notice_texts = []
    elif isinstance(notice_text, list) and all(isinstance(item, str) for item in notice_text):
        notice_texts = [item for item in notice_text if item.strip() and item.strip().upper() not in SENTINELS]
    else:
        raise ValueError(f"{label} has malformed NoticeText in {path}")

    if status == "verified-record-listed-notice-files":
        if isinstance(record_entries, bool) or not isinstance(record_entries, int) or record_entries < matched_files:
            raise ValueError(f"{label} has invalid NOTICE RECORD entry counts in {path}")
        if matched_files == 0 or len(sources) != matched_files:
            raise ValueError(f"{label} NOTICE source count does not match verified files in {path}")
        if not notice_texts:
            raise ValueError(f"{label} has verified NOTICE files but no NOTICE text in {path}")
    elif status == "no-record-listed-notice-files":
        if isinstance(record_entries, bool) or not isinstance(record_entries, int) or record_entries < 0 or matched_files != 0 or sources:
            raise ValueError(f"{label} has inconsistent no-NOTICE scan evidence in {path}")
    elif status == "record-unavailable":
        if record_entries is not None or matched_files != 0 or sources:
            raise ValueError(f"{label} has inconsistent unavailable-RECORD evidence in {path}")
    elif status == "distribution-unavailable":
        detail = scan.get("detail")
        if not isinstance(detail, str) or not detail.strip() or record_entries is not None or matched_files != 0 or sources:
            raise ValueError(f"{label} has inconsistent unavailable-distribution evidence in {path}")

    for source in sources:
        if not isinstance(source, dict):
            raise ValueError(f"{label} has a malformed NOTICE source record in {path}")
        relative = PurePosixPath(str(source.get("path", "")))
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError(f"{label} has an unsafe NOTICE source path in {path}")
        digest = source.get("sha256")
        record_hash = source.get("recordHash")
        size = source.get("bytes")
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError(f"{label} has an invalid NOTICE SHA-256 in {path}")
        if not isinstance(record_hash, str) or not record_hash.startswith("sha256=") or len(record_hash) <= len("sha256="):
            raise ValueError(f"{label} has an invalid NOTICE RECORD hash in {path}")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError(f"{label} has an invalid NOTICE byte count in {path}")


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
        validate_notice_scan(record, f"{name} {version}", path)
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
