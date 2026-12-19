<!-- Provenance note (not part of the quoted text): this is the Mandatory Amendment exactly as supplied by the owner in the first message of the source session, preserved for handoff purposes (handoff.md section 2). The first message also carried PROJECT_INSTRUCTIONS.md (already in the repository root) and a preferences field that held a credential; the credential is deliberately omitted. The "integration mission" that this amendment supplements was NOT supplied in the session and is UNKNOWN. The quoted text begins at the next line and ends at the last line of this file. -->

# Mandatory Amendment — Additional Proof Obligations for Verification / CER Integration

This amendment supplements the integration mission. It does not change any accepted decision, expand implementation authorization or supersede the governing architecture.

## 1. Preserve the exact Verification decision register

In addition to Q1–Q6, explicitly reconcile:

- D1–D10: verify the exact ratified wording and preserve their accepted status. Do not reopen them without a specific contradiction or new authoritative evidence.
- ODI-3C-B-01: scope assignment.
- ODI-3C-B-02: lifecycle FAILED ownership.
- ODI-3C-B-03: contract/type names.

The three ODI items remain open unless an authoritative owner decision proves otherwise.

### D6 is a special control

Preserve the accepted wording:

> A crash is recorded on two independent axes, kept distinguishable: lifecycle/execution FAILED and epistemic result UNVERIFIABLE.

Do not silently strengthen this to mean that D6 mandates independently typed objects, separate database tables, indexes or a query API.

Those are separate design questions.

The earlier phrase "independently typed and queryable" must not be presented as the accepted D6 wording unless an authoritative ratification record establishes that exact wording.

### Q4-b must retain all five questions

Do not collapse the following into a generic failure-handling question:

1. **Q4-b1 — Trigger:** What event or failure condition triggers D6's paired lifecycle and epistemic recording? Establish whether it applies only to a verifier crash or to additional execution-failure causes.
2. **Q4-b2 — Scope and terminality:** At which execution scope did the failure occur? Is it terminal at that scope? What happens to an enclosing verification when a lower-level attempt fails and recovery remains possible?
3. **Q4-b3 — Outcome and recording policies:** Which semantic outcome is allowed, and separately, what lifecycle or activity record must be persisted? Do not mechanically map D7 alternatives onto lifecycle recording.
4. **Q4-b4 — TOOL_FAILURE:** What exactly constitutes a tool failure in this system? Trace the real tool/capability boundaries and existing failure taxonomy. Do not invent an equivalence between a runtime error code and a Verification cause.
5. **Q4-b5 — Silent failure detection:** Who or what detects an abnormal verifier termination when the verifier itself produces no result? Establish whether an independent observer exists, what it can actually observe, who persists the record and what happens when persistence also fails.

For every question, show the source text, current code behavior, available alternatives, consequences, dependencies and exact owner decision required.

Keep Q4-a through Q4-i and the separate Q4-b1 through Q4-b5 labels distinct. Do not use one document's question numbering as another document's numbering.

### Additional Verification obligations

Explicitly inspect:

- Multiple failure causes in a single attempt.
- Whether result contracts can preserve more than one cause.
- Whether a primary cause is selected or causes accumulate.
- The relationship between criterion-level and verification-level failure records.
- The authoritative writer for each failure occurrence.
- Whether an event-store outage can overwrite or conceal the original error.
- Late results arriving after cancellation, deadlines or retry.
- Recovery and retry without overwriting historical attempts.
- Whether a later result is allowed to govern the original target.
- The difference between no result, no assessment, a non-conclusion and a never-requested verification.

Do not invent a precedence, aggregation, supersession or retry rule.

## 2. Resolve Verification architecture authority before porting

Inspect the complete architecture documents on the Verification branch:

- `verification-critic-evidence-system-architecture-v1.md`
- `verification-critic-evidence-system-architecture-v2-frozen.md`
- `verification-critic-evidence-system-architecture-v3-final.md`
- The compiled specification design proposal.
- The finding/critique design proposal.
- The VerificationMethod design proposal.
- The Phase 0 and Phase 1 reality/reconciliation reports.
- The Phase C semantic pipeline reconciliation.

