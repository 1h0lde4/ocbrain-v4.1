"""tests/core/sandbox/test_sandbox_network_guards.py -- B03: capacity and IPv6
guard primitives (workstream ``sandbox-network-isolation``).

Architecture sources:
    docs/architecture/sandbox-network-isolation-master-specification.md
    section 8 (capacity, ruling OD-5), section 9 (IPv6), invariants INV-7 and
    INV-8, test TC-14, batch B03; evidence record: reconciliation document
    section 22.
    core/sandbox/backends/_sandbox_network.py

Scope: unit tests of the guard primitives and (B11) of the pure parts that
``DockerBackend`` uses for per-sandbox networks: names, topology validation,
the bridge's IPv6 reading, the owner lease and the limiter's reclaim. Nothing
here needs Docker, root, a firewall or the network, and none of it is evidence
that the product enforces INV-7 or INV-8. Since B11 the guards ARE wired into
``DockerBackend.create()``; the wiring tests (fake and real daemon) are in
test_docker_backend.py, and the structural pin below now asserts the wiring
exists instead of asserting its absence. TC-15 (IPv6 on a real host) and the
firewall halves belong to later batches and are not claimed here.

Coverage:
    - structure: the module is a leaf (standard library imports only, so it
      cannot form an import cycle with ``docker_backend``) and nothing in
      ``core/`` imports it yet (inertness pin)
    - the ceiling is the ruled 29 and a limiter cannot be built above it
    - the effective limit is ``min(29, probe result)``; a failing or
      malformed probe is an error, never a silent fallback to the ceiling
    - limiter: limit, refusal without residue, release, idempotent release,
      foreign slots, slots that are never released stay held
    - limiter under concurrency: never above the limit, a slot is released
      once however many threads release it (D11)
    - TC-14: the IPv6 detection matrix over injected sources, plus the real
      procfs sources against a temporary tree
    - a source that breaks its own ``str`` contract is UNKNOWN, never OFF and
      never an exception outside the guard hierarchy
    - every refusal survives copy and pickle (the worker pool and the task
      runner are separate processes)
    - INV-9: every refusal is logged with structured fields
"""
from __future__ import annotations

import ast
import asyncio
import copy
import fcntl
import gc
import logging
import os
import pickle
import re
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import pytest

from core.sandbox.backends import _sandbox_network as sn
from core.sandbox.backends._sandbox_network import (
    MAX_CONCURRENT_SANDBOX_NETWORKS,
    CapacityProbe,
    Ipv6Decision,
    Ipv6Sources,
    Ipv6State,
    NetworkSlotLimiter,
    SandboxIPv6RefusedError,
    SandboxNetworkCapacityError,
    SandboxNetworkCapacityProbeError,
    SandboxNetworkGuardError,
    effective_limit,
    enforce_ipv6_guard,
    evaluate_ipv6,
    proc_ipv6_sources,
    resolve_effective_limit,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = REPO_ROOT / "core" / "sandbox" / "backends" / "_sandbox_network.py"
# The module's own name as a whole identifier: docker_backend.py already has an
# unrelated `_ensure_sandbox_network()`, which must not count as a reference.
_GUARD_MODULE_NAME = re.compile(r"(?<![A-Za-z0-9_])_sandbox_network(?![A-Za-z0-9_])")


# ---------------------------------------------------------------- structure


def _imported_top_level_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import would tie the guard module to its package"
            assert node.module is not None
            names.add(node.module.split(".")[0])
    return names


def test_module_is_a_leaf_with_standard_library_imports_only() -> None:
    imported = _imported_top_level_names(MODULE_PATH)
    foreign = sorted(imported - set(sys.stdlib_module_names) - {"__future__"})
    assert not foreign, (
        f"_sandbox_network.py must stay a leaf (it will be imported by docker_backend.py in B11, "
        f"so importing anything from this repository would create a cycle); found {foreign}"
    )


@pytest.mark.parametrize(
    "statement",
    [
        "import core.sandbox.backends._sandbox_network; import core.sandbox.backends.docker_backend",
        "import core.sandbox.backends.docker_backend; import core.sandbox.backends._sandbox_network",
    ],
)
def test_both_import_orders_work_in_a_fresh_interpreter(statement: str) -> None:
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run(
        [sys.executable, "-c", statement],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, f"import failed: {result.stderr}"


# Directories that are not repository code: VCS data, caches, virtual
# environments and vendored packages. The top-level ``tests`` directory is
# skipped by path in ``_production_python_files`` (tests may import the module).
_NOT_REPOSITORY_CODE = frozenset(
    {".git", ".hg", ".venv", "venv", "env", "node_modules", "site-packages", "__pycache__"}
)


def _production_python_files() -> Iterator[Path]:
    """Every ``.py`` file in the repository outside ``tests/`` and the
    directories above, not just ``core/``: the wiring batch could import the
    guards from ``interface/``, ``modules/``, ``scripts/`` or ``main.py``."""
    tests_root = REPO_ROOT / "tests"
    for directory, subdirectories, files in os.walk(REPO_ROOT):
        subdirectories[:] = sorted(
            name
            for name in subdirectories
            if name not in _NOT_REPOSITORY_CODE
            and not name.endswith((".egg-info", "_cache"))
            and Path(directory, name) != tests_root
        )
        for name in sorted(files):
            if name.endswith(".py"):
                yield Path(directory, name)


def _guard_references(path: Path) -> list[int]:
    """Lines at which ``path`` names the guard module as an import or a string.
    A file that does not parse is searched as plain text instead of skipped."""
    source = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [
            number
            for number, line in enumerate(source.splitlines(), start=1)
            if _GUARD_MODULE_NAME.search(line)
        ]
    lines: list[int] = []
    for node in ast.walk(tree):
        names: list[str]
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [alias.name for alias in node.names]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names = [node.value]
        else:
            continue
        if any(_GUARD_MODULE_NAME.search(name) for name in names):
            lines.append(node.lineno)
    return lines


def test_only_the_docker_backend_imports_the_guard_module_and_it_uses_every_guard() -> None:
    """B11 replaced B03's inertness pin ('not wired into create()') with this one:
    the guard module has exactly one production importer, ``docker_backend.py``, and
    that file names each guard it must call. It is a structural check that the wiring
    exists; whether it behaves is tested against a fake and a real daemon in
    test_docker_backend.py."""
    scanned = 0
    importers: list[str] = []
    for path in _production_python_files():
        scanned += 1
        if path == MODULE_PATH:
            continue
        if _guard_references(path):
            importers.append(str(path.relative_to(REPO_ROOT)))
    assert scanned > 100, f"the scan found only {scanned} files, so it is looking in the wrong place"
    assert importers == ["core/sandbox/backends/docker_backend.py"], importers
    backend = (REPO_ROOT / "core" / "sandbox" / "backends" / "docker_backend.py").read_text(encoding="utf-8")
    tree = ast.parse(backend)
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {
        node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
    }
    for required in (
        "enforce_ipv6_guard",
        "NetworkSlotLimiter",
        "effective_limit",
        "validate_network_topology",
        "bridge_ipv6_problem",
        "slot_network_name",
        "OwnerLease",
        "try_take_dead_lease",
    ):
        assert required in names, f"docker_backend.py does not use {required}"


def test_the_pin_sees_a_reference_in_a_file_outside_core(tmp_path: Path) -> None:
    """The scan itself is tested: it must catch each way of naming the module,
    including from a file that does not parse."""
    import_form = tmp_path / "a.py"
    import_form.write_text("from core.sandbox.backends import _sandbox_network\n", encoding="utf-8")
    string_form = tmp_path / "b.py"
    string_form.write_text("name = 'core.sandbox.backends._sandbox_network'\n", encoding="utf-8")
    broken = tmp_path / "c.py"
    broken.write_text("def f(:\n    import _sandbox_network\n", encoding="utf-8")
    unrelated = tmp_path / "d.py"
    unrelated.write_text("from core.sandbox.backends.docker_backend import _ensure_sandbox_network\n", encoding="utf-8")
    assert _guard_references(import_form) == [1]
    assert _guard_references(string_form) == [1]
    assert _guard_references(broken) == [2]
    assert _guard_references(unrelated) == []


def test_module_does_no_dynamic_import_and_runs_no_generated_code() -> None:
    """LAW 3 and the leaf claim: no ``eval``/``exec``/``compile``/``__import__``
    and no ``importlib`` in the module."""
    tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
    forbidden = {"eval", "exec", "compile", "__import__", "import_module"}
    called = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute)
    }
    assert not called & forbidden, sorted(called & forbidden)
    assert "importlib" not in _imported_top_level_names(MODULE_PATH)


def test_the_ceiling_is_the_ruled_29() -> None:
    assert MAX_CONCURRENT_SANDBOX_NETWORKS == 29
    assert type(MAX_CONCURRENT_SANDBOX_NETWORKS) is int


def test_every_refusal_is_a_runtime_error_under_one_base() -> None:
    for error in (SandboxNetworkCapacityError, SandboxNetworkCapacityProbeError, SandboxIPv6RefusedError):
        assert issubclass(error, SandboxNetworkGuardError)
    assert issubclass(SandboxNetworkGuardError, RuntimeError)


# ---------------------------------------------------------------- refusals cross process boundaries

_REFUSALS = [
    pytest.param(
        # Distinct numbers, so that a rebuild which swaps the two is caught.
        lambda: SandboxNetworkCapacityError(limit=27, in_use=29, owner="op-1"),
        id="capacity",
    ),
    pytest.param(
        lambda: SandboxIPv6RefusedError(Ipv6Decision(Ipv6State.ON, "disable_ipv6 is 0 for 'all'")),
        id="ipv6-refused",
    ),
    pytest.param(
        lambda: SandboxNetworkCapacityProbeError("the probe failed"),
        id="probe-failed",
    ),
]


