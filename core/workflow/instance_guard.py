"""core/workflow/instance_guard.py -- single-flight guard on a workflow ``instance_id``.

DEBT-028 / ADR-KERNEL-10 (PROPOSED).  ``WorkflowRuntime.execute()`` and
``resume()`` have no instance-level exclusion: two concurrent callers on one
``instance_id`` race on shared execution state.  This module is the guard.

Design (see ADR-KERNEL-10 for the full reasoning and the rejected alternatives):

* The guard is **reject-fast, never queueing**.  A second claimant on a held
  ``instance_id`` gets ``InstanceBusyError`` immediately.  Nothing waits, so
  there is no queue to grow, no lock-ordering to get wrong and no deadlock.
* Its scope is an **explicit deployment setting**, not a guess about the
  deployment (the register's Oct 28 requirement: "the guard must coordinate at
  the actual deployment boundary"):

  ``process``  in-process registry only.  Zero I/O.  Correct while exactly one
               process owns the checkpoint store -- today's deployment.
  ``host``     additionally a durable **lease** in a shared SQLite file, so
               several processes on one host that share a data directory cannot
               both run the same instance.  A holder renews its lease while it
               runs; a crashed holder's lease simply expires.  There is no PID
               liveness probing (``os.kill(pid, 0)`` terminates the process on
               Windows).

Losing a lease is handled by TWO independent mechanisms, because cancellation
alone is cooperative and proves nothing (ADR-KERNEL-10 section 4.4):

* **Enforced stop.**  When the lease is lost the guard calls ``on_lost`` and the
  runtime cancels the *task* running the workflow (not merely a token), then
  waits, bounded, for it to actually end, so "stopped" is observed and not
  assumed.
* **Fencing.**  Every claim carries a ``fencing_token`` drawn from one
  monotonic epoch row, so any later claimant's token is strictly larger.  In
  ``host`` scope the claims live in the EventStream's OWN SQLite database
  (ADR-KERNEL-10, decision D-5), and every protected write -- a checkpoint, a
  committed-node report, an outcome event -- is a single transaction that
  validates the claim and inserts the event together
  (``ClaimHandle.fence()`` -> ``EventStream.append(..., fence=...)``), so a
  takeover cannot land between "check" and "write".  ``ClaimHandle.verify()``
  remains the cheap pre-check and the final guard before a result is returned.
  The local lease deadline is checked first, so a holder stops trusting itself
  *before* anyone else can take over.  An expired lease is never renewed and
  never reported as held: a late heartbeat marks the claim lost.

What neither can do: stop code that cannot be interrupted (a blocking thread
call) or undo an external side effect it already performed; that is DEBT-015
sub-item (7), out of scope.
* ``host`` scope **fails closed**: if exclusivity cannot be established or
  stored, ``ClaimUnavailableError`` is raised and the caller must not run.
* Every error this module raises derives from ``ClaimError``, so the runtime can
  turn all of them into a failed ``WorkflowResult`` and keep its never-raise
  contract (an invalid ``instance_id`` included).
* No state is hidden: the in-process registry holds only instance ids that are
  in flight right now, and an entry is removed on every exit path.

Not a multi-host lock: a lease compares wall clocks, which is sound on one host
and not across hosts.  Cross-host coordination is out of scope (ADR-KERNEL-10).
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
import os
import socket
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager, closing
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import (
    AsyncIterator,
    Awaitable,
    Callable,
    Dict,
    Optional,
    Protocol,
    Set,
    Union,
)

from core.events.fencing import FencedOutError, Fence, FencingUnsupportedError
from core.runtime.paths import STATE_DIR

logger = logging.getLogger("ocbrain.workflow.instance_guard")

# New standalone claim stores use the installation-aware runtime state root.
DEFAULT_CLAIM_DB_PATH = str(STATE_DIR / "events" / "workflow_claims.db")
# The pre-D-5 relative path is retained solely as a migration source so existing
# deployments can find their old standalone claims file.
LEGACY_CLAIM_DB_PATH = ".data/events/workflow_claims.db"
DEFAULT_LEASE_TTL_S = 60.0
MAX_INSTANCE_ID_LEN = 256

# Called once, with a human-readable reason, when exclusivity is lost. It runs
# SYNCHRONOUSLY inside ClaimHandle.mark_lost(), so whatever must happen before the
# holder's next step (cancel a token, cancel a task) cannot be overtaken by it; if
# it returns an awaitable, that is awaited in the background.
OnLost = Callable[[str], Union[None, Awaitable[None]]]


class ClaimScope(str, Enum):
    """Where exclusivity is enforced."""

    PROCESS = "process"
    HOST = "host"


class ClaimError(Exception):
    """Base of every error this module raises; the runtime maps all of them to a failed result."""


class ClaimMigrationError(ClaimError):
    """The legacy standalone claims database cannot be migrated safely (fail closed)."""


class InvalidInstanceIdError(ClaimError, ValueError):
    """``instance_id`` is not a usable identifier (wrong type, empty, oversized, NUL byte)."""


def validate_instance_id(instance_id: object) -> str:
    """Return ``instance_id`` if it is usable as a claim key, else raise ``InvalidInstanceIdError``."""
    if not isinstance(instance_id, str):
        raise InvalidInstanceIdError(
            f"instance_id must be a str, got {type(instance_id).__name__}"
        )
    if not instance_id.strip():
        raise InvalidInstanceIdError("instance_id must be non-empty")
    if len(instance_id) > MAX_INSTANCE_ID_LEN:
        raise InvalidInstanceIdError(
            f"instance_id is too long ({len(instance_id)} > {MAX_INSTANCE_ID_LEN} characters)"
        )
    if "\x00" in instance_id:
        raise InvalidInstanceIdError("instance_id must not contain a NUL character")
    return instance_id


@dataclass(frozen=True)
class ClaimInfo:
    """A durable claim as stored; returned to a loser so the error is specific."""

    holder_id: str
    host: str
    pid: int
    operation: str
    acquired_at: float
    lease_expires_at: float
    fencing_token: int

    def describe(self) -> str:
        return f"{self.operation} by pid {self.pid} on {self.host}"


@dataclass(frozen=True)
class AcquireOutcome:
    """Result of a durable acquire: either a fencing token (taken) or the live holder (busy)."""

    fencing_token: Optional[int] = None
    holder: Optional[ClaimInfo] = None


class InstanceBusyError(ClaimError):
    """Another caller holds this ``instance_id``.  Raised immediately, never after waiting."""

    def __init__(
        self,
        instance_id: str,
        *,
        scope: ClaimScope,
        operation_in_flight: str = "",
        holder: Optional[ClaimInfo] = None,
    ) -> None:
        self.instance_id = instance_id
        self.scope = scope
        self.operation_in_flight = operation_in_flight
        self.holder = holder
        who = holder.describe() if holder is not None else (operation_in_flight or "another caller")
        super().__init__(
            f"workflow instance '{instance_id}' is already in flight ({who}; scope={scope.value})"
        )


class ClaimUnavailableError(ClaimError):
    """``host`` scope could not establish or persist exclusivity -- the caller must not run."""

    def __init__(self, instance_id: str, cause: BaseException) -> None:
        self.instance_id = instance_id
        super().__init__(
            f"cannot establish exclusive claim on workflow instance '{instance_id}': "
            f"{type(cause).__name__}: {cause}"
        )


class ClaimStore(Protocol):
    """Durable claim backend.  All times come from the store's own clock."""

    async def acquire(
        self, instance_id: str, *, holder_id: str, operation: str, ttl_s: float
    ) -> AcquireOutcome:
        """Take the claim (returning its fencing token) or report the live holder."""

    async def renew(
        self, instance_id: str, *, holder_id: str, fencing_token: int, ttl_s: float
    ) -> bool:
        """Extend the lease; ``False`` unless this exact claim (holder AND token) is the
        stored one AND its lease has not yet expired.  An expired lease is never revived:
        a late renewal reports the claim gone, even if nobody has taken it over yet."""

    async def verify(self, instance_id: str, *, holder_id: str, fencing_token: int) -> bool:
        """``True`` iff this exact claim (holder and token) is the stored one and its lease
        has not expired (checked at the store, not only by the holder's local deadline)."""

    async def release(self, instance_id: str, *, holder_id: str) -> None:
        """Drop the claim if (and only if) ``holder_id`` still holds it."""


