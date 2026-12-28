"""
core/cognitive/compiler.py — Plan Compilation.

Packet: Packet 06 — Plan Compilation.

Architecture:
    docs/architecture/OCBRAIN_K4_COGNITIVE_RUNTIME_ARCHITECTURE.md
        §6  (Execution Plans — PlanStep / ExecutionPlan / lifecycle)
        §12 (Event Integration — cognitive.plan_compiled, cognitive.plan_rejected)
        §15 (Governance Integration — the plan_compile gate)
        §16 (Runtime Invariants — "every plan has a goal", "planning
             never executes", "the Cognitive Runtime never bypasses
             Governance")
    docs/architecture/OCBRAIN_K4_2_COGNITIVE_FRONTEND_ARCHITECTURE_AUTHORITATIVE.md
        §1  (Top-Level Specification — "Full public surface, fixed at
             three: interpret(), plan(), compile()."; the single seam
             ExecutionPlan -> Plan Compilation -> WorkflowDefinition ->
             Kernel execution)
    docs/architecture/OCBRAIN_K4_3_IMPLEMENTATION_TRANSITION.md
        Packet 06 — Plan Compilation (module, dependencies, scope,
        explicitly-forbidden list, completion criteria)

Scope (from the Packet 06 spec):
    compile(plan: ExecutionPlan) -> CompilationResult, the third and
    final public Cognitive Front-End entrypoint. Maps ExecutionPlan
    steps onto WorkflowDefinition nodes/edges and evaluates a governance
    gate (action_type="plan_compile") before ever producing a
    WorkflowDefinition. This is the single seam between reasoning
    (Cognitive Front-End) and execution (Kernel) — nothing on either
    side of this module is this packet's concern.

Explicitly forbidden (K4 §16, Packet 06 spec, Evolution Directive):
    - Reasoning ("execution never plans"; compilation does not re-plan,
      re-sequence, or re-decompose what Planner already produced)
    - Capability invocation (no AdapterRuntime call of any kind)
    - Capability *selection* (choosing which concrete adapter satisfies
      a capability_type) — reserved exclusively for the future
      Cognitive Runtime (C-MoE); see _compile_step()
    - Memory writes beyond governance's own audit trail

Explicitly NOT in scope (later packets / future work):
    - WorkflowRuntime execution of the produced WorkflowDefinition
    - SupervisorWorker's handling of an ESCALATE/REJECT outcome, or
      resubmission of a revised plan (Packet 08)
    - Reflection / evaluation of a compiled plan (Packet 07)
    - Resolving capability_type to a concrete registered WorkerRegistry
      entry (future C-MoE; no such resolution mechanism exists anywhere
      in this repository today)
"""
from __future__ import annotations

import dataclasses
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.cognitive.content_anchor import (
    ContentAnchorAssessment,
    governance_metadata as content_anchor_governance_metadata,
)
from core.cognitive.planner import ClarificationPolicy, ExecutionPlan, PlanStep
from core.events.event_stream import EventStream, get_event_stream
from core.governance.governance_kernel import (
    GovernanceAction,
    GovernanceKernel,
    GovernanceResult,
    GovernanceVerdict,
    get_governance_kernel,
)
from core.observability.tracer import get_trace_id
from core.workflow.definition import (
    RetryPolicy,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)

_COMPILER_ID = "PlanCompiler"


class CompilationStatus:
    """Status values for CompilationResult.

    Mirrors PlannerStatus's established shape (core/cognitive/planner.py)
    one level down the pipeline: a structural precheck outcome distinct
    from the two possible governance verdicts that can also prevent a
    WorkflowDefinition from being produced.
    """

    COMPILED = "compiled"
    REJECTED_PRECHECK = "rejected_precheck"
    REJECTED = "rejected"
    ESCALATED = "escalated"