def _assert_same_refusal(clone: BaseException, original: BaseException) -> None:
    assert type(clone) is type(original)
    assert isinstance(clone, SandboxNetworkGuardError)
    assert clone.args == original.args
    assert str(clone) == str(original)
    assert vars(clone) == vars(original)


@pytest.mark.parametrize("make", _REFUSALS)
@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_a_refusal_survives_a_pickle_round_trip(make: Callable[[], BaseException], protocol: int) -> None:
    """The worker pool, the webhook process and the task runner are separate
    processes, so a refusal that cannot be pickled turns into an unrelated
    error where it is re-raised."""
    original = make()
    _assert_same_refusal(pickle.loads(pickle.dumps(original, protocol)), original)


@pytest.mark.parametrize("make", _REFUSALS)
def test_a_refusal_survives_copy_and_deepcopy(make: Callable[[], BaseException]) -> None:
    original = make()
    _assert_same_refusal(copy.copy(original), original)
    _assert_same_refusal(copy.deepcopy(original), original)


@pytest.mark.parametrize("make", _REFUSALS)
def test_a_pickled_refusal_keeps_notes_added_to_it(make: Callable[[], BaseException]) -> None:
    """Whatever ``BaseException`` keeps across a round trip by default
    (``add_note`` notes live in ``__dict__``) must still be kept."""
    original = make()
    original.add_note("raised while reserving a slot")
    clone = pickle.loads(pickle.dumps(original))
    assert clone.__notes__ == ["raised while reserving a slot"]


def test_a_copied_refusal_keeps_the_subclass_it_was_raised_as() -> None:
    """The rebuild goes through ``type(self)``, as ``BaseException`` does, not
    through the base class. (``copy`` is used because a class defined inside a
    test cannot be pickled by reference.)"""

    class _Capacity(SandboxNetworkCapacityError):
        pass

    class _Refused(SandboxIPv6RefusedError):
        pass

    capacity = copy.copy(_Capacity(limit=1, in_use=1, owner="op-2"))
    refused = copy.copy(_Refused(Ipv6Decision(Ipv6State.ON, "disable_ipv6 is 0 for 'all'")))
    assert type(capacity) is _Capacity
    assert type(refused) is _Refused


def test_a_pickled_capacity_refusal_keeps_its_fields() -> None:
    original = SandboxNetworkCapacityError(limit=5, in_use=3, owner="op-9")
    clone = pickle.loads(pickle.dumps(original))
    assert (clone.limit, clone.in_use, clone.owner) == (5, 3, "op-9")
    assert str(clone) == str(original)
    assert "3 of 5 slots in use" in str(clone) and "'op-9'" in str(clone)


def test_a_pickled_ipv6_refusal_keeps_its_decision() -> None:
    decision = Ipv6Decision(Ipv6State.UNKNOWN, "disable_ipv6 for 'all': unreadable")
    original = SandboxIPv6RefusedError(decision)
    clone = pickle.loads(pickle.dumps(original))
    assert clone.decision == decision
    assert clone.decision.state is Ipv6State.UNKNOWN
    assert clone.decision.supported is False
    assert str(clone) == str(original)
    assert "IPv6 is unknown on this host" in str(clone)


# ---------------------------------------------------------------- effective limit


@pytest.mark.parametrize(
    ("probe_result", "expected"),
    [(0, 0), (1, 1), (10, 10), (28, 28), (29, 29), (30, 29), (31, 29), (1000, 29)],
)
def test_effective_limit_is_min_of_29_and_the_probe_result(probe_result: int, expected: int) -> None:
    assert effective_limit(probe_result) == expected


@pytest.mark.parametrize("bad", [-1, -29, True, False, 1.5, 29.0, "29", None, [29], b"29"])
def test_a_malformed_probe_result_is_an_error_not_the_ceiling(bad: object) -> None:
    with pytest.raises(SandboxNetworkCapacityProbeError):
        effective_limit(bad)


class _FixedProbe:
    def __init__(self, result: object) -> None:
        self.result = result
        self.calls = 0

    def probe(self) -> int:
        self.calls += 1
        return self.result  # type: ignore[return-value]


class _FailingProbe:
    def __init__(self, error: BaseException) -> None:
        self.error = error

    def probe(self) -> int:
        raise self.error


def test_resolve_calls_the_probe_exactly_once() -> None:
    probe = _FixedProbe(12)
    assert resolve_effective_limit(probe) == 12
    assert probe.calls == 1


@pytest.mark.parametrize("error", [RuntimeError("daemon down"), OSError("socket"), TimeoutError("slow")])
def test_a_failing_probe_is_a_chained_probe_error(error: Exception) -> None:
    with pytest.raises(SandboxNetworkCapacityProbeError) as info:
        resolve_effective_limit(_FailingProbe(error))
    assert info.value.__cause__ is error


def test_a_probe_returning_garbage_is_a_probe_error() -> None:
    with pytest.raises(SandboxNetworkCapacityProbeError):
        resolve_effective_limit(_FixedProbe("many"))


def test_an_async_probe_is_refused_as_a_probe_error() -> None:
    """Documented in the module docstring: ``probe()`` is synchronous, and an
    ``async def probe`` hands back a coroutine, which is not an integer."""

    class _AsyncProbe:
        async def probe(self) -> int:
            return 5

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # the coroutine is never awaited
        with pytest.raises(SandboxNetworkCapacityProbeError, match="coroutine"):
            resolve_effective_limit(cast(CapacityProbe, _AsyncProbe()))
        gc.collect()


def test_cancellation_inside_the_probe_is_not_converted() -> None:
    cancelled = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError) as info:
        resolve_effective_limit(_FailingProbe(cancelled))
    assert info.value is cancelled


def test_a_limiter_built_from_a_probe_has_the_effective_limit() -> None:
    assert NetworkSlotLimiter.from_probe(_FixedProbe(40)).limit == 29
    assert NetworkSlotLimiter.from_probe(_FixedProbe(7)).limit == 7
    assert NetworkSlotLimiter.from_probe(_FixedProbe(0)).limit == 0


def test_a_limiter_cannot_be_built_from_a_failing_probe() -> None:
    with pytest.raises(SandboxNetworkCapacityProbeError):
        NetworkSlotLimiter.from_probe(_FailingProbe(RuntimeError("no daemon")))


# ---------------------------------------------------------------- limiter


@pytest.mark.parametrize("bad", [1.0, "3", None, True, False])
def test_limit_must_be_an_int(bad: object) -> None:
    with pytest.raises(TypeError):
        NetworkSlotLimiter(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [-1, 30, MAX_CONCURRENT_SANDBOX_NETWORKS + 1, 10**6])
def test_a_limiter_cannot_be_built_outside_zero_to_the_ceiling(bad: int) -> None:
    with pytest.raises(ValueError):
        NetworkSlotLimiter(bad)


def test_the_limit_is_accepted_at_both_ends() -> None:
    assert NetworkSlotLimiter(0).limit == 0
    assert NetworkSlotLimiter(MAX_CONCURRENT_SANDBOX_NETWORKS).limit == 29


def test_reservations_up_to_the_limit_then_a_defined_refusal() -> None:
    limiter = NetworkSlotLimiter(3)
    slots = [limiter.reserve(f"s{i}") for i in range(3)]
    assert limiter.in_use == 3 and limiter.available == 0
    with pytest.raises(SandboxNetworkCapacityError) as info:
        limiter.reserve("s3")
    assert (info.value.limit, info.value.in_use, info.value.owner) == (3, 3, "s3")
    assert "3 of 3" in str(info.value)
    assert limiter.in_use == 3, "a refused reservation must leave no residue"
    assert len(set(slots)) == 3


def test_a_limit_of_zero_refuses_everything() -> None:
    limiter = NetworkSlotLimiter(0)
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("only")
    assert limiter.in_use == 0


def test_release_frees_exactly_one_slot() -> None:
    limiter = NetworkSlotLimiter(2)
    first = limiter.reserve("a")
    limiter.reserve("b")
    assert limiter.release(first) is True
    assert limiter.in_use == 1
    limiter.reserve("c")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("d")


def test_a_double_release_is_ignored_and_cannot_open_the_limit() -> None:
    limiter = NetworkSlotLimiter(2)
    first = limiter.reserve("a")
    limiter.reserve("b")
    assert limiter.release(first) is True
    assert limiter.release(first) is False
    assert limiter.release(first) is False
    assert limiter.in_use == 1
    limiter.reserve("c")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("d")


def test_a_slot_that_is_never_released_stays_held() -> None:
    """Removal not confirmed: the caller keeps the slot, and the limiter must
    keep counting it however many other cycles run."""
    limiter = NetworkSlotLimiter(2)
    limiter.reserve("kept-because-removal-was-not-confirmed")
    for i in range(10):
        limiter.release(limiter.reserve(f"cycle-{i}"))
    assert limiter.in_use == 1
    limiter.reserve("second")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("third")


def test_two_reservations_by_one_owner_are_two_slots() -> None:
    limiter = NetworkSlotLimiter(2)
    first = limiter.reserve("same")
    second = limiter.reserve("same")
    assert first is not second
    assert limiter.release(first) is True
    assert limiter.in_use == 1
    assert limiter.release(second) is True


