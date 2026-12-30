"""core/sandbox/backends/_sandbox_network.py -- capacity and IPv6 guard
primitives for per-sandbox networks.

Workstream ``sandbox-network-isolation``, batch B03. Governing text:
docs/architecture/sandbox-network-isolation-master-specification.md,
section 8 (capacity), section 9 (IPv6), invariants INV-7 and INV-8, test
TC-14. Evidence record: reconciliation document section 22 (OD-6).

STATUS: WIRED BY B11. ``DockerBackend.create()`` calls the guards for every
networked sandbox (``allowed_hosts`` set), and ``DockerBackend`` uses the
primitives added below for per-sandbox networks, the owner lease and the
reaper. Up to B03 this module was inert and a test pinned that; B11 replaced
the pin with wiring tests (reconciliation section 25). What that does NOT
mean: INV-7 and INV-8 are claimed only with their evidence (batch B13), no
``SandboxCapability`` changes because of this module, and the IPv6 reading
below is still a precheck, not proof.

What is here
------------
* ``MAX_CONCURRENT_SANDBOX_NETWORKS`` -- the product ceiling, 29 (ruling
  OD-5). It is a ceiling, not a guarantee on every host.
* ``CapacityProbe`` -- the interface a start-up or provisioning probe
  implements. There is deliberately no implementation here: measuring
  capacity means creating networks, which is out of scope for B03.
* ``effective_limit`` / ``resolve_effective_limit`` -- the effective limit is
  ``min(29, probe result)``. A probe that fails or returns something that is
  not a non-negative integer is an error: the ceiling is never assumed.
* ``NetworkSlotLimiter`` -- a counting limiter. A slot is reserved before a
  network is created and released only after the network's removal is
  confirmed. If removal cannot be confirmed the caller keeps the slot held
  (the handle is retained, spec section 10). It is a single lock-protected
  counter (D11); critical sections are O(1) and do no I/O, and the log calls
  run outside the lock. The lock is therefore safe to take from async code;
  the log handlers attached to ``ocbrain.sandbox.network`` are not under this
  module's control and may block.
* ``Ipv6Sources`` / ``evaluate_ipv6`` / ``enforce_ipv6_guard`` -- IPv6 is
  treated as off only if ``/proc/sys/net/ipv6`` is absent or ``disable_ipv6``
  is 1 for ``all`` and ``default``; anything else is on or unknown and is
  refused. The kernel facts are read through injectable callables.

What is NOT here (out of scope for B03)
---------------------------------------
Network creation, firewall rules, running the canary (B12 keeps only its
command and its verdict here), wiring into ``create()``, the capacity probe
implementation, TC-13 and TC-15 (real-host tests), and any
claim that IPv6 isolation works (it is UNVERIFIED, spec section 9).

Design decisions the wiring batch must know
-------------------------------------------
* Leaf module: standard library only. ``DockerBackendError`` lives in
  ``docker_backend.py``, which B11 will import this module from; importing it
  here would make an import cycle the moment the guards are wired. The errors
  below therefore derive from ``RuntimeError`` (as ``DockerBackendError``
  does) under ``SandboxNetworkGuardError``, and ``create()`` is expected to
  surface them as ``DockerBackendError`` at the wiring boundary (spec section
  8 asks for a defined error in that family). This is recorded as an
  interpretation in reconciliation section 22.
* ``proc_ipv6_sources()`` does three small synchronous procfs reads. In an
  async path call the guard through ``asyncio.to_thread``. The same holds for
  a ``CapacityProbe``: ``probe()`` is synchronous, and an ``async def probe``
  returns a coroutine, which is refused as a probe error (and leaves an
  un-awaited coroutine behind); run a blocking probe through
  ``asyncio.to_thread`` and pass the integer.
* ``/proc/sys/net/ipv6`` being absent only counts as "IPv6 off" when
  ``/proc/sys/net`` itself is present. If procfs is not readable the absence
  proves nothing, and that case is UNKNOWN (refused). This narrows the
  specification's wording in the refusing direction only.
* The IPv6 rule is a conservative precheck of the network namespace this
  process runs in: ``proc_ipv6_sources()`` reads that namespace's
  ``/proc/sys/net/ipv6`` and no sandbox's. A pass says only that the
  controller's own namespace reports IPv6 off. It does not show that any
  sandbox network is isolated for IPv6, and ``enforce_ipv6_guard`` is not by
  itself enforcement of INV-8 (spec section 9: IPv6 isolation is UNVERIFIED).
  Which mechanism enforces INV-8, and over what scope, is not decided here.
  Two limits of that reading follow. It is a point-in-time fact: an absent
  ``/proc/sys/net/ipv6`` is what ``ipv6.disable=1`` produces, but on a kernel
  where IPv6 is a loadable module that is not loaded yet, whether the first
  IPv6 socket loads it is unverified here, so the reason text states what the
  kernel exposes, not that IPv6 cannot appear. And the controller may run in a
  container whose network namespace is not the one in which the Docker daemon
  creates bridges; a pass read there says nothing about the daemon's.
* The refusals are picklable and copyable (``__reduce__``): the worker pool,
  the webhook process and the task runner are separate processes, so a refusal
  must survive crossing one.
* ``reserve`` gives its slot back if its own log call raises. It cannot undo a
  signal or a task cancellation that lands after the slot is taken and before
  ``reserve`` returns: the caller never saw the slot, so it stays held and the
  limit is lower for good, which is the refusing direction. B03 does not close
  that window; it is for the wiring batch to decide how an interrupt there is
  handled. While a failing log call is being unwound, a concurrent ``reserve``
  can also be refused for the moment the slot is still counted.

B11 additions (the daemon is the arbiter; this module holds the pure parts)
---------------------------------------------------------------------------
* Slots are NAMED networks. A sandbox network is named ``slot_network_name(i)``
  for an ``i`` below the limit, so creating it is an atomic claim on the
  Docker daemon: a second claimant of the same name is refused by the daemon
  itself. The count, the reservation and the creation are therefore one daemon
  operation, shared by every process, container and remote ``DOCKER_HOST``
  that talks to the same daemon (spec section 10, decision record DR-6). The
  in-process ``NetworkSlotLimiter`` below stays as a local fast gate and as
  the record of which handle holds which slot; it is not the source of truth.
* ``reclaim_unowned`` closes the reservation window that B03 left open: a
  slot whose owner (a handle id) is neither a live handle nor an in-flight
  create is returned. Nothing can then keep a slot for good, whatever
  interrupted ``reserve`` before the caller saw it.
* ``validate_network_topology`` and ``read_bridge_ipv6_facts`` /
  ``bridge_ipv6_problem`` are the pure halves of topology validation (TC-08)
  and of the proposed IPv6 layer 3 (register Q34-3): they judge what
  ``docker network inspect`` and the host's procfs and sysfs say, and never
  touch the daemon themselves.
* ``OwnerLease`` is how a peer process is shown to be dead. Every
  ``DockerBackend`` instance holds an exclusive ``flock`` on a lease file
  for as long as it lives; the kernel drops the lock when the process dies,
  and a reaper that can take the lock has proof that the owner is gone. A
  missing lease file, or one the reaper cannot see because it lives on
  another host's filesystem, proves nothing and nothing is reaped. A process
  id is deliberately not used (reuse, separate pid namespaces).
* Residual limits stated here so they are not rediscovered: a ``fork`` child
  that inherits the lease descriptor keeps the owner alive after the parent
  dies (nothing of that owner is reaped while the child lives: the safe
  direction); the lease directory must be on a filesystem shared by every
  controller process that uses the same daemon (a controller on another host
  is never reaped by this mechanism); the reaper cannot prove a container
  that carries no owner label (made before B11) dead, so it leaves it.
"""
from __future__ import annotations

