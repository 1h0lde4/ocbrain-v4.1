"""
core/context.py — V2.1: WAL journal mode + in-memory context cache.
WAL mode: 3-5× faster concurrent reads.
Memory cache: format_for_prompt() returns cached string for same session turn.
"""
import json
import logging
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


def _runtime_root() -> Path:
    """Return a persistent, writable root for runtime state (see core/config.py)."""
    if getattr(sys, "frozen", False):
        home = str(Path.home())
        if sys.platform.startswith("win"):
            base = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
            return Path(os.path.join(base, "OCBrain"))
        if sys.platform == "darwin":
            return Path(os.path.join(home, "Library", "Application Support", "OCBrain"))
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        return Path(os.path.join(base, "ocbrain"))
    return Path(__file__).resolve().parent.parent


DB_PATH = _runtime_root() / "data" / "context.sqlite"


class Turn:
    __slots__ = ("id", "timestamp", "query", "modules_used", "answer")

    def __init__(self, id, timestamp, query, modules_used, answer):
        self.id           = id
        self.timestamp    = timestamp
        self.query        = query
        self.modules_used = modules_used
        self.answer       = answer


class ContextMemory:
    def __init__(self):
        self._lock = threading.RLock()
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        # A rollback failure makes this connection unsafe to reuse. Store only
        # a constant status, not raw SQLite diagnostics.
        self._connection_error: Optional[str] = None

        # V2.1 FIX: WAL mode — 3-5× faster for concurrent reads
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA cache_size=10000")
        self._conn.execute("PRAGMA temp_store=MEMORY")
        self._conn.commit()

        self._init_db()

        # V2.1 FIX: in-memory prompt cache
        # CTX-SCOPE-001: keyed by (n, scope), not just n -- otherwise one
        # scope's cached formatted string would be served back to a
        # different scope requesting the same n.
        self._prompt_cache: dict[tuple, str] = {}   # (n, scope) → formatted string
        self._prompt_cache_turn: int = -1          # last turn id when cache was built
        self._turns_cache_dirty: bool = True

        # CTX-SCOPE-001: both keyed by scope (default '' -- the same
        # legacy/shared bucket save() already uses), not a single
        # process-global value. Previously `self.long_term_memories` and
        # `self._long_term_memories_string` were flat singleton fields
        # that every scope's format_for_prompt() call read unconditionally
        # -- a live leak worse than the turns-table gap this finding was
        # originally opened for, since even a caller passing a real scope
        # to format_for_prompt() still inherited whatever the *last*
        # caller of either setter had written, regardless of scope. See
        # set_long_term_memories_string()'s docstring for the full
        # rationale; both setters feed the same injection point in
        # format_for_prompt() and must carry the same isolation guarantee
        # turns already has.
        self._long_term_memories_by_scope: dict[str, list[dict]] = {}
        self._long_term_memories_string_by_scope: dict[str, str] = {}

    def set_long_term_memories(self, memories: list[dict], scope: str = ""):
        """CTX-SCOPE-001: stored under `scope` (default '' -- save()'s own
        legacy/shared bucket), not a single process-global list. See
        set_long_term_memories_string()'s docstring for the full
        rationale -- this setter feeds the same format_for_prompt()
        injection point and must carry the same isolation guarantee."""
        self._long_term_memories_by_scope[scope] = memories
        self._long_term_memories_string_by_scope[scope] = ""
        self._turns_cache_dirty = True
        self._prompt_cache.clear()

    def _require_connection(self) -> sqlite3.Connection:
        """Return the live connection or fail closed after rollback failure."""
        if self._conn is None:
            reason = self._connection_error or "unavailable"
            raise sqlite3.ProgrammingError(f"ContextMemory connection {reason}")
        return self._conn

    def _init_db(self):
        with self._lock:
            conn = self._require_connection()
            cur = conn.cursor()
            cur.executescript("""
                CREATE TABLE IF NOT EXISTS turns (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp    REAL    NOT NULL,
                    query        TEXT    NOT NULL,
                    modules_used TEXT    NOT NULL,
                    answer       TEXT    NOT NULL,
                    scope        TEXT    NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS entities (
                    id      INTEGER PRIMARY KEY AUTOINCREMENT,
                    turn_id INTEGER NOT NULL,
                    type    TEXT    NOT NULL,
                    value   TEXT    NOT NULL,
                    FOREIGN KEY(turn_id) REFERENCES turns(id)
                );
                CREATE TABLE IF NOT EXISTS preferences (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                INSERT OR IGNORE INTO schema_meta VALUES ('schema_version','2');
            """)
            # CTX-SCOPE-001 migration: CREATE TABLE IF NOT EXISTS above does
            # not alter a `turns` table that already exists from before the
            # `scope` column was added. Add it explicitly for pre-existing
            # installations; existing rows get the same '' default new rows
            # get, so nothing existing changes scope retroactively.
            existing_cols = {row[1] for row in cur.execute("PRAGMA table_info(turns)").fetchall()}
            if "scope" not in existing_cols:
                cur.execute("ALTER TABLE turns ADD COLUMN scope TEXT NOT NULL DEFAULT ''")
            conn.commit()

    def save(self, query: str, modules_used: list[str], answer: str,
             entities: Optional[dict] = None, scope: str = ""):
        """CTX-SCOPE-001: `scope` identifies which caller/task/session this
        turn belongs to, so a caller with a genuinely different scope can
        be excluded from it at read time (see last_n()/format_for_prompt()).
        Defaults to '' -- unchanged behavior for any caller that does not
        yet pass one; opting into isolation is per-caller, not automatic,
        since some callers legitimately want shared continuity within a
        single ongoing session (see tests/test_context.py) and this
        method has no way to know which case it's in on its own.
        """
        from .privacy import privacy
        if not privacy.can_save_history():
            return
        with self._lock:
            conn = self._require_connection()
            try:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO turns (timestamp, query, modules_used, answer, scope) "
                    "VALUES (?,?,?,?,?)",
                    (time.time(), query, json.dumps(modules_used), answer, scope),
                )
                turn_id = cur.lastrowid
                if entities:
                    for etype, values in entities.items():
                        vals = values if isinstance(values, list) else [values]
                        for v in vals:
                            cur.execute(
                                "INSERT INTO entities (turn_id, type, value) VALUES (?,?,?)",
                                (turn_id, etype, str(v)),
                            )
                conn.commit()
            except BaseException:
                # Preserve the primary exception and traceback. If rollback
                # fails, the transaction state is unknown; disable the connection.
                try:
                    conn.rollback()
                except BaseException as rollback_exc:
                    log.warning(
                        "[ContextMemory] Rollback failed after save error "
                        "(error_type=%s)",
                        type(rollback_exc).__name__,
                    )
                    self._connection_error = "disabled after rollback failure"
                    self._conn = None
                    try:
                        conn.close()
                    except BaseException as close_exc:
                        log.warning(
                            "[ContextMemory] Connection close failed after "
                            "rollback failure (error_type=%s)",
                            type(close_exc).__name__,
                        )
                raise

            # Invalidate caches on write only after commit succeeds
            self._turns_cache_dirty = True
            self._prompt_cache.clear()
            self._prompt_cache_turn = turn_id

    def last_n(self, n: int = 10, scope: Optional[str] = None) -> list[Turn]:
        """scope=None (default): unfiltered, matching every prior release's
        behavior exactly -- not a security boundary on its own. Pass an
        explicit scope to restrict results to turns saved with that same
        scope (CTX-SCOPE-001)."""
        with self._lock:
            conn = self._require_connection()
            cur = conn.cursor()
            if scope is None:
                cur.execute(
                    "SELECT id, timestamp, query, modules_used, answer "
                    "FROM turns ORDER BY id DESC LIMIT ?", (n,)
                )
            else:
                cur.execute(
                    "SELECT id, timestamp, query, modules_used, answer "
                    "FROM turns WHERE scope=? ORDER BY id DESC LIMIT ?", (scope, n),
                )
            rows = cur.fetchall()
        return [
            Turn(r[0], r[1], r[2], json.loads(r[3]), r[4])
            for r in reversed(rows)
        ]

    def get_entity(self, etype: str, limit: int = 5) -> list[str]:
        with self._lock:
            conn = self._require_connection()
            cur = conn.cursor()
            cur.execute(
                "SELECT value FROM entities WHERE type=? "
                "ORDER BY id DESC LIMIT ?", (etype, limit)
            )
            return [r[0] for r in cur.fetchall()]

    def boost_module(self, module_name: str, recent_turns: int = 3,
                      scope: Optional[str] = None) -> float:
        """CTX-SCOPE-001: scope=None matches last_n()/format_for_prompt()'s
        own convention -- unfiltered, exact prior behavior for any caller
        that doesn't pass one. Pass an explicit scope to restrict the
        recency check to that scope's own turns; otherwise a module's
        recent popularity with ANY caller system-wide silently boosts
        THIS caller's classification confidence for it, leaking a signal
        derived from another execution's activity."""
        for t in self.last_n(recent_turns, scope=scope):
            if module_name in t.modules_used:
                return 0.1
        return 0.0

    def set_long_term_memories_string(self, context_string: str, scope: str = ""):
        """Sets the pre-formatted long-term memory string (Phase 5).

        CTX-SCOPE-001: the stored value is associated with `scope`
        (default '' -- the same legacy/shared bucket save() already uses),
        not written to a single process-wide singleton string.
        format_for_prompt(scope=X) retrieves only what was stored under
        scope=X; an unrelated scope gets nothing from this call -- the
        same guarantee last_n()/the turns table already had. Previously
        this mutated one shared attribute injected into every caller's
        prompt unconditionally, regardless of what scope (if any) that
        caller passed to format_for_prompt() -- a real, live leak, and a
        worse one than the turns-table gap this finding was originally
        opened for, since even a caller doing everything else right still
        inherited whichever execution last called this setter.
        """
        self._long_term_memories_string_by_scope[scope] = context_string
        self._long_term_memories_by_scope[scope] = []
        self._turns_cache_dirty = True
        self._prompt_cache.clear()

    def format_for_prompt(self, n: int = 5, scope: Optional[str] = None) -> str:
        """
        V2.1: cached — returns the same string until a new turn is saved.
        Avoids a DB round-trip on every query in the same session.

        scope=None (default): unfiltered, matching every prior release's
        behavior exactly. Pass an explicit scope to restrict the "RECENT
        CONVERSATION" section to turns saved with that same scope
        (CTX-SCOPE-001) -- otherwise this section is the most recent N
        interactions system-wide, regardless of who produced them.
        """
        with self._lock:
            # Validate store health even before returning a cached prompt.
            self._require_connection()
            cache_key = (n, scope)
            if cache_key in self._prompt_cache and not self._turns_cache_dirty:
                return self._prompt_cache[cache_key]

            lines = []

            # 1. Long-Term Memory Injection (Phase 3/5)
            # CTX-SCOPE-001: looked up per-scope -- see
            # set_long_term_memories_string()'s docstring. scope=None (no
            # filter requested) falls back to the '' legacy/shared bucket
            # specifically for this sub-feature: unlike turns, which can be
            # meaningfully unioned across every scope at once (that's what
            # last_n(scope=None) already does below), there is no coherent
            # meaning to "the combined long-term-memory string of several
            # unrelated scopes." The one sensible reading of "no scope
            # requested" here is "the shared bucket every unmodified caller
            # already writes to on the setter side" -- which is also
            # exactly what preserves prior behavior for any caller not yet
            # updated on either side. A caller that DOES pass an explicit
            # scope only ever sees what was stored under that exact scope.
            lt_key = scope if scope is not None else ""
            lt_string = self._long_term_memories_string_by_scope.get(lt_key, "")
            lt_memories = self._long_term_memories_by_scope.get(lt_key, [])
            if lt_string:
                lines.append(lt_string)
                lines.append("")
            elif lt_memories:
                lines.append("### RELEVANT KNOWLEDGE")
                for mem in lt_memories:
                    lines.append(f"- {mem.get('summary', mem.get('fact'))}")
                lines.append("")

            # 2. Short-Term History
            turns = self.last_n(n, scope=scope)
            if turns:
                lines.append("### RECENT CONVERSATION")
                for t in turns:
                    lines.append(f"User: {t.query}")
                    lines.append(f"Assistant: {t.answer}")
            
            result = "\n".join(lines)
            self._prompt_cache[cache_key] = result
            self._turns_cache_dirty = False
            return result


context_memory = ContextMemory()