_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS workflow_instance_claims ("
    " instance_id TEXT PRIMARY KEY,"
    " holder_id TEXT NOT NULL,"
    " host TEXT NOT NULL,"
    " pid INTEGER NOT NULL,"
    " operation TEXT NOT NULL,"
    " acquired_at REAL NOT NULL,"
    " lease_expires_at REAL NOT NULL,"
    " fencing_token INTEGER NOT NULL)",
    # One row, ever: the monotonic epoch every fencing token is drawn from.
    # Bounded storage (unlike a counter per instance_id, which would grow with
    # every execute()), and strictly increasing across ALL claims, so a later
    # claimant of any instance always holds a larger token than an earlier one.
    "CREATE TABLE IF NOT EXISTS workflow_claim_epoch ("
    " id INTEGER PRIMARY KEY CHECK (id = 1),"
    " value INTEGER NOT NULL)",
    "INSERT OR IGNORE INTO workflow_claim_epoch (id, value) VALUES (1, 0)",
)
_COLUMNS = "holder_id, host, pid, operation, acquired_at, lease_expires_at, fencing_token"


class SqliteClaimStore:
    """Lease claims in a small SQLite file shared by every process on the host.

    Every operation opens its own connection and runs in a worker thread
    (``asyncio.to_thread``), so no SQLite call ever blocks the event loop and
    no connection crosses a thread.  Writers are serialised by
    ``BEGIN IMMEDIATE`` plus a busy timeout; acquire is a single transaction,
    so two processes cannot both win.  Expired rows are purged inside the same
    transaction, so crash leftovers do not accumulate.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        *,
        clock: Callable[[], float] = time.time,
        busy_timeout_s: float = 5.0,
    ) -> None:
        if busy_timeout_s <= 0:
            raise ValueError("busy_timeout_s must be > 0")
        if db_path is None:
            db_path = DEFAULT_CLAIM_DB_PATH
        self._db_path = str(db_path)
        self._clock = clock
        self._busy_timeout_s = busy_timeout_s
        self._host = socket.gethostname()
        directory = os.path.dirname(db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with closing(self._connect()) as conn:  # fail at construction, not at first use
            for statement in _SCHEMA:
                conn.execute(statement)

    @property
    def db_path(self) -> str:
        return self._db_path

    @property
    def backend_key(self) -> str:
        """Identity of the database holding the claims (compared with the event store's)."""
        return os.path.normcase(os.path.realpath(self._db_path))

    @classmethod
    def from_event_store(cls, event_store: object, *, busy_timeout_s: float = 5.0) -> "SqliteClaimStore":
        """Claims in the EventStream's OWN database, judged by its clock (D-5).

        This -- not "a path that happens to be equal" -- is how host scope gets atomic
        fencing: the claim tables are created in the events database, and the claim store
        and the event store read one clock, so the fenced INSERT and every claim operation
        agree about "now".  Raises :class:`FencingUnsupportedError` for a store that cannot
        enforce a fence atomically.
        """
        if not getattr(event_store, "supports_fencing", False):
            raise FencingUnsupportedError(
                f"{type(event_store).__name__} cannot enforce a fence atomically; "
                "host scope needs an event store that validates the claim and inserts "
                "the event in one transaction"
            )
        return cls(
            getattr(event_store, "db_path"),
            clock=getattr(event_store, "clock"),
            busy_timeout_s=busy_timeout_s,
        )

    def _connect(self) -> sqlite3.Connection:
        # isolation_level=None: autocommit; transactions are explicit below.
        return sqlite3.connect(self._db_path, timeout=self._busy_timeout_s, isolation_level=None)

    def _acquire_sync(
        self, instance_id: str, holder_id: str, operation: str, ttl_s: float
    ) -> AcquireOutcome:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                now = self._clock()
                conn.execute("DELETE FROM workflow_instance_claims WHERE lease_expires_at <= ?", (now,))
                row = conn.execute(
                    f"SELECT {_COLUMNS} FROM workflow_instance_claims WHERE instance_id = ?",
                    (instance_id,),
                ).fetchone()
                if row is not None:
                    conn.execute("ROLLBACK")
                    return AcquireOutcome(holder=ClaimInfo(*row))
                conn.execute("UPDATE workflow_claim_epoch SET value = value + 1 WHERE id = 1")
                token = conn.execute("SELECT value FROM workflow_claim_epoch WHERE id = 1").fetchone()[0]
                conn.execute(
                    "INSERT INTO workflow_instance_claims "
                    "(instance_id, holder_id, host, pid, operation, acquired_at, lease_expires_at, fencing_token) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (instance_id, holder_id, self._host, os.getpid(), operation, now, now + ttl_s, token),
                )
                conn.execute("COMMIT")
                return AcquireOutcome(fencing_token=token)
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise

    def _renew_sync(
        self, instance_id: str, holder_id: str, fencing_token: int, ttl_s: float
    ) -> bool:
        # The writer reservation is the claim-store serialization boundary.  Acquire it
        # BEFORE reading the clock: a renewal that waits behind another SQLite writer must
        # be judged at the time it actually gets the right to mutate, not at call entry.
        #
        # The conditional UPDATE is the renewal's linearization point.  The post-update
        # clock sample is deliberately taken while the reservation is still held: if the
        # process was suspended between the first sample and the UPDATE, the transaction
        # rolls back rather than committing a renewal whose UPDATE occurred after expiry.
        # Readers which decide authority (verify/fenced append) must use the same writer
        # reservation, so they cannot observe an intermediate uncommitted renewal.
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT lease_expires_at FROM workflow_instance_claims "
                    "WHERE instance_id = ? AND holder_id = ? AND fencing_token = ?",
                    (instance_id, holder_id, fencing_token),
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return False

                expires_at = row[0]
                now = self._clock()
                if expires_at <= now:
                    conn.execute("ROLLBACK")
                    return False

                renewed_until = now + ttl_s
                cur = conn.execute(
                    "UPDATE workflow_instance_claims SET lease_expires_at = ? "
                    "WHERE instance_id = ? AND holder_id = ? AND fencing_token = ? "
                    "AND lease_expires_at = ? AND lease_expires_at > ?",
                    (
                        renewed_until, instance_id, holder_id, fencing_token,
                        expires_at, now,
                    ),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return False

                # Detect suspension/preemption after the pre-update sample.  Expiry is
                # inclusive: equality is already lost under Model A.  Also reject a
                # renewal whose newly assigned TTL elapsed before the transaction reached
                # this check.
                checked_at = self._clock()
                if checked_at >= expires_at or checked_at >= renewed_until:
                    conn.execute("ROLLBACK")
                    return False

                conn.execute("COMMIT")
                return True
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise

    def _verify_sync(self, instance_id: str, holder_id: str, fencing_token: int) -> bool:
        # Verification participates in the same writer serialization order as
        # acquire/renew/release.  Otherwise it can inspect a claim while a writer is
        # changing its authority state, and it can sample time before its row read.
        # Take the reservation first, read the exact claim, then sample the clock.
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT lease_expires_at FROM workflow_instance_claims "
                    "WHERE instance_id = ? AND holder_id = ? AND fencing_token = ?",
                    (instance_id, holder_id, fencing_token),
                ).fetchone()
                held = row is not None and row[0] > self._clock()
                conn.execute("COMMIT")
                return held
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise

    def _release_sync(self, instance_id: str, holder_id: str) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "DELETE FROM workflow_instance_claims WHERE instance_id = ? AND holder_id = ?",
                (instance_id, holder_id),
            )

    async def acquire(
        self, instance_id: str, *, holder_id: str, operation: str, ttl_s: float
    ) -> AcquireOutcome:
        return await asyncio.to_thread(self._acquire_sync, instance_id, holder_id, operation, ttl_s)

    async def renew(
        self, instance_id: str, *, holder_id: str, fencing_token: int, ttl_s: float
    ) -> bool:
        return await asyncio.to_thread(
            self._renew_sync, instance_id, holder_id, fencing_token, ttl_s
        )

    async def verify(self, instance_id: str, *, holder_id: str, fencing_token: int) -> bool:
        return await asyncio.to_thread(self._verify_sync, instance_id, holder_id, fencing_token)

    async def release(self, instance_id: str, *, holder_id: str) -> None:
        await asyncio.to_thread(self._release_sync, instance_id, holder_id)


