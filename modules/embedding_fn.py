"""
modules/embedding_fn.py - ChromaDB embedding function selection.

Production deployments can use sentence-transformers. Test and recovery
environments must still start without downloading model weights, so this module
keeps a deterministic hash embedding fallback with the same ChromaDB contract.
"""
from __future__ import annotations

import hashlib
import math
import re
import tomllib
from pathlib import Path

from core.runtime.paths import PROJECT_ROOT

_cache: dict[str, object] = {}

# Model map with pinned revisions from config/models_manifest.toml
# Falls back to unpinned names if manifest is unavailable
def _load_model_manifest() -> dict:
    manifest_path = PROJECT_ROOT / "config" / "models_manifest.toml"
    if not manifest_path.is_file():
        return {}
    try:
        with manifest_path.open("rb") as f:
            return tomllib.load(f)
    except Exception:
        return {}


def _get_pinned_model_name(module_name: str) -> tuple[str, str | None]:
    """Return (model_name, revision) for a module, loading from manifest if available."""
    manifest = _load_model_manifest()
    embeddings = manifest.get("embeddings", {})
    
    # Map module to embedding model key
    module_to_key = {
        "coding": "minilm_l6_v2",
        "web_search": "minilm_l6_v2",
        "knowledge": "mpnet_base_v2",
        "system_ctrl": "minilm_l6_v2",
        "default": "minilm_l6_v2",
    }
    key = module_to_key.get(module_name, "minilm_l6_v2")
    
    model_info = embeddings.get(key, {})
    repo_id = model_info.get("repo_id")
    revision = model_info.get("revision")
    
    if repo_id and isinstance(repo_id, str):
        return repo_id, revision
    
    # Fallback to original names
    fallback_map = {
        "minilm_l6_v2": "sentence-transformers/all-MiniLM-L6-v2",
        "mpnet_base_v2": "sentence-transformers/all-mpnet-base-v2",
    }
    return fallback_map.get(key, "sentence-transformers/all-MiniLM-L6-v2"), None


def get_embedding_function(module_name: str):
    """Return a ChromaDB-compatible embedding function for a module."""
    from chromadb.utils import embedding_functions as ef

    model_name, revision = _get_pinned_model_name(module_name)
    cache_key = f"{model_name}@{revision}" if revision else model_name
    
    if cache_key not in _cache:
        try:
            kwargs = {"model_name": model_name}
            if revision:
                kwargs["revision"] = revision
            _cache[cache_key] = ef.SentenceTransformerEmbeddingFunction(**kwargs)
        except (ImportError, ValueError, TypeError):
            # If revision not supported or other error, try without revision
            try:
                _cache[cache_key] = ef.SentenceTransformerEmbeddingFunction(model_name=model_name)
            except (ImportError, ValueError):
                _cache[cache_key] = HashEmbeddingFunction()
    return _cache[cache_key]


class HashEmbeddingFunction:
    """Small deterministic embedding fallback accepted by ChromaDB."""

    def __init__(self, dimensions: int = 384):
        self.dimensions = dimensions

    def __call__(self, input):
        return [self._embed(str(text)) for text in input]

    def name(self) -> str:
        return "ocbrain-hash-embedding"

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[idx] += sign

        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]