import fcntl
import ipaddress
import logging
import os
import re
import stat
import tempfile
import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Final, Protocol

logger = logging.getLogger("ocbrain.sandbox.network")

__all__ = [
    "LABEL_HANDLE",
    "LABEL_OWNER",
    "LABEL_PROBE",
    "LABEL_SANDBOX",
    "LABEL_SANDBOX_VALUE",
    "MAX_CONCURRENT_SANDBOX_NETWORKS",
    "PROBE_NAME_PREFIX",
    "SANDBOX_BRIDGE_PREFIX",
    "SLOT_NAME_PREFIX",
    "STATE_DIR_ENV",
    "CANARY_NAME_PREFIX",
    "SANDBOX_CANARY_IMAGE",
    "SANDBOX_PROXY_PORT",
    "canary_command",
    "canary_problem",
    "BridgeIpv6Facts",
    "CapacityProbe",
    "Ipv6Decision",
    "Ipv6Sources",
    "Ipv6State",
    "NetworkSlot",
    "NetworkSlotLimiter",
    "OwnerLease",
    "SandboxIPv6RefusedError",
    "SandboxNetworkCapacityError",
    "SandboxNetworkCapacityProbeError",
    "SandboxNetworkGuardError",
    "SandboxNetworkLeaseError",
    "SandboxNetworkTopologyError",
    "bridge_ipv6_problem",
    "bridge_name_for_handle",
    "default_state_dir",
    "effective_limit",
    "emit_network_event",
    "enforce_ipv6_guard",
    "evaluate_ipv6",
    "lease_dir_for_daemon",
    "list_lease_owner_ids",
    "network_labels",
    "proc_ipv6_sources",
    "read_bridge_ipv6_facts",
    "resolve_effective_limit",
    "slot_network_name",
    "try_take_dead_lease",
    "validate_network_topology",
]

#: The product ceiling for concurrent sandbox networks (ruling OD-5). Measured
#: once as the number of additional internal networks Docker accepted under its
#: default address pools (study F8); a property of the pool configuration, not a
#: Docker constant. Raising it needs a new ruling, so the limiter refuses to be
#: built above it.
MAX_CONCURRENT_SANDBOX_NETWORKS: Final[int] = 29

_SYSCTL_NET: Final[str] = "/proc/sys/net"
_IPV6_SCOPES: Final[tuple[str, str]] = ("all", "default")

#: The interface-name prefix of every sandbox bridge. It is the SAME value as
#: ``OCB_SANDBOX_BRIDGE_PREFIX`` in ``scripts/sandbox/provision_network_isolation.sh``
#: (the host rules match ``ocbsbx+``); a test compares the two (spec S4, B10's TC-05).
SANDBOX_BRIDGE_PREFIX: Final[str] = "ocbsbx"
_LINUX_IFNAME_MAX: Final[int] = 15  # IFNAMSIZ - 1

#: The one port every sandbox's proxy binds, on its own network's gateway (spec
#: section 4.1, ruling OD-4). The SAME value as ``OCB_SANDBOX_PROXY_PORT`` in the
#: provisioning script, whose ACCEPT rule names it; a test compares the two (S4).
SANDBOX_PROXY_PORT: Final[int] = 3128
#: The canary image (spec section 7.4, ruling OD-3; owner approved 2026-12-24):
#: the official busybox 1.37.0-musl image index, pinned by digest, as listed in
#: docker-library/repo-info. It is provisioned in advance and never pulled by
#: the controller. ``ci.yml`` pulls the same reference; a test compares the two.
SANDBOX_CANARY_IMAGE: Final[str] = (
    "busybox@sha256:ab3c17bffe320906cb217e1ef8d840a2c188a4a133b53216f6f10acb6360981d"
)
CANARY_NAME_PREFIX: Final[str] = "ocbrain-sbxcanary-"

# Run by ``sh -c`` in the canary with the gateway, the proxy port and the
# negative port as $1 to $3. ``nc -w`` bounds the connect; stdin is empty, so a
# connection that succeeds is closed again at once. The last line is the result.
_CANARY_SCRIPT: Final[str] = (
    'timeout 6 nc -w 2 "$1" "$2" </dev/null >/dev/null 2>&1; p=$?; '
    'timeout 6 nc -w 2 "$1" "$3" </dev/null >/dev/null 2>&1; n=$?; '
    'echo "ocbrain-canary positive=$p negative=$n"'
)
_CANARY_RESULT_PATTERN: Final[str] = r"ocbrain-canary positive=(\d{1,3}) negative=(\d{1,3})"