def migrate_legacy_claim_epoch(store: SqliteClaimStore, legacy_db_path: str) -> Optional[int]:
    """Carry the fencing epoch of the pre-D-5 standalone claims file into ``store``.

    Returns the legacy epoch that was merged, or ``None`` when there is nothing to migrate.

    * The epoch only ever moves UP: the new value is ``max(new, legacy)`` in one
      ``BEGIN IMMEDIATE`` transaction, so it is never reset to zero and a re-run is harmless.
    * It refuses (``ClaimMigrationError``, fail closed) while the legacy file still records an
      UNEXPIRED claim: an old-version process may be running against it, and it would no
      longer coordinate with new ones.  Stop every old host-scope process first.
    * The legacy file is read-only here and is RETAINED, renamed ``*.migrated`` once the new
      epoch has been verified, as an inactive backup.  Nothing is deleted.
    """
    legacy = os.path.abspath(legacy_db_path)
    if not os.path.exists(legacy) or os.path.normcase(os.path.realpath(legacy)) == store.backend_key:
        return None
    uri = Path(legacy).as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=5.0)) as old:
            try:
                row = old.execute("SELECT value FROM workflow_claim_epoch WHERE id = 1").fetchone()
                legacy_epoch = int(row[0]) if row else 0
                live = old.execute(
                    "SELECT COUNT(*) FROM workflow_instance_claims WHERE lease_expires_at > ?",
                    (store._clock(),),
                ).fetchone()[0]
            except sqlite3.OperationalError:
                legacy_epoch, live = 0, 0  # a file from before the epoch table existed
    except sqlite3.Error as exc:
        raise ClaimMigrationError(
            f"legacy claims database '{legacy}' could not be read ({exc}); "
            "refusing to start host scope without carrying its fencing epoch over"
        ) from exc
    if live:
        raise ClaimMigrationError(
            f"legacy claims database '{legacy}' still records {live} unexpired claim(s): an "
            "old-version host-scope process may be running. Stop every old process, then restart."
        )
    with closing(store._connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE workflow_claim_epoch SET value = MAX(value, ?) WHERE id = 1", (legacy_epoch,)
            )
            merged = conn.execute("SELECT value FROM workflow_claim_epoch WHERE id = 1").fetchone()[0]
            conn.execute("COMMIT")
        except BaseException:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise
    if merged < legacy_epoch:  # cannot happen; the check is the verification
        raise ClaimMigrationError(f"epoch migration verification failed ({merged} < {legacy_epoch})")
    backup = legacy + ".migrated"
    try:
        if os.path.exists(backup):
            backup = f"{legacy}.migrated-{int(time.time())}"
        os.replace(legacy, backup)
    except OSError as exc:  # the epoch is already safe; a leftover file is only untidy
        logger.warning("legacy claims database '%s' could not be renamed: %s", legacy, exc)
    logger.warning(
        "workflow claims: carried fencing epoch %d over from the legacy claims database into '%s'",
        legacy_epoch, store.db_path,
    )
    return legacy_epoch


