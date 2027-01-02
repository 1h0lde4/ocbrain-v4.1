"""tests/core/events/test_event_stream.py — dedicated EventStream coverage (DEBT-008).

DEBT-008 (KNOWN_ISSUES.md): ``core/events/event_stream.py`` had no test file of
its own.  It was only exercised incidentally as a constructor dependency of
other subsystems' tests, so a regression in append ordering, replay,
checkpoint retrieval, pub/sub or WAL persistence could slip through while
every other suite stayed green.  EventStream is the Law 2 audit record and the
basis of checkpoint/resume (DEBT-003), so it is covered here directly.

Scope: ``StreamEvent``, the ``EventStore`` contract, ``SQLiteEventStore`` and
``EventStream`` (pub/sub, replay, checkpoints, stats, singleton).

Deliberately NOT repeated here (already covered, with their own fixtures, in
``tests/test_workflow_instance_guard.py``): the fenced-append / claim
machinery of DEBT-028 / ADR-KERNEL-10 (``TestAtomicFencing`` and neighbours).
This file only pins the non-fenced behaviour and the ``EventStore`` default
that refuses to pretend to fence.

Every database lives under pytest's ``tmp_path``; nothing touches the real
``.data/`` tree.  Timestamps are explicit wherever ordering or a time window
matters.  The few tests that check a default ``time.time()`` timestamp only
bound it between two readings of the clock, and nothing uses ``sleep``.
"""
import asyncio
import dataclasses
import json
import logging
import pathlib
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing
from typing import Any, AsyncIterator, Dict, List, Optional

import pytest

import core.events.event_stream as event_stream_module
from core.events.event_stream import (
    EventStore,
    EventStream,
    SQLiteEventStore,
    StreamEvent,
    get_event_stream,
)
from core.events.fencing import Fence, FencingUnsupportedError
from core.workflow.instance_guard import SqliteClaimStore   # the claims fencing checks

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
STREAM_LOGGER = "ocbrain.events.stream"

async_test = pytest.mark.asyncio


# ── helpers ───────────────────────────────────────────────────────────────────

def _ev(event_type: str = "t.event", source: str = "S", *,
        ts: Optional[float] = None,
        payload: Optional[Dict[str, Any]] = None,
        checkpoint: str = "",
        event_id: Optional[str] = None) -> StreamEvent:
    """A StreamEvent with an explicit, deterministic timestamp when given."""
    extra: Dict[str, Any] = {}
    if ts is not None:
        extra["timestamp"] = ts
    if event_id is not None:
        extra["event_id"] = event_id
    return StreamEvent(event_type=event_type, source=source,
                       payload=payload or {}, checkpoint=checkpoint, **extra)


async def _collect(events: AsyncIterator[StreamEvent]) -> List[StreamEvent]:
    return [e async for e in events]


def _logged(records: List[logging.LogRecord], *needles: str) -> bool:
    """True if an ERROR record mentions every needle, in its message or in the
    exception attached to it (so the tests do not pin the log wording)."""
    for record in records:
        text = record.getMessage()
        if record.exc_info and record.exc_info[1] is not None:
            text += " " + str(record.exc_info[1])
        if record.levelno >= logging.ERROR and all(n in text for n in needles):
            return True
    return False


class _ListStore(EventStore):
    """Minimal in-memory EventStore.

    Proves EventStream depends only on the ``EventStore`` contract (the FA §8
    Risk 5 promise that SQLite can later be swapped), and lets a test make the
    persistence step fail deterministically.
    """

    def __init__(self, fail_on_append: Optional[Exception] = None) -> None:
        self.events: List[StreamEvent] = []
        self._fail = fail_on_append

    async def append(self, event: StreamEvent) -> int:
        if self._fail is not None:
            raise self._fail
        seq = len(self.events) + 1
        self.events.append(dataclasses.replace(event, sequence=seq))
        return seq

    async def query(self, *, event_type=None, source=None, since=None,
                    until=None, limit=100,
                    payload_workflow_id=None) -> List[StreamEvent]:
        rows = [e for e in reversed(self.events)
                if event_type is None or e.event_type == event_type]
        return rows[:limit]

    async def replay(self, since_sequence: int = 0) -> AsyncIterator[StreamEvent]:
        for e in list(self.events):
            if e.sequence > since_sequence:
                yield e

    async def get_checkpoint(self, name: str) -> Optional[StreamEvent]:
        for e in reversed(self.events):
            if e.checkpoint == name:
                return e
        return None

    async def count(self) -> int:
        return len(self.events)

    async def close(self) -> None:
        return None


class _YieldingStore(_ListStore):
    """A store whose ``append`` suspends once before persisting, like a real backend
    waiting on I/O.  It records exactly the event it was handed, which makes the
    window between "append() called" and "event persisted" deterministic."""

    async def append(self, event: StreamEvent) -> int:
        await asyncio.sleep(0)
        return await super().append(event)


@pytest.fixture
def db_path(tmp_path) -> str:
    return str(tmp_path / "events" / "stream.db")


@pytest.fixture
def store(db_path) -> SQLiteEventStore:
    return SQLiteEventStore(db_path=db_path)


@pytest.fixture
def stream(store) -> EventStream:
    return EventStream(store=store)


@pytest.fixture
def stream_errors():
    """Capture ERROR records of the EventStream logger directly.

    Attached to the named logger rather than relying on propagation to the
    root logger, so it keeps working if the project's logging setup changes.
    """
    records: List[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    logger = logging.getLogger(STREAM_LOGGER)
    handler = _Capture(level=logging.ERROR)
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.ERROR)
    try:
        yield records
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)