def canary_command(*, gateway: str, proxy_port: int, negative_port: int) -> tuple[str, ...]:
    """The argv run inside the canary container (the image's entrypoint is not used)."""
    return ("sh", "-c", _CANARY_SCRIPT, "canary", gateway, str(proxy_port), str(negative_port))


def canary_problem(*, exit_code: int, stdout: str, negative_accepted: bool) -> str | None:
    """None only if enforcement was observed: the canary ran, reached the proxy
    port, and did not reach the controller's own listener on the same address
    (neither by its own exit status nor as seen by the listener). Everything
    else is a reason to refuse (spec section 7.3, S6)."""
    lines = stdout.strip().splitlines()
    match = re.fullmatch(_CANARY_RESULT_PATTERN, lines[-1]) if lines else None
    if exit_code != 0 or match is None:
        return f"the canary did not report a result (exit {exit_code})"
    positive, negative = int(match.group(1)), int(match.group(2))
    if positive != 0:
        return (
            f"positive control failed (nc exit {positive}): the sandbox network cannot reach "
            "its own proxy port, so enforcement cannot be judged"
        )
    if negative == 0 or negative_accepted:
        return "not enforced: a host listener that is not the proxy was reachable from the sandbox network"
    if negative != 1:
        # nc exits 1 when it could not connect. Any other code (not found, or killed
        # by the outer timeout while still running) shows nothing about the rules.
        return f"the negative probe could not run to a failed connect (exit {negative})"
    return None
_BRIDGE_HEX_CHARS: Final[int] = 8

#: Label on every sandbox network (spec section 4.1: ``ocbrain.sandbox=1``),
#: and the labels that tie it to a handle and to the controller instance that
#: made it. The probe's temporary networks carry ``LABEL_PROBE`` and NOT
#: ``LABEL_SANDBOX``, so no other process counts them as sandbox networks.
LABEL_SANDBOX: Final[str] = "ocbrain.sandbox"
LABEL_SANDBOX_VALUE: Final[str] = "1"
LABEL_HANDLE: Final[str] = "ocbrain.sandbox.handle"
LABEL_OWNER: Final[str] = "ocbrain.sandbox.owner"
LABEL_PROBE: Final[str] = "ocbrain.sandbox.probe"

#: Slot networks are named ``ocbrain-sbxnet-NN`` (NN below the limit). The
#: retired shared network ``ocbrain-sandbox-net`` has a different name and is
#: never touched (DEC-4: the controller does not delete it without a ruling).
SLOT_NAME_PREFIX: Final[str] = "ocbrain-sbxnet-"
PROBE_NAME_PREFIX: Final[str] = "ocbrain-sbxprobe-"

#: Directory that holds the owner leases (default: a private directory under
#: the system temporary directory). It must be shared by every controller
#: process that uses the same Docker daemon.
STATE_DIR_ENV: Final[str] = "OCBRAIN_SANDBOX_STATE_DIR"
# Patterns are plain strings used with ``re.fullmatch`` / ``re.sub`` (the ``re``
# module caches them): this module compiles nothing, and a test pins that it
# runs no generated code.
_OWNER_ID_PATTERN: Final[str] = r"[0-9a-f]{32}"
_HANDLE_ID_PATTERN: Final[str] = r"[a-z]+-([0-9a-f]{12})"
_DAEMON_ID_UNSAFE_PATTERN: Final[str] = r"[^A-Za-z0-9_-]"


def _emit(level: int, event: str, **fields: object) -> None:
    """One structured log record per guard decision (INV-9): a readable
    message plus the same facts as a dict on the record for JSON formatters."""
    detail = " ".join(f"{key}={value!r}" for key, value in fields.items())
    logger.log(
        level,
        "%s %s",
        event,
        detail,
        extra={"sandbox_network_event": {"event": event, **fields}},
    )


def emit_network_event(level: int, event: str, **fields: object) -> None:
    """The backend's way to write the same structured record as the guards
    (INV-9): one logger, one record shape, no second mechanism."""
    _emit(level, event, **fields)


def _describe_error(error: BaseException) -> str:
    """``TypeName: message`` for a reason or a log field. An injected source or
    probe is outside this module's control, so the text of its exception is not
    trusted: an exception whose own ``__str__`` raises must not turn into a
    second, unrelated exception inside a guard."""
    try:
        return f"{type(error).__name__}: {error}"
    except Exception:  # noqa: BLE001 - fail closed: the text of a foreign exception is not trusted
        return f"{type(error).__name__}: <its message could not be rendered>"


# --------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------


class SandboxNetworkGuardError(RuntimeError):
    """Base of every refusal raised by this module. A ``RuntimeError`` like
    ``DockerBackendError``, but defined here so this module stays a leaf."""


class SandboxNetworkCapacityError(SandboxNetworkGuardError):
    """No slot is free: ``in_use`` of ``limit`` are held (INV-7). A refused
    reservation changes no state."""

    def __init__(self, *, limit: int, in_use: int, owner: str) -> None:
        super().__init__(
            f"sandbox network capacity exhausted: {in_use} of {limit} slots in use; "
            f"refusing a new networked sandbox for {owner!r}"
        )
        self.limit = limit
        self.in_use = in_use
        self.owner = owner

    def __reduce__(self) -> tuple[object, ...]:
        # ``args`` holds only the message, so the default reduction would call
        # ``__init__`` with the wrong arguments on copy or unpickle. Rebuild
        # from the real fields and carry ``__dict__`` (``add_note`` notes).
        return (_rebuild_capacity_error, (type(self), self.limit, self.in_use, self.owner), dict(vars(self)))


def _rebuild_capacity_error(
    cls: type[SandboxNetworkCapacityError], limit: int, in_use: int, owner: str
) -> SandboxNetworkCapacityError:
    """Module-level so it can be pickled by reference; used by ``__reduce__``."""
    return cls(limit=limit, in_use=in_use, owner=owner)


class SandboxNetworkCapacityProbeError(SandboxNetworkGuardError):
    """The capacity probe raised, or returned something that is not a
    non-negative integer. Fail closed: the ceiling is not assumed instead."""