def test_a_foreign_slot_is_rejected_and_changes_nothing() -> None:
    mine, other = NetworkSlotLimiter(1), NetworkSlotLimiter(1)
    foreign = other.reserve("x")
    mine_slot = mine.reserve("y")
    with pytest.raises(ValueError):
        mine.release(foreign)
    assert (mine.in_use, other.in_use) == (1, 1)
    assert mine.release(mine_slot) is True


def test_a_copied_slot_is_not_the_slot_and_cannot_release_it() -> None:
    """Documented on ``NetworkSlot``: release is by identity, so a copy that is
    released does not free the original, and a copy is not silently accepted."""
    limiter = NetworkSlotLimiter(1)
    slot = limiter.reserve("a")
    clone = copy.copy(slot)
    assert clone is not slot
    assert limiter.release(clone) is False
    assert limiter.in_use == 1, "releasing a copy must not free the original"
    with pytest.raises((TypeError, pickle.PicklingError)):
        pickle.dumps(slot)
    assert limiter.release(slot) is True


class _LockCheckedSet(set[sn.NetworkSlot]):
    """A ``_held`` replacement that fails the moment the limiter touches its
    slot set without holding its lock. Deterministic, unlike the thread tests,
    which can only fail when a bad interleaving happens to occur."""

    lock: threading.Lock

    def _check(self) -> None:
        assert self.lock.locked(), "the limiter touched its slot set without holding its lock"

    def add(self, item: sn.NetworkSlot) -> None:
        self._check()
        super().add(item)

    def discard(self, item: object) -> None:
        self._check()
        super().discard(item)

    def __contains__(self, item: object) -> bool:
        self._check()
        return super().__contains__(item)

    def __len__(self) -> int:
        self._check()
        return super().__len__()


def test_every_touch_of_the_slot_set_happens_under_the_lock(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(3)
    checked = _LockCheckedSet()
    checked.lock = limiter._lock
    limiter._held = checked
    first = limiter.reserve("a")
    limiter.reserve("b")
    with _logging_fails(RuntimeError("log sink down")), pytest.raises(RuntimeError):
        limiter.reserve("compensated")  # the give-back path touches the set too
    limiter.reserve("c")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("d")
    assert limiter.in_use == 3 and limiter.available == 0
    assert limiter.release(first) is True
    assert limiter.release(first) is False
    assert limiter.in_use == 2 and limiter.available == 1


# ---------------------------------------------------------------- limiter, concurrently


@pytest.fixture
def fast_thread_switching() -> Iterator[None]:
    """Make the interpreter switch threads very often so that a missing lock
    shows up instead of hiding behind the GIL's long default time slice."""
    previous = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        yield
    finally:
        sys.setswitchinterval(previous)


def test_concurrent_reservations_never_exceed_the_limit(fast_thread_switching: None) -> None:
    limit, workers = 5, 64
    limiter = NetworkSlotLimiter(limit)
    barrier = threading.Barrier(workers)
    outcomes: list[bool] = []

    def worker(index: int) -> None:
        barrier.wait()
        try:
            limiter.reserve(f"w{index}")
        except SandboxNetworkCapacityError:
            outcomes.append(False)
        else:
            outcomes.append(True)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(outcomes) == workers
    assert outcomes.count(True) == limit
    assert outcomes.count(False) == workers - limit
    assert limiter.in_use == limit


def test_concurrent_reserve_release_churn_never_holds_more_than_the_limit(
    fast_thread_switching: None,
) -> None:
    limit, workers, rounds = 4, 16, 300
    limiter = NetworkSlotLimiter(limit)
    barrier = threading.Barrier(workers)
    guard = threading.Lock()
    state = {"holding": 0, "peak": 0, "granted": 0, "refused": 0}

    def worker(index: int) -> None:
        barrier.wait()
        for _ in range(rounds):
            try:
                slot = limiter.reserve(f"w{index}")
            except SandboxNetworkCapacityError:
                with guard:
                    state["refused"] += 1
                continue
            with guard:
                state["granted"] += 1
                state["holding"] += 1
                state["peak"] = max(state["peak"], state["holding"])
            time.sleep(0)  # yield while holding, so that over-granted slots overlap
            assert limiter.in_use <= limit, "the limiter itself holds more slots than its limit"
            with guard:
                state["holding"] -= 1
            assert limiter.release(slot) is True

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert state["granted"] + state["refused"] == workers * rounds
    assert state["granted"] > 0
    assert state["peak"] <= limit, f"{state['peak']} slots were held at once, limit is {limit}"
    assert limiter.in_use == 0


def test_many_threads_releasing_one_slot_release_it_once(fast_thread_switching: None) -> None:
    limiter = NetworkSlotLimiter(1)
    slot = limiter.reserve("only")
    workers = 32
    barrier = threading.Barrier(workers)
    results: list[bool] = []

    def worker() -> None:
        barrier.wait()
        results.append(limiter.release(slot))

    threads = [threading.Thread(target=worker) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert results.count(True) == 1
    assert results.count(False) == workers - 1
    assert limiter.in_use == 0
    limiter.reserve("next")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("one too many")


# ---------------------------------------------------------------- TC-14: IPv6 matrix


class _Reads:
    """Injected sources that record what the guard asked for."""

    def __init__(
        self,
        *,
        net: bool | BaseException = True,
        ipv6_dir: bool | BaseException = True,
        all_: str | BaseException = "1\n",
        default: str | BaseException = "1\n",
    ) -> None:
        self.net, self.ipv6_dir = net, ipv6_dir
        self.values: dict[str, str | BaseException] = {"all": all_, "default": default}
        self.asked: list[str] = []

    def _answer(self, label: str, value: bool | BaseException) -> bool:
        self.asked.append(label)
        if isinstance(value, BaseException):
            raise value
        return value

    def sources(self) -> Ipv6Sources:
        def read(scope: str) -> str:
            self.asked.append(f"read:{scope}")
            value = self.values[scope]
            if isinstance(value, BaseException):
                raise value
            return value

        return Ipv6Sources(
            sysctl_net_present=lambda: self._answer("net", self.net),
            ipv6_dir_present=lambda: self._answer("ipv6_dir", self.ipv6_dir),
            read_disable_ipv6=read,
        )


_DENIED = PermissionError(13, "Permission denied")

_MATRIX = [
    pytest.param({"ipv6_dir": False}, Ipv6State.OFF, id="absent"),
    pytest.param({}, Ipv6State.OFF, id="both-1"),
    pytest.param({"all_": "1", "default": "1"}, Ipv6State.OFF, id="both-1-no-newline"),
    pytest.param({"all_": "0\n", "default": "0\n"}, Ipv6State.ON, id="both-0"),
    pytest.param({"all_": "1\n", "default": "0\n"}, Ipv6State.ON, id="all-1-default-0"),
    pytest.param({"all_": "0\n", "default": "1\n"}, Ipv6State.ON, id="all-0-default-1"),
    pytest.param({"all_": _DENIED}, Ipv6State.UNKNOWN, id="all-unreadable"),
    pytest.param({"default": _DENIED}, Ipv6State.UNKNOWN, id="default-unreadable"),
    pytest.param({"all_": _DENIED, "default": _DENIED}, Ipv6State.UNKNOWN, id="both-unreadable"),
    pytest.param({"all_": "0\n", "default": _DENIED}, Ipv6State.ON, id="all-0-default-unreadable"),
    pytest.param({"all_": _DENIED, "default": "0\n"}, Ipv6State.ON, id="all-unreadable-default-0"),
    pytest.param({"all_": ""}, Ipv6State.UNKNOWN, id="all-empty"),
    pytest.param({"default": "2\n"}, Ipv6State.UNKNOWN, id="default-2"),
    pytest.param({"all_": "yes"}, Ipv6State.UNKNOWN, id="all-yes"),
    pytest.param({"all_": "01"}, Ipv6State.UNKNOWN, id="all-01"),
    pytest.param({"all_": UnicodeDecodeError("ascii", b"\xff", 0, 1, "bad")}, Ipv6State.UNKNOWN, id="all-undecodable"),
    pytest.param({"default": RuntimeError("broken source")}, Ipv6State.UNKNOWN, id="unexpected-error-fails-closed"),
    pytest.param({"net": False, "ipv6_dir": False}, Ipv6State.UNKNOWN, id="net-sysctl-not-readable"),
    pytest.param({"net": _DENIED}, Ipv6State.UNKNOWN, id="net-check-denied"),
    pytest.param({"ipv6_dir": OSError(5, "I/O error")}, Ipv6State.UNKNOWN, id="ipv6-dir-check-failed"),
    pytest.param({"net": RuntimeError("broken source")}, Ipv6State.UNKNOWN, id="net-check-unexpected-error"),
    pytest.param(
        {"ipv6_dir": RuntimeError("broken source")}, Ipv6State.UNKNOWN, id="ipv6-dir-check-unexpected-error"
    ),
]


@pytest.mark.parametrize(("kwargs", "expected"), _MATRIX)
def test_tc14_detection_matrix(kwargs: dict[str, object], expected: Ipv6State) -> None:
    reads = _Reads(**kwargs)  # type: ignore[arg-type]
    decision = evaluate_ipv6(reads.sources())
    assert decision.state is expected, decision.reason
    assert decision.supported is (expected is Ipv6State.OFF)
    assert decision.reason


@pytest.mark.parametrize(("kwargs", "expected"), _MATRIX)
def test_tc14_the_guard_refuses_unless_ipv6_is_off(kwargs: dict[str, object], expected: Ipv6State) -> None:
    reads = _Reads(**kwargs)  # type: ignore[arg-type]
    if expected is Ipv6State.OFF:
        assert enforce_ipv6_guard(reads.sources()).state is Ipv6State.OFF
        return
    with pytest.raises(SandboxIPv6RefusedError) as info:
        enforce_ipv6_guard(reads.sources())
    assert info.value.decision.state is expected
    # The whole phrase: for ON the bare word "on" is also inside "isolation".
    assert f"IPv6 is {expected.value} on this host" in str(info.value)
    assert info.value.decision.reason in str(info.value)


def test_tc14_an_absent_ipv6_directory_is_not_followed_by_any_read() -> None:
    reads = _Reads(ipv6_dir=False)
    evaluate_ipv6(reads.sources())
    assert reads.asked == ["net", "ipv6_dir"]


def test_tc14_when_the_net_sysctl_is_unreadable_nothing_else_is_asked() -> None:
    reads = _Reads(net=False)
    decision = evaluate_ipv6(reads.sources())
    assert decision.state is Ipv6State.UNKNOWN
    assert "not readable" in decision.reason, "the reason must say why, not only refuse"
    assert reads.asked == ["net"]


def test_tc14_exactly_all_and_default_are_read_each_once() -> None:
    reads = _Reads()
    evaluate_ipv6(reads.sources())
    assert reads.asked == ["net", "ipv6_dir", "read:all", "read:default"]


def test_tc14_a_zero_in_one_scope_is_still_checked_in_the_other() -> None:
    """Both scopes are read even when the first already says ON, so the reason
    names every scope that is enabled."""
    reads = _Reads(all_="0\n", default="0\n")
    decision = evaluate_ipv6(reads.sources())
    assert decision.state is Ipv6State.ON
    # Exact text and order: the scopes are named in the order they are read
    # (``all`` then ``default``), so the same host always logs the same line.
    assert decision.reason == "disable_ipv6 is 0 for 'all' and 'default'"


# ---------------------------------------------------------------- TC-14: a source that breaks its contract


def _sources_answering(
    values: Mapping[str, object], *, net: object = True, ipv6_dir: object = True
) -> Ipv6Sources:
    """Sources that return ``values`` (scope reads), ``net`` and ``ipv6_dir``
    (the two presence checks) unchecked, including values that break the
    declared ``str`` and ``bool`` contracts (a faulty injected source)."""

    def read(scope: str) -> str:
        return cast(str, values[scope])

    return Ipv6Sources(
        sysctl_net_present=lambda: cast(bool, net),
        ipv6_dir_present=lambda: cast(bool, ipv6_dir),
        read_disable_ipv6=read,
    )


_NOT_TEXT = [
    pytest.param(None, id="None"),
    pytest.param(1, id="int-1"),
    pytest.param(0, id="int-0"),
    pytest.param(True, id="True"),
    pytest.param(False, id="False"),
    pytest.param(1.0, id="float-1"),
    pytest.param(b"1", id="bytes-1"),
    pytest.param(b"0", id="bytes-0"),
    pytest.param(["1"], id="list"),
    pytest.param(object(), id="object"),
]


@pytest.mark.parametrize("bad", _NOT_TEXT)
@pytest.mark.parametrize("bad_scope", ["all", "default"])
def test_tc14_a_non_text_value_is_unknown_never_off(bad: object, bad_scope: str) -> None:
    """Even a value that looks like a one (``1``, ``True``, ``b"1"``) is not
    the text ``"1"``, so it cannot make IPv6 count as off."""
    other = "default" if bad_scope == "all" else "all"
    decision = evaluate_ipv6(_sources_answering({bad_scope: bad, other: "1\n"}))
    assert decision.state is Ipv6State.UNKNOWN, decision.reason
    assert decision.supported is False
    assert f"{bad_scope}:" in decision.reason


@pytest.mark.parametrize("bad", _NOT_TEXT)
def test_tc14_the_guard_refuses_with_its_own_error_for_a_non_text_value(bad: object) -> None:
    """A faulty source must surface as the guard's defined refusal, not as an
    ``AttributeError`` from inside the evaluation that a caller catching
    ``SandboxNetworkGuardError`` would miss."""
    with pytest.raises(SandboxNetworkGuardError) as info:
        enforce_ipv6_guard(_sources_answering({"all": bad, "default": bad}))
    assert isinstance(info.value, SandboxIPv6RefusedError)
    assert info.value.decision.state is Ipv6State.UNKNOWN


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"all": "0\n", "default": None}, id="all-0-default-not-text"),
        pytest.param({"all": None, "default": "0\n"}, id="all-not-text-default-0"),
    ],
)
def test_tc14_a_zero_still_wins_over_a_non_text_value(values: dict[str, object]) -> None:
    """ON takes precedence over UNKNOWN, as it does for an unreadable scope."""
    decision = evaluate_ipv6(_sources_answering(values))
    assert decision.state is Ipv6State.ON, decision.reason