async def _seed_window(store: SQLiteEventStore) -> None:
    """Four events at ts 10/20/30/40 with mixed type, source and workflow ids."""
    await store.append(_ev("a.start", "W1", ts=10.0, payload={"workflow_id": "wf1"}))
    await store.append(_ev("a.done", "W1", ts=20.0, payload={"workflow_id": "wf1"}))
    await store.append(_ev("a.start", "W2", ts=30.0, payload={"workflow_id": "wf2"}))
    await store.append(_ev("b.note", "W2", ts=40.0, payload={}))


# ── StreamEvent ───────────────────────────────────────────────────────────────

class TestStreamEvent:

    def test_defaults_give_a_unique_id_a_timestamp_and_an_unshared_payload(self):
        before = time.time()
        a, b = StreamEvent(), StreamEvent()
        after = time.time()

        assert a.event_id != b.event_id
        uuid.UUID(a.event_id)                       # a well-formed UUID
        assert before <= a.timestamp <= after
        assert (a.event_type, a.source, a.checkpoint, a.sequence) == ("", "", "", 0)
        assert a.payload == {} and a.payload is not b.payload

    def test_event_is_immutable(self):
        event = StreamEvent(event_type="x")
        with pytest.raises(dataclasses.FrozenInstanceError):
            event.event_type = "y"          # type: ignore[misc]
        with pytest.raises(dataclasses.FrozenInstanceError):
            event.sequence = 5              # type: ignore[misc]

    def test_to_dict_from_dict_round_trip(self):
        original = StreamEvent(
            event_id="e1", event_type="worker.started", source="W",
            timestamp=123.5, payload={"a": [1, 2], "b": {"c": None}},
            checkpoint="cp", sequence=7,
        )
        as_dict = original.to_dict()

        assert isinstance(as_dict["payload"], str)          # stored as JSON text
        assert json.loads(as_dict["payload"]) == original.payload
        assert StreamEvent.from_dict(as_dict) == original

    def test_to_dict_stringifies_non_json_values_instead_of_raising(self):
        class Marker:
            def __str__(self) -> str:
                return "marker-str"

        event = StreamEvent(payload={"path": pathlib.PurePosixPath("/x/y"),
                                     "obj": Marker()})
        stored = json.loads(event.to_dict()["payload"])

        assert stored == {"path": "/x/y", "obj": "marker-str"}

    def test_from_dict_accepts_an_already_decoded_payload(self):
        assert StreamEvent.from_dict({"payload": {"k": 1}}).payload == {"k": 1}

    def test_from_dict_replaces_corrupt_payload_json_with_an_empty_dict(self):
        assert StreamEvent.from_dict({"payload": "{not json"}).payload == {}

    def test_from_dict_fills_every_missing_field_with_a_default(self):
        before = time.time()
        event = StreamEvent.from_dict({})
        after = time.time()

        uuid.UUID(event.event_id)
        assert (event.event_type, event.source, event.checkpoint) == ("", "", "")
        assert event.payload == {} and event.sequence == 0
        assert before <= event.timestamp <= after

    def test_from_dict_coerces_numeric_fields(self):
        event = StreamEvent.from_dict({"timestamp": "12.5", "sequence": "3"})
        assert event.timestamp == 12.5 and isinstance(event.timestamp, float)
        assert event.sequence == 3 and isinstance(event.sequence, int)


# ── EventStore contract ───────────────────────────────────────────────────────

class TestEventStoreContract:

    def test_the_abstract_base_cannot_be_instantiated(self):
        with pytest.raises(TypeError):
            EventStore()                    # type: ignore[abstract]

    @async_test
    async def test_a_store_does_not_claim_fencing_by_default(self):
        store = _ListStore()
        assert store.supports_fencing is False
        fence = Fence(instance_id="i", holder_id="h", fencing_token=1)
        with pytest.raises(FencingUnsupportedError):
            await store.append_fenced(_ev(), fence=fence)
        assert await store.count() == 0     # nothing written by the refusal

    @async_test
    async def test_event_stream_works_over_any_conforming_store(self):
        stream = EventStream(store=_ListStore())
        seen: List[StreamEvent] = []
        stream.subscribe("*", seen.append)

        first = await stream.append("a", payload={"n": 1})
        await stream.create_checkpoint("cp1", payload={"s": 1})

        assert first.sequence == 1
        assert [e.sequence for e in await _collect(stream.replay())] == [1, 2]
        assert (await stream.get_checkpoint("cp1")).payload == {"s": 1}
        assert [e.event_type for e in seen] == ["a", "system.checkpoint"]


# ── SQLiteEventStore: construction, schema, WAL ───────────────────────────────

