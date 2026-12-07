import asyncio
import os
import sqlite3
import logging
import ntpath
import posixpath
import sys
import time
from collections import deque
from contextlib import closing
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger("ocbrain.runtime.state")


class ClosingConnection(sqlite3.Connection):
    """SQLite connection that closes when leaving a context manager."""

    def __exit__(self, exc_type, exc_value, traceback):
        result = super().__exit__(exc_type, exc_value, traceback)
        self.close()
        return result


_ORIGINAL_SQLITE_CONNECT = getattr(sqlite3, "_ocbrain_original_connect", sqlite3.connect)
sqlite3._ocbrain_original_connect = _ORIGINAL_SQLITE_CONNECT


def _connect_closing(*args, **kwargs):
    kwargs.setdefault("factory", ClosingConnection)
    return _ORIGINAL_SQLITE_CONNECT(*args, **kwargs)


sqlite3.connect = _connect_closing


class StateQueue(deque):
    """Deque with a Queue-like qsize() used by diagnostics and tests."""

    def qsize(self) -> int:
        return len(self)


def default_state_db_path(frozen=None, platform=None, env=None, home=None) -> Path:
    """Resolve a writable database path for frozen installs; keep checkout behavior unchanged."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    env = os.environ if env is None else env
    if env.get("OCBRAIN_RUNTIME_DIR"):
        return Path(env["OCBRAIN_RUNTIME_DIR"]).expanduser() / "runtime_state.sqlite"
    if env.get("OCBRAIN_DATA_DIR"):
        return Path(env["OCBRAIN_DATA_DIR"]).expanduser() / "runtime_state.sqlite"
    if not frozen:
        project_root = Path(__file__).resolve().parents[2]
        if (project_root / "pyproject.toml").is_file() and (project_root / "config" / "settings.toml").is_file():
            return Path(".data/runtime_state.sqlite")

    platform = platform or sys.platform
    home = home or str(Path.home())
    if platform.startswith("win"):
        base = env.get("LOCALAPPDATA") or ntpath.join(home, "AppData", "Local")
        return Path(ntpath.join(base, "OCBrain", "runtime_state.sqlite"))
    if platform == "darwin":
        return Path(posixpath.join(home, "Library", "Application Support", "OCBrain", "runtime_state.sqlite"))
    base = env.get("XDG_DATA_HOME") or posixpath.join(home, ".local", "share")
    return Path(posixpath.join(base, "ocbrain", "runtime_state.sqlite"))


class StateStore:
    """
    Manages runtime state (maturity scores, training data) in SQLite.
    Implements an async write queue to batch I/O and prevent blocking.
    """
    def __init__(self, db_path: str | None = None):
        self.db_path = Path(db_path) if db_path is not None else default_state_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        
        self._queue = StateQueue()
        self._queue_lock = asyncio.Lock()
        self._flush_task = None
        self._cache = {} # In-memory cache for fast reads
        self._current_batch_size = 100
        self._max_batch_size = 500
        self._load_cache()

    def _init_db(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS maturity (
                    module_name TEXT PRIMARY KEY,
                    score REAL,
                    query_count INTEGER,
                    updated_at REAL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS training_pairs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_name TEXT,
                    query TEXT,
                    answer TEXT,
                    timestamp REAL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tp_module ON training_pairs(module_name)")

    def _load_cache(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute("SELECT module_name, score, query_count FROM maturity")
            for row in cursor:
                self._cache[row[0]] = {"score": row[1], "query_count": row[2]}

    def get_maturity(self, module_name: str) -> Dict[str, Any]:
        return self._cache.get(module_name, {"score": 0.0, "query_count": 0})

    async def update_maturity(self, module_name: str, score: float, query_count: int):
        # Update cache immediately for consistent reads
        self._cache[module_name] = {"score": score, "query_count": query_count}
        async with self._queue_lock:
            self._queue.append(("maturity", (module_name, score, query_count, time.time())))

    async def record_training_pair(self, module_name: str, query: str, answer: str):
        async with self._queue_lock:
            self._queue.append(("training", (module_name, query, answer, time.time())))

    async def start(self):
        if self._flush_task is None:
            self._flush_task = asyncio.create_task(self._flush_loop())

    async def stop(self):
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
            # Final flush
            await self._flush_batch()
            try:
                with closing(sqlite3.connect(self.db_path, timeout=20.0)) as conn:
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    conn.execute("PRAGMA journal_mode=DELETE")
            except Exception as e:
                logger.debug("StateStore shutdown checkpoint skipped: %s", e)
            self._flush_task = None
            import gc
            gc.collect()

    async def _flush_loop(self):
        while True:
            try:
                # If the queue is large, we flush more frequently (Adaptive Flushing)
                q_size = len(self._queue)
                if q_size > 500:
                    wait_time = 0.5 # Backlog mode
                elif q_size > 0:
                    wait_time = 1.0 # Active mode
                else:
                    wait_time = 5.0 # Idle mode
                
                await asyncio.sleep(wait_time)
                await self._flush_batch()
            except Exception as e:
                logger.error(f"Error in StateStore flush loop: {e}")

    async def _flush_batch(self):
        batch = []
        async with self._queue_lock:
            # Pull up to current batch size from the head
            while self._queue and len(batch) < self._current_batch_size:
                batch.append(self._queue.popleft())

        if not batch:
            return

        # --- OPTIMIZATION: Event Coalescing ---
        # Maturity updates are 'state-overwrite'. Only the newest in a batch matters.
        # Training pairs are 'append-only'. All must be preserved.
        coalesced_maturity = {}   # module_name -> latest_data
        training_to_write  = []

        for msg_type, data in batch:
            if msg_type == "maturity":
                # data is (module_name, score, query_count, timestamp)
                coalesced_maturity[data[0]] = data
            elif msg_type == "training":
                training_to_write.append(data)

        try:
            # BUG-04 FIX: All blocking SQLite I/O dispatched to thread executor.
            # The event loop is never blocked; batching, ordering, WAL mode,
            # durability, and AIMD congestion control are all preserved.
            start_flush = time.perf_counter()

            flush_time = await asyncio.get_event_loop().run_in_executor(
                None,
                self._flush_sync,
                dict(coalesced_maturity),   # pass copies — immutable in executor
                list(training_to_write),
                start_flush,
            )

            # Adaptive Congestion Control (AIMD) — runs on event loop (cheap)
            if flush_time < 0.1:  # Fast DB
                self._current_batch_size = min(
                    self._max_batch_size, self._current_batch_size + 20
                )
            elif flush_time > 0.5:  # Slow DB
                self._current_batch_size = max(50, self._current_batch_size - 50)
                logger.warning(
                    "[StateStore] DB Congestion: shrinking batch to %d",
                    self._current_batch_size,
                )

        except Exception as e:
            logger.error(
                "Failed to flush state batch: %s. Re-queueing %d items at FRONT.",
                e, len(batch),
            )
            # Critical: Re-queue items at the FRONT to preserve ordering.
            async with self._queue_lock:
                for item in reversed(batch):
                    self._queue.appendleft(item)
            await asyncio.sleep(2.0)  # Longer backoff on DB pressure

    def _flush_sync(
        self,
        coalesced_maturity: dict,
        training_to_write: list,
        start_flush: float,
    ) -> float:
        """Blocking SQLite work — always runs in a thread executor (BUG-04 fix).

        Returns the elapsed flush time in seconds for AIMD congestion control.
        Raises on any SQLite error so _flush_batch can re-queue the batch.
        """
        with closing(sqlite3.connect(self.db_path, timeout=20.0)) as conn:
            if coalesced_maturity:
                conn.executemany(
                    """
                    INSERT INTO maturity (module_name, score, query_count, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(module_name) DO UPDATE SET
                        score=excluded.score,
                        query_count=excluded.query_count,
                        updated_at=excluded.updated_at
                    """,
                    list(coalesced_maturity.values()),
                )

            if training_to_write:
                conn.executemany(
                    """
                    INSERT INTO training_pairs (module_name, query, answer, timestamp)
                    VALUES (?, ?, ?, ?)
                    """,
                    training_to_write,
                )

            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

        return time.perf_counter() - start_flush

# Singleton instance
state_store = StateStore()