class ClaimHandle:
    """What the holder of a claim holds: proof it can re-check, and a way to learn it lost it."""

    def __init__(
        self,
        guard: "InstanceGuard",
        instance_id: str,
        holder_id: str,
        *,
        scope: ClaimScope,
        fencing_token: Optional[int],
        ttl_s: float,
        on_lost: Optional[OnLost],
    ) -> None:
        self._guard = guard
        self.instance_id = instance_id
        self.holder_id = holder_id
        self.scope = scope
        self.fencing_token = fencing_token
        self._ttl_s = ttl_s
        self._on_lost = on_lost
        self._lost_reason: Optional[str] = None
        # The holder stops trusting its own lease at (last successful renew START + ttl),
        # which is never later than the store's expiry, so it fences itself before
        # anyone else can take the claim over.  Both clocks: monotonic does not jump
        # when the wall clock is adjusted, wall time keeps running through a suspend.
        self._deadline_mono = float("inf")
        self._deadline_wall = float("inf")

    @property
    def lost(self) -> bool:
        return self._lost_reason is not None

    @property
    def lost_reason(self) -> Optional[str]:
        return self._lost_reason

    def _arm(self, started_mono: float, started_wall: float) -> None:
        self._deadline_mono = started_mono + self._ttl_s
        self._deadline_wall = started_wall + self._ttl_s

    def _past_deadline(self) -> bool:
        return time.monotonic() >= self._deadline_mono or time.time() >= self._deadline_wall

    def mark_lost(self, reason: str) -> None:
        """Record, once, that exclusivity is gone, and tell the holder.  Never blocks."""
        if self._lost_reason is not None:
            return
        self._lost_reason = reason
        logger.error("instance claim LOST for '%s': %s", self.instance_id, reason)
        if self._on_lost is None:
            return
        try:
            outcome = self._on_lost(reason)  # synchronous part runs NOW (see OnLost)
        except Exception as exc:
            logger.error("on_lost handler failed for '%s': %s", self.instance_id, exc)
            return
        if inspect.isawaitable(outcome):
            self._guard._spawn(self._await_on_lost(outcome))

    async def _await_on_lost(self, outcome: Awaitable[None]) -> None:
        try:
            await outcome
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("on_lost handler failed for '%s': %s", self.instance_id, exc)

    def fence(self) -> Optional[Fence]:
        """The proof that accompanies a PROTECTED write, or ``None`` in ``process`` scope.

        Pass it to ``EventStream.append(..., fence=...)``: the store then commits the event
        only if this exact claim is still live, in the same transaction (no check-then-write
        gap).  No I/O here: a holder that already knows it is lost, or is past its own lease
        deadline, raises :class:`FencedOutError` without touching the store.  A refusal by
        the store comes back through ``Fence.on_rejected`` and marks this claim lost, so it
        can never be mistaken for an ordinary persistence warning.
        """
        if self.scope is ClaimScope.PROCESS:
            return None
        self._require_live()
        assert self.fencing_token is not None
        return Fence(self.instance_id, self.holder_id, self.fencing_token,
                     on_rejected=self._on_fence_rejected, precheck=self._require_live)

    def _require_live(self) -> None:
        """No I/O: refuse if this holder already knows it lost the claim (or its own deadline
        passed). Used when a fence is minted AND again when it is used, so a fence taken at the
        start of a long node cannot be spent after the holder learned it was lost."""
        if self.lost:
            raise FencedOutError(self.instance_id, self._lost_reason or "claim lost")
        if self._past_deadline():
            self.mark_lost("lease deadline passed without a renewal")
            raise FencedOutError(self.instance_id, self._lost_reason or "claim lost")

    def _on_fence_rejected(self, reason: str) -> None:
        self.mark_lost(f"a protected write was refused by the store ({reason})")

    async def verify(self) -> bool:
        """``True`` iff this holder still has exclusivity right now.

        Call it before committing anything shared (a checkpoint write, a result).
        In ``process`` scope the in-process registry is authoritative while the
        claim is held, so this is free.  In ``host`` scope the local lease
        deadline is checked first (no I/O), then the store is asked whether this
        exact claim and token are still the stored ones.  If the store cannot be
        reached the answer rests on the local deadline alone, which has already
        been checked: it never extends a lease.
        """
        if self.lost:
            return False
        if self.scope is ClaimScope.PROCESS:
            return True
        if self._past_deadline():
            self.mark_lost("lease deadline passed without a renewal")
            return False
        store = self._guard._store
        assert store is not None and self.fencing_token is not None
        try:
            held = await store.verify(
                self.instance_id, holder_id=self.holder_id, fencing_token=self.fencing_token
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("claim verify could not reach the store for '%s': %s", self.instance_id, exc)
            # The store may have been unavailable for long enough that the local
            # lease expired while we were awaiting it.  The pre-await check is not
            # sufficient: an unreachable store never grants extra time.
            if self._past_deadline():
                self.mark_lost("lease deadline passed while claim verification was unavailable")
                return False
            return True
        if not held:
            self.mark_lost("claim is no longer held (expired, or fenced out by a newer claimant)")
            return False
        # A successful store response is only valid if our conservative local
        # deadline is still live when the await completes.  A delayed True must
        # not resurrect authority after the holder's own deadline.
        if self._past_deadline():
            self.mark_lost("lease deadline passed while claim verification was in progress")
            return False
        return True


class InstanceGuard:
    """Reject-fast single-flight claims on workflow instance ids."""

    def __init__(
        self,
        store: Optional[ClaimStore] = None,
        *,
        ttl_s: float = DEFAULT_LEASE_TTL_S,
        renew_interval_s: Optional[float] = None,
    ) -> None:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be > 0")
        interval = ttl_s / 3.0 if renew_interval_s is None else renew_interval_s
        if not 0 < interval < ttl_s:
            raise ValueError("renew_interval_s must be > 0 and < ttl_s")
        self._store = store
        self._ttl_s = ttl_s
        self._renew_interval_s = interval
        self._active: Dict[str, str] = {}  # instance_id -> operation, in flight right now
        self._mutex = threading.Lock()
        self._tasks: Set["asyncio.Task[None]"] = set()

    @classmethod
    def from_scope(
        cls,
        scope: str,
        *,
        event_store: Optional[object] = None,
        legacy_db_path: Optional[str] = None,
        ttl_s: float = DEFAULT_LEASE_TTL_S,
    ) -> "InstanceGuard":
        """Build the guard for a configured scope.  An unknown scope is an error, never a fallback.

        ``host`` scope takes the EventStream's own ``event_store`` (not a path): the claims
        are created in its database and judged by its clock, so atomic fencing is possible
        (D-5).  Without one, or with one that cannot fence, it raises: there is no fallback
        to a separate claims file.  ``legacy_db_path`` is the old standalone claims file;
        if it exists its fencing epoch is carried over (never reset to zero) before the
        guard is returned, and it is refused while a live claim is still recorded in it.
        """
        try:
            parsed = ClaimScope(str(scope).strip().lower())
        except ValueError:
            valid = ", ".join(s.value for s in ClaimScope)
            raise ValueError(f"unknown workflow claim scope {scope!r}; expected one of: {valid}") from None
        if parsed is ClaimScope.PROCESS:
            return cls(None, ttl_s=ttl_s)
        if event_store is None:
            raise FencingUnsupportedError(
                "workflow claim scope 'host' needs the EventStream's event store: claims "
                "must live in the same database as the events they protect"
            )
        store = SqliteClaimStore.from_event_store(event_store)
        migrate_legacy_claim_epoch(store, legacy_db_path or LEGACY_CLAIM_DB_PATH)
        return cls(store, ttl_s=ttl_s)

    @property
    def backend_key(self) -> Optional[str]:
        """Identity of the claim database (``None`` in ``process`` scope or for a custom store)."""
        return getattr(self._store, "backend_key", None)

    @property
    def scope(self) -> ClaimScope:
        return ClaimScope.PROCESS if self._store is None else ClaimScope.HOST

    @property
    def active_count(self) -> int:
        with self._mutex:
            return len(self._active)

    def _spawn(self, coro: Awaitable[None]) -> None:
        """Run a short background coroutine, keeping a reference so it cannot be collected."""
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @asynccontextmanager
    async def claim(
        self,
        instance_id: str,
        *,
        operation: str,
        on_lost: Optional[OnLost] = None,
    ) -> AsyncIterator[ClaimHandle]:
        """Hold exclusivity on ``instance_id`` for the duration of the ``async with`` body.

        Raises (all ``ClaimError``) ``InvalidInstanceIdError`` for an unusable id,
        ``InstanceBusyError`` at once if it is held, and ``ClaimUnavailableError``
        if ``host`` scope cannot prove exclusivity.  Yields a ``ClaimHandle``.
        """
        validate_instance_id(instance_id)
        with self._mutex:
            in_flight = self._active.get(instance_id)
            if in_flight is None:
                self._active[instance_id] = operation
        if in_flight is not None:
            raise InstanceBusyError(
                instance_id, scope=ClaimScope.PROCESS, operation_in_flight=in_flight
            )
        holder_id = uuid.uuid4().hex
        heartbeat: Optional["asyncio.Task[None]"] = None
        durable = False
        try:
            fencing_token: Optional[int] = None
            started = (time.monotonic(), time.time())
            if self._store is not None:
                try:
                    outcome = await self._store.acquire(
                        instance_id, holder_id=holder_id, operation=operation, ttl_s=self._ttl_s
                    )
                except asyncio.CancelledError:
                    self._spawn_release(instance_id, holder_id)  # the thread may have committed
                    raise
                except Exception as exc:
                    raise ClaimUnavailableError(instance_id, exc) from exc
                if outcome.holder is not None:
                    raise InstanceBusyError(instance_id, scope=ClaimScope.HOST, holder=outcome.holder)
                durable = True
                fencing_token = outcome.fencing_token
            handle = ClaimHandle(
                self, instance_id, holder_id,
                scope=self.scope, fencing_token=fencing_token,
                ttl_s=self._ttl_s, on_lost=on_lost,
            )
            if durable:
                handle._arm(*started)
                heartbeat = asyncio.create_task(self._renew_loop(handle))
            yield handle
        finally:
            if heartbeat is not None:
                heartbeat.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await heartbeat
            if durable:
                await self._release_shielded(instance_id, holder_id)
            with self._mutex:
                self._active.pop(instance_id, None)

    async def _renew_loop(self, handle: ClaimHandle) -> None:
        assert self._store is not None and handle.fencing_token is not None
        while True:
            await asyncio.sleep(self._renew_interval_s)
            if handle._past_deadline():
                # A heartbeat that wakes up after its own lease ran out (a suspended host, a
                # starved loop) must report the loss, never try to revive the lease: the
                # claim may already belong to someone else, or be about to.
                handle.mark_lost("lease deadline passed before a renewal could be attempted")
                return
            started = (time.monotonic(), time.time())
            try:
                renewed = await self._store.renew(
                    handle.instance_id,
                    holder_id=handle.holder_id,
                    fencing_token=handle.fencing_token,
                    ttl_s=self._ttl_s,
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # A transient store error is not yet a lost claim: the lease stays
                # valid until the holder's own deadline, which only a successful
                # renewal moves.
                logger.warning("instance claim renew failed for '%s': %s", handle.instance_id, exc)
                if handle._past_deadline():
                    handle.mark_lost("lease could not be renewed before it expired")
                    return
                continue
            if renewed:
                # A successful store update does not justify arming a local deadline
                # that has already elapsed while this await was outstanding.  Use the
                # same conservative (renewal-start + TTL) bound as _arm(), and fail
                # closed immediately rather than waiting for the next heartbeat tick.
                renewal_deadline_mono = started[0] + self._ttl_s
                renewal_deadline_wall = started[1] + self._ttl_s
                if (time.monotonic() >= renewal_deadline_mono
                        or time.time() >= renewal_deadline_wall):
                    handle.mark_lost("lease deadline passed while renewal was in progress")
                    return
                handle._arm(*started)
                continue
            handle.mark_lost("lease renewal reported the claim gone")
            return

    async def _safe_release(self, instance_id: str, holder_id: str) -> None:
        """Never raises: a failed release only means the lease expires on its own."""
        assert self._store is not None
        try:
            await self._store.release(instance_id, holder_id=holder_id)
        except Exception as exc:
            logger.warning(
                "instance claim release failed for '%s' (lease will expire): %s", instance_id, exc
            )

    async def _release_shielded(self, instance_id: str, holder_id: str) -> None:
        # Shield so a cancellation of the caller cannot abandon the release.
        await asyncio.shield(self._safe_release(instance_id, holder_id))

    def _spawn_release(self, instance_id: str, holder_id: str) -> None:
        self._spawn(self._safe_release(instance_id, holder_id))


__all__ = [
    "AcquireOutcome",
    "ClaimError",
    "ClaimHandle",
    "ClaimInfo",
    "ClaimMigrationError",
    "ClaimScope",
    "ClaimStore",
    "ClaimUnavailableError",
    "DEFAULT_CLAIM_DB_PATH",
    "DEFAULT_LEASE_TTL_S",
    "LEGACY_CLAIM_DB_PATH",
    "InstanceBusyError",
    "InstanceGuard",
    "InvalidInstanceIdError",
    "MAX_INSTANCE_ID_LEN",
    "migrate_legacy_claim_epoch",
    "SqliteClaimStore",
    "validate_instance_id",
]
