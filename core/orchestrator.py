"""
core/orchestrator.py — Parallel Orchestrator (Converged V3).
Coordinates the query flow using parallel execution and safety limits.
"""
import asyncio
import hashlib
import logging
import time
from typing import Dict, Any, Optional, Union

from . import parser, merger
from .error_ref import log_and_ref, log_text_and_ref
from .orchestrator_result import (
    OrchestratorResult, OUTCOME_INTERNAL_ERROR, OUTCOME_WORKFLOW_FAILED,
)
from .context import ContextMemory
from .model_router import ModelRouter, RouteResult
from .classifier_v3 import classify
from .observability.tracer import async_trace_function, span
from .runtime.limits import BackpressureGuard
from .memory.unified_memory import UnifiedMemory
from .memory.assembly import context_assembler
from .shadow.shadow_learner import shadow_learner
from .meta.health_monitor import health_monitor
from .governance.governance_kernel import (
    GovernanceAction,
    GovernanceKernel,
    GovernanceVerdict,
    get_governance_kernel,
)
from .events.event_stream import EventStream, get_event_stream

logger = logging.getLogger("ocbrain.orchestrator")

# Session 5 — Production Runtime Integration.
#
# Orchestrator.handle() is the production request path, so it is governed
# using the exact same contract AbstractCognitiveWorker.execute() already
# uses, and that GovernanceKernel/EventStream are already tested against
# (core/workers/base.py). This is deliberately NOT a new mechanism: same
# GovernanceAction shape, same evaluate_action() call, same non-fatal
# event-emission wrapper. See the governance block and _emit_event() in
# handle() below.
ORCHESTRATOR_ACTION_TYPE = "orchestrator_handle"


def _interaction_id(query: str) -> str:
    """
    Deterministic identity for an Orchestrator interaction, based on the
    query text alone.

    Interaction identity (the question/topic) and response identity (a
    specific answer) are separate concerns:
    - L1 storage = current knowledge state: one row per unique query, kept
      current via ON CONFLICT(entry_id) DO UPDATE. A regenerated or improved
      answer to the same question updates this row in place.
    - L4 archive = full response history: a new immutable event is appended
      on every write(), so every answer ever produced is preserved regardless
      of L1 deduplication.

    Using SHA256(query) instead of SHA256(query+answer) ensures that a
    re-run of the same query improves the existing L1 entry rather than
    accumulating parallel entries that would dilute retrieval quality.

    Pure function: no singletons, no counters, no global state.
    """
    digest = hashlib.sha256(query.encode("utf-8")).hexdigest()
    return f"interaction:{digest[:32]}"