class TestSQLiteStoreInit:

    def test_creates_the_parent_directories_and_the_database_file(self, tmp_path):
        path = tmp_path / "a" / "b" / "stream.db"
        SQLiteEventStore(db_path=str(path))
        assert path.is_file()

    @async_test
    async def test_a_bare_filename_is_created_in_the_working_directory(
            self, tmp_path, monkeypatch):
        """A path with no directory part has nothing to create.  It used to crash in
        ``os.makedirs('')`` (DEBT-008 observation a)."""
        monkeypatch.chdir(tmp_path)

        bare = SQLiteEventStore("stream.db")
        await bare.append(_ev("a", ts=1.0))

        assert (tmp_path / "stream.db").is_file()
        assert [e.event_type for e in await bare.query()] == ["a"]

    def test_database_is_in_wal_mode(self, store, db_path):
        with closing(sqlite3.connect(db_path)) as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"

    def test_schema_has_the_expected_columns_and_indexes(self, store, db_path):
        with closing(sqlite3.connect(db_path)) as conn:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(events)")}
            indexes = {row[1] for row in conn.execute("PRAGMA index_list(events)")}

        assert columns == {"sequence", "event_id", "event_type", "source",
                           "timestamp", "payload", "checkpoint"}
        assert {"idx_events_type", "idx_events_timestamp",
                "idx_events_checkpoint", "idx_events_workflow_id"} <= indexes

    def test_exposes_its_path_a_canonical_backend_key_and_fencing_support(
            self, store, db_path, tmp_path):
        # The backend key is how a claim store proves it shares this database
        # (ADR-KERNEL-10): the same file reached through a different spelling
        # of the path must yield the same key.
        alias = str(tmp_path / "events" / ".." / "events" / "stream.db")
        assert store.db_path == db_path
        assert SQLiteEventStore(db_path=alias).backend_key == store.backend_key
        other = SQLiteEventStore(db_path=str(tmp_path / "other" / "stream.db"))
        assert other.backend_key != store.backend_key   # ...and a different file differs
        assert store.supports_fencing is True


# ── SQLiteEventStore: append / count ──────────────────────────────────────────

class TestSQLiteStoreAppend:

    @async_test
    async def test_sequences_start_at_one_and_increase_by_one(self, store):
        seqs = [await store.append(_ev(f"e{i}")) for i in range(5)]
        assert seqs == [1, 2, 3, 4, 5]
        assert await store.count() == 5

    @async_test
    async def test_an_empty_store_counts_zero(self, store):
        assert await store.count() == 0

    @async_test
    async def test_a_caller_supplied_sequence_is_ignored(self, store):
        forged = dataclasses.replace(_ev("x"), sequence=999)
        assigned = await store.append(forged)

        assert assigned == 1
        [stored] = await store.query()
        assert stored.sequence == 1

    @async_test
    async def test_every_field_round_trips_through_storage(self, store):
        original = _ev("worker.finished", "Planner", ts=1234.5678,
                       payload={"msg": "héllo 日本語 ☃", "n": 1.5,
                                "nested": {"l": [1, None, True]}},
                       checkpoint="wf:1:step2")
        seq = await store.append(original)

        [stored] = await store.query()
        assert stored == dataclasses.replace(original, sequence=seq)

    @async_test
    async def test_a_duplicate_event_id_is_rejected_and_nothing_is_added(self, store):
        event = _ev("x", event_id="dup")
        await store.append(event)

        with pytest.raises(sqlite3.IntegrityError):
            await store.append(event)

        assert await store.count() == 1
        await store.append(_ev("y"))                 # the store is still usable
        assert await store.count() == 2

    @async_test
    async def test_concurrent_appends_all_persist_with_unique_sequences(self, store):
        events = [_ev(f"e{i}", ts=float(i + 1)) for i in range(40)]

        seqs = await asyncio.gather(*(store.append(e) for e in events))

        assert sorted(seqs) == list(range(1, 41))
        assert await store.count() == 40
        assert {e.event_id for e in await store.query(limit=100)} == \
            {e.event_id for e in events}

    @async_test
    async def test_reads_during_concurrent_writes_do_not_fail(self, store):
        await store.append(_ev("seed", ts=1.0))

        writes = [store.append(_ev(f"w{i}", ts=float(i + 2))) for i in range(20)]
        reads = [store.query(limit=5) for _ in range(20)]
        results = await asyncio.gather(*writes, *reads)

        assert await store.count() == 21
        assert all(isinstance(r, list) for r in results[20:])


# ── SQLiteEventStore: durability ──────────────────────────────────────────────

class TestSQLiteStoreDurability:

    @async_test
    async def test_events_survive_reopening_and_numbering_continues(self, db_path):
        first = SQLiteEventStore(db_path=db_path)
        seqs = [await first.append(_ev(f"e{i}", payload={"i": i})) for i in range(3)]

        reopened = SQLiteEventStore(db_path=db_path)

        assert await reopened.count() == 3
        replayed = await _collect(reopened.replay())
        assert [e.payload["i"] for e in replayed] == [0, 1, 2]
        assert await reopened.append(_ev("e3")) == seqs[-1] + 1

    @async_test
    async def test_reopening_does_not_wipe_existing_data(self, db_path):
        await SQLiteEventStore(db_path=db_path).append(_ev("keep"))
        SQLiteEventStore(db_path=db_path)
        SQLiteEventStore(db_path=db_path)

        assert await SQLiteEventStore(db_path=db_path).count() == 1

    @async_test
    async def test_sequence_numbers_are_never_reused_after_the_newest_row_is_removed(
            self, store, db_path):
        """Consumers resume from a remembered sequence (``replay(since_sequence=n)``);
        if a number were ever handed out twice they could skip a genuinely new
        event.  AUTOINCREMENT is what guarantees this."""
        for i in range(3):
            await store.append(_ev(f"e{i}"))
        with closing(sqlite3.connect(db_path)) as conn:     # an operator-style purge
            conn.execute("DELETE FROM events WHERE sequence = 3")
            conn.commit()

        assert await store.append(_ev("after-purge")) == 4

    @async_test
    async def test_close_is_a_harmless_no_op_and_data_stays_readable(self, db_path):
        store = SQLiteEventStore(db_path=db_path)
        await store.append(_ev("kept"))

        await store.close()

        assert await SQLiteEventStore(db_path=db_path).count() == 1

    @async_test
    async def test_appended_events_are_durable_after_the_process_dies(self, db_path):
        """Each append commits before returning: a process killed with
        ``os._exit`` (no close(), no atexit, no interpreter shutdown) must not
        lose any event it had already been told was appended."""
        child = (
            "import asyncio, os, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from core.events.event_stream import EventStream, SQLiteEventStore\n"
            "async def main():\n"
            "    s = EventStream(store=SQLiteEventStore(db_path=sys.argv[2]))\n"
            "    for i in range(3):\n"
            "        await s.append('crash.test', source='child', payload={'i': i})\n"
            "    os._exit(3)\n"
            "asyncio.run(main())\n"
        )
        proc = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-c", child, str(REPO_ROOT), db_path],
            capture_output=True, text=True, timeout=120, cwd=str(REPO_ROOT),
        )
        assert proc.returncode == 3, proc.stderr

        survivors = await _collect(SQLiteEventStore(db_path=db_path).replay())
        assert [e.payload["i"] for e in survivors] == [0, 1, 2]
        assert {e.source for e in survivors} == {"child"}