@dataclass
class CompilationResult:
    """Output of compile().

    K4.2 §1's frozen public surface names the entrypoint
    ``compile(plan) -> WorkflowDefinition``, but — exactly as K4.2.5
    already formalized K4 §5's illustrative ``plan(goal) -> ExecutionPlan``
    into the real ``plan(request) -> PlannerResult`` — that signature is
    illustrative, not literal: REJECT and ESCALATE governance verdicts,
    and a failed structural precheck, must all be expressible without
    raising and without a WorkflowDefinition ever existing. This class
    is that formalization, mirroring PlannerResult's shape one seam
    later in the pipeline.

    Fields:
        status: one of CompilationStatus's four values.
        workflow_definition: populated only when status == "compiled".
        governance_result: populated only when status is "rejected" or
            "escalated" — i.e. governance actually ran and returned a
            verdict. Always None for "rejected_precheck", which never
            reaches governance (K4 §16's goal-reference / structural
            checks are Plan Compiler's own invariant, not a
            GovernanceVerdict).
        precheck_errors: populated only when status == "rejected_precheck".
            Either the structural precheck's own findings, or (in the
            defensive fallback case) the underlying
            WorkflowDefinition.validate() errors.
    """

    status: str = CompilationStatus.COMPILED
    workflow_definition: Optional[WorkflowDefinition] = None
    governance_result: Optional[GovernanceResult] = None
    precheck_errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


def _type_name(value: Any) -> str:
    """Type name only -- never repr() or str() of caller-supplied data."""
    try:
        return type(value).__name__
    except Exception:
        return "<unknown type>"


def _validate_plan_structure(plan: ExecutionPlan) -> List[str]:
    """Structural precheck, run before governance is ever consulted.

    K4 §16: "Every plan has a goal ... Enforced structurally:
    ExecutionPlan.goal_id is non-optional; Plan Compiler refuses a plan
    with no goal reference." That is the one structural rule the
    architecture names explicitly.

    The other two checks below are not separately cited in the
    architecture text — they are implementation judgment, documented
    here rather than silently assumed, because they are the minimum
    precondition for *any* WorkflowDefinition this module produces to
    satisfy WorkflowDefinition's own, already-existing .validate():
    an entry_node cannot be derived from zero steps, and node identity
    is undefined if two steps share a step_id. Both are exactly what
    this packet's own completion criterion — "produces a valid
    WorkflowDefinition" — already requires; neither is reasoning about
    plan *content*, only about whether compilation can be attempted at
    all.
    """
    # DEBT-046 (owner decisions D1-D9): this function is total over any
    # object -- it never raises and never calls repr() on caller data. It
    # implements the normative algorithm of the DEBT-046 acceptance
    # criteria (A3): a closed, deterministic order, at most one diagnostic
    # per item. The three pre-existing messages are preserved byte for byte.
    if not isinstance(plan, ExecutionPlan):
        return [f"ExecutionPlan must be an ExecutionPlan, received {_type_name(plan)}"]
    errors: List[str] = []

    # goal_id: a falsy value keeps today's message so inputs rejected
    # before are rejected identically.
    goal_id = plan.goal_id
    try:
        goal_falsy = not goal_id
    except Exception:  # ambiguous truthiness (e.g. array-likes): not a str
        errors.append(
            f"ExecutionPlan.goal_id must be a str, received {_type_name(goal_id)}"
        )
    else:
        if goal_falsy:
            errors.append(
                "ExecutionPlan.goal_id is required (K4 \u00a716: "
                "\"every plan has a goal\")"
            )
        elif not isinstance(goal_id, str):
            errors.append(
                f"ExecutionPlan.goal_id must be a str, received {_type_name(goal_id)}"
            )
        elif not str.strip(goal_id):
            errors.append("ExecutionPlan.goal_id must not be blank")

    steps = plan.steps
    if not isinstance(steps, list):
        # Container invalid: nothing is iterated, no emptiness or
        # duplicate check (tuples are rejected on purpose).
        errors.append(
            f"ExecutionPlan.steps must be a list, received {_type_name(steps)}"
        )
        return errors
    if not steps:
        errors.append(
            "ExecutionPlan.steps must be non-empty — an entry_node "
            "cannot be derived from zero steps"
        )
        return errors

    # Members, in list order. Only ids that are str, non-blank and
    # hashable are eligible for duplicate detection.
    eligible: List[str] = []
    for index, step in enumerate(steps):
        if not isinstance(step, PlanStep):
            errors.append(
                f"ExecutionPlan.steps[{index}] must be a PlanStep, "
                f"received {_type_name(step)}"
            )
            continue
        step_id = step.step_id
        if not isinstance(step_id, str):
            errors.append(
                f"PlanStep.step_id at index {index} must be a str, "
                f"received {_type_name(step_id)}"
            )
        elif not str.strip(step_id):
            errors.append(f"PlanStep.step_id at index {index} must not be blank")
        else:
            try:
                hash(step_id)
            except TypeError:
                errors.append(
                    f"PlanStep.step_id at index {index} must be hashable"
                )
            else:
                eligible.append(step_id)

    # Duplicates last, over eligible ids only, one diagnostic per repeated
    # occurrence in the order encountered (existing behaviour).
    seen_ids: set = set()
    for step_id in eligible:
        if step_id in seen_ids:
            errors.append(f"Duplicate PlanStep.step_id: '{step_id}'")
        seen_ids.add(step_id)
    return errors


