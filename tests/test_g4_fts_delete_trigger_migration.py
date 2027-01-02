"""
G4 -- the ke_ad delete trigger, its migration, and the versioned-schema contract.

Defect: ke_ad was  DELETE FROM knowledge_entries_fts WHERE rowid=old.rowid.
On an external-content FTS5 table that runs after the content row is gone, so
FTS5 cannot read the old values and the deleted row's postings stay in the
index ("ghosts"). Any database that ever deleted an entry may carry them.

Owner decisions (2026-11-24; ledger D-4, D-9, D-10):
  D-4   PRAGMA user_version is the migration marker, written in the same
        transaction as the verified state;
  D-9   the main process migrates first; other processes construct the backend
        with migrate=False and only verify;
  D-10  unrecognised, malformed or newer state => refuse (fail closed), the
        database untouched.

Review corrections (revision 2): trigger and FTS definitions are matched exactly
(a no-op trigger, a junk trigger that merely contains 'delete', an unknown trigger
and an altered FTS table are refused, never certified or overwritten); the journal
mode is persistent state, so a refused database and a rolled-back migration must
keep it (fixtures exist in both WAL and rollback-journal mode, and snapshot()
records the journal mode and sidecar files); the FTS5 rank=1 check is used from
SQLite 3.34.0, the release that added it.

Revision 3 (second independent review): the classifier sees EVERY trigger that can
write to the content table or to the index, not just the three named ones, and
refuses an unexpected one (with marker 0 or 1, in both journal modes);
synchronous=NORMAL is set only on a connection that is confirmed to be in WAL mode,
including when SQLite answers the WAL switch with another mode instead of an error;
the WAL step stays within its time budget (tested on a fake clock that emulates
SQLite's busy handler).

Revision 4 (third independent review; owner decisions of 2026-11-27): D-2 -- the
minimum supported SQLite is 3.34.0 and the backend refuses to run below it, before
it opens or touches anything (a support policy, not a technical necessity: the one
verifier is FTS5's rank=1 check, which also runs, with the same result, on
3.31.1-3.33.0; tests named test_floor_*); object names are
looked up case-insensitively and a table, FTS table, view or trigger that answers to
one of the recognised names in another spelling or type is refused; an expired WAL
budget grants no blocking wait at all; D-9 stays a documented convention, with a
guard test that fails if production code constructs the backend outside the
composition root without an explicit migrate= argument.

Revision 5 (fourth independent review; tests and evidence, no behaviour change in
the backend): a verify-only process is shown to run two read statements and never the
FTS5 integrity-check, to work on read-only connections and under writer contention,
and to fail with an exception (never "current") when it cannot read; an exhausted
time budget or a verification that cannot complete never reads as verified or
migrated; stray objects that share a shadow-table name fail closed (or are shown to
be harmless); the classifier decides on the main schema only; the backend's verifier
reports SQLITE_CORRUPT_VTAB (267) for each damage.

Every test goes through the real constructor, not a standalone SQL probe.
Platform independence: tmp_path only, no POSIX-only calls; child processes use
sys.executable and os._exit / Popen.kill, which exist on Windows and Linux.
"""
import ast
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

import pytest

from core.memory.backends import sqlite_storage as ss
from core.memory.backends.sqlite_storage import (
    FTS_SCHEMA_VERSION,
    FtsMigrationFailedError,
    FtsMigrationRequiredError,
    FtsSchemaError,
    FtsSchemaRefusedError,
    SQLiteStorageBackend,
    UnsupportedSqliteVersionError,
    _norm,
)
from core.memory.knowledge_entry import KnowledgeEntry

REPO_ROOT = Path(__file__).resolve().parent.parent

# The only ke_ad ever shipped (81d3069 onward) and the Session-4C-era unsafe ke_au.
LEGACY_KE_AD = """CREATE TRIGGER ke_ad AFTER DELETE ON knowledge_entries BEGIN
    DELETE FROM knowledge_entries_fts WHERE rowid=old.rowid;
END"""
PRE_4C_KE_AU = """CREATE TRIGGER ke_au AFTER UPDATE ON knowledge_entries BEGIN
    UPDATE knowledge_entries_fts
    SET content=new.content, summary=new.summary, tags=new.tags
    WHERE rowid=old.rowid;
END"""


# ── fixtures and observers ─────────────────────────────────────────────────
def make_legacy_db(path, n_rows=12, deleted=(2, 5, 9), ke_ad=LEGACY_KE_AD, ke_au=None,
                   user_version=0, journal_mode="wal"):
    """A database exactly as the shipped code left it: legacy ke_ad (unless
    overridden), rows inserted and some deleted with the triggers in place.
    journal_mode="delete" gives a rollback-journal database: the journal mode is
    persistent, so a refused or failed run must not turn it into WAL."""
    assert journal_mode in ("wal", "delete")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    if journal_mode == "wal":
        con.execute("PRAGMA journal_mode=WAL")
    con.execute(ss._SQL_TABLE)
    con.execute(ss._SQL_FTS)
    for ddl in ss._SQL_INDEXES:
        con.execute(ddl)
    con.execute(ss._TRIGGER_SQL["ke_ai"])
    con.execute(ke_au or ss._TRIGGER_SQL["ke_au"])
    if ke_ad:
        con.execute(ke_ad)
    for i in range(1, n_rows + 1):
        con.execute(
            "INSERT INTO knowledge_entries(entry_id, layer, content, summary, tags, "
            "created_at, updated_at, accessed_at) VALUES (?,?,?,?,?,?,?,?)",
            (f"e{i}", "l1", f"xqzTOK{i} body text", f"sum{i}", "[]", 1.0, 1.0, 1.0))
    con.commit()
    for i in deleted:
        con.execute("DELETE FROM knowledge_entries WHERE entry_id=?", (f"e{i}",))
    con.commit()
    if user_version:
        con.execute(f"PRAGMA user_version = {int(user_version)}")
        con.commit()
    con.close()
    return str(path)


# From SQLite 3.34.0 FTS5's integrity-check compares an external-content index with
# its content table only with rank=1 (before that the plain command does it and the
# rank argument is ignored); D-2 makes 3.34.0 the supported floor, a support policy
# (evidence: sqlite_storage.MIN_SQLITE_VERSION). A literal here keeps this observer
# independent of the constant under test.
_RANK1_FROM = (3, 34, 0)


def _rank1_supported():
    return sqlite3.sqlite_version_info >= _RANK1_FROM


@pytest.fixture(autouse=True)
def _floor_gate(request):
    """D-2: on a real engine below the floor the backend refuses to construct, so
    only the floor tests (test_floor_*) are meaningful there."""
    if not _rank1_supported() and not request.node.name.startswith("test_floor_"):
        pytest.skip("D-2: the backend refuses SQLite below 3.34.0; only test_floor_* apply here")


def audit(path):
    """Index-versus-content agreement, measured independently of the code under
    test: ghost rowids, missing rowids and (where the SQLite build has it) the
    FTS5 rank=1 integrity check."""
    with closing(sqlite3.connect(str(path))) as con:
        live = {r[0] for r in con.execute("SELECT rowid FROM knowledge_entries")}
        indexed = {r[0] for r in con.execute("SELECT id FROM knowledge_entries_fts_docsize")}
        rank1 = None
        if _rank1_supported():
            try:
                con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rank) "
                            "VALUES('integrity-check', 1)")
                rank1 = True
            except sqlite3.DatabaseError:
                rank1 = False
            con.rollback()
        return {"ghost": sorted(indexed - live), "missing": sorted(live - indexed), "rank1": rank1}


def assert_clean(path):
    a = audit(path)
    assert a["ghost"] == [] and a["missing"] == [], a
    assert a["rank1"] in (True, None), a


def raw_hits(path, token):
    with closing(sqlite3.connect(str(path))) as con:
        return [r[0] for r in con.execute(
            "SELECT rowid FROM knowledge_entries_fts WHERE knowledge_entries_fts MATCH ?",
            (f'"{token}"',))]


def rowid_of(path, entry_id):
    with closing(sqlite3.connect(str(path))) as con:
        return con.execute("SELECT rowid FROM knowledge_entries WHERE entry_id=?",
                           (entry_id,)).fetchone()[0]


def file_journal_mode(path):
    """"wal" or "delete" (rollback journal), read from the database file header
    (bytes 18-19: 2 = WAL, 1 = rollback journal) without a SQLite connection, so
    observing it cannot change it."""
    with open(str(path), "rb") as fh:
        head = fh.read(20)
    if len(head) < 20:
        return "empty"
    return "wal" if (head[18], head[19]) == (2, 2) else "delete"


def sidecars(path):
    return sorted(s for s in ("-wal", "-shm", "-journal") if os.path.exists(str(path) + s))


_JOURNAL_MAGIC = bytes([0xD9, 0xD5, 0x05, 0xF9, 0x20, 0xA1, 0x63, 0xD7])


def journal_is_hot(path):
    """True if a -journal file carries a valid header, i.e. it still has to be
    rolled back. A process killed mid-transaction can leave a journal whose header
    was never synced (magic and record count zero): nothing was written to the
    database file, SQLite ignores such a journal, and the next write removes it."""
    journal = str(path) + "-journal"
    if not os.path.exists(journal):
        return False
    with open(journal, "rb") as fh:
        return fh.read(8) == _JOURNAL_MAGIC


def snapshot(path):
    """Everything a failed or refused run must leave exactly as it was: the
    FTS-related state below, plus the persistent journal mode and which sidecar
    files exist (taken after the observing connection has closed and recovered)."""
    snap = _read_state(path)
    snap["journal_mode"] = file_journal_mode(path)
    snap["sidecars"] = sidecars(path)
    return snap


def _read_state(path):
    """Schema text, marker, content rows and the FTS shadow tables."""
    with closing(sqlite3.connect(str(path))) as con:
        snap = {
            "schema": sorted((r[0], r[1], _norm(r[2])) for r in
                             con.execute("SELECT type, name, sql FROM sqlite_master")),
            "user_version": con.execute("PRAGMA user_version").fetchone()[0],
        }
        try:
            snap["content"] = sorted(map(repr, con.execute("SELECT rowid, * FROM knowledge_entries")))
        except sqlite3.OperationalError:          # a database without the content table
            snap["content"] = None
        for shadow in ("data", "idx", "docsize", "config"):
            try:
                snap[shadow] = sorted(map(repr, con.execute(
                    f"SELECT * FROM knowledge_entries_fts_{shadow}")))
            except sqlite3.OperationalError:
                snap[shadow] = None
        return snap


def ke_ad_sql(path):
    with closing(sqlite3.connect(str(path))) as con:
        row = con.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='ke_ad'").fetchone()
        return row[0] if row else None


def traced(statements):
    """A backend class that records every SQL statement its connections run."""
    class Traced(SQLiteStorageBackend):
        def _connect(self):
            conn = super()._connect()
            conn.set_trace_callback(statements.append)
            return conn
    return Traced


def _entry(entry_id, content):
    return KnowledgeEntry(entry_id=entry_id, layer="l1", content=content,
                          importance=0.5, created_at=1.0, updated_at=1.0, accessed_at=1.0)


TAMPER_CASES = ("noop_ke_ai", "ke_au_with_delete_literal", "unknown_ke_au",
                "unknown_ke_ad", "altered_fts",
                "extra_ghost_trigger", "extra_noop_trigger",
                "extra_trigger_uppercase_table", "extra_trigger_on_other_table")
_UNKNOWN = {
    "noop_ke_ai": ("ke_ai", "CREATE TRIGGER ke_ai AFTER INSERT ON knowledge_entries "
                            "BEGIN SELECT 'noop'; END"),
    "ke_au_with_delete_literal": ("ke_au", "CREATE TRIGGER ke_au AFTER UPDATE ON knowledge_entries "
                                           "BEGIN SELECT 'delete'; END"),
    "unknown_ke_au": ("ke_au", "CREATE TRIGGER ke_au AFTER UPDATE ON knowledge_entries "
                               "BEGIN SELECT 1; END"),
    "unknown_ke_ad": ("ke_ad", "CREATE TRIGGER ke_ad AFTER DELETE ON knowledge_entries "
                               "BEGIN SELECT 1; END"),
    # extra triggers: nothing recognised is replaced, a fourth trigger is ADDED
    "extra_ghost_trigger": (None, "CREATE TRIGGER g4_extra AFTER INSERT ON knowledge_entries BEGIN "
                                  "INSERT INTO knowledge_entries_fts(rowid, content, summary, tags) "
                                  "VALUES (new.rowid + 100000, 'ghosttoken', 'x', '[]'); END"),
    "extra_noop_trigger": (None, "CREATE TRIGGER g4_audit AFTER INSERT ON knowledge_entries "
                                 "BEGIN SELECT 1; END"),
    "extra_trigger_uppercase_table": (None, "CREATE TRIGGER g4_upper AFTER UPDATE ON KNOWLEDGE_ENTRIES "
                                            "BEGIN SELECT 1; END"),
    "extra_trigger_on_other_table": (None, "CREATE TRIGGER g4_other_ai AFTER INSERT ON g4_other BEGIN "
                                           "INSERT INTO knowledge_entries_fts(rowid, content, summary, tags) "
                                           "VALUES (new.id + 200000, 'ghosttoken', 'x', '[]'); END"),
}
_ALTERED_FTS = ("CREATE VIRTUAL TABLE knowledge_entries_fts USING fts5(content, summary, tags, "
                "content='knowledge_entries', content_rowid='rowid', tokenize='porter')")


_VARIANT_CASES = ("variant_table_bare", "variant_table_with_objects", "variant_table_upper",
                  "variant_fts_porter", "variant_fts_canonical_definition",
                  "variant_trigger_on_content_table", "variant_trigger_on_other_table",
                  "view_named_like_table", "view_named_like_fts")


def _variant_db(path, case, marker, journal_mode="wal"):
    """A database created with an object spelled (or typed) differently from the
    recognised one. SQLite treats the names as equal, sqlite_master keeps the
    spelling used at creation."""
    assert case in _VARIANT_CASES
    migrated = marker == FTS_SCHEMA_VERSION
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    if journal_mode == "wal":
        con.execute("PRAGMA journal_mode=WAL")
    table_sql, fts_sql = ss._SQL_TABLE, ss._SQL_FTS
    triggers = {"ke_ai": ss._TRIGGER_SQL["ke_ai"], "ke_au": ss._TRIGGER_SQL["ke_au"],
                "ke_ad": ss._TRIGGER_SQL["ke_ad"] if migrated else LEGACY_KE_AD}
    with_rows = True
    if case == "variant_table_bare":                 # only the table, in another spelling
        table_sql = table_sql.replace("knowledge_entries", "Knowledge_Entries", 1)
        fts_sql, triggers, with_rows = None, {}, False
    elif case == "variant_table_with_objects":
        table_sql = table_sql.replace("knowledge_entries", "Knowledge_Entries", 1)
    elif case == "variant_table_upper":
        table_sql = table_sql.replace("knowledge_entries", "KNOWLEDGE_ENTRIES", 1)
    elif case == "variant_fts_porter":               # a non-canonical definition under a variant name
        fts_sql = _ALTERED_FTS.replace("knowledge_entries_fts", "Knowledge_Entries_FTS", 1)
    elif case == "variant_fts_canonical_definition":
        fts_sql = fts_sql.replace("knowledge_entries_fts", "KNOWLEDGE_ENTRIES_FTS", 1)
    elif case == "variant_trigger_on_content_table":
        triggers["KE_AD"] = triggers.pop("ke_ad").replace("TRIGGER ke_ad", "TRIGGER KE_AD", 1)
    elif case == "variant_trigger_on_other_table":   # the recognised name is free, the variant is taken
        con.execute("CREATE TABLE g4_other(id INTEGER PRIMARY KEY)")
        triggers.pop("ke_ad")
        triggers["KE_AD"] = "CREATE TRIGGER KE_AD AFTER INSERT ON g4_other BEGIN SELECT 1; END"
    elif case == "view_named_like_table":
        table_sql, fts_sql, triggers, with_rows = None, None, {}, False
        con.execute("CREATE VIEW knowledge_entries AS SELECT 1 AS entry_id")
    elif case == "view_named_like_fts":
        fts_sql, triggers, with_rows = None, {}, False
        con.execute("CREATE VIEW knowledge_entries_fts AS SELECT 1 AS content")
    if table_sql:
        con.execute(table_sql)
        if case != "view_named_like_fts" and case != "variant_table_bare":
            for ddl in ss._SQL_INDEXES:
                con.execute(ddl)
    if fts_sql:
        con.execute(fts_sql)
    for sql in triggers.values():
        con.execute(sql)
    if with_rows:
        for i in range(1, 7):
            con.execute(
                "INSERT INTO knowledge_entries(entry_id, layer, content, summary, tags, "
                "created_at, updated_at, accessed_at) VALUES (?,?,?,?,?,?,?,?)",
                (f"e{i}", "l1", f"xqzTOK{i} body text", f"sum{i}", "[]", 1.0, 1.0, 1.0))
    con.commit()
    if marker:
        con.execute(f"PRAGMA user_version = {int(marker)}")
        con.commit()
    con.close()
    return str(path)


