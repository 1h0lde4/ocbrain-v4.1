"""Tests for fail-closed model reference resolution and loading."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from core import model_manifest
from core.learning import similarity
from core.memory.backends import memory_vector
from interface import voice
from modules import embedding_fn


def test_huggingface_model_license_urls_are_pinned_to_the_model_revision():
    manifest = model_manifest.load_model_manifest()
    pinned_entries = (
        ("embeddings", "minilm_l6_v2"),
        ("embeddings", "mpnet_base_v2"),
        ("finetuning", "mistral_7b_bnb_4bit"),
        ("finetuning", "mistral_7b_v0_1"),
    )

    for section, key in pinned_entries:
        entry = manifest[section][key]
        revision = entry["revision"]
        repo_id = entry["repo_id"]
        expected = f"https://huggingface.co/{repo_id}/blob/{revision}/README.md"
        assert entry["license_url"] == expected, f"{section}.{key}"


def test_packaged_model_manifest_matches_the_source_manifest():
    root = Path(__file__).resolve().parents[1]
    source = root / "config" / "models_manifest.toml"
    packaged = root / "core" / "defaults" / "models_manifest.toml"
    assert packaged.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")


def test_model_reference_requires_a_full_immutable_commit(tmp_path):
    manifest = tmp_path / "models_manifest.toml"
    manifest.write_text(
        '[embeddings.minilm_l6_v2]\n'
        'repo_id = "sentence-transformers/all-MiniLM-L6-v2"\n'
        'revision = "0123456789abcdef0123456789abcdef01234567"\n',
        encoding="utf-8",
    )

    assert model_manifest.resolve_model_reference(
        "embeddings", "minilm_l6_v2", manifest
    ) == (
        "sentence-transformers/all-MiniLM-L6-v2",
        "0123456789abcdef0123456789abcdef01234567",
    )

    manifest.write_text(
        '[embeddings.minilm_l6_v2]\n'
        'repo_id = "sentence-transformers/all-MiniLM-L6-v2"\n'
        'revision = "main"\n',
        encoding="utf-8",
    )
    assert model_manifest.resolve_model_reference(
        "embeddings", "minilm_l6_v2", manifest
    ) is None


def test_model_reference_missing_or_malformed_manifest_fails_closed(tmp_path):
    missing = tmp_path / "missing.toml"
    malformed = tmp_path / "malformed.toml"
    malformed.write_text("[embeddings\n", encoding="utf-8")

    assert model_manifest.resolve_model_reference(
        "embeddings", "minilm_l6_v2", missing
    ) is None
    assert model_manifest.resolve_model_reference(
        "embeddings", "minilm_l6_v2", malformed
    ) is None


def _install_fake_chromadb(monkeypatch, embedding_function):
    chromadb = types.ModuleType("chromadb")
    chromadb.__path__ = []
    utils = types.ModuleType("chromadb.utils")
    utils.__path__ = []
    embedding_functions = types.ModuleType("chromadb.utils.embedding_functions")
    embedding_functions.SentenceTransformerEmbeddingFunction = embedding_function
    utils.embedding_functions = embedding_functions
    chromadb.utils = utils
    monkeypatch.setitem(sys.modules, "chromadb", chromadb)
    monkeypatch.setitem(sys.modules, "chromadb.utils", utils)
    monkeypatch.setitem(
        sys.modules, "chromadb.utils.embedding_functions", embedding_functions
    )


def test_chroma_embedding_loader_passes_the_manifest_revision(monkeypatch):
    calls = []

    class FakeEmbeddingFunction:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    _install_fake_chromadb(monkeypatch, FakeEmbeddingFunction)
    monkeypatch.setattr(
        embedding_fn,
        "resolve_model_reference",
        lambda section, key: ("sentence-transformers/all-MiniLM-L6-v2", "a" * 40),
    )
    embedding_fn._cache.clear()

    result = embedding_fn.get_embedding_function("coding")

    assert isinstance(result, FakeEmbeddingFunction)
    assert calls == [{
        "model_name": "sentence-transformers/all-MiniLM-L6-v2",
        "revision": "a" * 40,
    }]


def test_chroma_embedding_loader_does_not_retry_without_revision(monkeypatch):
    calls = []

    class FailingEmbeddingFunction:
        def __init__(self, **kwargs):
            calls.append(kwargs)
            raise TypeError("revision argument rejected")

    _install_fake_chromadb(monkeypatch, FailingEmbeddingFunction)
    monkeypatch.setattr(
        embedding_fn,
        "resolve_model_reference",
        lambda section, key: ("sentence-transformers/all-MiniLM-L6-v2", "b" * 40),
    )
    embedding_fn._cache.clear()

    result = embedding_fn.get_embedding_function("coding")

    assert isinstance(result, embedding_fn.HashEmbeddingFunction)
    assert calls == [{
        "model_name": "sentence-transformers/all-MiniLM-L6-v2",
        "revision": "b" * 40,
    }]


def test_chroma_embedding_loader_uses_hash_when_pin_is_missing(monkeypatch):
    calls = []

    class FakeEmbeddingFunction:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    _install_fake_chromadb(monkeypatch, FakeEmbeddingFunction)
    monkeypatch.setattr(
        embedding_fn, "resolve_model_reference", lambda section, key: None
    )
    embedding_fn._cache.clear()

    result = embedding_fn.get_embedding_function("coding")

    assert isinstance(result, embedding_fn.HashEmbeddingFunction)
    assert calls == []


def test_knowledge_hash_fallback_preserves_mpnet_dimensions(monkeypatch):
    calls = []

    class FakeEmbeddingFunction:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    _install_fake_chromadb(monkeypatch, FakeEmbeddingFunction)
    monkeypatch.setattr(
        embedding_fn, "resolve_model_reference", lambda section, key: None
    )
    embedding_fn._cache.clear()

    result = embedding_fn.get_embedding_function("knowledge")

    assert isinstance(result, embedding_fn.HashEmbeddingFunction)
    assert result.dimensions == 768
    assert calls == []


def test_similarity_loader_passes_the_manifest_revision(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, model_name, **kwargs):
            calls.append((model_name, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.setattr(
        similarity,
        "resolve_model_reference",
        lambda section, key: ("sentence-transformers/all-MiniLM-L6-v2", "c" * 40),
    )
    monkeypatch.setattr(similarity, "_model", None)
    monkeypatch.setattr(similarity, "_model_load_attempted", False)

    result = similarity.get_model()

    assert isinstance(result, FakeSentenceTransformer)
    assert calls == [(
        "sentence-transformers/all-MiniLM-L6-v2",
        {"revision": "c" * 40},
    )]


def test_similarity_loader_does_not_load_model_without_a_pin(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.setattr(
        similarity, "resolve_model_reference", lambda section, key: None
    )
    monkeypatch.setattr(similarity, "_model", None)
    monkeypatch.setattr(similarity, "_model_load_attempted", False)

    assert similarity.get_model() is None
    assert calls == []


def test_memory_vector_backend_uses_manifest_revision(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, model_name, **kwargs):
            calls.append((model_name, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.setattr(
        memory_vector,
        "resolve_model_reference",
        lambda section, key: ("sentence-transformers/all-MiniLM-L6-v2", "d" * 40),
    )

    backend = memory_vector.InMemoryVectorBackend()
    assert backend._try_load_model() is True
    assert calls == [(
        "sentence-transformers/all-MiniLM-L6-v2",
        {"revision": "d" * 40},
    )]


def test_memory_vector_backend_stays_bm25_only_without_a_pin(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.setattr(
        memory_vector,
        "resolve_model_reference",
        lambda section, key: None,
    )

    backend = memory_vector.InMemoryVectorBackend()
    assert backend._try_load_model() is False
    assert backend._model is None
    assert calls == []


def test_memory_vector_backend_refuses_unmanifested_custom_model(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.setattr(
        memory_vector,
        "resolve_model_reference",
        lambda section, key: ("sentence-transformers/all-MiniLM-L6-v2", "e" * 40),
    )

    backend = memory_vector.InMemoryVectorBackend("untracked/custom-model")
    assert backend._try_load_model() is False
    assert calls == []


def test_memory_vector_backend_supports_the_pinned_mpnet_manifest_entry(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, model_name, **kwargs):
            calls.append((model_name, kwargs))

    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)

    def resolve(section, key):
        assert section == "embeddings"
        if key == "mpnet_base_v2":
            return "sentence-transformers/all-mpnet-base-v2", "f" * 40
        return None

    monkeypatch.setattr(memory_vector, "resolve_model_reference", resolve)
    backend = memory_vector.InMemoryVectorBackend("all-mpnet-base-v2")

    assert backend._try_load_model() is True
    assert calls == [(
        "sentence-transformers/all-mpnet-base-v2",
        {"revision": "f" * 40},
    )]


def test_whisper_asset_resolver_checks_package_url_and_sha256(tmp_path):
    manifest = tmp_path / "models_manifest.toml"
    digest = "1" * 64
    url = f"https://example.invalid/models/{digest}/base.pt"
    manifest.write_text(
        '[whisper.base]\n'
        'model_name = "base"\n'
        f'asset_url = "{url}"\n'
        f'sha256 = "{digest}"\n',
        encoding="utf-8",
    )

    assert model_manifest.resolve_model_asset(
        "whisper", "base", {"base": url}, manifest
    ) == ("base", url, digest)
    assert model_manifest.resolve_model_asset(
        "whisper", "base", {"base": url + ".other"}, manifest
    ) is None

    bad_manifest = tmp_path / "bad_models_manifest.toml"
    bad_manifest.write_text(
        '[whisper.base]\n'
        'model_name = "base"\n'
        f'asset_url = "https://example.invalid/models/{"2" * 64}/base.pt"\n'
        f'sha256 = "{digest}"\n',
        encoding="utf-8",
    )
    assert model_manifest.resolve_model_asset(
        "whisper", "base", {"base": url}, bad_manifest
    ) is None


def test_voice_loader_passes_only_manifest_verified_whisper_name(monkeypatch):
    calls = []

    class FakeWhisper:
        _MODELS = {"base": "https://example.invalid/models/" + "3" * 64 + "/base.pt"}

        @staticmethod
        def load_model(name):
            calls.append(name)
            return object()

    monkeypatch.setattr(
        voice,
        "resolve_model_asset",
        lambda section, key, mapping: (
            "base",
            FakeWhisper._MODELS["base"],
            "3" * 64,
        ) if mapping == FakeWhisper._MODELS else None,
    )

    model = voice._load_pinned_whisper_base(FakeWhisper)
    assert model is not None
    assert calls == ["base"]


def test_voice_loader_fails_closed_on_whisper_package_mapping_mismatch(monkeypatch):
    calls = []

    class FakeWhisper:
        _MODELS = {"base": "https://example.invalid/models/" + "4" * 64 + "/base.pt"}

        @staticmethod
        def load_model(name):
            calls.append(name)
            return object()

    monkeypatch.setattr(voice, "resolve_model_asset", lambda *args: None)

    with pytest.raises(RuntimeError, match="manifest-pinned base checkpoint"):
        voice._load_pinned_whisper_base(FakeWhisper)
    assert calls == []
