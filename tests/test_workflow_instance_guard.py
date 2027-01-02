"""tests/test_workflow_instance_guard.py -- DEBT-028 / ADR-KERNEL-10 (PROPOSED).

The single-flight guard on a WorkflowRuntime ``instance_id``.

Structure:
    TestGuardProcessScope    the in-process registry, no I/O
    TestInstanceIdValidation unusable ids are a ClaimError, never a stray ValueError
    TestGuardConstruction    scope selection and argument validation
    TestSqliteClaimStore     the durable lease store and its fencing tokens
    TestClaimHandle          verify(): local deadline, fencing, unreachable store
    TestGuardHostScope       guard + store: heartbeat, lost claim, fail-closed
    TestRuntimeIntegration   execute()/resume() through the real WorkflowRuntime
    TestLostClaimEnforcement what "lost" really stops, and what fencing still blocks
    TestCrossProcess         two real processes, one hard-killed

Why ``test_without_the_guard_the_race_is_real`` exists: the guarded tests assert
"exactly one run".  That claim means nothing unless the same scenario provably
runs the node several times when the guard is absent, so this file asserts both.

Why TestLostClaimEnforcement exists: cancellation is cooperative, and
AbstractCognitiveWorker.execute() catches CancelledError and turns it into a
failed result, so one task.cancel() is ABSORBED by the first worker it reaches.
These tests use workers that ignore the token, sleep through it, or swallow
cancellation, because a worker that politely checks the token proves nothing.
"""

