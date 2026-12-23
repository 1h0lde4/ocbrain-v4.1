"""
core/workflow/runtime.py — WorkflowRuntime (K2.2)

Coordinates a DAG of ExecutionRuntime invocations.

Architecture:
    KERNEL_ARCHITECTURE_v1.0.md §8 — Workflow Model.
    KERNEL_ARCHITECTURE_v1.0.md §7.1 — ExecutionRuntime (delegated to).

Design:
    - Interprets WorkflowDefinition at execution time.
    - Invokes workers through ExecutionRuntime (never directly).
    - Tracks per-node status in WorkflowInstance.
    - Handles retries per RetryPolicy.
    - Emits workflow lifecycle events.
    - Returns WorkflowResult — NEVER raises.
"""

import asyncio
import contextvars
import logging
import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.events.event_stream import EventStream, get_event_stream
from core.runtime.execution_context import ExecutionContext
from core.runtime.execution_runtime import ExecutionRuntime
from core.events.fencing import FencedOutError, Fence, FencingUnsupportedError
from core.runtime.cancellation import CancellationToken
from core.runtime.execution_budget import ExecutionBudget
from core.runtime.execution_graph import ExecutionStatus
from core.runtime.execution_graph import execution_registry
from core.runtime.progress import ProgressMonitor
from core.runtime.watchdog import GraphExecutionWatchdog, WatchdogState, WatchdogStopOutcome
from core.runtime.working_memory import WorkingMemory
from core.governance.governance_kernel import BudgetGovernor, GovernanceVerdict
from core.workers.base import GOVERNANCE_VERDICT_KEY, GOVERNOR_KEY, WorkerResult
from core.cognitive.planner import Constraint, ConstraintKind
from core.workflow.definition import (
    NodeStatus,
    RetryPolicy,
    WorkflowDefinition,
    WorkflowNode,
)
from core.workflow.instance_guard import (
    ClaimError,
    ClaimHandle,
    ClaimScope,
    ClaimUnavailableError,
    InstanceBusyError,
    InstanceGuard,
    InvalidInstanceIdError,
)

logger = logging.getLogger("ocbrain.workflow.runtime")

# The claim held by the run currently executing in this context (DEBT-028 /
# ADR-KERNEL-10). _save_checkpoint consults it to FENCE a stale holder: a run
# whose exclusivity is gone must not commit a checkpoint, whether or not its
# code has stopped yet.
_CURRENT_CLAIM: "contextvars.ContextVar[Optional[ClaimHandle]]" = contextvars.ContextVar(
    "workflow_instance_claim", default=None,
)

# How long a run that lost its claim gets to actually end, after the enforced
# stop, before the runtime reports it as NOT confirmed stopped.
DEFAULT_CLAIM_STOP_GRACE_S = 5.0


class _LostClaimControl:
    """Per-run state shared by the guard's on_lost callback and the run supervisor.

    Explicit, not hidden: one is created per host-scope run, passed to
    InstanceGuard.claim(on_lost=...) and to the supervisor, and dies with the run.
    """

    def __init__(self, token: "CancellationToken") -> None:
        self.token = token
        self.lost = asyncio.Event()

    def on_lost(self, reason: str) -> None:
        # Synchronous on purpose: it runs inside ClaimHandle.mark_lost(), so the token
        # is cancelled BEFORE the run can reach its next node boundary or retry. The task
        # itself is cancelled by the supervisor, which wakes on `lost` the next time the
        # run yields: the same moment a cancel from here would land.
        self.lost.set()
        self.token.cancel("instance claim lost")   # 1. runtime-owned node-boundary stop


# ── Workflow Instance ─────────────────────────────────────────────────────────