_NOT_BOOL = [
    pytest.param(None, id="None"),
    pytest.param(0, id="int-0"),
    pytest.param(1, id="int-1"),
    pytest.param("", id="empty-str"),
    pytest.param("no", id="str-no"),
    pytest.param("False", id="str-False"),
    pytest.param([], id="empty-list"),
    pytest.param(b"", id="empty-bytes"),
    pytest.param(object(), id="object"),
]
_ON_FACTS = {"all": "0\n", "default": "0\n"}


@pytest.mark.parametrize("bad", _NOT_BOOL)
def test_tc14_a_non_bool_ipv6_directory_check_is_unknown_never_off(bad: object) -> None:
    """A falsy non-bool from the presence check used to read as 'directory
    absent', which is OFF, even when the facts underneath say IPv6 is on."""
    decision = evaluate_ipv6(_sources_answering(_ON_FACTS, ipv6_dir=bad))
    assert decision.state is Ipv6State.UNKNOWN, decision.reason
    assert decision.supported is False
    assert decision.reason == (
        f"the ipv6 sysctl directory check returned a {type(bad).__name__}, not a bool"
    )


@pytest.mark.parametrize("bad", _NOT_BOOL)
def test_tc14_a_non_bool_net_sysctl_check_is_unknown_never_off(bad: object) -> None:
    """The same for the net-sysctl check: only a real ``True`` lets 'ipv6 absent'
    count, and only a real ``False`` is the documented 'not readable' case."""
    decision = evaluate_ipv6(_sources_answering(_ON_FACTS, net=bad, ipv6_dir=False))
    assert decision.state is Ipv6State.UNKNOWN, decision.reason
    assert decision.supported is False
    # The reason names the broken contract, not the documented "not readable"
    # case that only a real ``False`` may report.
    assert decision.reason == f"the net sysctl check returned a {type(bad).__name__}, not a bool"


@pytest.mark.parametrize("bad", _NOT_BOOL)
def test_tc14_the_guard_refuses_with_its_own_error_for_a_non_bool_check(bad: object) -> None:
    for kwargs in ({"ipv6_dir": bad}, {"net": bad, "ipv6_dir": False}):
        with pytest.raises(SandboxIPv6RefusedError) as info:
            enforce_ipv6_guard(_sources_answering(_ON_FACTS, **kwargs))
        assert info.value.decision.state is Ipv6State.UNKNOWN


def test_tc14_only_a_real_bool_pair_can_make_ipv6_off_by_absence() -> None:
    assert evaluate_ipv6(_sources_answering(_ON_FACTS, net=True, ipv6_dir=False)).state is Ipv6State.OFF
    assert evaluate_ipv6(_sources_answering(_ON_FACTS, net=True, ipv6_dir=True)).state is Ipv6State.ON


class _HostileText(Exception):
    """An exception whose own ``__str__`` raises: formatting it into a reason
    must not become a second, unrelated exception inside the guard."""

    def __str__(self) -> str:
        raise ValueError("str() of the exception is broken")


def _raise_hostile(*_: object) -> bool:
    raise _HostileText()


@pytest.mark.parametrize(
    ("which", "expected_in_reason"),
    [
        pytest.param("net", "could not check for the ipv6 sysctl directory", id="net-check"),
        pytest.param("ipv6_dir", "could not check for the ipv6 sysctl directory", id="ipv6-dir-check"),
        pytest.param("read", "all: unreadable", id="scope-read"),
    ],
)
def test_tc14_an_exception_with_a_broken_str_is_unknown_not_a_foreign_error(
    which: str, expected_in_reason: str
) -> None:
    sources = Ipv6Sources(
        sysctl_net_present=_raise_hostile if which == "net" else (lambda: True),
        ipv6_dir_present=_raise_hostile if which == "ipv6_dir" else (lambda: True),
        read_disable_ipv6=cast(Callable[[str], str], _raise_hostile) if which == "read" else (lambda scope: "1\n"),
    )
    decision = evaluate_ipv6(sources)
    assert decision.state is Ipv6State.UNKNOWN
    assert "_HostileText" in decision.reason and expected_in_reason in decision.reason
    with pytest.raises(SandboxIPv6RefusedError):
        enforce_ipv6_guard(sources)


def test_a_probe_that_raises_an_exception_with_a_broken_str_is_a_probe_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    with pytest.raises(SandboxNetworkCapacityProbeError) as info:
        resolve_effective_limit(_FailingProbe(_HostileText()))
    assert isinstance(info.value.__cause__, _HostileText)
    assert "_HostileText" in str(info.value)
    (record,) = _events(caplog, "sandbox_network_capacity_probe_failed")
    assert "_HostileText" in record.sandbox_network_event["error"]  # type: ignore[attr-defined]