import asyncio
import contextlib
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from core.events.event_stream import EventStream, SQLiteEventStore, StreamEvent
from core.governance.governance_kernel import get_governance_kernel
from core.runtime.execution_runtime import ExecutionRuntime
from core.runtime.worker_registry import WorkerRegistry
from core.workers.base import AbstractCognitiveWorker, WorkerContext, WorkerResult
from core.workflow.definition import (
    NodeStatus,
    RetryPolicy,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from core.events.fencing import Fence, FencedOutError, FencingUnsupportedError
from core.workflow.instance_guard import (
    AcquireOutcome,
    ClaimError,
    ClaimHandle,
    ClaimInfo,
    ClaimScope,
    ClaimUnavailableError,
    InstanceBusyError,
    InstanceGuard,
    InvalidInstanceIdError,
    SqliteClaimStore,
    validate_instance_id,
    ClaimMigrationError,
    migrate_legacy_claim_epoch,
)
from core.workflow.runtime import WorkflowNodeState, WorkflowRuntime

REPO_ROOT = Path(__file__).resolve().parent.parent


# ── Helpers ──────────────────────────────────────────────────────────────────


class _Clock:
    """Deterministic clock for lease-expiry tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.calls = 0

    def __call__(self) -> float:
        self.calls += 1
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _DeadlineClock:
    """Controllable monotonic/wall pair for ClaimHandle deadline interleavings."""

    def __init__(self, monotonic: float = 50.0, wall: float = 1000.0) -> None:
        self.monotonic_now = monotonic
        self.wall_now = wall

    def monotonic(self) -> float:
        return self.monotonic_now

    def time(self) -> float:
        return self.wall_now

    def advance(self, seconds: float) -> None:
        self.monotonic_now += seconds
        self.wall_now += seconds


class _ScriptedStore:
    """In-memory ClaimStore whose behaviour a test scripts."""

    def __init__(self, *, busy_holder=None, acquire_exc=None, renew_results=None,
                 verify_results=None, lose_when=None) -> None:
        self.busy_holder = busy_holder
        # ``lose_when``: a zero-argument predicate. While it is falsy every renewal succeeds;
        # from the first renewal after it turns truthy the lease is reported lost. This makes
        # "the loss happens while the node is running" independent of runner speed (a fixed
        # delay is not: a slow Windows runner can fire it before the worker has even started).
        self.lose_when = lose_when
        self.acquire_exc = acquire_exc
        self.renew_results = list(renew_results or [])
        self.verify_results = list(verify_results or [])
        self.acquired = []
        self.released = []
        self.renew_calls = 0
        self.verify_calls = 0
        self._token = 0

    async def acquire(self, instance_id, *, holder_id, operation, ttl_s):
        if self.acquire_exc is not None:
            raise self.acquire_exc
        if self.busy_holder is not None:
            return AcquireOutcome(holder=self.busy_holder)
        self._token += 1
        self.acquired.append((instance_id, holder_id))
        return AcquireOutcome(fencing_token=self._token)

    async def renew(self, instance_id, *, holder_id, fencing_token, ttl_s):
        self.renew_calls += 1
        if self.lose_when is not None:
            return not self.lose_when()
        outcome = self.renew_results.pop(0) if self.renew_results else True
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def verify(self, instance_id, *, holder_id, fencing_token):
        self.verify_calls += 1
        outcome = self.verify_results.pop(0) if self.verify_results else True
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def release(self, instance_id, *, holder_id):
        self.released.append((instance_id, holder_id))


class _ScriptedSqlite(SqliteClaimStore):
    """A REAL claim store on the EventStream's own database, with scripted renew/verify/acquire
    hooks. Acquire and release stay real, so a protected write validates against a real claim row
    (a scripted loss therefore never makes the store refuse; only the holder's own bookkeeping
    does, which is exactly what those tests mean to exercise)."""

    def __init__(self, event_store, *, acquire_exc=None, renew_results=None,
                 verify_results=None, lose_when=None) -> None:
        super().__init__(event_store.db_path, clock=event_store.clock)
        self.acquire_exc = acquire_exc
        self.renew_results = list(renew_results or [])
        self.verify_results = list(verify_results or [])
        self.lose_when = lose_when
        self.verify_calls = 0
        self.released = []

    async def acquire(self, instance_id, *, holder_id, operation, ttl_s):
        if self.acquire_exc is not None:
            raise self.acquire_exc
        return await super().acquire(
            instance_id, holder_id=holder_id, operation=operation, ttl_s=ttl_s)

    async def renew(self, instance_id, *, holder_id, fencing_token, ttl_s):
        if self.lose_when is not None:
            return not self.lose_when()
        if self.renew_results:
            outcome = self.renew_results.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        return await super().renew(
            instance_id, holder_id=holder_id, fencing_token=fencing_token, ttl_s=ttl_s)

    async def verify(self, instance_id, *, holder_id, fencing_token):
        self.verify_calls += 1
        if self.verify_results:
            outcome = self.verify_results.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        return await super().verify(
            instance_id, holder_id=holder_id, fencing_token=fencing_token)

    async def release(self, instance_id, *, holder_id):
        self.released.append((instance_id, holder_id))
        await super().release(instance_id, holder_id=holder_id)


class _Host:
    """Builds a host-scope guard on the EventStream's OWN database once the runtime's stream
    exists (D-5: claims and events share one backend, so there is no path to pass)."""

    def __init__(self, make_store=None, **guard_kw) -> None:
        self._make_store = make_store or SqliteClaimStore.from_event_store
        self._guard_kw = guard_kw
        self.store = None
        self.guard = None

    def __call__(self, event_store):
        self.store = self._make_store(event_store)
        self.guard = InstanceGuard(self.store, **self._guard_kw)
        return self.guard


class _StallRenewStore(SqliteClaimStore):
    """A real store whose renewals never complete: models a holder whose heartbeat is
    starved (a blocked event loop, a suspended laptop). No loss is ever signalled."""

    async def renew(self, instance_id, *, holder_id, fencing_token, ttl_s):
        await asyncio.sleep(3600)


class _NoGuard:
    """Exactly the pre-DEBT-028 behaviour: nothing is ever refused."""

    scope = ClaimScope.PROCESS

    @asynccontextmanager
    async def claim(self, instance_id, *, operation, on_lost=None):
        yield None


def _claim_rows(db_path) -> int:
    with contextlib.closing(sqlite3.connect(str(db_path))) as conn:
        return conn.execute("SELECT COUNT(*) FROM workflow_instance_claims").fetchone()[0]


async def _wait_until(predicate, timeout: float = 15.0, interval: float = 0.01) -> None:
    """Poll for a condition instead of sleeping a fixed time and hoping the runner got there.

    A fixed sleep before an assertion about "the worker is inside its node" is a timing guess;
    on a slow runner (the Windows CI job) the guess loses. This waits for the fact itself."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError(f"condition not reached within {timeout:.0f} s")
        await asyncio.sleep(interval)


async def _enter(guard, instance_id, operation: str) -> None:
    async with guard.claim(instance_id, operation=operation):
        pass


# ── The in-process guard ─────────────────────────────────────────────────────


class TestGuardProcessScope:

    async def test_second_claim_on_a_held_id_is_rejected_immediately(self):
        guard = InstanceGuard()
        async with guard.claim("inst-1", operation="execute"):
            with pytest.raises(InstanceBusyError) as err:
                # wait_for proves "immediately": a queueing guard would hang here.
                await asyncio.wait_for(_enter(guard, "inst-1", "resume"), timeout=0.5)
        assert err.value.instance_id == "inst-1"
        assert err.value.scope is ClaimScope.PROCESS
        assert err.value.operation_in_flight == "execute"
        assert isinstance(err.value, ClaimError)

    async def test_different_ids_do_not_interfere(self):
        guard = InstanceGuard()
        async with guard.claim("inst-a", operation="execute"):
            async with guard.claim("inst-b", operation="execute"):
                assert guard.active_count == 2
        assert guard.active_count == 0

    async def test_released_after_normal_exit_exception_and_cancellation(self):
        guard = InstanceGuard()
        async with guard.claim("inst-1", operation="execute"):
            pass
        with pytest.raises(RuntimeError):
            async with guard.claim("inst-1", operation="execute"):
                raise RuntimeError("body failed")

        async def holder():
            async with guard.claim("inst-1", operation="execute"):
                await asyncio.sleep(30)

        task = asyncio.create_task(holder())
        await asyncio.sleep(0.05)
        assert guard.active_count == 1
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        assert guard.active_count == 0
        async with guard.claim("inst-1", operation="resume"):  # free again
            pass

    async def test_registry_does_not_grow(self):
        guard = InstanceGuard()
        for i in range(1000):
            async with guard.claim(f"inst-{i}", operation="execute"):
                pass
        assert guard.active_count == 0

    async def test_storm_exactly_one_winner_and_nobody_waits(self):
        guard = InstanceGuard()
        outcomes: list = []
        release = asyncio.Event()

        async def contender(i: int) -> None:
            try:
                async with guard.claim("inst-storm", operation=f"op{i}"):
                    outcomes.append("won")
                    await release.wait()
            except InstanceBusyError:
                outcomes.append("busy")

        tasks = [asyncio.create_task(contender(i)) for i in range(50)]
        try:
            await asyncio.sleep(0.1)  # every loser is already rejected; the winner still holds
            assert outcomes.count("won") == 1
            assert outcomes.count("busy") == 49
        finally:
            release.set()  # a failing assertion must not leave tasks blocked
        await asyncio.gather(*tasks)
        assert guard.active_count == 0

    async def test_process_scope_handle_is_always_verified(self):
        guard = InstanceGuard()
        async with guard.claim("inst-1", operation="execute") as handle:
            assert handle.scope is ClaimScope.PROCESS
            assert handle.fencing_token is None
            assert await handle.verify() is True


class TestInstanceIdValidation:

    @pytest.mark.parametrize("bad", [None, 7, b"inst", "", "   ", "\t\n", "x" * 257, "a\x00b"])
    def test_validate_rejects_unusable_ids(self, bad):
        with pytest.raises(InvalidInstanceIdError):
            validate_instance_id(bad)

    @pytest.mark.parametrize("good", ["inst-1", "x" * 256, "ünïcode-ключ", "has space", "a:b/c"])
    def test_validate_accepts_usable_ids(self, good):
        assert validate_instance_id(good) == good

    @pytest.mark.parametrize("bad", [None, 7, "", "   ", "x" * 257, "a\x00b"])
    async def test_claim_raises_a_claim_error_that_is_still_a_value_error(self, bad):
        guard = InstanceGuard()
        with pytest.raises(InvalidInstanceIdError) as err:
            await _enter(guard, bad, "resume")
        assert isinstance(err.value, ClaimError) and isinstance(err.value, ValueError)
        assert guard.active_count == 0


# ── Construction ─────────────────────────────────────────────────────────────


class TestGuardConstruction:

    def test_process_scope_is_the_default_and_does_no_io(self):
        assert InstanceGuard().scope is ClaimScope.PROCESS
        assert InstanceGuard.from_scope(" Process ").scope is ClaimScope.PROCESS

    def test_host_scope_puts_the_claims_in_the_event_streams_own_database(self, tmp_path):
        events = SQLiteEventStore(db_path=str(tmp_path / "nested" / "events.db"))
        guard = InstanceGuard.from_scope("host", event_store=events)
        assert guard.scope is ClaimScope.HOST
        assert guard.backend_key == events.backend_key  # ONE database, not an equal-looking path

    def test_host_scope_without_an_event_store_is_an_error_not_a_fallback(self):
        with pytest.raises(FencingUnsupportedError, match="event store"):
            InstanceGuard.from_scope("host")

    def test_host_scope_refuses_an_event_store_that_cannot_fence(self, tmp_path):
        class NoFence(SQLiteEventStore):
            @property
            def supports_fencing(self) -> bool:  # a backend that cannot validate-and-insert atomically
                return False

        with pytest.raises(FencingUnsupportedError, match="atomically"):
            InstanceGuard.from_scope(
                "host", event_store=NoFence(db_path=str(tmp_path / "e.db")))

    def test_the_runtime_refuses_claims_in_a_different_database_than_its_events(self, tmp_path):
        """Not "a path that happens to look alike": claims in another file cannot be fenced
        in the events' transaction, so host scope must stop at startup."""
        other = InstanceGuard(SqliteClaimStore(str(tmp_path / "elsewhere.db")))
        with pytest.raises(FencingUnsupportedError, match="share"):
            _runtime(tmp_path, GateWorker, guard=other)

    def test_unknown_scope_is_an_error_not_a_fallback(self):
        with pytest.raises(ValueError, match="unknown workflow claim scope"):
            InstanceGuard.from_scope("cluster")

    @pytest.mark.parametrize("kwargs", [
        {"ttl_s": 0}, {"ttl_s": -1}, {"ttl_s": 1.0, "renew_interval_s": 1.0},
        {"ttl_s": 1.0, "renew_interval_s": 0},
    ])
    def test_invalid_timing_is_refused(self, kwargs):
        with pytest.raises(ValueError):
            InstanceGuard(**kwargs)


# ── The durable store ────────────────────────────────────────────────────────


class TestSqliteClaimStore:

    async def test_acquire_conflict_and_holder_details(self, tmp_path):
        clock = _Clock()
        a = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        b = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)  # a second "process"
        won = await a.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        assert won.holder is None and isinstance(won.fencing_token, int)
        lost = await b.acquire("i", holder_id="B", operation="resume", ttl_s=10)
        assert lost.fencing_token is None and isinstance(lost.holder, ClaimInfo)
        held = lost.holder
        assert (held.holder_id, held.operation, held.pid) == ("A", "execute", os.getpid())
        assert held.fencing_token == won.fencing_token
        assert held.lease_expires_at == pytest.approx(clock.now + 10)

    async def test_fencing_tokens_strictly_increase_across_all_claims(self, tmp_path):
        clock = _Clock()
        a = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        b = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        tokens = []
        for n in range(6):
            store = a if n % 2 == 0 else b
            out = await store.acquire(f"i-{n % 3}", holder_id=f"h{n}", operation="x", ttl_s=5)
            if out.holder is not None:      # instance still held: free it, then take it
                await store.release(f"i-{n % 3}", holder_id=out.holder.holder_id)
                out = await store.acquire(f"i-{n % 3}", holder_id=f"h{n}", operation="x", ttl_s=5)
            tokens.append(out.fencing_token)
        assert tokens == sorted(tokens) and len(set(tokens)) == len(tokens)

    async def test_a_rejected_acquire_does_not_burn_a_token(self, tmp_path):
        store = SqliteClaimStore(str(tmp_path / "c.db"))
        first = await store.acquire("i", holder_id="A", operation="x", ttl_s=30)
        for _ in range(5):
            assert (await store.acquire("i", holder_id="B", operation="x", ttl_s=30)).holder is not None
        await store.release("i", holder_id="A")
        second = await store.acquire("i", holder_id="C", operation="x", ttl_s=30)
        assert second.fencing_token == first.fencing_token + 1

    async def test_expired_lease_can_be_taken_and_the_old_holder_cannot_interfere(self, tmp_path):
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        old = await store.acquire("i", holder_id="old", operation="execute", ttl_s=10)
        clock.advance(10.5)  # the old holder crashed: nobody renewed
        new = await store.acquire("i", holder_id="new", operation="resume", ttl_s=10)
        assert new.holder is None and new.fencing_token > old.fencing_token
        assert await store.renew("i", holder_id="old", fencing_token=1, ttl_s=10) is False  # stale holder is told so
        await store.release("i", holder_id="old")  # ... and cannot free the new holder's claim
        third = await store.acquire("i", holder_id="third", operation="resume", ttl_s=10)
        assert third.holder is not None and third.holder.holder_id == "new"

    async def test_verify_is_true_only_for_the_exact_holder_and_token(self, tmp_path):
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        out = await store.acquire("i", holder_id="A", operation="x", ttl_s=10)
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is True
        assert await store.verify("i", holder_id="B", fencing_token=out.fencing_token) is False
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token + 1) is False
        assert await store.verify("other", holder_id="A", fencing_token=out.fencing_token) is False
        # expired and nobody took it yet: NOT live. The store itself refuses to call an expired
        # lease held (D-3 condition), so a verify that straddles the holder's local deadline
        # cannot succeed on a lease that has already run out.
        clock.advance(11)
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False
        # taken over: the stale holder is fenced out
        clock.advance(0)
        newer = await store.acquire("i", holder_id="B", operation="x", ttl_s=10)
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False
        assert await store.verify("i", holder_id="B", fencing_token=newer.fencing_token) is True
        await store.release("i", holder_id="B")
        assert await store.verify("i", holder_id="B", fencing_token=newer.fencing_token) is False

    async def test_fencing_tokens_stay_strictly_increasing_through_purge_and_restart(self, tmp_path):
        """C1. The token comes from one epoch row that is never purged, so it cannot fall back
        when expired claim rows are deleted, nor when the process (and its store object) restarts."""
        clock = _Clock()
        db = str(tmp_path / "c.db")
        store = SqliteClaimStore(db, clock=clock)
        first = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(10.5)  # the lease expires; the row is still there
        second = await store.acquire("i", holder_id="B", operation="resume", ttl_s=10)
        assert second.fencing_token > first.fencing_token
        # let B's row expire AND be purged by someone else's acquire, leaving the table empty of
        # any row a MAX(token)+1 scheme could count from
        clock.advance(10.5)
        other = await store.acquire("unrelated", holder_id="C", operation="execute", ttl_s=10)
        assert _claim_rows(db) == 1  # only "unrelated" remains: B's expired row was purged
        assert other.fencing_token > second.fencing_token
        await store.release("unrelated", holder_id="C")
        assert _claim_rows(db) == 0
        # restart: a brand-new store object on the same file (the process was restarted)
        reopened = SqliteClaimStore(db, clock=clock)
        after = await reopened.acquire("i", holder_id="D", operation="execute", ttl_s=10)
        assert after.fencing_token > other.fencing_token
        again = await reopened.acquire("another", holder_id="E", operation="execute", ttl_s=10)
        assert again.fencing_token == after.fencing_token + 1

    async def test_an_expired_lease_cannot_be_renewed_even_before_anyone_takes_it(self, tmp_path):
        """The ordering the older test did not cover: the OLD holder's late renewal reaches the
        store FIRST, before any new claimant. It must be told the claim is gone, must not
        extend the row, and must not stop the new claimant from acquiring."""
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        old = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(10.5)  # A was suspended past its lease and wakes up
        assert await store.renew(
            "i", holder_id="A", fencing_token=old.fencing_token, ttl_s=10) is False
        assert await store.verify("i", holder_id="A", fencing_token=old.fencing_token) is False
        new = await store.acquire("i", holder_id="B", operation="resume", ttl_s=10)
        assert new.holder is None and new.fencing_token > old.fencing_token  # B is not refused

    async def test_renew_is_bound_to_the_exact_fencing_token(self, tmp_path):
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(5)
        # right holder, wrong token: refused, and the lease is NOT extended
        assert await store.renew(
            "i", holder_id="A", fencing_token=out.fencing_token + 1, ttl_s=10) is False
        clock.advance(6)  # 11 s after acquire: only the ORIGINAL expiry applies
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False

    async def test_renew_at_the_expiry_instant_is_too_late(self, tmp_path):
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(10)  # lease_expires_at <= now: acquire purges such a row, so must renew refuse it
        assert await store.renew(
            "i", holder_id="A", fencing_token=out.fencing_token, ttl_s=10) is False

    async def test_renew_waiting_for_writer_samples_clock_after_reservation(
        self, tmp_path, monkeypatch
    ):
        """A renewal queued behind another writer must not reuse its call-entry time."""
        db = str(tmp_path / "c.db")
        clock = _Clock()
        event_store = SQLiteEventStore(db, clock=clock)
        store = SqliteClaimStore.from_event_store(event_store)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(5)  # renew/verify while the original 10-second lease is still live
        calls_before = clock.calls

        blocker = sqlite3.connect(db, timeout=5.0, isolation_level=None)
        blocker.execute("BEGIN IMMEDIATE")
        first_statement = []
        statement_seen = threading.Event()
        connect = store._connect

        def traced_connect():
            conn = connect()
            def trace(sql):
                if not first_statement:
                    first_statement.append(sql)
                    statement_seen.set()
            conn.set_trace_callback(trace)
            return conn

        monkeypatch.setattr(store, "_connect", traced_connect)
        renewal = asyncio.create_task(store.renew(
            "i", holder_id="A", fencing_token=out.fencing_token, ttl_s=10
        ))
        assert await asyncio.to_thread(statement_seen.wait, 2.0)
        calls_while_waiting = clock.calls
        try:
            clock.advance(6)  # cross the original expiry while renewal waits for the writer
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()

        renewed = await renewal
        assert first_statement[0].strip().upper().startswith("BEGIN IMMEDIATE")
        assert calls_while_waiting == calls_before
        assert renewed is False
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False

    async def test_renew_rolls_back_when_expiry_crosses_after_clock_sample_before_update(self, tmp_path, monkeypatch):
        """A pause after the first clock sample but before UPDATE must roll the write back."""
        db = str(tmp_path / "c.db")
        clock = _Clock()
        event_store = SQLiteEventStore(db, clock=clock)
        store = SqliteClaimStore.from_event_store(event_store)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(5)  # renew/verify while the original 10-second lease is still live

        update_seen = threading.Event()
        continue_update = threading.Event()
        connect = store._connect

        def traced_connect():
            conn = connect()
            def trace(sql):
                if sql.lstrip().upper().startswith("UPDATE WORKFLOW_INSTANCE_CLAIMS"):
                    update_seen.set()
                    if not continue_update.wait(2.0):
                        raise RuntimeError("test barrier timed out before UPDATE")
            conn.set_trace_callback(trace)
            return conn

        monkeypatch.setattr(store, "_connect", traced_connect)
        renewal = asyncio.create_task(store.renew(
            "i", holder_id="A", fencing_token=out.fencing_token, ttl_s=10
        ))
        assert await asyncio.to_thread(update_seen.wait, 2.0)
        try:
            clock.advance(6)  # cross expiry before the UPDATE executes
        finally:
            continue_update.set()

        assert await renewal is False
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False

    async def test_renew_rolls_back_when_expiry_crosses_after_update_before_commit(
        self, tmp_path, monkeypatch
    ):
        """An UPDATE executed before expiry must be rolled back if the guarded check is late."""
        db = str(tmp_path / "c.db")
        clock = _Clock()
        event_store = SQLiteEventStore(db, clock=clock)
        store = SqliteClaimStore.from_event_store(event_store)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(5)

        update_applied = threading.Event()
        continue_after_update = threading.Event()
        connect = store._connect

        class GateConnection:
            def __init__(self, inner):
                self.inner = inner

            def execute(self, sql, params=()):
                cursor = self.inner.execute(sql, params)
                if sql.lstrip().upper().startswith("UPDATE WORKFLOW_INSTANCE_CLAIMS"):
                    update_applied.set()
                    if not continue_after_update.wait(2.0):
                        raise RuntimeError("test barrier timed out after UPDATE")
                return cursor

            def close(self):
                self.inner.close()

        def gated_connect():
            return GateConnection(connect())

        monkeypatch.setattr(store, "_connect", gated_connect)
        renewal = asyncio.create_task(store.renew(
            "i", holder_id="A", fencing_token=out.fencing_token, ttl_s=10
        ))
        assert await asyncio.to_thread(update_applied.wait, 2.0)
        try:
            clock.advance(6)  # the UPDATE has run, but the transaction is not committed
        finally:
            continue_after_update.set()

        assert await renewal is False
        assert await store.verify("i", holder_id="A", fencing_token=out.fencing_token) is False

    async def test_verify_waiting_for_writer_samples_clock_after_reservation(
        self, tmp_path, monkeypatch
    ):
        """A verifier must join the claim-writer order before sampling authority time."""
        db = str(tmp_path / "c.db")
        clock = _Clock()
        event_store = SQLiteEventStore(db, clock=clock)
        store = SqliteClaimStore.from_event_store(event_store)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(5)  # renew/verify while the original 10-second lease is still live
        calls_before = clock.calls

        blocker = sqlite3.connect(db, timeout=5.0, isolation_level=None)
        blocker.execute("BEGIN IMMEDIATE")
        first_statement = []
        statement_seen = threading.Event()
        connect = store._connect

        def traced_connect():
            conn = connect()
            def trace(sql):
                if not first_statement:
                    first_statement.append(sql)
                    statement_seen.set()
            conn.set_trace_callback(trace)
            return conn

        monkeypatch.setattr(store, "_connect", traced_connect)
        verification = asyncio.create_task(store.verify(
            "i", holder_id="A", fencing_token=out.fencing_token
        ))
        assert await asyncio.to_thread(statement_seen.wait, 2.0)
        calls_while_waiting = clock.calls
        try:
            clock.advance(6)
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()

        held = await verification
        assert first_statement[0].strip().upper().startswith("BEGIN IMMEDIATE")
        assert calls_while_waiting == calls_before
        assert held is False

    async def test_renew_extends_and_release_frees(self, tmp_path):
        clock = _Clock()
        store = SqliteClaimStore(str(tmp_path / "c.db"), clock=clock)
        out = await store.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        clock.advance(8)
        assert await store.renew("i", holder_id="A", fencing_token=out.fencing_token, ttl_s=10) is True
        clock.advance(8)  # past the original expiry, inside the renewed one
        assert (await store.acquire("i", holder_id="B", operation="resume", ttl_s=10)).holder is not None
        await store.release("i", holder_id="A")
        assert (await store.acquire("i", holder_id="B", operation="resume", ttl_s=10)).holder is None

    async def test_expired_rows_are_purged_not_accumulated(self, tmp_path):
        clock = _Clock()
        db = tmp_path / "c.db"
        store = SqliteClaimStore(str(db), clock=clock)
        for i in range(25):
            await store.acquire(f"crashed-{i}", holder_id="x", operation="execute", ttl_s=5)
        assert _claim_rows(db) == 25
        clock.advance(6)
        await store.acquire("fresh", holder_id="y", operation="execute", ttl_s=5)
        assert _claim_rows(db) == 1

    async def test_concurrent_acquire_has_exactly_one_winner(self, tmp_path):
        db = str(tmp_path / "c.db")
        stores = [SqliteClaimStore(db) for _ in range(16)]
        results = await asyncio.gather(*[
            s.acquire("i", holder_id=f"h{n}", operation="resume", ttl_s=30)
            for n, s in enumerate(stores)
        ])
        assert sum(1 for r in results if r.holder is None) == 1


