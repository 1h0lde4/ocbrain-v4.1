"""Thread-safety stress test for BaseModule's retrieval cache.

Use an in-memory collection so this cache test does not initialize ChromaDB's
native HNSW backend or mutate tracked persistent-store fixtures.
"""

import asyncio
import threading
from typing import Any

from modules.base import BaseModule, _CACHE_LOCK, _CACHE_MAX_SIZE, _RETRIEVE_CACHE


class InMemoryCollection:
    """Minimal thread-safe collection surface used by retrieve() and ingest()."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._documents: dict[str, tuple[str, dict[str, Any]]] = {}

    def count(self) -> int:
        with self._lock:
            return len(self._documents)

    def query(self, query_texts, n_results, include):
        del query_texts, include
        with self._lock:
            values = list(self._documents.values())[:n_results]
        return {
            "documents": [[document for document, _ in values]],
            "metadatas": [[metadata for _, metadata in values]],
        }

    def upsert(self, documents, metadatas, ids) -> None:
        with self._lock:
            for document, metadata, identifier in zip(documents, metadatas, ids):
                self._documents[identifier] = (document, metadata)


class MockModule(BaseModule):
    name = "mock_concurrency_fixture"

    def __init__(self) -> None:
        # Deliberately bypass BaseModule.__init__: it creates a real
        # PersistentClient and imports the native HNSW backend.
        self.db = InMemoryCollection()
        self._cache_scope = f"test:{self.name}"

    async def run(self, task: str, context):
        raise NotImplementedError("the cache fixture does not execute tasks")

    async def run_own(self, task: str, context):
        raise NotImplementedError("the cache fixture does not execute tasks")


async def test_cache_concurrency():
    mod = MockModule()
    with _CACHE_LOCK:
        for key in [key for key in _RETRIEVE_CACHE if key[0] == mod.name]:
            del _RETRIEVE_CACHE[key]

    try:
        # Fill the cache near its configured limit using deterministic data.
        mod.ingest([f"seed_content_{i}" for i in range(120)])
        for i in range(120):
            mod.retrieve(f"query_{i}")

        async def hammering_retrieve():
            for i in range(100):
                await asyncio.to_thread(mod.retrieve, f"stress_{i}")

        async def hammering_ingest():
            for i in range(100):
                await asyncio.to_thread(mod.ingest, [f"new_content_{i}"])

        # These operations run on worker threads, exercising the real
        # RLock-protected cache and a thread-safe fake collection concurrently.
        await asyncio.gather(
            hammering_retrieve(),
            hammering_retrieve(),
            hammering_ingest(),
            hammering_ingest(),
        )

        with _CACHE_LOCK:
            module_keys = [key for key in _RETRIEVE_CACHE if key[0] == mod.name]
            assert len(module_keys) <= _CACHE_MAX_SIZE
    finally:
        with _CACHE_LOCK:
            for key in [key for key in _RETRIEVE_CACHE if key[0] == mod.name]:
                del _RETRIEVE_CACHE[key]


if __name__ == "__main__":
    asyncio.run(test_cache_concurrency())