def _compile_step(step: PlanStep) -> WorkflowNode:
    """Maps one PlanStep onto one WorkflowNode.

    K4 §6: "PlanStep maps onto WorkflowNode roughly 1:1 (WorkflowNode is
    confirmed minimal: node_id, worker_type, config, retry_policy,
    error_branch — one worker per node)."

    worker_type is PlanStep.capability_type carried through unchanged,
    not resolved to a concrete registered WorkerRegistry entry. This is
    deliberate, not an oversight. PlanStep's own docstring
    (core/cognitive/planner.py) states that "which specific WorkerType
    executes a given capability_type is Compilation's job" — but
    resolving capability_type to a *specific* adapter is capability
    *selection*, which this packet's own "Explicitly forbidden" list and
    the Evolution Directive reserve exclusively for the future Cognitive
    Runtime (C-MoE). No such resolution mechanism exists anywhere in the
    repository today: WorkerRegistry (core/runtime/worker_registry.py)
    is a static, explicit, composition-root-populated map with worker
    classes as values (PlannerWorker, MemoryCuratorWorker) — neither a
    capability_type is a registered worker_type, nor does any lookup
    table between the two exist. Carrying the label forward unchanged is
    the narrowest mechanical translation available: no ranking, no
    scoring, no choice among alternatives (Planner already committed to
    exactly one capability_type per step) — a structural rename, not
    reasoning or selection.

    This mapping is expected to evolve once the Cognitive Runtime
    (C-MoE) and a real WorkerRegistry resolution mechanism exist — at
    that point worker_type may need to become the resolved adapter
    identity rather than a raw capability_type passthrough. Until then,
    per the Architecture Freeze Principle, this is not something to
    pre-emptively redesign in anticipation of C-MoE; it changes only
    when C-MoE's own architecture is specified and actually lands.
    """
    return WorkflowNode(
        node_id=step.step_id,
        worker_type=step.capability_type,
        config={
            "description": step.description,
            "capability_type": step.capability_type,
        },
        retry_policy=RetryPolicy(),
        error_branch=step.error_branch or "",
    )


def _compile_workflow(plan: ExecutionPlan) -> WorkflowDefinition:
    """Builds the WorkflowDefinition for an already precheck-validated plan.

    K4 §6: ExecutionPlan.steps is ordered; edges here are exactly that
    order, carried forward unchanged. Planner's own _sequence() (Packet
    03 / K4.2.5) already committed to a specific sequence — K4 §16's
    "planning never executes" extends symmetrically to "compilation
    never re-plans": this function does not re-sequence, branch, or
    otherwise reason about the steps it is given, only translate them.

    K4 §6 is explicit that Plan Compiler's job is to reduce Planner's
    "richer reasoning (candidate alternatives, justification, confidence)
    down to the single concrete sequence... discarding or archiving (not
    executing) everything that didn't get selected." confidence is named
    there specifically as something to discard, not carry forward — so,
    unlike execution_plan_id and goal_id (pure identity/provenance, not
    reasoning about the plan's content), it is deliberately left out of
    metadata below. Do not add it back without re-reading K4 §6.

    Precondition: plan has already passed _validate_plan_structure()
    (non-empty steps, unique step_ids) — callers must not call this
    directly on unvalidated input.
    """
    nodes = [_compile_step(step) for step in plan.steps]
    edges = [
        WorkflowEdge(
            from_node=plan.steps[i].step_id,
            to_node=plan.steps[i + 1].step_id,
        )
        for i in range(len(plan.steps) - 1)
    ]
    return WorkflowDefinition(
        workflow_id=plan.resource_id,
        name=f"plan:{plan.goal_id}",
        nodes=nodes,
        edges=edges,
        entry_node=plan.steps[0].step_id,
        metadata={
            "execution_plan_id": plan.resource_id,
            "goal_id": plan.goal_id,
        },
        # Kernel Blocker A resolution (ADR-KERNEL-01): threaded through
        # unchanged, not independently generated -- see WorkflowDefinition's
        # own docstring and Goal.root_operation_id for the full chain.
        root_operation_id=plan.root_operation_id,
        # DEBT-020 (2026-09-06): threaded through unchanged, same pattern
        # as root_operation_id above -- previously discarded here (plan
        # had no field to carry it and this call never referenced it),
        # which is exactly why WorkflowRuntime had nothing to check
        # completion against. See WorkflowDefinition's own docstring.
        constraints=plan.constraints,
    )