# ── ClaimHandle.verify() ─────────────────────────────────────────────────────


class TestClaimHandle:

    async def test_verify_is_true_while_held_and_false_once_fenced_out_by_a_newer_claimant(self, tmp_path):
        clock = _Clock()
        db = str(tmp_path / "c.db")
        guard = InstanceGuard(SqliteClaimStore(db, clock=clock), ttl_s=30, renew_interval_s=10)
        other = SqliteClaimStore(db, clock=clock)
        async with guard.claim("i", operation="resume") as handle:
            assert await handle.verify() is True
            clock.advance(31)  # the DATABASE's clock: this lease is now expired there
            taken = await other.acquire("i", holder_id="B", operation="resume", ttl_s=30)
            assert taken.holder is None and taken.fencing_token > handle.fencing_token
            assert await handle.verify() is False  # the local deadline is far off: the DB said so
            assert handle.lost and "fenced out" in handle.lost_reason

    async def test_the_local_deadline_fences_before_anyone_can_take_over(self, tmp_path):
        reasons: list = []
        guard = InstanceGuard(_StallRenewStore(str(tmp_path / "c.db")), ttl_s=0.3, renew_interval_s=0.1)
        async with guard.claim("i", operation="resume", on_lost=reasons.append) as handle:
            assert await handle.verify() is True
            await asyncio.sleep(0.5)  # renewals never complete: nobody signalled anything
            assert reasons == []
            assert await handle.verify() is False
            assert "deadline" in handle.lost_reason
        assert len(reasons) == 1 and "deadline" in reasons[0]

    async def test_verify_rechecks_local_deadline_after_delayed_store_success(self, monkeypatch):
        import core.workflow.instance_guard as guard_module

        clock = _DeadlineClock()
        monkeypatch.setattr(guard_module, "time", clock)
        started = asyncio.Event()
        finish = asyncio.Event()

        class DelayedStore:
            async def verify(self, instance_id, *, holder_id, fencing_token):
                started.set()
                await finish.wait()
                return True

        class GuardStub:
            _store = DelayedStore()

        handle = ClaimHandle(
            GuardStub(), "i", "A", scope=ClaimScope.HOST,
            fencing_token=7, ttl_s=10, on_lost=None,
        )
        handle._arm(clock.monotonic_now, clock.wall_now)
        verification = asyncio.create_task(handle.verify())
        await started.wait()
        clock.advance(11)  # the store response arrives after both local deadlines
        finish.set()

        assert await verification is False
        assert handle.lost is True
        assert "deadline" in handle.lost_reason

    async def test_verify_rechecks_local_deadline_after_store_becomes_unavailable(self, monkeypatch):
        import core.workflow.instance_guard as guard_module

        clock = _DeadlineClock()
        monkeypatch.setattr(guard_module, "time", clock)
        started = asyncio.Event()
        finish = asyncio.Event()

        class DelayedUnavailableStore:
            async def verify(self, instance_id, *, holder_id, fencing_token):
                started.set()
                await finish.wait()
                raise OSError("store unavailable")

        class GuardStub:
            _store = DelayedUnavailableStore()

        handle = ClaimHandle(
            GuardStub(), "i", "A", scope=ClaimScope.HOST,
            fencing_token=7, ttl_s=10, on_lost=None,
        )
        handle._arm(clock.monotonic_now, clock.wall_now)
        verification = asyncio.create_task(handle.verify())
        await started.wait()
        clock.advance(11)
        finish.set()

        assert await verification is False
        assert handle.lost is True
        assert "deadline" in handle.lost_reason

    async def test_an_unreachable_store_cannot_extend_a_lease(self):
        store = _ScriptedStore(renew_results=[OSError("db locked")] * 50,
                               verify_results=[OSError("db locked")] * 50)
        guard = InstanceGuard(store, ttl_s=0.3, renew_interval_s=0.05)
        async with guard.claim("i", operation="resume") as handle:
            assert await handle.verify() is True  # unreachable, but the local deadline still holds
            await asyncio.sleep(0.5)               # ... and it only ever shrinks
            assert handle.lost is True
            # either deadline path may fire first: a failed renewal past the deadline, or the
            # heartbeat waking up after it and refusing to try
            assert ("could not be renewed" in handle.lost_reason
                    or "deadline passed" in handle.lost_reason)
            assert await handle.verify() is False

    async def test_a_late_heartbeat_marks_the_claim_lost_and_never_attempts_a_renewal(self):
        """A holder that is suspended past its lease (the event loop is blocked here) must,
        when its heartbeat wakes up, report the loss. It must not call renew(): the old code
        renewed the expired row, and could win that race against a new claimant."""
        store = _ScriptedStore()  # a renew() would SUCCEED, so only the guard can prevent it
        guard = InstanceGuard(store, ttl_s=0.3, renew_interval_s=0.05)
        async with guard.claim("i", operation="resume") as handle:
            time.sleep(0.45)  # synchronous: models a suspended process; the lease runs out
            await asyncio.sleep(0.2)  # the heartbeat wakes up now, after the deadline
            assert handle.lost is True
            assert "deadline passed" in handle.lost_reason
            assert store.renew_calls == 0  # it never even tried

    async def test_a_failed_renewal_never_advances_the_local_deadline(self):
        store = _ScriptedStore(renew_results=[False])
        guard = InstanceGuard(store, ttl_s=5, renew_interval_s=0.05)
        async with guard.claim("i", operation="resume") as handle:
            before = handle._deadline_mono
            await _wait_until(lambda: handle.lost)
            assert handle.lost is True
            assert handle._deadline_mono == before

    async def test_a_delayed_successful_renewal_cannot_arm_an_expired_local_deadline(
        self, monkeypatch
    ):
        import core.workflow.instance_guard as guard_module

        clock = _DeadlineClock()
        monkeypatch.setattr(guard_module, "time", clock)
        started = asyncio.Event()
        finish = asyncio.Event()

        class DelayedRenewStore:
            async def renew(self, instance_id, *, holder_id, fencing_token, ttl_s):
                started.set()
                await finish.wait()
                return True

        guard = InstanceGuard(DelayedRenewStore(), ttl_s=10, renew_interval_s=0.01)
        handle = ClaimHandle(
            guard, "i", "A", scope=ClaimScope.HOST,
            fencing_token=7, ttl_s=10, on_lost=None,
        )
        handle._arm(clock.monotonic_now, clock.wall_now)
        heartbeat = asyncio.create_task(guard._renew_loop(handle))
        await started.wait()
        clock.advance(11)  # store response returns after renewal-start + TTL
        finish.set()

        await asyncio.wait_for(heartbeat, timeout=1.0)
        assert handle.lost is True
        assert "while renewal was in progress" in handle.lost_reason
        assert handle._deadline_mono == 60.0  # it did not arm a new, already-expired deadline

    async def test_the_heartbeat_renews_with_the_claims_own_fencing_token(self):
        class Spy(_ScriptedStore):
            seen: list = []

            async def renew(self, instance_id, *, holder_id, fencing_token, ttl_s):
                type(self).seen.append(fencing_token)
                return await super().renew(
                    instance_id, holder_id=holder_id, fencing_token=fencing_token, ttl_s=ttl_s)

        Spy.seen = []
        guard = InstanceGuard(Spy(), ttl_s=5, renew_interval_s=0.05)
        async with guard.claim("i", operation="resume") as handle:
            await _wait_until(lambda: len(Spy.seen) >= 2)  # it has renewed more than once
            assert handle.lost is False
        assert Spy.seen and set(Spy.seen) == {handle.fencing_token}

    async def test_on_lost_runs_once_synchronously_with_a_reason(self):
        calls: list = []
        store = _ScriptedStore(verify_results=[False, False])
        guard = InstanceGuard(store, ttl_s=30, renew_interval_s=10)
        async with guard.claim("i", operation="resume", on_lost=calls.append) as handle:
            assert await handle.verify() is False
            assert len(calls) == 1  # already called when verify() returned: not "soon"
            assert await handle.verify() is False
            handle.mark_lost("again")
        assert len(calls) == 1 and "fenced out" in calls[0]


