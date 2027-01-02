"""Shared, fail-closed access to immutable model references."""

from __future__ import annotations

import logging
import re
import tomllib
from pathlib import Path

from core.runtime.paths import IS_FROZEN, IS_SOURCE_CHECKOUT, PROJECT_ROOT

LOGGER = logging.getLogger(__name__)
# Wheels do not contain the top-level config/ directory, so they read the copy
# shipped as package data. Source checkouts and frozen builds keep using config/.
_PACKAGED_MANIFEST_PATH = Path(__file__).resolve().parent / "defaults" / "models_manifest.toml"
MODEL_MANIFEST_PATH = (
    PROJECT_ROOT / "config" / "models_manifest.toml"
    if IS_SOURCE_CHECKOUT or IS_FROZEN
    else _PACKAGED_MANIFEST_PATH
)
_COMMIT_REVISION = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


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


def resolve_model_asset(
    section: str,
    key: str,
    asset_mapping: dict,
    path: Path | None = None,
) -> tuple[str, str, str] | None:
    """Resolve a named checkpoint only when the installed loader matches its manifest URL/hash.

    The expected SHA-256 is also encoded as the parent directory of the official
    checkpoint URL. Loaders that verify that URL component can then enforce the
    artifact bytes at download time.
    """
    manifest = load_model_manifest(path)
    entries = manifest.get(section)
    if not isinstance(entries, dict):
        LOGGER.warning("Model manifest is missing the [%s] table", section)
        return None

    entry = entries.get(key)
    if not isinstance(entry, dict):
        LOGGER.warning("Model manifest is missing [%s.%s]", section, key)
        return None

    model_name = entry.get("model_name")
    asset_url = entry.get("asset_url")
    sha256 = entry.get("sha256")
    if not isinstance(model_name, str) or not model_name.strip():
        LOGGER.warning("Model asset [%s.%s] has no model_name", section, key)
        return None
    if not isinstance(asset_url, str) or not asset_url.startswith("https://"):
        LOGGER.warning("Model asset [%s.%s] has no HTTPS asset_url", section, key)
        return None
    if not isinstance(sha256, str) or not _SHA256.fullmatch(sha256):
        LOGGER.warning("Model asset [%s.%s] has no 64-character SHA-256", section, key)
        return None
    url_parts = asset_url.rstrip("/").split("/")
    if len(url_parts) < 2 or url_parts[-2] != sha256:
        LOGGER.warning("Model asset [%s.%s] URL does not encode its SHA-256", section, key)
        return None
    if not isinstance(asset_mapping, dict) or asset_mapping.get(model_name) != asset_url:
        LOGGER.warning(
            "Installed loader mapping for model %s does not match its manifest asset URL",
            model_name,
        )
        return None

    return model_name, asset_url, sha256