Create a document-authority table with:

| Document/version | Status stated in document | Actual authority | Superseded sections | Still governing provisions | Unresolved conflicts |
|---|---|---|---|---|---|

Resolve the apparent version/status ambiguity. In particular, do not assume the latest filename automatically makes every section authoritative, or that a superseded document has no surviving provisions.

Read referenced sections even when a newer document says "unchanged" or points to another version.

Record stale cross-references, terminology collisions, contradictory freeze labels and any provision that is only an implementation proposal.

No contract may be ported on the strength of a proposed or superseded provision where the governing authority is unclear.

## 3. Reconcile the precise epistemic and trust types

Inspect the actual source definitions and consumers of:

- `AuthorityLevel` and `ProvenanceRecord` on current main.
- `ObservationAuthority` on the Verification branch.
- `ClaimOrigin` and claim dependency relationships.
- `AssumptionStatus`.
- Evidence reference/source quality.
- Ground-truth designation and elevation.
- `VerificationBasis`, `VerificationAssurance` and confidence.
- CER-generated findings and owner approval.

These are not automatically interchangeable concepts.

At minimum, establish the following boundaries:

1. `AuthorityLevel` is an instruction/security authority classification, not a general evidence-confidence or truth score.
2. `ObservationAuthority` describes the epistemic source of an observation; it must not be silently substituted for instruction authority.
3. `ClaimOrigin` records how a claim arose; it does not establish that the claim is true, supported or authoritative.
4. Reference quality is not proof of correctness, freshness or source authority.
5. Evidence integrity, provenance, relevance, scope and criterion binding are separate requirements.
6. Confidence is not assurance.
7. A model-generated CER finding remains GENERATED. Owner approval records an act; it does not retroactively transform the generated content into USER-authoritative source material.

Do not create another claim ledger or expand `AuthorityLevel` merely to accommodate Verification or CER.

Resolve the proposed mapping of the Pre-C-MoE claim classes against the existing contracts, ADR-KERNEL-06, ADR-KERNEL-08 and the G-08/D14 decision boundary.

Do not use a positive verification verdict as a substitute for proof of source authenticity or owner authority.

## 4. Add the missing Kernel recovery and identity reconciliation

Inspect the actual current-main status of:

- ADR-KERNEL-10 and its acceptance/implementation record.
- DEBT-028, including its D-4 recovery status.
- Any available local or remote DEBT-028 foundation branch.
- DEBT-015 and the identity/retry work.
- The current WorkflowRuntime checkpoint implementation.
- All production callers of `WorkflowRuntime.resume()`.

Maintain an explicit distinction between:

- **CER D4:** Goal snapshot retention and erasure decision.
- **DEBT-028 D-4:** Recovery-foundation decision/debt item.
- **ADR-KERNEL-10:** The accepted Kernel recovery-related contract and its actual implementation status.

These labels must never be treated as interchangeable merely because they contain the same letter or number.

For DEBT-028, establish whether the recovery foundation is implemented, accepted, wired and production-reachable. Do not describe a test-only or local foundation as an operational recovery feature.

For checkpoint/resume, distinguish:

1. Checkpoint writing.
2. Restoration of persisted state.
3. A production caller capable of initiating recovery.
4. Identity and concurrency protection.
5. Idempotency of external side effects.
6. Durable preservation of interrupted and retried attempts.

A successful unit test of `resume()` does not establish a production recovery path.

### Execution identity map

Trace the live data flow and persistence for:

`root_operation_id → execution_id → execution attempt → workflow instance/node → worker task → capability trace → event`.

Use the actual existing names and semantics. Do not assume that the chain above is implemented or that each relationship is one-to-one.

Report which links are persisted, which are merely generated, which survive retries, which survive process restart and which can be joined by a consumer.

Keep Verification-attempt identity distinct from OCBrain execution-attempt identity.

## 5. Complete the FZ-01 and failure-channel dependency

Read the complete FZ-01 and freeze-remediation owner decision record.

Explicitly verify:

- FZ-D1: the accepted public compatibility direction.
- FZ-D2: accepted stall/deadline and partial-output failure distinctions.
- The internal structured result and public `handle() -> str` compatibility boundary.
- The Orchestrator's handling of genuine node failure.
- `/query` response behavior after provider and workflow failure.
- Streaming error behavior, including whether error text can be emitted as ordinary answer content.
- Event recording and correlation when terminal-event persistence fails.
- The current FZ-01 issue/branch/PR state.

Do not treat a successful `WorkflowRuntime` failure result as proof that the Orchestrator or API reports failure correctly.

FZ-01 remains a separate Kernel workstream. Its implementation must be completed and verified before public production Verification results rely on that response path.

An inert, contract-only Verification port may have a different prerequisite set. State this distinction explicitly rather than describing every runtime blocker as a blocker to every contract file.

## 6. Add explicit local-first and dependency-direction constraints

Any future operational Verification implementation must preserve OCBrain's local-first operating model.

- No mandatory cloud AI provider.
- No paid external model dependency.
- Deterministic, directly checkable verification methods take priority.
- A local model may assist with interpretation or candidate generation only within an accepted contract.
- Model output must not become evidence, a verdict or authority merely because it was generated.
- External AI or expert services remain optional and governed; they cannot be a required path for core Verification correctness.

Define and test import/dependency direction.

Verification must not create circular dependencies with:

- Orchestrator.
- WorkflowRuntime or ExecutionRuntime.
- GovernanceKernel.
- Memory/context.
- CER.
- C-MoE.
- Eval Lab.

Identify the minimal public interface needed by downstream consumers.

C-MoE may consume Verification through accepted public contracts. Verification must not depend on C-MoE internals or become its owned subsystem.

CER may submit typed challenges and recommendations, but cannot produce or override Verification verdicts.

## 7. Strengthen the Pre-C-MoE work-package reconciliation

For WP-00:

- The existing read-only study brief requires a separate explicit owner GO.
- The approval of the brief did not authorize its execution.
- If a GO is later given, perform Stage A baseline/ancestry determination first.
- Stop at the specified owner checkpoint before Stage B.
- Do not proceed to implementation automatically after the study.

The WP-00 discrepancy is between claims about the learning/promotion path and the CER bibliography's non-parametric-learning statement. Identify every evaluator by its exact path and symbol. Do not confuse:

- `core/workers/evaluator.py`
- `core/learning/evaluator.py`
- The independent `eval_lab` workstream.

For WP-01, explicitly compare the roadmap's evaluation design with CER Deliverable H and the separate Eval Lab decisions/ADRs. A similarity metric or evaluator score is not, by itself, correctness evidence.

For WP-02.A, prevent multiple competing Goal identity, versioning, ancestry and mutation systems. Reconcile existing Goal/ExecutionPlan and C-MoE proposals with CER revision concepts and the relevant D4/D5/D6/D10 decisions.

For WP-02.B, inspect current Goal Constraint contracts, ADR-KERNEL-04 and Verification. Do not confuse execution completion or constraint satisfaction with independent semantic verification.

For WP-02.C, preserve existing provenance and trust contracts and do not create a second claim ledger.

For WP-03, inspect each sub-package independently. Approval, authentication, authorization, conditional append, resume, action receipts and side-effect idempotency are not one contract.

For WP-04, inventory all relevant data representations, including active memory, L4 archives, ContextMemory turns, L1 stores/indexes, exports, derived records and future training material. Verify current code, including post-pin fixes, rather than relying on the historical retention audit.

For WP-05, reconcile the capability-development proposal with the Evolution Directive, V2 §3.4, D2 and candidate 11. Do not build a parallel promotion or self-modification mechanism.

Do not start an unreconciled work package simply because it appears in the roadmap.

## 8. Separate blocker classes and define partial progress

Every blocker must be assigned to one of these categories:

**A. Contract-port blocker**
Prevents a specific existing contract or dependency-closed set of contracts from safely entering main.

**B. Verification semantic blocker**
Prevents a 3C-B contract or behavior from being defined without an owner decision.