# ── SQLiteEventStore: query ───────────────────────────────────────────────────

class TestSQLiteStoreQuery:

    @async_test
    async def test_results_come_back_newest_first(self, store):
        await _seed_window(store)
        assert [e.timestamp for e in await store.query()] == [40.0, 30.0, 20.0, 10.0]

    @async_test
    async def test_filter_by_event_type(self, store):
        await _seed_window(store)
        got = await store.query(event_type="a.start")
        assert [e.timestamp for e in got] == [30.0, 10.0]

    @async_test
    async def test_filter_by_source(self, store):
        await _seed_window(store)
        got = await store.query(source="W2")
        assert [e.timestamp for e in got] == [40.0, 30.0]

    @async_test
    async def test_since_is_inclusive(self, store):
        await _seed_window(store)
        got = await store.query(since=20.0)
        assert [e.timestamp for e in got] == [40.0, 30.0, 20.0]

    @async_test
    async def test_until_is_inclusive(self, store):
        await _seed_window(store)
        got = await store.query(until=30.0)
        assert [e.timestamp for e in got] == [30.0, 20.0, 10.0]

    @async_test
    async def test_since_and_until_form_a_closed_window(self, store):
        await _seed_window(store)
        got = await store.query(since=20.0, until=30.0)
        assert [e.timestamp for e in got] == [30.0, 20.0]

    @async_test
    async def test_a_bound_of_zero_is_a_real_bound(self, store):
        """``until=0.0`` means "up to the epoch", not "no upper bound" (DEBT-008
        observation e).  Leaving a bound out is how the window stays open."""
        await store.append(_ev("before", ts=-1.0))      # an event before the epoch
        await store.append(_ev("epoch", ts=0.0))
        await _seed_window(store)

        # newest-first: ``epoch`` was stored after ``before``
        assert [e.event_type for e in await store.query(until=0.0)] == ["epoch", "before"]
        assert [e.event_type for e in await store.query(until=-1.0)] == ["before"]
        assert await store.query(until=-2.0) == []
        assert len(await store.query(since=0.0)) == 5        # inclusive; excludes "before"
        assert len(await store.query(since=-5.0)) == 6
        assert len(await store.query()) == 6                  # omitted bounds: open

    @async_test
    async def test_filters_combine_with_and(self, store):
        await _seed_window(store)
        got = await store.query(event_type="a.start", source="W2",
                                since=15.0, until=35.0)
        assert [e.timestamp for e in got] == [30.0]

    @async_test
    async def test_filter_by_payload_workflow_id(self, store):
        await _seed_window(store)
        assert [e.timestamp for e in await store.query(payload_workflow_id="wf1")] \
            == [20.0, 10.0]
        assert await store.query(payload_workflow_id="no-such-workflow") == []

    @async_test
    async def test_limit_keeps_the_newest_rows(self, store):
        await _seed_window(store)
        assert [e.timestamp for e in await store.query(limit=2)] == [40.0, 30.0]

    @async_test
    async def test_no_match_returns_an_empty_list(self, store):
        await _seed_window(store)
        assert await store.query(event_type="never.emitted") == []

    @async_test
    async def test_default_limit_is_100_but_replay_is_not_capped(self, store):
        """``query()`` returns newest-first rows and silently caps at 100 unless a
        ``limit`` is given, so a caller that compares counts or slices before and
        after an operation gets wrong answers once the log is longer than that:
        it must filter with ``since=``.  ``replay()`` and an explicit ``limit``
        are the unbounded alternatives."""
        for i in range(120):
            await store.append(_ev(f"e{i}", ts=float(i + 1)))

        capped = await store.query()
        assert len(capped) == 100
        assert capped[0].sequence == 120 and capped[-1].sequence == 21

        assert len(await store.query(limit=500)) == 120
        assert len(await _collect(store.replay())) == 120


# ── SQLiteEventStore: replay ──────────────────────────────────────────────────