class SandboxNetworkTopologyError(SandboxNetworkGuardError):
    """A created network does not have the topology of spec section 4.1
    (TC-08): the sandbox must not start on it. ``problems`` lists each
    deviation."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("sandbox network topology rejected: " + "; ".join(problems))
        self.problems = list(problems)

    def __reduce__(self) -> tuple[object, ...]:
        return (type(self), (self.problems,), dict(vars(self)))


class SandboxNetworkLeaseError(SandboxNetworkGuardError):
    """The owner lease could not be established or its directory is not safe
    to use. Networked sandboxes are refused without one: with no lease no peer
    can ever prove this controller dead, so its networks could never be
    reaped."""


# --------------------------------------------------------------------
# Capacity (spec section 8, INV-7)
# --------------------------------------------------------------------


class CapacityProbe(Protocol):
    """Interface of the start-up or provisioning capacity probe."""

    def probe(self) -> int:
        """Return how many concurrent sandbox networks this host's Docker
        daemon can actually hold (a non-negative integer), or raise."""
        ...


def effective_limit(probe_result: object) -> int:
    """The ruled effective limit, ``min(29, probe result)`` (OD-5).

    A host that can hold none yields 0 (every networked sandbox is refused).
    A result that is not a plain non-negative integer is a probe error."""
    if isinstance(probe_result, bool) or not isinstance(probe_result, int):
        raise SandboxNetworkCapacityProbeError(
            f"capacity probe returned {probe_result!r} ({type(probe_result).__name__}), "
            "not an integer; not assuming the ceiling"
        )
    if probe_result < 0:
        raise SandboxNetworkCapacityProbeError(
            f"capacity probe returned {probe_result}, which is negative; not assuming the ceiling"
        )
    return min(MAX_CONCURRENT_SANDBOX_NETWORKS, probe_result)


def resolve_effective_limit(probe: CapacityProbe) -> int:
    """Run ``probe`` once and return ``effective_limit`` of its result. Any
    failure of the probe is a ``SandboxNetworkCapacityProbeError`` (chained),
    never a silent fallback to the ceiling."""
    try:
        result = probe.probe()
    except Exception as exc:
        description = _describe_error(exc)
        _emit(logging.ERROR, "sandbox_network_capacity_probe_failed", error=description)
        raise SandboxNetworkCapacityProbeError(
            f"capacity probe failed ({description}); not assuming the ceiling"
        ) from exc
    limit = effective_limit(result)
    _emit(
        logging.INFO,
        "sandbox_network_capacity_resolved",
        probe_result=result,
        ceiling=MAX_CONCURRENT_SANDBOX_NETWORKS,
        effective_limit=limit,
    )
    return limit


@dataclass(frozen=True, eq=False)
class NetworkSlot:
    """A held capacity slot, returned by ``NetworkSlotLimiter.reserve``.

    Compared by identity on purpose: two reservations by the same owner are two
    slots. Create it only through ``reserve``. Do not copy or pickle a slot: a
    copy is a different object, so ``release(copy)`` returns False and the
    original stays held (a deep copy or a pickle fails outright, as the limiter
    holds a lock). Keep the one object ``reserve`` returned."""

    owner: str
    limiter: NetworkSlotLimiter = field(repr=False)


class NetworkSlotLimiter:
    """Counting limiter for concurrent sandbox networks (INV-7, D11).

    Usage contract for the wiring batch: ``reserve`` before the network is
    created; ``release`` only after the network's removal is confirmed; if
    removal cannot be confirmed, keep the slot held. ``release`` is idempotent
    per slot, so a double ``destroy()`` cannot return one slot twice and open
    the limit."""

    def __init__(self, limit: int) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError(f"limit must be an int, got {limit!r} ({type(limit).__name__})")
        if not 0 <= limit <= MAX_CONCURRENT_SANDBOX_NETWORKS:
            raise ValueError(
                f"limit must be between 0 and {MAX_CONCURRENT_SANDBOX_NETWORKS} "
                f"(the product ceiling; raising it needs a new ruling), got {limit}"
            )
        self._limit = limit
        self._lock = threading.Lock()
        self._held: set[NetworkSlot] = set()

    @classmethod
    def from_probe(cls, probe: CapacityProbe) -> NetworkSlotLimiter:
        """A limiter whose limit is ``min(29, probe result)``."""
        return cls(resolve_effective_limit(probe))

    @property
    def limit(self) -> int:
        return self._limit

    @property
    def in_use(self) -> int:
        with self._lock:
            return len(self._held)

    @property
    def available(self) -> int:
        with self._lock:
            return self._limit - len(self._held)

    def reserve(self, owner: str) -> NetworkSlot:
        """Take a slot or raise ``SandboxNetworkCapacityError``. A refusal
        changes no state. ``owner`` only labels the log records.

        If the log call that follows the reservation raises (a logging filter
        or hook can; ``logging`` itself only swallows failing handlers), the
        slot is given back before the exception propagates: the caller never
        received it and so could never release it."""
        with self._lock:
            in_use = len(self._held)
            slot: NetworkSlot | None = None
            if in_use < self._limit:
                slot = NetworkSlot(owner=owner, limiter=self)
                self._held.add(slot)
                in_use += 1
        if slot is None:
            _emit(
                logging.WARNING,
                "sandbox_network_capacity_refused",
                owner=owner,
                limit=self._limit,
                in_use=in_use,
            )
            raise SandboxNetworkCapacityError(limit=self._limit, in_use=in_use, owner=owner)
        try:
            _emit(
                logging.DEBUG,
                "sandbox_network_slot_reserved",
                owner=owner,
                limit=self._limit,
                in_use=in_use,
            )
        except BaseException:
            with self._lock:
                self._held.discard(slot)
            raise
        return slot

    def release(self, slot: NetworkSlot) -> bool:
        """Return ``slot``; True if this call released it, False if it was not
        held (already released). A slot of another limiter is a ``ValueError``
        and changes nothing. The slot is freed before the log call, so a log
        call that raises cannot keep it held."""
        if slot.limiter is not self:
            raise ValueError("slot belongs to a different limiter")
        with self._lock:
            released = slot in self._held
            if released:
                self._held.discard(slot)
            in_use = len(self._held)
        _emit(
            logging.DEBUG,
            "sandbox_network_slot_released" if released else "sandbox_network_slot_release_ignored",
            owner=slot.owner,
            limit=self._limit,
            in_use=in_use,
        )
        return released

    def held_owners(self) -> frozenset[str]:
        """The owners of the slots currently held (a snapshot)."""
        with self._lock:
            return frozenset(slot.owner for slot in self._held)

    def reclaim_unowned(self, live_owners: Collection[str]) -> int:
        """Return every held slot whose owner is not in ``live_owners``;
        the number returned.

        This closes B03's reservation window. The owner of a slot is the id
        of the create that reserved it. A slot whose owner is neither a live
        handle nor a create still in flight can only be one whose ``reserve``
        was interrupted before the caller saw it (or one the caller lost
        track of), so no one will ever release it: it is released here. The
        caller passes the full set of live owners, taken in the same
        synchronous step as this call, so an owner that is registered cannot
        be reclaimed from under its create."""
        live = frozenset(live_owners)
        reclaimed: list[NetworkSlot] = []
        with self._lock:
            for slot in tuple(self._held):
                if slot.owner not in live:
                    self._held.discard(slot)
                    reclaimed.append(slot)
            in_use = len(self._held)
        for slot in reclaimed:
            _emit(
                logging.WARNING,
                "sandbox_network_slot_reclaimed",
                owner=slot.owner,
                limit=self._limit,
                in_use=in_use,
            )
        return len(reclaimed)


# --------------------------------------------------------------------
# IPv6 (spec section 9, INV-8)
# --------------------------------------------------------------------


class Ipv6State(Enum):
    OFF = "off"
    ON = "on"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Ipv6Decision:
    """The result of reading the IPv6 facts. Only ``OFF`` is supported in v1;
    ``ON`` and ``UNKNOWN`` are both refused (fail closed)."""

    state: Ipv6State
    reason: str

    @property
    def supported(self) -> bool:
        return self.state is Ipv6State.OFF


class SandboxIPv6RefusedError(SandboxNetworkGuardError):
    """A networked sandbox is refused because IPv6 is on or unknown (INV-8)."""

    def __init__(self, decision: Ipv6Decision) -> None:
        super().__init__(
            f"networked sandbox refused: IPv6 is {decision.state.value} on this host "
            f"({decision.reason}); IPv6 isolation is unverified, so networked sandboxes "
            "are refused unless IPv6 is disabled for 'all' and 'default'"
        )
        self.decision = decision

    def __reduce__(self) -> tuple[object, ...]:
        # ``args`` holds only the message, not the ``Ipv6Decision`` the
        # constructor takes; rebuild from the decision and carry ``__dict__``.
        return (type(self), (self.decision,), dict(vars(self)))


@dataclass(frozen=True)
class Ipv6Sources:
    """Injectable view of the kernel facts the guard reads.

    ``sysctl_net_present``: the net sysctl directory (``/proc/sys/net``) is
    readable, which is what makes the absence of ``ipv6`` beneath it mean
    something. ``ipv6_dir_present``: ``/proc/sys/net/ipv6`` exists.
    ``read_disable_ipv6(scope)``: the text of ``conf/<scope>/disable_ipv6``
    for scope ``all`` or ``default``. Each may raise; an ``Exception`` is read
    as UNKNOWN, never as off. (A ``BaseException`` such as ``KeyboardInterrupt``
    propagates, and so does a failure while rendering a hostile exception or
    value, for instance a type whose name or ``repr`` raises: an exception
    always, never a pass.) The two presence checks must return a real ``bool``
    and the read a ``str``: a value of any other type is a source that broke
    its contract, and is UNKNOWN too, whether or not it is falsy."""

    sysctl_net_present: Callable[[], bool]
    ipv6_dir_present: Callable[[], bool]
    read_disable_ipv6: Callable[[str], str]


def proc_ipv6_sources(sysctl_net: str = _SYSCTL_NET) -> Ipv6Sources:
    """The real sources: synchronous reads of procfs (use ``asyncio.to_thread``
    from async code). Absence is ``FileNotFoundError`` only; every other
    failure propagates so the decision reads it as UNKNOWN."""
    ipv6_dir = os.path.join(sysctl_net, "ipv6")

    def _exists(path: str) -> bool:
        try:
            os.stat(path)
        except FileNotFoundError:
            return False
        return True

    def _read(scope: str) -> str:
        with open(os.path.join(ipv6_dir, "conf", scope, "disable_ipv6"), encoding="ascii") as fh:
            return fh.read()

    return Ipv6Sources(
        sysctl_net_present=lambda: _exists(sysctl_net),
        ipv6_dir_present=lambda: _exists(ipv6_dir),
        read_disable_ipv6=_read,
    )


def evaluate_ipv6(sources: Ipv6Sources) -> Ipv6Decision:
    """Classify IPv6 as OFF, ON or UNKNOWN from ``sources`` (spec section 9).

    OFF only when the ipv6 sysctl directory is absent (with the net sysctl
    directory present) or ``disable_ipv6`` is 1 for both ``all`` and
    ``default``. A 0 for either scope is ON. Anything else, including an
    unreadable or unrecognised value (a value that is not text is
    unrecognised), is UNKNOWN. ON takes precedence over UNKNOWN when both
    occur."""
    try:
        # Both answers are compared with ``is``, not truthiness. A real ``False``
        # from the first check means the net sysctl directory is unreadable
        # (UNKNOWN); a real ``False`` from the second means the ipv6 directory is
        # absent (OFF). Any other value, including one that merely happens to be
        # falsy (None, 0, "", []), is a source that broke its ``bool`` contract:
        # UNKNOWN, never OFF.
        net_present: object = sources.sysctl_net_present()
        if net_present is False:
            return Ipv6Decision(
                Ipv6State.UNKNOWN,
                "the net sysctl directory is not readable, so the absence of its ipv6 "
                "subdirectory proves nothing",
            )
        if net_present is not True:
            return Ipv6Decision(
                Ipv6State.UNKNOWN,
                f"the net sysctl check returned a {type(net_present).__name__}, not a bool",
            )
        ipv6_dir_present: object = sources.ipv6_dir_present()
        if ipv6_dir_present is False:
            return Ipv6Decision(Ipv6State.OFF, "the kernel exposes no ipv6 sysctl directory")
        if ipv6_dir_present is not True:
            return Ipv6Decision(
                Ipv6State.UNKNOWN,
                f"the ipv6 sysctl directory check returned a {type(ipv6_dir_present).__name__}, not a bool",
            )
    except Exception as exc:  # noqa: BLE001 - fail closed: an Exception from an injected source is UNKNOWN
        return Ipv6Decision(
            Ipv6State.UNKNOWN,
            f"could not check for the ipv6 sysctl directory ({_describe_error(exc)})",
        )

    enabled: list[str] = []
    unknown: list[str] = []
    for scope in _IPV6_SCOPES:
        try:
            raw: object = sources.read_disable_ipv6(scope)
        except Exception as exc:  # noqa: BLE001 - fail closed: an Exception from an injected source is UNKNOWN
            unknown.append(f"{scope}: unreadable ({_describe_error(exc)})")
            continue
        if not isinstance(raw, str):
            # A source that breaks its ``str`` contract is not a "1": UNKNOWN,
            # never OFF and never an exception outside this module's hierarchy.
            # The type name is used, not ``repr``, so an arbitrary object's own
            # ``__repr__`` cannot raise inside the guard.
            unknown.append(f"{scope}: unrecognised value of type {type(raw).__name__}")
            continue
        value = raw.strip()
        if value == "1":
            continue
        if value == "0":
            enabled.append(scope)
        else:
            unknown.append(f"{scope}: unrecognised value {raw!r}")
    if enabled:
        return Ipv6Decision(
            Ipv6State.ON, "disable_ipv6 is 0 for " + " and ".join(f"'{s}'" for s in enabled)
        )
    if unknown:
        return Ipv6Decision(Ipv6State.UNKNOWN, "; ".join(unknown))
    return Ipv6Decision(Ipv6State.OFF, "disable_ipv6 is 1 for 'all' and 'default'")


def enforce_ipv6_guard(sources: Ipv6Sources) -> Ipv6Decision:
    """Return the decision if IPv6 is off, else raise
    ``SandboxIPv6RefusedError`` (refuse by default). Meant to run before any
    resource of a networked sandbox exists (spec section 10, step 2)."""
    decision = evaluate_ipv6(sources)
    if not decision.supported:
        _emit(
            logging.WARNING,
            "sandbox_network_ipv6_refused",
            state=decision.state.value,
            reason=decision.reason,
        )
        raise SandboxIPv6RefusedError(decision)
    _emit(logging.DEBUG, "sandbox_network_ipv6_ok", state=decision.state.value, reason=decision.reason)
    return decision


# --------------------------------------------------------------------
# Names, labels and topology (spec section 4.1, TC-08)
# --------------------------------------------------------------------


def slot_network_name(index: int) -> str:
    """The Docker network name of slot ``index`` (``0`` to ``29 - 1``).
    Creating a network under this name is the atomic claim on the slot."""
    if isinstance(index, bool) or not isinstance(index, int):
        raise TypeError(f"slot index must be an int, got {index!r}")
    if not 0 <= index < MAX_CONCURRENT_SANDBOX_NETWORKS:
        raise ValueError(
            f"slot index must be between 0 and {MAX_CONCURRENT_SANDBOX_NETWORKS - 1}, got {index}"
        )
    return f"{SLOT_NAME_PREFIX}{index:02d}"


def bridge_name_for_handle(handle_id: str) -> str:
    """``ocbsbx`` plus the first 8 hex characters of the handle id (spec
    section 4.1): 14 characters, inside the 15-character interface-name
    limit. A handle id that does not carry a 12-digit hex part is refused."""
    match = re.fullmatch(_HANDLE_ID_PATTERN, handle_id)
    if match is None:
        raise ValueError(f"handle id {handle_id!r} is not of the form '<name>-<12 hex digits>'")
    name = SANDBOX_BRIDGE_PREFIX + match.group(1)[:_BRIDGE_HEX_CHARS]
    if len(name) > _LINUX_IFNAME_MAX:  # pragma: no cover - constants above make this impossible
        raise ValueError(f"bridge name {name!r} exceeds {_LINUX_IFNAME_MAX} characters")
    return name


def network_labels(*, handle_id: str, owner_id: str) -> dict[str, str]:
    """The labels of a sandbox network (spec section 4.1 plus the owner
    label of decision record DR-6)."""
    return {
        LABEL_SANDBOX: LABEL_SANDBOX_VALUE,
        LABEL_HANDLE: handle_id,
        LABEL_OWNER: owner_id,
    }


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def validate_network_topology(
    inspected: object,
    *,
    network_name: str,
    bridge_name: str,
    labels: Mapping[str, str],
) -> str:
    """Judge one element of ``docker network inspect`` against spec section
    4.1 and return the network's IPv4 gateway address, or raise
    ``SandboxNetworkTopologyError`` naming every deviation (TC-08, F21).

    Required: bridge driver; ``Internal`` true; ``EnableIPv6`` false (a key
    that is missing or of another type is a failure, never a pass); ICC off;
    the explicit bridge name; the labels; an IPAM configuration made only of
    IPv4 subnets, with a gateway inside one of them; and no container
    attached yet. This is a judgement of what the daemon reports, so it is
    evidence about the daemon's configuration, not about packet behavior."""
    if not isinstance(inspected, dict):
        raise SandboxNetworkTopologyError(["the inspect output is not a JSON object"])
    problems: list[str] = []

    if inspected.get("Name") != network_name:
        problems.append(f"name is {inspected.get('Name')!r}, expected {network_name!r}")
    if inspected.get("Driver") != "bridge":
        problems.append(f"driver is {inspected.get('Driver')!r}, expected 'bridge'")
    if inspected.get("Internal") is not True:
        problems.append(f"Internal is {inspected.get('Internal')!r}, expected true")
    if inspected.get("EnableIPv6") is not False:
        problems.append(f"EnableIPv6 is {inspected.get('EnableIPv6')!r}, expected false")

    options = inspected.get("Options")
    if not isinstance(options, dict):
        problems.append("Options is missing")
        options = {}
    if options.get("com.docker.network.bridge.enable_icc") != "false":
        problems.append(
            f"enable_icc is {options.get('com.docker.network.bridge.enable_icc')!r}, expected 'false'"
        )
    if options.get("com.docker.network.bridge.name") != bridge_name:
        problems.append(
            f"bridge name is {options.get('com.docker.network.bridge.name')!r}, expected {bridge_name!r}"
        )

    found_labels = inspected.get("Labels")
    if not isinstance(found_labels, dict):
        problems.append("Labels is missing")
        found_labels = {}
    for key, value in labels.items():
        if found_labels.get(key) != value:
            problems.append(f"label {key} is {found_labels.get(key)!r}, expected {value!r}")

    containers = inspected.get("Containers")
    if containers:
        problems.append("the new network already has containers attached")

    gateway = _ipv4_gateway(inspected.get("IPAM"), problems)
    if problems:
        raise SandboxNetworkTopologyError(problems)
    assert gateway is not None  # no problems recorded means the gateway was found
    return gateway