class Orchestrator:
    def __init__(self, modules: dict, context: ContextMemory, router: ModelRouter,
                 memory: UnifiedMemory, *,
                 governance: Optional[GovernanceKernel] = None,
                 event_stream: Optional[EventStream] = None,
                 execution_runtime: Optional["ExecutionRuntime"] = None,
                 workflow_runtime: Optional["WorkflowRuntime"] = None,
                 capability_registry: Optional["CapabilityRegistry"] = None,
                 use_k42_frontend: bool = False,
                 max_recovery_attempts: int = 3,
                 creative_content_anchor_enabled: bool = False):
        """
        governance/event_stream: Optional[...] = None, defaulting to the
        shared singleton via get_governance_kernel()/get_event_stream().

        execution_runtime: K2.1 — The canonical execution service.
        workflow_runtime: K2.2 — The canonical workflow coordinator.
        capability_registry: Runtime Integration Task 3 — required only when
            use_k42_frontend is True (plan() needs it); None is safe
            otherwise, matching every other Optional[...] dependency here.
        use_k42_frontend: Runtime Integration Task 2/3 — feature flag,
            default False. See config/settings.toml's [runtime] section
            and handle()'s own new branch for the exact behavior; when
            False, handle() is byte-for-byte identical to before this
            parameter existed.
        max_recovery_attempts: K4.2-H1 D5 (ADR-K4.2-H-05) — the bound
            for the single OperationRecoveryBudget this Orchestrator
            creates per K4.2-branch handle() invocation. Read from
            config/settings.toml's [runtime] max_recovery_attempts by
            main.py's composition root and passed in here, mirroring
            exactly how use_k42_frontend itself is already read and
            passed (Orchestrator does not reach into a config object
            directly — no self._config exists on this class). Only
            meaningful when use_k42_frontend is True; unused on the
            legacy K2.2/classify-dispatch-merge paths, which have no
              autonomous recovery mechanism of their own (unchanged).
        creative_content_anchor_enabled: ADR-KERNEL-07 (PROPOSED; D-5 resolved as
            Option C) -- feature flag, default False. Enables a NARROW
            experimental detector, not general intent sufficiency: when True
            (K4.2 branch only), handle() runs a pure, non-governing content-
            anchor observation after interpret_request() and carries its
            result to compile(), where the EXISTING OrchestrationGovernor
            evaluates it at the Plan Compilation boundary. On ESCALATE the
            user gets a specific question with the interpreted plan. No new
            gate or governance boundary. When False, handle() and compile()
            calls are identical to before this parameter existed. Read from
            config/settings.toml [runtime] creative_content_anchor_enabled by
            main.py's composition root.

        When workflow_runtime is provided, handle() delegates through:
            WorkflowRuntime → PlannerWorker → ExecutionRuntime
        When None (backward compatibility for tests), handle() uses
        the legacy classify→dispatch→merge flow.
        """
        self.modules = modules
        self.context = context
        self.router  = router
        self.memory: UnifiedMemory = memory
        self._governance: GovernanceKernel = governance or get_governance_kernel()
        self._event_stream: EventStream = event_stream or get_event_stream()
        self._execution_runtime = execution_runtime
        self._workflow_runtime = workflow_runtime
        self._capability_registry = capability_registry
        self._use_k42_frontend = use_k42_frontend
        self._max_recovery_attempts = max_recovery_attempts
        self._creative_content_anchor_enabled = creative_content_anchor_enabled
        self._id: str = "Orchestrator"
        self._background_tasks: list[asyncio.Task] = []
        # Start Phase 4/5 Cognitive Memory Engines
        self._start_background_engines()

    def _start_background_engines(self):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("[Orchestrator] Background engines deferred: no running event loop")
            return

        # Note (Architecture Hardening Session): MemoryConsolidator previously
        # ran here too, hourly, operating on the legacy `cognitive_vault`
        # singleton (core/memory/consolidation/consolidator.py) -- a data
        # store fully disconnected from UnifiedMemory since Session 4's
        # migration. It provided zero benefit to the live memory system
        # (its two other methods, _merge_duplicates and
        # _distill_episodic_to_semantic, are no-ops; only the cognitive_vault
        # decay/prune logic did real work, against data nothing reads).
        # Stopped rather than migrated: active memory improvement for
        # UnifiedMemory is MemoryCuratorWorker's job (v4.3.6), explicitly
        # out of scope to build here. The capability is honestly absent
        # until then, not silently running against the wrong store.
        self._background_tasks.extend([
            loop.create_task(health_monitor.start(), name="health-monitor-start"),
        ])

    async def close(self):
        """Stop background services owned by this orchestrator."""
        health_monitor.stop()
        for task in self._background_tasks:
            if not task.done():
                task.cancel()
        if self._background_tasks:
            await asyncio.gather(*self._background_tasks, return_exceptions=True)

    async def _emit_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Emit a lifecycle event to the EventStream.

        Mirrors AbstractCognitiveWorker._emit_event() (core/workers/base.py)
        exactly: event emission failure must NEVER break query handling.
        """
        try:
            await self._event_stream.append(
                event_type=event_type,
                source=self._id,
                payload=payload,
            )
        except Exception as e:
            logger.warning("[Orchestrator] Event emission failed for %s: %s",
                            event_type, e)

    @staticmethod
    def _as_result(raw: Union[str, OrchestratorResult]) -> OrchestratorResult:
        """Normalise what _handle_impl() returned. A plain ``str`` comes from a path that FZ-01 has not
        classified yet and is, exactly as before, an ordinary success; a classified path already
        returns an OrchestratorResult. This is the single place where that default is applied."""
        if isinstance(raw, OrchestratorResult):
            return raw
        return OrchestratorResult(text=raw)

    @staticmethod
    def _record_shadow_interaction(**kwargs: Any) -> None:
        """Best-effort shadow learning (a post-execution hook).

        By the time this runs the answer exists and, on the K4.2 branch, the interaction has
        already been persisted. A failure here must not turn a completed request into an
        ``internal_error`` result or an apology reply, so it is logged and dropped: the same
        policy as the non-blocking context save and memory write that precede it.
        """
        try:
            shadow_learner.record_interaction(**kwargs)
        except Exception as e:
            logger.warning(
                "[Orchestrator] Shadow learning failed (non-blocking; error_type=%s)",
                type(e).__name__,
            )

    async def handle(self, query: str, max_iterations: int = 5, *,
                     execution_id: str = "") -> str:
        """Public compatibility entry point (FZ-D1 option (a)): returns only the text of
        handle_result(). Its return type is unchanged; use handle_result() to learn whether the
        query succeeded."""
        result = await self.handle_result(
            query, max_iterations, execution_id=execution_id)
        return result.text

    async def handle_result(self, query: str, max_iterations: int = 5, *,
                            execution_id: str = "") -> OrchestratorResult:
        """Structured internal result (FZ-01, FZ-D1 option (a)), consumed by interface/api.py /query.
        See core/orchestrator_result.py and docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md for
        what is classified in increment 1 and what is deliberately not."""
        return self._as_result(await self._handle_impl(
            query, max_iterations, execution_id=execution_id))

    @async_trace_function(name="orchestrator_v3")
    async def _handle_impl(self, query: str, max_iterations: int = 5, *,
                           execution_id: str = "") -> Union[str, OrchestratorResult]:
        """
        Main entry point for query processing.
        Uses semantic classification and parallel module dispatching.

        max_iterations: accepted for API compatibility but not currently
        enforced. handle() is a single-pass classify->dispatch->merge flow
        with no internal loop to bound -- the prior IterationBudget check
        here was dead code (constructed and checked exactly once per call,
        which can never exceed any max_iterations >= 1). RecursionGovernor
        (below) is keyed off recursion_depth, not max_iterations; this
        parameter itself remains accepted-but-unenforced.

        Session 5 — Production Runtime Integration: GovernanceKernel and
        EventStream are now wired here, using the exact same GovernanceAction
        contract and evaluate_action() call that AbstractCognitiveWorker.
        execute() already uses (core/workers/base.py) -- no new governance
        mechanism was introduced, per PI LAW 4. With today's default
        governors (RecursionGovernor, BudgetGovernor, EvolutionGovernor),
        action_type=ORCHESTRATOR_ACTION_TYPE (not in EvolutionGovernor's
        SELF_MODIFYING_ACTIONS), recursion_depth=0 (handle() has no actual
        recursion today), and no step_count/token_spend supplied (BudgetGovernor
        approves by design when absent -- see its docstring), every
        currently-passing call is APPROVEd: this closes the PI LAW 1
        structural gap ("no autonomous capability may bypass governance")
        without changing behavior for any existing caller or test.
        Recursion/budget enforcement across nested or chained calls, and
        wiring the remaining PI §6.1 governors (OrchestrationGovernor,
        MemoryGovernor, AgentGovernor, ConversationGuardrails -- none of
        which exist yet except the disconnected MemoryGovernor), remain
        future work; see the Session 5 Technical Debt Report.
        """
        interaction_id = _interaction_id(query)

        # ── Governance evaluation (PI LAW 1) — BEFORE any work, BEFORE the
        # backpressure guard, so a rejected/escalated request never consumes
        # a concurrency slot. Same REJECT/ESCALATE handling as
        # AbstractCognitiveWorker.execute(). ──────────────────────────────
        action = GovernanceAction(
            action_type=ORCHESTRATOR_ACTION_TYPE,
            worker_id=self._id,
            description=f"orchestrator_handle: {query[:120]}",
            recursion_depth=0,
            metadata={
                "interaction_id": interaction_id,
                # K3.5: Budget context for BudgetGovernor activation.
                # Values are 0 at orchestrator level (first evaluation in chain).
                # Accumulated budget propagates at worker level via ExecutionContext.
                "step_count": 0,
                "token_spend": 0.0,
            },
        )
        gov_result = self._governance.evaluate_action(action)

        if gov_result.verdict == GovernanceVerdict.REJECT:
            await self._emit_event("orchestrator.rejected", {
                "interaction_id": interaction_id,
                "reason": gov_result.reason,
                "governor": gov_result.governor,
            })
            logger.warning("[Orchestrator] Query rejected by %s: %s",
                            gov_result.governor, gov_result.reason)
            return (f"This request was blocked by governance "
                    f"({gov_result.governor}): {gov_result.reason}")

        if gov_result.verdict == GovernanceVerdict.ESCALATE:
            await self._emit_event("orchestrator.escalated", {
                "interaction_id": interaction_id,
                "reason": gov_result.reason,
                "governor": gov_result.governor,
            })
            logger.info("[Orchestrator] Query escalated by %s: %s",
                        gov_result.governor, gov_result.reason)
            return (f"This request requires human approval "
                    f"({gov_result.governor}): {gov_result.reason}")

        async with BackpressureGuard():
            await self._emit_event("orchestrator.query_started", {
                "interaction_id": interaction_id,
                "query_preview": query[:120],
            })

            # ── Runtime Integration — K4.2 Cognitive Front-End (feature-flagged) ──
            # Config: [runtime] use_k42_frontend in config/settings.toml, default
            # false. Additive only -- when the flag is False (the default),
            # execution falls through unchanged to the existing K2.2 branch
            # immediately below; this block is not entered at all, and no line
            # in that branch or the legacy branch beneath it was modified to
            # add this one. See docs/architecture/K4_2_RUNTIME_INTEGRATION_PLAN.md
            # and the follow-up Runtime Integration Report for the analysis
            # this branch implements, including the worker_type <->
            # capability_type bridge (core/workers/capability_executor.py)
            # this branch relies on to make the compiled WorkflowDefinition
            # executable at all.
            #
            # Compound requests (interpret_request() returning more than one
            # Goal) are handled narrowly: only the first Goal is planned,
            # compiled, and executed here. Multi-goal merge/aggregation
            # through the K4.2 pipeline is not specified anywhere in the K4.2
            # architecture and is not invented here -- deferred, documented
            # future work (see the Runtime Integration Report's Final Notes).
            if self._use_k42_frontend and self._workflow_runtime is not None:
                try:
                    from core.cognitive.compiler import CompilationStatus
                    from core.cognitive.content_anchor import (
                        anchor_missing, render_clarification_response,
                    )
                    from core.cognitive.compiler import compile as compile_plan
                    from core.cognitive.intent import (
                        interpret_request, load_known_categories,
                    )
                    from core.cognitive.planner import (
                        ExecutionPlan, PlannerHint, PlannerRequest,
                        PlannerStatus, plan as plan_fn,
                    )
                    from core.cognitive.planner import HintSource
                    from core.cognitive.recovery import OperationRecoveryBudget
                    from core.cognitive.user_model import (
                        assemble_user_cognitive_model,
                    )
                    from core.observability.tracer import get_trace_id
                    from core.workers.evaluator import EvaluationRecord

                    # G3 (K4.2 completion): load promoted intent categories
                    # from memory. Empty list on fresh system (expected).
                    known_categories = await load_known_categories(
                        memory=self.memory)

                    goals = await interpret_request(
                        query, memory=self.memory,
                        event_stream=self._event_stream,
                        known_categories=known_categories or None)
                    goal = goals[0]

                    # ── ADR-KERNEL-07 (PROPOSED; D-5 resolved: Option C) ──
                    # Creative content-anchor OBSERVATION. Pure and
                    # non-governing: it decides nothing, blocks nothing and
                    # consults no governance. Its result is carried through
                    # planning to compile(), where the EXISTING
                    # OrchestrationGovernor evaluates it at the Plan
                    # Compilation boundary alongside ClarificationPolicy --
                    # K4.2's "no dedicated clarification gate" is preserved.
                    # Not general intent sufficiency: it reads request text
                    # only. Flag-gated, default off: when off, none of this
                    # runs and compile() is called exactly as before.
                    anchor_assessment = None
                    if self._creative_content_anchor_enabled:
                        from core.cognitive.content_anchor import (
                            observe_creative_content_anchors,
                        )
                        anchor_assessment = (
                            await observe_creative_content_anchors(
                                query, goal_id=goal.resource_id,
                                event_stream=self._event_stream))

                    # G4 (K4.2 completion): assemble user cognitive model
                    # and generate advisory PlannerHints. These are bounded
                    # hints, not overrides — explicit user constraints in
                    # the current request always take precedence (K4.2 §5).
                    user_hints: list = []
                    try:
                        projection = await assemble_user_cognitive_model(
                            memory=self.memory)
                        if projection.preferred_abstraction_level:
                            user_hints.append(PlannerHint(
                                kind=f"abstraction_level:{projection.preferred_abstraction_level}",
                                weight=0.5,
                                source=HintSource.USER_MODEL,
                            ))
                        if projection.communication_style:
                            user_hints.append(PlannerHint(
                                kind=f"communication_style:{projection.communication_style}",
                                weight=0.4,
                                source=HintSource.USER_MODEL,
                            ))
                    except Exception as ume:
                        logger.debug("[Orchestrator] User model assembly "
                                     "failed (non-blocking): %s", ume)

                    planner_request = PlannerRequest(
                        goal_id=goal.resource_id, goal=goal,
                        hints=user_hints)

                    # ── D5 (ADR-K4.2-H-05) — Unified Recovery Budget ────────
                    # One budget per handle() K4.2-branch invocation, created
                    # here and nowhere else (Recovery Invariant: "No
                    # component may create an independent recovery budget
                    # outside this contract"). Threaded into both recovery
                    # actions v1.0 defines: the Planner re-plan loop directly
                    # below, and SupervisorWorker's worker retry via
                    # context.parameters["recovery_budget"] further down —
                    # the SAME instance, not two budgets with the same
                    # starting count (see H1-G5's integration test).
                    budget = OperationRecoveryBudget(
                        max_total_recovery_attempts=self._max_recovery_attempts)

                    # ── D5/D7 — Planner re-plan loop ────────────────────────
                    # Only PlannerStatus.IMPASSE is retried. REJECTED_PRECHECK
                    # (contradictory hard constraints) is deliberately NOT
                    # retried and does NOT consume budget: check_precheck_
                    # rejection()/_extract_constraints() (core/cognitive/
                    # planner.py) are both fully deterministic — no LLM call,
                    # no randomness — so re-invoking plan() with the same
                    # PlannerRequest is provably guaranteed to reproduce the
                    # exact same REJECTED_PRECHECK result every time
                    # (confirmed by direct reading, not assumed). Retrying it
                    # would only waste the shared budget on an outcome that
                    # can never change, starving the one recovery action
                    # (impasse re-plan) that can actually benefit from
                    # _decompose()'s non-deterministic LLM-based
                    # decomposition producing a different result. This
                    # deliberately narrows the spec's own illustrative
                    # while-loop sketch (which did not distinguish the two
                    # rejection/impasse statuses) to match D5's actual
                    # intent: recovery for genuine impasses only. Bounded by
                    # construction — budget.consume() returns False once
                    # exhausted, so this loop runs at most
                    # 1 + max_total_recovery_attempts plan() invocations.
                    planner_result = await plan_fn(
                        planner_request, self._capability_registry,
                        event_stream=self._event_stream)

                    while planner_result.status == PlannerStatus.IMPASSE:
                        if not budget.consume():
                            await self._emit_event(
                                "cognitive.planner_impasse_terminal", {
                                    "trace_id": get_trace_id(),
                                    "operation_id": planner_result.operation_id,
                                    "interaction_id": interaction_id,
                                    "goal_id": goal.resource_id,
                                    "impasse_detail": str(
                                        planner_result.impasse_detail),
                                    "recovery_budget_state": {
                                        "max_total_recovery_attempts":
                                            budget.max_total_recovery_attempts,
                                        "internal_recovery_used":
                                            budget.internal_recovery_used,
                                        "remaining": budget.remaining,
                                    },
                                })
                            # Public-user safe: no internal status enum.
                            return ("I'm sorry, I wasn't able to find a "
                                    "suitable approach for this request. "
                                    "Could you try rephrasing it or "
                                    "breaking it into smaller steps?")
                        planner_result = await plan_fn(
                            planner_request, self._capability_registry,
                            event_stream=self._event_stream)

                    if planner_result.status != PlannerStatus.READY_FOR_COMPILATION:
                        # REJECTED_PRECHECK — see the loop comment above for
                        # why this is not retried.
                        await self._emit_event("orchestrator.query_failed", {
                            "interaction_id": interaction_id,
                            "error": str(planner_result.impasse_detail),
                            "error_type": "PlannerRejection",
                        })
                        # Public-user safe: no internal status enum.
                        return ("I found conflicting requirements in your "
                                "request that I can't resolve. Could you "
                                "clarify what you'd like me to do?")

                    # DEBT-046 / K4.2 hand-off contract: READY_FOR_COMPILATION
                    # carries an ExecutionPlan. A violation is a Planner
                    # contract defect, not a user rejection: fail closed here,
                    # before the Compiler is consulted and before
                    # execution_plan.resource_id is ever read. The diagnostic
                    # names the status and the received type only -- it never
                    # serializes or inspects the object.
                    if not isinstance(planner_result.execution_plan,
                                      ExecutionPlan):
                        logger.error(
                            "[Orchestrator] PlannerContractViolation: status=%s "
                            "execution_plan_type=%s",
                            planner_result.status,
                            type(planner_result.execution_plan).__name__)
                        await self._emit_event("orchestrator.query_failed", {
                            "interaction_id": interaction_id,
                            # Event payload only, never a returned string:
                            # status and received type name, no repr().
                            "error": (
                                "planner returned status "
                                + str(planner_result.status)
                                + " without an ExecutionPlan (received "
                                + type(planner_result.execution_plan).__name__
                                + ")"),
                            "error_type": "PlannerContractViolation",
                        })
                        return ("I'm sorry, something went wrong while "
                                "processing your request. Please try again.")

                    execution_plan = planner_result.execution_plan
                    # content_anchor is passed ONLY when the feature is on,
                    # so the off-path call is identical to before ADR-KERNEL-07.
                    _compile_extra = (
                        {"content_anchor": anchor_assessment}
                        if anchor_assessment is not None else {})
                    compilation_result = await compile_plan(
                        execution_plan, event_stream=self._event_stream,
                        governance=self._governance, **_compile_extra)

                    if compilation_result.status != CompilationStatus.COMPILED:
                        # K4 §16 invariant 9: never retried here or anywhere
                        # -- SupervisorWorker only surfaces this outcome.
                        # recovery_budget is threaded through regardless
                        # (D5): SupervisorWorker's own _surface_compilation_
                        # outcome() path for a REJECTED/ESCALATED
                        # CompilationResult never reads it — compilation
                        # rejection is not a v1.0 autonomous-recovery action
                        # (D5: "Autonomous re-compilation is NOT a v1.0
                        # recovery action") — but Supervisor's *other* path,
                        # worker retry (_attempt_retry(), reached only via a
                        # separate failed_worker_result parameter this call
                        # site does not set), is where it is actually
                        # consumed. Passing the same instance unconditionally
                        # here is simpler and safer than only threading it on
                        # some invocations, and costs nothing since it is
                        # inert on this path.
                        if self._execution_runtime is not None:
                            await self._execution_runtime.invoke(
                                "SupervisorWorker",
                                query=query,
                                workflow_id=execution_plan.resource_id,
                                metadata={"parameters": {
                                    "compilation_result": compilation_result,
                                    "recovery_budget": budget,
                                }},
                            )
                        # ADR-KERNEL-07: an ESCALATE caused by a missing creative
                        # content anchor is a clarification, not a failure. It
                        # is recognized by the same predicate the governor
                        # applied AND the governor's identity, so an escalation
                        # from any other cause keeps the generic path below.
                        _gr = compilation_result.governance_result
                        if (compilation_result.status
                                == CompilationStatus.ESCALATED
                                and _gr is not None
                                and _gr.governor == "OrchestrationGovernor"
                                and anchor_missing(anchor_assessment)):
                            _sf = getattr(goal, "structured_form", None) or {}
                            _rendering = render_clarification_response(
                                anchor_assessment,
                                request_text=str(
                                    _sf.get("description") or ""),
                                plan_steps=[
                                    getattr(st, "description", None)
                                    for st in list(getattr(
                                        execution_plan, "steps", None)
                                        or [])])
                            if _rendering.paired:
                                await self._emit_event(
                                    "orchestrator.clarification_requested", {
                                        "interaction_id": interaction_id,
                                        "goal_id": goal.resource_id,
                                        "status": compilation_result.status,
                                        "missing": list(
                                            anchor_assessment.missing),
                                        "plan_steps_shown":
                                            _rendering.steps_shown,
                                        "plan_steps_total":
                                            _rendering.steps_total,
                                    })
                                return _rendering.text
                            # The K4.2 pairing (intent + a genuine plan) could
                            # not be produced: a presentation failure, NOT a
                            # completed clarification and NEVER an unpaired
                            # detector-specific question (ADR-KERNEL-07 §10.5).
                            await self._emit_event(
                                "orchestrator.query_failed", {
                                    "interaction_id": interaction_id,
                                    "error": (
                                        "content-anchor clarification could "
                                        "not be paired with a usable intent "
                                        "and plan "
                                        f"({_rendering.failure_reason})"),
                                    "error_type":
                                        "ClarificationPairingUnavailable",
                                })
                            return _rendering.text
                        await self._emit_event("orchestrator.query_failed", {
                            "interaction_id": interaction_id,
                            "error": compilation_result.status,
                            "error_type": "CompilationRejected",
                        })
                        return ("I'm sorry, I wasn't able to prepare your "
                                "request for execution. Please try "
                                "rephrasing or simplifying your request.")

                    workflow_definition = compilation_result.workflow_definition
                    wf_result = await self._workflow_runtime.execute(
                        workflow_definition,
                        query=query,
                        session_id=interaction_id,
                        metadata={"interaction_id": interaction_id,
                                  "execution_id": execution_id},
                    )
                    answer = wf_result.output or ""

                    # DEBT-020 (Kernel freeze blocker, fixed 2026-09-06):
                    # this is "final response acceptance" -- the point
                    # after which `answer` is what the user receives.
                    # Before this, wf_result.success was never read on
                    # this branch at all: a workflow that under-delivered
                    # against an explicit constraint (WorkflowRuntime now
                    # detects this, see core/workflow/runtime.py's
                    # _check_constraints) would still have its partial
                    # output silently presented as if it fully satisfied
                    # the request. The output itself is kept, not
                    # discarded -- partial work usually still has real
                    # value to the person who asked -- but the system
                    # must not silently claim it satisfied a constraint it
                    # didn't. Genuine node errors (success=False with no
                    # constraint_violations) are not part of this check:
                    # they are handled by the FZ-01 check further below
                    # (after the post-execution hooks), which mirrors the
                    # legacy branch's `if not wf_result.success` handling.
                    # (Until FZ-01 this branch had no such handling.)
                    if wf_result.constraint_violations:
                        answer = (
                            answer.rstrip() + "\n\n"
                            "(Note: this response may not fully satisfy "
                            "your request -- " +
                            "; ".join(wf_result.constraint_violations) + ".)"
                        )
                        await self._emit_event("orchestrator.response_incomplete", {
                            "interaction_id": interaction_id,
                            "execution_id": execution_id,
                            "constraint_violations": wf_result.constraint_violations,
                        })

                    # Task 5 — post-execution hooks. Same governed
                    # ExecutionRuntime.invoke() path as the SupervisorWorker
                    # call above and PlannerWorker's own invocation in the
                    # existing branch below.
                    if self._execution_runtime is not None:
                        eval_result = await self._execution_runtime.invoke(
                            "EvaluatorWorker",
                            query=query,
                            workflow_id=execution_plan.resource_id,
                            metadata={"parameters": {"execution_plan": execution_plan}},
                        )
                        if (eval_result.success
                                and "evaluation_record" in eval_result.artifacts):
                            record = EvaluationRecord(
                                **eval_result.artifacts["evaluation_record"])
                            await self._execution_runtime.invoke(
                                "ReflectionWorker",
                                query=query,
                                workflow_id=execution_plan.resource_id,
                                metadata={"parameters": {
                                    "evaluation_record": record,
                                    "execution_plan": execution_plan,
                                }},
                            )

                    # FZ-01 (increment 1, FZ-D1 option (a)): a genuine
                    # workflow failure (success=False with no DEBT-020
                    # constraint_violations) is a failure, not an ordinary
                    # completion. Mirrors the legacy branch's handling: the
                    # raw error text is logged under an opaque ref and only
                    # the ref reaches the caller (CWE-209; core/error_ref.py);
                    # the event keeps the raw text on the internal channel.
                    # Returning here, before the persistence below, keeps a
                    # failed interaction (an empty or partial answer) out of
                    # the interaction memory record, the short-term context
                    # and the shadow learner. The post-execution hooks above
                    # are deliberately unchanged, so the evaluation and
                    # reflection records they write (evidence of the failure)
                    # are still persisted.
                    # handle() keeps returning exactly what it returned
                    # before (the workflow's output, usually ""); changing
                    # that text for existing callers is open decision R5.
                    if not wf_result.success and not wf_result.constraint_violations:
                        ref = log_text_and_ref(
                            logger, "[Orchestrator] K4.2 workflow execution",
                            wf_result.error)
                        await self._emit_event("orchestrator.query_failed", {
                            "interaction_id": interaction_id,
                            "execution_id": execution_id,
                            "error": wf_result.error,
                            "error_type": "WorkflowFailure",
                            "error_ref": ref,
                            "execution_path": "k42_cognitive_frontend",
                        })
                        return OrchestratorResult(
                            text=answer,
                            success=False,
                            outcome=OUTCOME_WORKFLOW_FAILED,
                            error_type="WorkflowFailure",
                            error_ref=ref,
                        )

                    capability_types = [
                        step.capability_type for step in execution_plan.steps]

                    # Interaction persistence (memory + short-term context).
                    #
                    # Bug fix (Runtime Integration bug hunt): the K2.2 branch
                    # gets both of these "for free" -- PlannerWorker does its
                    # own self._memory.write(content_type="interaction", ...)
                    # and self._context_memory.save(...) internally (see
                    # core/workers/planner.py's Steps 7-8), and PlannerWorker
                    # is constructed with the exact same `context_memory` /
                    # `memory` singletons this Orchestrator itself holds
                    # (main.py's composition root, confirmed by direct
                    # reading). CapabilityExecutorWorker is deliberately
                    # narrower -- a single compiled-step executor, not a
                    # whole-query handler (see its own module docstring) --
                    # and correctly has no memory/context wiring of its own.
                    # Without this, every K4.2-processed query would be
                    # invisible to memory-based retrieval and short-term
                    # conversational continuity, while every K2.2-processed
                    # query is not. This mirrors PlannerWorker's own pattern
                    # exactly, including non-blocking failure handling.
                    try:
                        self.context.save(query, capability_types, answer, {}, scope=execution_id)
                    except Exception as e:
                        logger.warning(
                            "[Orchestrator] Context save failed "
                            "(non-blocking; error_type=%s)",
                            type(e).__name__,
                        )

                    try:
                        await self.memory.write(
                            content=answer,
                            content_type="interaction",
                            source="orchestrator_k42",
                            importance=0.5,
                            entry_id=interaction_id,
                            metadata={
                                "interaction_id": interaction_id,
                                "query": query,
                                "capability_types": capability_types,
                                "timestamp": time.time(),
                                "response_length": len(answer),
                                "execution_path": "k42_cognitive_frontend",
                            },
                        )
                    except Exception as e:
                        logger.warning("[Orchestrator] Memory write failed "
                                        "(non-blocking): %s", e)

                    self._record_shadow_interaction(
                        query=query,
                        answer=answer,
                        module_name=", ".join(capability_types),
                        confidence=execution_plan.confidence,
                    )

                    await self._emit_event("orchestrator.query_completed", {
                        "interaction_id": interaction_id,
                        "outcome": "success",
                        "execution_path": "k42_cognitive_frontend",
                    })
                    # DEBT-020 behaviour is unchanged (output kept, with a
                    # note); the facts are exposed, not reclassified.
                    return OrchestratorResult(
                        text=answer,
                        metadata=({"constraint_violations":
                                   list(wf_result.constraint_violations)}
                                  if wf_result.constraint_violations else {}),
                    )

                except Exception as e:
                    # Mirrors the existing workflow-runtime branch's own
                    # containment immediately below -- WorkflowRuntime.
                    # execute() itself never raises (Failure Containment),
                    # but interpret_request()/plan()/compile() are new call
                    # sites this branch introduces, so containment here is
                    # not merely defensive the way it is in the K2.2 branch.
                    logger.error("[Orchestrator] Unexpected error in "
                                 "K4.2 cognitive-frontend path: %s", e, exc_info=True)
                    await self._emit_event("orchestrator.query_failed", {
                        "interaction_id": interaction_id,
                        "error": str(e),
                        "error_type": type(e).__name__,
                    })
                    return OrchestratorResult(
                        text=("I'm sorry, something went wrong while "
                              "processing your request. Please try again."),
                        success=False,
                        outcome=OUTCOME_INTERNAL_ERROR,
                        error_type=type(e).__name__,
                    )

            # ── K2.2 — LEGACY: Production Runtime Migration ─────────────────
            # Classification: COMPATIBILITY (K4.2 completion, G7)
            # This path is retained ONLY for backward compatibility with
            # tests that construct Orchestrator without use_k42_frontend=True
            # or without a workflow_runtime. It is NOT the canonical path for
            # normal public requests — K4.2 above is. Do not add new
            # functionality here; new cognitive pipeline work belongs in the
            # K4.2 branch above.
            #
            # When a WorkflowRuntime was supplied at construction (main.py,
            # composition root), query handling delegates through:
            #     WorkflowRuntime -> ExecutionRuntime -> PlannerWorker
            # PlannerWorker (core/workers/planner.py) runs the identical
            # classify->dispatch->merge pipeline that used to live inline
            # below, but now governed per-worker (AbstractCognitiveWorker.
            # execute()'s template method, PI LAW 1) and event-sourced at
            # node granularity (WorkflowRuntime's workflow.started/completed
            # + ExecutionRuntime's execution.completed), on top of the
            # orchestrator-level governance/event pair already emitted
            # above. Both governance evaluations are safe to run in
            # sequence: RecursionGovernor and BudgetGovernor are stateless
            # per-call (state lives in the caller-supplied GovernanceAction,
            # not the governor -- see BudgetGovernor's BUG-03 fix note in
            # core/governance/governance_kernel.py), so this is strictly
            # additional visibility, not double-counting.
            #
            # When workflow_runtime is None (existing tests that construct
            # Orchestrator without it, per TestBackwardCompatibility in
            # tests/test_execution_runtime.py), handle() falls through to
            # the untouched legacy flow below. This is the "legacy
            # compatibility bridge" the K2.2 migration calls for -- kept
            # only because it's still test-reachable, not because anything
            # in main.py's composition root constructs Orchestrator without
            # a workflow_runtime today.
            if self._workflow_runtime is not None:
                try:
                    from core.workflow.definition import build_planner_workflow

                    definition = build_planner_workflow()
                    wf_result = await self._workflow_runtime.execute(
                        definition,
                        query=query,
                        session_id=interaction_id,
                        metadata={"interaction_id": interaction_id,
                                  "execution_id": execution_id},
                    )

                    if not wf_result.success:
                        # wf_result.error is the failing worker's own string
                        # (PlannerWorker: "PlannerWorker pipeline error:
                        # <exception text>"). The caller reads this answer,
                        # so log the text under an opaque ref and return only
                        # the ref (CWE-209; core/error_ref.py). The event
                        # payload below is an internal channel and keeps the
                        # raw text.
                        ref = log_text_and_ref(
                            logger, "[Orchestrator] Workflow execution",
                            wf_result.error)
                        await self._emit_event("orchestrator.query_failed", {
                            "interaction_id": interaction_id,
                            "error": wf_result.error,
                            "error_type": "WorkflowFailure",
                            "error_ref": ref,
                        })
                        return OrchestratorResult(
                            text=("Sorry, I encountered an internal error: "
                                  f"WorkflowFailure (ref {ref})"),
                            success=False,
                            outcome=OUTCOME_WORKFLOW_FAILED,
                            error_type="WorkflowFailure",
                            error_ref=ref,
                        )

                    answer = wf_result.output or ""
                    planner_result = wf_result.node_results.get(
                        definition.entry_node)
                    modules_used = (
                        planner_result.metadata.get("modules_used", [])
                        if planner_result else []
                    )

                    # Shadow learning (Phase 3) is not replicated inside
                    # PlannerWorker -- it is an orchestrator-level maturity
                    # tracking concern, not part of the governed worker
                    # contract, so it stays here for both paths.
                    self._record_shadow_interaction(
                        query=query,
                        answer=answer,
                        module_name=", ".join(modules_used),
                        confidence=1.0,
                    )

                    await self._emit_event("orchestrator.query_completed", {
                        "interaction_id": interaction_id,
                        "outcome": "success",
                        "modules_used": modules_used,
                        "execution_path": "workflow_runtime",
                    })
                    return answer

                except Exception as e:
                    # Should not happen -- WorkflowRuntime.execute() never
                    # raises (Failure Containment principle). Contained here
                    # anyway, consistent with the legacy path's own
                    # top-level except block below.
                    logger.error("[Orchestrator] Unexpected error in "
                                 "workflow-runtime path: %s", e, exc_info=True)
                    await self._emit_event("orchestrator.query_failed", {
                        "interaction_id": interaction_id,
                        "error": str(e),
                        "error_type": type(e).__name__,
                    })
                    return OrchestratorResult(
                        text=(f"Sorry, I encountered an internal error: "
                              f"{type(e).__name__}"),
                        success=False,
                        outcome=OUTCOME_INTERNAL_ERROR,
                        error_type=type(e).__name__,
                    )

            # ── Legacy Compatibility Bridge ─────────────────────────────────
            # Reached only when workflow_runtime is None. main.py's
            # composition root always supplies one (K2.2), so this path is
            # exercised in production only if that wiring is ever removed;
            # it remains live today solely to keep tests that construct
            # Orchestrator directly (without ExecutionRuntime/WorkflowRuntime)
            # passing unmodified. Scheduled for removal once K2.3's
            # CapabilityRegistry work confirms nothing else still relies on
            # constructing a workflow_runtime-less Orchestrator -- see the
            # K2.2 Cutover Report's Legacy Runtime Audit.
            try:
                logger.info(f"[Orchestrator] Handling query: {query[:80]}")

                # 1. Parse (Extract entities)
                parsed = parser.parse(query)

                # 2. Cognitive Memory Context Assembly (Phase 5 Evolution)
                with span("cognitive_memory_assembly"):
                    # Assemble optimized context from L1, L2, L3 tiers
                    memory_context = await context_assembler.assemble_context(query)
                    self.context.set_long_term_memories_string(memory_context, scope=execution_id)
                    
                    # Phase 4: Record retrieval health
                    # (Simplified check: if context has content, it's a hit)
                    health_monitor.record_retrieval(hit=len(memory_context) > 0)

                # 3. Classify (Identify target modules)
                labels = classify(query, top_k=2)
                if not labels:
                    await self._emit_event("orchestrator.query_completed", {
                        "interaction_id": interaction_id,
                        "outcome": "unclassified",
                    })
                    return "I'm not sure which module should handle this. Could you rephrase?"

                # 4. Dispatch (Execute modules in parallel)
                tasks = [
                    self._run_module(label, query, parsed) 
                    for label in labels
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                # 5. Merge
                processed_results = []
                for i, res in enumerate(results):
                    mod_name = labels[i]["module"]
                    if isinstance(res, Exception):
                        # merger.merge() appends error answers to what the
                        # caller receives, so raw exception text here reached
                        # /query clients. Detail goes to the log under a ref.
                        ref = log_and_ref(
                            logger, f"[Orchestrator] Module {mod_name}", res)
                        processed_results.append(RouteResult(
                            answer=(f"[Error in {mod_name}: "
                                    f"{type(res).__name__} (ref {ref})]"),
                            source="error"
                        ))
                    else:
                        processed_results.append(res)

                answer = await merger.merge(processed_results, query)

                # 6. Save to context memory (Short-Term)
                modules_used = [label_item["module"] for label_item in labels]
                entities = {
                    "urls":      parsed.entities.get("urls", []),
                    "languages": parsed.entities.get("languages", []),
                    "filenames": parsed.entities.get("filenames", []),
                }
                try:
                    self.context.save(query, modules_used, answer, entities, scope=execution_id)
                except Exception as e:
                    logger.warning(
                        "[Orchestrator] Context save failed "
                        "(non-blocking; error_type=%s)",
                        type(e).__name__,
                    )

                # 6b. Persist interaction to UnifiedMemory.
                #
                # Session 4:  activated UnifiedMemory as production memory owner.
                # Session 4B: structured payload, stable identity, enriched metadata.
                # Session 4C: fixed identity semantics (query-only hash, not Q+A hash)
                #             and removed summary=query (summary is reserved for
                #             LLM-generated summaries by MemoryCuratorWorker at v4.3.6).
                #             The query is fully preserved in metadata["query"] for
                #             analytics, replay, and future metadata-aware retrieval
                #             (v4.3.8 Cognitive Retrieval Engine).
                # interaction_id computed once at the top of handle() (Session 5:
                # reused here rather than recomputed -- same deterministic value).
                try:
                    await self.memory.write(
                        content=answer,
                        content_type="interaction",
                        source="orchestrator",
                        importance=0.5,
                        entry_id=interaction_id,
                        metadata={
                            "interaction_id":        interaction_id,
                            "query":                  query,
                            "modules_used":           modules_used,
                            "entities":               entities,
                            "classification_scores":  labels,
                            "timestamp":              time.time(),
                            "response_length":        len(answer),
                        },
                    )
                except Exception as e:
                    logger.warning(f"[Orchestrator] Memory write failed (non-blocking): {e}")

                # 7. Shadow Learning (Phase 3)
                self._record_shadow_interaction(
                    query=query,
                    answer=answer,
                    module_name=", ".join(modules_used),
                    confidence=1.0 # Standard success confidence
                )

                await self._emit_event("orchestrator.query_completed", {
                    "interaction_id": interaction_id,
                    "outcome": "success",
                    "modules_used": modules_used,
                })
                return answer

            except Exception as e:
                logger.error(f"Orchestrator error: {e}", exc_info=True)
                await self._emit_event("orchestrator.query_failed", {
                    "interaction_id": interaction_id,
                    "error": str(e),
                    "error_type": type(e).__name__,
                })
                return OrchestratorResult(
                    text=f"Sorry, I encountered an internal error: {type(e).__name__}",
                    success=False,
                    outcome=OUTCOME_INTERNAL_ERROR,
                    error_type=type(e).__name__,
                )

    @async_trace_function(name="module_execution")
    async def _run_module(self, label: Dict[str, Any], query: str, parsed: Any) -> RouteResult:
        """Execute a single module via the router."""
        mod_name = label["module"]
        # Use the router to handle shadow promotion / maturity
        return await self.router.route(mod_name, query, self.context)

    def status(self) -> dict:
        return {
            name: mod.health()
            for name, mod in self.modules.items()
        }
