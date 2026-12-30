#!/usr/bin/env python3
"""Validate the curated Android Termux source archive."""
from __future__ import annotations

import argparse
import sys
import tarfile
from pathlib import Path

REQUIRED_FILES = {
    "main.py",
    "core/__init__.py",
    "core/config.py",
    "core/module_registry.py",
    "modules/__init__.py",
    "modules/base.py",
    "learning/__init__.py",
    "learning/scheduler.py",
    "interface/__init__.py",
    "interface/api.py",
    "interface/token_cli.py",
    "interface/tray.py",
    "interface/voice.py",
    "install/__init__.py",
    "install/build.py",
    "config/settings.toml",
    "config/settings.yaml",
    "config/models.toml",
    "config/sources.toml",
    "version.txt",
    "pyproject.toml",
    "requirements.txt",
    "README.md",
    "setup.sh",
    "install.sh",
    "LICENSE",
    "NOTICE",
}

BANNED_PARTS = {
    "__pycache__",
    ".git",
    "knowledge.db",
    "weights",
}
BANNED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".sqlite",
    ".sqlite3",
    ".db",
    ".bin",
    ".pickle",
    ".pkl",
    ".onnx",
    ".safetensors",
    ".pt",
    ".pth",
    ".gguf",
    ".zip",
    ".apk",
}
BANNED_NAMES = {".env"}


def _validate_member_name(raw_name: str) -> list[str]:
    if not raw_name:
        raise ValueError("archive contains an empty member name")
    if "\\" in raw_name:
        raise ValueError(f"archive member uses a backslash path: {raw_name!r}")
    if raw_name.startswith("/"):
        raise ValueError(f"archive member uses an absolute path: {raw_name!r}")
    parts = [part for part in raw_name.split("/") if part not in ("", ".")]
    if not parts:
        return []
    if any(part == ".." for part in parts):
        raise ValueError(f"archive member escapes the archive root: {raw_name!r}")
    for part in parts:
        if part in BANNED_PARTS:
            raise ValueError(f"archive contains banned directory/file part: {raw_name!r}")
    return parts


def validate_archive(path: Path | str) -> dict[str, int]:
    """Validate a Termux source archive and return file/directory counts."""
    archive_path = Path(path)
    if not archive_path.is_file():
        raise ValueError(f"Android Termux archive is missing: {archive_path}")
    if archive_path.stat().st_size == 0:
        raise ValueError(f"Android Termux archive is empty: {archive_path}")

    seen_files: set[str] = set()
    directory_count = 0
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            members = archive.getmembers()
            if not members:
                raise ValueError("Android Termux archive has no members")
            for member in members:
                parts = _validate_member_name(member.name)
                if member.issym() or member.islnk():
                    raise ValueError(f"archive contains a link member: {member.name!r}")
                if member.isdev() or member.isfifo():
                    raise ValueError(f"archive contains a special member: {member.name!r}")
                if member.isdir():
                    directory_count += 1
                    continue
                if not member.isfile():
                    raise ValueError(f"archive contains an unsupported member: {member.name!r}")
                if not parts:
                    raise ValueError("archive contains a file without a path")
                filename = parts[-1]
                lower_name = filename.lower()
                if lower_name in BANNED_NAMES:
                    raise ValueError(f"archive contains a banned file: {member.name!r}")
                if any(lower_name.endswith(suffix) for suffix in BANNED_SUFFIXES):
                    raise ValueError(f"archive contains a banned generated/binary file: {member.name!r}")
                seen_files.add("/".join(parts))
    except (OSError, tarfile.TarError) as exc:
        raise ValueError(f"cannot read Android Termux archive {archive_path}: {exc}") from exc

    missing = sorted(REQUIRED_FILES - seen_files)
    if missing:
        raise ValueError(
            "Android Termux archive is missing required runtime files: " + ", ".join(missing)
        )
    return {"files": len(seen_files), "directories": directory_count}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Android Termux .tar.gz archive to verify")
    args = parser.parse_args(argv)

    try:
        counts = validate_archive(args.archive)
    except ValueError as exc:
        print(f"[android-archive] ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"[android-archive] OK: {args.archive} "
        f"({counts['files']} files, {counts['directories']} directories)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