def _ipv4_gateway(ipam: object, problems: list[str]) -> str | None:
    if not isinstance(ipam, dict):
        problems.append("IPAM is missing")
        return None
    config = ipam.get("Config")
    if not isinstance(config, list) or not config:
        problems.append("IPAM has no configuration")
        return None
    gateway: str | None = None
    for entry in config:
        subnet_text = _text(entry.get("Subnet")) if isinstance(entry, dict) else None
        if subnet_text is None:
            problems.append("an IPAM entry has no subnet")
            continue
        try:
            subnet = ipaddress.ip_network(subnet_text, strict=False)
        except ValueError:
            problems.append(f"an IPAM subnet {subnet_text!r} is not an address range")
            continue
        if subnet.version != 4:
            problems.append(f"IPAM carries a non-IPv4 subnet {subnet_text!r}")
            continue
        gateway_text = _text(entry.get("Gateway"))
        if gateway_text is None:
            continue
        try:
            candidate = ipaddress.ip_address(gateway_text)
        except ValueError:
            problems.append(f"an IPAM gateway {gateway_text!r} is not an address")
            continue
        if candidate not in subnet:
            problems.append(f"gateway {gateway_text} is outside its subnet {subnet_text}")
        elif gateway is None:
            gateway = gateway_text
    if gateway is None and not problems:
        problems.append("IPAM has no IPv4 gateway")
    return gateway