async def compile(  # noqa: A001 — name is frozen by K4.2 §1's public surface
    plan: ExecutionPlan,
    *,
    event_stream: Optional[EventStream] = None,
    governance: Optional[GovernanceKernel] = None,
    clarification_policy: Optional[ClarificationPolicy] = None,
    clarification_attempt: int = 0,
    content_anchor: Optional[ContentAnchorAssessment] = None,
) -> CompilationResult:
    """Plan Compiler's top-level entry point: ExecutionPlan -> CompilationResult.

    This is the third of the three public Cognitive Front-End entrypoints
    (K4.2 §1: interpret(), plan(), compile()) and the single seam through
    which the Front-End's reasoning can ever have a real-world effect
    (K4.2 §1/§6).

    Sequence:
        1. Structural precheck (K4 §16) — no goal_id, no steps, or
           duplicate step_ids short-circuits before governance is ever
           consulted, mirroring how Planner's own rejected_precheck path
           (core/cognitive/planner.py) short-circuits before decomposition.
        2. Governance gate (K4 §15) — constructs
           GovernanceAction(action_type="plan_compile", metadata={...})
           and calls GovernanceKernel.evaluate_action(). This reuses the
           exact, already-proven AbstractCognitiveWorker.execute() pattern
           (core/workers/base.py) rather than introducing a new
           governance mechanism: REJECT and ESCALATE both short-circuit,
           both emit cognitive.plan_rejected (K4 §12 — the same event
           name covers both verdicts at this gate), and no
           WorkflowDefinition is ever produced for either. Passing
           "confidence" in the action metadata is what lets
           OrchestrationGovernor's existing ClarificationPolicy rule
           (built in Packet 03 / K4.2.5 specifically for this later
           gate — see k4_2_5_completion_report.md and K4.2 §2) actually
           fire: below clarification_policy.confidence_threshold escalates
           while clarification_attempt < max_escalations, and rejects
           once the bound is reached — the same bounded-retry mechanics
           already reviewed and tested for Planner's own worker_type
           check, applied here to the plan as a whole. Also passes
           "general_purpose_only" (ADR-K4.2-H-13, added 2026-08-20): when
           every step's only candidate was the general-purpose fallback,
           there is no specific alternative anywhere in the plan for
           clarification to actually resolve, and OrchestrationGovernor
           exempts the action from escalation on that basis regardless of
           how low plan.confidence is.
        3. Compilation (K4 §6) — only reached on GovernanceVerdict.APPROVE.
           Maps steps to nodes/edges (_compile_workflow), defensively
           re-validates the result via WorkflowDefinition's own
           .validate() (structurally unreachable given step 1's checks,
           except for a dangling error_branch reference), and emits
           cognitive.plan_compiled (K4 §12) on success.

    content_anchor (ADR-KERNEL-07, PROPOSED; additive, keyword-only, default
    None => behavior byte-identical to before): the pre-plan
    creative-content-anchor observation. It is carried into this method's
    EXISTING governance action under its own metadata keys and evaluated by the
    existing OrchestrationGovernor alongside ClarificationPolicy. This adds no
    new gate and no new governance boundary (K4.2: "no dedicated clarification
    gate"); an ESCALATE is returned exactly like any other.

    clarification_attempt exists so a future caller (SupervisorWorker,
    Packet 08 — not built by this packet) can call compile() again for a
    revised plan with an incrementing attempt count, without Plan
    Compiler itself needing to hold any state across calls: this function
    is stateless by design (no hidden mutable state, per
    docs/architecture/PROJECT_INSTRUCTIONS.md's Forbidden Practices).

    Note on the name: `compile` shadows the Python builtin of the same
    name within this module's namespace. This is intentional, not an
    oversight — K4.2 §1 fixes the three public entrypoint names, and
    `compile` is not renameable. The builtin is not used anywhere in
    this module.

    operation_id (K4.2-H1 D8, ADR-K4.2-H-08): generated fresh on every
    call — compile() is the second of exactly two top-level
    cognitive-stage entrypoints (with plan()) that own operation_id
    generation. trace_id (get_trace_id(), core/observability/tracer.py)
    is the ambient request-scoped identifier, unchanged by this call.
    """
    event_stream = event_stream or get_event_stream()
    governance = governance or get_governance_kernel()
    clarification_policy = clarification_policy or ClarificationPolicy()
    operation_id = str(uuid.uuid4())
    trace_id = get_trace_id()

    structural_errors = _validate_plan_structure(plan)
    if structural_errors:
        return CompilationResult(
            status=CompilationStatus.REJECTED_PRECHECK,
            precheck_errors=structural_errors,
        )

    action = GovernanceAction(
        action_type="plan_compile",
        worker_id=_COMPILER_ID,
        description=(
            f"Compile ExecutionPlan {plan.resource_id} "
            f"({len(plan.steps)} step(s)) for goal {plan.goal_id}"
        ),
        metadata={
            "goal_id": plan.goal_id,
            "confidence": plan.confidence,
            "general_purpose_only": plan.general_purpose_only,
            "step_count": len(plan.steps),
            "confidence_threshold": clarification_policy.confidence_threshold,
            "clarification_attempt": clarification_attempt,
            "max_escalations": clarification_policy.max_escalations,
            # ADR-KERNEL-07 (PROPOSED, D-5 = Option C): the pre-plan
            # detector's observation, evaluated by the existing
            # OrchestrationGovernor at THIS boundary under its own keys.
            # Empty when content_anchor is None or abstained -> the
            # governor rule stays inert and behavior is unchanged.
            **content_anchor_governance_metadata(content_anchor),
        },
    )
    gov_result = governance.evaluate_action(action)

    if gov_result.verdict in (GovernanceVerdict.REJECT, GovernanceVerdict.ESCALATE):
        await event_stream.append(
            event_type="cognitive.plan_rejected",
            source=_COMPILER_ID,
            payload={
                "trace_id": trace_id,
                "operation_id": operation_id,
                "execution_plan_id": plan.resource_id,
                "goal_id": plan.goal_id,
                "verdict": gov_result.verdict.value,
                "reason": gov_result.reason,
                "governor": gov_result.governor,
                **(
                    {"content_anchor_score": content_anchor.score}
                    if content_anchor_governance_metadata(content_anchor)
                    else {}
                ),
            },
        )
        status = (
            CompilationStatus.REJECTED
            if gov_result.verdict == GovernanceVerdict.REJECT
            else CompilationStatus.ESCALATED
        )
        return CompilationResult(status=status, governance_result=gov_result)

    workflow_definition = _compile_workflow(plan)
    validation_errors = workflow_definition.validate()
    if validation_errors:
        # Defensive fallback (Elite Engineering Execution Mode §20.4):
        # structurally unreachable given _validate_plan_structure's own
        # preconditions, except for a dangling error_branch reference (a
        # step_id an error_branch points to that is not present in this
        # plan's own steps). Surfaced the same way any other structural
        # defect is here, rather than silently returning a
        # WorkflowDefinition that WorkflowRuntime would later reject on
        # its own with less context.
        return CompilationResult(
            status=CompilationStatus.REJECTED_PRECHECK,
            precheck_errors=validation_errors,
        )

    await event_stream.append(
        event_type="cognitive.plan_compiled",
        source=_COMPILER_ID,
        payload={
            "trace_id": trace_id,
            "operation_id": operation_id,
            "root_operation_id": workflow_definition.root_operation_id,
            "execution_plan_id": plan.resource_id,
            "workflow_id": workflow_definition.workflow_id,
            "goal_id": plan.goal_id,
            "node_count": len(workflow_definition.nodes),
        },
    )
    return CompilationResult(
        status=CompilationStatus.COMPILED,
        workflow_definition=workflow_definition,
    )