class TestSQLiteStoreReplay:

    @async_test
    async def test_replay_of_an_empty_store_yields_nothing(self, store):
        assert await _collect(store.replay()) == []

    @async_test
    async def test_replay_yields_every_event_oldest_first_fully_hydrated(self, store):
        await _seed_window(store)

        replayed = await _collect(store.replay())

        assert [e.sequence for e in replayed] == [1, 2, 3, 4]
        assert [e.timestamp for e in replayed] == [10.0, 20.0, 30.0, 40.0]
        assert replayed[0].payload == {"workflow_id": "wf1"}
        assert all(isinstance(e, StreamEvent) for e in replayed)

    @async_test
    async def test_since_sequence_is_exclusive(self, store):
        await _seed_window(store)
        replayed = await _collect(store.replay(since_sequence=2))
        assert [e.sequence for e in replayed] == [3, 4]

    @async_test
    async def test_since_sequence_at_or_beyond_the_end_yields_nothing(self, store):
        await _seed_window(store)
        assert await _collect(store.replay(since_sequence=4)) == []
        assert await _collect(store.replay(since_sequence=99)) == []

    @async_test
    async def test_replay_reproduces_exactly_what_was_appended(self, store):
        originals = [_ev(f"t{i}", f"S{i}", ts=float(i + 1), payload={"i": i})
                     for i in range(5)]
        for event in originals:
            await store.append(event)

        replayed = await _collect(store.replay())

        assert replayed == [dataclasses.replace(e, sequence=i + 1)
                            for i, e in enumerate(originals)]


# ── SQLiteEventStore: checkpoints ─────────────────────────────────────────────

class TestSQLiteStoreCheckpoint:

    @async_test
    async def test_unknown_checkpoint_is_none(self, store):
        await store.append(_ev("plain"))
        assert await store.get_checkpoint("nope") is None

    @async_test
    async def test_latest_write_for_a_name_wins(self, store):
        await store.append(_ev("system.checkpoint", checkpoint="wf:1",
                               payload={"step": 1}))
        await store.append(_ev("system.checkpoint", checkpoint="wf:1",
                               payload={"step": 2}))

        got = await store.get_checkpoint("wf:1")

        assert got is not None
        assert got.payload == {"step": 2} and got.sequence == 2

    @async_test
    async def test_names_are_matched_exactly_not_by_prefix(self, store):
        await store.append(_ev("system.checkpoint", checkpoint="wf:10",
                               payload={"which": "ten"}))
        await store.append(_ev("system.checkpoint", checkpoint="wf:1",
                               payload={"which": "one"}))

        assert (await store.get_checkpoint("wf:1")).payload == {"which": "one"}
        assert (await store.get_checkpoint("wf:10")).payload == {"which": "ten"}
        assert await store.get_checkpoint("wf:") is None

    @async_test
    async def test_an_older_checkpoint_is_not_hidden_by_later_other_events(self, store):
        await store.append(_ev("system.checkpoint", checkpoint="wf:1",
                               payload={"step": 1}))
        for i in range(5):
            await store.append(_ev("noise", payload={"i": i}))

        assert (await store.get_checkpoint("wf:1")).payload == {"step": 1}

    @async_test
    async def test_an_empty_name_never_names_a_checkpoint(self, store):
        """Ordinary events are stored with ``checkpoint=''``; the empty name must not
        match them (DEBT-008 observation c).  There is no checkpoint called ''."""
        await store.append(_ev("ordinary", payload={"i": 1}))
        await store.append(_ev("system.checkpoint", checkpoint="wf:1",
                               payload={"step": 1}))
        await store.append(_ev("ordinary", payload={"i": 2}))

        assert await store.get_checkpoint("") is None


# ── EventStream: append ───────────────────────────────────────────────────────