# ── Guard + store ────────────────────────────────────────────────────────────


class TestGuardHostScope:

    async def test_second_guard_on_the_same_file_is_rejected_with_holder_details(self, tmp_path):
        db = str(tmp_path / "c.db")
        first = InstanceGuard(SqliteClaimStore(db))
        second = InstanceGuard(SqliteClaimStore(db))  # models a second process
        async with first.claim("inst-1", operation="execute"):
            with pytest.raises(InstanceBusyError) as err:
                await _enter(second, "inst-1", "resume")
        assert err.value.scope is ClaimScope.HOST
        assert err.value.holder is not None and err.value.holder.operation == "execute"
        assert second.active_count == 0  # the loser leaves nothing behind
        await _enter(second, "inst-1", "resume")  # released -> free

    async def test_store_failure_fails_closed_and_leaves_nothing_behind(self):
        guard = InstanceGuard(_ScriptedStore(acquire_exc=OSError("disk I/O error")))
        with pytest.raises(ClaimUnavailableError, match="disk I/O error") as err:
            await _enter(guard, "inst-1", "resume")
        assert isinstance(err.value, ClaimError)
        assert guard.active_count == 0

    async def test_heartbeat_keeps_the_lease_alive_beyond_its_ttl(self, tmp_path):
        db = str(tmp_path / "c.db")
        # Leave ample scheduling/SQLite writer-reservation margin on Windows CI.
        # The separate deterministic-clock tests cover the exact expiry boundary.
        guard = InstanceGuard(SqliteClaimStore(db), ttl_s=5.0, renew_interval_s=0.5)
        probe = SqliteClaimStore(db)
        async with guard.claim("inst-1", operation="resume"):
            await asyncio.sleep(10.5)  # > 2x ttl: only repeated renewals can explain a live lease
            assert (await probe.acquire("inst-1", holder_id="p", operation="p", ttl_s=5)).holder is not None
        assert (await probe.acquire("inst-1", holder_id="p", operation="p", ttl_s=5)).holder is None

    async def test_lost_claim_invokes_on_lost(self):
        store = _ScriptedStore(renew_results=[False])
        guard = InstanceGuard(store, ttl_s=0.6, renew_interval_s=0.05)
        lost = asyncio.Event()
        reasons: list = []

        def on_lost(reason: str) -> None:
            reasons.append(reason)
            lost.set()

        async with guard.claim("inst-1", operation="execute", on_lost=on_lost):
            await asyncio.wait_for(lost.wait(), timeout=2.0)
        assert store.released == [("inst-1", store.acquired[0][1])]
        assert "renewal reported the claim gone" in reasons[0]

    async def test_transient_renew_error_is_not_a_lost_claim(self):
        store = _ScriptedStore(renew_results=[OSError("busy"), True, True])
        guard = InstanceGuard(store, ttl_s=5.0, renew_interval_s=0.05)
        lost: list = []
        async with guard.claim("inst-1", operation="execute", on_lost=lost.append):
            await _wait_until(lambda: store.renew_calls >= 3)  # the error, then two successes
        assert store.renew_calls >= 3 and lost == []

    async def test_cancel_during_acquire_still_releases_a_possibly_committed_claim(self):
        class SlowAcquire(_ScriptedStore):
            async def acquire(self, instance_id, *, holder_id, operation, ttl_s):
                self.acquired.append((instance_id, holder_id))  # "committed" in the worker thread
                await asyncio.sleep(30)

        store = SlowAcquire()
        guard = InstanceGuard(store)
        task = asyncio.create_task(_enter(guard, "inst-1", "resume"))
        await _wait_until(lambda: bool(store.acquired))  # the acquire has "committed" and is in flight
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await asyncio.sleep(0.1)
        assert store.released == [("inst-1", store.acquired[0][1])]
        assert guard.active_count == 0


# ── Workers and builders for the runtime tests ───────────────────────────────


class GateWorker(AbstractCognitiveWorker):
    """Records every invocation, then blocks on a class-level gate.

    Class-level state because ExecutionRuntime builds a fresh worker instance
    per invoke() (ADR-003)."""

    worker_type = "GateWorker"
    invocations: list = []
    gate = None

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).invocations.append((context.metadata or {}).get("node_id"))
        if type(self).gate is not None:
            await type(self).gate.wait()
        return WorkerResult(success=True, output="done")

    @classmethod
    def reset(cls) -> None:
        cls.invocations = []
        cls.gate = asyncio.Event()


class StepWorker(AbstractCognitiveWorker):
    """Records which node ran, optionally sleeps, and NEVER looks at the token."""

    worker_type = "StepWorker"
    ran: list = []

    async def _run(self, context: WorkerContext) -> WorkerResult:
        meta = context.metadata or {}
        # The runtime passes the node's own config nested under "node_config".
        config = meta.get("node_config") or {}
        type(self).ran.append((meta.get("node_id"), meta.get("attempt")))
        delay = float(config.get("sleep", 0))
        if delay:
            await asyncio.sleep(delay)
        return WorkerResult(success=True, output="ok")

    @classmethod
    def reset(cls) -> None:
        cls.ran = []


class StubbornStepWorker(AbstractCognitiveWorker):
    """Swallows cancellation, runs for config['sleep'] seconds anyway, then SUCCEEDS.

    The dangerous case for a node-boundary check: the node did not fail, so nothing
    but the token stands between the finished node and its successor."""

    worker_type = "StubbornStepWorker"
    ran: list = []

    async def _run(self, context: WorkerContext) -> WorkerResult:
        meta = context.metadata or {}
        type(self).ran.append((meta.get("node_id"), meta.get("attempt")))
        end = time.monotonic() + float((meta.get("node_config") or {}).get("sleep", 0))
        while time.monotonic() < end:
            try:
                await asyncio.sleep(0.02)
            except asyncio.CancelledError:
                pass
        return WorkerResult(success=True, output="ok")

    @classmethod
    def reset(cls) -> None:
        cls.ran = []


class UncooperativeWorker(AbstractCognitiveWorker):
    """Sleeps for 30 s and never looks at the token."""

    worker_type = "UncooperativeWorker"
    reached_after_sleep = False

    async def _run(self, context: WorkerContext) -> WorkerResult:
        await asyncio.sleep(30)
        type(self).reached_after_sleep = True
        return WorkerResult(success=True, output="finished")


class SwallowingWorker(AbstractCognitiveWorker):
    """The anti-pattern: catches CancelledError and carries on until told to stop."""

    worker_type = "SwallowingWorker"
    stop = False
    swallowed = 0
    started = False

    async def _run(self, context: WorkerContext) -> WorkerResult:
        type(self).started = True
        give_up = time.monotonic() + 8.0  # a failing test must never hang the whole session
        while not type(self).stop and time.monotonic() < give_up:
            try:
                await asyncio.sleep(0.02)
            except asyncio.CancelledError:
                type(self).swallowed += 1
        return WorkerResult(success=True, output="finished")


def _definition(worker_type: str, workflow_id: str = "w-guard") -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id=workflow_id,
        nodes=[WorkflowNode(node_id="a", worker_type=worker_type)],
        entry_node="a",
    )


def _chain(worker_type: str, *, sleep_a: float = 0.0) -> WorkflowDefinition:
    """a -> b; node a optionally sleeps."""
    return WorkflowDefinition(
        workflow_id="w-chain",
        nodes=[
            WorkflowNode(node_id="a", worker_type=worker_type, config={"sleep": sleep_a}),
            WorkflowNode(node_id="b", worker_type=worker_type),
        ],
        edges=[WorkflowEdge(from_node="a", to_node="b")],
        entry_node="a",
    )