# --------------------------------------------------------------------
# The bridge's own IPv6 state (register Q34-3, layer 3)
# --------------------------------------------------------------------


@dataclass(frozen=True)
class BridgeIpv6Facts:
    """What the controller's own namespace says about one sandbox bridge.

    ``visible``: the interface exists in this process's network namespace
    (it must: the proxy binds the bridge's gateway address from here).
    ``procfs_readable``: ``/proc/sys/net`` can be read at all.
    ``ipv6_stack``: ``/proc/sys/net/ipv6`` exists. ``disable_ipv6``: the text
    of ``conf/<bridge>/disable_ipv6``, or ``None`` when there is no IPv6
    stack to read it from. ``error``: a read failure, which is a refusal."""

    visible: bool
    procfs_readable: bool
    ipv6_stack: bool
    disable_ipv6: str | None
    error: str | None = None


def read_bridge_ipv6_facts(
    bridge_name: str,
    *,
    sys_class_net: str = "/sys/class/net",
    sysctl_net: str = _SYSCTL_NET,
) -> BridgeIpv6Facts:
    """Synchronous reads of sysfs and procfs (use ``asyncio.to_thread`` from
    async code). The two roots are parameters so tests can use a fake tree."""
    visible = os.path.lexists(os.path.join(sys_class_net, bridge_name))
    procfs_readable = os.path.isdir(sysctl_net)
    ipv6_dir = os.path.join(sysctl_net, "ipv6")
    ipv6_stack = procfs_readable and os.path.isdir(ipv6_dir)
    disable: str | None = None
    error: str | None = None
    if visible and ipv6_stack:
        try:
            with open(os.path.join(ipv6_dir, "conf", bridge_name, "disable_ipv6"), encoding="ascii") as fh:
                disable = fh.read().strip()
        except OSError as exc:
            error = _describe_error(exc)
    return BridgeIpv6Facts(visible, procfs_readable, ipv6_stack, disable, error)


