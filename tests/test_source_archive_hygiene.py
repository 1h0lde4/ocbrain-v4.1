"""Source and distribution archives must not carry runtime SQLite state."""

from __future__ import annotations

import io
import runpy
import subprocess
import tarfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_legacy_context_database_is_excluded_from_git_source_archives():
    attribute = subprocess.run(
        ["git", "check-attr", "export-ignore", "--", "data/context.sqlite"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert attribute.stdout.strip() == "data/context.sqlite: export-ignore: set"

    archive = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD", "data/context.sqlite"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as source_archive:
        assert "data/context.sqlite" not in source_archive.getnames()


def test_sqlite_runtime_sidecars_are_rejected_from_python_archives():
    verifier = runpy.run_path(str(ROOT / "scripts" / "verify_python_distributions.py"))
    check_member_path = verifier["check_member_path"]

    for name in (
        "data/context.sqlite",
        "data/context.sqlite-wal",
        "data/context.sqlite-shm",
        "data/context.sqlite-journal",
    ):
        with pytest.raises(SystemExit, match="generated/runtime state|disallowed generated/binary"):
            check_member_path(name, "fixture.whl")
