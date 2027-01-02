#!/usr/bin/env python3
"""Verify OCBrain sdist/wheel PEP 639 metadata and exclude generated state."""

from __future__ import annotations

import argparse
import email
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath


BANNED_SUFFIXES = {
    ".pyc", ".pyo", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm", ".sqlite-journal", ".db",
    ".bin", ".pickle", ".pkl", ".onnx", ".safetensors",
    ".pt", ".pth", ".gguf", ".zip",
}
BANNED_PARTS = {"__pycache__", "knowledge.db"}
BANNED_PATH_SEQUENCES = {
    ("weights", "active"),
    ("weights", "previous"),
    ("weights", "pending"),
}


def fail(message: str) -> None:
    raise SystemExit(f"distribution verification failed: {message}")


def check_member_path(name: str, artifact: str) -> None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        fail(f"{artifact} contains an unsafe archive path: {name!r}")
    if any(part in BANNED_PARTS for part in path.parts):
        fail(f"{artifact} contains generated/runtime state: {name}")
    if any(
        path.parts[index:index + len(sequence)] == sequence
        for sequence in BANNED_PATH_SEQUENCES
        for index in range(len(path.parts) - len(sequence) + 1)
    ):
        fail(f"{artifact} contains generated model-weight state: {name}")
    if path.suffix.lower() in BANNED_SUFFIXES:
        fail(f"{artifact} contains a disallowed generated/binary artifact: {name}")


def check_metadata(raw: bytes, artifact: str) -> set[str]:
    metadata = email.message_from_bytes(raw)
    expression = metadata.get("License-Expression")
    if expression != "Apache-2.0":
        fail(f"{artifact} License-Expression is {expression!r}, expected 'Apache-2.0'")

    license_files = set(metadata.get_all("License-File", []))
    missing = {"LICENSE", "NOTICE"} - license_files
    if missing:
        fail(f"{artifact} is missing License-File metadata for: {', '.join(sorted(missing))}")
    return license_files