def _retrying(worker_type: str, *, sleep_a: float) -> WorkflowDefinition:
    """One node that is retried up to 3 times (with a tiny backoff) when it fails."""
    return WorkflowDefinition(
        workflow_id="w-retry",
        nodes=[WorkflowNode(
            node_id="a", worker_type=worker_type, config={"sleep": sleep_a},
            retry_policy=RetryPolicy(max_retries=3, backoff_seconds=0.01),
        )],
        entry_node="a",
    )


def _runtime(tmp_path, *worker_classes, guard=None, grace=None) -> WorkflowRuntime:
    registry = WorkerRegistry()
    for cls in worker_classes:
        registry.register(cls)
    stream = EventStream(SQLiteEventStore(db_path=str(tmp_path / "events.db")))
    if guard is not None and not hasattr(guard, "claim"):
        guard = guard(stream.store)  # a _Host factory: built on the stream's own database
    extra = {} if grace is None else {"claim_stop_grace_s": grace}
    return WorkflowRuntime(
        execution_runtime=ExecutionRuntime(
            worker_registry=registry, governance=get_governance_kernel(), event_stream=stream,
        ),
        event_stream=stream,
        instance_guard=guard,
        **extra,
    )


def _record_events(runtime: WorkflowRuntime) -> list:
    seen: list = []
    original = runtime._emit_event

    async def spy(event_type, payload, **kw):
        seen.append((event_type, payload))
        await original(event_type, payload, **kw)

    runtime._emit_event = spy
    return seen


async def _checkpoint_of(runtime: WorkflowRuntime, instance_id: str):
    return await runtime._event_stream.get_checkpoint(runtime._checkpoint_name(instance_id))


async def _seed_pending_checkpoint(runtime, instance_id: str, workflow_id: str = "w-guard") -> None:
    await runtime._save_checkpoint(
        instance_id, workflow_id,
        {"a": WorkflowNodeState(node_id="a", status=NodeStatus.PENDING)},
    )


# ── Through the real WorkflowRuntime ─────────────────────────────────────────


class TestRuntimeIntegration:

    async def test_without_the_guard_the_race_is_real(self, tmp_path):
        """DEBT-028, reproduced: with the pre-fix behaviour, N concurrent resumes
        of one instance all re-run the pending node."""
        GateWorker.reset()
        runtime = _runtime(tmp_path, GateWorker, guard=_NoGuard())
        await _seed_pending_checkpoint(runtime, "inst-race")
        tasks = [asyncio.create_task(runtime.resume(_definition("GateWorker"), "inst-race"))
                 for _ in range(5)]
        await asyncio.sleep(0.3)
        GateWorker.gate.set()
        await asyncio.gather(*tasks)
        assert len(GateWorker.invocations) == 5

    async def test_concurrent_resumes_run_the_node_exactly_once(self, tmp_path):
        GateWorker.reset()
        runtime = _runtime(tmp_path, GateWorker)
        events = _record_events(runtime)
        await _seed_pending_checkpoint(runtime, "inst-race")
        tasks = [asyncio.create_task(runtime.resume(_definition("GateWorker"), "inst-race"))
                 for _ in range(8)]
        try:
            # one is inside the node and the other seven were refused at once: wait for those
            # facts (seven finished, one invocation) rather than for a fixed time
            await _wait_until(lambda: sum(t.done() for t in tasks) >= 7 and bool(GateWorker.invocations))
            assert len(GateWorker.invocations) == 1
        finally:
            GateWorker.gate.set()  # a failing assertion must not leave tasks blocked
        results = await asyncio.gather(*tasks)

        winners = [r for r in results if r.success]
        refused = [r for r in results if not r.success]
        assert len(winners) == 1 and len(refused) == 7
        assert all(r.metadata["claim_failure"] == "instance_busy" for r in refused)
        assert all(r.instance_id == "inst-race" for r in refused)
        assert len(GateWorker.invocations) == 1
        rejected = [p for (t, p) in events if t == "workflow.instance_claim_rejected"]
        assert len(rejected) == 7 and rejected[0]["reason"] == "instance_busy"
        # the claim is released afterwards: a later resume is allowed (and re-runs nothing)
        again = await runtime.resume(_definition("GateWorker"), "inst-race")
        assert again.success and len(GateWorker.invocations) == 1

    async def test_resume_is_refused_while_the_original_execute_is_still_running(self, tmp_path):
        GateWorker.reset()
        runtime = _runtime(tmp_path, GateWorker)
        running = asyncio.create_task(runtime.execute(_definition("GateWorker"), query="q"))
        await _wait_until(lambda: bool(GateWorker.invocations))  # the execute is inside its node
        (instance_id,) = list(runtime._instance_guard._active)  # the one in-flight execute
        await _seed_pending_checkpoint(runtime, instance_id)
        try:
            # bounded: an unguarded resume would block on the gate and hang this test
            duplicate = await asyncio.wait_for(
                runtime.resume(_definition("GateWorker"), instance_id), timeout=5)
            assert duplicate.success is False
            assert duplicate.metadata["claim_failure"] == "instance_busy"
        finally:
            GateWorker.gate.set()
        assert (await running).success is True
        assert len(GateWorker.invocations) == 1

    @pytest.mark.parametrize("scope", ["process", "host"])
    @pytest.mark.parametrize("bad", [None, "", "   ", "x" * 257, "a\x00b", 7])
    async def test_an_invalid_instance_id_is_a_failed_result_never_an_exception(self, tmp_path, scope, bad):
        GateWorker.reset()
        GateWorker.gate = None
        runtime = _runtime(tmp_path, GateWorker, guard=InstanceGuard() if scope == "process" else _Host())
        guard = runtime._instance_guard
        events = _record_events(runtime)
        result = await runtime.resume(_definition("GateWorker"), bad)  # must not raise
        assert result.success is False
        assert result.metadata["claim_failure"] == "invalid_instance_id"
        assert isinstance(result.instance_id, str)
        assert GateWorker.invocations == []
        assert [p["reason"] for (t, p) in events if t == "workflow.instance_claim_rejected"] \
            == ["invalid_instance_id"]
        assert guard.active_count == 0

    async def test_independent_executes_never_contend(self, tmp_path):
        GateWorker.reset()
        GateWorker.gate = None
        runtime = _runtime(tmp_path, GateWorker)
        results = await asyncio.gather(*[
            runtime.execute(_definition("GateWorker"), query=f"q{i}") for i in range(20)
        ])
        assert all(r.success for r in results)
        assert len({r.instance_id for r in results}) == 20
        assert runtime._instance_guard.active_count == 0

    async def test_host_scope_execute_runs_and_leaves_no_claim_behind(self, tmp_path):
        GateWorker.reset()
        GateWorker.gate = None
        runtime = _runtime(tmp_path, GateWorker, guard=_Host())
        result = await runtime.execute(_definition("GateWorker"), query="q")
        assert result.success is True
        assert _claim_rows(runtime._event_stream.store.db_path) == 0

    async def test_host_scope_fails_closed_without_running_the_node(self, tmp_path):
        GateWorker.reset()
        GateWorker.gate = None
        runtime = _runtime(tmp_path, GateWorker, guard=_Host(
            make_store=lambda es: _ScriptedSqlite(es, acquire_exc=OSError("locked"))))
        events = _record_events(runtime)
        result = await runtime.execute(_definition("GateWorker"), query="q")
        assert result.success is False
        assert result.metadata["claim_failure"] == "claim_unavailable"
        assert GateWorker.invocations == []
        assert [p["reason"] for (t, p) in events if t == "workflow.instance_claim_rejected"] \
            == ["claim_unavailable"]


# ── What "lost" really stops ─────────────────────────────────────────────────