class TestEventStreamAppend:

    @async_test
    async def test_returns_the_appended_event_with_its_assigned_sequence(self, stream):
        before = time.time()
        event = await stream.append("worker.started", source="W",
                                    payload={"k": 1})
        after = time.time()

        assert event.sequence == 1
        assert (event.event_type, event.source, event.checkpoint) == \
            ("worker.started", "W", "")
        assert event.payload == {"k": 1}
        uuid.UUID(event.event_id)
        assert before <= event.timestamp <= after
        assert await stream.query() == [event]

    @async_test
    async def test_payload_defaults_to_an_empty_dict(self, stream):
        event = await stream.append("bare")
        assert event.payload == {}
        assert (await stream.query())[0].payload == {}

    @async_test
    async def test_sequences_increase_across_appends(self, stream):
        seqs = [(await stream.append(f"e{i}")).sequence for i in range(4)]
        assert seqs == [1, 2, 3, 4]

    @async_test
    async def test_a_returned_event_is_immutable(self, stream):
        event = await stream.append("x")
        with pytest.raises(dataclasses.FrozenInstanceError):
            event.payload = {}              # type: ignore[misc]

    @async_test
    async def test_non_json_payload_values_are_stringified_on_storage(self, stream):
        await stream.append("x", payload={"where": pathlib.PurePosixPath("/a/b")})
        assert (await stream.query())[0].payload == {"where": "/a/b"}

    @async_test
    async def test_the_returned_event_is_exactly_what_replay_returns(self, stream):
        """Law 2 / replay consistency (DEBT-008 observation b).  Storage normalises
        the payload through JSON, so the live event must carry the normalised
        payload too, or live and replayed state silently differ."""
        payload = {"where": pathlib.PurePosixPath("/a/b"), "pair": (1, 2),
                   3: "int key", "nested": {"t": (True, None)}}

        live = await stream.append("x", source="S", payload=payload)
        replayed = (await _collect(stream.replay()))[0]

        assert live == replayed
        assert live.payload == {"where": "/a/b", "pair": [1, 2], "3": "int key",
                                "nested": {"t": [True, None]}}

    @async_test
    async def test_subscribers_are_handed_the_stored_event(self, stream):
        seen: List[StreamEvent] = []
        stream.subscribe("x", seen.append)
        stream.subscribe("*", seen.append)

        await stream.append("x", payload={"pair": (1, 2)})

        stored = (await stream.query())[0]
        assert seen == [stored, stored]

    @async_test
    async def test_mutating_the_callers_payload_afterwards_changes_nothing(self, stream):
        """An event is immutable (Law 2): it must not share state with the dict the
        caller keeps working on."""
        seen: List[StreamEvent] = []
        stream.subscribe("x", seen.append)
        payload = {"items": [1, 2], "nested": {"k": "v"}}

        event = await stream.append("x", payload=payload)
        payload["items"].append(3)
        payload["nested"]["k"] = "changed"
        payload["added"] = True

        expected = {"items": [1, 2], "nested": {"k": "v"}}
        assert event.payload == expected
        assert seen[0].payload == expected
        assert (await stream.query())[0].payload == expected

    @async_test
    async def test_the_callers_own_payload_object_is_not_modified(self, stream):
        payload = {"pair": (1, 2), "where": pathlib.PurePosixPath("/a")}

        await stream.append("x", payload=payload)

        assert payload == {"pair": (1, 2), "where": pathlib.PurePosixPath("/a")}
        assert isinstance(payload["pair"], tuple)

    @async_test
    async def test_a_payload_mutated_while_the_write_is_in_flight_is_not_stored(self):
        """``SQLiteEventStore`` serialises on an executor thread after an ``await``,
        so a caller that keeps mutating its dict could change what is stored (or
        break the serialisation half way).  The stream therefore pins the payload at
        call time; ``_YieldingStore`` makes that window deterministic."""
        store = _YieldingStore()
        stream = EventStream(store=store)
        payload: Dict[str, Any] = {"n": 1}

        pending = asyncio.ensure_future(stream.append("x", payload=payload))
        await asyncio.sleep(0)          # the append is now suspended inside the store
        payload["n"] = 2
        payload["late"] = True
        event = await pending

        assert event.payload == {"n": 1}
        assert store.events[0].payload == {"n": 1}

    @async_test
    async def test_a_fenced_append_snapshots_the_payload_too(self, tmp_path):
        """The protected path persists through ``append_fenced``; it must get the same
        private, normalised payload as the plain path (live == stored, and isolated
        from the caller)."""
        store = SQLiteEventStore(str(tmp_path / "events.db"))
        stream = EventStream(store)
        claims = SqliteClaimStore.from_event_store(store)
        granted = await claims.acquire("i", holder_id="A", operation="execute", ttl_s=30)
        payload = {"items": [1], "pair": (1, 2)}

        live = await stream.append("t.protected", source="s", payload=payload,
                                   fence=Fence("i", "A", granted.fencing_token))
        payload["items"].append(2)

        stored = (await stream.query(event_type="t.protected"))[0]
        assert live == stored
        assert live.payload == {"items": [1], "pair": [1, 2]}

    @async_test
    async def test_an_unserialisable_payload_is_refused_before_anything_happens(
            self, stream):
        seen: List[StreamEvent] = []
        stream.subscribe("*", seen.append)

        with pytest.raises(TypeError):
            await stream.append("x", payload={(1, 2): "tuple keys are not JSON"})

        assert await stream.query() == []
        assert seen == []

    @async_test
    async def test_a_failed_persist_raises_and_broadcasts_nothing(self):
        """Law 2: an event that was not persisted must not be observable."""
        stream = EventStream(store=_ListStore(fail_on_append=RuntimeError("disk full")))
        seen: List[StreamEvent] = []
        stream.subscribe("*", seen.append)
        stream.subscribe("x", seen.append)

        with pytest.raises(RuntimeError, match="disk full"):
            await stream.append("x")

        assert seen == []


# ── EventStream: pub/sub ──────────────────────────────────────────────────────

