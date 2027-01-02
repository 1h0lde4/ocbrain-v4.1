#!/usr/bin/env python3
"""Complete missing pip-licenses LicenseTexts from verified installed files.

pip-licenses 6.x populates LicenseTexts from distribution ``License-File``
metadata.  Some installed distributions (for example mdurl, tomli_w and scipy
in the reviewed build environment) do not declare those metadata entries even
though their installed ``RECORD`` files list license files and carry SHA-256
hashes for them.

This script fills missing LicenseTexts values only from files listed in the
matching installed distribution's RECORD, after verifying the RECORD hash and
size. The report records the relative file path and verified digest.

It also scans RECORD-listed conventional NOTICE filenames (NOTICE, NOTICES,
and THIRD-PARTY-NOTICES variants), verifies their path containment, hash,
size, and UTF-8 content, and records the result in NoticeText,
NoticeTextSources, and NoticeFileScan. A status of
no-record-listed-notice-files means only that none of those filenames appeared
in that distribution's RECORD; it is not proof that no other notice,
attribution, native-library, model, or asset obligation exists.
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
from packaging.version import InvalidVersion, Version

SENTINELS = {"UNKNOWN", "NOASSERTION"}
COMMON_LICENSE_FALLBACKS = {"Apache-2.0"}

# NVIDIA documents cuda-toolkit 13.2.2 as a meta-package containing no software;
# it only installs separately distributed CUDA component packages. Keep this
# exception exact-version and verify that the installed wheel contains only
# .dist-info metadata. The CUDA component distributions remain in the SBOM and
# are independently evaluated for their own license records.
METADATA_ONLY_DISTRIBUTIONS = {
    ("cuda-toolkit", "13.2.2"): {
        "source_url": "https://pypi.org/project/cuda-toolkit/13.2.2/",
        "description": "NVIDIA PyPI metadata identifies this release as a meta-package that contains no software and installs other packages.",
    },
}

VERIFIED_LICENSE_OVERRIDES = {
    # This wheel omits the LICENSE file from its installed RECORD and reports
    # License=UNKNOWN. Keep the exception exact-version and source-pinned.
    ("chroma-hnswlib", "0.7.6"): {
        "license": "Apache-2.0",
        "path": "licenses/third-party/chroma-hnswlib-0.7.6-LICENSE",
        "source_url": "https://github.com/chroma-core/hnswlib/blob/0.7.6/LICENSE",
        "source_commit": "1aaa5e12320d0bf39844d4fb4fd9504c272c44e2",
        "git_blob_sha1": "8dada3edaf50dbc082c9a125058f25def75e625a",
    },
    ("chroma-hnswlib", "0.7.3"): {
        "license": "Apache-2.0",
        "path": "licenses/third-party/chroma-hnswlib-0.7.3-LICENSE",
        "source_url": "https://github.com/chroma-core/hnswlib/blob/0.7.3/LICENSE",
        "source_commit": "d52dd85106c5a1955a7dbd745a76ba2a8259451a",
        "git_blob_sha1": "8dada3edaf50dbc082c9a125058f25def75e625a",
    },    ("tokenizers", "0.22.2"): {
        "license": "Apache Software License",
        "path": "licenses/third-party/tokenizers-0.22.2-LICENSE",
        "source_url": "https://github.com/huggingface/tokenizers/blob/v0.22.2/LICENSE",
        "source_commit": "f383101a26663708484cac0727792aad74f78234",
        "git_blob_sha1": "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64",
    },
    # PyPI metadata declares MIT for pyobjc-core 13.1, but its published files
    # have no provenance attestation. This pins the upstream project's license
    # text only; it does not establish that the PyPI artifact was built from this commit.
    ("pyobjc-core", "13.1"): {
        "license": "MIT",
        "path": "licenses/third-party/pyobjc-core-13.1-LICENSE",
        "source_url": "https://github.com/ronaldoussoren/pyobjc/blob/902694ce2c3409f166a8377b024fd9c1947097f0/pyobjc-core/License.txt",
        "source_commit": "902694ce2c3409f166a8377b024fd9c1947097f0",
        "git_blob_sha1": "bc7b17ba4d0a4a8fd5afac8a6c11a2342c57c392",
    },
}
LICENSE_NAME_RE = re.compile(
    r"^(?:LICEN[CS]E|COPYING|COPYRIGHT|UNLICENSE)(?:[._-].*)?$",
    re.IGNORECASE,
)

# Only conventional NOTICE filenames are collected. This is a bounded scan of
# installed distribution RECORD entries, not a complete discovery of all
# attribution obligations or non-Python/native assets.
NOTICE_NAME_RE = re.compile(
    r"^(?:NOTICE|NOTICES|THIRD[-_. ]PARTY[-_. ]NOTICES?)(?:[._-].*)?$",
    re.IGNORECASE,
)


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()

def versions_equal(left: str, right: str) -> bool:
    """Compare distribution versions using PEP 440 canonical semantics."""
    try:
        return Version(left) == Version(right)
    except InvalidVersion:
        return left == right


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
        if not versions_equal(dist.version, version):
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



def _collect_verified_notice_texts(
    dist: importlib.metadata.Distribution,
    name: str,
    version: str,
) -> tuple[list[str], list[dict[str, object]], dict[str, object]]:
    """Read conventional NOTICE files only when installed RECORD verifies them."""
    raw_entries = getattr(dist, "files", None)
    if raw_entries is None:
        return [], [], {
            "status": "record-unavailable",
            "recordEntries": None,
            "matchedFiles": 0,
        }

    all_entries = list(raw_entries)
    entries = [
        entry for entry in all_entries
        if NOTICE_NAME_RE.match(PurePosixPath(str(entry)).name)
    ]
    if not entries:
        return [], [], {
            "status": "no-record-listed-notice-files",
            "recordEntries": len(all_entries),
            "matchedFiles": 0,
        }

    try:
        base = Path(dist.locate_file("")).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(
            f"{name} {version}: cannot resolve distribution root for NOTICE scan: {exc}"
        ) from exc

    texts: list[str] = []
    sources: list[dict[str, object]] = []
    seen_paths: set[str] = set()
    for entry in sorted(entries, key=lambda item: str(item)):
        relative = PurePosixPath(str(entry))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(
                f"{name} {version}: unsafe NOTICE file path in RECORD: {relative}"
            )
        if str(relative) in seen_paths:
            raise ValueError(
                f"{name} {version}: duplicate NOTICE file path in RECORD: {relative}"
            )
        seen_paths.add(str(relative))

        file_hash = entry.hash
        if file_hash is None or file_hash.mode != "sha256" or not file_hash.value:
            raise ValueError(
                f"{name} {version}: RECORD has no verifiable sha256 hash for NOTICE file {relative}"
            )

        try:
            resolved = Path(entry.locate()).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError(
                f"{name} {version}: cannot resolve NOTICE file {relative}: {exc}"
            ) from exc
        if not resolved.is_relative_to(base) or not resolved.is_file():
            raise ValueError(
                f"{name} {version}: NOTICE file escapes the distribution root or is not a regular file: {relative}"
            )

        try:
            data = resolved.read_bytes()
        except OSError as exc:
            raise ValueError(
                f"{name} {version}: cannot read NOTICE file {relative}: {exc}"
            ) from exc

        digest = hashlib.sha256(data).hexdigest()
        encoded = base64.urlsafe_b64encode(bytes.fromhex(digest)).rstrip(b"=").decode("ascii")
        if encoded != file_hash.value:
            raise ValueError(
                f"{name} {version}: RECORD sha256 verification failed for NOTICE file {relative}"
            )
        if entry.size is not None and len(data) != entry.size:
            raise ValueError(
                f"{name} {version}: RECORD size verification failed for NOTICE file {relative}"
            )

        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"{name} {version}: NOTICE file {relative} is not valid UTF-8 text"
            ) from exc
        if not text.strip():
            raise ValueError(f"{name} {version}: NOTICE file {relative} is empty")

        texts.append(text)
        sources.append(
            {
                "path": str(relative),
                "sha256": digest,
                "recordHash": f"sha256={file_hash.value}",
                "bytes": len(data),
            }
        )

    return texts, sources, {
        "status": "verified-record-listed-notice-files",
        "recordEntries": len(all_entries),
        "matchedFiles": len(entries),
    }


def _existing_notice_texts(record: dict, label: str) -> list[str]:
    """Return pre-existing real NoticeText values, excluding placeholders."""
    value = record.get("NoticeText")
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        return [] if not stripped or stripped.upper() in SENTINELS else [value]
    if not isinstance(value, list):
        raise ValueError(f"{label}: NoticeText is not a string or list")
    if any(not isinstance(item, str) for item in value):
        raise ValueError(f"{label}: NoticeText contains a non-string entry")
    placeholders = [
        not item.strip() or item.strip().upper() in SENTINELS
        for item in value
    ]
    if any(placeholders) and not all(placeholders):
        raise ValueError(f"{label}: NoticeText mixes placeholder and text entries")
    return [] if all(placeholders) else value


def _verify_metadata_only_distribution(
    dist: importlib.metadata.Distribution,
    name: str,
    version: str,
) -> None:
    """Require an explicitly classified meta-package to contain only dist-info metadata."""
    entries = dist.files or []
    if not entries:
        raise ValueError(f"{name} {version}: metadata-only package has no verifiable RECORD files")
    metadata_roots: set[str] = set()
    has_metadata = False
    has_record = False
    for entry in entries:
        relative = PurePosixPath(str(entry))
        if relative.is_absolute() or ".." in relative.parts or len(relative.parts) < 2:
            raise ValueError(f"{name} {version}: unsafe or unexpected distribution file path: {relative}")
        root = relative.parts[0]
        if not root.endswith(".dist-info"):
            raise ValueError(f"{name} {version}: package is not metadata-only; found {relative}")
        metadata_roots.add(root)
        has_metadata = has_metadata or relative.name == "METADATA"
        has_record = has_record or relative.name == "RECORD"
    if len(metadata_roots) != 1 or not has_metadata or not has_record:
        raise ValueError(f"{name} {version}: expected one complete .dist-info metadata directory")

def _load_verified_license_override(
    override: dict[str, str],
    package_label: str,
) -> tuple[str, dict[str, object]]:
    """Load an exact-version upstream license whose Git blob identity is pinned."""
    repository_root = Path(__file__).resolve().parents[1]
    relative = PurePosixPath(override["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"{package_label}: unsafe vendored license path")
    license_path = repository_root.joinpath(*relative.parts)
    try:
        resolved = license_path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"{package_label}: verified upstream license is missing: {exc}") from exc
    if not resolved.is_relative_to(repository_root) or not resolved.is_file():
        raise ValueError(
            f"{package_label}: vendored upstream license escapes the repository or is not a file"
        )
    try:
        checkout_data = resolved.read_bytes()
    except OSError as exc:
        raise ValueError(f"{package_label}: cannot read vendored upstream license: {exc}") from exc

    # Git stores text blobs with LF line endings. Windows checkouts may
    # convert the same blob to CRLF under core.autocrlf; normalize before
    # checking the pinned Git object identity so the provenance check is
    # platform-independent.
    data = checkout_data.replace(b"\r\n", b"\n")
    git_object = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    git_blob_sha1 = hashlib.sha1(git_object).hexdigest()
    if git_blob_sha1 != override["git_blob_sha1"]:
        raise ValueError(
            f"{package_label}: vendored upstream license Git blob check failed "
            f"(expected {override['git_blob_sha1']}, got {git_blob_sha1})"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{package_label}: vendored upstream license is not valid UTF-8") from exc
    if not text.strip():
        raise ValueError(f"{package_label}: vendored upstream license is empty")

    source = {
        "path": str(relative),
        "sha256": hashlib.sha256(data).hexdigest(),
        "gitBlobSha1": git_blob_sha1,
        "bytes": len(data),
        "source": override["source_url"],
        "sourceCommit": override["source_commit"],
    }
    return text, source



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
    excluded_metadata_only: set[int] = set()
    notice_report_changed = False

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"malformed third-party license record at index {index}")
        name = record.get("Name")
        version = record.get("Version")
        license_value = record.get("License")

        label = f"{name} {version}"
        metadata_only = METADATA_ONLY_DISTRIBUTIONS.get((normalize_name(name), version))
        if metadata_only is not None and (
            not isinstance(license_value, str)
            or not license_value.strip()
            or license_value.strip().upper() in SENTINELS
        ):
            try:
                dist = _find_distribution(name, version, search_paths)
                _verify_metadata_only_distribution(dist, name, version)
            except (LookupError, ValueError) as exc:
                unresolved.append(f"{label} [metadata-only declaration]: {exc}")
                continue
            excluded_metadata_only.add(index)
            allowed_fallbacks.append(
                f"metadata-only package excluded from software license-text inventory: {label}; "
                f"{metadata_only['source_url']}"
            )
            continue
        # Inspect conventional NOTICE files from this exact installed
        # distribution's RECORD before license-text handling can continue early.
        distribution = None
        distribution_error: LookupError | None = None
        try:
            distribution = _find_distribution(name, version, search_paths)
        except LookupError as exc:
            distribution_error = exc
            notice_texts: list[str] = []
            notice_sources: list[dict[str, object]] = []
            notice_scan: dict[str, object] = {
                "status": "distribution-unavailable",
                "recordEntries": None,
                "matchedFiles": 0,
                "detail": str(exc),
            }
        else:
            notice_texts, notice_sources, notice_scan = _collect_verified_notice_texts(
                distribution, name, version
            )

        existing_notice = _existing_notice_texts(record, label)
        combined_notice: list[str] = []
        for value in existing_notice + notice_texts:
            if value not in combined_notice:
                combined_notice.append(value)
        previous_notice = record.get("NoticeText", "UNKNOWN")
        previous_sources = record.get("NoticeTextSources")
        previous_scan = record.get("NoticeFileScan")
        record["NoticeText"] = combined_notice if combined_notice else previous_notice
        record["NoticeTextSources"] = notice_sources
        record["NoticeFileScan"] = notice_scan
        if (
            record["NoticeText"] != previous_notice
            or previous_sources != notice_sources
            or previous_scan != notice_scan
        ):
            notice_report_changed = True

        override = VERIFIED_LICENSE_OVERRIDES.get((normalize_name(name), version))
        override_changed = False

        if override is not None:
            if (
                isinstance(license_value, str)
                and license_value.strip()
                and license_value.strip().upper() not in SENTINELS
                and license_value.strip() != override["license"]
            ):
                raise ValueError(
                    f"{label}: installed metadata reports {license_value!r}, "
                    f"but the pinned upstream source identifies {override['license']!r}"
                )
            if (
                not isinstance(license_value, str)
                or not license_value.strip()
                or license_value.strip().upper() in SENTINELS
            ):
                record["License"] = override["license"]
                license_value = override["license"]
                override_changed = True

            if license_texts_are_missing(record, label):
                text, source = _load_verified_license_override(override, label)
                record["LicenseTexts"] = [text]
                record["LicenseTextSources"] = [source]
                completed.append(label)
                continue

        if (
            not isinstance(license_value, str)
            or not license_value.strip()
            or license_value.strip().upper() in SENTINELS
        ):
            raise ValueError(
                f"third-party license record for {name} has no identified license"
            )

        if not license_texts_are_missing(record, label):
            if override_changed:
                completed.append(label)
            continue

        try:
            if distribution is None:
                assert distribution_error is not None
                raise distribution_error
            texts, sources = _collect_verified_license_texts(distribution, name, version)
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

    if excluded_metadata_only:
        records = [record for index, record in enumerate(records) if index not in excluded_metadata_only]
    changed = bool(completed) or bool(excluded_metadata_only) or notice_report_changed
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
        if detail.startswith("metadata-only package excluded from software license-text inventory:"):
            print(f"[licenses] {detail}")
        else:
            print(
                "[licenses] Leaving text unembedded for Debian common-licenses fallback: "
                f"{detail}"
            )
    try:
        report_records = json.loads(args.report.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"[licenses] ERROR: cannot summarize NOTICE scan results: {exc}", file=sys.stderr)
        return 1
    notice_statuses: dict[str, int] = {}
    for record in report_records:
        scan = record.get("NoticeFileScan", {})
        status = str(scan.get("status", "missing"))
        notice_statuses[status] = notice_statuses.get(status, 0) + 1
    for status, count in sorted(notice_statuses.items()):
        print(f"[notices] {status}: {count} distribution(s)")

    if not changed and not allowed_fallbacks:
        print("[licenses] No missing LicenseTexts fields required completion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