def bridge_ipv6_problem(facts: BridgeIpv6Facts) -> str | None:
    """The reason to refuse a sandbox bridge on IPv6 grounds, or ``None``.

    Refused: a bridge this process cannot see (the controller is not in the
    namespace the daemon builds bridges in, so neither the proxy nor any rule
    can work); an unreadable procfs; a bridge whose own ``disable_ipv6`` is
    not exactly ``1`` where the kernel has an IPv6 stack. Where there is no
    IPv6 stack there is nothing to read and nothing to refuse. This is one
    layer, not proof: it says what the host stack does with this bridge, not
    that no IPv6 frame can reach a host service (register Q34-3)."""
    if not facts.visible:
        return "the bridge is not visible in the controller's network namespace"
    if not facts.procfs_readable:
        return "the net sysctl directory is not readable, so the bridge's IPv6 state is unknown"
    if not facts.ipv6_stack:
        return None
    if facts.error is not None:
        return f"the bridge's disable_ipv6 could not be read ({facts.error})"
    if facts.disable_ipv6 != "1":
        return f"the bridge's own disable_ipv6 is {facts.disable_ipv6!r}, expected '1'"
    return None


# --------------------------------------------------------------------
# Owner lease (decision record DR-6, register Q34-4)
# --------------------------------------------------------------------


def default_state_dir() -> str:
    """Where the owner leases live, in this order: ``$OCBRAIN_SANDBOX_STATE_DIR``;
    ``$XDG_STATE_HOME/ocbrain/sandbox``; ``~/.local/state/ocbrain/sandbox``; and
    only if the user has no usable home directory, a per-user directory under
    the system temporary directory.

    The temporary directory is the last resort, not the default, because of
    what a lease is for. Docker keeps its networks across a host reboot, while
    a temporary directory is typically emptied by it: the leases of every
    controller that was running would be gone, the networks they owned would
    have no owner on record, and the reaper never removes a network whose
    owner it cannot show dead. Each such network would hold a capacity slot
    for good. A lease file that survives the reboot, its lock long since
    released by the kernel, is exactly the proof of death the reaper needs
    (found by running the tests in a VM that had been killed mid-run, section
    25.5 of the reconciliation document)."""
    configured = os.environ.get(STATE_DIR_ENV)
    if configured:
        return configured
    xdg = os.environ.get("XDG_STATE_HOME")
    if xdg and os.path.isabs(xdg):
        return os.path.join(xdg, "ocbrain", "sandbox")
    home = os.path.expanduser("~")
    if os.path.isabs(home) and os.path.isdir(home):
        return os.path.join(home, ".local", "state", "ocbrain", "sandbox")
    euid = getattr(os, "geteuid", lambda: 0)()
    return os.path.join(tempfile.gettempdir(), f"ocbrain-sandbox-state-{euid}")