def _tampered_db(path, case, marker, journal_mode="wal"):
    """A database whose marker (0 = legacy, 1 = migrated) agrees with otherwise
    recognised triggers, after which ONE definition is replaced by something the
    code has never shipped. This is the state the marker alone cannot vouch for."""
    if case in _VARIANT_CASES:
        return _variant_db(path, case, marker, journal_mode)
    migrated = marker == FTS_SCHEMA_VERSION
    db = make_legacy_db(path, deleted=() if migrated else (2, 5, 9),
                        ke_ad=ss._TRIGGER_SQL["ke_ad"] if migrated else LEGACY_KE_AD,
                        user_version=marker, journal_mode=journal_mode)
    with closing(sqlite3.connect(db)) as con:
        if case == "altered_fts":
            triggers = dict(con.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall())
            for name in triggers:
                con.execute(f"DROP TRIGGER {name}")
            con.execute("DROP TABLE knowledge_entries_fts")
            con.execute(_ALTERED_FTS)
            for sql in triggers.values():
                con.execute(sql)
            con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts) VALUES('rebuild')")
        else:
            name, sql = _UNKNOWN[case]
            if case == "extra_trigger_on_other_table":
                con.execute("CREATE TABLE g4_other(id INTEGER PRIMARY KEY)")
            if name:
                con.execute(f"DROP TRIGGER {name}")
            con.execute(sql)
        con.commit()
    return db


# ── 1. The defect, and the fix on the product path ─────────────────────────
def test_fixture_reproduces_the_defect_before_migration(tmp_path):
    """Negative control: without migration the shipped trigger leaves ghosts,
    so the migration tests below are not vacuous."""
    db = make_legacy_db(tmp_path / "legacy.db")
    a = audit(db)
    assert a["ghost"], "fixture should contain ghost postings"
    assert raw_hits(db, "xqzTOK2"), "deleted row's term still matches in the raw index"
    if _rank1_supported():
        assert a["rank1"] is False


async def test_api_delete_and_update_keep_index_consistent_on_a_fresh_database(tmp_path):
    db = str(tmp_path / "fresh" / "unified.db")
    storage = SQLiteStorageBackend(db)
    assert storage.schema_outcome == "initialised"
    for i in range(1, 31):
        await storage.write(_entry(f"e{i}", f"xqzAPI{i} original"))
    for i in range(1, 31, 3):                       # 10 updates (UPSERT fires ke_au)
        await storage.write(_entry(f"e{i}", f"xqzAPIupd{i} changed"))
    deleted = [f"e{i}" for i in range(2, 31, 3)]    # 10 deletes
    for eid in deleted:
        assert await storage.delete(eid)
    assert_clean(db)
    for eid in deleted:                              # no ghost: deleted terms are gone
        assert raw_hits(db, f"xqzAPI{eid[1:]}") == []
        assert await storage.search_text(f"xqzAPI{eid[1:]}") == []
    for i in range(1, 31):                           # no false negatives
        if f"e{i}" in deleted:
            continue
        token = f"xqzAPIupd{i}" if (i - 1) % 3 == 0 else f"xqzAPI{i}"
        assert [h.entry_id for h in await storage.search_text(token)] == [f"e{i}"]
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION


# ── 2. Migration of an existing (legacy) database ──────────────────────────
async def test_legacy_database_is_migrated_through_the_real_constructor(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    assert audit(db)["ghost"]
    live_before = snapshot(db)["content"]

    storage = SQLiteStorageBackend(db)

    assert storage.schema_outcome == "migrated"
    assert_clean(db)                                            # 0 ghosts, 0 missing, rank=1 ok
    assert _norm(ke_ad_sql(db)) == ss._CANONICAL_KE_AD
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
    assert snapshot(db)["content"] == live_before               # data untouched
    for i in (2, 5, 9):                                         # false positives gone
        assert raw_hits(db, f"xqzTOK{i}") == []
        assert await storage.search_text(f"xqzTOK{i}") == []
    for i in (1, 3, 4, 6, 7, 8, 10, 11, 12):                    # no false negatives
        assert raw_hits(db, f"xqzTOK{i}") == [rowid_of(db, f"e{i}")]
        assert [h.entry_id for h in await storage.search_text(f"xqzTOK{i}")] == [f"e{i}"]

    # workload after migration: delete and update of legacy rows stays correct
    assert await storage.delete("e1")
    await storage.write(_entry("e3", "xqzTOK3changed body"))
    assert_clean(db)
    assert await storage.search_text("xqzTOK1") == []
    assert [h.entry_id for h in await storage.search_text("xqzTOK3changed")] == ["e3"]


def test_migration_is_idempotent_and_the_second_open_writes_nothing(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    SQLiteStorageBackend(db)
    after_first = snapshot(db)
    stmts = []
    again = traced(stmts)(db)
    assert again.schema_outcome == "current"
    assert snapshot(db) == after_first
    writes = [s for s in stmts if s.lstrip().upper().startswith(("BEGIN", "CREATE", "DROP", "INSERT"))
              or "user_version =" in s or "user_version=" in s]
    assert writes == [], writes                                 # no lock taken, no rebuild
    assert traced([])(db).schema_outcome == "current"           # and a third time


def test_pre_4c_ke_au_is_migrated_in_the_same_transaction(tmp_path):
    db = make_legacy_db(tmp_path / "old.db", ke_au=PRE_4C_KE_AU)
    SQLiteStorageBackend(db)
    with closing(sqlite3.connect(db)) as con:
        sql = con.execute("SELECT sql FROM sqlite_master WHERE name='ke_au'").fetchone()[0]
    assert "'delete'" in sql
    assert_clean(db)


def test_new_database_and_migrated_database_end_with_the_same_schema(tmp_path):
    fresh = str(tmp_path / "fresh.db")
    SQLiteStorageBackend(fresh)
    migrated = make_legacy_db(tmp_path / "legacy.db")
    SQLiteStorageBackend(migrated)
    sf, sm = snapshot(fresh)["schema"], snapshot(migrated)["schema"]
    assert sf == sm
    assert snapshot(fresh)["user_version"] == snapshot(migrated)["user_version"] == FTS_SCHEMA_VERSION


def test_stored_trigger_text_round_trips_to_the_canonical_constants(tmp_path):
    db = str(tmp_path / "rt.db")
    SQLiteStorageBackend(db)
    with closing(sqlite3.connect(db)) as con:
        stored = {r[0]: r[1] for r in con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='trigger'")}
    for name, text in ss._TRIGGER_SQL.items():
        assert _norm(stored[name]) == _norm(text), name


# ── 3. State dispositions (decision packet 4.5, with D-4 / D-10) ───────────
def _swap_ke_ad_to_canonical(db):
    with closing(sqlite3.connect(db)) as con:
        con.execute("DROP TRIGGER ke_ad")
        con.execute(ss._TRIGGER_SQL["ke_ad"])
        con.commit()


def test_s3a_canonical_trigger_without_marker_index_clean_is_completed(tmp_path):
    db = make_legacy_db(tmp_path / "a.db", deleted=())
    _swap_ke_ad_to_canonical(db)
    assert snapshot(db)["user_version"] == 0
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
    assert_clean(db)


def test_s3b_stranded_state_new_trigger_old_index_is_repaired(tmp_path):
    """The trigger was swapped but the index never rebuilt (what a non-atomic
    migration leaves after a crash). A check keyed on the trigger text would
    call this migrated; the absent marker forces the rebuild."""
    db = make_legacy_db(tmp_path / "b.db")
    _swap_ke_ad_to_canonical(db)
    assert audit(db)["ghost"]
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert_clean(db)


def test_s4a_missing_ke_ad_is_recreated_and_index_rebuilt(tmp_path):
    db = make_legacy_db(tmp_path / "c.db", ke_ad=None)
    assert audit(db)["ghost"]
    SQLiteStorageBackend(db)
    assert _norm(ke_ad_sql(db)) == ss._CANONICAL_KE_AD
    assert_clean(db)


def _assert_refused_and_untouched(db, match):
    before = snapshot(db)
    for _ in range(2):                                          # refusal repeats on every start
        with pytest.raises(FtsSchemaRefusedError, match=match):
            SQLiteStorageBackend(db)
        assert snapshot(db) == before       # incl. journal mode and sidecar files
    with pytest.raises(FtsSchemaRefusedError, match=match):     # a verify-only process refuses too
        SQLiteStorageBackend(db, migrate=False)
    assert snapshot(db) == before


def test_s4b_unrecognised_ke_ad_is_refused(tmp_path):
    odd = LEGACY_KE_AD.replace("rowid=old.rowid", "rowid = old.rowid AND 1=1")
    db = make_legacy_db(tmp_path / "d.db", ke_ad=odd)
    _assert_refused_and_untouched(db, "ke_ad")


def test_s4c_malformed_marker_is_refused(tmp_path):
    db = make_legacy_db(tmp_path / "e.db", user_version=-5)
    _assert_refused_and_untouched(db, "not a valid schema marker")


@pytest.mark.parametrize("version", [FTS_SCHEMA_VERSION + 1, 7])
def test_s4d_newer_marker_is_refused(tmp_path, version):
    db = make_legacy_db(tmp_path / "f.db", user_version=version)
    _assert_refused_and_untouched(db, "newer")


def test_marker_present_but_ke_ad_still_legacy_is_refused(tmp_path):
    db = make_legacy_db(tmp_path / "g.db", user_version=FTS_SCHEMA_VERSION)
    _assert_refused_and_untouched(db, "do not match the migrated schema")


def test_marker_present_but_trigger_missing_is_refused(tmp_path):
    db = make_legacy_db(tmp_path / "h.db", ke_ad=None, user_version=FTS_SCHEMA_VERSION)
    _assert_refused_and_untouched(db, "do not match the migrated schema")


def test_fts_objects_without_content_table_are_refused(tmp_path):
    db = str(tmp_path / "i.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute(ss._SQL_FTS)
        con.commit()
    _assert_refused_and_untouched(db, "without the knowledge_entries table")


def test_s5_drift_after_the_marker_is_invisible_to_the_marker_but_detected_by_verification(tmp_path):
    """Documented consequence of D-4 (marker, not per-start verification): the
    marker cannot see drift that happens after it was written. The explicit
    verification inside the migration does see it, and a rebuild repairs it."""
    db = make_legacy_db(tmp_path / "j.db")
    SQLiteStorageBackend(db)
    with closing(sqlite3.connect(db)) as con:                   # inject drift: one ghost posting
        con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rowid, content, summary, tags) "
                    "VALUES('delete', 2, 'xqzTOK2 body text', 'sum2', '[]')")  # no-op delete of absent row
        con.execute("INSERT INTO knowledge_entries_fts(rowid, content, summary, tags) "
                    "VALUES (999, 'ghost', '', '')")
        con.commit()
    assert audit(db)["ghost"] == [999]
    assert SQLiteStorageBackend(db).schema_outcome == "current"   # marker says fine; nothing repaired
    assert audit(db)["ghost"] == [999]
    probe = SQLiteStorageBackend.__new__(SQLiteStorageBackend)
    with closing(sqlite3.connect(db)) as con:
        with pytest.raises((FtsMigrationFailedError, sqlite3.DatabaseError)):
            probe._verify_index(con)                              # verification sees it
        con.rollback()
        con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts) VALUES('rebuild')")
        con.commit()
    assert_clean(db)


# ── 4. Atomicity and fault injection (F0-F4) ────────────────────────────────
def _inject(monkeypatch, point):
    """F0 before any change; F1 after the trigger swap; F2 after the rebuild;
    F3 after the marker is written but before COMMIT; F4 after COMMIT."""
    def raising_after(name):
        original = getattr(SQLiteStorageBackend, name)

        def wrapper(self, *a, **k):
            original(self, *a, **k)
            raise RuntimeError(f"injected after {name}")
        monkeypatch.setattr(SQLiteStorageBackend, name, wrapper)

    if point == "F0":
        def boom(self, *a, **k):
            raise RuntimeError("injected before any change")
        monkeypatch.setattr(SQLiteStorageBackend, "_apply_schema", boom)
    elif point == "F1":
        raising_after("_apply_schema")
    elif point == "F2":
        raising_after("_rebuild_index")
    elif point == "F3":
        raising_after("_record_version")
    elif point == "F4":
        def boom(self, *a, **k):
            raise RuntimeError("injected after commit")
        monkeypatch.setattr(SQLiteStorageBackend, "_on_schema_ready", boom)


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("point", ["F0", "F1", "F2", "F3"])
def test_failure_before_commit_leaves_the_exact_pre_state_and_a_retry_converges(
        tmp_path, monkeypatch, point, journal_mode):
    db = make_legacy_db(tmp_path / "legacy.db", journal_mode=journal_mode)
    pre = snapshot(db)
    assert pre["journal_mode"] == journal_mode
    with monkeypatch.context() as m:
        _inject(m, point)
        with pytest.raises(FtsMigrationFailedError, match="rolled back"):
            SQLiteStorageBackend(db)
    # trigger text, rows, shadow tables, marker, journal mode, sidecar files
    assert snapshot(db) == pre
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"  # retry converges
    assert file_journal_mode(db) == "wal"       # the accepted main process now enables WAL
    assert_clean(db)
    assert SQLiteStorageBackend(db).schema_outcome == "current"   # a further run is a no-op


def test_failure_after_commit_leaves_the_post_state_and_issues_no_rollback(tmp_path, monkeypatch):
    db = make_legacy_db(tmp_path / "legacy.db")
    stmts = []
    with monkeypatch.context() as m:
        _inject(m, "F4")
        with pytest.raises(RuntimeError, match="after commit"):
            traced(stmts)(db)
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
    assert_clean(db)
    upper = [s.strip().upper() for s in stmts]
    assert "COMMIT" in upper and not any(s.startswith("ROLLBACK") for s in upper[upper.index("COMMIT"):])
    assert SQLiteStorageBackend(db).schema_outcome == "current"


_HARD_EXIT_CHILD = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from core.memory.backends.sqlite_storage import SQLiteStorageBackend as B
point, db = sys.argv[2], sys.argv[3]
def die_after(name):
    orig = getattr(B, name)
    def w(self, *a, **k):
        orig(self, *a, **k)
        os._exit(9)
    setattr(B, name, w)
if point == "F0":
    B._apply_schema = lambda self, *a, **k: os._exit(9)
elif point == "F1": die_after("_apply_schema")
elif point == "F2": die_after("_rebuild_index")
elif point == "F3": die_after("_record_version")
elif point == "F4": B._on_schema_ready = lambda self, *a, **k: os._exit(9)
B(db)
os._exit(0)
"""


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("point", ["F0", "F1", "F2", "F3", "F4"])
def test_hard_process_exit_at_each_point_leaves_a_complete_pre_or_post_state(tmp_path, point, journal_mode):
    db = make_legacy_db(tmp_path / "legacy.db", journal_mode=journal_mode)
    pre = snapshot(db)
    proc = subprocess.run([sys.executable, "-c", _HARD_EXIT_CHILD, str(REPO_ROOT), point, db],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 9, (proc.returncode, proc.stderr[-500:])
    if point == "F4":
        assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
        assert_clean(db)
        assert file_journal_mode(db) == journal_mode      # died before the WAL step
    else:
        post = snapshot(db)                                # observing also recovers a hot journal
        # A killed rollback-journal writer can leave an unsynced, non-hot -journal
        # file behind (measured: magic and record count zero). It is not state:
        # everything else, journal mode included, must equal the pre-state.
        assert post.pop("sidecars") in ([], ["-journal"])
        assert pre.pop("sidecars") == []
        assert not journal_is_hot(db)
        assert post == pre
    assert SQLiteStorageBackend(db).schema_outcome in ("migrated", "current")
    assert_clean(db)
    assert SQLiteStorageBackend(db).schema_outcome == "current"


# ── 5. Transaction mechanics ───────────────────────────────────────────────
class _NoExecutescript:
    """Delegates to a real connection but fails if executescript() is used:
    it would COMMIT the pending migration transaction first."""
    def __init__(self, conn):
        object.__setattr__(self, "_c", conn)

    def executescript(self, *a, **k):
        raise AssertionError("executescript() used on a migration connection")

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


def test_schema_creation_and_migration_never_use_executescript(tmp_path):
    class Guarded(SQLiteStorageBackend):
        def _connect(self):
            return _NoExecutescript(super()._connect())
    assert Guarded(str(tmp_path / "fresh.db")).schema_outcome == "initialised"
    assert Guarded(make_legacy_db(tmp_path / "legacy.db")).schema_outcome == "migrated"
    assert Guarded(make_legacy_db(tmp_path / "old.db", ke_au=PRE_4C_KE_AU)).schema_outcome == "migrated"


class _SkipFts5Check:
    """A connection that quietly ignores FTS5's own integrity-check command, so the
    verifier's independent rowid comparison is the only thing left to look at."""
    def __init__(self, conn):
        self._c = conn

    def execute(self, sql, *args):
        if "'integrity-check'" in sql:
            return self._c.execute("SELECT 1")
        return self._c.execute(sql, *args)


def test_verifier_compares_rowids_independently_of_the_fts5_check(tmp_path):
    ghosted = make_legacy_db(tmp_path / "ghosted.db")
    probe = SQLiteStorageBackend.__new__(SQLiteStorageBackend)
    with closing(sqlite3.connect(ghosted)) as con:
        with pytest.raises(sqlite3.DatabaseError):                     # FTS5's own check rejects it
            probe._verify_index(con)
    with closing(sqlite3.connect(ghosted)) as con:
        with pytest.raises(FtsMigrationFailedError, match="ghost rowids"):   # and so does the comparison
            probe._verify_index(_SkipFts5Check(con))


# ── 6. D-9: processes that must not migrate ────────────────────────────────
def test_verify_only_process_accepts_a_migrated_database_and_writes_nothing(tmp_path):
    db = str(tmp_path / "unified.db")
    SQLiteStorageBackend(db)
    before = snapshot(db)
    stmts = []

    class Verify(traced(stmts)):
        pass
    v = Verify(db, migrate=False)
    assert v.schema_outcome == "current"
    assert snapshot(db) == before
    assert not [s for s in stmts if s.lstrip().upper().startswith(("BEGIN", "CREATE", "DROP", "INSERT"))
                or "user_version =" in s]


def test_verify_only_process_refuses_an_unmigrated_database_and_does_not_migrate(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    before = snapshot(db)
    with pytest.raises(FtsMigrationRequiredError, match="main process"):
        SQLiteStorageBackend(db, migrate=False)
    assert snapshot(db) == before


def test_verify_only_process_does_not_create_a_missing_database(tmp_path):
    target = tmp_path / "not_yet" / "unified.db"
    with pytest.raises(FtsMigrationRequiredError, match="does not exist"):
        SQLiteStorageBackend(str(target), migrate=False)
    assert not target.exists() and not target.parent.exists()


def test_verify_only_process_refuses_newer_and_malformed_state(tmp_path):
    for n, version in enumerate((FTS_SCHEMA_VERSION + 1, -1)):
        db = make_legacy_db(tmp_path / f"v{n}.db", user_version=version)
        with pytest.raises(FtsSchemaRefusedError):
            SQLiteStorageBackend(db, migrate=False)


# ── 7. Concurrency and locking (D-9; packet 5.5) ───────────────────────────
_RACE_CHILD = r"""
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
from core.memory.backends.sqlite_storage import SQLiteStorageBackend as B
db, ready, go = sys.argv[2], sys.argv[3], sys.argv[4]
open(ready, "w").close()
t0 = time.time()
while not os.path.exists(go):
    if time.time() - t0 > 90:
        sys.exit(3)
    time.sleep(0.002)
try:
    print(json.dumps({"outcome": B(db).schema_outcome}))
except Exception as exc:
    import traceback
    origin = traceback.extract_tb(exc.__traceback__)[-1].name
    print(json.dumps({"error": type(exc).__name__, "msg": str(exc), "origin": origin}))
"""


@pytest.mark.parametrize("n_procs", [2, 4])
def test_concurrent_starts_exactly_one_process_migrates(tmp_path, n_procs):
    db = make_legacy_db(tmp_path / "legacy.db", n_rows=3000, deleted=tuple(range(2, 3000, 7)))
    go = tmp_path / "go"
    ready = [tmp_path / f"ready{i}" for i in range(n_procs)]
    procs = [subprocess.Popen([sys.executable, "-c", _RACE_CHILD, str(REPO_ROOT), db, str(r), str(go)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for r in ready]
    try:
        deadline = time.time() + 90
        while not all(r.exists() for r in ready):
            assert time.time() < deadline, "children did not start"
            time.sleep(0.01)
        go.write_text("go")
        results = []
        for p in procs:
            out, err = p.communicate(timeout=120)
            assert p.returncode == 0, err[-500:]
            results.append(json.loads(out.strip().splitlines()[-1]))
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
    assert all("outcome" in r for r in results), results
    outcomes = sorted(r["outcome"] for r in results)
    assert outcomes.count("migrated") == 1 and outcomes.count("current") == n_procs - 1, outcomes
    assert_clean(db)


def test_lock_not_obtained_fails_explicitly_and_is_not_read_as_already_migrated(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    before = snapshot(db)
    holder = sqlite3.connect(db)
    holder.execute("BEGIN IMMEDIATE")
    try:
        t0 = time.time()
        with pytest.raises(FtsMigrationFailedError, match="did NOT migrate"):
            SQLiteStorageBackend(db, busy_timeout=0.3)
        assert time.time() - t0 < 10
    finally:
        holder.rollback()
        holder.close()
    assert snapshot(db) == before
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"   # a later retry succeeds


_HOLD_CHILD = r"""
import sqlite3, sys, time
con = sqlite3.connect(sys.argv[1], timeout=20)
con.execute("BEGIN IMMEDIATE")
print("locked", flush=True)
time.sleep(300)
"""


def test_killed_lock_holder_lets_a_waiting_process_migrate(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    holder = subprocess.Popen([sys.executable, "-c", _HOLD_CHILD, db],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "locked"
        result = {}

        def contender():
            try:
                result["outcome"] = SQLiteStorageBackend(db).schema_outcome
            except Exception as exc:  # pragma: no cover - only on regression
                result["error"] = repr(exc)
        t = threading.Thread(target=contender)
        t.start()
        time.sleep(0.5)
        assert t.is_alive(), "contender should be waiting for the lock"
        holder.kill()
        t.join(timeout=60)
        assert not t.is_alive()
    finally:
        if holder.poll() is None:
            holder.kill()
        holder.wait()
    assert result == {"outcome": "migrated"}, result
    assert_clean(db)


def test_reader_on_an_older_snapshot_does_not_block_the_migration(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    reader = sqlite3.connect(db)
    reader.execute("BEGIN")
    reader.execute("SELECT count(*) FROM knowledge_entries").fetchall()   # snapshot taken
    try:
        assert SQLiteStorageBackend(db, busy_timeout=5).schema_outcome == "migrated"
        old = reader.execute("SELECT sql FROM sqlite_master WHERE name='ke_ad'").fetchone()[0]
        assert _norm(old) == ss._LEGACY_KE_AD                   # the reader still sees the pre-state
    finally:
        reader.rollback()
    new = reader.execute("SELECT sql FROM sqlite_master WHERE name='ke_ad'").fetchone()[0]
    reader.close()
    assert _norm(new) == ss._CANONICAL_KE_AD
    assert_clean(db)


def test_concurrent_first_run_on_a_new_database_never_initialises_twice(tmp_path):
    """The same race on a database that does not exist yet.

    This is OUTSIDE the D-9 protocol (the main process creates the database
    first). Before revision 2, ``PRAGMA journal_mode=WAL`` -- the first statement
    of _connect() -- could raise "database is locked" without waiting for the
    busy timeout on a brand-new file (2 of 75 simultaneous first starts). The
    switch now happens after the schema step, in _ensure_wal(), which retries on
    that error, so no start may fail: exactly one process initialises, the
    others find it current, and the database ends clean and in WAL mode."""
    db = str(tmp_path / "new" / "unified.db")
    go = tmp_path / "go"
    ready = [tmp_path / f"ready{i}" for i in range(3)]
    procs = [subprocess.Popen([sys.executable, "-c", _RACE_CHILD, str(REPO_ROOT), db, str(r), str(go)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for r in ready]
    try:
        deadline = time.time() + 90
        while not all(r.exists() for r in ready):
            assert time.time() < deadline, "children did not start"
            time.sleep(0.01)
        go.write_text("go")
        results = []
        for p in procs:
            out, err = p.communicate(timeout=120)
            assert p.returncode == 0, err[-500:]
            results.append(json.loads(out.strip().splitlines()[-1]))
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
    assert all("outcome" in r for r in results), results           # no start may fail
    outcomes = sorted(r["outcome"] for r in results)
    assert outcomes.count("initialised") == 1 and outcomes.count("current") == len(results) - 1, outcomes
    assert SQLiteStorageBackend(db).schema_outcome == "current"
    assert file_journal_mode(db) == "wal"
    assert_clean(db)


@pytest.mark.parametrize("state, version, tamper, journal_mode", [
    ("newer", FTS_SCHEMA_VERSION + 6, None, "wal"),
    ("malformed", -3, None, "wal"),
    ("malformed-rollback-journal", -3, None, "delete"),
    ("unknown-ke_ad", 0, "unknown_ke_ad", "wal"),
    ("noop-ke_ai-with-marker", FTS_SCHEMA_VERSION, "noop_ke_ai", "wal"),
    ("altered-fts-with-marker", FTS_SCHEMA_VERSION, "altered_fts", "delete"),
    ("extra-trigger-with-marker", FTS_SCHEMA_VERSION, "extra_ghost_trigger", "wal"),
    ("extra-trigger-other-table-rollback-journal", 0, "extra_trigger_on_other_table", "delete"),
    ("case-variant-fts-definition-bypass", 0, "variant_fts_porter", "wal"),
    ("case-variant-table-rollback-journal", FTS_SCHEMA_VERSION, "variant_table_with_objects", "delete"),
])
def test_composition_root_fails_closed_on_a_refused_state(tmp_path, state, version, tamper, journal_mode):
    """core.memory.assembly builds the shared UnifiedMemory at import time, i.e.
    at the composition root. A refused database must stop that import with the
    explicit error and leave the database exactly as it was -- nothing on the
    way catches it and carries on with a degraded memory."""
    state_dir = tmp_path / ".data"
    path = state_dir / "memory" / "unified.db"
    if tamper:
        db = _tampered_db(path, tamper, version, journal_mode)
    else:
        db = make_legacy_db(path, user_version=version, journal_mode=journal_mode)
    before = snapshot(db)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import core.memory.assembly")
    env = {**os.environ, "OCBRAIN_STATE_DIR": str(state_dir)}
    proc = subprocess.run([sys.executable, "-I", "-c", code, str(REPO_ROOT)], cwd=str(tmp_path),
                          env=env, capture_output=True, text=True, timeout=180)
    assert proc.returncode != 0, "startup must not succeed on a refused database"
    assert "FtsSchemaRefusedError" in proc.stderr, proc.stderr[-800:]
    assert snapshot(db) == before


# ── 8. Review corrections: exact definitions ───────────────────────────────
@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("marker", [0, FTS_SCHEMA_VERSION])
@pytest.mark.parametrize("case", TAMPER_CASES)
def test_unrecognised_definitions_are_refused_never_certified_or_overwritten(
        tmp_path, case, marker, journal_mode):
    """With the marker at 0 or at 1, a trigger or FTS table the code has never
    shipped is refused (D-10) and the database is left as it was -- not accepted
    because the trigger exists or contains 'delete', and not dropped and replaced."""
    db = _tampered_db(tmp_path / "t.db", case, marker, journal_mode)
    match = "unexpected trigger" if case.startswith("extra_") else "unrecognised definition"
    _assert_refused_and_untouched(db, match)


def test_control_the_refused_definitions_really_leave_the_index_wrong(tmp_path):
    """Negative control: these are not cosmetic variants. Each one lets the
    index drift from the content table, which is why 'current' must not be
    declared for them."""
    db = _tampered_db(tmp_path / "ai.db", "noop_ke_ai", FTS_SCHEMA_VERSION)
    with closing(sqlite3.connect(db)) as con:
        con.execute("INSERT INTO knowledge_entries(entry_id, layer, content, summary, tags, "
                    "created_at, updated_at, accessed_at) VALUES ('n1','l1','xqzNEWROW body','s','[]',1,1,1)")
        con.commit()
    assert raw_hits(db, "xqzNEWROW") == []              # new row stored but never indexed

    for case in ("ke_au_with_delete_literal", "unknown_ke_au"):
        db = _tampered_db(tmp_path / f"{case}.db", case, FTS_SCHEMA_VERSION)
        with closing(sqlite3.connect(db)) as con:
            con.execute("UPDATE knowledge_entries SET content='xqzCHANGED body' WHERE entry_id='e1'")
            con.commit()
        assert raw_hits(db, "xqzTOK1") != []            # the old text is still indexed
        assert raw_hits(db, "xqzCHANGED") == []         # the new text is not

    # an ADDED trigger that nothing in the three recognised definitions accounts for
    for case in ("extra_ghost_trigger", "extra_trigger_on_other_table"):
        db = _tampered_db(tmp_path / f"{case}.db", case, FTS_SCHEMA_VERSION)
        with closing(sqlite3.connect(db)) as con:
            if case == "extra_ghost_trigger":
                con.execute("INSERT INTO knowledge_entries(entry_id, layer, content, summary, tags, "
                            "created_at, updated_at, accessed_at) VALUES ('n2','l1','xqzGHOST body','s','[]',1,1,1)")
            else:
                con.execute("INSERT INTO g4_other DEFAULT VALUES")
            con.commit()
        found = audit(db)
        assert found["ghost"], (case, found)            # a rowid in the index with no content row
        if _rank1_supported():
            assert found["rank1"] is False, (case, found)


def test_recognised_definitions_are_matched_by_content_not_by_formatting(tmp_path):
    one_line = lambda sql: " ".join(sql.split())        # noqa: E731
    current = make_legacy_db(tmp_path / "c.db", deleted=(), user_version=FTS_SCHEMA_VERSION,
                             ke_ad=one_line(ss._TRIGGER_SQL["ke_ad"]),
                             ke_au=one_line(ss._TRIGGER_SQL["ke_au"]))
    assert SQLiteStorageBackend(current).schema_outcome == "current"
    legacy = make_legacy_db(tmp_path / "l.db", ke_ad=one_line(LEGACY_KE_AD), ke_au=one_line(PRE_4C_KE_AU))
    assert SQLiteStorageBackend(legacy).schema_outcome == "migrated"
    assert_clean(legacy)


# ── 9. Review corrections: the journal mode is persistent state ────────────
def test_refused_rollback_journal_database_is_not_switched_to_wal(tmp_path):
    db = make_legacy_db(tmp_path / "d.db", user_version=-5, journal_mode="delete")
    assert (file_journal_mode(db), sidecars(db)) == ("delete", [])
    with pytest.raises(FtsSchemaRefusedError):
        SQLiteStorageBackend(db)
    assert (file_journal_mode(db), sidecars(db)) == ("delete", [])


def test_failure_after_commit_on_a_rollback_journal_database_converges_on_retry(tmp_path, monkeypatch):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    with monkeypatch.context() as m:
        _inject(m, "F4")
        with pytest.raises(RuntimeError, match="after commit"):
            SQLiteStorageBackend(db)
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
    assert file_journal_mode(db) == "delete"            # died before the WAL step; nothing half-switched
    assert_clean(db)
    assert SQLiteStorageBackend(db).schema_outcome == "current"
    assert file_journal_mode(db) == "wal"


def test_a_migrating_process_enables_wal_only_for_an_accepted_database(tmp_path):
    fresh = str(tmp_path / "fresh.db")
    assert SQLiteStorageBackend(fresh).schema_outcome == "initialised"
    assert file_journal_mode(fresh) == "wal"

    db = make_legacy_db(tmp_path / "legacy.db", journal_mode="delete")
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert file_journal_mode(db) == "wal"

    with closing(sqlite3.connect(db)) as con:           # accepted-and-current, but not WAL
        assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
    assert file_journal_mode(db) == "delete"
    assert SQLiteStorageBackend(db).schema_outcome == "current"
    assert file_journal_mode(db) == "wal"


async def test_verify_only_process_never_changes_the_journal_mode(tmp_path):
    db = str(tmp_path / "unified.db")
    SQLiteStorageBackend(db)
    with closing(sqlite3.connect(db)) as con:
        con.execute("PRAGMA journal_mode=DELETE")
    before = snapshot(db)
    assert before["journal_mode"] == "delete"

    verify_only = SQLiteStorageBackend(db, migrate=False)
    assert verify_only.schema_outcome == "current"
    assert snapshot(db) == before
    await verify_only.write(_entry("v1", "xqzVERIFYONLY body"))       # ordinary use afterwards
    assert [h.entry_id for h in await verify_only.search_text("xqzVERIFYONLY")] == ["v1"]
    assert file_journal_mode(db) == "delete"


async def test_a_migrating_backend_keeps_re_asserting_wal_on_its_later_connections(tmp_path):
    """Unchanged pre-existing behaviour: connections of the main process keep
    PRAGMA journal_mode=WAL once the database was accepted."""
    db = str(tmp_path / "unified.db")
    backend = SQLiteStorageBackend(db)
    with closing(sqlite3.connect(db)) as con:
        con.execute("PRAGMA journal_mode=DELETE")
    assert file_journal_mode(db) == "delete"
    await backend.search_text("anything")
    assert file_journal_mode(db) == "wal"


class _LockedWalSwitch:
    """Proxy for a connection on which PRAGMA journal_mode=WAL fails with
    "database is locked" for the first `failures` attempts (SQLite reports BUSY
    at once, without running the busy handler, when another process is
    starting at the same moment)."""
    def __init__(self, conn, calls, failures):
        object.__setattr__(self, "_c", conn)
        object.__setattr__(self, "_calls", calls)
        object.__setattr__(self, "_failures", failures)

    def execute(self, sql, *args):
        if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL":
            self._calls["n"] += 1
            if self._calls["n"] <= self._failures:
                raise sqlite3.OperationalError("database is locked")
        return self._c.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


def _backend_with_locked_wal_switch(failures):
    calls = {"n": 0}

    class Locked(SQLiteStorageBackend):
        def _connect(self):
            return _LockedWalSwitch(super()._connect(), calls, failures)
    return Locked, calls


def test_wal_switch_retries_a_transient_lock_error(tmp_path):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    backend_cls, calls = _backend_with_locked_wal_switch(failures=3)
    assert backend_cls(db).schema_outcome == "migrated"
    assert calls["n"] >= 4
    assert file_journal_mode(db) == "wal"
    assert_clean(db)


def test_wal_switch_that_stays_locked_fails_explicitly_within_the_budget_and_converges_later(tmp_path):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    # 40 failures: far more attempts than the 0.4 s budget allows (a bounded retry
    # gives up after about seven), yet finite, so an UNbounded retry would fail this
    # test by succeeding after ~10 s instead of hanging the suite.
    backend_cls, _ = _backend_with_locked_wal_switch(failures=40)
    started = time.monotonic()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        backend_cls(db, busy_timeout=0.4)
    assert time.monotonic() - started < 3, "the retry must stay inside the busy-timeout budget"
    # the schema step had already committed; only the journal mode is left to do
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
    assert file_journal_mode(db) == "delete"
    assert_clean(db)
    assert SQLiteStorageBackend(db).schema_outcome == "current"
    assert file_journal_mode(db) == "wal"


def test_synchronous_normal_is_only_set_together_with_wal(tmp_path):
    """synchronous=NORMAL is safe in WAL mode only. The schema step runs on a
    rollback-journal database before WAL is enabled, and a verify-only process
    never enables it, so those connections keep SQLite's default (FULL = 2)."""
    seen = []

    class Spy(SQLiteStorageBackend):
        def _connect(self):
            conn = super()._connect()
            seen.append((self._journal_managed, conn.execute("PRAGMA synchronous").fetchone()[0]))
            return conn

    db = make_legacy_db(tmp_path / "legacy.db", journal_mode="delete")
    backend = Spy(db)
    assert seen and all(sync == 2 for managed, sync in seen if not managed), seen
    with closing(backend._connect()) as conn:               # main process, after WAL
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1
    verify_only = SQLiteStorageBackend(db, migrate=False)
    with closing(verify_only._connect()) as conn:           # verify-only process
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2


# ── 10. D-2: the minimum supported SQLite is the release that added rank=1 ─────
def test_floor_is_the_release_that_introduced_rank1():
    assert ss.MIN_SQLITE_VERSION == _RANK1_FROM == (3, 34, 0)
    assert issubclass(UnsupportedSqliteVersionError, FtsSchemaError)


@pytest.mark.parametrize("version", [(3, 33, 0), (3, 8, 2)])
@pytest.mark.parametrize("migrate", [True, False], ids=["migrating", "verify-only"])
@pytest.mark.parametrize("scenario", ["no-database-yet", "legacy-wal", "legacy-rollback-journal", "migrated"])
def test_floor_older_engines_are_refused_before_anything_is_touched(
        tmp_path, monkeypatch, version, migrate, scenario):
    path = tmp_path / "sub" / "unified.db"
    before = None
    if scenario == "migrated":
        if not _rank1_supported():
            pytest.skip("needs an engine at or above the floor to build the migrated fixture")
        db = make_legacy_db(path, journal_mode="wal")
        SQLiteStorageBackend(db)
        before = snapshot(db)
    elif scenario != "no-database-yet":
        db = make_legacy_db(path, journal_mode="wal" if scenario == "legacy-wal" else "delete")
        before = snapshot(db)
    monkeypatch.setattr(ss.sqlite3, "sqlite_version_info", version)
    opened = []
    real_connect = sqlite3.connect
    monkeypatch.setattr(ss.sqlite3, "connect", lambda *a, **k: opened.append(a) or real_connect(*a, **k))
    with pytest.raises(UnsupportedSqliteVersionError, match=r"3\.34\.0") as exc:
        SQLiteStorageBackend(str(path), migrate=migrate)
    assert ".".join(map(str, version)) in str(exc.value)
    assert opened == [], "the refusal must come before the database is opened"
    monkeypatch.undo()
    if before is None:
        assert not (tmp_path / "sub").exists(), "nothing may be created on an unsupported engine"
    else:
        assert snapshot(path) == before


@pytest.mark.skipif(not _rank1_supported(), reason="needs a real engine at or above the floor")
@pytest.mark.parametrize("version", [(3, 34, 0), (3, 34, 1), (3, 43, 2), (3, 44, 0), (3, 53, 1)])
def test_floor_accepts_the_minimum_and_later(tmp_path, monkeypatch, version):
    monkeypatch.setattr(ss.sqlite3, "sqlite_version_info", version)
    stmts = []
    db = make_legacy_db(tmp_path / "legacy.db")
    assert traced(stmts)(db).schema_outcome == "migrated"
    # the one verifier: FTS5's own command, with rank=1; never a substitute for it
    fts5_check = [s for s in stmts if "'integrity-check'" in s]
    assert len(fts5_check) == 1 and "rank" in fts5_check[0], fts5_check
    assert not [s for s in stmts if s.strip().upper().startswith(
        ("PRAGMA INTEGRITY_CHECK", "PRAGMA QUICK_CHECK"))], stmts
    assert_clean(db)


@pytest.mark.skipif(_rank1_supported(), reason="needs a real SQLite engine below the D-2 floor")
def test_floor_a_real_engine_below_the_floor_is_refused(tmp_path):
    db = make_legacy_db(tmp_path / "legacy.db")
    before = snapshot(db)
    for migrate in (True, False):
        with pytest.raises(UnsupportedSqliteVersionError):
            SQLiteStorageBackend(db, migrate=migrate)
    assert snapshot(db) == before


def test_floor_composition_root_refuses_an_old_engine(tmp_path):
    if not _rank1_supported():
        pytest.skip("needs an engine at or above the floor to build the fixture")
    state_dir = tmp_path / ".data"
    path = state_dir / "memory" / "unified.db"
    db = make_legacy_db(path)
    before = snapshot(db)
    code = ("import sqlite3, sys; sqlite3.sqlite_version_info = (3, 33, 0); "
            "sys.path.insert(0, sys.argv[1]); import core.memory.assembly")
    env = {**os.environ, "OCBRAIN_STATE_DIR": str(state_dir)}
    proc = subprocess.run([sys.executable, "-I", "-c", code, str(REPO_ROOT)], cwd=str(tmp_path),
                          env=env, capture_output=True, text=True, timeout=180)
    assert proc.returncode != 0, "startup must not succeed on an unsupported engine"
    assert "UnsupportedSqliteVersionError" in proc.stderr, proc.stderr[-800:]
    assert snapshot(db) == before


def test_on_supported_engines_only_rank1_sees_stale_terms_the_plain_check_misses(tmp_path):
    """Why rank=1 is the verifier (review G4-01). The pre-4C ke_au leaves the OLD
    terms of an updated row in the index. At or above the D-2 floor the plain FTS5
    check and the rowid comparison both pass on it; only rank=1 fails. (On real
    3.31.1-3.33.0 the plain check itself rejects such an index -- observed
    2026-11-27 -- so D-2 is a support policy, see MIN_SQLITE_VERSION.) The
    migration's rebuild repairs it and rank=1 confirms."""
    db = make_legacy_db(tmp_path / "s.db", n_rows=3, deleted=(), ke_au=PRE_4C_KE_AU)
    with closing(sqlite3.connect(db)) as con:
        con.execute("UPDATE knowledge_entries SET content='newtoken body' WHERE entry_id='e1'")
        con.commit()
    rowid = rowid_of(db, "e1")
    assert raw_hits(db, "xqzTOK1") == [rowid]                     # the old term is still indexed
    found = audit(db)
    assert found["ghost"] == [] and found["missing"] == []        # the rowid comparison sees nothing
    with closing(sqlite3.connect(db)) as con:                     # nor does the plain FTS5 check
        con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts) VALUES('integrity-check')")
        con.rollback()
    assert found["rank1"] is False                                # only rank=1 sees it
    probe = SQLiteStorageBackend.__new__(SQLiteStorageBackend)
    with closing(sqlite3.connect(db)) as con:
        with pytest.raises(sqlite3.DatabaseError):                # and the verifier rejects it
            probe._verify_index(con)
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert raw_hits(db, "xqzTOK1") == [] and raw_hits(db, "newtoken") == [rowid]
    assert_clean(db)


# ── 11. Revision 3: every trigger on the full-text objects is accounted for ──
def test_triggers_that_touch_neither_the_content_table_nor_the_index_are_not_refused(tmp_path):
    """Acceptance control: the rule is scoped to what can change the index. A
    trigger on an unrelated table is not this schema's business."""
    db = make_legacy_db(tmp_path / "c.db", deleted=(), ke_ad=ss._TRIGGER_SQL["ke_ad"],
                        user_version=FTS_SCHEMA_VERSION)
    with closing(sqlite3.connect(db)) as con:
        con.execute("CREATE TABLE audit_log(id INTEGER PRIMARY KEY, note TEXT)")
        con.execute("CREATE TABLE other(id INTEGER PRIMARY KEY)")
        con.execute("CREATE TRIGGER other_ai AFTER INSERT ON other "
                    "BEGIN INSERT INTO audit_log(note) VALUES ('x'); END")
        con.commit()
    assert SQLiteStorageBackend(db).schema_outcome == "current"


# ── 12. Revision 3: synchronous=NORMAL only under a confirmed WAL ──────────
class _NoWalSupport:
    """Proxy for a file system on which SQLite answers PRAGMA journal_mode=WAL
    with the unchanged mode instead of raising an error. Records every statement
    run through it."""
    def __init__(self, conn, statements):
        object.__setattr__(self, "_c", conn)
        object.__setattr__(self, "_statements", statements)

    def execute(self, sql, *args):
        self._statements.append(sql)
        if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL":
            return self._c.execute("PRAGMA journal_mode")          # the mode it is still in
        return self._c.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


def _no_wal_support(monkeypatch, statements):
    real_connect = sqlite3.connect
    monkeypatch.setattr(ss.sqlite3, "connect",
                        lambda *a, **k: _NoWalSupport(real_connect(*a, **k), statements))


def _normal_statements(statements):
    return [s for s in statements if "synchronous=NORMAL" in s.replace(" ", "")]


async def test_when_wal_cannot_be_enabled_the_backend_runs_on_without_synchronous_normal(
        tmp_path, monkeypatch, caplog):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    stmts = []
    with monkeypatch.context() as m, caplog.at_level("WARNING", logger=ss.logger.name):
        _no_wal_support(m, stmts)
        backend = SQLiteStorageBackend(db)                  # runs on, in the mode it is in
        assert backend.schema_outcome == "migrated"
        await backend.write(_entry("w1", "xqzNOWAL body"))  # ordinary use afterwards
        assert [h.entry_id for h in await backend.search_text("xqzNOWAL")] == ["w1"]
        with closing(backend._connect()) as conn:
            assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2     # FULL, SQLite's default
    assert _normal_statements(stmts) == []
    assert backend._journal_managed is False
    assert "WAL could not be enabled" in caplog.text
    assert file_journal_mode(db) == "delete"
    assert_clean(db)


async def test_a_managed_connection_that_stops_answering_wal_does_not_get_synchronous_normal(
        tmp_path, monkeypatch, caplog):
    db = make_legacy_db(tmp_path / "w.db")
    backend = SQLiteStorageBackend(db)
    assert backend._journal_managed is True                 # WAL was confirmed at construction
    with closing(sqlite3.connect(db)) as con:               # ... then the database leaves WAL (someone
        assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"   # else switched it)
    stmts = []
    with monkeypatch.context() as m, caplog.at_level("WARNING", logger=ss.logger.name):
        _no_wal_support(m, stmts)                           # and it cannot be switched back (no error)
        with closing(backend._connect()) as conn:
            assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2
        with closing(backend._connect()):
            pass
    assert _normal_statements(stmts) == []
    assert caplog.text.count("synchronous stays at its default") == 1   # warned once, not per connection


# ── 13. Revision 3: the WAL step stays inside its time budget ──────────────
class _FakeClock:
    """Stands in for the time module inside sqlite_storage: sleeping advances the
    clock at once, so the budget tests are exact and instant."""
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += max(0.0, seconds)
        # a retry loop that ignores its budget would spin forever on a fake clock;
        # fail fast and loudly instead of hanging the run
        assert self.now < 60 and len(self.sleeps) < 500, "the retry loop is not bounded by its time budget"

    def __getattr__(self, name):                            # time.time() and the rest stay real
        return getattr(time, name)


class _BusyWalSwitch:
    """A WAL switch that fails like a contended database. The first `instant`
    attempts report BUSY at once (as SQLite does when it detects a conflict);
    later ones first wait this connection's own busy timeout (as SQLite's busy
    handler does) and then report BUSY."""
    def __init__(self, conn, state, clock):
        object.__setattr__(self, "_c", conn)
        object.__setattr__(self, "_state", state)
        object.__setattr__(self, "_clock", clock)

    def execute(self, sql, *args):
        if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL":
            self._state["n"] += 1
            if self._state["n"] > self._state["instant"]:
                waited_ms = self._c.execute("PRAGMA busy_timeout").fetchone()[0]
                self._state.setdefault("waits", []).append(
                    (waited_ms / 1000.0, self._state["budget"] - self._clock.now))
                self._clock.sleep(waited_ms / 1000.0)
            raise sqlite3.OperationalError("database is locked")
        return self._c.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


@pytest.mark.parametrize("instant", [10 ** 6, 6], ids=["every-attempt-fails-at-once",
                                                         "a-late-attempt-waits-its-full-timeout"])
def test_wal_switch_never_runs_past_its_busy_timeout_budget(tmp_path, monkeypatch, instant):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    clock, state = _FakeClock(), {"n": 0, "instant": instant, "budget": 1.0}

    class Contended(SQLiteStorageBackend):
        def _connect(self):
            return _BusyWalSwitch(super()._connect(), state, clock)

    with monkeypatch.context() as m:
        m.setattr(ss, "time", clock)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            Contended(db, busy_timeout=1.0)
    # exactly the budget, with no slack: no attempt is granted a blocking wait
    # longer than what is left of it (G4-07: a 1 ms floor used to grant one more)
    assert clock.now <= 1.0 + 1e-9, (clock.now, clock.sleeps)
    for waited, left in state.get("waits", []):
        assert waited <= max(left, 0.0) + 1e-9, (waited, left)
    assert state["n"] > 3
    assert max(clock.sleeps) <= 1.0


class _ArmedClock(_FakeClock):
    """Reads 0.0 once, then 5.0: the second reading is past any budget."""
    def __init__(self):
        super().__init__()
        self.armed = False
        self.reads = 0

    def monotonic(self):
        if not self.armed:
            return self.now
        self.reads += 1
        return 0.0 if self.reads == 1 else 5.0


def test_wal_switch_grants_no_blocking_wait_once_the_budget_is_spent(tmp_path, monkeypatch):
    """G4-07: with the budget already used up, the attempt is made non-blocking
    (busy_timeout 0). The earlier max(1, ...) granted a further 1 ms wait."""
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    clock, state = _ArmedClock(), {"n": 0, "instant": 0, "budget": 1.0}

    class Contended(SQLiteStorageBackend):
        def _connect(self):
            return _BusyWalSwitch(super()._connect(), state, clock)

        def _ensure_wal(self):
            clock.armed = True              # from here: first reading = start, later ones = past the deadline
            super()._ensure_wal()

    with monkeypatch.context() as m:
        m.setattr(ss, "time", clock)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            Contended(db, busy_timeout=1.0)
    assert state["waits"], "the WAL switch was never attempted"
    assert all(waited == 0.0 for waited, _ in state["waits"]), state["waits"]


# ── 14. Revision 4: object names are case-insensitive in SQLite ─────────────
def test_control_sqlite_treats_a_differently_spelled_table_as_the_same_object(tmp_path):
    """Why an exact-name lookup is not enough (review G4-05), shown on the real
    engine: CREATE TABLE IF NOT EXISTS knowledge_entries is a no-op when
    Knowledge_Entries exists, and an exact-name sqlite_master query does not see it."""
    db = tmp_path / "c.db"
    with closing(sqlite3.connect(str(db))) as con:
        con.execute(ss._SQL_TABLE.replace("knowledge_entries", "Knowledge_Entries", 1))
        con.execute(ss._SQL_TABLE)                                    # IF NOT EXISTS: silently a no-op
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        assert names == ["Knowledge_Entries"]
        assert con.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('knowledge_entries')").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM sqlite_master WHERE lower(name) IN ('knowledge_entries')").fetchone()[0] == 1


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("marker", [0, FTS_SCHEMA_VERSION])
@pytest.mark.parametrize("case", _VARIANT_CASES)
def test_objects_in_another_spelling_or_type_are_refused_and_nothing_changes(
        tmp_path, case, marker, journal_mode):
    """Not migrated, not certified, not renamed, not replaced: refused (D-10), the
    database exactly as it was, on every start, also for a verify-only process."""
    db = _variant_db(tmp_path / "v.db", case, marker, journal_mode)
    match = ("differs from a recognised trigger name only in letter case"
             if "trigger" in case else "answers to a knowledge_entries object name")
    _assert_refused_and_untouched(db, match)


def test_the_canonical_spelling_is_still_accepted(tmp_path):
    """Acceptance control for the rule above: the recognised schema is untouched."""
    assert SQLiteStorageBackend(make_legacy_db(tmp_path / "l.db")).schema_outcome == "migrated"
    assert SQLiteStorageBackend(str(tmp_path / "f.db")).schema_outcome == "initialised"


# ── 15. Revision 4: D-9 is a documented convention, with a guard ────────────
_COMPOSITION_ROOT = "core/memory/unified_memory.py"
_NOT_PRODUCTION = {"tests", ".git", ".venv", "venv", "node_modules", "__pycache__", "site-packages",
                   "build", "dist"}


def _backend_constructions_detailed(source):
    """(line, migrate) for every construction of SQLiteStorageBackend in the source,
    including through an import alias, a name alias or an attribute, and for every
    subclass definition. migrate is True or False for a literal migrate=True/False,
    "expr" for any other explicit migrate= argument, None when it is absent (or cannot
    be shown: **kwargs, a subclass). A static check: it does not see construction
    through getattr or importlib."""
    tree = ast.parse(source)
    aliases = {"SQLiteStorageBackend"}

    def is_backend(expr):
        return ((isinstance(expr, ast.Name) and expr.id in aliases)
                or (isinstance(expr, ast.Attribute) and expr.attr == "SQLiteStorageBackend"))

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == "SQLiteStorageBackend":
                    aliases.add(a.asname or a.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and is_backend(node.value):
            aliases.update(t.id for t in node.targets if isinstance(t, ast.Name))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and is_backend(node.func):
            value = None
            for kw in node.keywords:
                if kw.arg == "migrate":
                    value = (kw.value.value if isinstance(kw.value, ast.Constant)
                             and isinstance(kw.value.value, bool) else "expr")
            found.append((node.lineno, value))
        elif isinstance(node, ast.ClassDef) and any(is_backend(b) for b in node.bases):
            found.append((node.lineno, None))
    return found


def _backend_constructions(source):
    """(line, explicit_migrate): whether migrate= is given at all."""
    return [(line, value is not None) for line, value in _backend_constructions_detailed(source)]


@pytest.mark.parametrize("source, expected", [
    ("B(p)", []),                                                                    # unrelated name
    ("SQLiteStorageBackend(p)", [False]),
    ("SQLiteStorageBackend(p, migrate=False)", [True]),
    ("SQLiteStorageBackend(p, migrate=True)", [True]),
    ("SQLiteStorageBackend(p, **opts)", [False]),                                    # cannot be shown explicit
    ("from a.b import SQLiteStorageBackend as B\nB(p)", [False]),
    ("from a.b import SQLiteStorageBackend as B\nB(p, migrate=False)", [True]),
    ("import a.b as m\nm.SQLiteStorageBackend(p)", [False]),
    ("B = SQLiteStorageBackend\nB(p)", [False]),
    ("class X(SQLiteStorageBackend):\n    pass", [False]),
    ("# SQLiteStorageBackend(p)\nx = 'SQLiteStorageBackend(p)'", []),                # text is not a call
], ids=["unrelated", "bare", "migrate-false", "migrate-true", "kwargs", "import-alias",
        "import-alias-explicit", "attribute", "name-alias", "subclass", "text-only"])
def test_guard_recognises_constructions(source, expected):
    assert [explicit for _, explicit in _backend_constructions(source)] == expected


@pytest.mark.parametrize("source, expected", [
    ("SQLiteStorageBackend(p, migrate=False)", [False]),
    ("SQLiteStorageBackend(p, migrate=True)", [True]),
    ("SQLiteStorageBackend(p, migrate=flag)", ["expr"]),
    ("SQLiteStorageBackend(p, migrate=not flag)", ["expr"]),
    ("SQLiteStorageBackend(p)", [None]),
    ("SQLiteStorageBackend(p, **opts)", [None]),
    ("from a.b import SQLiteStorageBackend as B\nB(p, migrate=False)", [False]),
    ("class X(SQLiteStorageBackend):\n    pass", [None]),
], ids=["false", "true", "name", "expression", "absent", "kwargs", "alias-false", "subclass"])
def test_guard_reads_the_literal_migrate_value(source, expected):
    assert [value for _, value in _backend_constructions_detailed(source)] == expected


def test_guard_production_code_constructs_the_backend_only_where_d9_allows():
    """D-9 stays a convention (owner decision of 2026-11-27): a process that forgets
    migrate=False can still migrate. This is the guard that makes that visible. Only the
    composition root may construct a migrating backend, and it says so (migrate=True,
    revision 5: it used to rely on the default); every other construction in production
    code must say migrate=False, so a new process that builds the backend cannot migrate
    by accident or by an unreadable expression."""
    scanned, violations, at_root = 0, [], []
    for path in sorted(REPO_ROOT.rglob("*.py")):
        rel = path.relative_to(REPO_ROOT)
        if set(rel.parts) & _NOT_PRODUCTION:
            continue
        try:
            found = _backend_constructions_detailed(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        scanned += 1
        for line, value in found:
            if rel.as_posix() == _COMPOSITION_ROOT:
                at_root.append(value)
            elif value is not False:
                violations.append(f"{rel.as_posix()}:{line}")
    assert scanned > 50, f"the scan looked at only {scanned} files; is REPO_ROOT right?"
    assert at_root == [True], (f"expected the composition root to construct the backend exactly once, "
                               f"with migrate=True; found {at_root}; revisit the D-9 allowlist")
    assert violations == [], ("SQLiteStorageBackend constructed outside the composition root "
                              f"without a literal migrate=False (D-9): {violations}")


# ── 16. Revision 5: evidence for the fourth review ──────────────────────────
def _migrated_db(path, journal_mode):
    """A migrated database whose file is in the requested journal mode. The accepted
    main process switches to WAL, so a rollback-journal fixture is put back afterwards
    with an ordinary connection."""
    db = make_legacy_db(path, journal_mode=journal_mode)
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    if journal_mode == "delete":
        with closing(sqlite3.connect(db)) as con:
            assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
    assert file_journal_mode(db) == journal_mode
    return db


@contextmanager
def read_only_connections(monkeypatch, db):
    """Every connection the backend opens to `db` is a read-only one
    (file:...?mode=ro), as for a process on a read-only mount. SQLite enforces the
    flag itself, so this holds for a privileged user too."""
    real_connect = sqlite3.connect
    target = os.path.normcase(os.path.abspath(str(Path(db).resolve())))

    def connect(path, *args, **kwargs):
        if os.path.normcase(os.path.abspath(str(path))) == target:
            kwargs.pop("uri", None)
            return real_connect(Path(target).as_uri() + "?mode=ro", *args, uri=True, **kwargs)
        return real_connect(path, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(sqlite3, "connect", connect)
        yield


def _result_code(exc):
    """(extended code, primary code) of a sqlite3 exception; Python >= 3.11."""
    return exc.sqlite_errorcode, exc.sqlite_errorcode & 0xFF


# -- 16.1 verify-only: what it runs and where it works ----------------------------
@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
def test_verify_only_runs_only_read_statements_and_never_the_integrity_check(tmp_path, journal_mode):
    """Review point: FTS5's integrity-check is an SQL INSERT. A verify-only process
    never runs it. It reads the marker, the schema text and the content table's columns
    and row identity and trusts them (drift after the marker is test_s5_...); the index itself is verified
    only inside the migration. Revision 6 added the table_info read (G4-08); revision 7 made it table_xinfo and
    added the rowid probe (G4-09): four reads, none of them a write."""
    db = _migrated_db(tmp_path / "m.db", journal_mode)
    before = snapshot(db)
    stmts = []
    assert traced(stmts)(db, migrate=False).schema_outcome == "current"
    flat = [" ".join(s.split()).upper() for s in stmts]
    assert len(flat) == 4 and flat[0] == "PRAGMA USER_VERSION" and flat[1].startswith("SELECT ") \
        and flat[2] == "PRAGMA MAIN.TABLE_XINFO(KNOWLEDGE_ENTRIES)" \
        and flat[3] == "SELECT ROWID FROM MAIN.KNOWLEDGE_ENTRIES LIMIT 0", flat
    assert not any("INTEGRITY" in s or "REBUILD" in s or "JOURNAL_MODE" in s for s in flat)
    assert snapshot(db) == before


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
def test_verify_only_works_on_a_read_only_connection_and_changes_nothing(tmp_path, monkeypatch, journal_mode):
    db = _migrated_db(tmp_path / "m.db", journal_mode)
    before = snapshot(db)
    with read_only_connections(monkeypatch, db):
        assert SQLiteStorageBackend(db, migrate=False).schema_outcome == "current"
    assert snapshot(db) == before


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
def test_verify_only_on_a_read_only_unmigrated_database_is_refused_not_migrated(tmp_path, monkeypatch, journal_mode):
    db = make_legacy_db(tmp_path / "l.db", journal_mode=journal_mode)
    before = snapshot(db)
    with read_only_connections(monkeypatch, db):
        with pytest.raises(FtsMigrationRequiredError):
            SQLiteStorageBackend(db, migrate=False)
    assert snapshot(db) == before


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
def test_migrating_process_on_a_read_only_unmigrated_database_fails_and_nothing_changes(
        tmp_path, monkeypatch, journal_mode):
    db = make_legacy_db(tmp_path / "l.db", journal_mode=journal_mode)
    before = snapshot(db)
    with read_only_connections(monkeypatch, db):
        # Where the write is refused depends on the engine: SQLite 3.31.1 refuses BEGIN
        # IMMEDIATE itself on a read-only connection ("could not start the migration
        # transaction"), newer engines accept it and refuse the first write ("rolled back").
        with pytest.raises(FtsMigrationFailedError, match="rolled back|did NOT migrate") as info:
            SQLiteStorageBackend(db)
    assert "readonly" in str(info.value).lower()
    assert snapshot(db) == before and snapshot(db)["user_version"] == 0


def test_migrating_process_on_a_read_only_rollback_journal_database_raises_and_changes_nothing(
        tmp_path, monkeypatch):
    """The schema is current, but the WAL switch needs a write: SQLite answers
    SQLITE_READONLY (8), which is not contention and is not retried."""
    db = _migrated_db(tmp_path / "m.db", "delete")
    before = snapshot(db)
    started = time.monotonic()
    with read_only_connections(monkeypatch, db):
        with pytest.raises(sqlite3.OperationalError) as info:
            SQLiteStorageBackend(db, busy_timeout=5)
    assert _result_code(info.value) == (8, 8), "SQLITE_READONLY"
    assert time.monotonic() - started < 3, "a read-only database must not be retried until the budget is gone"
    assert snapshot(db) == before


# -- 16.2 verify-only under a concurrent writer ---------------------------------------
@pytest.mark.parametrize("journal_mode, lock, blocked", [
    ("wal", "BEGIN IMMEDIATE", False),
    ("wal", "BEGIN EXCLUSIVE", False),         # WAL readers are never blocked by a writer
    ("delete", "BEGIN IMMEDIATE", False),      # RESERVED coexists with readers
    ("delete", "BEGIN EXCLUSIVE", True),       # EXCLUSIVE excludes them
], ids=["wal-reserved", "wal-exclusive", "delete-reserved", "delete-exclusive"])
def test_verify_only_under_a_concurrent_writer_verifies_or_raises_busy_never_anything_else(
        tmp_path, journal_mode, lock, blocked):
    db = _migrated_db(tmp_path / "m.db", journal_mode)
    holder = sqlite3.connect(db, isolation_level=None)
    try:
        holder.execute(lock)
        started = time.monotonic()
        if blocked:
            with pytest.raises(sqlite3.OperationalError) as info:
                SQLiteStorageBackend(db, migrate=False, busy_timeout=0.2)
            assert not isinstance(info.value, FtsSchemaError)      # an unavailable read, not a verdict
            assert _result_code(info.value)[1] == 5, "SQLITE_BUSY"
            assert time.monotonic() - started < 5
        else:
            assert SQLiteStorageBackend(db, migrate=False, busy_timeout=0.2).schema_outcome == "current"
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert SQLiteStorageBackend(db, migrate=False).schema_outcome == "current"     # and it recovers


# -- 16.3 an exhausted budget or an unfinished verification is never "migrated" ----------
@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("busy_timeout", [0, 0.05])
def test_budget_gone_before_the_lock_is_obtained_fails_and_changes_nothing(tmp_path, journal_mode, busy_timeout):
    db = make_legacy_db(tmp_path / "l.db", journal_mode=journal_mode)
    before = snapshot(db)
    holder = sqlite3.connect(db, isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(FtsMigrationFailedError, match="did NOT migrate"):
            SQLiteStorageBackend(db, busy_timeout=busy_timeout)
        with pytest.raises(FtsMigrationRequiredError):            # and nobody else may use it as migrated
            SQLiteStorageBackend(db, migrate=False)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert snapshot(db) == before
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"


def test_wal_step_with_an_exhausted_budget_leaves_the_backend_unmanaged(tmp_path):
    """The schema step committed (verified, marker written); the journal-mode step ran
    out of time. The constructor raises, so no backend object is handed out, and the
    half-built one is unmanaged: it would not set WAL or synchronous=NORMAL."""
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    locked, _ = _backend_with_locked_wal_switch(failures=10 ** 6)
    seen = []

    class Capturing(locked):
        def _ensure_wal(self):
            seen.append(self)
            super()._ensure_wal()

    with pytest.raises(sqlite3.OperationalError, match="locked"):
        Capturing(db, busy_timeout=0.3)
    assert len(seen) == 1 and seen[0]._journal_managed is False
    with closing(seen[0]._connect()) as conn:
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2        # default FULL, not NORMAL
    assert file_journal_mode(db) == "delete"
    assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION      # a complete migration, not a partial one
    assert SQLiteStorageBackend(db, migrate=False).schema_outcome == "current"
    assert file_journal_mode(db) == "delete"                       # verify-only still leaves it alone


def _synthetic(code, name, message):
    # CPython maps SQLITE_CORRUPT and SQLITE_NOTADB to DatabaseError and most others
    # (BUSY, LOCKED, READONLY, IOERR, CANTOPEN, ...) to OperationalError.
    exc = (sqlite3.DatabaseError if (code & 0xFF) in (11, 26) else sqlite3.OperationalError)(message)
    exc.sqlite_errorcode = code
    exc.sqlite_errorname = name
    return exc


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("code, name, message", [
    (5, "SQLITE_BUSY", "database is locked"),
    (517, "SQLITE_BUSY_SNAPSHOT", "database is locked"),
    (6, "SQLITE_LOCKED", "database table is locked"),
    (267, "SQLITE_CORRUPT_VTAB", "database disk image is malformed"),
    (10, "SQLITE_IOERR", "disk I/O error"),
])
def test_a_verification_that_cannot_complete_never_yields_a_migrated_database(
        tmp_path, monkeypatch, journal_mode, code, name, message):
    """The verification step fails with each kind of SQLite error (injected, since a
    real BUSY cannot be forced there): the migration is rolled back whole, the database
    is exactly as before, no process may use it as migrated, and a retry converges.
    The backend's text never turns a busy or I/O failure into a statement about
    corruption."""
    db = make_legacy_db(tmp_path / "l.db", journal_mode=journal_mode)
    before = snapshot(db)

    def boom(self, conn):
        raise _synthetic(code, name, message)

    with monkeypatch.context() as m:
        m.setattr(SQLiteStorageBackend, "_verify_index", boom)
        with pytest.raises(FtsMigrationFailedError, match="rolled back") as info:
            SQLiteStorageBackend(db)
    text = str(info.value).lower()
    if code != 267:
        assert "corrupt" not in text and "malformed" not in text, text
    assert snapshot(db) == before and before["user_version"] == 0
    with pytest.raises(FtsMigrationRequiredError):
        SQLiteStorageBackend(db, migrate=False)
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert_clean(db)


# -- 16.4 the verifier's result codes, on the repository's own fixtures -------------------
def test_the_backends_verifier_reports_corrupt_vtab_for_each_damage_and_passes_a_healthy_index(tmp_path):
    """The exact statement the backend runs, on a healthy index and on each damage:
    SQLITE_CORRUPT_VTAB (extended code 267, primary SQLITE_CORRUPT 11), nothing else.
    rank=0 is the negative control: on an external-content table it does not compare
    the index with the content, so on every supported engine it misses both damages."""
    ghost = make_legacy_db(tmp_path / "g.db")
    stale = make_legacy_db(tmp_path / "s.db", deleted=(), ke_ad=ss._TRIGGER_SQL["ke_ad"], ke_au=PRE_4C_KE_AU)
    with closing(sqlite3.connect(stale)) as con:
        con.execute("UPDATE knowledge_entries SET content='replaced body' WHERE entry_id='e3'")
        con.commit()
    healthy = make_legacy_db(tmp_path / "h.db")
    SQLiteStorageBackend(healthy)
    backend = object.__new__(SQLiteStorageBackend)

    def verdict(path):
        with closing(sqlite3.connect(path)) as con:
            con.row_factory = sqlite3.Row
            try:
                backend._verify_index(con)
                return "passes"
            except sqlite3.DatabaseError as exc:
                return _result_code(exc)
            finally:
                con.rollback()

    assert verdict(healthy) == "passes"
    assert verdict(ghost) == (267, 11)
    assert verdict(stale) == (267, 11)
    for path in (ghost, stale):
        with closing(sqlite3.connect(path)) as con:
            con.execute("INSERT INTO knowledge_entries_fts(knowledge_entries_fts, rank) "
                        "VALUES('integrity-check', 0)")                    # raises nothing: the control
            con.rollback()


# -- 16.5 schema identity: stray objects, TEMP and attached schemas ---------------------
_STRAY_FAIL = {
    "table-named-like-the-docsize-shadow":
        "DROP TABLE knowledge_entries_fts; CREATE TABLE knowledge_entries_fts_docsize(id INTEGER)",
    "view-named-like-the-data-shadow":
        "DROP TABLE knowledge_entries_fts; CREATE VIEW knowledge_entries_fts_data AS SELECT 1 AS x",
    "view-named-like-the-config-shadow":
        "DROP TABLE knowledge_entries_fts; CREATE VIEW knowledge_entries_fts_config AS SELECT 1 AS x",
    "shadow-table-dropped": "DROP TABLE knowledge_entries_fts_docsize",
}


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("case", sorted(_STRAY_FAIL))
def test_stray_object_with_a_shadow_table_name_fails_closed_and_nothing_changes(tmp_path, case, journal_mode):
    db = make_legacy_db(tmp_path / "s.db", journal_mode=journal_mode)
    with closing(sqlite3.connect(db)) as con:
        con.executescript(_STRAY_FAIL[case])
    before = snapshot(db)
    with pytest.raises(FtsMigrationFailedError, match="rolled back"):
        SQLiteStorageBackend(db)
    assert snapshot(db) == before and before["user_version"] == 0
    with pytest.raises(FtsMigrationRequiredError):
        SQLiteStorageBackend(db, migrate=False)


def test_a_table_named_like_the_unused_content_shadow_is_harmless(tmp_path):
    """An external-content FTS5 table has no _content shadow table, so a stray table of
    that name is not part of this schema; it is left alone and the index is clean."""
    db = make_legacy_db(tmp_path / "s.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute("CREATE TABLE knowledge_entries_fts_content(c0 INTEGER PRIMARY KEY, c1 TEXT)")
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert_clean(db)
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT count(*) FROM sqlite_master WHERE name='knowledge_entries_fts_content'"
                           ).fetchone()[0] == 1


def test_an_index_that_takes_one_of_the_schemas_index_names_is_left_alone_and_the_index_is_clean(tmp_path):
    """Indexes on the content table are a performance matter, not an index-correctness
    one: CREATE INDEX IF NOT EXISTS is a no-op when the name is taken. The foreign index
    is neither replaced nor refused; the full-text index is still verified clean."""
    name = re.search(r"EXISTS (\w+) ON", ss._SQL_INDEXES[0]).group(1)
    db = make_legacy_db(tmp_path / "s.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute(f"DROP INDEX {name}")
        con.execute("CREATE TABLE other(layer TEXT)")
        con.execute(f"CREATE INDEX {name} ON other(layer)")
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert_clean(db)
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT tbl_name FROM sqlite_master WHERE name=?", (name,)).fetchone()[0] == "other"


@pytest.mark.parametrize("marker", [0, FTS_SCHEMA_VERSION])
def test_classifier_decides_on_the_main_schema_only(tmp_path, marker):
    """A connection with an attached database and TEMP objects that WOULD be refused
    if they were read: the classification is that of main. (The backend itself never
    attaches or creates TEMP objects, see the next test; this shows that the one
    schema-reading query cannot be steered by them.)"""
    main = make_legacy_db(tmp_path / "main.db")
    if marker:
        SQLiteStorageBackend(main)
    other = tmp_path / "other.db"
    with closing(sqlite3.connect(str(other))) as con:
        con.executescript("CREATE TABLE t(x); CREATE VIEW Knowledge_Entries AS SELECT 1; "
                          "CREATE TRIGGER stray AFTER DELETE ON t BEGIN SELECT 1; END;")
    with closing(sqlite3.connect(main)) as con:
        con.row_factory = sqlite3.Row
        con.execute("ATTACH DATABASE ? AS other", (str(other),))
        con.execute("CREATE TEMP TABLE Knowledge_Entries_Decoy(x)")
        con.execute("CREATE TEMP TRIGGER decoy AFTER DELETE ON main.knowledge_entries BEGIN SELECT 1; END")
        state = SQLiteStorageBackend._classify(object.__new__(SQLiteStorageBackend), con)
    assert state.kind == ("current" if marker else "legacy"), state


def test_backend_sql_never_attaches_or_creates_temp_objects():
    """Unqualified names resolve TEMP first, then main, then attached schemas. That is
    harmless only while nothing in the backend can create a TEMP object or attach: a
    connection is opened fresh for each use and only this module's SQL runs on it."""
    tree = ast.parse(Path(ss.__file__).read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.body and isinstance(node.body[0], ast.Expr) \
                and isinstance(node.body[0].value, ast.Constant):
            docstrings.add(id(node.body[0].value))
    hits = [c.value[:60] for c in ast.walk(tree)
            if isinstance(c, ast.Constant) and isinstance(c.value, str) and id(c) not in docstrings
            and re.search(r"(?i)\b(attach|temp|temporary)\b", c.value)]
    assert hits == []


# ── 17. Revision 5: lock contention is classified by SQLite result code ─────
@pytest.mark.parametrize("code, name", [
    (5, "SQLITE_BUSY"), (261, "SQLITE_BUSY_RECOVERY"), (517, "SQLITE_BUSY_SNAPSHOT"),
    (773, "SQLITE_BUSY_TIMEOUT"), (6, "SQLITE_LOCKED"), (262, "SQLITE_LOCKED_SHAREDCACHE"),
    (518, "SQLITE_LOCKED_VTAB")])
def test_lock_contention_is_recognised_by_result_code_whatever_the_message(code, name):
    assert ss._is_lock_contention(_synthetic(code, name, "no helpful words in this text"))


@pytest.mark.parametrize("code, name", [
    (1, "SQLITE_ERROR"), (8, "SQLITE_READONLY"), (10, "SQLITE_IOERR"), (11, "SQLITE_CORRUPT"),
    (13, "SQLITE_FULL"), (14, "SQLITE_CANTOPEN"), (267, "SQLITE_CORRUPT_VTAB")])
def test_other_errors_are_not_contention_even_if_the_message_says_locked(code, name):
    assert not ss._is_lock_contention(_synthetic(code, name, "database is locked"))


def test_without_a_result_code_the_message_is_the_fallback():
    assert ss._is_lock_contention(sqlite3.OperationalError("database is locked"))
    assert ss._is_lock_contention(sqlite3.OperationalError("the database is busy"))
    assert not ss._is_lock_contention(sqlite3.OperationalError("disk I/O error"))


def test_real_sqlite_errors_carry_the_codes_the_classifier_relies_on(tmp_path):
    db = tmp_path / "r.db"
    with closing(sqlite3.connect(str(db))) as con:
        con.execute("CREATE TABLE t(x)")
    holder = sqlite3.connect(str(db), isolation_level=None)
    other = sqlite3.connect(str(db), isolation_level=None, timeout=0)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError) as busy:
            other.execute("BEGIN IMMEDIATE")
    finally:
        holder.execute("ROLLBACK")
        holder.close()
        other.close()
    assert _result_code(busy.value)[1] == 5 and ss._is_lock_contention(busy.value)
    ro = sqlite3.connect(Path(str(db)).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError) as readonly:
            ro.execute("CREATE TABLE u(x)")
    finally:
        ro.close()
    assert _result_code(readonly.value) == (8, 8) and not ss._is_lock_contention(readonly.value)


class _CodedWalSwitch:
    """Proxy on which PRAGMA journal_mode=WAL fails with `error` for the first
    `failures` attempts."""
    def __init__(self, conn, calls, failures, error):
        object.__setattr__(self, "_c", conn)
        object.__setattr__(self, "_calls", calls)
        object.__setattr__(self, "_failures", failures)
        object.__setattr__(self, "_error", error)

    def execute(self, sql, *args):
        if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL":
            self._calls["n"] += 1
            if self._calls["n"] <= self._failures:
                raise self._error
        return self._c.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


def _backend_with_coded_wal_failure(failures, error):
    calls = {"n": 0}

    class Coded(SQLiteStorageBackend):
        def _connect(self):
            return _CodedWalSwitch(super()._connect(), calls, failures, error)
    return Coded, calls


def test_wal_step_retries_a_busy_error_whose_message_has_no_lock_words(tmp_path):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    cls, calls = _backend_with_coded_wal_failure(3, _synthetic(5, "SQLITE_BUSY", "temporarily unavailable"))
    assert cls(db).schema_outcome == "migrated"
    assert calls["n"] >= 4
    assert file_journal_mode(db) == "wal"


def test_wal_step_does_not_retry_a_non_contention_error_that_says_locked(tmp_path):
    db = make_legacy_db(tmp_path / "d.db", journal_mode="delete")
    cls, calls = _backend_with_coded_wal_failure(10 ** 6, _synthetic(8, "SQLITE_READONLY", "database is locked"))
    with pytest.raises(sqlite3.OperationalError):
        cls(db, busy_timeout=5)
    assert calls["n"] == 1, "SQLITE_READONLY is not contention and must not be retried"
    assert file_journal_mode(db) == "delete"


class _FailingBegin:
    """Proxy on which BEGIN IMMEDIATE fails with `error`."""
    def __init__(self, conn, error):
        object.__setattr__(self, "_c", conn)
        object.__setattr__(self, "_error", error)

    def execute(self, sql, *args):
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            raise self._error
        return self._c.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


@pytest.mark.parametrize("code, name, message, says_lock", [
    (5, "SQLITE_BUSY", "database is locked", True),
    (517, "SQLITE_BUSY_SNAPSHOT", "cannot start a transaction here", True),
    (8, "SQLITE_READONLY", "attempt to write a readonly database", False),
    (10, "SQLITE_IOERR", "disk I/O error", False),
    (8, "SQLITE_READONLY", "database is locked", False),
], ids=["busy", "busy-snapshot-other-words", "readonly", "ioerr", "readonly-message-lies"])
def test_a_failed_migration_start_is_described_by_its_result_code(tmp_path, code, name, message, says_lock):
    """Every failure to start the migration transaction is FtsMigrationFailedError and
    "did NOT migrate"; only genuine lock contention is described as a lock timeout."""
    db = make_legacy_db(tmp_path / "l.db")
    before = snapshot(db)
    error = _synthetic(code, name, message)

    class Failing(SQLiteStorageBackend):
        def _connect(self):
            return _FailingBegin(super()._connect(), error)

    with pytest.raises(FtsMigrationFailedError, match="did NOT migrate") as info:
        Failing(db)
    assert ("write lock" in str(info.value)) == says_lock, str(info.value)
    assert snapshot(db) == before


# ── 18. Revision 6: the existing content table's columns and key (G4-08) ────
# Third independent review: CREATE TABLE IF NOT EXISTS does not repair an existing
# knowledge_entries table, so one lacking a column the module uses was certified
# "migrated" (user_version=1, FTS clean) while the module's own write() failed on it.
# Base 0ef31d7 had the same latent behaviour (no marker, so nothing was certified).
# Every shipped version of the module creates the same 23 columns, so only a foreign,
# hand-edited or damaged table can reach this state.
def _foreign_table_db(path, drop=(), extra=(), key="entry_id TEXT PRIMARY KEY",
                      journal_mode="wal", with_fts_objects=False, user_version=0,
                      columns=None):
    """A database whose knowledge_entries table is NOT the module's own: the module's
    column names with simple declarations (types are not part of the check), minus
    `drop`, plus `extra`. `key` replaces the declaration of entry_id (None = omit)."""
    cols = []
    for name in (columns or ss._REQUIRED_COLUMNS):
        if name in drop:
            continue
        cols.append(key if (name == "entry_id" and key is not None) else
                    (f"{name} TEXT" if name != "entry_id" else "entry_id TEXT"))
    cols += list(extra)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    if journal_mode == "wal":
        con.execute("PRAGMA journal_mode=WAL")
    con.execute(f"CREATE TABLE knowledge_entries ({', '.join(cols)})")
    if with_fts_objects:
        con.execute(ss._SQL_FTS)
        for name in ("ke_ai", "ke_au", "ke_ad"):
            con.execute(ss._TRIGGER_SQL[name])
    if user_version:
        con.execute(f"PRAGMA user_version = {int(user_version)}")
    con.commit()
    con.close()
    return str(path)


def test_required_columns_are_the_columns_of_the_modules_own_table_definition():
    """Drift guard: the list the classifier checks is exactly what _SQL_TABLE creates,
    in order, with entry_id the only primary key column."""
    with closing(sqlite3.connect(":memory:")) as con:
        con.execute(ss._SQL_TABLE)
        info = con.execute("PRAGMA table_info(knowledge_entries)").fetchall()
    assert [r[1].lower() for r in info] == list(ss._REQUIRED_COLUMNS)
    assert [r[1] for r in info if r[5]] == ["entry_id"]


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("column", ss._REQUIRED_COLUMNS)
def test_a_content_table_missing_a_required_column_is_refused_and_nothing_changes(
        tmp_path, journal_mode, column):
    db = _foreign_table_db(tmp_path / "f.db", drop=(column,), journal_mode=journal_mode)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match=f"lacks required column.*{column}"):
        SQLiteStorageBackend(db)
    with pytest.raises(FtsSchemaRefusedError, match=f"lacks required column.*{column}"):
        SQLiteStorageBackend(db, migrate=False)           # a verify-only process refuses too
    assert snapshot(db) == before                          # no marker, no FTS objects, same journal mode


def test_the_reviewers_partial_table_is_refused_instead_of_certified_as_migrated(tmp_path):
    """Review 3, finding 3, verbatim construction: only the columns the FTS triggers
    and the six indexes reference. Revision 5 recorded user_version=1 for it and the
    module's own write() then failed with 'no column named confidence'."""
    keep = ("entry_id", "layer", "content", "summary", "tags", "importance",
            "truth_status", "created_at", "source", "procedure_name")
    db = _foreign_table_db(tmp_path / "p.db", columns=keep)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match="lacks required column.*confidence") as info:
        SQLiteStorageBackend(db)
    assert "nothing is migrated or altered" in str(info.value)
    assert snapshot(db) == before
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 0


@pytest.mark.parametrize("migrate", [True, False])
def test_a_marked_current_database_with_a_deficient_table_is_refused(tmp_path, migrate):
    """The marker says 'migrated' and the triggers and FTS table are canonical, but the
    content table lacks a column: refused in either mode, untouched."""
    db = _foreign_table_db(tmp_path / "c.db", drop=("confidence",),
                           with_fts_objects=True, user_version=FTS_SCHEMA_VERSION)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match="lacks required column.*confidence"):
        SQLiteStorageBackend(db, migrate=migrate)
    assert snapshot(db) == before


@pytest.mark.parametrize("constraint,found", [
    ("", "none"),                                          # no key at all
    (", PRIMARY KEY (layer)", "layer"),                    # the key is on another column
    (", PRIMARY KEY (entry_id, layer)", "entry_id, layer"),  # composite key
])
def test_entry_id_must_be_the_only_primary_key_column(tmp_path, constraint, found):
    """write() upserts ON CONFLICT(entry_id), which needs entry_id to be the key."""
    db = str(tmp_path / "k.db")
    cols = ", ".join(f"{c} TEXT" for c in ss._REQUIRED_COLUMNS) + constraint
    with closing(sqlite3.connect(db)) as con:
        con.execute(f"CREATE TABLE knowledge_entries ({cols})")
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match="entry_id as its only primary key") as info:
        SQLiteStorageBackend(db)
    assert f"found: {found})" in str(info.value)
    assert snapshot(db) == before


def test_a_nullable_extra_column_is_allowed_and_the_database_still_migrates(tmp_path):
    """Extra columns are allowed, but the classifier does NOT certify that every extra
    column is compatible with the module's writes: this one is nullable and harmless. A
    NOT NULL column without a default is not (see test_limit_..., G4-R6-06)."""
    db = _foreign_table_db(tmp_path / "x.db", extra=("operator_note TEXT",))
    backend = SQLiteStorageBackend(db)
    assert backend.schema_outcome == "migrated"
    assert_clean(db)


def test_column_names_are_matched_case_insensitively_like_sqlite_does(tmp_path):
    """SQLite resolves column names case-insensitively, so a table declared in upper
    case works with every statement of the module and must not be refused."""
    upper = [("ENTRY_ID TEXT PRIMARY KEY" if c == "entry_id" else f"{c.upper()} TEXT")
             for c in ss._REQUIRED_COLUMNS]
    db = str(tmp_path / "u.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute(f"CREATE TABLE knowledge_entries ({', '.join(upper)})")
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"


@pytest.mark.parametrize("deficient_main", [True, False])
def test_the_content_table_check_reads_the_main_schema_only(tmp_path, deficient_main):
    """A TEMP table with the same name would win an unqualified lookup. The check is
    qualified with main, so a TEMP decoy neither hides a deficient main table nor makes
    a good one look deficient."""
    if deficient_main:
        db = _foreign_table_db(tmp_path / "m.db", drop=("confidence",))
        decoy = "CREATE TEMP TABLE knowledge_entries (" + ", ".join(
            "entry_id TEXT PRIMARY KEY" if c == "entry_id" else f"{c} TEXT"
            for c in ss._REQUIRED_COLUMNS) + ")"
    else:
        db = make_legacy_db(tmp_path / "m.db")
        decoy = "CREATE TEMP TABLE knowledge_entries (only_column TEXT)"
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        con.execute(decoy)
        state = SQLiteStorageBackend._classify(object.__new__(SQLiteStorageBackend), con)
    assert state.kind == ("refuse" if deficient_main else "legacy"), state


# ── 19. Revision 7: the content table's row identity (G4-09) ────────────────
# Fourth independent review: the FTS index is external-content with content_rowid='rowid'
# and the three triggers use new.rowid / old.rowid, but revision 6 checked only the column
# set and the key. A column DECLARED rowid hides the real rowid (SQLite resolves the name to
# the column: NULL, or repeated values, or a generated value), so the migration (which ran
# its integrity-check on an EMPTY table) was certified and later writes made the index wrong:
# with `rowid INTEGER NOT NULL DEFAULT 1` a search for the second entry returned the first
# entry's content. A WITHOUT ROWID table has no rowid at all: the unmarked case failed inside
# the migration and rolled back, the pre-marked case was certified `current` by verify-only.
def _module_table_db(path, extra=None, without_rowid=False, marked=False, journal_mode="wal"):
    """The module's OWN table definition (_SQL_TABLE), changed in one way. `marked` adds the
    canonical FTS table, the canonical triggers and user_version=1: a database a verify-only
    process would otherwise certify as `current`."""
    sql = ss._SQL_TABLE
    if extra:
        head, tail = sql.rsplit(")", 1)
        sql = head.rstrip() + ",\n    " + extra + "\n)" + tail
    if without_rowid:
        sql = sql.rstrip() + " WITHOUT ROWID"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as con:
        if journal_mode == "wal":
            con.execute("PRAGMA journal_mode=WAL")
        con.execute(sql)
        if marked:
            con.execute(ss._SQL_FTS)
            for name in ("ke_ai", "ke_au", "ke_ad"):
                con.execute(ss._TRIGGER_SQL[name])
            con.execute(f"PRAGMA user_version = {FTS_SCHEMA_VERSION}")
        con.commit()
    return str(path)


_DECLARED_ROWID = [
    ("nullable", "rowid INTEGER"),
    ("not-null-default-1", "rowid INTEGER NOT NULL DEFAULT 1"),
    ("quoted", '"rowid" INTEGER'),
    ("upper-case", "ROWID INTEGER"),
    ("mixed-case", "RowId INTEGER"),
    ("generated-virtual", "rowid INTEGER GENERATED ALWAYS AS (length(entry_id)) VIRTUAL"),
    ("generated-stored", "rowid INTEGER GENERATED ALWAYS AS (length(entry_id)) STORED"),
]


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("marked", [False, True], ids=["unmarked", "marked-current"])
@pytest.mark.parametrize("migrate", [True, False], ids=["migrating", "verify-only"])
@pytest.mark.parametrize("label,declaration", _DECLARED_ROWID, ids=[l for l, _ in _DECLARED_ROWID])
def test_a_declared_rowid_column_is_refused_and_nothing_changes(
        tmp_path, journal_mode, marked, migrate, label, declaration):
    """G4-R6-01 / 02 / 04. Every way of declaring a column that SQLite resolves instead of
    the real rowid, including generated columns (which PRAGMA table_info does not list)."""
    db = _module_table_db(tmp_path / "r.db", extra=declaration, marked=marked,
                          journal_mode=journal_mode)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match="declares a column named rowid"):
        SQLiteStorageBackend(db, migrate=migrate)
    assert snapshot(db) == before


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
@pytest.mark.parametrize("marked", [False, True], ids=["unmarked", "marked-current"])
@pytest.mark.parametrize("migrate", [True, False], ids=["migrating", "verify-only"])
def test_a_without_rowid_table_is_refused_and_nothing_changes(tmp_path, journal_mode, marked, migrate):
    """G4-R6-03 / 04. Unmarked, the migration used to fail late and roll back
    (FtsMigrationFailedError); pre-marked, verify-only certified it `current` and the first
    write then failed with 'no such column: old.rowid'. Both are now refused up front."""
    db = _module_table_db(tmp_path / "w.db", without_rowid=True, marked=marked,
                          journal_mode=journal_mode)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match="has no rowid") as info:
        SQLiteStorageBackend(db, migrate=migrate)
    assert "no such column" in str(info.value)             # the engine's own words are kept
    assert snapshot(db) == before


@pytest.mark.parametrize("column", ["access_count", "confidence", "importance", "created_at"])
def test_a_required_column_declared_as_a_generated_column_still_counts_as_missing(tmp_path, column):
    """table_info omits generated columns, table_xinfo lists them. The check uses xinfo to
    SEE a generated rowid but counts only ordinary columns (hidden = 0) as present: the
    module's INSERT cannot write to a generated column, so it must stay refused."""
    sql = re.sub(rf"(?m)^(\s+){column}\b[^,\n]*", rf"\1{column} REAL GENERATED ALWAYS AS (0) VIRTUAL",
                 ss._SQL_TABLE, count=1)
    assert "GENERATED ALWAYS" in sql
    db = str(tmp_path / "g.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute(sql)
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match=f"lacks required column.*{column}"):
        SQLiteStorageBackend(db)
    assert snapshot(db) == before


@pytest.mark.parametrize("extra", [None, "operator_note TEXT", "oid INTEGER", "_rowid_ INTEGER"],
                         ids=["modules-own-table", "nullable-extra", "oid-column", "_rowid_-column"])
def test_fts_stays_consistent_through_writes_updates_and_deletes_on_every_accepted_table(tmp_path, extra):
    """G4-R6-05. Tables the classifier accepts must keep the index true to the content:
    every entry is found by its own word and returns its own content (not another's), an
    update replaces the old words, a delete removes them, and the FTS5 integrity-check
    (rank=1) passes. `oid` and `_rowid_` are NOT shadowing the name `rowid`, so they are
    accepted: only the declared name `rowid` hides the real rowid."""
    import asyncio
    db = _module_table_db(tmp_path / "v.db", extra=extra)
    backend = SQLiteStorageBackend(db)
    assert backend.schema_outcome == "migrated"

    def hits(word):
        with closing(sqlite3.connect(db)) as con:
            return con.execute("SELECT content FROM knowledge_entries_fts "
                               "WHERE knowledge_entries_fts MATCH ?", (word,)).fetchall()

    async def work():
        for i in range(6):
            await backend.write(_entry(f"e{i}", f"xqzword{i} body"))
        await backend.write(_entry("e1", "xqzchanged1 body"))      # upsert -> update trigger
        await backend.update("e2", {"summary": "xqzsummary2"})
        assert await backend.delete("e4")
        assert await backend.delete("e5")
        # The backend's own retrieval path (search_text joins ke.rowid = fts.rowid, read is
        # by entry_id): each live entry is found by its own word and is returned as itself.
        for i, word in ((0, "xqzword0"), (1, "xqzchanged1"), (2, "xqzsummary2"), (3, "xqzword3")):
            assert [h.entry_id for h in await backend.search_text(word)] == [f"e{i}"]
        assert (await backend.read("e1")).content == "xqzchanged1 body"
        assert (await backend.read("e3")).content == "xqzword3 body"
        for gone in ("xqzword1", "xqzword4", "xqzword5"):
            assert await backend.search_text(gone) == []
        assert await backend.read("e4") is None
    asyncio.run(work())

    assert hits("xqzword0") == [("xqzword0 body",)]
    assert hits("xqzword3") == [("xqzword3 body",)]
    assert hits("xqzchanged1") == [("xqzchanged1 body",)]
    assert hits("xqzword1") == []                                   # replaced by the update
    assert hits("xqzword4") == [] and hits("xqzword5") == []        # deleted
    assert hits("xqzsummary2") == [("xqzword2 body",)]
    assert_clean(db)


def test_limit_extra_columns_are_not_certified_for_write_compatibility(tmp_path):
    """G4-R6-06, a KNOWN LIMIT pinned on purpose (like test_s5_...): extra columns are
    allowed, and the classifier does not examine their constraints. A NOT NULL column with
    no default (and equally a CHECK, UNIQUE or foreign key) is accepted and the module's own
    write then fails. This test records the boundary of D-10 so that changing it is a
    conscious act; it is not an endorsement."""
    import asyncio
    db = _module_table_db(tmp_path / "n.db", extra="operator_note TEXT NOT NULL")
    backend = SQLiteStorageBackend(db)
    assert backend.schema_outcome == "migrated"
    with pytest.raises(sqlite3.IntegrityError, match="operator_note"):
        asyncio.run(backend.write(_entry("e0", "hello")))


@pytest.mark.parametrize("main_without_rowid", [True, False], ids=["main-without-rowid", "main-ordinary"])
def test_the_rowid_probe_reads_the_main_schema_only(tmp_path, main_without_rowid):
    """A TEMP table of the same name wins an unqualified lookup. The probe and the column
    read are qualified with main, so a TEMP decoy neither hides a WITHOUT ROWID main table
    nor makes an ordinary one look WITHOUT ROWID."""
    db = _module_table_db(tmp_path / "t.db", without_rowid=main_without_rowid)
    decoy = ("CREATE TEMP TABLE knowledge_entries (entry_id TEXT PRIMARY KEY, x TEXT)"
             if main_without_rowid else
             "CREATE TEMP TABLE knowledge_entries (entry_id TEXT PRIMARY KEY, x TEXT) WITHOUT ROWID")
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        con.execute(decoy)
        state = SQLiteStorageBackend._classify(object.__new__(SQLiteStorageBackend), con)
    assert state.kind == ("refuse" if main_without_rowid else "legacy"), state


class _ProbeRaises:
    """A connection that forwards everything except the rowid probe, which raises `exc`."""
    def __init__(self, real, exc):
        self.real, self.exc = real, exc

    def execute(self, sql, *args):
        if sql.lstrip().upper().startswith("SELECT ROWID"):
            raise self.exc
        return self.real.execute(sql, *args)


@pytest.mark.parametrize("code, name, message", [
    (5, "SQLITE_BUSY", "database is locked"),
    (517, "SQLITE_BUSY_SNAPSHOT", "no such column: rowid"),         # a lying message
    (6, "SQLITE_LOCKED", "database table is locked"),
    (10, "SQLITE_IOERR", "disk I/O error"),
    (14, "SQLITE_CANTOPEN", "unable to open database file"),
    (267, "SQLITE_CORRUPT_VTAB", "no such column: rowid"),          # a lying message
    (257, "SQLITE_ERROR_MISSING_COLLSEQ", "no such column: rowid"),  # extended code, right words
    (513, "SQLITE_ERROR_RETRY", "no such column: rowid"),            # extended code, right words
    (1, "SQLITE_ERROR", "anything"),                                 # generic code, other words (0013)
    (1, "SQLITE_ERROR", "no such table: main.knowledge_entries"),    # generic code, a dropped table (0013)
    (1, "SQLITE_ERROR", "no such column: worker_id"),                # generic code, another column (0013)
])
def test_a_probe_that_fails_for_another_reason_is_raised_never_reported_as_a_schema_fact(tmp_path, code, name, message):
    """'An unsuccessful verification is never evidence of ...': the rowid is taken to be absent
    only for SQLITE_ERROR (1) WITH the exact message "no such column: rowid"; everything else
    (lock, I/O, corruption, an extended code, the generic code with other words) propagates
    unchanged."""
    db = _module_table_db(tmp_path / "p.db")
    exc = _synthetic(code, name, message)
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        with pytest.raises(sqlite3.Error) as info:
            SQLiteStorageBackend._content_table_problem(_ProbeRaises(con, exc))
    assert info.value is exc


def test_a_probe_error_with_the_generic_code_is_a_refusal_and_keeps_the_engine_text(tmp_path):
    db = _module_table_db(tmp_path / "p.db")
    exc = _synthetic(1, "SQLITE_ERROR", "no such column: rowid")
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        problem = SQLiteStorageBackend._content_table_problem(_ProbeRaises(con, exc))
    assert "has no rowid" in problem and "no such column: rowid" in problem


_MISSING_ROWID = "no such column: rowid"


@pytest.mark.parametrize("code, message, expected", [
    (1, _MISSING_ROWID, True),                                      # the probe's own failure
    (1, "anything", False),                                         # generic code alone proves nothing (0013)
    (1, "no such table: main.knowledge_entries", False),            # a table dropped under us (0013)
    (1, "no such column: worker_id", False),                        # another column is missing
    (1, "no such column: rowid2", False), (1, "no such column: main.rowid", False),
    (1, "No such column: rowid", False), (1, "no such column: ROWID", False),
    (1, _MISSING_ROWID + " ", False), (1, " " + _MISSING_ROWID, False), (1, "", False),
    (257, _MISSING_ROWID, False),    # SQLITE_ERROR_MISSING_COLLSEQ: another condition
    (513, _MISSING_ROWID, False),    # SQLITE_ERROR_RETRY
    (5, _MISSING_ROWID, False), (6, _MISSING_ROWID, False),
    (10, _MISSING_ROWID, False), (11, _MISSING_ROWID, False),
    (14, _MISSING_ROWID, False), (267, _MISSING_ROWID, False),
    (5, "database is locked", False), (10, "disk I/O error", False),
    (11, "database disk image is malformed", False),
    (None, _MISSING_ROWID, True),                                   # no code: the exact message decides
    (None, "database is locked", False), (None, "anything", False),
    (None, "no such table: main.knowledge_entries", False), (None, "no such column: worker_id", False),
    (None, "No such column: rowid", False),
])
def test_missing_rowid_needs_the_exact_code_and_the_exact_message(code, message, expected):
    """0013. SQLITE_ERROR (1) is SQLite's generic code, so it is necessary but never sufficient:
    with a code, BOTH exactly 1 AND the exact message "no such column: rowid" are required;
    without a code the exact message alone decides. (Revision 7 returned True for
    (1, "anything"), and the previous version of this test pinned that.)"""
    exc = sqlite3.OperationalError(message)
    if code is not None:
        exc.sqlite_errorcode = code
    elif hasattr(exc, "sqlite_errorcode"):
        del exc.sqlite_errorcode
    assert ss._is_no_such_column(exc) is expected


# ── 20. Revision 7.1: identifiers are folded the way SQLite folds them ───────────────────
# str.lower() folds U+212A KELVIN SIGN to "k"; SQLite compares identifiers case-insensitively
# for the ASCII letters only. A required column spelled with the sign looked present to the
# check and was invisible to SQLite, so the marker certified a database the module's own
# write() cannot use (found in self-review of revision 7, not by the reviewer).
_KELVIN = "\u212a"


def test_identifier_folding_is_ascii_only_like_sqlites():
    fold = ss._fold_identifier
    assert fold("Entry_ID") == "entry_id" and fold("ROWID") == "rowid" and fold("W0rker_ID_2") == "w0rker_id_2"
    assert fold("ABCDEFGHIJKLMNOPQRSTUVWXYZ") == "abcdefghijklmnopqrstuvwxyz"      # the whole alphabet
    for name in ("worker_id", "workflow_id", "entry_id", "rowid", *ss._REQUIRED_COLUMNS):
        assert fold(name) == name.lower() == fold(name.upper())      # ASCII names: same as lower()
    spelled = f"wor{_KELVIN}er_id"
    assert spelled.lower() == "worker_id"                            # why str.lower() was wrong
    assert fold(spelled) == spelled != "worker_id"                   # SQLite's view: a different name
    assert fold("\u0130") == "\u0130" and fold("\u00c9") == "\u00c9"   # nothing outside A-Z is touched
    assert fold(fold("WorKer_ID")) == fold("WorKer_ID")


@pytest.mark.parametrize("column", [c for c in ss._REQUIRED_COLUMNS if "k" in c])
@pytest.mark.parametrize("marked", [False, True], ids=["unmarked", "marked-current"])
@pytest.mark.parametrize("migrate", [True, False], ids=["migrating", "verify-only"])
def test_a_required_column_spelled_with_a_kelvin_sign_counts_as_missing(tmp_path, column, marked, migrate):
    spelled = column.replace("k", _KELVIN, 1)
    sql = ss._SQL_TABLE.replace(column, spelled, 1)
    assert spelled in sql
    db = str(tmp_path / "k.db")
    with closing(sqlite3.connect(db)) as con:
        con.execute(sql)
        # The premise: SQLite cannot resolve the plain name against that spelling.
        with pytest.raises(sqlite3.OperationalError, match="no such column"):
            con.execute(f"SELECT {column} FROM knowledge_entries LIMIT 0")
        if marked:
            con.execute(ss._SQL_FTS)
            for name in ("ke_ai", "ke_au", "ke_ad"):
                con.execute(ss._TRIGGER_SQL[name])
            con.execute(f"PRAGMA user_version = {FTS_SCHEMA_VERSION}")
        con.commit()
    before = snapshot(db)
    with pytest.raises(FtsSchemaRefusedError, match=f"lacks required column.*{column}"):
        SQLiteStorageBackend(db, migrate=migrate)
    assert snapshot(db) == before


# ── 21. Corrective order 0013: only the probe's own failure is a missing rowid ───────────
# SQLITE_ERROR (1) is SQLite's generic code. "no such table" shares it, so a table dropped by
# another connection between the column read and the rowid probe used to be reported as a
# WITHOUT ROWID refusal. The exact code AND the exact message are now required.

class _DropBeforeProbe:
    """Forwards everything to a real connection, except that a SECOND real connection drops the
    content table immediately before the rowid probe runs (once). Deterministic: no thread,
    no timing."""
    def __init__(self, real, path):
        self.real, self.path, self.dropped = real, path, False

    def execute(self, sql, *args):
        if sql.lstrip().upper().startswith("SELECT ROWID") and not self.dropped:
            with closing(sqlite3.connect(self.path)) as other:
                other.execute("DROP TABLE knowledge_entries")
                other.commit()
            self.dropped = True
        return self.real.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self.real, name)


def test_the_real_engine_reports_the_exact_text_and_code_the_classifier_matches(tmp_path):
    """The premise, on whichever engine runs this: the genuine WITHOUT ROWID failure is code 1
    with exactly "no such column: rowid" and is recognised; a real missing column, a real
    missing table and a real syntax error also carry code 1 and are not."""
    db = _module_table_db(tmp_path / "w.db", without_rowid=True)
    with closing(sqlite3.connect(db)) as con:
        with pytest.raises(sqlite3.OperationalError) as genuine:
            con.execute("SELECT rowid FROM main.knowledge_entries LIMIT 0")
        assert str(genuine.value) == ss._MISSING_ROWID_MESSAGE == "no such column: rowid"
        assert genuine.value.sqlite_errorcode == 1
        assert ss._is_no_such_column(genuine.value)
        for sql, words in (("SELECT no_such_col FROM main.knowledge_entries LIMIT 0", "no such column: no_such_col"),
                           ("SELECT rowid FROM main.no_such_table LIMIT 0", "no such table: main.no_such_table"),
                           ("SELECT rowid FRMO main.knowledge_entries", "syntax error")):
            with pytest.raises(sqlite3.OperationalError, match=words) as other:
                con.execute(sql)
            assert other.value.sqlite_errorcode == 1, sql          # the same generic code ...
            assert not ss._is_no_such_column(other.value), sql    # ... and still not a missing rowid


@pytest.mark.parametrize("message, refused", [
    (_MISSING_ROWID, True),
    ("no such table: main.knowledge_entries", False), ("no such column: worker_id", False),
    ("anything", False), ("database is locked", False), ("No such column: rowid", False),
])
def test_without_a_result_code_only_the_exact_missing_rowid_message_is_a_refusal(tmp_path, message, refused):
    db = _module_table_db(tmp_path / "n.db")
    exc = sqlite3.OperationalError(message)
    if hasattr(exc, "sqlite_errorcode"):
        del exc.sqlite_errorcode
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        if refused:
            problem = SQLiteStorageBackend._content_table_problem(_ProbeRaises(con, exc))
            assert "has no rowid" in problem and _MISSING_ROWID in problem
        else:
            with pytest.raises(sqlite3.OperationalError) as info:
                SQLiteStorageBackend._content_table_problem(_ProbeRaises(con, exc))
            assert info.value is exc


@pytest.mark.parametrize("journal_mode", ["wal", "delete"])
def test_a_table_dropped_by_another_connection_before_the_probe_propagates_the_real_error(tmp_path, journal_mode):
    """The schema-change regression: a second connection drops the content table immediately
    before the rowid probe. The ACTUAL SQLite exception propagates; it is not turned into a
    missing-rowid verdict."""
    db = _module_table_db(tmp_path / "d.db", journal_mode=journal_mode)
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        conn = _DropBeforeProbe(con, db)
        with pytest.raises(sqlite3.OperationalError) as info:
            SQLiteStorageBackend._content_table_problem(conn)
    exc = info.value
    assert conn.dropped                                                 # the drop really happened first
    assert type(exc) is sqlite3.OperationalError                        # not a schema refusal
    assert str(exc) == "no such table: main.knowledge_entries"          # the engine's own words
    assert exc.sqlite_errorcode == 1                                    # the premise: code 1 could not tell it apart
    assert not ss._is_no_such_column(exc)


@pytest.mark.parametrize("migrate", [False, True], ids=["verify-only", "migrating"])
def test_a_table_dropped_before_the_probe_is_not_a_schema_refusal_at_construction(tmp_path, monkeypatch, migrate):
    """The same race through the constructor (both the verify-only path and the migrating
    process's lock-free first read). The real error reaches the caller, and the constructor
    itself changed nothing: the database equals a twin that only had the table dropped."""
    db, twin = str(tmp_path / "c.db"), str(tmp_path / "twin.db")
    SQLiteStorageBackend(db)
    SQLiteStorageBackend(twin)
    with closing(sqlite3.connect(twin)) as con:                         # what the other connection alone does
        con.execute("DROP TABLE knowledge_entries")
        con.commit()
    proxies = []
    real_connect = SQLiteStorageBackend._connect

    def connect(self):
        proxies.append(_DropBeforeProbe(real_connect(self), db))
        return proxies[-1]

    monkeypatch.setattr(SQLiteStorageBackend, "_connect", connect)
    with pytest.raises(sqlite3.OperationalError) as info:
        SQLiteStorageBackend(db, migrate=migrate)
    assert type(info.value) is sqlite3.OperationalError and not isinstance(info.value, FtsSchemaError)
    assert str(info.value) == "no such table: main.knowledge_entries"
    assert proxies and proxies[0].dropped
    assert snapshot(db) == snapshot(twin)