class TestLostClaimEnforcement:

    @staticmethod
    def _losing_guard(started=None, **kw):
        """A host guard that reports the claim gone.

        With ``started`` (a predicate), the loss is reported from the first renewal AFTER
        the predicate is true, i.e. deterministically once the worker is inside its node.
        Without it, the very first renewal reports the loss."""
        if started is None:
            make = lambda es: _ScriptedSqlite(es, renew_results=[False])  # noqa: E731
        else:
            make = lambda es: _ScriptedSqlite(es, lose_when=started)  # noqa: E731
        return _Host(make_store=make, ttl_s=0.6, renew_interval_s=0.05, **kw)

    async def test_a_worker_that_ignores_the_token_is_stopped(self, tmp_path):
        UncooperativeWorker.reached_after_sleep = False
        host = self._losing_guard()
        runtime = _runtime(tmp_path, UncooperativeWorker, guard=host)
        events = _record_events(runtime)
        started = time.monotonic()
        result = await asyncio.wait_for(
            runtime.execute(_definition("UncooperativeWorker"), query="q"), timeout=10)
        assert time.monotonic() - started < 5
        assert result.success is False
        assert result.metadata["claim_failure"] == "claim_lost"
        assert result.metadata["claim_stopped"] is True       # observed, not assumed
        assert UncooperativeWorker.reached_after_sleep is False  # it never got to run past its sleep
        lost = [p for (t, p) in events if t == "workflow.instance_claim_lost"]
        assert len(lost) == 1 and lost[0]["stopped"] is True and lost[0]["scope"] == "host"
        assert host.store.released

    async def test_the_next_node_never_starts_when_the_worker_swallows_the_cancel_and_succeeds(self, tmp_path):
        """AbstractCognitiveWorker.execute() turns CancelledError into a failed node, and a
        worker may swallow it outright and finish normally. Nothing but the runtime's own
        node-boundary check on the token then stands between node a and node b."""
        StubbornStepWorker.reset()
        runtime = _runtime(tmp_path, StubbornStepWorker, guard=self._losing_guard(
            started=lambda: bool(StubbornStepWorker.ran)))
        result = await asyncio.wait_for(
            runtime.execute(_chain("StubbornStepWorker", sleep_a=0.4), query="q"), timeout=10)
        assert StubbornStepWorker.ran == [("a", 1)]  # a finished SUCCESSFULLY; b still never started
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"

    async def test_a_node_is_not_retried_after_the_claim_is_lost(self, tmp_path):
        """The cancel is absorbed into a failed attempt, which the retry loop would retry;
        only the token check at the top of the loop stops attempt 2."""
        StepWorker.reset()
        runtime = _runtime(tmp_path, StepWorker, guard=self._losing_guard(
            started=lambda: bool(StepWorker.ran)))
        result = await asyncio.wait_for(
            runtime.execute(_retrying("StepWorker", sleep_a=1.0), query="q"), timeout=10)
        assert StepWorker.ran == [("a", 1)]  # no attempt 2
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"

    async def test_a_worker_that_swallows_cancellation_is_reported_unstopped_and_fenced(self, tmp_path):
        SwallowingWorker.stop = False
        SwallowingWorker.swallowed = 0
        SwallowingWorker.started = False
        runtime = _runtime(tmp_path, SwallowingWorker, grace=0.3, guard=self._losing_guard(
            started=lambda: SwallowingWorker.started))
        events = _record_events(runtime)
        try:
            result = await asyncio.wait_for(
                runtime.execute(_definition("SwallowingWorker"), query="q"), timeout=10)
            assert result.success is False
            assert result.metadata["claim_failure"] == "claim_lost"
            assert result.metadata["claim_stopped"] is False   # honest: it did NOT confirm a stop
            assert SwallowingWorker.swallowed >= 1
            assert len(runtime._unstopped_runs) == 1
            lost = [p for (t, p) in events if t == "workflow.instance_claim_lost"]
            assert len(lost) == 1 and lost[0]["stopped"] is False
        finally:
            SwallowingWorker.stop = True  # let the orphan end, whatever happened above
        for _ in range(100):
            if not runtime._unstopped_runs:
                break
            await asyncio.sleep(0.02)
        assert runtime._unstopped_runs == set()
        # it kept running, but it was fenced: it could not commit a checkpoint
        assert await _checkpoint_of(runtime, result.instance_id) is None

    async def test_a_stale_holder_is_fenced_by_its_own_deadline_when_nothing_signals_the_loss(self, tmp_path):
        """The heartbeat is starved (renewals never complete), so no loss is ever signalled.
        Only the fence at the checkpoint can notice that the lease is over."""
        StepWorker.reset()
        runtime = _runtime(tmp_path, StepWorker, guard=_Host(
            make_store=lambda es: _StallRenewStore(es.db_path, clock=es.clock),
            ttl_s=0.5, renew_interval_s=0.1))
        result = await asyncio.wait_for(
            runtime.execute(_chain("StepWorker", sleep_a=0.9), query="q"), timeout=10)
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"
        reason = result.metadata["claim_lost_reason"]
        # the fence minted at node start is judged at WRITE time: by the store (expired lease)
        # or by the holder's own deadline, whichever speaks first
        assert "expired" in reason or "deadline" in reason
        assert StepWorker.ran == [("a", 1)]                               # b never started
        assert await _checkpoint_of(runtime, result.instance_id) is None  # a never committed

    async def test_a_holder_fenced_out_by_a_newer_claimant_commits_nothing(self, tmp_path):
        """The ATOMIC fence. A has not noticed anything (its heartbeat is idle, its local deadline
        is far away, nothing called verify()); the first it learns is the store refusing its
        checkpoint, inside the same transaction that would have written it."""
        StepWorker.reset()
        host_a = _Host(ttl_s=30)
        runtime = _runtime(tmp_path, StepWorker, guard=host_a)
        db = runtime._event_stream.store.db_path
        guard_b = InstanceGuard(SqliteClaimStore(db), ttl_s=30)
        run = asyncio.create_task(runtime.execute(_chain("StepWorker", sleep_a=0.6), query="q"))
        await _wait_until(lambda: bool(StepWorker.ran))  # node a is running
        (instance_id,) = list(host_a.guard._active)
        # A's lease "expired and was purged" while A kept running; B legitimately takes over.
        with contextlib.closing(sqlite3.connect(str(db))) as conn:
            conn.execute("DELETE FROM workflow_instance_claims WHERE instance_id = ?", (instance_id,))
            conn.commit()
        async with guard_b.claim(instance_id, operation="resume") as b_handle:
            result = await asyncio.wait_for(run, timeout=10)
            assert await b_handle.verify() is True        # B's claim was never disturbed
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"
        assert "refused by the store" in result.metadata["claim_lost_reason"]
        assert StepWorker.ran == [("a", 1)]               # node b never started
        assert await _checkpoint_of(runtime, instance_id) is None
        assert _claim_rows(db) == 0  # A's release did not remove B's claim; B released its own

    async def test_a_run_that_finishes_without_exclusivity_does_not_report_success(self, tmp_path):
        host = _Host(make_store=lambda es: _ScriptedSqlite(es, verify_results=[False]))
        runtime = _runtime(tmp_path, StepWorker, guard=host)

        async def run(token):  # commits nothing, so the only verify() is the final one
            from core.workflow.runtime import WorkflowResult
            return WorkflowResult(success=True, workflow_id="w", instance_id="inst-final")

        result = await runtime._run_guarded(_definition("StepWorker"), "inst-final", "execute", run, None)
        assert result.success is False
        assert result.metadata["claim_failure"] == "claim_lost"
        assert host.store.verify_calls == 1

    async def test_cancelling_the_caller_stops_the_run_and_releases_the_claim(self, tmp_path):
        """Swallow-then-succeed worker: the first CancelledError is absorbed and node a
        finishes successfully, so only the token (cancelled on this path too) keeps node b
        from starting with nobody left waiting for the result."""
        StubbornStepWorker.reset()
        host = _Host(ttl_s=30)
        runtime = _runtime(tmp_path, StubbornStepWorker, guard=host, grace=3.0)
        db, guard = runtime._event_stream.store.db_path, host.guard
        task = asyncio.create_task(
            runtime.execute(_chain("StubbornStepWorker", sleep_a=0.5), query="q"))
        await _wait_until(lambda: bool(StubbornStepWorker.ran))  # the worker is inside node a
        assert _claim_rows(db) == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0.5)  # long enough for an escaped run to reach node b
        assert StubbornStepWorker.ran == [("a", 1)]
        assert _claim_rows(db) == 0 and guard.active_count == 0
        assert runtime._unstopped_runs == set()


# ── D-5: atomic fencing in the shared database ───────────────────────────────


def _rows(db, sql: str, *args) -> list:
    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        return conn.execute(sql, args).fetchall()


def _event_types(db) -> list:
    return [r[0] for r in _rows(db, "SELECT event_type FROM events ORDER BY sequence")]


def _stream_and_claims(tmp_path, clock=None):
    store = SQLiteEventStore(db_path=str(tmp_path / "events.db"), clock=clock or time.time)
    return EventStream(store), SqliteClaimStore.from_event_store(store), store


class TestAtomicFencing:

    async def test_a_live_fence_commits_the_event_and_broadcasts_it_after_commit(self, tmp_path):
        stream, claims, store = _stream_and_claims(tmp_path)
        seen = []
        stream.subscribe("*", lambda e: seen.append(e.event_type))
        out = await claims.acquire("i", holder_id="A", operation="execute", ttl_s=30)
        event = await stream.append(
            "t.protected", source="s", payload={"k": 1},
            fence=Fence("i", "A", out.fencing_token))
        assert event.sequence > 0
        assert _event_types(store.db_path) == ["t.protected"]
        await asyncio.sleep(0.05)
        assert seen == ["t.protected"]

    @pytest.mark.parametrize("how", ["no_claim", "wrong_token", "wrong_holder", "expired", "taken_over"])
    async def test_a_stale_fence_is_refused_with_no_prior_verify_and_nothing_is_written(
            self, tmp_path, how):
        """The store decides, in the write itself. There is deliberately NO verify() before
        the append here: a separate check could be overtaken, which is the whole point."""
        clock = _Clock()
        stream, claims, store = _stream_and_claims(tmp_path, clock)
        seen, rejected = [], []
        stream.subscribe("*", lambda e: seen.append(e.event_type))
        out = await claims.acquire("i", holder_id="A", operation="execute", ttl_s=10)
        token = out.fencing_token
        if how == "no_claim":
            await claims.release("i", holder_id="A")
        elif how == "wrong_token":
            token += 1
        elif how == "expired":
            clock.advance(10.5)
        elif how == "taken_over":
            clock.advance(10.5)
            assert (await claims.acquire("i", holder_id="B", operation="resume", ttl_s=10)).holder is None
        holder = "B" if how == "wrong_holder" else "A"
        with pytest.raises(FencedOutError):
            await stream.append(
                "t.protected", source="s", payload={},
                fence=Fence("i", holder, token, on_rejected=rejected.append))
        assert _event_types(store.db_path) == []
        await asyncio.sleep(0.05)
        assert seen == []                      # a refused write is never broadcast
        assert len(rejected) == 1              # and the holder was told, synchronously

    async def test_the_check_and_the_insert_are_one_statement_in_one_transaction(self, tmp_path, monkeypatch):
        import core.events.event_stream as es_module

        stream, claims, store = _stream_and_claims(tmp_path)
        out = await claims.acquire("i", holder_id="A", operation="execute", ttl_s=30)
        statements: list = []
        real_connect = sqlite3.connect

        def tracing_connect(*a, **k):
            conn = real_connect(*a, **k)
            conn.set_trace_callback(statements.append)
            return conn

        monkeypatch.setattr(es_module.sqlite3, "connect", tracing_connect)
        await stream.append("t.protected", source="s", payload={},
                            fence=Fence("i", "A", out.fencing_token))
        text = [s.strip().split()[0].upper() + " " + (s.split("FROM")[1].split()[0] if "FROM" in s and s.strip().upper().startswith("SELECT") else "") for s in statements]
        assert statements[0].strip().upper() == "BEGIN IMMEDIATE"      # write reservation FIRST
        assert statements[-1].strip().upper() == "COMMIT"
        inserts = [s for s in statements if s.strip().upper().startswith("INSERT")]
        assert len(inserts) == 1 and "WHERE EXISTS" in " ".join(inserts[0].split()).upper()
        assert "workflow_instance_claims" in inserts[0]                # the claim check is INSIDE it
        before_insert = statements[:statements.index(inserts[0])]
        assert not any("workflow_instance_claims" in s for s in before_insert)  # no separate read

    async def test_a_refusal_cannot_be_forgotten_by_a_caller_that_swallows_the_exception(self, tmp_path):
        stream, claims, store = _stream_and_claims(tmp_path)
        guard = InstanceGuard(claims, ttl_s=30, renew_interval_s=10)
        lost = []
        async with guard.claim("i", operation="execute", on_lost=lost.append) as handle:
            fence = handle.fence()
            await claims.release("i", holder_id=handle.holder_id)   # the claim is gone under it
            with contextlib.suppress(FencedOutError):               # a careless caller
                await stream.append("t.protected", source="s", payload={}, fence=fence)
            assert handle.lost is True and len(lost) == 1           # still recorded, synchronously
            assert "refused by the store" in handle.lost_reason
            with pytest.raises(FencedOutError):                     # and no further write is even tried
                handle.fence()

    async def test_an_ordinary_persistence_failure_is_not_a_loss_of_authority(self, tmp_path, monkeypatch):
        stream, claims, store = _stream_and_claims(tmp_path)
        guard = InstanceGuard(claims, ttl_s=30, renew_interval_s=10)

        def broken(event, fence):
            raise sqlite3.OperationalError("disk I/O error")

        monkeypatch.setattr(store, "_append_fenced_sync", broken)
        async with guard.claim("i", operation="execute") as handle:
            with pytest.raises(sqlite3.OperationalError):   # NOT FencedOutError, NOT swallowed here
                await stream.append("t.protected", source="s", payload={}, fence=handle.fence())
            assert handle.lost is False                     # the claim itself is intact

    async def test_a_store_that_cannot_fence_refuses_instead_of_ignoring_the_fence(self, tmp_path):
        class NoFence(SQLiteEventStore):
            @property
            def supports_fencing(self) -> bool:
                return False

        stream = EventStream(NoFence(db_path=str(tmp_path / "e.db")))
        with pytest.raises(FencingUnsupportedError):
            await stream.append("t.protected", source="s", payload={}, fence=Fence("i", "A", 1))
        assert _event_types(str(tmp_path / "e.db")) == []

    def test_a_takeover_never_lets_the_stale_holder_commit_after_it(self, tmp_path):
        """Competing fenced writes and takeover have a deterministic serialization point.

        A may already own the SQLite writer reservation when B requests takeover. That
        in-flight append must finish before B's transaction. Once B commits the new claim
        and marker, A resumes and its next append must be refused. Parking A at the
        transaction boundary after B requests takeover avoids relying on SQLite writer
        fairness under an unbounded stream of short WAL transactions (which is different
        across Windows and POSIX).
        """
        for round_no in range(30):
            db = tmp_path / f"race{round_no}.db"
            store = SQLiteEventStore(db_path=str(db))
            claims = SqliteClaimStore.from_event_store(store)
            token = claims._acquire_sync("i", "A", "execute", 60).fencing_token
            fence = Fence("i", "A", token)
            barrier = threading.Barrier(2)
            takeover_started = threading.Event()
            takeover_committed = threading.Event()
            outcome: dict = {
                "refused": False,
                "written": 0,
                "takeover_error": None,
                "stale_worker_error": None,
            }

            def stale_holder():
                try:
                    barrier.wait()
                    n = 0
                    while True:
                        try:
                            store._append_fenced_sync(StreamEvent(
                                event_id=f"a-{n}", event_type="a.write", source="A",
                                timestamp=time.time(), payload={"n": n}), fence)
                            outcome["written"] += 1
                            n += 1
                        except FencedOutError:
                            outcome["refused"] = True
                            return

                        # Let the operation already in flight finish. Then park at the
                        # transaction boundary until B has atomically committed takeover.
                        if takeover_started.is_set():
                            if not takeover_committed.wait(30):
                                outcome["stale_worker_error"] = (
                                    "takeover did not finish within 30 seconds"
                                )
                                return
                            if outcome["takeover_error"] is not None:
                                return
                except BaseException as exc:
                    outcome["stale_worker_error"] = repr(exc)

            def new_claimant():
                barrier.wait()
                time.sleep((round_no % 7) * 0.0007)
                takeover_started.set()
                try:
                    with contextlib.closing(
                        sqlite3.connect(str(db), timeout=30, isolation_level=None)
                    ) as c:
                        c.execute("PRAGMA busy_timeout = 30000")
                        c.execute("BEGIN IMMEDIATE")
                        c.execute("DELETE FROM workflow_instance_claims WHERE instance_id = 'i'")
                        c.execute("UPDATE workflow_claim_epoch SET value = value + 1 WHERE id = 1")
                        new_token = c.execute(
                            "SELECT value FROM workflow_claim_epoch WHERE id = 1"
                        ).fetchone()[0]
                        now = time.time()
                        c.execute(
                            "INSERT INTO workflow_instance_claims "
                            "(instance_id, holder_id, host, pid, operation, acquired_at, "
                            "lease_expires_at, fencing_token) "
                            "VALUES ('i', 'B', 'h', 1, 'resume', ?, ?, ?)",
                            (now, now + 60, new_token),
                        )
                        c.execute(
                            "INSERT INTO events "
                            "(event_id, event_type, source, timestamp, payload, checkpoint) "
                            "VALUES ('takeover', 'takeover.marker', 'B', ?, '{}', '')",
                            (now,),
                        )
                        c.execute("COMMIT")
                except BaseException as exc:
                    outcome["takeover_error"] = repr(exc)
                finally:
                    takeover_committed.set()

            a = threading.Thread(target=stale_holder)
            b = threading.Thread(target=new_claimant)
            a.start()
            b.start()
            a.join(60)
            b.join(60)
            assert not a.is_alive() and not b.is_alive()
            assert outcome["takeover_error"] is None, (
                f"round {round_no}: takeover transaction failed: {outcome['takeover_error']}"
            )
            assert outcome["stale_worker_error"] is None, (
                f"round {round_no}: stale writer failed unexpectedly: "
                f"{outcome['stale_worker_error']}"
            )
            assert outcome["refused"] is True
            marker_rows = _rows(
                db, "SELECT sequence FROM events WHERE event_type = 'takeover.marker'"
            )
            assert len(marker_rows) == 1, f"round {round_no}: takeover marker missing"
            marker = marker_rows[0][0]
            late = _rows(
                db, "SELECT COUNT(*) FROM events WHERE source = 'A' AND sequence > ?", marker
            )[0][0]
            assert late == 0, (
                f"round {round_no}: the stale holder committed {late} event(s) after takeover"
            )
            assert _rows(
                db, "SELECT COUNT(*) FROM events WHERE source = 'A'"
            )[0][0] == outcome["written"]


