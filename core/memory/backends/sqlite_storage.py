"""
core/memory/backends/sqlite_storage.py — SQLiteStorageBackend (L1 Episodic)

Implements StorageBackend via SQLite WAL + FTS5.
All blocking sqlite3 calls run in asyncio.get_event_loop().run_in_executor()
to avoid event loop starvation (§5, Issue 9 pattern).

Schema: knowledge_entries + knowledge_entries_fts (virtual, FTS5)
FTS5 triggers keep the virtual table in sync automatically.
"""

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.memory.backends.base import StorageBackend
from core.memory.knowledge_entry import KnowledgeEntry

logger = logging.getLogger("ocbrain.memory.backends.sqlite_storage")

DEFAULT_DB_PATH = ".data/memory/unified.db"

# Characters removed from user query text before it is turned into an FTS5 MATCH
# expression (DEBT-042).  NUL ends the expression early inside SQLite's FTS5 parser
# ("unterminated string") and a lone surrogate cannot be encoded to UTF-8 by the
# sqlite3 parameter binding.  Neither can occur in indexed text, so dropping them
# changes no match.
_FTS_UNBINDABLE_CHARS = re.compile("[\x00\ud800-\udfff]")


# ── Full-text schema versioning (G4) ─────────────────────────────────────────
# Owner decisions of 2026-11-24 (ledger D-4, D-9, D-10 in
# docs/studies/g4-fts-errata-oct2026/decision_ledger_1d813bd_OPEN.md):
#   D-4   a completed, verified migration is recorded in PRAGMA user_version,
#         written in the same transaction as the verified state;
#   D-9   the main process migrates first; a process that must not migrate
#         constructs the backend with migrate=False and only verifies;
#   D-10  an unrecognised, malformed or newer state is refused (fail closed)
#         and the database is left untouched.
# D-2 (minimum supported SQLite version) is NOT decided; see _RANK1_MIN_SQLITE.
FTS_SCHEMA_VERSION = 1

# FTS5 'integrity-check' with rank=1 (index compared with the content table)
# exists from SQLite 3.44.0. Older builds get the structural check plus the
# independent rowid comparison in _verify_index().
_RANK1_MIN_SQLITE = (3, 44, 0)


class FtsSchemaError(RuntimeError):
    """The L1 full-text schema could not be created, migrated or confirmed."""


class FtsSchemaRefusedError(FtsSchemaError):
    """D-10, fail closed: the schema or its marker is unrecognised, malformed
    or newer than this code. Nothing was changed."""


class FtsMigrationRequiredError(FtsSchemaError):
    """D-9: this process was constructed with migrate=False and found a
    database that has not been migrated. It does not migrate; start the main
    process first."""


class FtsMigrationFailedError(FtsSchemaError):
    """The migration did not commit (write lock not obtained within the busy
    timeout, a step failed, or verification failed). The transaction was
    rolled back and the database is in its previous state. This is never to
    be read as "already migrated"."""


_SQL_TABLE = """CREATE TABLE IF NOT EXISTS knowledge_entries (
    entry_id       TEXT PRIMARY KEY,
    layer          TEXT NOT NULL,
    content        TEXT NOT NULL,
    summary        TEXT NOT NULL DEFAULT '',
    importance     REAL NOT NULL DEFAULT 0.5,
    confidence     REAL NOT NULL DEFAULT 1.0,
    truth_status   TEXT NOT NULL DEFAULT 'unknown',
    trust_score    REAL NOT NULL DEFAULT 1.0,
    source         TEXT NOT NULL DEFAULT '',
    worker_id      TEXT NOT NULL DEFAULT '',
    workflow_id    TEXT NOT NULL DEFAULT '',
    derived_from   TEXT NOT NULL DEFAULT '[]',
    supports       TEXT NOT NULL DEFAULT '[]',
    contradicts    TEXT NOT NULL DEFAULT '[]',
    supersedes     TEXT NOT NULL DEFAULT '[]',
    graph_node_id  TEXT,
    tags           TEXT NOT NULL DEFAULT '[]',
    metadata       TEXT NOT NULL DEFAULT '{}',
    procedure_name TEXT,
    created_at     REAL NOT NULL,
    updated_at     REAL NOT NULL,
    accessed_at    REAL NOT NULL,
    access_count   INTEGER NOT NULL DEFAULT 0
)"""

_SQL_FTS = """CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_entries_fts
USING fts5(
    content,
    summary,
    tags,
    content='knowledge_entries',
    content_rowid='rowid'
)"""

_SQL_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_ke_layer ON knowledge_entries(layer)",
    "CREATE INDEX IF NOT EXISTS idx_ke_importance ON knowledge_entries(importance DESC)",
    "CREATE INDEX IF NOT EXISTS idx_ke_truth ON knowledge_entries(truth_status)",
    "CREATE INDEX IF NOT EXISTS idx_ke_created ON knowledge_entries(created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_ke_source ON knowledge_entries(source)",
    "CREATE INDEX IF NOT EXISTS idx_ke_procedure ON knowledge_entries(procedure_name) WHERE procedure_name IS NOT NULL",
)

# Canonical trigger definitions. ke_ad uses the documented external-content
# pattern (FTS5 docs, "External Content Tables"): the 'delete' command with
# the OLD column values. The previous body, DELETE FROM knowledge_entries_fts
# WHERE rowid=old.rowid, runs after the content row is gone, so FTS5 cannot
# read the old values and the row's postings stay in the index.
_TRIGGER_SQL = {
    "ke_ai": """CREATE TRIGGER ke_ai AFTER INSERT ON knowledge_entries BEGIN
    INSERT INTO knowledge_entries_fts(rowid, content, summary, tags)
    VALUES (new.rowid, new.content, new.summary, new.tags);
END""",
    "ke_au": """CREATE TRIGGER ke_au AFTER UPDATE ON knowledge_entries BEGIN
    INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rowid, content, summary, tags)
    VALUES ('delete', old.rowid, old.content, old.summary, old.tags);
    INSERT INTO knowledge_entries_fts(rowid, content, summary, tags)
    VALUES (new.rowid, new.content, new.summary, new.tags);
END""",
    "ke_ad": """CREATE TRIGGER ke_ad AFTER DELETE ON knowledge_entries BEGIN
    INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rowid, content, summary, tags)
    VALUES ('delete', old.rowid, old.content, old.summary, old.tags);
END""",
}


def _norm(sql: Optional[str]) -> str:
    """Whitespace-normalised trigger text, for exact comparison."""
    return " ".join((sql or "").split())


_CANONICAL_KE_AD = _norm(_TRIGGER_SQL["ke_ad"])
# The only ke_ad text ever shipped (sqlite_storage.py history, 81d3069 onward).
_LEGACY_KE_AD = _norm(
    "CREATE TRIGGER ke_ad AFTER DELETE ON knowledge_entries BEGIN "
    "DELETE FROM knowledge_entries_fts WHERE rowid=old.rowid; END"
)


@dataclass(frozen=True)
class _SchemaState:
    """Result of classifying a database. Pure reads; see _classify()."""
    kind: str            # "fresh" | "legacy" | "current" | "refuse"
    reason: str = ""
    ke_ai: str = ""      # "absent" | "present"
    ke_au: str = ""      # "absent" | "ok" | "legacy"
    ke_ad: str = ""      # "absent" | "canonical" | "legacy"



class SQLiteStorageBackend(StorageBackend):
    """
    Primary CRUD + FTS5 text search backend for L1 Episodic memory.

    Design decisions:
    - WAL mode: concurrent reads without blocking writes
    - FTS5 triggers: no manual index maintenance needed
    - run_in_executor: all sqlite3 calls off the event loop (§20.4)
    - Single connection per call: avoids connection pool complexity
    - UPSERT on entry_id: idempotent write for migration safety
    """

    def __init__(self, db_path: str = DEFAULT_DB_PATH, *,
                 migrate: bool = True, busy_timeout: float = 20.0):
        """
        migrate=True (default): this process may create or migrate the schema.
            Per owner decision D-9 that is the main process, which constructs
            the backend before any other process starts.
        migrate=False: verify only. The process never writes schema; it
            raises FtsMigrationRequiredError if the database has not been
            migrated and FtsSchemaRefusedError for an unrecognised, malformed
            or newer state (D-10). Worker-pool, webhook and task-runner
            processes must use this mode. Nothing enforces that convention
            yet: today no code path starts a second OS process that
            constructs the backend.
        busy_timeout: seconds to wait for the migration write lock. Running
            out of time raises FtsMigrationFailedError -- the process did NOT
            migrate, which is not the same as "already migrated".
        """
        self.db_path = str(Path(db_path).resolve())
        self._migrate = bool(migrate)
        self._busy_timeout = float(busy_timeout)
        self.schema_outcome = ""   # "current" | "initialised" | "migrated"
        if self._migrate:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_sync()
        logger.info("SQLiteStorageBackend ready: %s (schema %s)",
                    self.db_path, self.schema_outcome)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=self._busy_timeout)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        return conn

    # ── Schema: create / migrate / verify (G4) ─────────────────────────────

    def _init_sync(self) -> None:
        """Bring the L1 schema to FTS_SCHEMA_VERSION. Called once at
        construction (not in the event loop)."""
        if not self._migrate and not os.path.exists(self.db_path):
            raise FtsMigrationRequiredError(
                f"{self.db_path} does not exist and this process was "
                f"constructed with migrate=False; the main process creates "
                f"and migrates the database first (D-9)."
            )
        with closing(self._connect()) as conn:
            self.schema_outcome = self._ensure_schema(conn)

    @staticmethod
    def _rows(conn: sqlite3.Connection, sql: str) -> list:
        # fetchall() on purpose: a half-read statement keeps a read snapshot
        # open, and a connection holding an older WAL snapshot cannot then
        # become the writer (it fails at once with "database is locked").
        return conn.execute(sql).fetchall()

    def _classify(self, conn: sqlite3.Connection) -> _SchemaState:
        """Classify the database. Reads only."""
        version = self._rows(conn, "PRAGMA user_version")[0][0]
        objs = {
            (r["type"], r["name"]): r["sql"]
            for r in self._rows(
                conn,
                "SELECT type, name, sql FROM sqlite_master WHERE name IN "
                "('knowledge_entries','knowledge_entries_fts','ke_ai','ke_au','ke_ad')",
            )
        }
        has_table = ("table", "knowledge_entries") in objs
        has_fts = ("table", "knowledge_entries_fts") in objs

        ke_ai = "present" if ("trigger", "ke_ai") in objs else "absent"
        au_sql = objs.get(("trigger", "ke_au"))
        ke_au = "absent" if au_sql is None else ("ok" if "'delete'" in au_sql else "legacy")
        ad_sql = objs.get(("trigger", "ke_ad"))
        if ad_sql is None:
            ke_ad = "absent"
        elif _norm(ad_sql) == _CANONICAL_KE_AD:
            ke_ad = "canonical"
        elif _norm(ad_sql) == _LEGACY_KE_AD:
            ke_ad = "legacy"
        else:
            return _SchemaState("refuse", "trigger ke_ad has an unrecognised definition")

        if version < 0:
            return _SchemaState("refuse", f"user_version {version} is not a valid schema marker")
        if version > FTS_SCHEMA_VERSION:
            return _SchemaState(
                "refuse",
                f"user_version {version} is newer than this code understands "
                f"(it knows {FTS_SCHEMA_VERSION})",
            )

        if not has_table:
            if version != 0 or has_fts or ke_ai != "absent" or ke_au != "absent" or ke_ad != "absent":
                return _SchemaState(
                    "refuse",
                    "full-text objects or a schema marker exist without the knowledge_entries table",
                )
            return _SchemaState("fresh", "", ke_ai, ke_au, ke_ad)

        if version == FTS_SCHEMA_VERSION:
            if has_fts and ke_ai == "present" and ke_au == "ok" and ke_ad == "canonical":
                return _SchemaState("current", "", ke_ai, ke_au, ke_ad)
            return _SchemaState(
                "refuse",
                "user_version says the schema was migrated but its triggers or "
                "FTS table do not match the migrated schema",
            )

        return _SchemaState("legacy", "", ke_ai, ke_au, ke_ad)

    def _ensure_schema(self, conn: sqlite3.Connection) -> str:
        state = self._classify(conn)          # lock-free fast path
        if state.kind == "refuse":
            raise FtsSchemaRefusedError(f"{self.db_path}: {state.reason}")
        if state.kind == "current":
            return "current"
        if not self._migrate:
            raise FtsMigrationRequiredError(
                f"{self.db_path} has not been migrated to full-text schema "
                f"version {FTS_SCHEMA_VERSION} ({state.kind} database) and this "
                f"process was constructed with migrate=False. The main process "
                f"migrates first (D-9)."
            )

        # BEGIN IMMEDIATE, never a deferred read-then-write (an upgrade can
        # fail at once with "database is locked").
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise FtsMigrationFailedError(
                f"{self.db_path}: could not take the write lock within "
                f"{self._busy_timeout:g}s ({exc}). This process did NOT "
                f"migrate the database; that is not the same as it being "
                f"already migrated."
            ) from exc

        committed = False
        try:
            state = self._classify(conn)      # the decision is taken INSIDE the lock
            if state.kind == "refuse":
                raise FtsSchemaRefusedError(f"{self.db_path}: {state.reason}")
            if state.kind == "current":       # another process finished first
                conn.rollback()
                return "current"
            # Explicit statements only: executescript() would COMMIT the
            # pending transaction first and break atomicity.
            self._apply_schema(conn, state)
            self._rebuild_index(conn)
            self._verify_index(conn)
            self._record_version(conn)
            conn.commit()
            committed = True
        except FtsSchemaError:
            if not committed and conn.in_transaction:
                conn.rollback()
            raise
        except Exception as exc:
            if not committed and conn.in_transaction:
                conn.rollback()
            raise FtsMigrationFailedError(
                f"{self.db_path}: schema migration failed and was rolled back "
                f"({type(exc).__name__}: {exc}). The database is in its "
                f"previous state."
            ) from exc

        outcome = "initialised" if state.kind == "fresh" else "migrated"
        self._on_schema_ready(outcome)
        return outcome

    def _apply_schema(self, conn: sqlite3.Connection, state: _SchemaState) -> None:
        conn.execute(_SQL_TABLE)
        conn.execute(_SQL_FTS)
        for ddl in _SQL_INDEXES:
            conn.execute(ddl)
        if state.ke_ai == "absent":
            conn.execute(_TRIGGER_SQL["ke_ai"])
        if state.ke_au == "legacy":
            # Session 4C: a raw UPDATE against the shadow table is unsafe.
            conn.execute("DROP TRIGGER ke_au")
        if state.ke_au in ("absent", "legacy"):
            conn.execute(_TRIGGER_SQL["ke_au"])
        if state.ke_ad == "legacy":
            conn.execute("DROP TRIGGER ke_ad")
        if state.ke_ad in ("absent", "legacy"):
            conn.execute(_TRIGGER_SQL["ke_ad"])

    def _rebuild_index(self, conn: sqlite3.Connection) -> None:
        # Regenerates the whole index from the content table, which removes
        # postings left behind by the old ke_ad (and by the pre-4C ke_au).
        conn.execute(
            "INSERT INTO knowledge_entries_fts(knowledge_entries_fts) VALUES('rebuild')"
        )

    def _verify_index(self, conn: sqlite3.Connection) -> None:
        """Raise unless the FTS index agrees with the content table."""
        if sqlite3.sqlite_version_info >= _RANK1_MIN_SQLITE:
            conn.execute(
                "INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rank) "
                "VALUES('integrity-check', 1)"
            )
        else:
            conn.execute(
                "INSERT INTO knowledge_entries_fts(knowledge_entries_fts) "
                "VALUES('integrity-check')"
            )
        # Independent reference, not derived from FTS5's own check: the set
        # of rowids the index knows about must equal the content rowids.
        ghosts = self._rows(
            conn,
            "SELECT count(*) FROM (SELECT id FROM knowledge_entries_fts_docsize "
            "EXCEPT SELECT rowid FROM knowledge_entries)",
        )[0][0]
        missing = self._rows(
            conn,
            "SELECT count(*) FROM (SELECT rowid FROM knowledge_entries "
            "EXCEPT SELECT id FROM knowledge_entries_fts_docsize)",
        )[0][0]
        if ghosts or missing:
            raise FtsMigrationFailedError(
                f"index does not match content after rebuild "
                f"({ghosts} ghost rowids, {missing} missing rowids)"
            )

    def _record_version(self, conn: sqlite3.Connection) -> None:
        # Transactional: committed or rolled back together with the schema
        # changes and the rebuild above.
        conn.execute(f"PRAGMA user_version = {int(FTS_SCHEMA_VERSION)}")

    def _on_schema_ready(self, outcome: str) -> None:
        """Runs after a successful COMMIT. Nothing here may be needed for
        correctness: if the process dies before or inside this method the
        next start classifies the database as current."""
        if outcome == "migrated":
            logger.warning(
                "L1 full-text schema migrated to version %d: ke_ad trigger "
                "corrected and FTS index rebuilt (%s)", FTS_SCHEMA_VERSION, self.db_path)
        else:
            logger.info("L1 full-text schema initialised at version %d (%s)",
                        FTS_SCHEMA_VERSION, self.db_path)

    # ── Async helpers ─────────────────────────────────────────────────────

    async def _run(self, fn):
        """Run blocking sqlite3 call in thread executor."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, fn)

    def _row_to_entry(self, row: sqlite3.Row) -> KnowledgeEntry:
        d = dict(row)
        return KnowledgeEntry.from_dict(d)

    # ── StorageBackend implementation ─────────────────────────────────────

    async def write(self, entry: KnowledgeEntry) -> str:
        def _write():
            d = entry.to_dict()
            with closing(self._connect()) as conn:
                conn.execute("""
                    INSERT INTO knowledge_entries (
                        entry_id, layer, content, summary, importance, confidence,
                        truth_status, trust_score, source, worker_id, workflow_id,
                        derived_from, supports, contradicts, supersedes,
                        graph_node_id, tags, metadata, procedure_name,
                        created_at, updated_at, accessed_at, access_count
                    ) VALUES (
                        :entry_id, :layer, :content, :summary, :importance, :confidence,
                        :truth_status, :trust_score, :source, :worker_id, :workflow_id,
                        :derived_from, :supports, :contradicts, :supersedes,
                        :graph_node_id, :tags, :metadata, :procedure_name,
                        :created_at, :updated_at, :accessed_at, :access_count
                    )
                    ON CONFLICT(entry_id) DO UPDATE SET
                        layer=excluded.layer, content=excluded.content,
                        summary=excluded.summary, importance=excluded.importance,
                        confidence=excluded.confidence, truth_status=excluded.truth_status,
                        trust_score=excluded.trust_score, source=excluded.source,
                        worker_id=excluded.worker_id, workflow_id=excluded.workflow_id,
                        derived_from=excluded.derived_from, supports=excluded.supports,
                        contradicts=excluded.contradicts, supersedes=excluded.supersedes,
                        graph_node_id=excluded.graph_node_id, tags=excluded.tags,
                        metadata=excluded.metadata, procedure_name=excluded.procedure_name,
                        updated_at=excluded.updated_at, accessed_at=excluded.accessed_at,
                        access_count=excluded.access_count
                """, d)
                conn.commit()
            return d["entry_id"]
        return await self._run(_write)

    async def read(self, entry_id: str) -> Optional[KnowledgeEntry]:
        def _read():
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT * FROM knowledge_entries WHERE entry_id=?",
                    (entry_id,)
                ).fetchone()
                if row:
                    # Bump access stats
                    conn.execute(
                        "UPDATE knowledge_entries "
                        "SET accessed_at=?, access_count=access_count+1 "
                        "WHERE entry_id=?",
                        (time.time(), entry_id)
                    )
                    conn.commit()
                return row
        row = await self._run(_read)
        return self._row_to_entry(row) if row else None

    async def update(self, entry_id: str, delta: Dict[str, Any]) -> bool:
        """Partial update. delta keys must be valid column names."""
        allowed = {
            "importance", "confidence", "truth_status", "summary",
            "graph_node_id", "tags", "metadata", "layer",
            "supports", "contradicts", "supersedes", "procedure_name",
        }
        safe = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v)
                for k, v in delta.items() if k in allowed}
        if not safe:
            return False
        safe["updated_at"] = time.time()
        safe["entry_id"] = entry_id
        cols = ", ".join(f"{k}=:{k}" for k in safe if k != "entry_id")

        def _update():
            with closing(self._connect()) as conn:
                cur = conn.execute(
                    f"UPDATE knowledge_entries SET {cols} WHERE entry_id=:entry_id",
                    safe
                )
                conn.commit()
                return cur.rowcount > 0
        return await self._run(_update)

    async def delete(self, entry_id: str) -> bool:
        def _delete():
            with closing(self._connect()) as conn:
                cur = conn.execute(
                    "DELETE FROM knowledge_entries WHERE entry_id=?", (entry_id,)
                )
                conn.commit()
                return cur.rowcount > 0
        return await self._run(_delete)

    async def search_text(self, query: str, limit: int = 10,
                           layer: Optional[str] = None,
                           min_importance: float = 0.0,
                           truth_status: Optional[str] = None
                           ) -> List[KnowledgeEntry]:
        def _search():
            with closing(self._connect()) as conn:
                if query.strip():
                    # FTS5 match via rowid join
                    sql = """
                        SELECT ke.* FROM knowledge_entries ke
                        JOIN knowledge_entries_fts fts
                          ON ke.rowid = fts.rowid
                        WHERE fts.knowledge_entries_fts MATCH ?
                          AND ke.importance >= ?
                          AND ke.truth_status != 'deprecated'
                    """
                    params: list = [
                        self._fts_escape(query), min_importance
                    ]
                else:
                    sql = """
                        SELECT * FROM knowledge_entries
                        WHERE importance >= ?
                          AND truth_status != 'deprecated'
                    """
                    params = [min_importance]

                if layer:
                    sql += " AND ke.layer=?" if "JOIN" in sql else " AND layer=?"
                    params.append(layer)
                if truth_status:
                    sql += " AND ke.truth_status=?" if "JOIN" in sql else " AND truth_status=?"
                    params.append(truth_status)

                sql += " ORDER BY ke.importance DESC" if "JOIN" in sql else " ORDER BY importance DESC"
                sql += f" LIMIT {int(limit)}"

                return conn.execute(sql, params).fetchall()

        rows = await self._run(_search)
        return [self._row_to_entry(r) for r in rows]

    async def get_by_layer(self, layer: str, limit: int = 100,
                            min_importance: float = 0.0) -> List[KnowledgeEntry]:
        def _get():
            with closing(self._connect()) as conn:
                return conn.execute(
                    "SELECT * FROM knowledge_entries "
                    "WHERE layer=? AND importance>=? AND truth_status!='deprecated' "
                    "ORDER BY importance DESC LIMIT ?",
                    (layer, min_importance, limit)
                ).fetchall()
        rows = await self._run(_get)
        return [self._row_to_entry(r) for r in rows]

    async def get_by_truth_status(self, truth_status: str,
                                   limit: int = 100) -> List[KnowledgeEntry]:
        def _get():
            with closing(self._connect()) as conn:
                return conn.execute(
                    "SELECT * FROM knowledge_entries WHERE truth_status=? "
                    "ORDER BY importance DESC LIMIT ?",
                    (truth_status, limit)
                ).fetchall()
        rows = await self._run(_get)
        return [self._row_to_entry(r) for r in rows]

    async def count(self, layer: Optional[str] = None) -> int:
        def _count():
            with closing(self._connect()) as conn:
                if layer:
                    return conn.execute(
                        "SELECT COUNT(*) FROM knowledge_entries WHERE layer=?",
                        (layer,)
                    ).fetchone()[0]
                return conn.execute(
                    "SELECT COUNT(*) FROM knowledge_entries"
                ).fetchone()[0]
        return await self._run(_count)

    async def stats(self) -> Dict[str, Any]:
        def _stats():
            with closing(self._connect()) as conn:
                total = conn.execute(
                    "SELECT COUNT(*) FROM knowledge_entries"
                ).fetchone()[0]
                by_layer = {
                    row[0]: row[1]
                    for row in conn.execute(
                        "SELECT layer, COUNT(*) FROM knowledge_entries GROUP BY layer"
                    ).fetchall()
                }
                by_truth = {
                    row[0]: row[1]
                    for row in conn.execute(
                        "SELECT truth_status, COUNT(*) FROM knowledge_entries "
                        "GROUP BY truth_status"
                    ).fetchall()
                }
            return {
                "backend": "SQLiteStorageBackend",
                "db_path": self.db_path,
                "total": total,
                "by_layer": by_layer,
                "by_truth_status": by_truth,
            }
        return await self._run(_stats)

    @staticmethod
    def _fts_escape(query: str) -> str:
        """Turn free text into a *literal* FTS5 MATCH expression (DEBT-042).

        Every whitespace-separated token becomes one double-quoted FTS5 string with
        any embedded ``"`` doubled, so user text is never parsed as FTS5 query
        syntax: no operators (``AND``/``OR``/``NOT``/``NEAR``), no column filters
        (``col:term``), no prefix (``*``), initial-token (``^``), grouping or
        negation characters, and no malformed expression from stray punctuation.
        The expression is still bound as an SQL parameter by ``search_text``; the
        two protections are independent.

        Term-matching semantics:

        * Tokens stay implicitly AND-ed, as before.
        * A plain word matches exactly as it did when it was unquoted.
        * A token that the tokenizer splits into several terms (``file.txt``,
          ``C++``, ``state-of-the-art``) matches those terms as an adjacent
          phrase.  This is what tokens already quoted for ``-``, ``:`` or ``'``
          always did; it now also applies to ``.``, ``,``, ``?``, ``/`` and every
          other punctuation character, which previously raised a syntax error.
        * Intentional change: the uppercase words ``AND``/``OR``/``NOT``/``NEAR``
          are now literal terms.  Before, a bare keyword acted as an FTS5
          operator (``cats OR dogs`` widened the search, a trailing ``NOT`` was a
          syntax error); user text must not select operator behaviour.
        * Punctuation-only tokens contribute no terms (FTS5 treats an empty
          phrase as neutral inside an AND); a query with no terms at all matches
          nothing.  Empty and whitespace-only queries never reach this function:
          ``search_text`` keeps its established unfiltered contract for them.
        * NUL and lone surrogate characters are removed (see
          ``_FTS_UNBINDABLE_CHARS``).
        """
        terms = []
        for word in query.split():
            word = _FTS_UNBINDABLE_CHARS.sub("", word)
            if word:
                terms.append('"' + word.replace('"', '""') + '"')
        return " ".join(terms) if terms else '""'
