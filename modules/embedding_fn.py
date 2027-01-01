"""
modules/embedding_fn.py - ChromaDB embedding function selection.

Production deployments use only model references pinned by the shared model
manifest. Test, offline, and recovery environments retain a deterministic hash
embedding fallback; a missing/invalid pin must never silently resolve a mutable
model alias or branch.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re

from core.model_manifest import resolve_model_reference

LOGGER = logging.getLogger(__name__)
_cache: dict[str, object] = {}


def _get_model_reference(module_name: str) -> tuple[str, tuple[str, str] | None]:
    """Return the manifest key and its immutable repository/revision reference."""
    module_to_key = {
        "coding": "minilm_l6_v2",
        "web_search": "minilm_l6_v2",
        "knowledge": "mpnet_base_v2",
        "system_ctrl": "minilm_l6_v2",
        "default": "minilm_l6_v2",
    }
    key = module_to_key.get(module_name, "minilm_l6_v2")
    return key, resolve_model_reference("embeddings", key)


def get_embedding_function(module_name: str):
    """Return a pinned SentenceTransformer or deterministic ChromaDB fallback."""
    from chromadb.utils import embedding_functions as ef

    model_key, reference = _get_model_reference(module_name)
    fallback_dimensions = 768 if model_key == "mpnet_base_v2" else 384
    if reference is None:
        LOGGER.warning(
            "No immutable embedding model reference for module %s; using %s-dimensional hash embeddings",
            module_name,
            fallback_dimensions,
        )
        return HashEmbeddingFunction(dimensions=fallback_dimensions)

    model_name, revision = reference
    cache_key = f"{model_name}@{revision}"
    if cache_key not in _cache:
        try:
            _cache[cache_key] = ef.SentenceTransformerEmbeddingFunction(
                model_name=model_name,
                revision=revision,
            )
        except Exception as exc:
            # Do not retry without revision: that would silently load a mutable
            # upstream default branch and defeat the provenance pin.
            LOGGER.warning(
                "Pinned embedding model %s@%s could not be loaded; using hash embeddings: %s",
                model_name,
                revision,
                exc,
            )
            _cache[cache_key] = HashEmbeddingFunction(dimensions=fallback_dimensions)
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