class TestOutcomeEventsAreProtected:
    """C3. A holder that lost its claim cannot publish a success (or any outcome) record."""

    PROTECTED = ("execution.completed", "execution.failed", "execution.node.completed",
                 "workflow.completed", "system.checkpoint")

    @pytest.mark.parametrize("takeover_before", ["execution.completed", "workflow.completed"])
    async def test_a_takeover_between_the_last_checkpoint_and_the_outcome_events(
            self, tmp_path, takeover_before):
        """The node finished and its checkpoint is durable; THEN a newer claimant takes over,
        right before the workflow-level outcome events. None of them may be persisted."""
        StepWorker.reset()
        host = _Host(ttl_s=30)
        runtime = _runtime(tmp_path, StepWorker, guard=host)
        db = runtime._event_stream.store.db_path
        guard_b = InstanceGuard(SqliteClaimStore(db), ttl_s=30)
        original = runtime._emit_event
        b_claim: list = []

        async def takeover_then_emit(event_type, payload, **kw):
            if event_type == takeover_before and not b_claim:
                (instance_id,) = list(host.guard._active)
                with contextlib.closing(sqlite3.connect(str(db))) as conn:
                    conn.execute("DELETE FROM workflow_instance_claims WHERE instance_id = ?",
                                 (instance_id,))
                    conn.commit()
                cm = guard_b.claim(instance_id, operation="resume")
                await cm.__aenter__()
                b_claim.append(cm)
            await original(event_type, payload, **kw)

        runtime._emit_event = takeover_then_emit
        try:
            result = await asyncio.wait_for(
                runtime.execute(_definition("StepWorker"), query="q"), timeout=10)
        finally:
            for cm in b_claim:
                await cm.__aexit__(None, None, None)
        assert b_claim, "the takeover hook never fired"
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"
        rows = _rows(db, "SELECT event_type, source FROM events")
        # the worker-level execution.completed (source ExecutionRuntime) was written while the
        # claim was still live and is legitimate; the workflow-level outcome records are not
        assert ("workflow.completed", "WorkflowRuntime") not in rows
        assert ("execution.failed", "WorkflowRuntime") not in rows
        root_completed = ("execution.completed", "WorkflowRuntime") in rows
        assert root_completed == (takeover_before == "workflow.completed")  # only what preceded it

    async def test_a_newer_claimant_means_no_success_indication_of_any_kind(self, tmp_path):
        StepWorker.reset()
        host = _Host(ttl_s=30)
        runtime = _runtime(tmp_path, StepWorker, guard=host)
        db = runtime._event_stream.store.db_path
        broadcast: list = []
        runtime._event_stream.subscribe("*", lambda e: broadcast.append(e.event_type))
        guard_b = InstanceGuard(SqliteClaimStore(db), ttl_s=30)
        run = asyncio.create_task(runtime.execute(_chain("StepWorker", sleep_a=0.6), query="q"))
        await _wait_until(lambda: bool(StepWorker.ran))  # node a is running
        (instance_id,) = list(host.guard._active)
        with contextlib.closing(sqlite3.connect(str(db))) as conn:
            conn.execute("DELETE FROM workflow_instance_claims WHERE instance_id = ?", (instance_id,))
            conn.commit()
        async with guard_b.claim(instance_id, operation="resume"):
            result = await asyncio.wait_for(run, timeout=10)
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"
        assert StepWorker.ran == [("a", 1)]             # node b never started
        persisted = set(_event_types(db))
        assert not persisted & set(self.PROTECTED)
        completed_status = [r for r in _rows(
            db, "SELECT payload FROM events WHERE event_type IN "
                "('execution.node.status', 'execution.node.completed')")
            if '"status": "completed"' in r[0]]
        assert completed_status == []                    # no node or root reported COMPLETED
        await asyncio.sleep(0.05)
        assert not set(broadcast) & set(self.PROTECTED)  # and nothing was broadcast either

    async def test_a_worker_that_swallows_the_cancel_and_succeeds_publishes_nothing(self, tmp_path):
        """The ordering gap the second review named: the worker reports success AFTER its
        claim was lost, so the node-completion report comes before the checkpoint write.
        Both must be refused; node b must not start; the graph must not show the root done."""
        from core.runtime.execution_graph import ExecutionStatus, execution_registry

        StubbornStepWorker.reset()
        runtime = _runtime(tmp_path, StubbornStepWorker, guard=TestLostClaimEnforcement._losing_guard(
            started=lambda: bool(StubbornStepWorker.ran)))
        result = await asyncio.wait_for(
            runtime.execute(_chain("StubbornStepWorker", sleep_a=0.4), query="q"), timeout=10)
        db = runtime._event_stream.store.db_path
        assert StubbornStepWorker.ran == [("a", 1)] and result.metadata["claim_failure"] == "claim_lost"
        assert not set(_event_types(db)) & set(self.PROTECTED)
        root = execution_registry.get(result.instance_id).root
        assert root.status in (ExecutionStatus.FAILED, ExecutionStatus.CANCELLED)

    def test_every_progress_monitor_in_the_workflow_runtime_carries_a_fence_provider(self):
        """Structural tripwire: a ProgressMonitor built without a fence provider would publish
        COMPLETED reports unprotected (this was a real omission: one monitor per node)."""
        import ast

        source = (REPO_ROOT / "core" / "workflow" / "runtime.py").read_text(encoding="utf-8")
        calls = [n for n in ast.walk(ast.parse(source))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "ProgressMonitor"]
        assert len(calls) >= 2
        for call in calls:
            assert "fence_provider" in {k.arg for k in call.keywords}, \
                f"ProgressMonitor at runtime.py:{call.lineno} has no fence_provider"

    async def test_an_ordinary_checkpoint_failure_keeps_its_containment(self, tmp_path, monkeypatch):
        from core.workflow.runtime import WorkflowResult

        host = _Host(ttl_s=30)
        runtime = _runtime(tmp_path, StepWorker, guard=host)
        store = runtime._event_stream.store
        saved: list = []

        def broken(event, fence):
            raise sqlite3.OperationalError("disk I/O error")

        monkeypatch.setattr(store, "_append_fenced_sync", broken)

        async def run(token):
            saved.append(await runtime._save_checkpoint(
                "inst-x", "w", {"a": WorkflowNodeState(node_id="a", status=NodeStatus.PENDING)}))
            return WorkflowResult(success=True, workflow_id="w", instance_id="inst-x")

        result = await runtime._run_guarded(_definition("StepWorker"), "inst-x", "execute", run, None)
        assert saved == [False]                 # not written, and reported as such
        assert result.success is True           # failure containment is unchanged (no loss of authority)