@dataclass
class WorkflowNodeState:
    """Runtime state for a single workflow node.

    attempt_id (Kernel Blocker B... resolution scope note: this is
    Blocker A's I3/I6, not Blocker B): a stable, opaque identifier for the
    current execution attempt, distinct from `attempts` (a bare retry
    count). Per I3's contract ("opaque, persistent, location-independent
    identifier with stable equality semantics"), a counter alone cannot
    serve this role -- "attempt #2" before a process restart and "attempt
    #2" after one are not distinguishable by count alone. Regenerated
    fresh on each retry, alongside (not replacing) `attempts`, which
    keeps its existing meaning and existing call sites unchanged.
    """
    node_id: str = ""
    status: NodeStatus = NodeStatus.PENDING
    result: Optional[WorkerResult] = None
    attempts: int = 0
    attempt_id: str = ""
    started_at: float = 0.0
    completed_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Checkpoint-safe serialization (DEBT-003, ADR-KERNEL-03).

        NodeStatus is a plain Enum (not str-subclassed, unlike
        watchdog_decision.WatchdogVerdict/CancelReason) -- .value is
        extracted explicitly rather than relying on json.dumps's
        default=str fallback, which would instead produce the unparseable
        "NodeStatus.PENDING" rather than "pending".
        """
        return {
            "node_id": self.node_id,
            "status": self.status.value,
            "result": _worker_result_to_dict(self.result),
            "attempts": self.attempts,
            "attempt_id": self.attempt_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WorkflowNodeState":
        return cls(
            node_id=data.get("node_id", ""),
            status=NodeStatus(data.get("status", NodeStatus.PENDING.value)),
            result=_worker_result_from_dict(data.get("result")),
            attempts=data.get("attempts", 0),
            attempt_id=data.get("attempt_id", ""),
            started_at=data.get("started_at", 0.0),
            completed_at=data.get("completed_at", 0.0),
        )


def _worker_result_to_dict(result: Optional[WorkerResult]) -> Optional[Dict[str, Any]]:
    if result is None:
        return None
    return {
        "success": result.success,
        "output": result.output,
        "error": result.error,
        "artifacts": result.artifacts,
        "events_emitted": result.events_emitted,
        "duration_ms": result.duration_ms,
        "metadata": result.metadata,
        # execution_detail (K4.4's structured ExecutionOutcome) is
        # deliberately NOT restored on resume -- see ADR-KERNEL-03 "What
        # was explicitly not done". A resumed node's cached result reports
        # success/output/error/artifacts/metadata faithfully; the original
        # attempt's detailed failure classification (FailureType, provider,
        # watchdog_verdict, etc.) is not reconstructed. Round-tripping it
        # would mean either serializing the whole nested ExecutionOutcome
        # (a second, parallel checkpoint schema to keep in sync with that
        # module) or reconstructing it partially and risking a
        # not-quite-right object being mistaken for the original --
        # returning None here is the honest choice, not a silent gap.
    }


def _worker_result_from_dict(data: Optional[Dict[str, Any]]) -> Optional[WorkerResult]:
    if data is None:
        return None
    return WorkerResult(
        success=data.get("success", False),
        output=data.get("output"),
        error=data.get("error", ""),
        artifacts=data.get("artifacts") or {},
        events_emitted=data.get("events_emitted", 0),
        duration_ms=data.get("duration_ms", 0.0),
        metadata=data.get("metadata") or {},
    )


def _is_budget_rejection(result: WorkerResult) -> bool:
    """True only when BudgetGovernor itself refused this attempt before it ran (DEBT-007).

    Decided from the structured verdict and governor name the worker records in
    ``WorkerResult.metadata``; never from the wording of ``result.error``, so a
    worker whose own failure message merely resembles a rejection is still an
    ordinary failure. A refusal by any other governor is not matched either.
    """
    meta = result.metadata
    return (
        isinstance(meta, dict)
        and meta.get(GOVERNANCE_VERDICT_KEY) == GovernanceVerdict.REJECT.value
        and meta.get(GOVERNOR_KEY) == BudgetGovernor.name
    )


def _whole_non_negative(value: Any) -> int:
    """``value`` as a whole, non-negative number of steps; 0 if it is not a usable count.

    Per type on purpose: ``math.isfinite()`` raises ``OverflowError`` for an int
    beyond float range, which would crash the workflow instead of ignoring or
    rejecting the value. ints (any size) and finite floats are kept when
    positive (floats truncated); bool, NaN, infinities, negatives, strings,
    None and every other type give 0.
    """
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if value > 0 else 0
    if isinstance(value, float) and math.isfinite(value) and value > 0:
        return int(value)
    return 0


def _governance_budget(
    node_states: Dict[str, "WorkflowNodeState"], caller_budget: Any,
) -> Dict[str, Any]:
    """The ``budget`` dict handed to governance for one node attempt (DEBT-007).

    ``BudgetGovernor`` is stateless by design (BUG-03 FIX): it can only judge
    the counts it is given, so something must measure them. ``steps`` here is
    the number of node attempts this execution has started so far: the sum of
    ``attempts`` across ``node_states``, retries included and the attempt about
    to run included. An attempt that is cancelled or fenced before it reaches
    the worker still counts, which errs on the fail-closed side. It is measured
    by the runtime, not attested by the caller.

    ``attempts`` is checkpointed only at node boundaries, so ``resume()``
    carries the attempts of nodes that were COMPLETED or FAILED at the last
    checkpoint; retries of a node that was still in flight at a crash are not
    carried. Each ``attempts`` value is clamped to a whole, non-negative number
    so a corrupt checkpoint cannot lower the count.

    A caller-supplied ``metadata["budget"]["steps"]`` is honoured only as a
    non-negative base already consumed outside this execution (it is added to
    the measured count, never substituted for it), so no caller value can lower
    the count. Anything that is not a usable count is ignored. Other keys
    (``tokens``, ``cost``) pass through unchanged: no measured source exists
    for them yet (providers return a bare ``str``).
    """
    budget: Dict[str, Any] = dict(caller_budget) if isinstance(caller_budget, dict) else {}
    budget["steps"] = _whole_non_negative(budget.get("steps")) + sum(
        _whole_non_negative(state.attempts) for state in node_states.values()
    )
    return budget


# DEBT-020 (Kernel freeze blocker, fixed 2026-09-06): which measures this
# can mechanically check the final output against. Deliberately small --
# only word_count is populated by extraction today (core/cognitive/
# planner.py's _extract_word_count_constraints); item_count and
# file_coverage are not implemented, so a Constraint naming either of
# those is silently treated as not-yet-measurable (see
# _check_constraints), not as a violation. Adding a new measure means
# adding both an extractor and an entry here -- the two are meant to stay
# in lockstep, not diverge.
def _measure_output(output: Any, measure: str) -> Optional[float]:
    """Returns None when `measure` isn't supported or `output` isn't a
    shape that measure applies to -- never raises, since an unmeasurable
    constraint must be skipped, not treated as violated (you cannot fail
    a check you were never able to perform)."""
    if measure == "word_count" and isinstance(output, str):
        return float(len(output.split()))
    return None


def _check_constraints(constraints: List[Constraint], output: Any) -> List[str]:
    """Pure function, no I/O -- directly unit testable without an event
    loop, matching this codebase's established pattern for this kind of
    decision logic (see core/runtime/watchdog_decision.py's decide()).

    Only HARD constraints can produce a violation; SOFT constraints are
    advisory (same HARD/SOFT distinction core/cognitive/planner.py's
    _detect_contradictions already applies). Only constraints that are
    both is_measurable() and have a measure this module knows how to
    compute participate -- everything else (free-text-only constraints,
    or a measurable constraint naming an as-yet-unimplemented measure) is
    silently skipped, not flagged, per _measure_output's own contract.

    Returns a human-readable description per violated constraint, empty
    if none (including if `constraints` is empty, output isn't measurable
    for any of them, or every measurable constraint is satisfied).
    """
    violations: List[str] = []
    for constraint in constraints:
        if constraint.kind != ConstraintKind.HARD or not constraint.is_measurable():
            continue
        actual = _measure_output(output, constraint.measure)
        if actual is None:
            continue
        if not constraint.is_satisfied_by(actual):
            violations.append(
                f"{constraint.measure} was {actual:g}, required "
                f"{constraint.comparator} {constraint.target:g}"
            )
    return violations


@dataclass
class WorkflowResult:
    """Aggregated result of a workflow execution.

    Attributes:
        success: True if all executed nodes succeeded AND (DEBT-020,
            fixed 2026-09-06) the final output satisfies every measurable
            hard constraint on the originating WorkflowDefinition, if any.
            Before this fix, success meant only "the last node didn't
            error" -- a node that ran to completion but under-delivered
            against an explicit request (e.g. "write 500 words", produced
            340) was indistinguishable from a fully correct one. This is
            the Kernel's completion/success boundary; a false positive
            here is what DEBT-020 is.
        workflow_id: ID of the workflow definition.
        instance_id: Unique ID for this execution.
        node_results: Per-node results keyed by node_id.
        output: The primary output (from the last executed node).
        error: Error message if workflow failed.
        constraint_violations: Human-readable description of each
            measurable hard constraint the final output failed, empty
            unless success is False specifically because of DEBT-020's
            check (as opposed to a genuine node error) -- see
            _check_constraints in this module.
        duration_ms: Total wall-clock duration.
        metadata: Additional result data.
    """
    success: bool = True
    workflow_id: str = ""
    instance_id: str = ""
    node_results: Dict[str, WorkerResult] = field(default_factory=dict)
    output: Any = None
    error: str = ""
    constraint_violations: List[str] = field(default_factory=list)
    duration_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class _RunProgress:
    """What ``_run_graph`` has already done, so a native-cancellation finalizer never repeats it.

    Plain facts written by the run itself immediately before/after the awaits they describe;
    nothing here is derived from the event stream.
    """

    phase: str = "setup"                       # where a cancellation would land (payload ``phase``)
    watchdog_stop_attempted: bool = False
    watchdog_outcome: Optional[WatchdogStopOutcome] = None
    root_outcome: Optional[str] = None         # "completed" | "failed" once the root status was recorded
    execution_event_emitted: bool = False      # execution.completed | execution.failed
    workflow_completed_emitted: bool = False   # workflow.completed


# ── Workflow Runtime ──────────────────────────────────────────────────────────

class WorkflowRuntime:
    """Coordinates a DAG of ExecutionRuntime invocations.

    Architecture:
        KERNEL_ARCHITECTURE_v1.0.md §8 — Workflow Model.

    Owns:
        - Workflow creation and lifecycle
        - Execution ordering (DAG traversal)
        - Per-node retry logic
        - Workflow-level events
        - Error branch routing

    Does NOT own:
        - Worker execution (ExecutionRuntime)
        - Governance evaluation (Worker template method)
        - Worker implementation (Worker subclass)

    Contract:
        async def execute(definition, **kwargs) -> WorkflowResult
        Never raises for a failure — failures become WorkflowResult(success=False).
        A native ``asyncio.CancelledError`` is NOT a failure: it propagates after the run has
        been finalized (stage C-d, issue #105; see ``_finalize_native_cancellation``).
    """

    # Bound (seconds) on the best-effort terminal events published while a native cancellation is
    # propagating: cancellation must stay prompt even if the event store is slow or hangs. A new
    # cancellation delivered during this window propagates at once.
    CANCEL_FINALIZE_TIMEOUT_S: float = 2.0

    def __init__(
        self,
        execution_runtime: ExecutionRuntime,
        event_stream: Optional[EventStream] = None,
        *,
        instance_guard: Optional[InstanceGuard] = None,
        claim_stop_grace_s: float = DEFAULT_CLAIM_STOP_GRACE_S,
    ) -> None:
        self._execution_runtime = execution_runtime
        self._event_stream = event_stream or get_event_stream()
        # DEBT-028 / ADR-KERNEL-10: single-flight guard on instance_id. The
        # default guard is in-process only (zero I/O), which is exactly the
        # pre-existing deployment; a durable host-wide guard is opt-in.
        self._instance_guard = instance_guard if instance_guard is not None else InstanceGuard()
        self._claim_stop_grace_s = claim_stop_grace_s
        if self._instance_guard.scope is ClaimScope.HOST:
            self._require_atomic_fencing()
        self._unstopped_runs: set = set()  # runs that did not confirm a stop; kept referenced, drained on end
        self._total_executions: int = 0
        self._total_failures: int = 0
        self._total_cancellations: int = 0   # C-d: a native cancellation is NOT a failure
        # Watchdogs whose stop() returned TIMED_OUT (child abandoned, may still be pending) are
        # retained by the OWNER so they stay observable and are reported at shutdown (C-b design
        # section 16 / F-13). Pruned lazily once a watchdog reaches STOPPED.
        self._abandoned_watchdogs: list = []
        logger.info("WorkflowRuntime initialized (instance claim scope=%s)",
                    self._instance_guard.scope.value)

    @staticmethod
    def default_budget_for(query: str) -> ExecutionBudget:
        """The ExecutionBudget used for a workflow execution when the
        caller doesn't supply one via metadata["execution_budget"].

        Extracted as its own method (previously inline in execute()) so
        the absolute_ceiling_s / hard_ceiling_s relationship is directly
        unit-testable — see tests/test_workflow_runtime.py
        TestWorkflowRuntimeWatchdogReconciliation. absolute_ceiling_s must
        exceed hard_ceiling_s, not equal it: ExecutionBudget.grant_extension()
        clamps to (absolute_ceiling_s - hard_ceiling_s), so equal values
        silently make every extension request a no-op regardless of
        max_extension_s — a real bug found while tracing DEBT-016
        (ADR-KERNEL-02); this method is the fix.
        """
        word_count = len(query.split())
        hard_ceiling = 600.0 if word_count >= 500 else 300.0
        max_extension = 240.0
        return ExecutionBudget(
            startup_deadline_s=10.0,
            progress_deadline_s=45.0,
            hard_ceiling_s=hard_ceiling,
            absolute_ceiling_s=hard_ceiling + max_extension,
            max_extension_s=max_extension,
        )

    async def execute(
        self,
        definition: WorkflowDefinition,
        *,
        query: str = "",
        session_id: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        cancellation_token: Optional[CancellationToken] = None,
    ) -> WorkflowResult:
        """Execute a workflow definition from the start.

        Architecture:
            KERNEL_ARCHITECTURE_v1.0.md §8 — Workflow Model.
            Failure Containment principle: never raises for a failure.

        Args:
            definition: The workflow DAG to execute.
            query: The originating query (passed to workers).
            session_id: Session correlation ID.
            metadata: Additional context.
            cancellation_token: For workflow-level cancellation.

        Returns:
            WorkflowResult for every outcome except a native cancellation of the
            calling task, which propagates as ``asyncio.CancelledError`` after the
            execution has been finalized (never converted into a result).
        """
        instance_id = str(uuid.uuid4())
        node_states: Dict[str, WorkflowNodeState] = {
            node.node_id: WorkflowNodeState(node_id=node.node_id)
            for node in definition.nodes
        }
        return await self._run_guarded(
            definition, instance_id, "execute",
            lambda token: self._run(
                definition, instance_id, node_states, {},
                query=query, session_id=session_id, metadata=metadata,
                cancellation_token=token,
            ),
            cancellation_token,
        )

    async def resume(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        *,
        query: str = "",
        session_id: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        cancellation_token: Optional[CancellationToken] = None,
    ) -> WorkflowResult:
        """Resume a previously-interrupted execution from its last checkpoint.

        DEBT-028 / ADR-KERNEL-10: runs under the single-flight claim on
        `instance_id`, taken BEFORE the checkpoint is read so two concurrent
        resumes cannot both read the same checkpoint and both re-run its
        pending nodes. If the instance is already in flight, returns
        WorkflowResult(success=False) with metadata["claim_failure"] set
        (never raises, like every other failure here). The resume semantics
        themselves -- what is reused, what is re-run, the budget, the accepted
        side-effect limitation -- are documented on _resume_from_checkpoint.
        """
        return await self._run_guarded(
            definition, instance_id, "resume",
            lambda token: self._resume_from_checkpoint(
                definition, instance_id,
                query=query, session_id=session_id, metadata=metadata,
                cancellation_token=token,
            ),
            cancellation_token,
        )

    async def _resume_from_checkpoint(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        *,
        query: str = "",
        session_id: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        cancellation_token: Optional[CancellationToken] = None,
    ) -> WorkflowResult:
        """Resume a previously-interrupted execution from its last checkpoint.

        DEBT-003 / ADR-KERNEL-03: WorkflowRuntime.execute() checkpoints
        node_states after every node boundary (via _save_checkpoint, called
        from _execute_from). This loads the most recent checkpoint for
        `instance_id`, reconstructs node_states/node_results from it, and
        re-enters the same DAG traversal _run()/_execute_from() already
        use for a fresh execute() call -- already-COMPLETED/FAILED nodes
        are skipped (their cached result is reused, not re-run) purely as
        a consequence of _execute_from's existing
        `if state.status != PENDING: return cached result` check; nothing
        node-traversal-specific needed to be added for that to work.

        Safety-critical exception: a node whose last known status was
        RUNNING (or the not-currently-reachable CANCELLED) is reset to
        PENDING and re-executed from scratch, never resumed "in place".
        Whether that node's underlying work actually finished before the
        crash is unknowable from here, and this project's Verification
        principle applies directly: a status of RUNNING is not evidence of
        completion, so it must not be treated as one.

        The ExecutionBudget is NOT restored from the checkpoint -- resume
        always starts a fresh budget via default_budget_for(). Preserving
        "remaining time across an unknown period of downtime" is
        ambiguous (too strict if the process was down 2 seconds, too
        lenient if it was down 2 hours) and is deliberately not attempted
        here; the caller may still pass their own
        metadata["execution_budget"], same as execute().

        Known, accepted limitation, not a silent gap: re-executing a node
        that already produced an external side effect before the crash
        (e.g. sent an email, wrote a file) will repeat that side effect.
        General side-effect idempotency is DEBT-015 sub-item (7),
        explicitly deferred, proposed-only future architecture -- DEBT-003
        solves durability of *state*, not idempotency of *effects*.

        Returns:
            WorkflowResult with success=False and a descriptive error (not
            an exception) if no checkpoint exists for `instance_id`, or if
            the checkpoint's workflow_id doesn't match `definition`.
        """
        checkpoint_name = self._checkpoint_name(instance_id)
        checkpoint = await self._event_stream.get_checkpoint(checkpoint_name)
        if checkpoint is None:
            return WorkflowResult(
                success=False, workflow_id=definition.workflow_id,
                instance_id=instance_id,
                error=f"No checkpoint found for instance '{instance_id}' -- cannot resume",
            )

        payload = checkpoint.payload or {}
        checkpointed_workflow_id = payload.get("workflow_id")
        if checkpointed_workflow_id != definition.workflow_id:
            return WorkflowResult(
                success=False, workflow_id=definition.workflow_id,
                instance_id=instance_id,
                error=(f"Checkpoint workflow_id mismatch: checkpoint is for "
                       f"'{checkpointed_workflow_id}', definition given is "
                       f"'{definition.workflow_id}'"),
            )

        node_states: Dict[str, WorkflowNodeState] = {}
        node_results: Dict[str, WorkerResult] = {}
        for node_id, state_data in payload.get("node_states", {}).items():
            state = WorkflowNodeState.from_dict(state_data)
            if state.status in (NodeStatus.RUNNING, NodeStatus.CANCELLED):
                state.status = NodeStatus.PENDING
                state.result = None
            node_states[node_id] = state
            if state.result is not None:
                node_results[node_id] = state.result
        # A node present in `definition` but absent from the checkpoint
        # (e.g. the definition was extended since the crash) starts fresh.
        for node in definition.nodes:
            if node.node_id not in node_states:
                node_states[node.node_id] = WorkflowNodeState(node_id=node.node_id)

        return await self._run(
            definition, instance_id, node_states, node_results,
            query=query, session_id=session_id, metadata=metadata,
            cancellation_token=cancellation_token,
            resumed_from=checkpoint_name,
        )

    def _require_atomic_fencing(self) -> None:
        """Host scope is only sound if claims and events share ONE backend that can fence.

        A fence that is checked in one database and enforced in another is the
        check-then-write gap this design removes (ADR-KERNEL-10, D-5), so this is a
        startup error, never a warning and never a fallback.
        """
        store = self._event_stream.store
        if not getattr(store, "supports_fencing", False):
            raise FencingUnsupportedError(
                f"workflow claim scope 'host' needs an event store that fences atomically; "
                f"{type(store).__name__} cannot"
            )
        claim_key = self._instance_guard.backend_key
        if claim_key is None or claim_key != getattr(store, "backend_key", None):
            raise FencingUnsupportedError(
                "workflow claim scope 'host' needs the claims and the EventStream to share "
                f"one database (claims: {claim_key!r}, events: {getattr(store, 'backend_key', None)!r})"
            )

    def _fence_for(self, instance_id: Optional[str]) -> Optional[Fence]:
        """The fence for a protected write made on behalf of ``instance_id``, if it is claimed.

        ``None`` when there is no host-scope claim for that instance in this context (the
        default ``process`` scope, or a write that is not part of a claimed run).  Raises
        :class:`FencedOutError` -- after marking the claim lost -- when this run already
        knows it has lost exclusivity: no store round trip is needed to refuse.
        """
        if instance_id is None:
            return None
        claim = _CURRENT_CLAIM.get()
        if claim is None or claim.instance_id != instance_id:
            return None
        return claim.fence()

    def _checkpoint_name(self, instance_id: str) -> str:
        return f"workflow:{instance_id}"

    async def _save_checkpoint(
        self, instance_id: str, workflow_id: str,
        node_states: Dict[str, WorkflowNodeState],
    ) -> bool:
        """Durable checkpoint after a node boundary (DEBT-003). ``True`` iff it was written.

        Never raises: an ORDINARY checkpoint-write failure must not take down a workflow that
        is otherwise executing correctly. This mirrors _emit_event's failure-containment
        pattern in this same class, not a new convention.

        DEBT-028 / ADR-KERNEL-10 fencing (D-5): under a host-scope claim the write is a
        PROTECTED append, so the store validates the claim and inserts the checkpoint in one
        transaction. A run that has lost exclusivity writes NOTHING, even if its code has not
        stopped yet, and a refusal is not an ordinary failure: the claim is already marked
        lost (token cancelled, supervisor woken) by the time this method sees it.
        """
        try:
            fence = self._fence_for(instance_id)
            await self._event_stream.create_checkpoint(
                self._checkpoint_name(instance_id),
                payload={
                    "workflow_id": workflow_id,
                    "instance_id": instance_id,
                    "node_states": {nid: s.to_dict() for nid, s in node_states.items()},
                    "saved_at": time.time(),
                },
                **({} if fence is None else {"fence": fence}),
            )
            return True
        except FencedOutError as e:
            logger.error(
                "WorkflowRuntime: checkpoint for instance '%s' NOT written: exclusivity "
                "was lost (%s)", instance_id, e.reason,
            )
        except Exception as e:
            logger.warning("WorkflowRuntime: checkpoint write failed for "
                            "instance '%s': %s", instance_id, e)
        return False

    async def _run_guarded(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        operation: str,
        run: Callable[[Optional[CancellationToken]], Awaitable[WorkflowResult]],
        cancellation_token: Optional[CancellationToken],
    ) -> WorkflowResult:
        """Run `run` under the single-flight claim on `instance_id` (DEBT-028).

        Never raises. Every refusal is a WorkflowResult(success=False) with
        metadata["claim_failure"] in {"invalid_instance_id", "instance_busy",
        "claim_unavailable", "claim_lost"} and an event.

        `process` scope (the default) is the direct path: claim, run, release;
        nothing here changes its behaviour.

        `host` scope runs the workflow as a child task so that losing the
        lease can be ENFORCED, not merely requested:
          1. the token is cancelled, which stops further nodes and retries at
             this class's own node-boundary checks (no worker cooperation);
          2. the task is cancelled, interrupting the node in flight at its next
             await (AbstractCognitiveWorker turns that into a failed node);
          3. the task is awaited, bounded, so "stopped" is observed, not assumed;
          4. whatever keeps running anyway is FENCED: _save_checkpoint and the
             final result both re-verify the claim first.
        """
        scope = self._instance_guard.scope
        shown_id = instance_id if isinstance(instance_id, str) else ""
        control: Optional[_LostClaimControl] = None
        if scope is ClaimScope.HOST:
            control = _LostClaimControl(
                cancellation_token if cancellation_token is not None else CancellationToken()
            )
        try:
            async with self._instance_guard.claim(
                instance_id, operation=operation,
                on_lost=None if control is None else control.on_lost,
            ) as handle:
                if control is None:
                    return await run(cancellation_token)
                return await self._run_host_claimed(
                    definition, shown_id, operation, run, control, handle,
                )
        except ClaimError as exc:
            reason = {
                InvalidInstanceIdError: "invalid_instance_id",
                InstanceBusyError: "instance_busy",
                ClaimUnavailableError: "claim_unavailable",
            }.get(type(exc), "claim_error")
            holder = getattr(exc, "holder", None)
            if reason in ("claim_unavailable", "claim_error"):
                logger.error("WorkflowRuntime: %s", exc)
        await self._emit_event("workflow.instance_claim_rejected", {
            "workflow_id": definition.workflow_id,
            "instance_id": shown_id[:80] if shown_id else repr(instance_id)[:80],
            "operation": operation,
            "reason": reason,
            "scope": scope.value,
            "holder": None if holder is None else {
                "host": holder.host, "pid": holder.pid, "operation": holder.operation,
            },
        })
        messages = {
            "invalid_instance_id": "the instance id is not valid",
            "instance_busy": "it is already in flight",
            "claim_unavailable": "exclusive claim could not be established",
        }
        return WorkflowResult(
            success=False, workflow_id=definition.workflow_id, instance_id=shown_id,
            error=f"workflow instance not run: {messages.get(reason, 'claim refused')}",
            metadata={"claim_failure": reason, "claim_scope": scope.value},
        )

    def _reap_unstopped(self, task: "asyncio.Future[WorkflowResult]") -> None:
        """An orphaned run has finally ended: forget it and retrieve its outcome, so an
        exception it raised is not reported by asyncio as never retrieved."""
        self._unstopped_runs.discard(task)
        if not task.cancelled():
            task.exception()

    async def _run_host_claimed(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        operation: str,
        run: Callable[[Optional[CancellationToken]], Awaitable[WorkflowResult]],
        control: _LostClaimControl,
        handle: ClaimHandle,
    ) -> WorkflowResult:
        lost = control.lost
        ctx = _CURRENT_CLAIM.set(handle)
        try:
            work = asyncio.ensure_future(run(control.token))   # copies the context, claim included
            waiter = asyncio.ensure_future(lost.wait())
            try:
                await asyncio.wait({work, waiter}, return_when=asyncio.FIRST_COMPLETED)
            except asyncio.CancelledError:
                # The caller was cancelled: stop the work too. The token matters as
                # much as the task cancel: a worker's first CancelledError is
                # absorbed into a failed node, and only the token stops the next node.
                control.token.cancel("caller cancelled")
                work.cancel()
                await asyncio.wait({work}, timeout=self._claim_stop_grace_s)
                raise
            finally:
                waiter.cancel()
        finally:
            _CURRENT_CLAIM.reset(ctx)

        if not lost.is_set() and work.done():
            if work.cancelled():
                raise asyncio.CancelledError()
            exc = work.exception()
            if exc is not None:
                raise exc
            result = work.result()
            if await handle.verify():                     # fence the success path
                return result
            lost.set()                                    # finished, but not exclusively
        # ---- exclusivity was lost: 3. observe the stop, bounded
        if not work.done():
            work.cancel()
            await asyncio.wait({work}, timeout=self._claim_stop_grace_s)
        stopped = work.done()
        if stopped:
            if not work.cancelled():
                work.exception()  # retrieve it, so asyncio does not warn that it never was
        else:
            self._unstopped_runs.add(work)
            work.add_done_callback(self._reap_unstopped)
            logger.error(
                "WorkflowRuntime: instance '%s' did NOT confirm it stopped within %.1fs of losing "
                "its claim; it is fenced (no checkpoint or result commit) but still running",
                instance_id, self._claim_stop_grace_s,
            )
        await self._emit_event("workflow.instance_claim_lost", {
            "workflow_id": definition.workflow_id,
            "instance_id": instance_id,
            "operation": operation,
            "scope": handle.scope.value,
            "reason": handle.lost_reason,
            "stopped": stopped,
        })
        return WorkflowResult(
            success=False, workflow_id=definition.workflow_id, instance_id=instance_id,
            error=("workflow instance lost its exclusive claim and "
                   + ("was stopped" if stopped else "did not confirm it stopped (fenced)")),
            metadata={"claim_failure": "claim_lost", "claim_scope": handle.scope.value,
                      "claim_lost_reason": handle.lost_reason, "claim_stopped": stopped},
        )

    async def _run(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        node_states: Dict[str, WorkflowNodeState],
        node_results: Dict[str, WorkerResult],
        *,
        query: str = "",
        session_id: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        cancellation_token: Optional[CancellationToken] = None,
        resumed_from: Optional[str] = None,
    ) -> WorkflowResult:
        """Shared execution engine behind both execute() and resume().

        Lifecycle:
            1. Validate workflow definition
            2. Build/seed graph + watchdog for this instance
            3. Emit workflow.started or workflow.resumed
            4. Execute nodes in DAG order starting from entry_node
               (already-COMPLETED/FAILED nodes in node_states are skipped
               by _execute_from's own PENDING check -- see resume()'s
               docstring)
            5. Aggregate results into WorkflowResult
            6. Emit workflow.completed

        Returns:
            WorkflowResult for every outcome except a native cancellation, which
            propagates after ``_finalize_native_cancellation`` (stage C-d, #105).
        """
        start_time = time.time()
        self._total_executions += 1
        cancel_token = cancellation_token or CancellationToken()
        execution_id = (metadata or {}).get("execution_id") or instance_id
        graph = execution_registry.create(
            execution_id, title=(metadata or {}).get("execution_title") or definition.name
        )
        execution_registry.attach_event_stream(self._event_stream)
        monitor = ProgressMonitor(
            graph, self._event_stream,
            fence_provider=lambda: self._fence_for(instance_id),
        )
        budget = (metadata or {}).get("execution_budget")
        if not isinstance(budget, ExecutionBudget):
            budget = self.default_budget_for(query)
        watchdog = GraphExecutionWatchdog(graph, budget, cancel_token, monitor)
        progress = _RunProgress()
        execution_registry.reopen(execution_id)   # a re-run of an existing id re-opens its subscribers
        # One terminal-finalization path for a native cancellation at EVERY await from here on
        # (before watchdog.start(), the three watchdog.stop() sites, the terminal emissions):
        # finalize, then re-raise. The registry is marked finished on every exit, independent of
        # any event having been persisted or broadcast.
        try:
            return await self._run_graph(
                definition, instance_id, node_states, node_results,
                query=query, session_id=session_id, metadata=metadata,
                cancel_token=cancel_token, resumed_from=resumed_from,
                execution_id=execution_id, start_time=start_time, graph=graph,
                monitor=monitor, budget=budget, watchdog=watchdog, progress=progress,
            )
        except asyncio.CancelledError:
            await self._finalize_native_cancellation(
                definition=definition, instance_id=instance_id, execution_id=execution_id,
                graph=graph, watchdog=watchdog, progress=progress,
                node_states=node_states, node_results=node_results, start_time=start_time,
            )
            raise
        finally:
            execution_registry.mark_finished(execution_id)

    async def _run_graph(
        self,
        definition: WorkflowDefinition,
        instance_id: str,
        node_states: Dict[str, WorkflowNodeState],
        node_results: Dict[str, WorkerResult],
        *,
        query: str,
        session_id: str,
        metadata: Optional[Dict[str, Any]],
        cancel_token: CancellationToken,
        resumed_from: Optional[str],
        execution_id: str,
        start_time: float,
        graph: Any,
        monitor: ProgressMonitor,
        budget: ExecutionBudget,
        watchdog: GraphExecutionWatchdog,
        progress: _RunProgress,
    ) -> WorkflowResult:
        """The body of ``_run`` after the graph and watchdog objects exist.

        A native ``CancelledError`` is NOT handled here: it propagates to ``_run``, whose single
        handler finalizes the run. ``progress`` records which steps already happened.
        """
        progress.phase = "preparing"
        await monitor.record_status(
            graph.root.node_id, ExecutionStatus.RUNNING,
            summary="Execution resumed" if resumed_from else "Execution started",
            current_action="Preparing execution",
        )
        for workflow_node in definition.nodes:
            await graph.add_node(
                node_id=workflow_node.node_id,
                parent_id=graph.root.node_id,
                operation_type="worker",
                title=workflow_node.config.get("title", workflow_node.worker_type),
            )
        if resumed_from:
            # Seed the fresh ExecutionGraph (execution-inspection UI) so a
            # resumed run doesn't misleadingly show every node as PENDING
            # the instant it starts -- graph state here is purely a
            # reporting surface, node_states above (not this) is what
            # _execute_from actually reads to decide what to skip.
            for node_id, state in node_states.items():
                if state.status == NodeStatus.COMPLETED:
                    await monitor.record_completion(node_id, summary="Restored from checkpoint")
                elif state.status == NodeStatus.FAILED:
                    await monitor.record_failure(node_id, (state.result.error if state.result else "") or "Restored from checkpoint (failed)")
        watchdog.start()

        # ── Step 1: Validate ─────────────────────────────────────────────
        errors = definition.validate()
        if errors:
            self._total_failures += 1
            progress.phase = "watchdog_stop"
            await self._stop_watchdog(watchdog, progress)
            return WorkflowResult(
                success=False,
                workflow_id=definition.workflow_id,
                instance_id=instance_id,
                error=f"Invalid workflow: {'; '.join(errors)}",
                duration_ms=(time.time() - start_time) * 1000,
            )

        # ── Step 2: Emit workflow.started / workflow.resumed ─────────────
        progress.phase = "workflow_started"
        await self._emit_event("workflow.resumed" if resumed_from else "workflow.started", {
            "workflow_id": definition.workflow_id,
            "instance_id": instance_id,
            "name": definition.name,
            "entry_node": definition.entry_node,
            "node_count": len(definition.nodes),
            **({"checkpoint": resumed_from,
                "nodes_already_done": sum(
                    1 for s in node_states.values()
                    if s.status in (NodeStatus.COMPLETED, NodeStatus.FAILED))}
               if resumed_from else {}),
        })

        # ── Step 3: Execute DAG from entry_node ──────────────────────────
        run_metadata = {
            **(metadata or {}), "instance_id": instance_id,
            "execution_id": execution_id,
        }
        progress.phase = "execute"
        try:
            last_result = await self._execute_from(
                definition=definition,
                node_id=definition.entry_node,
                node_states=node_states,
                node_results=node_results,
                query=query,
                session_id=session_id,
                instance_id=instance_id,
                metadata=run_metadata,
                cancel_token=cancel_token,
            )
        except Exception as e:
            # Should never happen — _execute_from contains failures.
            # But if it does, we contain it here. (A native CancelledError is a BaseException: it is
            # deliberately not caught here; _run finalizes it, stage C-d.)
            logger.error("WorkflowRuntime: unexpected error: %s", e, exc_info=True)
            self._total_failures += 1
            progress.phase = "watchdog_stop"
            await self._stop_watchdog(watchdog, progress)
            return WorkflowResult(
                success=False,
                workflow_id=definition.workflow_id,
                instance_id=instance_id,
                node_results=node_results,
                error=f"Unexpected workflow error: {e}",
                duration_ms=(time.time() - start_time) * 1000,
            )

        # ── Step 4: Aggregate result ─────────────────────────────────────
        # Workflow success is defined by whether execution terminated along
        # a successful path -- i.e. the outcome of `last_result`, which is
        # whatever _execute_from actually returned last (it follows
        # error_branch redirection on failure, so a node that failed but
        # was recovered via its error_branch surfaces here as a success --
        # that redirection is the entire point of error_branch, and a
        # workflow that recovered must not be reported as failed).
        #
        # This also correctly handles the cancellation case: a pre-
        # cancelled token makes _execute_from return
        # WorkerResult(success=False, error="Workflow cancelled") before
        # touching node_states/node_results at all, so those two
        # collections stay empty/PENDING -- checking them (as an earlier
        # version of this method did) reports success=True for a workflow
        # that never ran. Checking last_result.success avoids that: an
        # empty node_results with a failed last_result correctly reports
        # failure.
        #
        # last_result is None -> False, not True (changed 2026-09-13,
        # adopted from an independent parallel DEBT-020 implementation
        # after comparing both against current main -- see ADR-KERNEL-04's
        # addendum). Not proven reachable via the current call graph, but
        # not provably unreachable either: a node whose state.status is
        # already COMPLETED/FAILED (e.g. a hand-constructed
        # WorkflowNodeState, or a future caller of resume()'s checkpoint
        # path with an inconsistent node_results entry) with no
        # corresponding node_results[node_id] falls through exactly this
        # branch. A workflow the Kernel cannot account for is not
        # evidence of success -- assume systems fail under scale, per this
        # project's own engineering standards, and fail closed instead of
        # open on a case that was never meant to be reachable.
        success = last_result.success if last_result is not None else False
        duration_ms = (time.time() - start_time) * 1000

        # DEBT-020 (Kernel freeze blocker, fixed 2026-09-06): a node
        # completing without error is not the same thing as the request
        # actually being satisfied. Only checked when node-level success
        # already holds -- a workflow that genuinely errored is already
        # correctly reported as failed above, and constraint-checking an
        # error's output would be checking data that was never meant to
        # be the final answer. Only HARD constraints can fail a workflow;
        # SOFT constraints are advisory, matching how _detect_contradictions
        # (core/cognitive/planner.py) already treats the same distinction.
        constraint_violations: List[str] = []
        if success and definition.constraints:
            constraint_violations = _check_constraints(
                definition.constraints, last_result.output if last_result else None,
            )
            if constraint_violations:
                success = False

        if not success:
            self._total_failures += 1

        progress.phase = "root_status"
        await monitor.record_status(
            graph.root.node_id,
            ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED,
            summary="Execution completed" if success else "Execution failed",
            current_action="",
        )
        progress.root_outcome = "completed" if success else "failed"
        progress.phase = "terminal_event"
        await self._emit_event(
            "execution.completed" if success else "execution.failed",
            {
                "execution_id": execution_id,
                "node_id": graph.root.node_id,
                "status": "completed" if success else "failed",
                "summary": "Execution completed" if success else "Execution failed",
                **({"constraint_violations": constraint_violations} if constraint_violations else {}),
            },
            fence_instance=instance_id,   # authoritative outcome: a stale holder cannot publish it
        )
        progress.execution_event_emitted = True
        progress.phase = "watchdog_stop"
        await self._stop_watchdog(watchdog, progress)

        if constraint_violations:
            error_text = "Output did not satisfy constraints: " + "; ".join(constraint_violations)
        elif last_result and not last_result.success:
            error_text = last_result.error
        else:
            error_text = ""

        result = WorkflowResult(
            success=success,
            workflow_id=definition.workflow_id,
            instance_id=instance_id,
            node_results=node_results,
            output=last_result.output if last_result else None,
            error=error_text,
            constraint_violations=constraint_violations,
            duration_ms=duration_ms,
            metadata={"query": query, "session_id": session_id,
                      "execution_id": execution_id,
                      "budget": budget},
        )

        # ── Step 5: Emit workflow.completed ──────────────────────────────
        progress.phase = "workflow_completed"
        await self._emit_event("workflow.completed", {
            "workflow_id": definition.workflow_id,
            "instance_id": instance_id,
            "success": success,
            "duration_ms": duration_ms,
            "nodes_executed": len(node_results),
        }, fence_instance=instance_id)    # authoritative terminal record (success OR failure)
        progress.workflow_completed_emitted = True

        return result

    # ── native-cancellation finalization (stage C-d, issue #105) ─────────────────────────────────

    async def _stop_watchdog(
        self, watchdog: GraphExecutionWatchdog, progress: _RunProgress,
    ) -> WatchdogStopOutcome:
        """Stop the run's watchdog, keep the outcome, and retain an abandoned one.

        ``watchdog.stop()`` is bounded (C-b) and never raises the child's exception; a caller's own
        ``CancelledError`` propagates unchanged. An abandoned child (``TIMED_OUT``: supervision
        expired, the child MAY STILL BE PENDING) is retained by this owner so that it remains
        observable and is reported at shutdown, instead of being dropped with the run.
        """
        progress.watchdog_stop_attempted = True
        try:
            outcome = await watchdog.stop()
        except BaseException:
            if watchdog.state in (WatchdogState.STOPPING, WatchdogState.ABANDONED):
                self._retain_abandoned(watchdog)   # supervision continues without the cancelled caller
            raise
        progress.watchdog_outcome = outcome
        if outcome is WatchdogStopOutcome.TIMED_OUT:
            self._retain_abandoned(watchdog)
        return outcome

    def _retain_abandoned(self, watchdog: GraphExecutionWatchdog) -> None:
        self._abandoned_watchdogs[:] = [
            w for w in self._abandoned_watchdogs if w.state is not WatchdogState.STOPPED
        ]
        if not any(w is watchdog for w in self._abandoned_watchdogs):
            self._abandoned_watchdogs.append(watchdog)
            logger.error(
                "WorkflowRuntime: a graph watchdog did not confirm it stopped (state=%s); it is "
                "retained by the runtime and reported at shutdown", watchdog.state.value,
            )

    def abandoned_watchdogs(self) -> List[GraphExecutionWatchdog]:
        """Watchdogs whose child task was abandoned and has not (yet) been confirmed stopped.

        Read-only observability for the owner of the process; a watchdog drops out of this list once
        it reaches ``STOPPED`` (its child ended after all).
        """
        self._abandoned_watchdogs[:] = [
            w for w in self._abandoned_watchdogs if w.state is not WatchdogState.STOPPED
        ]
        return list(self._abandoned_watchdogs)

    async def shutdown_abandoned(self, wait_s: float) -> List[GraphExecutionWatchdog]:
        """Process-shutdown policy S2, owner half (Q-B14): wait at most ``wait_s`` for abandoned
        watchdog children to end, then report and RETURN the ones that have not.

        It never cancels again and never claims termination: asyncio has no forced stop. What to do
        with survivors (terminate the process) is the process owner's decision, see ``main.py``.
        The short poll is confined to shutdown: an abandoned watchdog has no completion awaitable.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait_s
        while self.abandoned_watchdogs() and loop.time() < deadline:
            await asyncio.sleep(min(0.05, max(0.0, deadline - loop.time())))
        remaining = self.abandoned_watchdogs()
        if remaining:
            logger.error(
                "WorkflowRuntime: %d graph watchdog task(s) still not stopped after waiting %.1fs "
                "at shutdown (states: %s)", len(remaining), wait_s,
                ", ".join(w.state.value for w in remaining),
            )
        return remaining

    @staticmethod
    def _cancel_node_states(node_states: Dict[str, WorkflowNodeState]) -> None:
        """Workflow-level node states: RUNNING -> CANCELLED, monotonic (terminal and never-started
        nodes are untouched). In memory only: no checkpoint is written (the last durable checkpoint
        stays the node-boundary state, exactly what a crash would have left; D-08 rules on resume)."""
        now = time.time()
        for state in node_states.values():
            if state.status == NodeStatus.RUNNING:
                state.status = NodeStatus.CANCELLED
                state.completed_at = now

    async def _finalize_native_cancellation(
        self,
        *,
        definition: WorkflowDefinition,
        instance_id: str,
        execution_id: str,
        graph: Any,
        watchdog: GraphExecutionWatchdog,
        progress: _RunProgress,
        node_states: Dict[str, WorkflowNodeState],
        node_results: Dict[str, WorkerResult],
        start_time: float,
    ) -> None:
        """Finalize a run whose task received a native ``asyncio.CancelledError``; the caller re-raises.

        Called from ``_run``'s single cancellation handler, i.e. from ANY await after the graph
        exists. It never replaces the cancellation, never retries, never branches, and is
        idempotent with respect to what the run already did (``progress``):

        1. stop the watchdog if that did not already happen (bounded by C-b; the outcome is kept and
           an abandoned child is retained);
        2. finalize the graph MONOTONICALLY and SYNCHRONOUSLY, in a ``finally`` so that not even a
           second cancellation can leave the execution "running" (root and active nodes ->
           CANCELLED; COMPLETED/FAILED/CANCELLED never rewritten; never-started nodes untouched);
        3. publish, best-effort and bounded as a whole, the terminal events: ``execution.cancelled``
           and ``workflow.completed{success:false, cancelled:true}`` (study 9.3, D-05, D-10). When
           the root had already reached COMPLETED/FAILED (cancellation after the outcome, D-09) that
           outcome is retained, any of its terminal events that were not yet published are published,
           and ``workflow.completed`` carries ``cancelled:true`` next to the real ``success``.

        A SECOND cancellation delivered while this runs propagates at once (steps 2 is still
        applied). The cancellation is counted in ``total_cancellations``, never in ``total_failures``.
        Subscribers do not depend on any of these events: ``_run`` marks the registry finished.
        """
        self._total_cancellations += 1
        cleanup = "complete"
        try:
            if progress.watchdog_outcome is None:
                try:
                    await self._stop_watchdog(watchdog, progress)
                except asyncio.CancelledError:
                    raise                                   # a second cancellation: propagate at once
                except Exception as exc:                    # cleanup must never replace the cancellation
                    cleanup = "failed"
                    logger.warning("WorkflowRuntime: watchdog stop failed during cancellation: %r", exc)
        finally:
            nothing_started = all(s.status == NodeStatus.PENDING for s in node_states.values())
            graph.cancel_active_nodes()
            self._cancel_node_states(node_states)

        outcome = progress.watchdog_outcome
        if outcome is WatchdogStopOutcome.TIMED_OUT:
            cleanup = "timed_out"
        elif outcome is WatchdogStopOutcome.CHILD_ERROR:
            cleanup = "failed"

        root_status = graph.root.status
        duration_ms = (time.time() - start_time) * 1000
        base = {"execution_id": execution_id, "node_id": graph.root.node_id}
        try:
            async with asyncio.timeout(self.CANCEL_FINALIZE_TIMEOUT_S):
                if root_status is ExecutionStatus.CANCELLED:
                    await self._emit_event("execution.cancelled", {
                        **base,
                        "status": "cancelled",
                        "summary": "Execution cancelled",
                        "cause": "unattributed",          # a native Task.cancel() carries no typed cause (D-03: C-g)
                        "mechanism": "task_cancel",
                        "phase": progress.phase,
                        "observed": "node_stack_unwound",  # never claims the workflow TASK has terminated
                        "cleanup": cleanup,
                        "effects": "none" if nothing_started else "unknown",
                    }, fence_instance=instance_id)
                elif not progress.execution_event_emitted:
                    # The outcome was already decided (COMPLETED/FAILED) and kept; publish its terminal
                    # event if the cancellation arrived before it went out.
                    ok = root_status is ExecutionStatus.COMPLETED
                    await self._emit_event(
                        "execution.completed" if ok else "execution.failed",
                        {**base, "status": root_status.value, "cancelled": True,
                         "summary": "Execution completed" if ok else "Execution failed"},
                        fence_instance=instance_id,
                    )
                if not progress.workflow_completed_emitted:
                    await self._emit_event("workflow.completed", {
                        "workflow_id": definition.workflow_id,
                        "instance_id": instance_id,
                        "success": root_status is ExecutionStatus.COMPLETED,
                        "cancelled": True,
                        "duration_ms": duration_ms,
                        "nodes_executed": len(node_results),
                    }, fence_instance=instance_id)
        except TimeoutError:
            logger.warning(
                "WorkflowRuntime: terminal events for cancelled execution '%s' abandoned after %.1fs",
                execution_id, self.CANCEL_FINALIZE_TIMEOUT_S,
            )

    async def _execute_from(
        self,
        definition: WorkflowDefinition,
        node_id: str,
        node_states: Dict[str, WorkflowNodeState],
        node_results: Dict[str, WorkerResult],
        query: str,
        session_id: str,
        instance_id: str,
        metadata: Dict[str, Any],
        cancel_token: CancellationToken,
        visited: Optional[set] = None,
    ) -> Optional[WorkerResult]:
        """Execute a node and its successors recursively.

        `visited` tracks which nodes THIS traversal (this one top-level
        call to _run(), including everything it recurses into) has already
        passed through -- defaults to a fresh empty set on the outermost
        call. This is a different question from `state.status !=
        PENDING`, and conflating them was a real bug (found by this
        session's own tests, DEBT-003 / ADR-KERNEL-03): a diamond-shaped
        DAG (A -> B, A -> C, B -> D, C -> D) correctly reaches D twice in
        one traversal -- once via B (where D actually executes and then
        recurses into D's own successors) and once via C (where D must
        short-circuit, since D's successors were already reached via the
        B path, and running them again would be wrong). But
        checkpoint-restored resume (resume(), below) starts some nodes
        already marked COMPLETED without this traversal ever having
        visited them -- their `state.status != PENDING` alone looks
        identical to "already handled this traversal," so the old code
        returned the cached result and stopped, silently never visiting
        that node's successors at all. `visited` disambiguates the two: a
        node not yet in `visited` gets its successors walked regardless of
        whether it needed fresh execution or was already done: only a
        SECOND encounter within the same traversal short-circuits.

        Returns the result of the last executed node.
        """
        if visited is None:
            visited = set()
        if cancel_token.is_cancelled:
            return WorkerResult(success=False, error="Workflow cancelled")

        node = definition.get_node(node_id)
        if node is None:
            return WorkerResult(success=False, error=f"Node '{node_id}' not found")

        state = node_states[node_id]
        first_visit_this_traversal = node_id not in visited
        visited.add(node_id)

        if state.status != NodeStatus.PENDING:
            if not first_visit_this_traversal:
                # Genuine diamond-merge revisit: successors already
                # reached via whichever path got here first.
                return node_results.get(node_id)
            # First time this traversal has reached this node, but it's
            # already done -- a checkpoint-restored node (DEBT-003). Reuse
            # its cached result, but still continue into its successors,
            # exactly as freshly completing it would.
            cached = node_results.get(node_id)
            if state.status == NodeStatus.FAILED:
                if node.error_branch:
                    return await self._execute_from(
                        definition, node.error_branch, node_states, node_results,
                        query, session_id, instance_id, metadata, cancel_token, visited,
                    )
                return cached
            return await self._continue_to_successors(
                definition, node_id, cached, node_states, node_results,
                query, session_id, instance_id, metadata, cancel_token, visited,
            )

        # ── Execute this node with retry ─────────────────────────────────
        state.status = NodeStatus.RUNNING
        state.started_at = time.time()
        execution_id = metadata.get("execution_id", instance_id)
        graph = execution_registry.get(execution_id)
        if graph is not None:
            monitor = ProgressMonitor(
                graph, self._event_stream,
                fence_provider=lambda: self._fence_for(instance_id),
            )
            await monitor.record_status(
                node_id, ExecutionStatus.RUNNING,
                summary=f"Running {node.worker_type}",
                current_action=f"Executing {node.worker_type}",
            )

        result = await self._execute_node_with_retry(
            node=node,
            query=query,
            session_id=session_id,
            workflow_id=definition.workflow_id,
            metadata=metadata,
            cancel_token=cancel_token,
            node_states=node_states,
        )

        state.result = result
        state.completed_at = time.time()
        node_results[node_id] = result

        if result.success:
            state.status = NodeStatus.COMPLETED
            if graph is not None:
                await monitor.record_completion(
                    node_id, summary=f"{node.worker_type} completed"
                )
            # DEBT-003 / ADR-KERNEL-03: durable checkpoint at this node
            # boundary, after status is finalized but before recursing
            # into successors, so a crash during the *next* node still
            # leaves this one correctly recorded as done.
            await self._save_checkpoint(instance_id, definition.workflow_id, node_states)
        else:
            state.status = NodeStatus.FAILED
            if graph is not None:
                await monitor.record_failure(node_id, result.error or "Execution failed")
            await self._save_checkpoint(instance_id, definition.workflow_id, node_states)
            # Route to error branch if defined
            if node.error_branch:
                logger.info("WorkflowRuntime: node '%s' failed, routing to "
                            "error_branch '%s'", node_id, node.error_branch)
                return await self._execute_from(
                    definition, node.error_branch, node_states,
                    node_results, query, session_id, instance_id,
                    metadata, cancel_token, visited,
                )
            return result

        return await self._continue_to_successors(
            definition, node_id, result, node_states, node_results,
            query, session_id, instance_id, metadata, cancel_token, visited,
        )

    async def _continue_to_successors(
        self,
        definition: WorkflowDefinition,
        node_id: str,
        result: Optional[WorkerResult],
        node_states: Dict[str, WorkflowNodeState],
        node_results: Dict[str, WorkerResult],
        query: str,
        session_id: str,
        instance_id: str,
        metadata: Dict[str, Any],
        cancel_token: CancellationToken,
        visited: set,
    ) -> Optional[WorkerResult]:
        """Shared by both `_execute_from` exit paths that need to keep
        walking the DAG: a node that just now completed, and a node that
        was already COMPLETED (checkpoint-restored) on its first visit
        this traversal. `result` is returned unchanged if there are no
        successors, matching both callers' prior inline behavior."""
        successors = definition.get_successors(node_id)
        if not successors:
            return result

        last_result = result
        for succ_id in successors:
            last_result = await self._execute_from(
                definition, succ_id, node_states, node_results,
                query, session_id, instance_id, metadata, cancel_token, visited,
            )
        return last_result

    async def _execute_node_with_retry(
        self,
        node: WorkflowNode,
        query: str,
        session_id: str,
        workflow_id: str,
        metadata: Dict[str, Any],
        cancel_token: CancellationToken,
        node_states: Dict[str, WorkflowNodeState],
    ) -> WorkerResult:
        """Execute a single node with retry logic."""
        policy = node.retry_policy
        state = node_states[node.node_id]
        last_result = None

        for attempt in range(1 + policy.max_retries):
            state.attempts = attempt + 1
            state.attempt_id = str(uuid.uuid4())

            if cancel_token.is_cancelled:
                return WorkerResult(success=False, error="Cancelled during retry")

            # Build context for this node
            # workflow_id = definition.workflow_id (canonical, matches
            # workflow lifecycle events and EvaluatorWorker lookups).
            # The per-execution instance_id is in metadata["instance_id"]
            # for tracing.
            ctx = ExecutionContext(
                session_id=session_id,
                workflow_id=workflow_id,
                metadata={
                    "query": query,
                    "node_id": node.node_id,
                    "node_config": node.config,
                    "attempt": attempt + 1,
                    "attempt_id": state.attempt_id,
                    **metadata,
                    # After **metadata on purpose: the measured count must not
                    # be replaceable by a caller-supplied "budget" (DEBT-007).
                    "budget": _governance_budget(node_states, metadata.get("budget")),
                },
                governance_state={"recursion_depth": 0},
                cancellation_token=cancel_token,
            )

            try:
                fence = self._fence_for(metadata.get("instance_id"))
            except FencedOutError as e:  # known lost before the node even starts: do not start it
                return WorkerResult(success=False, error=f"Cancelled: instance claim lost ({e.reason})")
            result = await self._execution_runtime.invoke(
                worker_type=node.worker_type,
                context=ctx,
                **({} if fence is None else {"fence": fence}),
            )
            last_result = result

            if result.success:
                return result

            if _is_budget_rejection(result):
                # Deterministic and monotonic: the measured count never goes down,
                # so a retry could only be rejected again. This is a governance
                # decision, not a transient failure, whatever the retry policy says.
                break

            # Check if retryable
            if attempt < policy.max_retries:
                if policy.retryable_errors:
                    if not any(err in result.error for err in policy.retryable_errors):
                        break  # Not retryable
                # Backoff
                delay = min(
                    policy.backoff_seconds * (policy.backoff_multiplier ** attempt),
                    policy.max_backoff_seconds,
                )
                logger.info("WorkflowRuntime: node '%s' attempt %d failed, "
                            "retrying in %.1fs: %s",
                            node.node_id, attempt + 1, delay, result.error)
                await asyncio.sleep(delay)

        return last_result or WorkerResult(success=False, error="No attempts made")

    async def _emit_event(
        self, event_type: str, payload: Dict[str, Any], *, fence_instance: Optional[str] = None,
    ) -> None:
        """Emit a workflow lifecycle event. Failures are logged, never raised.

        ``fence_instance`` marks an AUTHORITATIVE outcome event (the root execution outcome,
        ``workflow.completed``): under a host-scope claim for that instance it is a protected
        append, so a stale holder cannot publish it. Telemetry (started, progress, ...) stays
        unfenced on purpose. A fence refusal is logged as a loss of authority, not as an
        ordinary emission failure; the claim has already been marked lost.
        """
        try:
            fence = self._fence_for(fence_instance)
            await self._event_stream.append(
                event_type=event_type,
                source="WorkflowRuntime",
                payload=payload,
                **({} if fence is None else {"fence": fence}),
            )
        except FencedOutError as e:
            logger.error("WorkflowRuntime: '%s' NOT published: exclusivity was lost (%s)",
                         event_type, e.reason)
        except Exception as e:
            logger.warning("WorkflowRuntime: event emission failed: %s", e)

    def stats(self) -> Dict[str, Any]:
        """Return runtime statistics."""
        return {
            "total_executions": self._total_executions,
            "total_failures": self._total_failures,
            "total_cancellations": self._total_cancellations,
        }