def verify_wheel(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            for name in names:
                check_member_path(name, path.name)
            if "main.py" not in names:
                fail(f"{path.name} omits main.py, required by the ocbrain-start console entry point")
            required_runtime_files = {
                "core/runtime/paths.py",
                "core/runtime/legacy_migration.py",
                "core/defaults/config/models.toml",
                "core/defaults/config/settings.toml",
                "core/defaults/config/settings.yaml",
                "core/defaults/config/sources.toml",
                "core/defaults/config/user_prefs.yaml",
                "core/defaults/models_manifest.toml",
                "interface/web/index.html",
                "interface/web/auth.js",
                "interface/web/index.js",
                "interface/web/settings.html",
                "interface/web/settings.js",
            }
            missing_runtime_files = required_runtime_files - set(names)
            if missing_runtime_files:
                fail(
                    f"{path.name} omits runtime resources: "
                    f"{', '.join(sorted(missing_runtime_files))}"
                )

            entry_point_paths = [
                name for name in names
                if name.endswith(".dist-info/entry_points.txt")
            ]
            if len(entry_point_paths) != 1:
                fail(f"{path.name} must contain exactly one .dist-info/entry_points.txt")
            entry_points = archive.read(entry_point_paths[0]).decode("utf-8")
            for required_entry in (
                "ocbrain = interface.cli:cli",
                "ocbrain-start = main:cli_start",
            ):
                if required_entry not in entry_points.splitlines():
                    fail(f"{path.name} is missing console entry point: {required_entry}")

            metadata_paths = [
                name for name in names
                if name.endswith(".dist-info/METADATA")
            ]
            if len(metadata_paths) != 1:
                fail(f"{path.name} must contain exactly one .dist-info/METADATA")
            metadata_path = metadata_paths[0]
            license_files = check_metadata(archive.read(metadata_path), path.name)
            dist_info = metadata_path.rsplit("/", 1)[0]

            for license_file in license_files:
                expected = f"{dist_info}/licenses/{license_file}"
                if expected not in names:
                    fail(f"{path.name} metadata lists {license_file} but lacks {expected}")
                if not archive.read(expected).strip():
                    fail(f"{path.name} contains an empty {expected}")

    except zipfile.BadZipFile as exc:
        fail(f"{path.name} is not a valid wheel ZIP: {exc}")


def verify_wheel_runtime(path: Path) -> None:
    """Import the unpacked wheel in an isolated site-packages layout and test runtime paths."""
    with tempfile.TemporaryDirectory(prefix="ocbrain-wheel-smoke-") as temporary:
        root = Path(temporary)
        site_packages = root / "site-packages"
        site_packages.mkdir()
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            metadata_path = next(
                name for name in names if name.endswith(".dist-info/METADATA")
            )
            expected_version = email.message_from_bytes(
                archive.read(metadata_path)
            ).get("Version")
            if not expected_version:
                fail(f"{path.name} wheel metadata has no Version")
            archive.extractall(site_packages)

        # Seed representative state from an older wheel before importing the package.
        # Startup must migrate these files from site-packages before creating new defaults.
        legacy_config = site_packages / "config" / "settings.toml"
        legacy_config.parent.mkdir(parents=True, exist_ok=True)
        legacy_config.write_text(
            "[global]\\nollama_host = 'http://legacy-host:11434'\\n",
            encoding="utf-8",
        )
        legacy_token = site_packages / "data" / "api_token"
        legacy_token.parent.mkdir(parents=True, exist_ok=True)
        legacy_token.write_text(
            "legacy-api-token-value-0123456789abcdef",
            encoding="utf-8",
        )
        (legacy_token.parent / "api_token.revoked").write_text(
            json.dumps({"version": 1, "revoked": [{"sha256": "c", "reason": "legacy"}]}),
            encoding="utf-8",
        )
        legacy_state = site_packages / "data" / "brain_state.json"
        legacy_state.parent.mkdir(parents=True, exist_ok=True)
        legacy_state.write_text(
            '{"schema_version":2,"total_queries_handled":41}',
            encoding="utf-8",
        )
        legacy_vault = site_packages / "data" / "memory" / "vault.json"
        legacy_vault.parent.mkdir(parents=True, exist_ok=True)
        legacy_vault.write_text('[{"id":"legacy-memory"}]', encoding="utf-8")
        legacy_weight = (
            site_packages / "modules" / "coding" / "weights" / "active" / "legacy.bin"
        )
        legacy_weight.parent.mkdir(parents=True, exist_ok=True)
        legacy_weight.write_bytes(b"legacy-module-weight")
        legacy_event_store = site_packages / ".data" / "events" / "stream.db"
        legacy_event_store.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(legacy_event_store) as connection:
            connection.execute("CREATE TABLE legacy_event (value TEXT)")
            connection.execute("INSERT INTO legacy_event(value) VALUES ('preserved')")
            connection.commit()

        # The updater's requests dependency is not needed by current_version(); provide
        # a tiny import stub so this distribution-only job need not install runtime deps.
        (site_packages / "requests.py").write_text("", encoding="utf-8")
        smoke = f"""
import json
import sqlite3
from importlib.metadata import version
from pathlib import Path
from core.runtime.paths import CONFIG_DIR, DATA_DIR, MEMORY_DIR, MODULES_DIR, PROJECT_ROOT, RUNTIME_ROOT, STATE_DIR, IS_SOURCE_CHECKOUT
from core.brain_version import BrainVersionManager
from core.model_manifest import resolve_model_reference
from interface.updater import current_version

assert version("ocbrain") == {expected_version!r}
assert not IS_SOURCE_CHECKOUT
assert RUNTIME_ROOT != PROJECT_ROOT
assert BrainVersionManager().app_version == {expected_version!r}
assert current_version() == {expected_version!r}
for section, key in (
    ("embeddings", "minilm_l6_v2"),
    ("embeddings", "mpnet_base_v2"),
    ("finetuning", "mistral_7b_bnb_4bit"),
):
    assert resolve_model_reference(section, key) is not None, (section, key)
for name in ("models.toml", "settings.toml", "settings.yaml", "sources.toml", "user_prefs.yaml"):
    assert (CONFIG_DIR / name).is_file(), name
assert (MODULES_DIR / "coding" / "module.py").is_file()
assert DATA_DIR.is_dir()
assert "legacy-host" in (CONFIG_DIR / "settings.toml").read_text()
assert (RUNTIME_ROOT / "api_token").read_text() == "legacy-api-token-value-0123456789abcdef"
assert json.loads((RUNTIME_ROOT / "api_token.revoked").read_text())["revoked"][0]["sha256"] == "c"
assert (MODULES_DIR / "coding" / "weights" / "active" / "legacy.bin").read_bytes() == b"legacy-module-weight"
assert BrainVersionManager().get_state().total_queries_handled == 41
assert (MEMORY_DIR / "vault.json").is_file()
with sqlite3.connect(STATE_DIR / "events" / "stream.db") as connection:
    assert connection.execute("SELECT value FROM legacy_event").fetchone() == ("preserved",)
assert (RUNTIME_ROOT / ".ocbrain-migrations" / "legacy-wheel-state-v1.json").is_file()
print("wheel runtime and legacy-state migration smoke test passed")
"""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(site_packages)
        env["XDG_DATA_HOME"] = str(root / "xdg-data")
        env["LOCALAPPDATA"] = str(root / "local-app-data")
        env["HOME"] = str(root / "home")
        env.pop("OCBRAIN_STATE_DIR", None)
        result = subprocess.run(
            [sys.executable, "-c", smoke],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            fail(
                f"{path.name} failed installed-wheel runtime smoke test: "
                f"stdout={result.stdout!r}; stderr={result.stderr!r}"
            )


def verify_sdist(path: Path) -> None:
    try:
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
            names = [member.name for member in members]
            for name in names:
                check_member_path(name, path.name)

            pkg_info = [
                member for member in members
                if PurePosixPath(member.name).name == "PKG-INFO"
                and len(PurePosixPath(member.name).parts) <= 2
            ]
            if len(pkg_info) != 1:
                candidates = [
                    member.name for member in members
                    if "PKG-INFO" in member.name
                ]
                sample = [member.name for member in members[:80]]
                fail(
                    f"{path.name} must contain exactly one root PKG-INFO; "
                    f"candidates={candidates!r}; first_members={sample!r}"
                )
            raw_pkg_info = archive.extractfile(pkg_info[0])
            if raw_pkg_info is None:
                fail(f"{path.name} PKG-INFO is unreadable")
            license_files = check_metadata(raw_pkg_info.read(), path.name)

            pkg_path = PurePosixPath(pkg_info[0].name)
            root = "" if str(pkg_path.parent) == "." else str(pkg_path.parent)
            prefix = f"{root}/" if root else ""
            required_source_files = tuple(
                f"{prefix}{name}"
                for name in ("LICENSE", "NOTICE", "README.md", "version.txt", "main.py")
            )
            for required_file in required_source_files:
                matching = [member for member in members if member.name == required_file]
                if len(matching) != 1 or not matching[0].isfile():
                    fail(f"{path.name} must contain exactly one regular file {required_file}")

            for license_file in license_files:
                expected = f"{prefix}{license_file}"
                matches = [member for member in members if member.name == expected]
                if len(matches) != 1:
                    fail(f"{path.name} must contain exactly one {expected}")
                if not matches[0].isfile():
                    fail(f"{path.name} {expected} is not a regular file")
                content = archive.extractfile(matches[0])
                if content is None or not content.read().strip():
                    fail(f"{path.name} contains an empty {expected}")

    except (tarfile.TarError, OSError) as exc:
        fail(f"{path.name} is not a valid source archive: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()

    if not args.dist_dir.is_dir():
        fail(f"distribution directory does not exist: {args.dist_dir}")

    wheels = sorted(args.dist_dir.glob("ocbrain-*.whl"))
    sdists = sorted(args.dist_dir.glob("ocbrain-*.tar.gz"))
    if len(wheels) != 1:
        fail(f"expected exactly one ocbrain wheel, found {len(wheels)}")
    if len(sdists) != 1:
        fail(f"expected exactly one ocbrain sdist, found {len(sdists)}")

    verify_wheel(wheels[0])
    verify_wheel_runtime(wheels[0])
    verify_sdist(sdists[0])

    print(f"PASS: {wheels[0].name}")
    print(f"PASS: {sdists[0].name}")
    print("PEP 639 metadata, LICENSE/NOTICE files, installed-wheel runtime, safe archive paths, and generated-artifact exclusions verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
