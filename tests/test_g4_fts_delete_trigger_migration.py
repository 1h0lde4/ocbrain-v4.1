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

Every test goes through the real constructor, not a standalone SQL probe.
Platform independence: tmp_path only, no POSIX-only calls; child processes use
sys.executable and os._exit / Popen.kill, which exist on Windows and Linux.
"""
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

import pytest

from core.memory.backends import sqlite_storage as ss
from core.memory.backends.sqlite_storage import (
    FTS_SCHEMA_VERSION,
    FtsMigrationFailedError,
    FtsMigrationRequiredError,
    FtsSchemaRefusedError,
    SQLiteStorageBackend,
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
                   user_version=0):
    """A database exactly as the shipped code left it: legacy ke_ad (unless
    overridden), rows inserted and some deleted with the triggers in place."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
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


def _rank1_supported():
    return sqlite3.sqlite_version_info >= ss._RANK1_MIN_SQLITE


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


def snapshot(path):
    """Everything FTS-related that a failed or refused run must leave exactly
    as it was: schema text, marker, content rows and the FTS shadow tables."""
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


@pytest.mark.parametrize("point", ["F0", "F1", "F2", "F3"])
def test_failure_before_commit_leaves_the_exact_pre_state_and_a_retry_converges(tmp_path, monkeypatch, point):
    db = make_legacy_db(tmp_path / "legacy.db")
    pre = snapshot(db)
    with monkeypatch.context() as m:
        _inject(m, point)
        with pytest.raises(FtsMigrationFailedError, match="rolled back"):
            SQLiteStorageBackend(db)
    assert snapshot(db) == pre                                    # trigger text, rows, shadow tables, marker
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"  # retry converges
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


@pytest.mark.parametrize("point", ["F0", "F1", "F2", "F3", "F4"])
def test_hard_process_exit_at_each_point_leaves_a_complete_pre_or_post_state(tmp_path, point):
    db = make_legacy_db(tmp_path / "legacy.db")
    pre = snapshot(db)
    proc = subprocess.run([sys.executable, "-c", _HARD_EXIT_CHILD, str(REPO_ROOT), point, db],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 9, (proc.returncode, proc.stderr[-500:])
    if point == "F4":
        assert snapshot(db)["user_version"] == FTS_SCHEMA_VERSION
        assert_clean(db)
    else:
        assert snapshot(db) == pre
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


def test_verification_falls_back_when_rank1_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(ss, "_RANK1_MIN_SQLITE", (99, 0, 0))
    db = make_legacy_db(tmp_path / "legacy.db")
    assert SQLiteStorageBackend(db).schema_outcome == "migrated"
    assert_clean(db)
    # negative control: the independent rowid comparison alone catches ghosts
    ghosted = make_legacy_db(tmp_path / "ghosted.db")
    probe = SQLiteStorageBackend.__new__(SQLiteStorageBackend)
    with closing(sqlite3.connect(ghosted)) as con:
        with pytest.raises(FtsMigrationFailedError, match="ghost rowids"):
            probe._verify_index(con)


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
    first), and it exposes one thing this change did not touch: on a brand-new
    file, ``PRAGMA journal_mode=WAL`` -- the first statement of _connect() --
    can raise "database is locked" without waiting for the busy timeout
    (observed in 2 of 75 simultaneous first starts). That failure is explicit
    and happens before any schema step, so nothing is half-done. What must hold
    is: no process initialises twice, the only failure is that one, and the
    database ends clean."""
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
    for r in results:
        if "error" in r:                     # the one tolerated pre-protocol failure
            assert (r["error"], r["origin"]) == ("OperationalError", "_connect"), r
            assert "database is locked" in r["msg"], r
    outcomes = [r.get("outcome") for r in results]
    assert outcomes.count("initialised") <= 1, outcomes
    assert all(o in (None, "initialised", "current") for o in outcomes), outcomes
    final = SQLiteStorageBackend(db).schema_outcome      # whoever failed can simply start again
    assert final in ("initialised", "current")
    assert outcomes.count("initialised") + (final == "initialised") == 1
    assert_clean(db)


@pytest.mark.parametrize("state, version", [("newer", FTS_SCHEMA_VERSION + 6), ("malformed", -3)])
def test_composition_root_fails_closed_on_a_refused_state(tmp_path, state, version):
    """core.memory.assembly builds the shared UnifiedMemory at import time, i.e.
    at the composition root. A refused database must stop that import with the
    explicit error and leave the database exactly as it was -- nothing on the
    way catches it and carries on with a degraded memory."""
    db = make_legacy_db(tmp_path / ".data" / "memory" / "unified.db", user_version=version)
    before = snapshot(db)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import core.memory.assembly")
    proc = subprocess.run([sys.executable, "-I", "-c", code, str(REPO_ROOT)], cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode != 0, "startup must not succeed on a refused database"
    assert "FtsSchemaRefusedError" in proc.stderr, proc.stderr[-800:]
    assert snapshot(db) == before
