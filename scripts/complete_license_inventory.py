#!/usr/bin/env python3
"""Complete missing pip-licenses LicenseTexts from verified installed files.

pip-licenses 6.x populates LicenseTexts from distribution ``License-File``
metadata.  Some installed distributions (for example mdurl, tomli_w and scipy
in the reviewed build environment) do not declare those metadata entries even
though their installed ``RECORD`` files list license files and carry SHA-256
hashes for them.

This script fills missing LicenseTexts values only from files listed in the
matching installed distribution's RECORD, after verifying the RECORD hash and
size.  The report records the relative file path and verified digest in
``LicenseTextSources``.  It does not invent license texts, does not overwrite
already supplied texts, and fails closed with an explicit package list if a
missing text cannot be verified.  A plain ``Apache-2.0`` record may remain
without an embedded text because the Debian copyright builder references the
Debian common-licenses copy for that fallback.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.metadata
import json
import os
import re
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Iterable

SENTINELS = {"UNKNOWN", "NOASSERTION"}
COMMON_LICENSE_FALLBACKS = {"Apache-2.0"}
LICENSE_NAME_RE = re.compile(
    r"^(?:LICEN[CS]E|COPYING|COPYRIGHT|UNLICENSE)(?:[._-].*)?$",
    re.IGNORECASE,
)


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def license_texts_are_missing(record: dict, label: str) -> bool:
    """Return True only for an absent or wholly placeholder LicenseTexts field."""
    value = record.get("LicenseTexts")
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or stripped.upper() in SENTINELS
    if not isinstance(value, list):
        raise ValueError(f"{label}: LicenseTexts is not a string or list")
    if not value:
        return True

    missing_flags: list[bool] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{label}: LicenseTexts contains a non-string entry")
        stripped = item.strip()
        missing_flags.append(not stripped or stripped.upper() in SENTINELS)
    if all(missing_flags):
        return True
    if any(missing_flags):
        raise ValueError(f"{label}: LicenseTexts mixes placeholder and text entries")
    return False


def _allowed_common_license_fallback(license_value: str) -> bool:
    names = [part.strip() for part in license_value.split(";") if part.strip()]
    return bool(names) and all(name in COMMON_LICENSE_FALLBACKS for name in names)


def _find_distribution(
    name: str,
    version: str,
    search_paths: Iterable[str] | None,
) -> importlib.metadata.Distribution:
    target = normalize_name(name)
    if search_paths is None:
        candidates = importlib.metadata.distributions()
    else:
        candidates = importlib.metadata.distributions(path=list(search_paths))

    matches = []
    for dist in candidates:
        metadata_name = dist.metadata.get("Name")
        if not metadata_name or normalize_name(metadata_name) != target:
            continue
        if dist.version != version:
            continue
        matches.append(dist)

    if not matches:
        raise LookupError(
            f"installed distribution {name} {version} was not found in the target Python environment"
        )
    if len(matches) > 1:
        raise LookupError(
            f"multiple installed distributions match {name} {version}; refusing an ambiguous lookup"
        )
    return matches[0]


def _collect_verified_license_texts(
    dist: importlib.metadata.Distribution,
    name: str,
    version: str,
) -> tuple[list[str], list[dict[str, object]]]:
    entries = [
        entry
        for entry in (dist.files or [])
        if LICENSE_NAME_RE.match(PurePosixPath(str(entry)).name)
    ]
    if not entries:
        raise LookupError(
            f"installed distribution {name} {version} has no RECORD-listed license files"
        )

    try:
        base = Path(dist.locate_file("")).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"{name} {version}: cannot resolve distribution root: {exc}") from exc

    texts: list[str] = []
    sources: list[dict[str, object]] = []
    seen_paths: set[str] = set()

    for entry in sorted(entries, key=lambda item: str(item)):
        relative = PurePosixPath(str(entry))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(
                f"{name} {version}: unsafe license file path in RECORD: {relative}"
            )
        if str(relative) in seen_paths:
            raise ValueError(
                f"{name} {version}: duplicate license file path in RECORD: {relative}"
            )
        seen_paths.add(str(relative))

        file_hash = entry.hash
        if file_hash is None or file_hash.mode != "sha256" or not file_hash.value:
            raise ValueError(
                f"{name} {version}: RECORD has no verifiable sha256 hash for {relative}"
            )

        try:
            resolved = Path(entry.locate()).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError(
                f"{name} {version}: cannot resolve license file {relative}: {exc}"
            ) from exc
        if not resolved.is_relative_to(base) or not resolved.is_file():
            raise ValueError(
                f"{name} {version}: license file escapes the distribution root or is not a regular file: {relative}"
            )

        try:
            data = resolved.read_bytes()
        except OSError as exc:
            raise ValueError(
                f"{name} {version}: cannot read license file {relative}: {exc}"
            ) from exc

        digest = hashlib.sha256(data).hexdigest()
        encoded = base64.urlsafe_b64encode(bytes.fromhex(digest)).rstrip(b"=").decode("ascii")
        if encoded != file_hash.value:
            raise ValueError(
                f"{name} {version}: RECORD sha256 verification failed for {relative}"
            )
        if entry.size is not None and len(data) != entry.size:
            raise ValueError(
                f"{name} {version}: RECORD size verification failed for {relative}"
            )

        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"{name} {version}: license file {relative} is not valid UTF-8 text"
            ) from exc
        if not text.strip():
            raise ValueError(f"{name} {version}: license file {relative} is empty")

        texts.append(text)
        sources.append(
            {
                "path": str(relative),
                "sha256": digest,
                "recordHash": f"sha256={file_hash.value}",
                "bytes": len(data),
            }
        )

    return texts, sources


def complete_report(
    report_path: Path | str,
    *,
    search_paths: Iterable[str] | None = None,
) -> tuple[list[str], list[str], bool]:
    """Complete a pip-licenses JSON report in place.

    Returns ``(completed, allowed_fallbacks, changed)``.  Raises ValueError
    when a missing text cannot be resolved and is not an allowed plain
    Apache-2.0 fallback.
    """
    report_path = Path(report_path)
    try:
        records = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"cannot read a valid third-party license inventory: {report_path}"
        ) from exc

    if not isinstance(records, list) or not records:
        raise ValueError(f"third-party license inventory is empty or malformed: {report_path}")

    completed: list[str] = []
    allowed_fallbacks: list[str] = []
    unresolved: list[str] = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"malformed third-party license record at index {index}")
        name = record.get("Name")
        version = record.get("Version")
        license_value = record.get("License")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"third-party license record {index} has no package name")
        if not isinstance(version, str) or not version.strip():
            raise ValueError(f"third-party license record for {name!r} has no version")
        if (
            not isinstance(license_value, str)
            or not license_value.strip()
            or license_value.strip().upper() in SENTINELS
        ):
            raise ValueError(
                f"third-party license record for {name} has no identified license"
            )

        label = f"{name} {version}"
        if not license_texts_are_missing(record, label):
            continue

        try:
            dist = _find_distribution(name, version, search_paths)
            texts, sources = _collect_verified_license_texts(dist, name, version)
        except (LookupError, ValueError) as exc:
            if _allowed_common_license_fallback(license_value):
                allowed_fallbacks.append(f"{label} ({exc})")
            else:
                unresolved.append(f"{label} [{license_value}]: {exc}")
            continue

        record["LicenseTexts"] = texts
        record["LicenseTextSources"] = sources
        completed.append(label)

    if unresolved:
        raise ValueError(
            "missing verbatim license text could not be completed from verified "
            "installed distribution files: " + "; ".join(unresolved)
        )

    changed = bool(completed)
    if changed:
        payload = json.dumps(records, indent=2, ensure_ascii=False) + "\n"
        fd, temp_name = tempfile.mkstemp(
            dir=str(report_path.parent),
            prefix=f".{report_path.name}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
            os.replace(temp_name, report_path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    return completed, allowed_fallbacks, changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="pip-licenses JSON report to update")
    args = parser.parse_args(argv)

    try:
        completed, allowed_fallbacks, changed = complete_report(args.report)
    except ValueError as exc:
        print(f"[licenses] ERROR: {exc}", file=sys.stderr)
        return 1

    for label in completed:
        print(f"[licenses] Completed LicenseTexts from verified installed files: {label}")
    for detail in allowed_fallbacks:
        print(
            "[licenses] Leaving text unembedded for Debian common-licenses fallback: "
            f"{detail}"
        )
    if not changed and not allowed_fallbacks:
        print("[licenses] No missing LicenseTexts fields required completion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