def test_tc14_both_scopes_are_still_read_after_a_non_text_value() -> None:
    asked: list[str] = []

    def read(scope: str) -> str:
        asked.append(scope)
        return cast(str, None if scope == "all" else "1\n")

    decision = evaluate_ipv6(
        Ipv6Sources(lambda: True, lambda: True, read),
    )
    assert asked == ["all", "default"]
    assert decision.state is Ipv6State.UNKNOWN


# ---------------------------------------------------------------- TC-14: real procfs sources


def _write(root: Path, relative: str, text: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="ascii")


def test_proc_sources_ipv6_directory_absent_is_off(tmp_path: Path) -> None:
    (tmp_path / "net").mkdir()
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net")))
    assert decision.state is Ipv6State.OFF


def test_proc_sources_missing_net_sysctl_is_unknown_not_off(tmp_path: Path) -> None:
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "no-such-net")))
    assert decision.state is Ipv6State.UNKNOWN


@pytest.mark.parametrize(
    ("all_value", "default_value", "expected"),
    [
        ("1\n", "1\n", Ipv6State.OFF),
        ("0\n", "0\n", Ipv6State.ON),
        ("1\n", "0\n", Ipv6State.ON),
        ("0\n", "1\n", Ipv6State.ON),
        ("1\n", "x\n", Ipv6State.UNKNOWN),
    ],
)
def test_proc_sources_read_both_scopes_from_a_tree(
    tmp_path: Path, all_value: str, default_value: str, expected: Ipv6State
) -> None:
    _write(tmp_path, "net/ipv6/conf/all/disable_ipv6", all_value)
    _write(tmp_path, "net/ipv6/conf/default/disable_ipv6", default_value)
    assert evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net"))).state is expected


def test_proc_sources_a_missing_scope_file_is_unknown(tmp_path: Path) -> None:
    _write(tmp_path, "net/ipv6/conf/all/disable_ipv6", "1\n")
    (tmp_path / "net/ipv6/conf/default").mkdir(parents=True)
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net")))
    assert decision.state is Ipv6State.UNKNOWN
    assert "default" in decision.reason


def test_proc_sources_an_unreadable_scope_file_is_unknown(tmp_path: Path) -> None:
    _write(tmp_path, "net/ipv6/conf/all/disable_ipv6", "1\n")
    (tmp_path / "net/ipv6/conf/default/disable_ipv6").mkdir(parents=True)  # a directory cannot be read as a file
    assert evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net"))).state is Ipv6State.UNKNOWN


def test_proc_sources_a_net_sysctl_that_is_a_file_is_unknown_not_absent(tmp_path: Path) -> None:
    """``stat('<file>/ipv6')`` is ``NotADirectoryError``, not ``FileNotFoundError``:
    only the latter may count as 'the ipv6 directory is absent'."""
    (tmp_path / "net").write_text("not a directory", encoding="ascii")
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net")))
    assert decision.state is Ipv6State.UNKNOWN
    assert "NotADirectoryError" in decision.reason


def test_proc_sources_a_scope_file_that_is_not_ascii_is_unknown(tmp_path: Path) -> None:
    (tmp_path / "net/ipv6/conf/all").mkdir(parents=True)
    (tmp_path / "net/ipv6/conf/all/disable_ipv6").write_bytes(b"1\xff")
    _write(tmp_path, "net/ipv6/conf/default/disable_ipv6", "1\n")
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net")))
    assert decision.state is Ipv6State.UNKNOWN
    assert "all: unreadable (UnicodeDecodeError" in decision.reason


def test_proc_sources_a_failed_stat_is_unknown_not_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fail-open trap: ``os.path.isdir`` would turn a permission error into
    'absent', and 'absent' means IPv6 off."""
    (tmp_path / "net").mkdir()
    ipv6_path = str(tmp_path / "net" / "ipv6")
    real_stat = os.stat

    def stat(path: str | os.PathLike[str] | int, *args: object, **kwargs: object) -> os.stat_result:
        if str(path) == ipv6_path:
            raise PermissionError(13, "Permission denied", ipv6_path)
        return real_stat(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "stat", stat)
    decision = evaluate_ipv6(proc_ipv6_sources(str(tmp_path / "net")))
    assert decision.state is Ipv6State.UNKNOWN
    assert not decision.supported


def test_proc_sources_on_this_host_agree_with_a_direct_look() -> None:
    """The real /proc, once. The state depends on the host (this one boots with
    ipv6.disable=1); the assertion is only that the guard agrees with what the
    directory listing says, never what the value should be."""
    decision = evaluate_ipv6(proc_ipv6_sources())
    net, ipv6 = Path("/proc/sys/net"), Path("/proc/sys/net/ipv6")
    if not net.exists():
        assert decision.state is Ipv6State.UNKNOWN
    elif not ipv6.exists():
        assert decision.state is Ipv6State.OFF
    else:
        assert isinstance(decision.state, Ipv6State)
    assert decision.supported is (decision.state is Ipv6State.OFF)


# ---------------------------------------------------------------- INV-9: refusals are observable


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if getattr(record, "sandbox_network_event", {}).get("event") == event
    ]


def test_a_capacity_refusal_is_logged_with_structured_fields(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(1)
    limiter.reserve("first")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("second")
    (record,) = _events(caplog, "sandbox_network_capacity_refused")
    assert record.levelno == logging.WARNING
    assert record.sandbox_network_event == {  # type: ignore[attr-defined]
        "event": "sandbox_network_capacity_refused",
        "owner": "second",
        "limit": 1,
        "in_use": 1,
    }


def _sequence(caplog: pytest.LogCaptureFixture) -> list[tuple[str, int, object]]:
    """``(event, level, in_use)`` of every guard record, in emission order."""
    return [
        (
            record.sandbox_network_event["event"],
            record.levelno,
            record.sandbox_network_event.get("in_use"),
        )
        for record in caplog.records
        if hasattr(record, "sandbox_network_event")
    ]


def test_reservations_and_releases_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(3)
    limiter.reserve("holder")
    slot = limiter.reserve("a")
    limiter.release(slot)
    limiter.release(slot)
    assert _sequence(caplog) == [
        ("sandbox_network_slot_reserved", logging.DEBUG, 1),
        ("sandbox_network_slot_reserved", logging.DEBUG, 2),
        ("sandbox_network_slot_released", logging.DEBUG, 1),
        ("sandbox_network_slot_release_ignored", logging.DEBUG, 1),
    ]
    reserved = _events(caplog, "sandbox_network_slot_reserved")[1]
    assert reserved.sandbox_network_event == {  # type: ignore[attr-defined]
        "event": "sandbox_network_slot_reserved",
        "owner": "a",
        "limit": 3,
        "in_use": 2,
    }
    assert slot.owner == "a"
    (released,) = _events(caplog, "sandbox_network_slot_released")
    assert released.sandbox_network_event == {  # type: ignore[attr-defined]
        "event": "sandbox_network_slot_released",
        "owner": "a",
        "limit": 3,
        "in_use": 1,
    }


def test_every_guard_event_is_logged_under_the_one_documented_logger(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Operators filter on the logger name; it is part of the observable contract
    (a child or renamed logger would silently drop a filter or a routing rule)."""
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    assert sn.logger.name == "ocbrain.sandbox.network"
    limiter = NetworkSlotLimiter(1)
    slot = limiter.reserve("first")
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("second")
    limiter.release(slot)
    with pytest.raises(SandboxNetworkCapacityProbeError):
        resolve_effective_limit(_FailingProbe(OSError("no daemon")))
    with pytest.raises(SandboxIPv6RefusedError):
        enforce_ipv6_guard(_Reads(all_="0\n").sources())
    guard_records = [r for r in caplog.records if hasattr(r, "sandbox_network_event")]
    assert {event for event, _level, _in_use in _sequence(caplog)} >= {
        "sandbox_network_slot_reserved",
        "sandbox_network_capacity_refused",
        "sandbox_network_slot_released",
        "sandbox_network_capacity_probe_failed",
        "sandbox_network_ipv6_refused",
    }
    assert {r.name for r in guard_records} == {"ocbrain.sandbox.network"}


class _RaisingFilter(logging.Filter):
    """A log filter that fails, standing in for any logging hook that raises:
    ``logging`` swallows a failing *handler*, but not a failing *filter*."""

    def __init__(self, error: BaseException) -> None:
        super().__init__()
        self._error = error

    def filter(self, record: logging.LogRecord) -> bool:
        raise self._error


@contextmanager
def _logging_fails(error: BaseException) -> Iterator[None]:
    hostile = _RaisingFilter(error)
    sn.logger.addFilter(hostile)
    try:
        yield
    finally:
        sn.logger.removeFilter(hostile)


_LOGGING_FAILURES = [
    pytest.param(RuntimeError("log sink down"), id="RuntimeError"),
    pytest.param(KeyboardInterrupt(), id="KeyboardInterrupt"),
    pytest.param(asyncio.CancelledError(), id="CancelledError"),
]


@pytest.mark.parametrize("error", _LOGGING_FAILURES)
def test_a_failing_log_call_cannot_leak_a_reserved_slot(
    caplog: pytest.LogCaptureFixture, error: BaseException
) -> None:
    """A slot that ``reserve`` took but never handed back could never be
    released, so each one would shrink the limit for good (INV-7)."""
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(3)
    keeper = limiter.reserve("an unrelated holder")
    for attempt in range(6):
        with _logging_fails(error), pytest.raises(type(error)):
            limiter.reserve(f"attempt-{attempt}")
        assert limiter.in_use == 1, f"attempt {attempt}: a slot leaked, or the other holder lost its slot"
    first, second = limiter.reserve("after-1"), limiter.reserve("after-2")
    assert limiter.in_use == 3
    with pytest.raises(SandboxNetworkCapacityError):
        limiter.reserve("one too many")
    assert limiter.release(keeper) is True, "the unrelated holder must still own its slot"
    assert limiter.release(first) is True and limiter.release(second) is True
    assert limiter.in_use == 0


