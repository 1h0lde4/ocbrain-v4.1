# OCBrain Verification and CER Integration Review: Diagnostic and Decision Inputs (Batches 1–3)

2026-12-17 · Claude review session (the Doc's byline holds a date chip and an author mention, rendered here as text)

None of the eight readiness items is established as ready: four are blocked by named code gaps or open owner decisions, three are not established, and the roadmap item is unreconciled. This read-only diagnostic is pinned to main `18db156` and Verification branch `3ba858a`. It records no owner decision and authorizes no implementation, branch, commit, merge or ratification.

## 1. Scope, authority and evidence legend

This document consolidates Batches 1–3 of the review under the Mandatory Amendment (Additional Proof Obligations for Verification / CER Integration). It is a diagnostic and decision-input record, not an architecture proposal. Options listed come from the cited source documents and are not recommendations.

Nothing in the repository was executed: no tests, no imports, no runtime probes. The only commands run were Git reads, one SHA-256 manifest check and AST docstring extraction. Test baselines (amendment §9) are not yet established.

| Tag | Meaning |
| --- | --- |
| SRC | Source read by me at the stated commit and line; not executed |
| CMD | Command I executed (Git read, sha256sum, AST extraction); output observed |
| DOC | Claim made by a repository document or Claude Doc revision; not a code fact |
| BRIEF | Claim by the Q4-b brief rev 19, audited by its author on an older main |
| RV | Probe executed by the independent review session on older mains; not re-run by me |
| PRIOR | Carried from earlier sessions or project notes; not re-read here |

Status words are PROPOSED, ACCEPTED, IMPLEMENTED, VERIFIED, DEFERRED, REJECTED, BLOCKED, UNKNOWN and OPEN. IMPLEMENTED is not VERIFIED, and neither is CLOSED. VERIFIED appears only where I confirmed by executing a command.

## 2. Interim readiness of the eight items

Each item is judged separately; no verdict implies another. Classes A to F follow amendment §8 and are used in the blocker register (§15).

| # | Item | Interim status | Class | Basis |
| --- | --- | --- | --- | --- |
| 1 | Contract-only port | NOT ESTABLISHED | A | `core/verification` is a leaf package: 28 files, no imports outside the package (SRC). Not established: the branch is 469 commits behind main, no test has run against main, v2/v3 authority is unresolved (§5), name collisions are unreviewed (§11). |
| 2 | 3C-B contract semantics | BLOCKED | B | ODI-3C-B-01, -02 and -03 are open (§6); Q4-b1 to Q4-b5 are undecided (§7). |
| 3 | Operational Verification engine | BLOCKED | C | No verifier runs on any route; identity binding, retry, late-result and silent-crash semantics are undefined (§8, §9). |
| 4 | Kernel/runtime invocation | BLOCKED | C | `WorkflowRuntime.resume()` has no non-test caller; ADR-KERNEL-10 D-4 keeps DEBT-028 OPEN (§10). |
| 5 | Public API exposure | BLOCKED | D | FZ-01 is OPEN on main; increment 1 is on an unmerged branch and not independently verified (§10). |
| 6 | CER integration | NOT ESTABLISHED | E | D14 is deferred; D1, D5 and D8 are open; D15 and D16 ratify names and a hook only, with no code (§13). |
| 7 | Pre-C-MoE roadmap implementation | NOT RECONCILED | F | WP-00 needs a separate explicit owner GO; the roadmap text was not available to this review (§17). |
| 8 | C-MoE consumption | NOT ESTABLISHED | F | Depends on items 1 to 3 and on a separately authorized C-MoE scope. |

## 3. Evidence base and limits

Every statement is tied to one of these commits.

| Ref | Commit | Date | Role |
| --- | --- | --- | --- |
| `main` | `18db156fda4e6f76b8ff1cc63d4b175bf782d90e` | 2026-12-14 | Integration baseline; merge of PR #143 |
| `feature/verification-critic-evidence-phase-c` | `3ba858a2f4e14a5f898146c9eceb1badcd4a9a28` | 2026-10-26 | Verification branch; unmerged; 61 ahead, 469 behind main; merge-base `5954e4467528359eaed4a188afaedf2e72118cd8` |
| Code commit on that branch | `fe338edc84a2f0b10358af2d310f62e0ae4c1f70` | — | The 9 later commits touch only docs, so code at `3ba858a` equals code at `fe338ed` (CMD) |
| `docs/verification-3cb-evidence-snapshots-nov2026` | `3146c647a4ba6af186f6c3931fe2cdb840054865` | 2026-11-09 | Verification tip plus one docs-only commit |
| `docs/q4b-independent-review-evidence-nov2026` | `be73c0730649c2f2569fc341a31f57565f8d3277` | 2026-12-09 | Independent review evidence; unmerged; 23 ahead, 86 behind main |
| `fix/fz-01-orchestrator-result-channel-dec2026` | `88666a3219d84413a10b5ac80ae606dac7541a73` | — | FZ-01 increment 1; 3 commits not in main |
| `docs/adr-kernel-10-owner-acceptance-dec2026` | `b5951393283d7718d1dc69d20d9e6ebde79951ea` | — | Contained in main (PR #135) |
| `ef1351f`, `566b770`, `76b6514` | short SHAs pinned by earlier studies | — | All three are ancestors of main; none is in the Verification branch (CMD) |

The remote is public. `git ls-remote` listed 175 branches, 3 tags and 140 pull-request head refs, so the ref inventory is exhaustive for Git. The GitHub API answered HTTP 403 (rate limit), so pull-request open, closed and merged state is unknown. PRs #114, #134, #135 and #143 are shown merged by their merge commits on main. No credentials were used, a blobless bare clone sat in scratch storage, and nothing was written to the repository.

Limits that apply throughout:

- Runtime statements are source reading (SRC) unless tagged RV. RV probes ran on mains `16d663a`, `ed3d141`, `2491ae4` and, for one finding-specific check, `5642362`; none ran on `18db156`.
- The external Docs behind the snapshots (revisions 28, 13 and 19) were not re-confirmed.
- The Pre-C-MoE roadmap text was not available to this review.
- Many documents were read at their headers only (§17).

## 4. Branch and artifact integrity

| Artifact | Verified facts | Use |
| --- | --- | --- |
| Snapshot branch | Tip `3146c64` is the Verification tip plus one docs-only commit. Ten files sit under `docs/architecture/verification-3cb-evidence-snapshots/`: `.gitattributes`, `MANIFEST.md`, `README.md`, `SHA256SUMS`, and three `.md` plus three `.docx` (`q2-q5-decision-pack.rev28`, `q4-queryable-non-conclusion-brief.rev13`, `q4b-trigger-boundary-of-d6.rev19`). `sha256sum -c SHA256SUMS` returned 6 of 6 OK and the sizes match `MANIFEST.md` (CMD). The manifest dates the export 2026-11-09 at Docs revisions 28, 13 and 19. | Documentary evidence only. The check proves the committed bytes match the committed hashes; it does not prove the external Docs still read the same. The README states these are analysis, not decisions, and the Q4-b snapshot was not validated at export. |
| Independent review branch | Tip `be73c07` is not in main. It changes 310 files against its merge-base with main, 309 of them under `docs/reviews/q4b-independent-review/`. It contains neither the Verification tip nor the snapshot tip. Its register `CONSOLIDATED_EVIDENCE_REGISTER_r9_1.md` is headed OPEN, NO PASS. | Independent evidence on Q4-b and identity. It is not an owner decision, and its probes were not re-run. It was missed in Batch 1. |
| Verification branch status files | `handoff.md` (203,716 B), `CURRENT_STATE.md` (145,751 B) and `KNOWN_ISSUES.md` (127,604 B) exist on the branch. | Historical transfer and status records that may be stale; not authorities. `handoff.md` was read only at lines matching D6 phrases. The amendment states it holds credential-related history, so nothing from it is reproduced. |

## 5. Document authority: Verification architecture

The three architecture files carry overlapping freeze labels, so no provision can be ported on the label alone. The table follows amendment §2.

| Document | Status it states | Authority established | Superseded sections | Still-governing provisions | Unresolved conflicts |
| --- | --- | --- | --- | --- | --- |
| `architecture-v1.md` (31,560 B) | Draft; not confirmed against a live pull; two provisional decisions (line 3) | Superseded by v2 in v2’s own header; survives through ratified D1 | Sections restated in v2 or v3 | §20 concepts, by D1 (Reading A, qualified) | None beyond version labels |
| `architecture-v2-frozen.md` (34,563 B) | “Frozen v1 Architecture. Ready for Phase C Contracts.” Supersedes v1; title says v1, filename says v2 (lines 3–4) | Stated freeze. No owner record of the freeze found in the files read: UNKNOWN | Parts that v3 restates | Parts v3 marks unchanged: architecture summary, ownership matrix, V1/V2 boundary (v2 §47); provisional EvaluatorWorker and DEBT-015 flags | Same status line as v3; all three titled v1 |
| `architecture-v3-final.md` (17,081 B) | Same status line; supersedes v2; adds eight topics and re-verifies v2 through audit tables; Final Output A reads ARCHITECTURE READY FOR PHASE C and “I’d treat this as the actual freeze” | Newest, but the freeze wording is an authoring-session statement: UNKNOWN as owner authority | v2 text it restates | Part 1 (new architecture); Part 2 defers to v2 for unchanged sections; code cites v3 Part 2 for the epistemic model | Cannot be read alone; status label repeats v2’s |
| Design proposals: compiled specification (7,292 B), finding/critique (9,793 B), VerificationMethod (14,944 B) | PROPOSED, Rev 2 for two, “not yet implemented”, 22 Sept 2026 | Proposals only | Not determined | None shown to govern | Headers say not implemented, yet `compiled_specification.py`, `finding.py`, `critique.py` and `method.py` exist on the branch: header stale or implementation differs, UNVERIFIED which |
| Phase 0 reality audit (8,761 B), Phase 1 contract reconciliation (9,564 B) | Dated 22 Sept 2026; no status line in the first 14 lines | UNKNOWN | Not determined | Not determined | Read at headers only |
| Phase C semantic pipeline reconciliation (72,413 B) | Header: “Reconciliation complete. Design ready for Phase 2 implementation” (Sept 7) | Section 10 governs: 3C-B design-blocked, D1–D10 ratified, ODI items open (2026-10-09 and later) | Header status; §10.5 branch position (52 ahead, 137 behind at `fe338ed`) | §10.2 rulings; §10.3 open items; §10.4 source-integrity addendum | Header contradicts §10. §10.4 says code citations of mission sections do not match the recovered master prompt |
| `verification-state-reconciliation-2026-10-09.md` (17,264 B); C-MoE Verification architecture study (24,452 B) | “Read-only audit plus documentation corrections”; “Research and architecture proposal only” | Report; proposal | Not determined | Not determined | Read at headers only |
| Snapshot Docs: Q2/Q5 pack rev 28, Q4 brief rev 13, Q4-b brief rev 19 | README: analysis, not decisions; Q4-b not validated at export | Evidence only | None | None | Docs revisions not re-confirmed |
| Review register r9.1 | OPEN, NO PASS | Evidence only; no owner decision | None | None | Probes ran on older mains |
| ADR-KERNEL-06, -08, -10 (main) | 06 ACCEPTED and IMPLEMENTED; 08 IMPLEMENTED, not FINAL; 10 IMPLEMENTED, owner-accepted 2026-12-10, not FINAL | Governing for their scope | 08 reopens 06 §8 | All three | CTX-AUTH-001b stays OPEN |

## 6. Verification decision register and label collisions

Section 10.2 of the Phase C reconciliation is headed “Batch 3C-B: design-blocked. Rulings” and opens: “Ratified architectural decisions only; no code, enum, placeholder or contract is authorized by them.” (line 296). The rows below are lines 300–309, quoted without change apart from quotation-mark typography. Their accepted status is preserved and none is reopened. A separate owner ratification record was not located.

| ID | Ratified wording |
| --- | --- |
| D1 | v1 §20 remains the authoritative semantic source for the concepts it explicitly describes (Reading A, qualified); absence of a restatement in v2/v3 is incomplete specification, not revocation; no invention of unspecified vocabularies, schemas, ownership or relationships. |
| D2 | `FAILED` is a process/outcome result status, not a `VerificationVerdict`; never added to it and never silently mapped to a canonical verdict; “a crash is `FAILED`” is a failure status, not a verdict; the `verification.failed` event is a separate use of the word; the status vocabulary is binary `VERIFIED`/`FAILED` unless recovered mission text explicitly contradicts. |
| D3 | Process/outcome results are per verification execution (siblings belonging to one `VerificationResult`); `VerificationFinding` stays the evidence layer; `CriterionResult` is not replaced. |
| D4 | `failure_control` (`CONTROLLABLE`/`UNCONTROLLABLE`/`MIXED`/`UNKNOWN`) is a field on the process/outcome result carrying the `FAILED` status; Verification owns and derives it from evidence; Governance/Supervisor may consume it but do not own it. |
| D5 | Recover the original mission text before implementation. Done: the master prompt was recovered and explicitly contradicts neither D1 nor D2. |
| D6 | A crash is recorded on two independent axes, kept distinguishable: lifecycle/execution `FAILED` and the epistemic result `UNVERIFIABLE`; not “crash = semantic `FAILED`”. |
| D7 | A not-assessable execution is never forced into semantic `FAILED`; it yields no semantic binary conclusion plus `UNVERIFIABLE`/`INSUFFICIENT_EVIDENCE`/`ESCALATE` as appropriate; execution/lifecycle failure is recorded separately. |
| D8 | `CriterionResult` is the immediate aggregation input to the process/outcome/coverage results; findings are upstream epistemic inputs; D3 stands. |
| D9 | `failure_control` is a field on the process/outcome result, derived from the evidence/finding chain; not a free assertion and not a Governance decision. Refines D4. |
| D10 | `CoverageResult` is a sibling of `ProcessVerificationResult` and `OutcomeVerificationResult`; all feed `VerificationResult`. |

D6 control. The amendment’s quotation omits “the” before “epistemic result” and the closing clause “not ‘crash = semantic FAILED’”; cite the register text above. D6 does not mandate independently typed objects, tables, indexes or a query API. The phrase “independently typed and queryable” appears only in a pre-ratification proposal and in analysis documents, and the Q4 brief rev 13 says it must not be attributed to D6 without a separate ratification record.

Open items (lines 313–316), quoted:

- **ODI-3C-B-01:** how a `CriterionResult` acquires process/outcome scope. `Criterion` and `CriterionResult` have no dimension field; `VerificationFinding` does. Do not add a dimension field merely to close the ambiguity; first decide whether it derives from the associated findings and what happens with no findings (declared crash, BLOCKED, NOT_ATTEMPTED) or findings spanning both dimensions.
- **ODI-3C-B-02:** ownership of lifecycle `FAILED`. `execution_failure` is a cause, not a lifecycle state; frozen v1 §11 has no `FAILED` state (v2 §31 restores a `verification.failed` event) while master-prompt §66 lists `FAILED`. It must not be placed on `CriterionResult` or `VerificationResult` merely because they carry `execution_failure`.
- **ODI-3C-B-03:** the semantic process/outcome `FAILED` and the lifecycle/execution `FAILED` must be distinct, namespaced types (D-17 precedent); never a `FAILED` member in `VerificationVerdict`.
- **Unresolved:** representation of “no semantic conclusion” (no result object, or a result with an explicit non-conclusion state; D2’s binary vocabulary rules out a third in-enum value without reopening D2); the `CoverageResult` status vocabulary; the evidence-reference fields a process/outcome result must carry to substantiate `failure_control`; the derivation/assignment algorithm for `failure_control`.

Label collisions. The same letter and number name different decisions across registers; each label below is kept with its own register.

| Number | Verification register (ratified) | CER register (open as of 2026-12-09, PRIOR) |
| --- | --- | --- |
| D1 | v1 §20 stays authoritative | Placement formulation (C, C′, G inside C-MoE, F inside Reflection) |
| D2 | FAILED is a process/outcome status, not a verdict | Position of CER relative to ratifying V2 and amending the Evolution Directive |
| D3 | Process/outcome results per verification execution | Who evaluates construct validity of rubrics |
| D4 | `failure_control` field | Retention and erasure of Goal snapshots |
| D5 | Recover the original mission text (done) | Identity and budget of a clarification or revision |
| D6 | Crash on two axes | Default owner of any semantic change |
| D7 | Not-assessable execution never forced to FAILED | Approval gate before freeze |
| D8 | CriterionResult as aggregation input | Authenticated principal as prerequisite |
| D9 | `failure_control` derived from the evidence chain | Which structure to freeze before a first CER |
| D10 | CoverageResult sibling | Priorities and risk appetite in Goal |

Other labels. CER D11 (freeze criteria; the CER half ratified 2026-12-09), D12 (Verification merge date), D13 (independent reviewers), D14 (authority label of an owner-approved revision; deferred until after the freeze), D15 (reserved event names; ratified) and D16 (assessment-required hook; items 1–6 ratified, item 7 deferred) have no Verification counterpart. The Q4-b brief’s “D1” is the FZ-01 contract decision, now FZ-D1. ADR-KERNEL-10 D-4 is a third D4: keep DEBT-028 OPEN until a production `resume()` caller exists and is verified. Question labels are also per document: Q4-a to Q4-i belong to the Q4 brief rev 13, Q4-b1 to Q4-b5 to the Q4-b brief rev 19 §9, and Q2-a to Q2-h to the Q2/Q5 pack.

## 7. Q4-b1 to Q4-b5

The five questions are quoted from the Q4-b brief rev 19 §9 (`q4b-trigger-boundary-of-d6.rev19.md`, lines 143–147). Its line 149 states the dependencies: Q4-b1 and Q4-b3 can be decided now, Q4-b4 needs an owner clarification, and Q4-b2 and Q4-b5 depend on Q2-g and Q4-h. No document I read records any of the five as decided. Rows marked Observation are my inferences from the listed options, not source statements.

### Q4-b1 Trigger

| Aspect | Finding |
| --- | --- |
| Source text | “Does D6’s pairing apply to a verifier crash only, or to any execution failure that prevents the whole verification from completing, and which causes?” D6 names “a crash”; D7 covers other not-assessable executions (§6). |
| Current code | `VerificationExecutionFailure` has four members: TIMEOUT, TOOL_FAILURE, VERIFIER_CRASH, BUDGET_EXHAUSTED (`core/verification/verdict.py:31`, SRC). `VerificationResult.__post_init__` rejects an `execution_failure` paired with any verdict other than UNVERIFIABLE (`verdict.py:53`). The brief calls this built rule an implementation judgment, not D6 (BRIEF). `core/verification` is absent from main, so nothing there produces these causes (CMD). |
| Alternatives in the sources | Candidates A (crash only), B (any of the four built causes that stops the whole verification) and C (broader infrastructure failures), from the brief’s §6. None is accepted (BRIEF). |
| Consequences | Observation: under A the other three built causes lose a defined outcome rule and fall to D7’s “as appropriate”; under B the built rule stands for four causes; under C the cause vocabulary must be extended. The sources give no weighting. |
| Dependencies | None on Q2 (BRIEF, line 149). |
| Owner decision required | Which execution failures engage D6’s paired lifecycle and epistemic recording. |

### Q4-b2 Scope and terminality

| Aspect | Finding |
| --- | --- |
| Source text | “At what level is a failure classified (method, criterion, attempt or step, run, request), and does a lower-level failure trigger the pairing?” D6 is silent on level. The brief does not write the terminal-at-scope or enclosing-verification reading (BRIEF, closure matrix: partially addressed). |
| Current code | Contracts carry a cause at method level (`MethodExecutionState`, BRIEF §5), criterion level (`CriterionResult.execution_failure`) and verification level (`VerificationResult.execution_failure`, `verdict.py:50`). `RunId` and `StepId` types exist (`identity.py:24-25`) but no `VerificationRun` or `VerificationStep` class does. `CriterionResult` carries no assurance, by design (`criterion_result.py:43-45`), whereas `VerificationResult` requires one (§14). On main, an error branch can recover a FAILED node while the workflow reports success (`core/workflow/runtime.py:1182-1199`), and resume skips COMPLETED and FAILED nodes but re-runs RUNNING ones (`runtime.py:489` ff.). |
| Alternatives in the sources | The brief lists the levels without choosing one. |
| Consequences | Observation: the choice decides whether a method failure surfaces only at criterion level or also ends the verification. With retries, a lower failure that is later recovered needs a rule for what the enclosing result records; no source defines one. |
| Dependencies | Q2-g (run and step identity), Q4-h (writer) and Q4-g (aggregation, which the brief records as undefined in v2 §46). |
| Owner decision required | The unit of failure, whether it is terminal at that scope, and what an enclosing verification records when recovery remains possible. |

### Q4-b3 Outcome and recording policies

| Aspect | Finding |
| --- | --- |
| Source text | “For causes other than a crash, is UNVERIFIABLE mandated (the built rule) or one of three ‘as appropriate’ (D7), and is a separate lifecycle failure fact required?” D7 (§6): a not-assessable execution “yields no semantic binary conclusion plus `UNVERIFIABLE`/`INSUFFICIENT_EVIDENCE`/`ESCALATE` as appropriate; execution/lifecycle failure is recorded separately”. |
| Current code | The built rule is one-directional: an `execution_failure` forces UNVERIFIABLE (`verdict.py:53`), while UNVERIFIABLE can occur without one. The lifecycle FAILED state has no type in Verification, only a cause (ODI-3C-B-02). On main the lifecycle records are `worker.completed` with a success flag, `worker.failed` only for exceptions (`core/workers/base.py`) and `workflow.completed` with no error or cause field (`runtime.py`); no structured cause is persisted. |
| Alternatives in the sources | Mandate UNVERIFIABLE (built) or allow D7’s three outcomes; require a lifecycle failure fact or not. These are separate choices, and D7 must not be mapped mechanically onto lifecycle recording (amendment §1). |
| Consequences | Observation: mandating UNVERIFIABLE removes INSUFFICIENT_EVIDENCE and ESCALATE for execution failures; allowing all three needs a selection rule that no source states. |
| Dependencies | None on Q2 (BRIEF). |
| Owner decision required | The allowed outcomes per cause and, separately, the lifecycle or activity record that must be persisted. |

### Q4-b4 TOOL_FAILURE

| Aspect | Finding |
| --- | --- |
| Source text | “What does TOOL_FAILURE refer to: a tool used by the verifier, or a tool call made by the target? A target failure the verifier establishes is never UNVERIFIABLE by that fact alone.” |
| Current code | `TOOL_FAILURE` is defined only in `core/verification/verdict.py` (Verification branch) and appears nowhere on main in code or Markdown (CMD). Runtime vocabularies are separate and not equivalent. `FailureType` has nine members (SUCCESS, COMPLETED_WITH_PARTIAL_OUTPUT, STALLED, HARD_DEADLINE, CANCELLED, PROVIDER_FAILURE, EMPTY_RESPONSE, VALIDATION_ERROR, OTHER_FAILURE), none for tools (`core/runtime/execution_outcome.py:19`). The execution-graph node `failure_type` is a free string defaulting to “ExecutionError” (`core/runtime/progress.py`, `record_failure`). Skills raise `SkillExecutionError`, `SkillTimeoutError` and `SkillValidationError` (`core/skills/skill_interface.py:18-21`). Worker failures carry `error_type` as an exception class name (`core/workers/base.py`). I found no capability-invocation failure class by name; `CapabilityRegistrationError` concerns registration only. |
| Alternatives in the sources | Referent (a): a tool the verifier used. Referent (b): a tool call made by the target. |
| Consequences | Observation: under (b) a failed target tool call is evidence about the target, not a verifier failure (BRIEF: never UNVERIFIABLE by that fact alone); under (a) it concerns the verification instrument. |
| Dependencies | An owner clarification of the referent, before any mapping to runtime signals. |
| Owner decision required | The referent of TOOL_FAILURE. No runtime error code or failure type should be assumed equivalent to it. |

### Q4-b5 Silent failure detection

| Aspect | Finding |
| --- | --- |
| Source text | “Who detects and records a silent crash? (Depends on Q4-h and Q2.)” The brief’s runtime audit finds no component that detects abnormal termination (BRIEF F-05, F-09, F-10, F-12). |
| Current code | `WorkflowRuntime._run` turns an unexpected exception into `success=False` with the error “Unexpected workflow error: …” (`runtime.py:933-944`) and re-raises native cancellation after cleanup (`runtime.py:926-932`). Worker events, workflow events and the checkpoint write swallow persistence failures (`core/workers/base.py:450`; `runtime.py:1315`; `runtime.py:621` returns False), so a failure can survive only in the return value and the logs. `ProgressMonitor` catches only `FencedOutError` (`core/runtime/progress.py:77, 88`). No verifier exists, so no observer of verifier termination exists. RV: a killed attempt is neither detected nor accounted for (checkpoint pending, attempts 0, orphan `worker.started`; register RV-B3). |
| Alternatives in the sources | None enumerated for the observer or the persister. |
| Consequences | Observation: nothing today prevents the record of a failure from being lost when persistence also fails. |
| Dependencies | Q4-h (authoritative writer) and Q2. |
| Owner decision required | Who detects abnormal termination, who persists the record, and what happens when persistence also fails. |

## 8. Additional Verification obligations

These are the obligations the amendment lists. No precedence, aggregation, supersession or retry rule is proposed here.

| Obligation | Finding | Status |
| --- | --- | --- |
| Several causes in one attempt; one cause or several; primary or accumulated | `VerificationResult` and `CriterionResult` hold one optional cause each (`verdict.py:50`; BRIEF §21). No primary-cause or accumulation rule exists in the contracts, and `WorkerResult.error` is a single string. | UNKNOWN; no rule invented |
| Criterion-level vs verification-level failure records | Both levels carry `execution_failure`; how one derives from the other is listed unresolved (register line 316). | OPEN |
| Authoritative writer per failure occurrence | None: no verifier route exists and Q4-h is open. | OPEN |
| Event-store outage concealing the original error | On main `ProgressMonitor` lets non-fence store errors escape into `_run`, whose handler replaces the top-level error text (`progress.py:77, 88`; `runtime.py:944`). The review executed this on older mains (RV-B1). | SRC; not executed by me |
| Late results after cancellation, deadline or retry | Cancellation is checked at node entry (`runtime.py:1107`) and at each attempt start (`runtime.py:1252`); I found no check after a node returns, so a late result is recorded as a normal outcome. RV-A1 and RV-A4: the workflow outcome varies with DAG position and worker cooperation. The Verification contracts define no late-result rule. | OPEN |
| Recovery and retry without overwriting history | The node `attempt_id` is regenerated per attempt (`runtime.py:1250`) and overwrites the previous value in node state. Checkpoints are appended as rows named `workflow:{instance_id}` at node boundaries (`runtime.py:621`, `1180`, `1185`; `event_stream.py:240`), so intermediate attempt ids are not persisted by the paths I read, and worker events carry no attempt id. | OPEN |
| A later result governing the original target | Receipts carry supersession links (`receipt.py:33-41`) but no rule says whether a later receipt governs the original target. No rule in the runtime or the ratified decisions I read. | UNKNOWN |
| No result, no assessment, non-conclusion, never requested | `CriterionAttemptState` distinguishes NOT_ATTEMPTED, ATTEMPTED and BLOCKED (`criterion_result.py`). The representation of “no semantic conclusion” is listed unresolved (register line 316). “Never requested” has no representation without a result object (Q4 brief §4.3, not read here). | OPEN |

## 9. Execution identity map

Traced on main `18db156` (SRC). The chain root_operation_id → execution_id → attempt → instance and node → worker task → capability trace → event does not exist as one chain. Three partial chains are joined only by `workflow_id`.

| Identity | Minted | Carried and persisted | Retry | Restart | Joinable by a consumer |
| --- | --- | --- | --- | --- | --- |
| `root_operation_id` | Goal default uuid4 (`core/cognitive/intent.py:1072`); copied to the ExecutionPlan (`planner.py:1178`, `1656`) and an Optional field on `WorkflowDefinition` (`compiler.py:263`; `definition.py:138`) | Persisted only in the `cognitive.plan_compiled` payload (`compiler.py:438`). No reference in `core/workflow/runtime.py` (CMD), so absent from checkpoints, workflow events and worker events | Not applicable | Survives only inside that event | Only via `workflow_id` in that event (RV-D1) |
| `workflow_id` | `plan.resource_id`, one per compiled plan (`compiler.py:251`) | In cognitive, workflow, checkpoint and worker payloads; the only expression-indexed key (`event_stream.py:263`) | Shared by every run of the plan | Persisted | Yes; one plan can run many times, so 1:N with `instance_id` |
| `execution_id` | `req.execution_id` or a new uuid4 at the API (`interface/api.py:219`, `231`); otherwise defaults to `instance_id` (`runtime.py:844`) | `execution.*` events; `WorkflowResult.metadata` (not persisted by the runtime); not in checkpoints or `workflow.started`/`completed`; the registry is in memory (`core/runtime/execution_graph.py`) | A repeated id shares and overwrites one graph (RV-C1) | Registry lost; events persist | On `/query` no persisted event carries both it and `instance_id` (RV-D4; consistent with the payloads read) |
| `instance_id` | uuid4 per `execute()` (`runtime.py:443`); `resume()` takes an existing one (`runtime.py:458`) | `workflow.*` payloads; checkpoint name and payload; claim table (`core/workflow/instance_guard.py`) | Stable across resume | Persisted | Yes, by JSON payload scan |
| Execution attempt | No whole-execution attempt identity. Node-level `attempt_id`: uuid4 per attempt, with an `attempts` counter (`runtime.py:1250`) | Node state, checkpointed at node boundaries; given to workers in `ctx.metadata`; not in worker event payloads | Overwritten each attempt; the latest survives per node | Latest survives in the checkpoint | Through the checkpoint only |
| `task_id` | uuid4 default per `ExecutionContext` (`core/workers/base.py:100`); a new context each attempt | `worker.*` events carry `task_id`, `worker_id` and `workflow_id` (`base.py:438-441`) | New each attempt | Persisted in events | No persisted link to instance, node or attempt |
| `trace_id` | Request-scoped ContextVar, minted lazily (`core/observability/tracer.py:27`) | Cognitive events and capability adapter payloads (`core/capabilities/adapter_runtime.py:100`, `113`, `123`); not in runtime or worker events | Not applicable | Only inside payloads | Only where present; a capability request gets a fresh `trace_id` (RV-D2, not re-read) |
| Capability trace | No identifier of that name (CMD: zero hits for `capability_trace`) | — | — | — | — |
| Event | SQLite `events` table: `sequence`, `event_id`, `event_type`, `source`, `timestamp`, `payload`, `checkpoint` (`event_stream.py:240`) | Every identity above lives in the JSON payload | — | Persisted | Only `workflow_id` is indexed |
| `interaction_id` | SHA-256 digest of the query text, truncated (RV-D3) | Orchestrator events | Same for identical queries | — | Identical concurrent queries share it (RV-D3) |

Verification identity on the branch. `RunId`, `StepId`, `ExecutionId` and `AttemptId` are `NewType(str)` (`core/verification/identity.py:24-28`). `VerificationResult` has Optional `execution_id` and `attempt_id` (`verdict.py:45-46`), and receipts carry supersession links (`receipt.py:33-41`). Nothing produces these values or binds them to OCBrain’s `instance_id`, `execution_id` or node `attempt_id`, and no rule governs them. They stay distinct from OCBrain execution attempts and from `CriterionAttemptState`, which is a state, not an identity. `CriterionResult` excludes attempt and execution identity by design (`criterion_result.py:47`).

Consumer view. The cognitive chain (`trace_id`, `operation_id`, `root_operation_id`, `workflow_id`, goal id), the runtime chain (`workflow_id`, `instance_id`, optionally `execution_id`) and the worker chain (`task_id`, `worker_id`, `workflow_id`) meet only at `workflow_id`. From persisted events alone, `root_operation_id` reaches an instance only through `plan_compiled`, while `execution_id` to `instance_id` and `task_id` to attempt cannot be recovered.

## 10. Kernel recovery and failure channel

The labels CER D4, ADR-KERNEL-10 D-4 and the Verification register’s D4 are three different decisions (§6). Each recovery layer is stated separately.

| Item | Finding | Status |
| --- | --- | --- |
| ADR-KERNEL-10 | `docs/architecture/decisions/ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` on main: “Workflow instance single-flight claim (DEBT-028)”. Implemented through PR #114 (merge `be7519a`), owner-accepted 2026-12-10, not FINAL. It is a concurrency claim (`core/workflow/instance_guard.py`), not a recovery mechanism. | IMPLEMENTED (DOC); not VERIFIED by me |
| ADR-KERNEL-10 D-4 | Keep DEBT-028 OPEN until a production `resume()` caller exists and is verified. | ACCEPTED (DOC) |
| DEBT-028 branches | `fix/debt-028-instance-single-flight-nov2026` (`79711999eb`) is in main via PR #114. `handoff/pr-114-debt-028-dec2026` (`d31f4bcc03`) is not in main (4 commits). `fix/debt-028-workflow-runtime-concurrency-lock-3172688588772460252` (`647b63e734`) is not in main (PR #81): ADR-KERNEL-10 says it was closed unmerged on 2026-11-20, while the review register describes it as Open when observed, and the API limit leaves this unresolved. No branch carries a DEBT-028 recovery-foundation name. The only foundation-named branches are `capability-foundation-mission1` (feature and integration), unrelated by name; relation UNKNOWN. A local-only branch cannot be seen from here. | UNKNOWN for any foundation branch |
| `resume()` callers | Defined at `core/workflow/runtime.py:458`. A search for `.resume(` in non-test Python found no caller, and `main.py` and `interface/` contain no workflow resume. Dynamic dispatch is not ruled out. RV-B6 independently confirms no production caller. | SRC; no production path established |
| Recovery layers | Checkpoint writing: present and best-effort (`runtime.py:621`). Restoration: present in code (`runtime.py:489`). Production caller: none. Identity and concurrency protection: the instance claim (ADR-KERNEL-10). Idempotency of external side effects: the resume code documents a “known, accepted limitation” about re-executing nodes (`runtime.py:489` ff.; text truncated in my read). Durable record of interrupted and retried attempts: not established (§8; RV-B3). | Each layer separate |
| FZ-01 on main | `KNOWN_ISSUES.md:166` reads OPEN, implementation not started. FZ-D1 option (a) and FZ-D2 option (i) are accepted (`KNOWN_ISSUES.md:178-179`, synchronized 2026-10-16): the public `handle() -> str` contract stays with a structured internal result, and stalls and hard deadlines are failures with partial text in `metadata["partial_output"]`. | Decisions ACCEPTED; implementation OPEN |
| FZ-01 increment 1 | Branch `fix/fz-01-orchestrator-result-channel-dec2026` (`88666a3`). Its document `docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md` states IMPLEMENTED (increment 1), not independently verified, FZ-01 not closed, tests run by the implementing session only and no CI run. It touches `core/orchestrator.py`, `core/orchestrator_result.py` (new), `interface/api.py` and `tests/test_fz01_result_channel.py`. No pull-request ref points at its commits, and its commit message defers R5 and R6. Streaming-error behavior and terminal-event persistence failure were not examined. | IMPLEMENTED, not VERIFIED; unmerged |
| Prerequisite sets | A contract-only Verification port depends on neither FZ-01 nor `resume()`. A live engine needs the 3C-B decisions, an identity and retry contract and a tested persistence path. Public exposure needs FZ-01 complete and verified. | Stated separately per amendment §5 |

## 11. Epistemic and trust types: ownership

Ownership here means where a type is defined and consumed, not what it should mean. Similarly named types are not assumed to share semantics. Contract status is IMPLEMENTED where code exists; whether an enum’s member list is architecture or implementation judgment is stated only where the source says so.

### Main (`18db156`): memory, cognitive, runtime, governance

| Type | Owner | Location | Contract status | Means | Does not mean |
| --- | --- | --- | --- | --- | --- |
| `AuthorityLevel` (SYSTEM, USER, RETRIEVED, EXTERNAL, GENERATED) | Memory/context | `core/memory/retrieval/context/context.py:25` | IMPLEMENTED; ADR-KERNEL-06 ACCEPTED and IMPLEMENTED; ADR-KERNEL-08 IMPLEMENTED, not FINAL | The role material may play as an instruction; a closed set assigned only by a trusted call site | Not confidence, trust or truth (docstring, lines 26–38) |
| `ProvenanceRecord` | Memory/context | `context.py:48` | IMPLEMENTED | Source, worker and workflow ids, `confidence`, `trust_score`, `truth_status`, retrieval fields and `authority` (default RETRIEVED, line 68); `verification_history` is reserved and unimplemented (line 61) | `trust_score` is content quality, not authority |
| `truth_status` values `candidate` and `verified` | Memory/learning | `core/cognitive/learning.py:628`, `693`; contradiction pre-check at `362` | IMPLEMENTED | `verified` is written on the promotion path after a GovernanceKernel APPROVE with explicit human approval | Not a Verification verdict; `core/verification` is not on main |
| Intent hypotheses: constant GENERATED, `source_verified`, `content_grounded` | Cognitive | `core/cognitive/intent.py` (per ADR-KERNEL-08 §1) | IMPLEMENTED (ADR-KERNEL-08) | Model-authored hypotheses never hold per-instance authority | Source verified, content grounded and authority are separate facts |
| `Evidence`, `EvidenceSet` | Memory/graph retrieval | `core/memory/retrieval/graphrag/evidence.py:24`, `64` | IMPLEMENTED | Retrieval-side containers (not read beyond class names) | Not the Verification `EvidenceItem` |
| `TrustManager` | Knowledge acquisition | `core/web_learning/trust.py:15` | IMPLEMENTED | Source trust handling (not read beyond the class name) | Not an authority or a verdict |
| `ConstraintSource`, `HintSource` | Planner | `core/cognitive/planner.py:77`, `148` | IMPLEMENTED | Origin of planner constraints and hints (not read beyond names; relation to ADR-KERNEL-04 UNKNOWN) | — |
| `FailureType` (nine members) | Runtime | `core/runtime/execution_outcome.py:19` | IMPLEMENTED | Execution outcome class | Not epistemic; no tool member |
| `ClaimScope`, `ClaimInfo`, `ClaimHandle` | Runtime | `core/workflow/instance_guard.py:106`, `143`, `457` | IMPLEMENTED (ADR-KERNEL-10) | Single-flight lock on a workflow instance | Not an epistemic Claim |
| `GovernanceAction` | Governance | `core/governance/governance_kernel.py:49` | IMPLEMENTED | Evaluation input with a free `metadata` dict (lines 73–74) | Carries no actor or resource field |

### Verification branch (`3ba858a`, unmerged)

| Type | Location | Contract status | Means | Does not mean |
| --- | --- | --- | --- | --- |
| `BasisComponent`, `VerificationBasis` | `core/verification/epistemic.py:24`, `34` | IMPLEMENTED on the branch; the four-concept model is cited from architecture v3 Part 2 (authority unresolved, §5) | Which kinds of method produced a result (deterministic, runtime observation, external evidence, model verification, multi-verifier) | Not assurance |
| `ObservationAuthority` (RUNTIME, FILESYSTEM, TEST_RUNNER, DATABASE, TRUSTED_EXTERNAL_SOURCE, HUMAN, MODEL) | `epistemic.py:50` | As above | The epistemic source that established an observation | Not instruction authority; not a permission |
| `InspectionAuthorization` | `epistemic.py:63` | As above | A permission check; `authorized_by` is a free string; conceptually owned by Governance/Runtime | Not epistemic |
| `VerificationAssurance` | `epistemic.py:76` | As above | Basis, observation authority, inspection authorization, mandatory scope, coverage 0 to 1, an `independence_level` string and an `integrity_verified` bool | Not confidence |
| `ClaimOrigin`, `Claim`, `ClaimDependency` | `claim.py:24`, `35`, `80` | IMPLEMENTED on the branch | How a claim came to exist; which claim depends on which | Not support, truth or authority |
| `AssumptionSourceKind`, `AssumptionSource`, `AssumptionStatus` | `assumption.py:19`, `46`, `74` | IMPLEMENTED; values labelled implementation judgment | Provenance of an assumption; examination status | Not authority; not a verdict |
| `ReferenceQuality`, `Reference`, `GroundTruth` | `reference.py:33`, `75`, `101` | IMPLEMENTED on the branch | A quality label; a comparison point; explicit elevation with `established_by` and `established_via` (free strings) | Quality is not correctness, authority or freshness |
| `Oracle` | `oracle.py:31` | IMPLEMENTED on the branch | Booleans `is_executable`, `is_reproducible`, `is_validated`, `is_authoritative` | The authority flag names no principal |
| `EvidenceStatus`, `EvidenceDirectness`, `EvidenceSource`, `ProvenanceCompleteness`, `EvidenceReference` | `evidence.py:53`, `46`, `63`, `105`, `151` | IMPLEMENTED on the branch | Item status; directness; free-string source; provenance completeness; claim and criterion binding | `EvidenceReference` carries no content; bundle membership implies nothing (`evidence.py:402`) |
| `Observation`, `Interpretation`, `EvidenceObservation` | `observation.py:39`, `62`; `evidence.py:216` | IMPLEMENTED on the branch | An observation with a single `ObservationAuthority`; an interpretation can be wrong though the observation is accurate | `EvidenceObservation` deliberately carries no authority |
| `VerificationVerdict`, `VerificationResult`, `confidence` | `verdict.py:18`, `42`, `49` | IMPLEMENTED on the branch | A verdict enumeration; a result with mandatory assurance and a 0 to 1 `confidence` | `confidence` has no stated meaning or producer |
| `VerificationReceipt` | `receipt.py:27` | IMPLEMENTED on the branch | An immutable receipt with supersession links | No supersession rule exists |

CER owns no implemented type. Its artifacts are Deliverable C (DRAFT, PROPOSED), Deliverable N (DRAFT) and the rework §3.2 (DRAFT, PROPOSED); D15 and D16 are ratified for names and a hook only. A search of main found no `cer.` event name, `cer_trigger` or `cer_assessment_ref` (CMD).

### Terminology collisions

| Word | Distinct meanings found |
| --- | --- |
| Authority | (1) `AuthorityLevel`, instruction role (`context.py:25`); (2) `ObservationAuthority`, epistemic source (`epistemic.py:50`); (3) `InspectionAuthorization`, permission (`epistemic.py:63`); (4) Layered Semantic Authority, which layer sourced a field (ADR-K4.2-H-01, noted in ADR-KERNEL-06); (5) `Oracle.is_authoritative`, a bare flag (`oracle.py:31`); (6) CER D14, the label of an owner-approved revision |
| Verified | (1) memory `truth_status` verified (`learning.py:693`); (2) `source_verified` (ADR-KERNEL-08); (3) `VerificationVerdict` VERIFIED (`verdict.py:18`); (4) `integrity_verified` (`epistemic.py:76`); (5) the project status word VERIFIED (§1) |
| Claim | Instance claim (`instance_guard.py:106`, `143`, `457`) vs epistemic `Claim` (`claim.py:35`) |
| Attempt | Node `attempt_id` (`runtime.py:1250`); `CriterionAttemptState`; `VerificationResult.attempt_id` (`verdict.py:46`); the unbuilt VerificationRun and VerificationStep |
| Confidence | `ProvenanceRecord.confidence`; hypothesis, Intent, Goal and ExecutionPlan confidence and `EvaluationRecord.predicted_confidence` (listed in the CER rework §3.2 item 5, DOC); `VerificationResult.confidence`; `minimum_confidence` (`policy.py:80`) |
| Failure type | `FailureType` enum; execution-graph `failure_type` string; `VerificationExecutionFailure` |
| Evidence | Graph-retrieval `Evidence` vs Verification `EvidenceItem` and `EvidenceBundle` |
| Provenance | `ProvenanceRecord` (memory) vs `ProvenanceCompleteness` (Verification) |

## 12. The amendment’s boundaries, tested

Results are HOLDS, PARTIAL, UNDEFINED or PROPOSED, separated from the contract status in §11.

| # | Boundary | Result | Evidence |
| --- | --- | --- | --- |
| 1 | `AuthorityLevel` is an instruction and security classification, not an evidence-confidence or truth score | HOLDS | `context.py:26-38` says trust in information is not authority to instruct and that the set is closed, with no value whose membership is inferred from content. ADR-KERNEL-06 notes the overloaded word authority; ADR-KERNEL-08 §1 applies the same separation. |
| 2 | `ObservationAuthority` describes an observation’s epistemic source and is not instruction authority | HOLDS inside Verification; no mapping to `AuthorityLevel` exists | Separate enums (`epistemic.py:50`, `context.py:25`); the package has no imports from `core`, `interface`, `learning` or `modules` outside itself (CMD). Value names overlap in part (HUMAN and USER, MODEL and GENERATED, TRUSTED_EXTERNAL_SOURCE and EXTERNAL), but no mapping is written or approved. |
| 3 | `ClaimOrigin` records how a claim arose, not that it is true, supported or authoritative | HOLDS in the docstring | `claim.py:24` (not how well-supported it is, and not its authority); `claim.py:80` (`ClaimDependency` answers only which claim depends on which). |
| 4 | Reference quality is not proof of correctness, freshness or source authority | HOLDS in the docstrings | `reference.py:33` (quality is not correctness, authority, freshness or GroundTruth status); `reference.py:75`; `reference.py:101` (elevation to GroundTruth is explicit). |
| 5 | Evidence integrity, provenance, relevance, scope and criterion binding are separate requirements | PARTIAL | Provenance (`evidence.py:105`), binding (`evidence.py:151`), scope (`assurance_scope`) and integrity (`integrity_verified`) are separate fields at reference or result level. Item-level `EvidenceStatus` (`evidence.py:53`) places unavailability, invalidity, irrelevance, insufficiency, sufficiency and contradiction in one exclusive enum. |
| 6 | Confidence is not assurance | Structure HOLDS; meaning UNDEFINED | Separate fields (`verdict.py:49`; assurance at `epistemic.py:76`), and the assurance docstring says it is never an alias for high confidence. `confidence` has no stated meaning or producer, and `policy.py:80` makes it a requirement threshold. |
| 7 | A model-generated CER finding remains GENERATED; owner approval records an act | Consistent with ADR-KERNEL-08 for hypotheses; PROPOSED for CER findings | ADR-KERNEL-08 §1 makes every hypothesis a constant GENERATED. For CER output the invariant appears in the rework §3.2 items 2 and 3 (PROPOSED) and in the amendment. D14, the label of an owner-approved revision, is deferred until after the freeze, and no code exists. |
| 8 | A positive verification verdict is not proof of source authenticity or owner authority | HOLDS by absence | No field on `VerificationVerdict`, `VerificationResult` or `VerificationReceipt` attests source authenticity or owner authority. ADR-KERNEL-08 §1 items 2 and 3 keep source verified, content grounded and authority as separate facts. |

Claim-class mapping. The amendment asks that the proposed Pre-C-MoE claim classes be resolved against existing contracts, ADR-KERNEL-06, ADR-KERNEL-08 and the G-08/D14 boundary.

- **Pre-C-MoE roadmap classes: UNKNOWN.** The roadmap (13 December 2026, base `566b770`) was supplied in an earlier chat. It is not in the repository or in the Docs I read, so its classes were not mapped.
- **CER rework §3.2 item 4 (PROPOSED, not applied).** User statements, instructions, preferences and accepted objectives map to USER; sources, observations and evidence to RETRIEVED or EXTERNAL by origin; inferences, assumptions, hypotheses, beliefs, concerns and recommendations to GENERATED; decisions to a recorded owner act, not a content authority. Established facts within scope, verified findings and values are OPEN, with no existing label.
- **G-08 (gaps review rev 6, Medium-High).** It says to reuse `AuthorityLevel` and `ProvenanceRecord` and reconcile the 17 knowledge categories. Its description of the governing rule (an intent hypothesis cannot acquire authoritative provenance unless verifiably cited) is the ADR-KERNEL-06 §8 mechanism, which ADR-KERNEL-08 §1 rejected in favor of a constant GENERATED label. The paraphrase may be stale.
- **The OPEN row.** No label exists. `AuthorityLevel` is closed against values inferred from content (`context.py:35-38`), and the amendment forbids a second claim ledger. Carriers that already exist, none endorsed or approved: a `VerificationVerdict` with a receipt reference, the reserved `ProvenanceRecord.verification_history` (`context.py:61`) and memory `truth_status`.
- **D14.** Deferred; it decides the authority label of an owner-approved CER revision.

## 13. CER boundary test

Question: does any proposed type, identity, receipt or lifecycle record give CER verdict, decision or execution authority? None does so explicitly. Nine places leave authority undefined, so a later implementation could assign it by accident. Nothing is implemented, so none has occurred.

### Accepted and proposed baseline

| Item | Status | Effect on authority |
| --- | --- | --- |
| Option C placement | ACCEPTED (owner statement in this review): domain-independent contracts, identities and receipts, no transfer of verdict authority from Verification; successful execution does not establish correctness | Boundary preserved. Deliverable C is drafted on placement C′ (DRAFT, 2026-11-28), and the register lists D1 (placement formulation) as open as of 2026-12-09. The label mismatch is recorded, not resolved. |
| D15 (ratified 2026-12-09) | Namespace `cer.`; eight reserved names (`cer.episode_started`, `cer.episode_completed`, `cer.challenge_identified`, `cer.challenge_revised`, `cer.challenge_superseded`, `cer.challenge_disposition_recorded`, `cer.recommendation_issued`, `cer.investigation_requested`); minimum payload keys `schema_version`, `trace_id`, `operation_id`, `root_operation_id`, `caused_by`, `subject_ref`, `subject_digest`; no code | No authority granted; the emitter is undecided |
| D16 items 1–6 (ratified) | A rule inside `OrchestrationGovernor` on `plan_compile`; reserved metadata keys `cer_trigger` and `cer_assessment_ref`; the trigger is set by a deterministic evaluator and “CER cannot set or lower it”; REQUIRED stays disabled until lookup, approval path and principal exist; item 7 (the verdict for an unsatisfied REQUIRED) is deferred | No authority granted to CER; the governor verifies a reference and never accepts it as asserted |
| D11, CER half (ratified) | CER is not a prerequisite of the Kernel freeze | None |
| Deliverable C (DRAFT, PROPOSED) | CER holds no decision, authorization, evidence-certification or execution authority; a CER finding is an input to Governance, never a command; decision events belong to the decision receipt contract, not CER | Proposed boundary |
| Deliverable N (DRAFT) | CER never chooses or authorizes its own implementer; decision receipts are bound to principals | Proposed boundary |

### Places where authority is undefined

| ID | Where | Why it matters | Evidence | Status |
| --- | --- | --- | --- | --- |
| L1 | `cer.challenge_disposition_recorded` sits in the CER namespace while Deliverable C says decision events belong to the decision receipt contract. D15 leaves the emitter undecided, and the minimum payload has no actor or principal key. | A disposition (ACCEPTED_RESIDUAL_RISK, REJECTED, MITIGATION_REQUIRED) is a decision-like fact; if CER emits it without a principal, CER records decisions. | Register Doc rev 16 (D15); Deliverable C rev 4 | OPEN |
| L2 | Challenge assessment values SUPPORTED, REFUTED and INCONCLUSIVE sit beside “reuse Verification verdict and receipt ids for assessments”. No stated rule requires an assessment value to cite a Verification receipt. | An uncited value reads as a CER verdict, though CER holds no evidence-certification authority. | Deliverable C rev 4 | OPEN |
| L3 | D16 REQUIRED makes a verified assessment reference a precondition for APPROVE. The text says the governor must not approve unless it verified the reference; it does not say a verified reference is sufficient or which `outcome` values satisfy it. | The gate could be read as a CER veto or approval input. Item 7 is deferred. | D15 and D16 Doc | OPEN, deferred after the freeze |
| L4 | `cer.episode_completed` carries the outcome “completed with no material concern”. | A positive-sounding episode outcome can be mistaken for a correctness verdict, against the invariant that successful execution does not establish correctness. | D15 and D16 Doc | OPEN |
| L5 | `GovernanceAction` has no actor or resource field and `metadata` is a free dict (`governance_kernel.py:73-74`). `OrchestrationGovernor` reads `worker_type`, `content_anchor_score`, `confidence`, `general_purpose_only` and `clarification_attempt` from it (`orchestration_governor.py:151, 211, 255, 259, 285`) and no `cer_*` key. | “CER cannot set or lower the trigger” cannot be enforced structurally on main; it depends on an evaluator and a principal (D8) that do not exist. | SRC; D16 item 6 | OPEN |
| L6 | Verification carries principals as free strings: `GroundTruth.established_by` and `established_via` (`reference.py:101`), `InspectionAuthorization.authorized_by` (`epistemic.py:63`), `AssumptionSource.source_identifier` (`assumption.py:46`), plus the bare `Oracle.is_authoritative` flag (`oracle.py:31`). | Nothing in the types stops any producer, including CER, from naming itself as the establishing or authorizing principal. | SRC | OPEN |
| L7 | D15’s minimum payload uses `trace_id`, `operation_id` and `root_operation_id`, which do not reach runtime or worker events on main (§9). | A `cer.*` event and a runtime attempt event cannot be joined on shared identity keys; Option C’s domain-independent identities and receipts need a defined join. | §9; D15 | OPEN |
| L8 | Decision-receipt and Goal-revision-activation event names are deliberately not reserved; they wait for D5 and D14. | No record yet exists that could grant CER decision authority, and none yet defines who does. | Register Doc rev 16 | DEFERRED |
| L9 | `ProvenanceRecord.verification_history` is reserved and unimplemented (`context.py:61`), and memory already writes `truth_status` verified after a human-approved path (`learning.py:693`). | Watch item: a later wiring could map a Verification verdict into memory trust or authority labels; ADR-KERNEL-08 keeps verified source, grounded content and authority separate. | SRC | OPEN (watch) |

## 14. Corrections and implications from Batch 3

Corrections to earlier batch statements, where Batch 3 gave direct evidence:

- Batch 2 said the Verification contracts hold no attempt or run identity and no supersession concept. That was wrong: my search output was cut off before `verdict.py` and `receipt.py`. `VerificationResult` has Optional `execution_id` and `attempt_id` (`verdict.py:45-46`), identity types `RunId`, `StepId`, `ExecutionId` and `AttemptId` exist (`identity.py:24-28`), and `VerificationReceipt` carries `supersedes_receipt_id` and `superseded_by_receipt_id`, with `superseded_by()` returning a replaced copy (`receipt.py:33-41`). Still true: nothing produces or binds these values, no rule governs retry, late results, precedence or target governance, and no `VerificationRun` or `VerificationStep` class exists. §8 and §9 state the corrected position.
- Batch 1 did not list the independent review branch. §4 does.

Implications for Q4-b:

- **Assurance on a failure result.** `VerificationResult` (`verdict.py:42-50`) requires a `VerificationAssurance`, whose validator needs a non-empty scope and an authorized inspection surface (`epistemic.py:76-102`). `CriterionResult` states the opposite principle: a criterion never inspected has no assurance to state, and forcing one is fabrication (`criterion_result.py:43-45`). A verifier crash recorded as a `VerificationResult` therefore needs assurance values that a crash before any inspection cannot honestly supply. This asymmetry between criterion level and verification level bears on Q4-b1, Q4-b2 and Q4-b5. Whether another record carries a crash without assurance is an owner decision.
- **One typed side.** The built rule is one-directional (`verdict.py:53`): an execution failure forces UNVERIFIABLE, while UNVERIFIABLE can stand alone. It matches D6’s two axes at result level, but the lifecycle FAILED axis has no Verification type (ODI-3C-B-02), so paired recording has one typed side today (Q4-b3).
- **Confidence on failure results.** `confidence: float` is mandatory (`verdict.py:49`) and has no defined meaning for an UNVERIFIABLE result (Q4-b3).
- **Identity.** D15’s payload keys and the identity map (L7) mean a CER episode cannot be joined to runtime attempts until a join is decided. Q4-b2 and Q4-b5 already depend on Q2-g and Q4-h.
- **Vocabulary.** “Verified”, “failure type” and “attempt” each name different things in memory, runtime and Verification (§11). This reinforces the Q4-b4 constraint that no runtime code or failure type be treated as equivalent to a Verification cause.

No other earlier finding is reopened.

## 15. Blocker register

Each blocker has one class from amendment §8: A contract-port, B Verification semantic, C operational engine, D public integration, E CER governance, F future roadmap. Independent work means work that can proceed without the upstream item; it does not mean the item’s authority or consumer questions are resolved.

| ID | Class | Scope and evidence | Upstream dependency | Smallest safe unblocking action | Owner decision needed | Independent work possible | Exit condition |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BR-01 | A | Port of `core/verification` (28 files); branch 469 commits behind main; no test run against main; leaf package (SRC) | BR-02, BR-03 | Establish the main test baseline and run the branch contract tests at `3ba858a` in one environment (needs separate authorization) | Yes, to run tests | Yes: documentation work | Baseline and branch results recorded with SHA and environment; dependency-closed file set listed |
| BR-02 | A | v2 and v3 both labelled frozen; v1 §20 survives under D1; freeze authority UNKNOWN (§5) | Owner record | Owner states which provisions govern | Yes | Yes | Authority table accepted |
| BR-03 | A | Name collisions: Claim, Authority, Verified, Attempt, Confidence, Failure type (§11) | None | Owner reviews the collision table before any port; no rename is proposed here | Yes | Yes | Collision table accepted or amended |
| BR-04 | B | ODI-3C-B-01, -02 and -03 open (§6) | Owner decision | Owner decides scope derivation, lifecycle FAILED ownership and type names | Yes | Yes, for other batches | Decisions recorded in the tracker |
| BR-05 | B | Q4-b1 and Q4-b3 decidable now; Q4-b4 needs clarification; Q4-b2 and Q4-b5 need Q2-g and Q4-h (§7) | Q2-g, Q4-h | Decide Q4-b1 and Q4-b3; clarify Q4-b4 | Yes | Yes | Each question has a recorded decision |
| BR-06 | B | No rule for multiple causes, supersession, late results, target governance or the meaning of `confidence` (§8, §14) | BR-05 | Owner decides whether to define or decline each rule | Yes | Yes | Each rule recorded or explicitly declined |
| BR-07 | C | No verifier runtime; identity binding undefined; silent crash undetected; the failure record can be lost (§7–§9) | BR-04 to BR-06 | None until the semantics are decided | Yes | Contract-level work only | Engine design separately authorized |
| BR-08 | C | `resume()` has no production caller; DEBT-028 OPEN under ADR-KERNEL-10 D-4; attempts not durably preserved (§10; RV-B3) | Owner decision on a recovery entry point | Owner decision; no code | Yes | Yes | A production caller exists and is verified (D-4) |
| BR-09 | C | Cancellation and deadline outcomes vary with DAG position and worker cooperation (RV-A1, RV-A4) | Owner decision on the cancellation contract (register §7, PR #105) | Owner decision | Yes | Yes | Contract decided and verified |
| BR-10 | D | FZ-01 OPEN on main; increment 1 unmerged and not independently verified (§10) | Independent verification and merge of FZ-01 | Verify increment 1 independently (separate authorization) | Yes | Yes, for contract-only items | FZ-01 closed under the closure criteria |
| BR-11 | E | D14 deferred; D1, D5 and D8 open; D15 and D16 are names and a hook only; leak points L1 to L9 (§13) | Owner decisions | Decide D14 after the freeze; settle wording for L1 to L4 | Yes | Partly | Decisions recorded |
| BR-12 | E | Claim-class mapping unresolved: rework §3.2 PROPOSED, OPEN row unlabeled, roadmap classes unavailable (§12) | BR-11 | Supply the roadmap text; owner decides the OPEN row without a new `AuthorityLevel` value or a second ledger | Yes | Yes | Mapping accepted |
| BR-13 | F | WP-00 needs a separate explicit owner GO; if given, Stage A (baseline and ancestry) first, then stop at the owner checkpoint | Owner GO | None | Yes | Yes, for other work | GO given or declined |
| BR-14 | F | WP-01 to WP-05 not reconciled in this review (§17) | — | Not started | — | — | — |

## 16. Owner decision inputs

Options appear only where a source lists them (§7). Nothing here recommends a choice.

Already registered, status unchanged:

- ODI-3C-B-01, -02 and -03 (§6).
- Q4-b1 to Q4-b5 (§7): Q4-b1 and Q4-b3 decidable now, Q4-b4 needs clarification, Q4-b2 and Q4-b5 depend on Q2-g and Q4-h.
- CER D1, D5 and D8 (open); D14 and D16 item 7 (deferred until after the freeze).
- Review register §7 owner decisions: hard-deadline authority and status semantics, the PR #105 cancellation contract, whether cancelled or deadlined runs are resumable, whether a checkpoint failure must be visible or fail the run, and the `execution_id` uniqueness contract (list truncated in my read).

Surfaced by this review, not previously registered:

- **DI-1** Whether a verification-level failure result may exist without a complete assurance record (§14).
- **DI-2** The meaning, producer and calibration of `confidence`, including on UNVERIFIABLE results (§8, §14).
- **DI-3** Receipt supersession semantics: retry, late result and target governance (§8).
- **DI-4** Typed principals for ground truth, inspection authorization and oracle authority (L6).
- **DI-5** The emitter and principal key for `cer.challenge_disposition_recorded` (L1).
- **DI-6** Whether every CER assessment value must cite a Verification receipt (L2).
- **DI-7** Satisfied-REQUIRED semantics, admissible outcomes, and the name “completed with no material concern” (L3, L4).
- **DI-8** Join keys between `cer.*` events and runtime events (L7).
- **DI-9** The label for the OPEN row of the category mapping, without a new `AuthorityLevel` value or a second claim ledger (§12).
- **DI-10** Whether item-level `EvidenceStatus` stays one exclusive enum (§12, boundary 5).
- **DI-11** Whether to re-supply the Pre-C-MoE roadmap text so its claim classes can be mapped (§12).

## 17. Not examined and unknowns

- **Amendment §5.** Streaming-error behavior, the `/query` response after provider and workflow failure, and terminal-event persistence failure were not examined; only the FZ-01 branch’s existence and stated status were read.
- **Amendment §6.** No dependency-direction or import tests were run. A search showed `core/verification` imports nothing from `core`, `interface`, `learning` or `modules` outside itself.
- **Amendment §7.** WP-01 to WP-05 were not reconciled. WP-00 was not started; it needs a separate explicit GO.
- **Amendment §9.** No test baseline, no run of `tests/test_verification_contracts.py`, `tests/phase2_verification.py` or `tests/verification_run_tests_stdlib.py`, no type check, drift check or CodeQL review, and no comparison of pytest and stdlib-mirror coverage.
- **Amendment §10.** The external Docs behind the snapshots (revisions 28, 13 and 19) were not confirmed.
- **Source gaps.** Q4 brief §4 to §6; `supervisor.py` (F-05); watchdog internals (F-07, F-16); `ExecutionRuntime.invoke` (F-10, F-11); `CapabilityExecutorWorker`; `absence.py`; the Phase 0 and Phase 1 audits beyond headers; the review branch’s notes r5 to r8 and the register rows beyond those quoted; ADR-KERNEL-01 to -05, -07 and -09; the context-authority threat model (G-10).
- **CER Docs not read.** Trade-offs (E), Kernel freeze (F), evaluation (H), risks (I), roadmap (J), maturity (K), the contract catalogue (M), and the parts of Deliverable C, Deliverable N and the register that were not searched.
- **Other unknowns.** The Pre-C-MoE roadmap text; pull-request open, closed and merged state; whether PR #81 is open; the amendment’s “DEBT-028 D-4 recovery-foundation” item, which I did not find on the public remote.

## 18. Sources

- Repository: https://github.com/1h0lde4/ocbrain-v4.1 (public). Every path is cited at the commits listed in §3. Snapshot files sit on `docs/verification-3cb-evidence-snapshots-nov2026` under `docs/architecture/verification-3cb-evidence-snapshots/`.
- [CER Study: pre-freeze items D15 and D16](https://claude.ai/artifact/KxWVr9BxW7eBXr8rGphgeC), ratified 2026-12-09; revision not recorded.
- [CER decision register and bibliography](https://claude.ai/artifact/KxXp4VpRUEpgRZJJJKuWDx), rev 16; read for D14, D15 and D11.
- [CER gaps and errors review](https://claude.ai/artifact/K8erehCPFkuwC8Zaxo44Dj), rev 6; read for G-08.
- [CER rework proposals for D4, D5 and the epistemic and trust model](https://claude.ai/artifact/DVXJMgYhArCWe7C1gvwL1x), draft rev 1; §3 read.
- [CER Deliverable C, architecture specification](https://claude.ai/artifact/6AwVGDjfNT4Vv8oPRSK4qD), draft rev 4; searched for verdict, authoriz and disposition.
- [CER Deliverable N, recommendation to action](https://claude.ai/artifact/MGkHspoH1HrN2hmy1NF3A3), draft rev 3; searched for decision receipt.
