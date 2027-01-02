"""Manifest-pinned local semantic similarity."""

from __future__ import annotations

import logging
import threading

from core.model_manifest import resolve_model_reference

logger = logging.getLogger("ocbrain.learning.similarity")

# Lazy loading avoids model downloads and initialization during module import.
_model = None
_model_load_attempted = False
_model_lock = threading.Lock()


def get_model():
    """Load the pinned MiniLM revision once; never fall back to a mutable alias."""
    global _model, _model_load_attempted
    if _model_load_attempted:
        return _model

    with _model_lock:
        if _model_load_attempted:
            return _model
        _model_load_attempted = True

        reference = resolve_model_reference("embeddings", "minilm_l6_v2")
        if reference is None:
            logger.error(
                "No immutable MiniLM model reference is configured; semantic similarity is unavailable."
            )
            return None

        model_name, revision = reference
        try:
            from sentence_transformers import SentenceTransformer

            logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
            logger.info("Loading pinned SentenceTransformer model %s@%s", model_name, revision)
            _model = SentenceTransformer(model_name, revision=revision)
            logger.info("Pinned similarity model loaded successfully.")
        except Exception as exc:
            # Do not retry with only the model alias: that could resolve a
            # different upstream revision and invalidate the recorded pin.
            logger.error(
                "Could not load pinned similarity model %s@%s: %s",
                model_name,
                revision,
                exc,
            )
            _model = None
        return _model


def semantic_similarity(a: str, b: str) -> float:
    """
    Compute cosine similarity using the manifest-pinned local embedding model.
    Returns a normalized score [0-1], or 0.0 when the pinned model is unavailable.
    """
    if not a or not b:
        return 0.0

    model = get_model()
    if model is None:
        return 0.0

    try:
        from scipy.spatial.distance import cosine
    except ImportError:
        logger.error("scipy is not installed. Similarity scores will be 0.0.")
        return 0.0

    try:
        embeddings = model.encode([a, b])
        # cosine() returns distance [0, 2]. Similarity is 1 - distance.
        dist = cosine(embeddings[0], embeddings[1])
        sim = max(0.0, min(1.0, 1.0 - dist))
        return float(sim)
    except Exception as exc:
        logger.error("Semantic similarity calculation failed: %s", exc)
        return 0.0