**C. Operational-engine blocker**
Prevents a real verifier from executing correctly and producing a trustworthy, durable result.

**D. Public integration blocker**
Prevents the Orchestrator/API from exposing the result reliably.

**E. CER governance blocker**
Prevents a proposed CER contract or mapping from being accepted and implemented.

**F. Future roadmap blocker**
Prevents a particular Pre-C-MoE work package, but does not necessarily prevent the Verification contract foundation.

For every blocker report:

- Exact scope affected.
- Evidence and current status.
- Upstream dependency.
- Smallest safe unblocking action.
- Whether that action requires an owner decision.
- Whether unrelated work can proceed independently.
- Objective exit condition.

Do not block safe independent work unnecessarily. Equally, do not label work "unblocked" when only its code can be written but its authority, consumer or correctness requirements remain unresolved.

## 9. Strengthen the test and evidence plan

Before any later implementation:

1. Establish the current-main test baseline in the same environment intended for integration.
2. Run the existing Verification contract tests on their original branch and record exact SHA and environment.
3. Compare test coverage between pytest and the standard-library mirror. Do not count both runners as independent coverage.
4. Confirm the exact tests for each proposed port file.
5. Check import side effects and dependency boundaries.
6. Use negative tests and adversarial cases, not only positive construction/validation tests.
7. Test the package against current-main contracts, not only fixtures copied from the old branch.
8. After a future port, rerun both the relevant contract tests and the complete required mainline regression suite.
9. Compare baseline and candidate failure sets. Classify pre-existing, environmental, new and unexplained failures separately.
10. Run type checks, drift/ownership checks, CodeQL and platform-specific CI required by the repository.
11. Keep evidence tied to the exact commit SHA, command, environment and test output.

Do not claim a clean test result based on a historical handoff or a run from an unrelated SHA.

## 10. Branch and artifact integrity

The `docs/verification-3cb-evidence-snapshots-nov2026` branch is a documentary snapshot line, not a separate production implementation to merge.

Compare it to the underlying Verification branch and identify exactly what it adds. Verify the manifest and hashes before using any exported decision document as evidence.

Treat:

- `handoff.md` as a historical transfer record, not an authority.
- The old branch's `CURRENT_STATE.md` and `KNOWN_ISSUES.md` edits as potentially stale.
- Snapshot DOCX/Markdown files as documentary evidence, not code dependencies.
- Existing external Claude Docs as source documents whose revision and accessibility must be confirmed.

Do not copy the old handoff wholesale into main. It contains historical session details and credential-related history. Never expose or reproduce credentials, token values or authentication material.

Exhaust available pagination when inventorying relevant branches and PRs. If the API or connector does not expose the complete list, report the limitation rather than claiming the inventory is exhaustive.

## 11. Revised integration gate

A file-level port is eligible only when:

- Its architecture authority is established.
- Its decision dependencies are accepted or demonstrably irrelevant to that file.
- All imported contracts are available or included in the same dependency-closed port.
- It does not create a second Kernel, identity, provenance, Goal or authority model.
- Its tests are reproducible against the current-main baseline.
- Its import/dependency direction is compatible.
- It contains no stale handoff or status material.
- Its inclusion does not imply operational verification or a new freeze verdict.

A live Verification engine additionally requires the accepted 3C-B semantic decisions that govern its behavior, an identified execution/recording boundary, adequate identity and retry semantics, and a tested persistence/recovery contract.

Public production exposure additionally requires the separate failure-channel and API prerequisites.

A later C-MoE consumer requires the accepted Verification public interface and its own separately authorized C-MoE implementation scope.

**Final rule:** The integration report must state separately whether the following are ready:

1. Contract-only port.
2. Completion of 3C-B contract semantics.
3. Operational Verification engine.
4. Kernel/runtime invocation.
5. Public API exposure.
6. CER integration.
7. Pre-C-MoE roadmap implementation.
8. C-MoE consumption.

Never use one readiness verdict to imply that all eight are ready.

This amendment remains read-only. It authorizes no branch, file, test, issue, PR, commit, push or merge operation.
