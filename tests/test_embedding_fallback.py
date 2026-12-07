"""Offline-safe expert-module embedding initialization regressions."""

from modules import embedding_fn


def test_hash_embedder_is_used_when_sentence_transformer_weights_cannot_download(monkeypatch):
    from chromadb.utils import embedding_functions

    def fail_to_load(**kwargs):
        raise OSError("simulated offline model download failure")

    monkeypatch.setattr(
        embedding_functions,
        "SentenceTransformerEmbeddingFunction",
        fail_to_load,
    )
    embedding_fn._cache.clear()
    try:
        embedder = embedding_fn.get_embedding_function("coding")
        assert isinstance(embedder, embedding_fn.HashEmbeddingFunction)
        vectors = embedder(["offline startup must still work"])
        assert len(vectors) == 1
        assert len(vectors[0]) == 384
    finally:
        embedding_fn._cache.clear()


def test_hash_embedder_is_cached_after_model_initialization_failure(monkeypatch):
    from chromadb.utils import embedding_functions

    calls = 0

    def fail_to_load(**kwargs):
        nonlocal calls
        calls += 1
        raise RuntimeError("simulated model initialization failure")

    monkeypatch.setattr(
        embedding_functions,
        "SentenceTransformerEmbeddingFunction",
        fail_to_load,
    )
    embedding_fn._cache.clear()
    try:
        first = embedding_fn.get_embedding_function("coding")
        second = embedding_fn.get_embedding_function("coding")
        assert first is second
        assert calls == 1
    finally:
        embedding_fn._cache.clear()
