#!/usr/bin/env python3
"""Generate comprehensive third-party NOTICE file from license inventory.

This script reads the pip-licenses JSON report (after complete_license_inventory.py
has filled in missing LicenseTexts) and generates a consolidated NOTICE file
with attribution for all third-party dependencies.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


SENTINELS = {"UNKNOWN", "NOASSERTION"}


def load_license_report(path: Path) -> list[dict]:
    """Load and validate the license inventory JSON report."""
    if not path.is_file():
        raise FileNotFoundError(f"License report not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid license report: {path}: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError(f"License report is not a list: {path}")
    return data


def extract_notice_text(record: dict) -> list[str]:
    """Extract usable NOTICE text from a license record."""
    notice_text = record.get("NoticeText")
    results: list[str] = []
    if notice_text is None:
        return results
    if isinstance(notice_text, str):
        stripped = notice_text.strip()
        if stripped and stripped.upper() not in SENTINELS:
            results.append(stripped)
    elif isinstance(notice_text, list):
        for item in notice_text:
            if isinstance(item, str):
                stripped = item.strip()
                if stripped and stripped.upper() not in SENTINELS:
                    results.append(stripped)
    return results


def format_license_value(license_val: str) -> str:
    """Format license value for display."""
    return license_val.strip() if isinstance(license_val, str) else str(license_val)


def generate_notice(records: list[dict]) -> str:
    """Generate the comprehensive third-party NOTICE content."""
    lines: list[str] = []
    lines.append("OCBrain Third-Party Notices")
    lines.append("==========================")
    lines.append("")
    lines.append(
        "This file aggregates attribution information for all "
        "third-party dependencies used by OCBrain, as discovered from "
        "installed package RECORD files and license metadata."
    )
    lines.append("")

    for record in sorted(records, key=lambda r: r.get("Name", "").lower()):
        name = record.get("Name", "Unknown")
        version = record.get("Version", "Unknown")
        license_val = format_license_value(record.get("License", "Unknown"))

        lines.append("---")
        lines.append(f"Package: {name} ({version})")
        lines.append(f"License: {license_val}")
        lines.append("")

        notices = extract_notice_text(record)
        if notices:
            lines.append("Attribution:")
            for notice in notices:
                lines.append(notice)
            lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate third-party NOTICE file from license inventory"
    )
    parser.add_argument(
        "--report", type=Path, required=True, help="Path to pip-licenses JSON report"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="Output NOTICE file path"
    )
    args = parser.parse_args()

    try:
        records = load_license_report(args.report)
        notice_content = generate_notice(records)
        args.output.write_text(notice_content, encoding="utf-8")
        print(f"Generated {args.output} with {len(records)} packages")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