class NativeCancelWorker(AbstractCognitiveWorker):
    """execute() lets a native cancellation propagate (post-#128 behaviour)."""

    worker_type = "NativeCancelWorker"
    started = False

    async def execute(self, context):  # type: ignore[override]
        type(self).started = True
        await asyncio.sleep(3600)
        return WorkerResult(success=True)

    async def _run(self, context: WorkerContext) -> WorkerResult:  # pragma: no cover
        return WorkerResult(success=True)


class TestNativeCancellationAfterClaimLoss:
    """Integration with main #128: a worker that propagates CancelledError."""

    async def test_the_run_is_finalized_the_watchdog_stopped_and_nothing_is_reported_done(
            self, tmp_path, monkeypatch):
        from core.runtime.execution_graph import ExecutionStatus, execution_registry
        from core.runtime.watchdog import GraphExecutionWatchdog

        stops: list = []
        real_stop = GraphExecutionWatchdog.stop

        async def counting_stop(self):
            stops.append(1)
            return await real_stop(self)

        monkeypatch.setattr(GraphExecutionWatchdog, "stop", counting_stop)
        NativeCancelWorker.started = False
        runtime = _runtime(tmp_path, NativeCancelWorker, guard=TestLostClaimEnforcement._losing_guard(
            started=lambda: NativeCancelWorker.started))
        result = await asyncio.wait_for(
            runtime.execute(_chain("NativeCancelWorker"), query="q"), timeout=10)
        db = runtime._event_stream.store.db_path
        assert result.success is False and result.metadata["claim_failure"] == "claim_lost"
        assert result.metadata["claim_stopped"] is True
        assert stops, "the watchdog was left running"
        graph = execution_registry.get(result.instance_id)
        assert graph.root.status is ExecutionStatus.CANCELLED   # not 'running', not 'completed'
        types = _event_types(db)
        assert "execution.completed" not in types               # #128: none for a cancelled invocation
        assert not set(types) & set(TestOutcomeEventsAreProtected.PROTECTED)
        assert _claim_rows(db) == 0                              # the claim was released
        assert runtime._unstopped_runs == set()


# ── D-5: migration of the standalone claims database ─────────────────────────


def _legacy_db(path, *, epoch: int, live_claim: bool = False, clock=time.time) -> None:
    store = SqliteClaimStore(str(path), clock=clock)
    with contextlib.closing(store._connect()) as conn:
        conn.execute("UPDATE workflow_claim_epoch SET value = ? WHERE id = 1", (epoch,))
        if live_claim:
            now = clock()
            conn.execute(
                "INSERT INTO workflow_instance_claims (instance_id, holder_id, host, pid, operation, "
                "acquired_at, lease_expires_at, fencing_token) VALUES ('i', 'old', 'h', 1, 'execute', ?, ?, ?)",
                (now, now + 600, epoch))


def _epoch(db) -> int:
    return _rows(db, "SELECT value FROM workflow_claim_epoch WHERE id = 1")[0][0]


class TestLegacyClaimsMigration:

    def test_the_fencing_epoch_survives_the_move_and_is_never_reset(self, tmp_path):
        legacy = tmp_path / "workflow_claims.db"
        _legacy_db(legacy, epoch=41)
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"))
        guard = InstanceGuard.from_scope("host", event_store=events, legacy_db_path=str(legacy))
        assert _epoch(events.db_path) == 41
        out = asyncio.run(guard._store.acquire("x", holder_id="n", operation="execute", ttl_s=10))
        assert out.fencing_token == 42                   # strictly above every legacy token
        assert not legacy.exists() and (tmp_path / "workflow_claims.db.migrated").exists()  # retained, inactive

    def test_a_higher_new_epoch_is_kept(self, tmp_path):
        legacy = tmp_path / "workflow_claims.db"
        _legacy_db(legacy, epoch=5)
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"))
        claims = SqliteClaimStore.from_event_store(events)
        with contextlib.closing(claims._connect()) as conn:
            conn.execute("UPDATE workflow_claim_epoch SET value = 90 WHERE id = 1")
        assert migrate_legacy_claim_epoch(claims, str(legacy)) == 5
        assert _epoch(events.db_path) == 90               # max(), never a reset to the legacy value

    def test_it_refuses_while_the_legacy_file_records_a_live_claim(self, tmp_path):
        legacy = tmp_path / "workflow_claims.db"
        _legacy_db(legacy, epoch=9, live_claim=True)
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"))
        with pytest.raises(ClaimMigrationError, match="unexpired"):
            InstanceGuard.from_scope("host", event_store=events, legacy_db_path=str(legacy))
        assert legacy.exists() and _epoch(events.db_path) == 0     # nothing moved, nothing renamed

    def test_it_fails_closed_on_an_unreadable_legacy_file(self, tmp_path):
        legacy = tmp_path / "workflow_claims.db"
        legacy.write_bytes(b"this is not a sqlite database" * 50)
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"))
        with pytest.raises(ClaimMigrationError, match="could not be read"):
            InstanceGuard.from_scope("host", event_store=events, legacy_db_path=str(legacy))

    def test_no_legacy_file_is_nothing_to_do_and_a_rerun_is_harmless(self, tmp_path):
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"))
        claims = SqliteClaimStore.from_event_store(events)
        assert migrate_legacy_claim_epoch(claims, str(tmp_path / "absent.db")) is None
        legacy = tmp_path / "workflow_claims.db"
        _legacy_db(legacy, epoch=3)
        assert migrate_legacy_claim_epoch(claims, str(legacy)) == 3
        assert migrate_legacy_claim_epoch(claims, str(legacy)) is None   # file was retired
        assert _epoch(events.db_path) == 3

    def test_tokens_stay_monotonic_through_purge_restart_and_migration(self, tmp_path):
        """C1, end to end: an old token, the migration, a purge and a restart."""
        legacy = tmp_path / "workflow_claims.db"
        _legacy_db(legacy, epoch=12)
        clock = _Clock()
        events = SQLiteEventStore(db_path=str(tmp_path / "events.db"), clock=clock)
        guard = InstanceGuard.from_scope("host", event_store=events, legacy_db_path=str(legacy))
        t1 = asyncio.run(guard._store.acquire("i", holder_id="A", operation="execute", ttl_s=10)).fencing_token
        clock.advance(10.5)
        t2 = asyncio.run(guard._store.acquire("i", holder_id="B", operation="resume", ttl_s=10)).fencing_token
        clock.advance(10.5)
        asyncio.run(guard._store.acquire("other", holder_id="C", operation="execute", ttl_s=10))  # purges B
        reopened = SqliteClaimStore.from_event_store(SQLiteEventStore(db_path=events.db_path, clock=clock))
        t3 = asyncio.run(reopened.acquire("i", holder_id="D", operation="execute", ttl_s=10)).fencing_token
        assert 12 < t1 < t2 < t3



# ── Two real processes ───────────────────────────────────────────────────────


class TestCrossProcessFencing:

    async def test_a_real_process_whose_lease_expires_is_refused_by_the_store(self, tmp_path):
        """Two real processes on one events database. The child publishes protected events and
        never renews; when its lease runs out the STORE refuses its next write. Then the parent
        takes over with a larger token and writes; every child event precedes the parent's."""
        db = str(tmp_path / "events.db")
        store = SQLiteEventStore(db_path=db)
        child = subprocess.Popen(
            [sys.executable, str(REPO_ROOT / "tests" / "_fenced_writer_child.py"),
             str(REPO_ROOT), db, "inst-fence", "1.0"],
            stdout=subprocess.PIPE, text=True,
        )
        watchdog = threading.Timer(60, child.kill)  # never let a broken child hang the suite
        watchdog.start()
        try:
            claimed = child.stdout.readline().split()
            assert claimed[0] == "CLAIMED"
            child_token = int(claimed[1])
            refused = child.stdout.readline().split()       # blocks until the lease has run out
            assert refused[0] == "REFUSED"
            assert child.wait(timeout=30) == 0
            written = int(refused[1])
            assert written >= 1
            assert _rows(db, "SELECT COUNT(*) FROM events WHERE source = 'child'")[0][0] == written

            claims = SqliteClaimStore.from_event_store(store)
            took = await claims.acquire("inst-fence", holder_id="parent", operation="resume", ttl_s=30)
            assert took.holder is None and took.fencing_token > child_token
            event = await EventStream(store).append(
                "parent.write", source="parent", payload={},
                fence=Fence("inst-fence", "parent", took.fencing_token))
            last_child = _rows(db, "SELECT MAX(sequence) FROM events WHERE source = 'child'")[0][0]
            assert last_child < event.sequence               # nothing from the child after takeover
        finally:
            watchdog.cancel()
            if child.poll() is None:
                child.kill()
            child.wait()
            child.stdout.close()


class TestCrossProcess:

    async def test_claim_held_by_another_process_blocks_survives_renewal_and_dies_with_it(self, tmp_path):
        db = str(tmp_path / "claims.db")
        # Leave enough room for Windows CI scheduling jitter while still
        # proving that the live child renews beyond the original lease window.
        ttl = 5.0
        child = subprocess.Popen(
            [sys.executable, str(REPO_ROOT / "tests" / "_instance_claim_child.py"),
             str(REPO_ROOT), db, "inst-xproc", str(ttl)],
            stdout=subprocess.PIPE, text=True,
        )
        watchdog = threading.Timer(60, child.kill)  # never let a broken child hang the suite
        watchdog.start()
        try:
            assert child.stdout.readline().strip() == "CLAIMED"
            parent = InstanceGuard(SqliteClaimStore(db), ttl_s=ttl)

            with pytest.raises(InstanceBusyError) as err:
                await _enter(parent, "inst-xproc", "resume")
            assert err.value.scope is ClaimScope.HOST
            assert err.value.holder.pid == child.pid  # refused because of the OTHER process

            await asyncio.sleep(ttl * 1.6)  # past the lease: only the child's heartbeat keeps it live
            with pytest.raises(InstanceBusyError):
                await _enter(parent, "inst-xproc", "resume")

            child.kill()  # hard kill: no cleanup, no release
            child.wait(timeout=10)
            deadline = time.monotonic() + ttl + 5
            while True:
                try:
                    async with parent.claim("inst-xproc", operation="resume") as taken:
                        # the new claimant holds a strictly newer fencing token
                        assert taken.fencing_token is not None
                        break
                except InstanceBusyError:
                    assert time.monotonic() < deadline, "lease of a killed holder never expired"
                    await asyncio.sleep(0.1)
        finally:
            watchdog.cancel()
            if child.poll() is None:
                child.kill()
            child.stdout.close()