class TestEventStreamPubSub:

    @async_test
    async def test_a_typed_subscriber_only_sees_its_own_type(self, stream):
        seen: List[StreamEvent] = []
        stream.subscribe("a", seen.append)

        await stream.append("a")
        await stream.append("b")
        await stream.append("a")

        assert [e.event_type for e in seen] == ["a", "a"]

    @async_test
    async def test_a_wildcard_subscriber_sees_everything(self, stream):
        seen: List[StreamEvent] = []
        stream.subscribe("*", seen.append)

        await stream.append("a")
        await stream.append("b")

        assert [e.event_type for e in seen] == ["a", "b"]

    @async_test
    async def test_subscribers_receive_the_event_in_emission_order(self, stream):
        seen: List[int] = []
        stream.subscribe("*", lambda e: seen.append(e.sequence))

        for i in range(5):
            await stream.append(f"e{i}")

        assert seen == [1, 2, 3, 4, 5]

    @async_test
    async def test_handlers_of_one_type_run_in_registration_order(self, stream):
        order: List[str] = []
        stream.subscribe("a", lambda e: order.append("first"))
        stream.subscribe("a", lambda e: order.append("second"))
        stream.subscribe("*", lambda e: order.append("global"))

        await stream.append("a")

        # Only the order within the typed handlers is asserted; where the
        # wildcard handlers fall relative to them is not part of the contract.
        assert [o for o in order if o != "global"] == ["first", "second"]
        assert order.count("global") == 1

    @async_test
    async def test_a_handler_may_unsubscribe_itself_while_being_notified(self, stream):
        """One-shot subscriptions: removing a handler from inside its own
        callback must not make the other handlers miss that event."""
        calls: List[str] = []

        def one_shot(event: StreamEvent) -> None:
            calls.append("one-shot")
            stream.unsubscribe("a", one_shot)

        stream.subscribe("a", one_shot)
        stream.subscribe("a", lambda e: calls.append("neighbour"))

        await stream.append("a")
        await stream.append("a")

        assert calls == ["one-shot", "neighbour", "neighbour"]

    @async_test
    async def test_async_handlers_are_awaited_before_append_returns(self, stream):
        seen: List[str] = []

        async def handler(event: StreamEvent) -> None:
            await asyncio.sleep(0)
            seen.append(event.event_type)

        stream.subscribe("a", handler)
        await stream.append("a")

        assert seen == ["a"]

    @async_test
    async def test_subscribers_see_an_event_that_is_already_persisted(self, stream):
        observed: List[Any] = []

        async def handler(event: StreamEvent) -> None:
            observed.append((event.sequence,
                             await stream.store.count(),
                             await stream.query(limit=1)))

        stream.subscribe("a", handler)
        sent = await stream.append("a")

        [(sequence, count, newest)] = observed
        assert sequence == sent.sequence == 1
        assert count == 1
        assert newest == [sent]

    @async_test
    async def test_a_failing_sync_subscriber_is_logged_not_propagated(
            self, stream, stream_errors):
        later: List[str] = []

        def boom(event: StreamEvent) -> None:
            raise ValueError("handler exploded")

        stream.subscribe("order.placed", boom)
        stream.subscribe("order.placed", lambda e: later.append("typed-after"))
        stream.subscribe("*", lambda e: later.append("global-after"))

        event = await stream.append("order.placed")     # must not raise

        assert sorted(later) == ["global-after", "typed-after"]
        assert await stream.query() == [event]          # still persisted
        assert _logged(stream_errors, "order.placed", "handler exploded")

    @async_test
    async def test_a_failing_async_subscriber_is_logged_not_propagated(
            self, stream, stream_errors):
        later: List[str] = []

        async def boom(event: StreamEvent) -> None:
            raise RuntimeError("async handler exploded")

        stream.subscribe("order.placed", boom)
        stream.subscribe("order.placed", lambda e: later.append("still-runs"))

        await stream.append("order.placed")

        assert later == ["still-runs"]
        assert _logged(stream_errors, "order.placed", "async handler exploded")

    @async_test
    async def test_unsubscribe_stops_delivery_and_leaves_other_handlers(self, stream):
        kept: List[str] = []
        dropped: List[str] = []
        drop_typed = lambda e: dropped.append("typed")        # noqa: E731
        drop_global = lambda e: dropped.append("global")      # noqa: E731
        stream.subscribe("a", drop_typed)
        stream.subscribe("a", lambda e: kept.append("typed"))
        stream.subscribe("*", drop_global)
        stream.subscribe("*", lambda e: kept.append("global"))

        stream.unsubscribe("a", drop_typed)
        stream.unsubscribe("*", drop_global)
        await stream.append("a")

        assert dropped == []
        assert sorted(kept) == ["global", "typed"]

    def test_unsubscribing_an_unknown_handler_does_not_raise(self, stream):
        stream.unsubscribe("a", lambda e: None)
        stream.unsubscribe("*", lambda e: None)


# ── EventStream: query / replay / checkpoints / stats ─────────────────────────

class TestEventStreamQueryReplay:

    @async_test
    async def test_query_passes_its_filters_to_the_store(self, stream):
        await stream.append("a", source="S1")
        await stream.append("b", source="S2")
        await stream.append("a", source="S2")

        got = await stream.query(event_type="a", source="S2")

        assert [(e.event_type, e.source, e.sequence) for e in got] == [("a", "S2", 3)]

    @async_test
    async def test_replay_yields_appended_events_oldest_first(self, stream):
        for name in ("a", "b", "c"):
            await stream.append(name)

        assert [e.event_type for e in await _collect(stream.replay())] == ["a", "b", "c"]
        assert [e.event_type for e in await _collect(stream.replay(since_sequence=1))] \
            == ["b", "c"]


