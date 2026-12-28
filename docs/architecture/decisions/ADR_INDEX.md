# OCBrain — Architecture Decision Records Index

**Purpose:** Central index of all Architecture Decision Records (ADRs) for the OCBrain kernel.
**Last synchronized:** Dec 10, 2026, ADR-KERNEL-10: accepted by the owner and IMPLEMENTED (promoted to `main` by PR #114, merge `be7519a`); decisions D-1 to D-5 accepted and the D-3 wording confirmed; status IMPLEMENTED, not FINAL (no finalization criteria are defined); DEBT-028 stays OPEN (D-4). Prior sync **Last synchronized:** Nov 2, 2026, ADR-KERNEL-08: the owner's explicit acceptance (Nov 1, 2026, after PR #93 merged) of the delegated review of `live_citation_check.py` as satisfying §8.1 item 1 is recorded in ADR-KERNEL-08 §8.3; the chronology was verified against GitHub and 14 mislabelled "Oct 31" dates were corrected to Nov 1 (§8.3.6); status stays IMPLEMENTED, not FINAL (no finalization criteria are defined anywhere); CTX-AUTH-001b stays open. Prior sync **Last synchronized:** Nov 1, 2026, ADR-KERNEL-08 is IMPLEMENTED (promoted to `main` by PR #93, merge `b742e4a`, and re-verified there; not FINAL); CTX-AUTH-001b stays open. Prior sync **Last synchronized:** Oct 6, 2026, ADR-KERNEL-08 added and Approved (Moncif) -- rejects ADR-KERNEL-06 §8's authority grant after finding CTX-AUTH-002; not yet implemented on `main`; ADR-KERNEL-06 §§1-8 are unmodified and carry a reconsideration notice. Prior sync **Last synchronized:** Sept 16-17, 2026, ADR-CTX-01 added -- resolves the long-term-memory scoping design question from the CTX-SCOPE-001 re-audit (Context Engineering Security Audit). New `ADR-CTX-NN` series introduced for this audit's decisions, same rationale ADR-KERNEL-NN itself gave for its own series (no natural home in the K4.2-H-packet sequence). Prior sync Sept 16, 2026, ADR-KERNEL-06 (drafted as ADR-KERNEL-05; renumbered, see the ADR's numbering note) updated to Accepted, same session -- mechanism decided (Option A: verified citation against actual assembled context, fail-closed, authority inherited never inferred; Option C retained as escalation; Option B rejected). Design accepted; CTX-AUTH-001b itself explicitly still open pending implementation and adversarial tests -- see that ADR's own Status line. Prior sync Sept 16, 2026, ADR-KERNEL-05 added (DRAFT) -- Verifiable Hypothesis Provenance, CTX-AUTH-001b/DEBT-019, disposition ratified by Moncif in a Claude.ai chat session (containment/cap/score-order/role-marker heuristics do not establish authority; closure requires verifiable, non-model-asserted candidate-to-provenance attribution), mechanism left open at that point pending Moncif's decision (see ADR §7 as it stood then). Prior sync Sept 6, 2026, ADR-KERNEL-04 added -- resolves DEBT-020 (False completion), a Kernel v1.0 freeze blocker per Moncif's explicit classification decision. Prior sync Sept 5, 2026, ADR-KERNEL-03 added -- resolves DEBT-003 (Checkpoint/resume). Also closes the I7 question ADR-KERNEL-01 itself left open (whether `WorkflowNode` needs `root_operation_id` once nodes are independently persisted) -- answered no, confirmed rather than revisited; see that ADR's own in-place follow-up note. Prior sync Sept 5, 2026, ADR-KERNEL-02 added -- resolves DEBT-016 (Watchdog reconciliation). Same `ADR-KERNEL-NN` series as ADR-KERNEL-01, for the same reason (Kernel-completion-specific, no H-packet home). Prior sync Aug 29, 2026, ADR-KERNEL-01 added — resolves both Kernel v1.0 freeze blockers from `docs/studies/OCBRAIN_KERNEL_COMPLETION_CANONICAL_PLAN.md`. Neither blocker had moved for exactly one week (this index's own prior "Last synchronized" date of Aug 22 across three separate freeze-audit sessions is itself part of the evidence for that); both closed same-day once actually investigated. New numbering note: `ADR-KERNEL-NN` is a new, small series for Kernel-completion-specific decisions that are not part of the K4.2-H1/H2 packet sequence and predate any future K-numbered milestone naming, added here rather than forcing a K4.2-H-style number onto work with no H-packet home; prior sync Aug 22, 2026, K4.2-H2-D10 integration (H-10's entry description updated -- the full DRIFT-10..15 enforcement layer and CI wiring are now merged, not just the baseline this ADR originally recorded; see K4_2_H2_D10_COMPLETION_REPORT.md and the independent audit K4_2_H2_FINAL_INDEPENDENT_AUDIT.md); prior sync Aug 22, 2026 (K4.2-H2 integration: ADR-K4.2-H-03 and H-07 filled in — both were H2-scope placeholders as of the last sync; ADR-K4.2-H-10, H-11, H-12 added (all three written by the H2 parallel packets, promoted from DRAFT where the deferred question each one flagged is now resolved — see their own "Consequences"/"Decision" sections); ADR-K4.2-H-13 added (a live-debugging fix, not one of the four H2 parallel packets — see that ADR's own Author field); prior sync Aug 16, 2026 added ADR-K4.2-H-01 through ADR-K4.2-H-09, minus H-03/H-07 which are H2 scope)
---

## ADR Numbering Conventions

Two numbering conventions exist in this project:

1. **ADR-001 through ADR-008** — Embedded in `KERNEL_ARCHITECTURE_v1.0.md` §21, written during the K1.7–K1.11 Architecture Freeze. These are authoritative and frozen with the architecture spec.
2. **ADR-K2.x-NN** — Standalone files in this directory, written during K2 implementation phases.

Both conventions are valid. Embedded ADRs are part of the frozen spec; standalone ADRs document decisions made during implementation.

---

## Embedded ADRs (in KERNEL_ARCHITECTURE_v1.0.md §21)

| ADR | Title | Decision |
|---|---|---|
| ADR-001 | ExecutionContext replaces WorkerContext | `ExecutionContext` is the canonical execution parameter object. `WorkerContext` is deprecated. |
| ADR-002 | CapabilityAdapter as Protocol | `CapabilityAdapter` (now named `Adapter`) is a Protocol, not an ABC. Existing Provider classes satisfy it by shape. |
| ADR-003 | Workers are ephemeral | New Worker instance per `ExecutionRuntime.invoke()` call. No state persists across invocations. |
| ADR-004 | WorkflowRuntime owns retries | Retry logic at the workflow node level, not inside Workers or ExecutionRuntime. |
| ADR-005 | No automatic rollback | Failed workflows are marked FAILED; completed node results are preserved. No compensating actions. |
| ADR-006 | EventStream complements EventBus | EventStream provides durability/replay. EventBus provides low-latency in-process delivery. Both coexist. |
| ADR-007 | — | (See KERNEL_ARCHITECTURE_v1.0.md §21) |
| ADR-008 | — | (See KERNEL_ARCHITECTURE_v1.0.md §21) |

---

## Standalone ADRs

| ADR | Title | Status | File |
|---|---|---|---|
| ADR-K2.3-01 | Governance Ownership in Capability Runtime | Draft | `ADR_K2_3_01_GOVERNANCE_OWNERSHIP.md` |
| ADR-K2-EXT-01 | Extension over Modification | Accepted | `ADR_K2_EXT_01_EXTENSION_OVER_MODIFICATION.md` |
| ADR-K3.5-01 | Event Architecture — EventStream vs EventBus | Accepted | `ADR_K3_5_01_EVENT_ARCHITECTURE.md` |
| ADR-CTX-01 | Long-Term-Memory Scope-Keyed Storage (CTX-SCOPE-001) | Accepted | `ADR_CTX_01_LONG_TERM_MEMORY_SCOPE_STORAGE.md` |
| ADR-K4.2-H-01 | Layered Semantic Authority (K42-001 fix) | Accepted | `ADR_K4_2_H_01_LAYERED_SEMANTIC_AUTHORITY.md` |
| ADR-K4.2-H-02 | General-Purpose Capability Fallback (K42-002 fix) | Accepted | `ADR_K4_2_H_02_GENERAL_PURPOSE_FALLBACK.md` |
| ADR-K4.2-H-03 | Capability Discrimination — Registration-Order Tie-Break | Accepted | `ADR_K4_2_H_03_CAPABILITY_DISCRIMINATION.md` |
| ADR-K4.2-H-04 | Canonical CapabilityDiscoveryResult | Accepted | `ADR_K4_2_H_04_CAPABILITY_DISCOVERY_RESULT.md` |
| ADR-K4.2-H-05 | Unified Operation Recovery Budget | Accepted | `ADR_K4_2_H_05_UNIFIED_RECOVERY_BUDGET.md` |
| ADR-K4.2-H-06 | Learning Domain Contract — frozen for H1, K4.1-L reconciliation deferred | Accepted (as a deferral) | `ADR_K4_2_H_06_LEARNING_DOMAIN_DEFERRED.md` |
| ADR-K4.2-H-07 | Terminal Planner Impasse Diagnostic Closeout | Accepted (verification closeout — no code change) | `ADR_K4_2_H_07_TERMINAL_IMPASSE_CLOSEOUT.md` |
| ADR-K4.2-H-08 | Trace and Operation Identifier Semantics | Accepted | `ADR_K4_2_H_08_TRACE_AND_OPERATION_SEMANTICS.md` |
| ADR-K4.2-H-09 | Causal Provenance — derived_from vs. caused_by | Accepted | `ADR_K4_2_H_09_CAUSAL_PROVENANCE.md` |
| ADR-K4.2-H-10 | Architecture-Drift Verification Tooling (D10: baseline + full DRIFT-10..15 enforcement layer + CI wiring) | Accepted | `ADR_K4_2_H_10_DRIFT_TOOLING_RECORD.md` |
| ADR-K4.2-H-11 | Request Language Detection | Accepted | `ADR_K4_2_H_11_LANGUAGE_SUPPORT.md` |
| ADR-K4.2-H-12 | Tracking & Documentation Hardening — `IMPLEMENTATION_TRACKER.md` Disposition | Accepted (scope-extension question resolved at integration — see the ADR's §2 point 2 and `IMPLEMENTATION_TRACKER.md`'s own closing note) | `ADR_K4_2_H_12_TRACKING_HARDENING.md` |
| ADR-K4.2-H-13 | General-Purpose-Only Plans Exempt from ClarificationPolicy | Accepted | `ADR_K4_2_H_13_GENERAL_PURPOSE_CLARIFICATION_EXEMPTION.md` |
| ADR-KERNEL-01 | Root Operation Identity and ExecutionContext Migration Completion — resolves both Kernel v1.0 freeze blockers named in `docs/studies/OCBRAIN_KERNEL_COMPLETION_CANONICAL_PLAN.md` (Scope/identity linkage; ADR-001 vs. `WorkerContext`) | Accepted | `ADR_KERNEL_01_ROOT_OPERATION_IDENTITY_AND_EXECUTION_CONTEXT_MIGRATION.md` |
| ADR-KERNEL-02 | Watchdog Reconciliation (DEBT-016) — shared decision core (`watchdog_decision.py`) for the graph-aware and model-router-facing watchdogs; two pre-existing/self-introduced bugs found and fixed along the way | Accepted | `ADR_KERNEL_02_WATCHDOG_UNIFICATION.md` |
| ADR-KERNEL-03 | Checkpoint/Resume (DEBT-003) -- WorkflowRuntime durability via the existing EventStream WAL, resume() sharing execute()'s engine, a real traversal bug found and fixed along the way | Accepted | `ADR_KERNEL_03_CHECKPOINT_RESUME.md` |
| ADR-KERNEL-04 | False Completion Fix (DEBT-020), Kernel v1.0 freeze blocker per Moncif's explicit decision -- Constraint gets a checkable value, WorkflowRuntime checks it before confirming success, Orchestrator checks it before final response acceptance | Accepted | `ADR_KERNEL_04_FALSE_COMPLETION_FIX.md` |
| ADR-KERNEL-06 | Verifiable Hypothesis Provenance (CTX-AUTH-001b / DEBT-019) -- Option A (verified citation) selected, fail-closed, authority inherited never inferred; Option C retained as escalation path, Option B rejected. Design accepted; CTX-AUTH-001b itself stays open until implemented | Accepted (mechanism decided; implementation pending -- see ADR §7); §8's authority-grant mechanism rejected/superseded by ADR-KERNEL-08 (Approved); other §8 elements per ADR-KERNEL-08 §3 (several retained) -- see the notice above ADR-KERNEL-06 §1 | `ADR_KERNEL_06_VERIFIABLE_HYPOTHESIS_PROVENANCE.md` |
| ADR-KERNEL-07 | Creative Content-Anchor Detector -- first narrow, experimental slice toward intent sufficiency (NOT intent sufficiency). D-5 resolved as Option C by Moncif (2026-09-29): a pure, non-governing pre-plan detector whose result is carried through `plan()` to the EXISTING Plan Compilation gate, where the existing OrchestrationGovernor evaluates it alongside ClarificationPolicy; no new gate, K4.2's "no dedicated clarification gate" preserved; ESCALATE surfaces a specific question + the interpreted plan. Flag-gated, default off. D-1/D-2 PROPOSED, D-3/D-4 DEFERRED (explicit acceptance pending); live draft-plan behavior OBSERVED for one model (llama3: run 0 n=11 plus a pre-registered 3-run batch; C1 FAIL — a rare single-step plan), disposition pending | PROPOSED (D-5 resolved; merged to `main` behind a default-off flag; the merge is not an acceptance of this ADR) | `ADR_KERNEL_07_CREATIVE_CONTENT_ANCHOR_DETECTOR.md` |
| ADR-KERNEL-08 | Reject Content-Corroboration Authority; Reopen CTX-AUTH-001b -- rejects ADR-KERNEL-06 §8's authority grant (finding CTX-AUTH-002): a model-authored hypothesis carries no per-instance authority; source-verified, content-grounded and authority are separate facts | Implemented (Nov 1, 2026; approved Oct 6 by Moncif; promoted to `main` by PR #93, merge `b742e4a`, and re-verified there; §8.1 item 1 accepted by the owner Nov 1, 2026); not Final (no finalization criteria are defined) | `ADR_KERNEL_08_REJECT_CONTENT_CORROBORATION_AUTHORITY.md` |
| ADR-KERNEL-09 | Control-Plane Authorization through the GovernanceKernel -- a default-deny `control.*` governor, an explicit principal, one authorization service called before any side effect, and a durable decision record; closes the authenticated-but-unauthorized gap in DEBT-025 | **Proposed** (Nov 2026; owner decision of Nov 2, 2026 made it a mandatory follow-up; not accepted, not implemented; DEBT-025 stays OPEN) | `ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` |
| ADR-KERNEL-10 | Workflow Instance Single-Flight Claim -- a reject-fast claim on `instance_id` taken by `execute()` and `resume()`; its scope is an explicit deployment setting (`process`, the default, or `host` with a durable SQLite lease stored in the EventStream's own database, with atomic fenced writes); addresses the DEBT-028 race at the deployment boundary | Implemented (Dec 10, 2026; decisions D-1 to D-5 accepted by Moncif, D-3 wording confirmed; promoted to `main` by PR #114, merge `be7519a`); not Final (no finalization criteria are defined); DEBT-028 stays OPEN (D-4) | `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` |

*H-13 note: not one of H2's four parallel packets (D3/D7/D11/D12) — a live-debugging fix for a pre-existing, pre-H2 bug (ClarificationPolicy's unconditional 0.5 threshold escalating essentially any request, since the sole registered capability is general-purpose and its own description rarely overlaps lexically with a real request). See the ADR's own Context section.*

---

## Recommended Future ADRs

- A future ADR performing the actual K4.1-L reconciliation pass ADR-K4.2-H-06 explicitly defers (see `KNOWN_ISSUES.md` DEBT-011) — required before K4.2.6+ (Shared ValidationGate and Learning Wiring).
- A future ADR for wiring `RawRequest.detected_language` (ADR-K4.2-H-11) into capability-matching, if that's ever wanted — explicitly out of scope for H-11 itself, per its own Context section and `docs/architecture/h2_packet_ownership.json`'s D11 coordination note.

---

*Update this index when new ADRs are created.*
