"""Shared, fail-closed access to immutable model references."""

from __future__ import annotations

import logging
import re
import tomllib
from pathlib import Path

from core.runtime.paths import PROJECT_ROOT

LOGGER = logging.getLogger(__name__)
MODEL_MANIFEST_PATH = PROJECT_ROOT / "config" / "models_manifest.toml"
_COMMIT_REVISION = re.compile(r"^[0-9a-f]{40}$")


def load_model_manifest(path: Path | None = None) -> dict:
    """Load the model manifest; return an empty mapping when it is unavailable."""
    manifest_path = path or MODEL_MANIFEST_PATH
    try:
        with manifest_path.open("rb") as manifest_file:
            manifest = tomllib.load(manifest_file)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        LOGGER.warning("Model manifest unavailable at %s: %s", manifest_path, exc)
        return {}

    if not isinstance(manifest, dict):
        LOGGER.warning("Model manifest at %s is not a TOML table", manifest_path)
        return {}
    return manifest


def resolve_model_reference(
    section: str,
    key: str,
    path: Path | None = None,
) -> tuple[str, str] | None:
    """Resolve a model repository only when its revision is an immutable commit SHA."""
    manifest = load_model_manifest(path)
    entries = manifest.get(section)
    if not isinstance(entries, dict):
        LOGGER.warning("Model manifest is missing the [%s] table", section)
        return None

    entry = entries.get(key)
    if not isinstance(entry, dict):
        LOGGER.warning("Model manifest is missing [%s.%s]", section, key)
        return None

    repo_id = entry.get("repo_id")
    revision = entry.get("revision")
    if not isinstance(repo_id, str) or not repo_id.strip():
        LOGGER.warning("Model manifest [%s.%s] has no valid repo_id", section, key)
        return None
    if not isinstance(revision, str) or not _COMMIT_REVISION.fullmatch(revision):
        LOGGER.warning(
            "Model manifest [%s.%s] has no immutable 40-character commit revision",
            section,
            key,
        )
        return None
    return repo_id, revision