def test_an_owner_whose_repr_raises_cannot_leak_a_slot() -> None:
    """The log record is built from ``repr(owner)`` at any log level, so a
    hostile owner object fails the log call without any logging setup."""

    class _HostileOwner:
        def __repr__(self) -> str:
            raise ValueError("repr is broken")

    limiter = NetworkSlotLimiter(2)
    for attempt in range(4):
        with pytest.raises(ValueError, match="repr is broken"):
            limiter.reserve(cast(str, _HostileOwner()))
        assert limiter.in_use == 0, f"attempt {attempt} leaked a slot"
    assert limiter.release(limiter.reserve("fine")) is True


def test_a_failing_log_call_on_a_refusal_changes_no_state(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(1)
    held = limiter.reserve("holder")
    with _logging_fails(RuntimeError("log sink down")), pytest.raises(RuntimeError):
        limiter.reserve("refused")
    assert limiter.in_use == 1
    assert limiter.release(held) is True
    assert limiter.in_use == 0


def test_a_failing_log_call_on_release_still_releases(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = NetworkSlotLimiter(1)
    slot = limiter.reserve("a")
    with _logging_fails(RuntimeError("log sink down")), pytest.raises(RuntimeError):
        limiter.release(slot)
    assert limiter.in_use == 0, "the slot was freed before the log call and must stay freed"
    assert limiter.release(slot) is False
    limiter.reserve("b")


def test_an_ipv6_refusal_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    with pytest.raises(SandboxIPv6RefusedError):
        enforce_ipv6_guard(_Reads(all_="0\n").sources())
    (record,) = _events(caplog, "sandbox_network_ipv6_refused")
    assert record.levelno == logging.WARNING
    assert record.sandbox_network_event["state"] == "on"  # type: ignore[attr-defined]


def test_a_probe_failure_and_the_resolved_limit_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    with pytest.raises(SandboxNetworkCapacityProbeError):
        resolve_effective_limit(_FailingProbe(RuntimeError("down")))
    (failed,) = _events(caplog, "sandbox_network_capacity_probe_failed")
    assert failed.levelno == logging.ERROR
    assert failed.sandbox_network_event["error"] == "RuntimeError: down"  # type: ignore[attr-defined]
    resolve_effective_limit(_FixedProbe(31))
    (record,) = _events(caplog, "sandbox_network_capacity_resolved")
    assert record.levelno == logging.INFO
    assert record.sandbox_network_event == {  # type: ignore[attr-defined]
        "event": "sandbox_network_capacity_resolved",
        "probe_result": 31,
        "ceiling": 29,
        "effective_limit": 29,
    }


def test_an_ipv6_pass_is_logged_at_debug(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    enforce_ipv6_guard(_Reads().sources())
    (record,) = _events(caplog, "sandbox_network_ipv6_ok")
    assert record.levelno == logging.DEBUG
    assert record.sandbox_network_event["state"] == "off"  # type: ignore[attr-defined]
    assert not _events(caplog, "sandbox_network_ipv6_refused")


def test_every_name_in_all_exists() -> None:
    missing = [name for name in sn.__all__ if not hasattr(sn, name)]
    assert not missing, f"__all__ lists names the module does not define: {missing}"


def test_all_lists_every_public_name_the_module_defines() -> None:
    """The other direction: a public class, function or constant added later
    must be exported on purpose, not forgotten. ``logger`` is the one public
    name that is deliberately not part of the interface."""
    tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
    defined: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            defined.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            defined.add(node.target.id)
        elif isinstance(node, ast.Assign):
            defined.update(target.id for target in node.targets if isinstance(target, ast.Name))
    public = {name for name in defined if not name.startswith("_")} - {"logger", "__all__"}
    assert public == set(sn.__all__)
    assert len(sn.__all__) == len(set(sn.__all__)), "__all__ lists a name twice"


# ======================================================================
# B11 -- the pure parts DockerBackend uses for per-sandbox networks
# (spec section 4.1, TC-08; decision record DR-6; register Q34-3 and Q34-4)
# ======================================================================

import json  # noqa: E402
import signal  # noqa: E402
import stat  # noqa: E402

_HANDLE = "docker-0123456789ab"
_OWNER = "0123456789abcdef0123456789abcdef"
_BRIDGE = "ocbsbx01234567"
_SLOT = "ocbrain-sbxnet-03"


def _labels() -> dict[str, str]:
    return sn.network_labels(handle_id=_HANDLE, owner_id=_OWNER)


def _inspected() -> dict[str, object]:
    """One element of ``docker network inspect`` for a correctly built network."""
    return {
        "Name": _SLOT,
        "Driver": "bridge",
        "Internal": True,
        "EnableIPv6": False,
        "Options": {
            "com.docker.network.bridge.enable_icc": "false",
            "com.docker.network.bridge.name": _BRIDGE,
        },
        "Labels": _labels(),
        "IPAM": {"Driver": "default", "Config": [{"Subnet": "172.20.0.0/16", "Gateway": "172.20.0.1"}]},
        "Containers": {},
    }


def _validate(element: object) -> str:
    return sn.validate_network_topology(element, network_name=_SLOT, bridge_name=_BRIDGE, labels=_labels())


# -------------------------------------------------------------- names


def test_slot_names_are_distinct_two_digit_and_cover_exactly_the_ceiling() -> None:
    names = [sn.slot_network_name(i) for i in range(sn.MAX_CONCURRENT_SANDBOX_NETWORKS)]
    assert len(set(names)) == 29
    assert names[0] == "ocbrain-sbxnet-00" and names[28] == "ocbrain-sbxnet-28"
    assert all(name.startswith(sn.SLOT_NAME_PREFIX) for name in names)


@pytest.mark.parametrize("index", [-1, 29, 100])
def test_a_slot_index_outside_the_ceiling_is_refused(index: int) -> None:
    with pytest.raises(ValueError):
        sn.slot_network_name(index)


@pytest.mark.parametrize("index", [True, 1.0, "3", None])
def test_a_slot_index_that_is_not_an_int_is_refused(index: object) -> None:
    with pytest.raises(TypeError):
        sn.slot_network_name(index)  # type: ignore[arg-type]


def test_the_bridge_name_is_the_prefix_plus_eight_hex_digits_of_the_handle() -> None:
    name = sn.bridge_name_for_handle(_HANDLE)
    assert name == _BRIDGE
    assert name.startswith(sn.SANDBOX_BRIDGE_PREFIX) and len(name) == 14 <= 15


@pytest.mark.parametrize(
    "bad",
    ["", "docker", "docker-", "docker-0123456789a", "docker-0123456789AB", "DOCKER-0123456789ab", "docker-0123456789ab; x", "../docker-0123456789ab", "0123456789ab"],
)
def test_a_malformed_handle_id_cannot_name_a_bridge(bad: str) -> None:
    with pytest.raises(ValueError):
        sn.bridge_name_for_handle(bad)


def test_the_slot_name_never_collides_with_the_retired_shared_network_or_the_bridge_prefix() -> None:
    assert not any(sn.slot_network_name(i) == "ocbrain-sandbox-net" for i in range(29))
    assert not sn.SLOT_NAME_PREFIX.startswith(sn.SANDBOX_BRIDGE_PREFIX)
    assert not sn.PROBE_NAME_PREFIX.startswith(sn.SLOT_NAME_PREFIX)


def test_labels_carry_the_marker_the_handle_and_the_owner() -> None:
    assert _labels() == {"ocbrain.sandbox": "1", "ocbrain.sandbox.handle": _HANDLE, "ocbrain.sandbox.owner": _OWNER}
    assert sn.LABEL_PROBE not in _labels(), "the probe label must never mark a sandbox network"


# -------------------------------------------------------------- topology (TC-08)


def test_a_correct_network_is_accepted_and_yields_its_gateway() -> None:
    assert _validate(_inspected()) == "172.20.0.1"


def _without(key: str) -> dict[str, object]:
    element = _inspected()
    del element[key]
    return element


def _with(**changes: object) -> dict[str, object]:
    element = _inspected()
    element.update(changes)
    return element


def _options(**changes: str | None) -> dict[str, object]:
    options = dict(cast("dict[str, str]", _inspected()["Options"]))
    for key, value in changes.items():
        full = f"com.docker.network.bridge.{key}"
        if value is None:
            options.pop(full, None)
        else:
            options[full] = value
    return _with(Options=options)


@pytest.mark.parametrize(
    ("element", "fragment"),
    [
        (_with(Internal=False), "Internal"),
        (_without("Internal"), "Internal"),
        (_with(Internal="true"), "Internal"),
        (_with(EnableIPv6=True), "EnableIPv6"),
        (_without("EnableIPv6"), "EnableIPv6"),
        (_with(EnableIPv6="false"), "EnableIPv6"),
        (_with(EnableIPv6=None), "EnableIPv6"),
        (_with(Driver="host"), "driver"),
        (_with(Driver="macvlan"), "driver"),
        (_with(Name="somebody-elses"), "name is"),
        (_options(enable_icc="true"), "enable_icc"),
        (_options(enable_icc=None), "enable_icc"),
        (_options(name="docker0"), "bridge name"),
        (_options(name=None), "bridge name"),
        (_without("Options"), "Options is missing"),
        (_with(Options=[]), "Options is missing"),
        (_without("Labels"), "Labels is missing"),
        (_with(Labels={**_labels(), "ocbrain.sandbox.owner": "someone-else"}), "ocbrain.sandbox.owner"),
        (_with(Labels={k: v for k, v in _labels().items() if k != "ocbrain.sandbox"}), "label ocbrain.sandbox "),
        (_with(Containers={"abc": {}}), "already has containers"),
        (_without("IPAM"), "IPAM is missing"),
        (_with(IPAM={"Config": []}), "no configuration"),
        (_with(IPAM={"Config": None}), "no configuration"),
        (_with(IPAM={"Config": [{"Subnet": "fd00::/64", "Gateway": "fd00::1"}]}), "non-IPv4"),
        (_with(IPAM={"Config": [{"Subnet": "172.20.0.0/16", "Gateway": "172.20.0.1"}, {"Subnet": "fd00::/64"}]}), "non-IPv4"),
        (_with(IPAM={"Config": [{"Subnet": "172.20.0.0/16", "Gateway": "10.0.0.1"}]}), "outside its subnet"),
        (_with(IPAM={"Config": [{"Subnet": "172.20.0.0/16"}]}), "no IPv4 gateway"),
        (_with(IPAM={"Config": [{"Subnet": "not-a-subnet", "Gateway": "172.20.0.1"}]}), "not an address range"),
        (_with(IPAM={"Config": [{"Subnet": "172.20.0.0/16", "Gateway": "nonsense"}]}), "not an address"),
        (_with(IPAM={"Config": ["junk"]}), "no subnet"),
    ],
)
def test_every_deviation_from_the_specified_topology_is_rejected(element: dict[str, object], fragment: str) -> None:
    with pytest.raises(sn.SandboxNetworkTopologyError) as info:
        _validate(element)
    assert any(fragment in problem for problem in info.value.problems), info.value.problems


@pytest.mark.parametrize("not_an_object", [None, [], "x", 3, [_inspected()]])
def test_inspect_output_that_is_not_one_json_object_is_rejected(not_an_object: object) -> None:
    with pytest.raises(sn.SandboxNetworkTopologyError):
        _validate(not_an_object)


def test_every_problem_is_listed_not_just_the_first() -> None:
    bad = _inspected()
    bad.update(Internal=False, EnableIPv6=True, Driver="host")
    with pytest.raises(sn.SandboxNetworkTopologyError) as info:
        _validate(bad)
    assert len(info.value.problems) >= 3


def test_a_json_round_trip_of_a_real_inspect_shape_is_accepted() -> None:
    assert _validate(json.loads(json.dumps(_inspected()))) == "172.20.0.1"


def test_a_topology_refusal_survives_pickle_and_copy() -> None:
    error = sn.SandboxNetworkTopologyError(["a", "b"])
    for clone in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert isinstance(clone, sn.SandboxNetworkTopologyError)
        assert clone.problems == ["a", "b"] and str(clone) == str(error)
    assert isinstance(error, sn.SandboxNetworkGuardError) and isinstance(error, RuntimeError)


# -------------------------------------------------------------- the bridge's own IPv6 state (Q34-3 layer 3)


def _tree(tmp_path: Path, *, bridge_visible: bool = True, ipv6: bool = True, disable: str | None = "1") -> tuple[str, str]:
    sys_class_net = tmp_path / "sys" / "class" / "net"
    sysctl_net = tmp_path / "proc" / "sys" / "net"
    sys_class_net.mkdir(parents=True)
    sysctl_net.mkdir(parents=True)
    if bridge_visible:
        (sys_class_net / _BRIDGE).mkdir()
    if ipv6:
        conf = sysctl_net / "ipv6" / "conf" / _BRIDGE
        conf.mkdir(parents=True)
        if disable is not None:
            (conf / "disable_ipv6").write_text(disable + "\n", encoding="ascii")
    return str(sys_class_net), str(sysctl_net)


def _facts(tmp_path: Path, **kwargs: object) -> sn.BridgeIpv6Facts:
    sys_class_net, sysctl_net = _tree(tmp_path, **kwargs)  # type: ignore[arg-type]
    return sn.read_bridge_ipv6_facts(_BRIDGE, sys_class_net=sys_class_net, sysctl_net=sysctl_net)


def test_a_bridge_with_disable_ipv6_one_passes(tmp_path: Path) -> None:
    facts = _facts(tmp_path)
    assert facts == sn.BridgeIpv6Facts(True, True, True, "1", None)
    assert sn.bridge_ipv6_problem(facts) is None


@pytest.mark.parametrize("value", ["0", "2", "", "on"])
def test_a_bridge_whose_disable_ipv6_is_not_exactly_one_is_refused(tmp_path: Path, value: str) -> None:
    problem = sn.bridge_ipv6_problem(_facts(tmp_path, disable=value))
    assert problem is not None and "disable_ipv6" in problem


def test_a_host_without_an_ipv6_stack_has_nothing_to_read_and_nothing_to_refuse(tmp_path: Path) -> None:
    facts = _facts(tmp_path, ipv6=False)
    assert facts.ipv6_stack is False and facts.disable_ipv6 is None
    assert sn.bridge_ipv6_problem(facts) is None


def test_a_bridge_the_controller_cannot_see_is_refused(tmp_path: Path) -> None:
    problem = sn.bridge_ipv6_problem(_facts(tmp_path, bridge_visible=False))
    assert problem is not None and "not visible" in problem


def test_an_unreadable_procfs_is_a_refusal_not_a_pass(tmp_path: Path) -> None:
    sys_class_net, _ = _tree(tmp_path)
    facts = sn.read_bridge_ipv6_facts(_BRIDGE, sys_class_net=sys_class_net, sysctl_net=str(tmp_path / "nowhere"))
    problem = sn.bridge_ipv6_problem(facts)
    assert problem is not None and "not readable" in problem


def test_a_missing_per_interface_file_on_an_ipv6_host_is_a_refusal(tmp_path: Path) -> None:
    facts = _facts(tmp_path, disable=None)
    assert facts.error is not None
    problem = sn.bridge_ipv6_problem(facts)
    assert problem is not None and "could not be read" in problem


# -------------------------------------------------------------- the owner lease (Q34-4)


def _lease_dir(tmp_path: Path, daemon: str = "daemon-1") -> str:
    return sn.lease_dir_for_daemon(str(tmp_path / "state"), daemon)


def test_a_lease_is_an_exclusive_lock_on_a_private_file(tmp_path: Path) -> None:
    directory = _lease_dir(tmp_path)
    lease = sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    try:
        assert lease.held and lease.path == os.path.join(directory, _OWNER + ".lease")
        assert stat.S_IMODE(os.stat(lease.path).st_mode) == 0o600
        assert stat.S_IMODE(os.stat(directory).st_mode) == 0o700
        assert sn.list_lease_owner_ids(directory) == [_OWNER]
        assert sn.try_take_dead_lease(directory, _OWNER) is None, "a held lease is a live owner"
        with pytest.raises(sn.SandboxNetworkLeaseError):
            sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    finally:
        lease.release()


def test_a_lease_that_is_dropped_is_released(tmp_path: Path) -> None:
    """Holding the lease is holding the object: dropping it frees the lock, so a
    backend that loses its lease object can never keep appearing alive."""
    directory = _lease_dir(tmp_path)
    sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    gc.collect()
    fd = sn.try_take_dead_lease(directory, _OWNER)
    assert fd is not None
    os.close(fd)


def test_releasing_a_lease_removes_the_file_and_is_idempotent(tmp_path: Path) -> None:
    directory = _lease_dir(tmp_path)
    lease = sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    lease.release()
    lease.release()
    assert not lease.held and sn.list_lease_owner_ids(directory) == []
    assert sn.try_take_dead_lease(directory, _OWNER) is None, "no file proves nothing"


def test_a_lease_is_never_listed_until_it_is_locked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The window the review found: a lease file that exists but is not locked yet
    looks like a dead owner's, so a peer's reaper could remove it from under its
    owner. The file is therefore published (``link``) only after it is locked."""
    directory = _lease_dir(tmp_path)
    real_link = os.link
    seen: list[tuple[list[str], bool]] = []

    def spy(src: str, dst: str, **kwargs: Any) -> None:
        listed = sn.list_lease_owner_ids(directory)
        probe = os.open(src, os.O_RDWR)
        try:
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = False
                fcntl.flock(probe, fcntl.LOCK_UN)
            except BlockingIOError:
                locked = True
        finally:
            os.close(probe)
        seen.append((listed, locked))
        real_link(src, dst, **kwargs)

    monkeypatch.setattr(os, "link", spy)
    lease = sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    try:
        assert seen == [([], True)], "published before it was locked, or listed before it was published"
        assert sn.list_lease_owner_ids(directory) == [_OWNER]
    finally:
        lease.release()


def test_acquiring_leaves_no_staging_file_behind(tmp_path: Path) -> None:
    directory = _lease_dir(tmp_path)
    lease = sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    try:
        with pytest.raises(sn.SandboxNetworkLeaseError, match="already exists"):
            sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
        assert sorted(os.listdir(directory)) == [_OWNER + ".lease"]
    finally:
        lease.release()
    assert os.listdir(directory) == []


def test_a_failure_to_publish_closes_and_removes_what_it_made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = _lease_dir(tmp_path)

    def refuse(src: str, dst: str, **kwargs: Any) -> None:
        raise PermissionError("simulated: hard links are not allowed here")

    monkeypatch.setattr(os, "link", refuse)
    with pytest.raises(sn.SandboxNetworkLeaseError, match="cannot lock and publish"):
        sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    assert os.listdir(directory) == []


def test_a_lease_directory_that_cannot_be_listed_is_an_error_not_an_empty_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _lease_dir(tmp_path)

    def deny(_path: str) -> list[str]:
        raise PermissionError("simulated")

    monkeypatch.setattr(os, "listdir", deny)
    with pytest.raises(sn.SandboxNetworkLeaseError, match="cannot list"):
        sn.list_lease_owner_ids(directory)


@pytest.mark.parametrize("bad", ["", "abc", _OWNER.upper(), _OWNER + "0", "../" + _OWNER, "x" * 32])
def test_a_malformed_owner_id_is_refused_everywhere(tmp_path: Path, bad: str) -> None:
    directory = _lease_dir(tmp_path)
    with pytest.raises(sn.SandboxNetworkLeaseError):
        sn.OwnerLease.acquire(lease_dir=directory, owner_id=bad)
    assert sn.try_take_dead_lease(directory, bad) is None


def test_listing_ignores_names_that_are_not_leases(tmp_path: Path) -> None:
    directory = _lease_dir(tmp_path)
    for name in ("junk", "x.lease", _OWNER + ".lock", "not-hex-" + "0" * 24 + ".lease"):
        Path(directory, name).write_text("", encoding="ascii")
    Path(directory, "f" * 32 + ".lease").write_text("", encoding="ascii")
    assert sn.list_lease_owner_ids(directory) == ["f" * 32]
    assert sn.list_lease_owner_ids(str(tmp_path / "missing")) == []


_HOLDER = (
    "import os, sys, time\n"
    "from core.sandbox.backends._sandbox_network import OwnerLease\n"
    "lease = OwnerLease.acquire(lease_dir=sys.argv[1], owner_id=sys.argv[2])  # kept referenced: a dropped lease is released\n"
    "print('held', flush=True)\n"
    "time.sleep(120)\n"
)


def _spawn_holder(directory: str, owner: str) -> subprocess.Popen[str]:
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    proc = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, directory, owner],
        stdout=subprocess.PIPE,
        text=True,
        env=env,
        cwd=REPO_ROOT,
    )
    assert proc.stdout is not None and proc.stdout.readline().strip() == "held"
    return proc


def test_a_peer_process_is_alive_until_it_dies_and_then_provably_dead(tmp_path: Path) -> None:
    """The point of the lease: the kernel, not a pid, says when the owner is gone.
    A killed holder (SIGKILL: no cleanup code runs) leaves its file behind with the
    lock free, which is exactly the proof the reaper needs."""
    directory = _lease_dir(tmp_path)
    peer = _spawn_holder(directory, _OWNER)
    try:
        assert sn.try_take_dead_lease(directory, _OWNER) is None, "the holder is alive"
        peer.send_signal(signal.SIGKILL)
        peer.wait(timeout=30)
        assert os.path.exists(os.path.join(directory, _OWNER + ".lease")), "a killed owner cannot clean up"
        fd = sn.try_take_dead_lease(directory, _OWNER)
        assert fd is not None, "the lock must be free once the holder is dead"
        try:
            # while we hold it nobody else can also claim the owner is dead
            assert sn.try_take_dead_lease(directory, _OWNER) is None
        finally:
            os.close(fd)
    finally:
        if peer.poll() is None:
            peer.kill()
            peer.wait(timeout=30)


def test_a_child_process_does_not_inherit_the_lease(tmp_path: Path) -> None:
    """The descriptor is close-on-exec: a docker CLI child started with
    subprocess must not keep a dead controller's lease alive."""
    directory = _lease_dir(tmp_path)
    lease = sn.OwnerLease.acquire(lease_dir=directory, owner_id=_OWNER)
    try:
        listing = subprocess.run(["ls", "-l", f"/proc/{os.getpid()}/fd"], capture_output=True, text=True, check=False)
        child = subprocess.run(
            [sys.executable, "-c", "import os; print(sorted(os.listdir('/proc/self/fd')))"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert listing.returncode == 0
        fd = lease._fd  # the descriptor number in THIS process
        assert fd is not None and f"'{fd}'" not in child.stdout, child.stdout
    finally:
        lease.release()


def test_lease_directories_are_keyed_on_the_daemon_and_sanitised(tmp_path: Path) -> None:
    one = _lease_dir(tmp_path, "daemon-1")
    two = _lease_dir(tmp_path, "daemon-2")
    odd = _lease_dir(tmp_path, "../../etc:passwd")
    assert len({one, two, odd}) == 3
    state = str(tmp_path / "state")
    assert all(os.path.dirname(path) == state for path in (one, two, odd)), "no daemon id can leave the state directory"
    for bad in ("", "///", ":::"):
        with pytest.raises(sn.SandboxNetworkLeaseError):
            sn.lease_dir_for_daemon(state, bad)


def test_an_unsafe_state_directory_is_refused(tmp_path: Path) -> None:
    open_dir = tmp_path / "open"
    open_dir.mkdir()
    os.chmod(open_dir, 0o777)
    with pytest.raises(sn.SandboxNetworkLeaseError, match="writable by others"):
        sn.lease_dir_for_daemon(str(open_dir), "d")
    target = tmp_path / "target"
    target.mkdir(mode=0o700)
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(sn.SandboxNetworkLeaseError):
        sn.lease_dir_for_daemon(str(link), "d")
    a_file = tmp_path / "file"
    a_file.write_text("x", encoding="ascii")
    with pytest.raises(sn.SandboxNetworkLeaseError):
        sn.lease_dir_for_daemon(str(a_file), "d")


def test_the_default_state_directory_honours_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(sn.STATE_DIR_ENV, str(tmp_path / "chosen"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert sn.default_state_dir() == str(tmp_path / "chosen"), "the explicit setting wins over everything"


def test_the_default_state_directory_is_persistent_not_temporary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Docker keeps its networks across a reboot; a temporary directory does not
    keep the leases that say who owned them (section 25.5)."""
    monkeypatch.delenv(sn.STATE_DIR_ENV, raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert sn.default_state_dir() == str(tmp_path / "xdg" / "ocbrain" / "sandbox")
    monkeypatch.delenv("XDG_STATE_HOME")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    assert sn.default_state_dir() == str(home / ".local" / "state" / "ocbrain" / "sandbox")
    for value in ("relative/xdg", ""):  # a relative or empty XDG_STATE_HOME is ignored, as the XDG specification says
        monkeypatch.setenv("XDG_STATE_HOME", value)
        assert sn.default_state_dir() == str(home / ".local" / "state" / "ocbrain" / "sandbox")
    assert not str(home).startswith(tempfile.gettempdir() + os.sep + "ocbrain-sandbox-state-")


def test_the_temporary_directory_is_only_the_last_resort(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(sn.STATE_DIR_ENV, raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "no-such-home"))
    chosen = sn.default_state_dir()
    assert os.path.dirname(chosen) == tempfile.gettempdir()
    assert os.path.basename(chosen).startswith("ocbrain-sandbox-state-")


# -------------------------------------------------------------- the limiter's reclaim (B03's reservation window)


def test_reclaim_returns_only_slots_whose_owner_is_not_live() -> None:
    limiter = sn.NetworkSlotLimiter(3)
    kept = limiter.reserve("live-handle")
    limiter.reserve("lost-1")
    limiter.reserve("lost-2")
    assert limiter.held_owners() == {"live-handle", "lost-1", "lost-2"}
    with pytest.raises(sn.SandboxNetworkCapacityError):
        limiter.reserve("one-too-many")
    assert limiter.reclaim_unowned({"live-handle"}) == 2
    assert limiter.in_use == 1 and limiter.held_owners() == {"live-handle"}
    assert limiter.reclaim_unowned({"live-handle"}) == 0, "idempotent"
    assert limiter.release(kept) is True
    limiter.reserve("fits-now")


def test_a_reclaimed_slot_cannot_be_released_a_second_time() -> None:
    limiter = sn.NetworkSlotLimiter(1)
    slot = limiter.reserve("lost")
    assert limiter.reclaim_unowned(set()) == 1
    assert limiter.release(slot) is False
    assert limiter.in_use == 0


def test_a_slot_reserved_and_never_received_is_recoverable() -> None:
    """The window B03 documented: reserve() returned, then the caller was
    interrupted before it held the slot. Nobody can release a slot they never
    saw, so without reclaim the capacity is gone for the life of the process."""
    limiter = sn.NetworkSlotLimiter(1)
    limiter.reserve("docker-aaaaaaaaaaaa")  # the return value is thrown away on purpose
    with pytest.raises(sn.SandboxNetworkCapacityError):
        limiter.reserve("docker-bbbbbbbbbbbb")
    assert limiter.reclaim_unowned(set()) == 1
    limiter.reserve("docker-bbbbbbbbbbbb")


def test_reclaim_is_logged_with_structured_fields(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    limiter = sn.NetworkSlotLimiter(2)
    limiter.reserve("lost")
    limiter.reclaim_unowned(set())
    (record,) = _events(caplog, "sandbox_network_slot_reclaimed")
    assert record.levelno == logging.WARNING
    assert record.sandbox_network_event["owner"] == "lost"  # type: ignore[attr-defined]


def test_the_public_emit_writes_the_same_record_shape(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ocbrain.sandbox.network")
    sn.emit_network_event(logging.INFO, "sandbox_network_probe_event", answer=7)
    (record,) = _events(caplog, "sandbox_network_probe_event")
    assert record.sandbox_network_event["answer"] == 7  # type: ignore[attr-defined]