class TestEventStreamCheckpoints:

    @async_test
    async def test_create_checkpoint_writes_a_named_system_event(self, stream):
        cp = await stream.create_checkpoint("wf:1:step1", payload={"state": "x"})

        assert cp.event_type == "system.checkpoint"
        assert cp.source == "EventStream"
        assert cp.checkpoint == "wf:1:step1"
        assert cp.payload == {"state": "x"}
        assert cp.sequence == 1
        assert await stream.get_checkpoint("wf:1:step1") == cp

    @async_test
    async def test_checkpoint_payload_defaults_to_empty(self, stream):
        cp = await stream.create_checkpoint("bare")
        assert cp.payload == {}
        assert (await stream.get_checkpoint("bare")).payload == {}

    @async_test
    async def test_get_checkpoint_with_an_empty_name_is_none(self, stream):
        await stream.append("ordinary")
        await stream.create_checkpoint("wf:1")
        await stream.append("ordinary")

        assert await stream.get_checkpoint("") is None

    @async_test
    async def test_the_empty_name_rule_belongs_to_the_stream_not_to_one_backend(self):
        """Any ``EventStore`` may keep ordinary events under ``checkpoint=''``, so the
        stream itself must not let the empty name reach a store as a lookup."""
        stream = EventStream(store=_ListStore())
        await stream.append("ordinary")

        assert await stream.get_checkpoint("") is None

    @async_test
    async def test_a_checkpoint_needs_a_name(self, stream):
        """``create_checkpoint('')`` would write an event that is not a checkpoint
        (``checkpoint=''`` marks an ordinary event) yet looks like one to the caller,
        and could never be read back.  Refuse it; write and broadcast nothing."""
        seen: List[StreamEvent] = []
        stream.subscribe("*", seen.append)

        with pytest.raises(ValueError):
            await stream.create_checkpoint("")

        assert await stream.query() == []
        assert seen == []

    @async_test
    async def test_get_checkpoint_returns_the_latest_and_none_for_unknown(self, stream):
        await stream.create_checkpoint("wf:1", payload={"step": 1})
        second = await stream.create_checkpoint("wf:1", payload={"step": 2})
        await stream.create_checkpoint("wf:2", payload={"step": 9})
        await stream.append("unrelated")

        assert await stream.get_checkpoint("wf:1") == second
        assert (await stream.get_checkpoint("wf:2")).payload == {"step": 9}
        assert await stream.get_checkpoint("wf:3") is None

    @async_test
    async def test_checkpoints_are_ordinary_events_in_replay_and_pub_sub(self, stream):
        seen: List[StreamEvent] = []
        stream.subscribe("system.checkpoint", seen.append)

        await stream.append("before")
        cp = await stream.create_checkpoint("wf:1", payload={"s": 1})
        await stream.append("after")

        assert seen == [cp]
        assert [e.event_type for e in await _collect(stream.replay())] == \
            ["before", "system.checkpoint", "after"]
        assert await stream.query(event_type="system.checkpoint") == [cp]

    @async_test
    async def test_checkpoint_state_survives_reopening_the_database(self, db_path):
        first = EventStream(store=SQLiteEventStore(db_path=db_path))
        await first.create_checkpoint("wf:1", payload={"node_states": {"a": "done"}})

        reopened = EventStream(store=SQLiteEventStore(db_path=db_path))

        got = await reopened.get_checkpoint("wf:1")
        assert got is not None and got.payload == {"node_states": {"a": "done"}}


class TestEventStreamStatsAndLifecycle:

    @async_test
    async def test_stats_report_event_and_subscriber_counts(self, stream):
        initial = await stream.stats()
        assert (initial["total_events"], initial["subscriber_types"],
                initial["global_subscribers"]) == (0, 0, 0)

        # Distinct numbers (4 events, 2 typed event types, 3 wildcard handlers)
        # so a swapped or miscounted field cannot hide; two handlers on "a"
        # check that subscriber_types counts types, not handlers.
        stream.subscribe("a", lambda e: None)
        stream.subscribe("a", lambda e: None)
        stream.subscribe("b", lambda e: None)
        for _ in range(3):
            stream.subscribe("*", lambda e: None)
        for name in ("a", "b", "a", "c"):
            await stream.append(name)

        stats = await stream.stats()
        assert stats["total_events"] == 4
        assert stats["subscriber_types"] == 2
        assert stats["global_subscribers"] == 3

    @async_test
    async def test_unsubscribing_an_unregistered_type_does_not_count_as_a_type(
            self, stream):
        """DEBT-008 observation d: a no-op unsubscribe must not leave an entry."""
        stream.unsubscribe("never.subscribed", lambda e: None)

        assert (await stream.stats())["subscriber_types"] == 0

    @async_test
    async def test_subscriber_types_counts_only_types_that_still_have_a_handler(
            self, stream):
        first, second, third = (lambda e: None), (lambda e: None), (lambda e: None)
        stream.subscribe("a", first)
        stream.subscribe("a", second)
        stream.subscribe("b", third)
        assert (await stream.stats())["subscriber_types"] == 2

        stream.unsubscribe("a", first)          # "a" still has one handler
        assert (await stream.stats())["subscriber_types"] == 2
        stream.unsubscribe("a", second)         # "a" has none left
        assert (await stream.stats())["subscriber_types"] == 1
        stream.unsubscribe("b", third)
        assert (await stream.stats())["subscriber_types"] == 0

    @async_test
    async def test_a_type_can_be_subscribed_again_after_it_was_emptied(self, stream):
        seen: List[str] = []
        gone = lambda e: seen.append("gone")      # noqa: E731
        stream.subscribe("a", gone)
        stream.unsubscribe("a", gone)

        stream.subscribe("a", lambda e: seen.append("back"))
        await stream.append("a")

        assert seen == ["back"]
        assert (await stream.stats())["subscriber_types"] == 1

    @async_test
    async def test_close_delegates_without_error(self, stream):
        await stream.append("x")
        await stream.close()

    def test_exposes_the_store_it_was_given(self, store):
        assert EventStream(store=store).store is store

    def test_default_store_is_a_sqlite_store_under_the_working_directory(
            self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(event_stream_module, "STATE_DIR", tmp_path / ".data")

        default = EventStream()

        assert isinstance(default.store, SQLiteEventStore)
        assert (tmp_path / ".data" / "events" / "stream.db").is_file()

    def test_get_event_stream_returns_one_shared_instance(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(event_stream_module, "_stream", None)

        first = get_event_stream()

        assert isinstance(first, EventStream)
        assert get_event_stream() is first
        assert get_event_stream() is first