def _ensure_private_dir(path: str) -> None:
    """Create ``path`` (mode 0700) if needed and refuse it unless it is a real
    directory, owned by this user, that nobody else can write to. A symlink
    or a world-writable directory would let another local user plant or hold
    a lease."""
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
        info = os.lstat(path)
    except OSError as exc:
        raise SandboxNetworkLeaseError(f"lease directory {path!r} is not usable ({_describe_error(exc)})") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise SandboxNetworkLeaseError(f"lease directory {path!r} is not a plain directory")
    euid = getattr(os, "geteuid", lambda: info.st_uid)()
    if info.st_uid != euid:
        raise SandboxNetworkLeaseError(f"lease directory {path!r} is owned by uid {info.st_uid}, not by this user")
    if info.st_mode & 0o022:
        raise SandboxNetworkLeaseError(f"lease directory {path!r} is writable by others (mode {info.st_mode & 0o777:o})")


def lease_dir_for_daemon(state_dir: str, daemon_id: str) -> str:
    """The directory of one Docker daemon's leases, created if needed. The
    lease namespace is keyed on the daemon's own id, so two daemons on one
    host never share leases."""
    safe = re.sub(_DAEMON_ID_UNSAFE_PATTERN, "_", daemon_id)[:64]
    if not safe.strip("_"):
        raise SandboxNetworkLeaseError(f"the Docker daemon id {daemon_id!r} cannot name a lease directory")
    _ensure_private_dir(state_dir)
    path = os.path.join(state_dir, safe)
    _ensure_private_dir(path)
    return path


class OwnerLease:
    """An exclusive ``flock`` on this owner's lease file, held until
    ``release`` or the end of the process. Never copy or share the file
    descriptor with a child process: while any holder lives, the owner counts
    as alive."""

    def __init__(self, path: str, fd: int, owner_id: str) -> None:
        self.path = path
        self.owner_id = owner_id
        self._fd: int | None = fd
        self._lock = threading.Lock()

    @classmethod
    def acquire(cls, *, lease_dir: str, owner_id: str) -> OwnerLease:
        """Take the lock first, then publish the file already locked.

        The lease is created under a private temporary name, locked, and only
        then given its real name with ``link`` (which, like ``O_EXCL``, refuses
        a lease that already exists). A peer's reaper lists real names only, so
        it can never find a lease file that nobody holds yet: the window in
        which a freshly created, still unlocked file looked like a dead owner's
        (and could be removed under the owner, leaving it locking a file that
        no longer has a name) does not exist."""
        if re.fullmatch(_OWNER_ID_PATTERN, owner_id) is None:
            raise SandboxNetworkLeaseError(f"owner id {owner_id!r} is not 32 lowercase hex digits")
        path = os.path.join(lease_dir, owner_id + ".lease")
        staging = os.path.join(lease_dir, f"{owner_id}.lease.{os.getpid()}.tmp")
        try:
            fd = os.open(staging, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        except OSError as exc:
            raise SandboxNetworkLeaseError(f"cannot create the lease {path!r} ({_describe_error(exc)})") from exc
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                # Informational only: liveness is the lock, never this text.
                os.write(fd, f"{owner_id} pid={os.getpid()}\n".encode("ascii"))
                os.link(staging, path)
            except FileExistsError as exc:
                os.close(fd)
                raise SandboxNetworkLeaseError(f"the lease {path!r} already exists") from exc
            except OSError as exc:
                os.close(fd)
                raise SandboxNetworkLeaseError(f"cannot lock and publish the lease {path!r} ({_describe_error(exc)})") from exc
        finally:
            _unlink_quietly(staging)
        return cls(path, fd, owner_id)

    @property
    def held(self) -> bool:
        with self._lock:
            return self._fd is not None

    def release(self) -> None:
        """Drop the lock and remove the file (idempotent). From this moment a
        peer's reaper sees this owner as dead."""
        with self._lock:
            fd, self._fd = self._fd, None
        if fd is None:
            return
        _unlink_quietly(self.path)
        try:
            os.close(fd)
        except OSError:  # pragma: no cover - nothing left to do for a descriptor that will not close
            pass

    def __del__(self) -> None:
        try:
            fd = self._fd
            if fd is not None:
                self._fd = None
                os.close(fd)
        except Exception:  # noqa: BLE001 - never raise from a finaliser
            pass


def _unlink_quietly(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def list_lease_owner_ids(lease_dir: str) -> list[str]:
    """The owner ids that have a lease file in ``lease_dir`` (sorted). Names
    that are not ``<32 hex>.lease`` are ignored, so a lease still being
    published under its temporary name is never listed. A directory that
    cannot be listed is a ``SandboxNetworkLeaseError``, not an empty answer."""
    try:
        names = os.listdir(lease_dir)
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise SandboxNetworkLeaseError(f"cannot list the lease directory {lease_dir!r} ({_describe_error(exc)})") from exc
    owners = [n[: -len(".lease")] for n in names if n.endswith(".lease")]
    return sorted(o for o in owners if re.fullmatch(_OWNER_ID_PATTERN, o) is not None)


def try_take_dead_lease(lease_dir: str, owner_id: str) -> int | None:
    """Try to take the lock of ``owner_id``'s lease. A file descriptor means
    the lock was free, so the owner is dead (the kernel releases a lock when
    its holder dies): the caller reaps, then ``os.close``s the descriptor and
    removes the file. ``None`` means the owner is alive, or the file is gone,
    or anything else that does not prove it dead."""
    if re.fullmatch(_OWNER_ID_PATTERN, owner_id) is None:
        return None
    path = os.path.join(lease_dir, owner_id + ".lease")
    try:
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd
