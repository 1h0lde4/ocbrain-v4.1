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
from core.paths import runtime_path

logger = logging.getLogger("ocbrain.memory.backends.sqlite_storage")

DEFAULT_DB_PATH = str(runtime_path("memory", "unified.db"))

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
#   D-2   (owner decision of 2026-11-27) the minimum supported SQLite version is
#         3.34.0; a backend constructed on an older engine refuses to run, before
#         it opens or touches the database (UnsupportedSqliteVersionError).
FTS_SCHEMA_VERSION = 1

# Why 3.34.0 (owner decision D-2): a SUPPORT POLICY, not a technical necessity.
# The one verifier is FTS5's own 'integrity-check' command with rank=1, which compares
# the index with the external content table. Observed on real builds (2026-11-27/28;
# engine_matrix.py in the revision-5 artifacts): that exact statement detects a
# ghost-posting index and a stale-terms index, as SQLITE_CORRUPT_VTAB (267), on every
# engine tested -- 3.31.1, 3.32.3 and 3.33.0, where the rank argument is ignored and
# the comparison is unconditional, and 3.34.0, 3.37.2, 3.40.1, 3.43.2 and 3.53.1,
# where rank=1 is what enables the comparison (the plain command and rank=0 skip it
# from 3.34.0 on). One statement therefore covers both generations and lowering the
# floor needs no second verifier. The core PRAGMA integrity_check is no substitute:
# it said 'ok' on a damaged index on every one of those builds. Changing the floor is
# the owner's decision and needs its own real-engine run.
MIN_SQLITE_VERSION = (3, 34, 0)


class FtsSchemaError(RuntimeError):
    """The L1 full-text schema could not be created, migrated or confirmed."""


class UnsupportedSqliteVersionError(FtsSchemaError):
    """D-2: the SQLite engine this process runs on is older than
    MIN_SQLITE_VERSION. The database was not opened, created or modified."""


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

# Every column the module's own statements use: write() inserts all of them and
# upserts on entry_id; update() and the readers name them. This is the column set
# of _SQL_TABLE, which has been identical in every shipped version of this module
# (git history of sqlite_storage.py); a test keeps the two in step. Names are lower
# case because SQLite resolves column names case-insensitively.
_REQUIRED_COLUMNS = (
    "entry_id", "layer", "content", "summary", "importance", "confidence",
    "truth_status", "trust_score", "source", "worker_id", "workflow_id",
    "derived_from", "supports", "contradicts", "supersedes", "graph_node_id",
    "tags", "metadata", "procedure_name", "created_at", "updated_at",
    "accessed_at", "access_count",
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


_CANONICAL_KE_AI = _norm(_TRIGGER_SQL["ke_ai"])
_CANONICAL_KE_AU = _norm(_TRIGGER_SQL["ke_au"])
_CANONICAL_KE_AD = _norm(_TRIGGER_SQL["ke_ad"])
# The only other trigger texts ever shipped (sqlite_storage.py history):
#   ke_ad  81d3069 onward -- the defective DELETE ... WHERE rowid=old.rowid;
#   ke_au  81d3069 .. 42818a7 -- the pre-Session-4C raw UPDATE of the shadow
#          table (Session 4C replaced it with the canonical text above).
# ke_ai and the FTS table definition have never changed.
_LEGACY_KE_AD = _norm(
    "CREATE TRIGGER ke_ad AFTER DELETE ON knowledge_entries BEGIN "
    "DELETE FROM knowledge_entries_fts WHERE rowid=old.rowid; END"
)
_LEGACY_KE_AU = _norm(
    "CREATE TRIGGER ke_au AFTER UPDATE ON knowledge_entries BEGIN "
    "UPDATE knowledge_entries_fts SET content=new.content, summary=new.summary, "
    "tags=new.tags WHERE rowid=old.rowid; END"
)
# Only these exact definitions are recognised. Anything else -- including a
# trigger that merely exists, or whose text merely contains 'delete' -- is
# refused (D-10), never certified and never overwritten.
_KNOWN_TRIGGERS = {
    "ke_ai": {_CANONICAL_KE_AI: "canonical"},
    "ke_au": {_CANONICAL_KE_AU: "canonical", _LEGACY_KE_AU: "legacy"},
    "ke_ad": {_CANONICAL_KE_AD: "canonical", _LEGACY_KE_AD: "legacy"},
}
# The two recognised tables, in exactly this spelling and of this type. SQLite
# resolves names case-insensitively, so anything else that answers to one of these
# names (Knowledge_Entries, a view, ...) is not the recognised schema.
_RECOGNISED_OBJECTS = {("table", "knowledge_entries"), ("table", "knowledge_entries_fts")}
# sqlite_master stores the DDL without "IF NOT EXISTS".
_CANONICAL_FTS = _norm(_SQL_FTS.replace(" IF NOT EXISTS", ""))


@dataclass(frozen=True)
class _SchemaState:
    """Result of classifying a database. Pure reads; see _classify()."""
    kind: str            # "fresh" | "legacy" | "current" | "refuse"
    reason: str = ""
    ke_ai: str = ""      # "absent" | "canonical"
    ke_au: str = ""      # "absent" | "canonical" | "legacy"
    ke_ad: str = ""      # "absent" | "canonical" | "legacy"


# SQLite primary result codes (sqlite3.h). An extended code carries its primary code in
# the low byte: SQLITE_BUSY_SNAPSHOT = 517 = 5 | (2 << 8).
_SQLITE_ERROR = 1
_SQLITE_BUSY = 5
_SQLITE_LOCKED = 6

# SQLite compares identifiers case-insensitively for the ASCII letters only. str.lower() folds
# more: U+212A KELVIN SIGN becomes "k", so a column spelled worKer_id with it would look present
# here while SQLite, and the module's own INSERT, cannot resolve it (a write would fail on a
# database the marker says is migrated). Column names are therefore folded the way SQLite does.
_ASCII_LOWER = {c: c + 32 for c in range(ord("A"), ord("Z") + 1)}


def _fold_identifier(name: str) -> str:
    """Lower-case the ASCII letters of an SQLite identifier and nothing else."""
    return name.translate(_ASCII_LOWER)


# The text SQLite gives when the rowid probe, SELECT rowid FROM main.knowledge_entries, finds no
# column of that name. Identical on every supported engine (3.34.0 to 3.53.1).
_MISSING_ROWID_MESSAGE = "no such column: rowid"


def _is_no_such_column(exc: sqlite3.Error) -> bool:
    """True only for the rowid probe's own failure: SQLite says the table has no column
    named rowid. When the exception carries a result code, BOTH conditions must hold: the
    code is exactly SQLITE_ERROR (1) AND the message is exactly "no such column: rowid".
    SQLITE_ERROR is SQLite's generic code, shared by "no such table", syntax errors and many
    other failures, so the code alone proves nothing: a table dropped by another connection
    between the column read and the probe also fails with code 1 ("no such table:
    main.knowledge_entries") and must propagate, not become a schema verdict. The extended
    variants of SQLITE_ERROR (257, 513, ...) are other conditions and never match. Without a
    code (Python < 3.11) the exact message alone decides. Lock, I/O, corruption and every other
    error are never this: the caller re-raises them, so an unsuccessful read is never reported
    as a schema fact."""
    code = getattr(exc, "sqlite_errorcode", None)
    if code is not None and code != _SQLITE_ERROR:
        return False
    return str(exc) == _MISSING_ROWID_MESSAGE


def _is_lock_contention(exc: sqlite3.Error) -> bool:
    """True if SQLite reports that another connection holds a lock this one needs
    (SQLITE_BUSY or SQLITE_LOCKED, any extended code). The result code decides
    whenever the exception carries one (Python >= 3.11, the project minimum), so
    neither a different message text nor a different error that merely mentions
    "locked" can change the outcome. Message text is only the fallback for an
    exception without a code."""
    code = getattr(exc, "sqlite_errorcode", None)
    if code is not None:
        return (code & 0xFF) in (_SQLITE_BUSY, _SQLITE_LOCKED)
    message = str(exc).lower()
    return "locked" in message or "busy" in message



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
            processes must use this mode. This is an owner-accepted
            convention (2026-11-27), not a mechanism: a process that forgets
            migrate=False can still migrate. A guard test fails if production
            code other than the composition root constructs the backend
            without an explicit migrate= argument. A verify-only backend also
            never changes the database's journal mode.
        busy_timeout: seconds to wait for the migration write lock. Running
            out of time raises FtsMigrationFailedError -- the process did NOT
            migrate, which is not the same as "already migrated".

        Raises UnsupportedSqliteVersionError (D-2) if the SQLite engine is older
        than MIN_SQLITE_VERSION; that check comes first, so nothing is created,
        opened or changed on such an engine, in either mode.
        """
        if sqlite3.sqlite_version_info < MIN_SQLITE_VERSION:
            raise UnsupportedSqliteVersionError(
                f"SQLite {'.'.join(map(str, sqlite3.sqlite_version_info))} is older than "
                f"the minimum supported {'.'.join(map(str, MIN_SQLITE_VERSION))} (owner "
                f"decision D-2, a support policy). {db_path} was not opened or modified.")
        self.db_path = str(Path(db_path).resolve())
        self._migrate = bool(migrate)
        self._busy_timeout = float(busy_timeout)
        self.schema_outcome = ""   # "current" | "initialised" | "migrated"
        # False until the schema step has accepted the database; see _connect().
        self._journal_managed = False
        self._warned_not_wal = False
        if self._migrate:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_sync()
        logger.info("SQLiteStorageBackend ready: %s (schema %s)",
                    self.db_path, self.schema_outcome)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=self._busy_timeout)
        # WAL is a persistent property of the database file, so it is switched
        # only once the schema step has accepted the database (_ensure_wal) and
        # only by a process that may migrate. Until then -- and always for a
        # verify-only process -- a connection leaves the journal mode alone, so
        # a refused database and a rolled-back migration keep their exact
        # pre-state. synchronous=NORMAL is only safe in WAL mode, so it is set
        # only on a connection whose own journal_mode answer confirms WAL.
        if self._journal_managed:
            mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(mode).lower() == "wal":
                conn.execute("PRAGMA synchronous=NORMAL")
            elif not self._warned_not_wal:
                self._warned_not_wal = True
                logger.warning(
                    "journal_mode is %r on a connection that should be in WAL; "
                    "synchronous stays at its default (%s)", mode, self.db_path)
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
        # Reached only if the database was accepted, migrated or current. A
        # refusal or a rolled-back migration raised above and never gets here.
        if self._migrate:
            self._ensure_wal()

    def _ensure_wal(self) -> None:
        """Switch the database to WAL and make every later connection of this
        backend keep it there.

        Retries on SQLITE_BUSY and SQLITE_LOCKED (decided by result code, not by
        message text) within the busy timeout: changing the
        journal mode needs an exclusive lock, and SQLite can report BUSY at once,
        without running the busy handler, when another process is starting at
        the same moment (seen as a pre-existing first-run failure). Each attempt
        uses a fresh connection so no read lock of ours is part of the conflict.
        Failing for good re-raises the sqlite3 error; the schema is already
        committed and the next start only repeats this step.

        The whole step stays within the busy timeout: each attempt's own busy
        wait is limited to what is left of the budget (rounded down, and zero
        once it is spent, which makes the last attempt non-blocking), and the
        sleep between attempts never runs past the deadline. It can therefore
        overrun the budget only by the cost of one non-blocking attempt, never
        by a blocking wait.

        WAL counts as enabled only if SQLite says so. If it answers with another
        mode instead of an error (a file system without shared-memory support,
        say), the backend runs on in that mode -- as it did before this change --
        but unmanaged: no later connection sets WAL or synchronous=NORMAL, which
        is only safe in WAL mode, and a warning says so."""
        deadline = time.monotonic() + self._busy_timeout
        delay = 0.01
        while True:
            try:
                with closing(self._connect()) as conn:
                    left_ms = max(0, int((deadline - time.monotonic()) * 1000))
                    conn.execute(f"PRAGMA busy_timeout = {left_ms}")
                    mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                break
            except sqlite3.OperationalError as exc:
                if not _is_lock_contention(exc) or time.monotonic() >= deadline:
                    raise
            time.sleep(min(delay, max(0.0, deadline - time.monotonic())))
            delay = min(delay * 2, 0.25)
        if str(mode).lower() == "wal":
            self._journal_managed = True
        else:
            logger.warning(
                "journal_mode is %r, WAL could not be enabled; continuing in that "
                "mode with synchronous at its default (%s)", mode, self.db_path)

    @staticmethod
    def _rows(conn: sqlite3.Connection, sql: str) -> list:
        # fetchall() on purpose: a half-read statement keeps a read snapshot
        # open, and a connection holding an older WAL snapshot cannot then
        # become the writer (it fails at once with "database is locked").
        return conn.execute(sql).fetchall()

    @classmethod
    def _content_table_problem(cls, conn: sqlite3.Connection) -> str:
        """Why the existing knowledge_entries table cannot be this module's content
        table, or "" if it can. Reads only; main schema only (TEMP and attached
        schemas are never consulted).

        The FTS index is external-content with content_rowid='rowid', and all three
        triggers address rows by new.rowid / old.rowid, so the table's row identity must
        be its real hidden rowid. Two ways it is not: a column DECLARED rowid (SQLite
        resolves the name to that column, which may be NULL or repeat), and a WITHOUT
        ROWID table (no hidden rowid at all). PRAGMA table_xinfo is used because
        table_info omits generated columns, which would hide a generated rowid; the
        ordinary columns (hidden = 0) are exactly what table_info lists, so a required
        column declared as a generated column still counts as missing (the module's
        INSERT cannot write to it)."""
        info = cls._rows(conn, "PRAGMA main.table_xinfo(knowledge_entries)")
        ordinary = [r for r in info if r["hidden"] == 0]
        present = {_fold_identifier(r["name"]) for r in ordinary}
        missing = [c for c in _REQUIRED_COLUMNS if c not in present]
        if missing:
            return (f"table knowledge_entries lacks required column(s) "
                    f"{', '.join(missing)}; nothing is migrated or altered")
        key = sorted(_fold_identifier(r["name"]) for r in ordinary if r["pk"])
        if key != ["entry_id"]:
            return (f"table knowledge_entries must have entry_id as its only primary "
                    f"key column (found: {', '.join(key) or 'none'}); nothing is "
                    f"migrated or altered")
        if any(_fold_identifier(r["name"]) == "rowid" for r in info):
            return ("table knowledge_entries declares a column named rowid, which hides "
                    "the table's real rowid; the FTS index and its triggers address rows "
                    "by that rowid, so the index would be wrong; nothing is migrated or "
                    "altered")
        try:
            conn.execute("SELECT rowid FROM main.knowledge_entries LIMIT 0").fetchall()
        except sqlite3.OperationalError as exc:
            if not _is_no_such_column(exc):
                raise
            return (f"table knowledge_entries has no rowid (a WITHOUT ROWID table?): "
                    f"{exc}; the FTS index and its triggers need it; nothing is "
                    f"migrated or altered")
        return ""

    def _classify(self, conn: sqlite3.Connection) -> _SchemaState:
        """Classify the database. Reads only."""
        version = self._rows(conn, "PRAGMA user_version")[0][0]
        # SQLite resolves object names case-insensitively but sqlite_master keeps
        # the spelling used at creation, so this lookup must be case-insensitive
        # too. With an exact-name lookup a table spelled Knowledge_Entries is not
        # seen here while CREATE TABLE IF NOT EXISTS treats it as existing, and a
        # differently spelled FTS table would skip the definition check below.
        rows = self._rows(
            conn,
            "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE type = 'trigger' "
            "OR lower(name) IN ('knowledge_entries','knowledge_entries_fts')",
        )
        for r in rows:
            if r["type"] != "trigger" and (r["type"], r["name"]) not in _RECOGNISED_OBJECTS:
                return _SchemaState(
                    "refuse",
                    f"{r['type']} {r['name']} answers to a knowledge_entries object name "
                    f"(case-insensitive) but is not that table in its recognised "
                    f"spelling; nothing is migrated, renamed or replaced")
        objs = {(r["type"], r["name"]): r["sql"] for r in rows}
        has_table = ("table", "knowledge_entries") in objs
        fts_sql = objs.get(("table", "knowledge_entries_fts"))
        has_fts = fts_sql is not None

        # Exact, whitespace-normalised definitions only. Presence, or a substring
        # such as 'delete', says nothing about what a trigger does.
        found = {}
        for name in ("ke_ai", "ke_au", "ke_ad"):
            sql = objs.get(("trigger", name))
            if sql is None:
                found[name] = "absent"
                continue
            kind = _KNOWN_TRIGGERS[name].get(_norm(sql))
            if kind is None:
                return _SchemaState("refuse", f"trigger {name} has an unrecognised definition")
            found[name] = kind
        ke_ai, ke_au, ke_ad = found["ke_ai"], found["ke_au"], found["ke_ad"]
        if has_fts and _norm(fts_sql) != _CANONICAL_FTS:
            return _SchemaState(
                "refuse", "table knowledge_entries_fts has an unrecognised definition")
        # Every other trigger that can write to the content table or to the index
        # (or its shadow tables) is refused too. One the classifier cannot see
        # could make the index drift while the marker says "migrated". Triggers
        # that touch neither are not this schema's business.
        for r in rows:
            if r["type"] != "trigger" or r["name"] in _KNOWN_TRIGGERS:
                continue
            if r["name"].lower() in _KNOWN_TRIGGERS:
                return _SchemaState(
                    "refuse",
                    f"trigger {r['name']} differs from a recognised trigger name only "
                    f"in letter case; nothing is migrated, renamed or replaced")
            if (r["tbl_name"] or "").lower() == "knowledge_entries" \
                    or "knowledge_entries_fts" in (r["sql"] or "").lower():
                return _SchemaState(
                    "refuse",
                    f"unexpected trigger {r['name']} (on {r['tbl_name']}) acts on the "
                    f"knowledge_entries full-text objects and is not part of the "
                    f"recognised schema")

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

        # The content table is the external content of the FTS index. CREATE TABLE IF
        # NOT EXISTS does not repair an existing table, so one that lacks a column the
        # module uses would be certified "migrated" while the module's own write() fails
        # on it. D-10: refuse it, touch nothing. Only columns and the key are checked
        # (extra columns are allowed); types, NOT NULL, defaults and other constraints
        # are not.
        problem = self._content_table_problem(conn)
        if problem:
            return _SchemaState("refuse", problem)

        if version == FTS_SCHEMA_VERSION:
            if has_fts and ke_ai == "canonical" and ke_au == "canonical" and ke_ad == "canonical":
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
            what = (f"could not take the write lock within {self._busy_timeout:g}s"
                    if _is_lock_contention(exc) else "could not start the migration transaction")
            raise FtsMigrationFailedError(
                f"{self.db_path}: {what} ({exc}). This process did NOT "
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
        # FTS5's rank=1 check compares the index with the external content table
        # (from 3.34.0 the plain command does not; below it the rank argument is
        # ignored and the comparison is unconditional, so this one statement covers
        # both). The engine floor (D-2, constructor) is a support policy.
        conn.execute(
            "INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rank) "
            "VALUES('integrity-check', 1)"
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
