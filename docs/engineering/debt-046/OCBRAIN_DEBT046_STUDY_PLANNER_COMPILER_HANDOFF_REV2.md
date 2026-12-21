# Study — DEBT-046: Planner → Orchestrator → Plan Compiler handoff invariants (Revision 2)

Status: **study only. No implementation has been started or is authorized by this document.**
Base: `main` @ `cc446f8` (re-verified at revision time: `origin/main` = `cc446f87e72d5f8277da3c293a88ee79a7e872bd`; all line numbers below are at that commit).
Registered by PR #121 (open, unmerged): DEBT-046, OPEN, owner UNASSIGNED, severity not yet triaged.

Revision 2 incorporates an **independent review of Revision 1** (received 27 Nov 2026). Every claim of that review that this revision relies on was
checked against the source at `cc446f8` (§3); none is taken on the reviewer's word alone. The author of this document also wrote #116, #117, #120 and #121,
so the **study itself is still not independent evidence**; the review is independent of the study, not of the repository facts, which are re-checkable
from the references given.

## 1. Question

`PlannerResult` can say "ready for compilation" without a plan; the Orchestrator trusts the status; the compiler dereferences before it validates.
What exactly is broken, is it reachable, which boundary should enforce which invariant, and what is the smallest change that makes the handoff
enforceable at both boundaries without changing K4.2-frozen contracts?

Three responsibilities, deliberately kept separate:

| Boundary | Owns |
| --- | --- |
| Planner | The guarantee that `READY_FOR_COMPILATION` carries a valid `ExecutionPlan` |
| Orchestrator | Enforcement of that inter-component contract before the handoff |
| Compiler | Defensive validation of its own public input, independent of the caller |

## 2. Verified facts

Legend: **V** = verified by reading source at `cc446f8` in this revision; **P** = verified by executing a probe in this revision (script and command in §11);
**C** = carried from Revision 1, not re-run.

| # | Fact | Where | Basis |
| --- | --- | --- | --- |
| F1 | `PlannerResult` is a `@dataclass` (mutable: `frozen=False`) with exactly four fields; `status` defaults to `READY_FOR_COMPILATION`, `execution_plan` to `None`, typed `Optional[Any]`. The docstring quotes K4.2 §12 (`Optional[ExecutionPlan]`) but says `ExecutionPlan` "does not exist yet". "Frozen" in this document means *K4.2-frozen contract*, never the Python `frozen` flag | `core/cognitive/planner.py` L240–268 | V, P |
| F1b | `ExecutionPlan` (L1112) and `PlanStep` (L1087) are declared **in the same module**, after `PlannerResult`; `from __future__ import annotations` is on L39. A forward reference therefore needs no circular-import workaround. `typing.get_type_hints(PlannerResult)["execution_plan"]` currently resolves to `Optional[Any]` | `planner.py` | V, P |
| F2 | A test locks the shape and default-constructs it (`r = PlannerResult()`; field-name set exactly `{status, execution_plan, impasse_detail, operation_id}`) | `tests/core/cognitive/test_planner.py` (~L259–267) | C |
| F3 | Orchestrator, K4.2 branch: status check L438; `execution_plan = planner_result.execution_plan` L451; `compile_plan(...)` L457 — no `None`/type check between them | `core/orchestrator.py` | V |
| F4 | `compile()` order: `event_stream` acquired L352, `governance = governance or get_governance_kernel()` L353, `_validate_plan_structure()` L358, `governance.evaluate_action()` L388. `_validate_plan_structure` (L134–170) reads `plan.goal_id`, `plan.steps`, then `step.step_id` per step before any type check; it reports only empty `goal_id`, empty `steps`, duplicate `step_id` | `core/cognitive/compiler.py` | V |
| F5 | Structural errors return `CompilationResult(REJECTED_PRECHECK, precheck_errors=…)` before `evaluate_action()` and before any event. **Dependency acquisition (L352–353) precedes validation; governance *evaluation* does not** | `compiler.py` L358–363 | V |
| F6 | Probe table below (14 cases) | probe | P |
| F7 | The outer handler (`except Exception`, ~L676–700) contains the exception: generic "something went wrong…" response, `orchestrator.query_failed` with `error_type = type(e).__name__`, nothing executed | `orchestrator.py`; DEBT-043 tests in PR #120 | V (source), C (tests) |
| F8 | `compile_plan()`/`compile()` has **one** non-test caller (the Orchestrator, L457) | `git grep` | V |
| F9 | Production constructions of `PlannerResult`: 3 (`REJECTED_PRECHECK` L605, `IMPASSE` L1636, `READY_FOR_COMPILATION` **with the built plan** L1660) | `planner.py` | V |
| F10 | **Corrected.** The specification is internally inconsistent on compilation precheck rejection; the source resolves it (see §3.1) | spec L97, L414, L551, L825; `orchestrator.py` L461–486; `workers/supervisor.py` L111–131, L221 | V |
| F11 | Existing Orchestrator `error_type` strings: `PlannerRejection`, `CompilationRejected`, `WorkflowFailure`, `ClarificationPairingUnavailable`, plus exception class names. The planned `reason_code` taxonomy (spec §18.2) is not implemented | `orchestrator.py`; spec | C |
| F12 | 10 direct `PlannerResult(` constructions in tests (verified count); no existing test passes a non-`ExecutionPlan` double as a plan; the only READY-with-`None`/malformed-step tests are the DEBT-043 tests in PR #120 | `git grep -n "PlannerResult(" -- tests` | V (count), C (rest) |
| F13 | **New.** After a non-`COMPILED` result the Orchestrator dereferences `execution_plan.resource_id` at L482 (the `SupervisorWorker` invocation, only when `self._execution_runtime is not None`), and again at L601 and L611. Consequence: a compiler-only fix (O3) would turn a `None` plan into a structured rejection and then raise `AttributeError` at L482 instead | `orchestrator.py` | V (source reading; **not executed**) |
| F14 | **New.** `orchestrator.py` does not import `ExecutionPlan`; the K4.2 branch imports lazily (L290–300, including from `core.cognitive.planner`). R2 would extend that lazy import | `orchestrator.py` | V |

Probe results at `cc446f8` (`compile(plan)` with default governance; "passes structure" means `precheck_errors == []` — the probe's `escalated` status is a downstream
governance outcome of the probe's default `confidence=0.0`, not a structural result):

| Input | Result |
| --- | --- |
| `None` / `object()` / `dict` as plan | `AttributeError: … has no attribute 'goal_id'` |
| `steps=None` | `TypeError: 'NoneType' object is not iterable` |
| `steps=` a `str` | `AttributeError: 'str' … 'step_id'` |
| `steps=[object()]` | `AttributeError: 'object' … 'step_id'` |
| two steps with `step_id=[]` (unhashable) | `TypeError: unhashable type: 'list'` — **new, not in Rev 1** |
| `steps=` a `tuple` of valid steps | passes structure |
| `step_id=7` | passes structure |
| `step_id="   "` (whitespace) | passes structure |
| `goal_id=5` | passes structure |
| `goal_id="  "` (whitespace) | passes structure |
| `steps=[]` | `REJECTED_PRECHECK`, message unchanged |
| duplicate `step_id` | `REJECTED_PRECHECK`, message unchanged |

Carried from Rev 1 and **not re-run**: `step_id=''` / `None` → `rejected_precheck` later, by workflow validation (not by `_validate_plan_structure`).

## 3. Disposition of the independent review

### 3.1 F10 — the Supervisor boundary (review's most significant point): CONFIRMED

Rev 1 stated that Planner `rejected_precheck` **and** compilation `REJECTED_PRECHECK` "never reach the Supervisor". The source says otherwise for compilation:

| Rejection | Actual behaviour at `cc446f8` | Evidence |
| --- | --- | --- |
| Planner `REJECTED_PRECHECK` | Terminal in the Orchestrator; does not reach Supervisor | `orchestrator.py` L438–447 |
| Compiler `REJECTED_PRECHECK` / `REJECTED` / `ESCALATED` | Orchestrator invokes `SupervisorWorker` for **every** non-`COMPILED` result (surfacing only), then emits `CompilationRejected` | `orchestrator.py` L461–486, L539–546 |
| Supervisor, compilation-outcome path | Classifies `REJECTED_PRECHECK` as `SupervisorOutcome.REJECTED`; `_surface_compilation_outcome` contains no call to `compile()`, `ExecutionRuntime` or `WorkflowRuntime`; never retries | `supervisor.py` L111–131, L221–243 |

The specification disagrees with itself: the runtime-flow diagram (L97) and the failure-class tables (L414, L825) say compilation rejections surface to the Supervisor,
while §13 (L551) says Planner `rejected_precheck` never reaches it and that this "matches the existing pattern for compilation's own `REJECTED_PRECHECK`".
That last clause is contradicted by the code. This is a **documentation inconsistency, not an execution-safety defect**. It is **out of scope for DEBT-046**:
changing the routing is a separate architectural decision (D8). R3's structured rejection simply keeps the existing Orchestrator → Supervisor routing; no Supervisor change is needed.

### 3.2 Other points

| Review point | Result | Disposition in this revision |
| --- | --- | --- |
| `ExecutionPlan` is in the same module; no circular import; `Optional` must stay | CONFIRMED (F1b). Rev 1's "forward reference to avoid a circular import" was wrong in its reason | R1 corrected |
| Use `typing.get_type_hints()` for the annotation test, not the raw string | CONFIRMED feasible: it resolves today (to `Optional[Any]`); the post-change value is untested because nothing is implemented | Adopted |
| Distinguish dependency acquisition from governance evaluation | CONFIRMED (F4/F5) | Adopted; ordering choice is decision D7 |
| Required validation order (type before dereference/hash) | CONFIRMED and **strengthened**: unhashable `step_id` raises `TypeError` today, and `steps=None` raises `TypeError` | Adopted (§5 R3) |
| `steps` must be a `list`, tuples rejected | Consistent with declared `List[PlanStep]`; tuples pass today, so this is a **behaviour change** | Adopted under D3 |
| Reject whitespace-only `goal_id` / `step_id` | CONFIRMED they pass today | Adopted under D3 |
| Narrow I2 to the READY/payload invariant | Adopted. R2 does not validate every possible malformed `PlannerResult` or status string | I2 reworded |
| R3 is "total over the explicitly defined structural cases", not over every field | Adopted. `resource_id`, `confidence`, `description`, `capability_type`, `error_branch`, `alternatives`, `constraints` etc. remain unvalidated — **residual scope** | I3 reworded; residual listed in §7 |
| Split Planner-contract-violation tests from Compiler-structural-rejection tests; do not blanket-replace `AttributeError` expectations | Adopted (§6) | Adopted |
| Verify the actual Supervisor invocation, not only `execute.assert_not_called()` | Adopted (§6); needs a real/spied `ExecutionRuntime`, because the invocation only happens when `_execution_runtime is not None` | Adopted |
| "Frozen dataclass" row in the acceptance matrix | Wording corrected: `PlannerResult` is a mutable dataclass whose *contract* is K4.2-frozen (F1) | Reworded |
| No ADR for O4 alone | Plausible under the stated scope limits; remains the owner's call (K4.2 is a frozen boundary) | D4 |
| Sequencing: #120 and #121 first; implement from a clean main-based branch, not stacked | Consistent with the CI limitation (CI runs only for PRs targeting `main`) | D5 |
| Severity: no demonstrated production failure; formal scale needed | Agreed; the formal severity scale was **not** consulted here | D6 |

## 4. Reachability (unchanged in substance)

- **Producers:** all three production constructions are consistent (F9). **Consumers:** one (F8). A `None` plan needs a future planner change, a test double, or a new producer.
- **Malformed steps:** a step *object* lacking `step_id` cannot come from `plan()`. A `PlanStep` with a bad *value* (non-string, whitespace, unhashable) is the only plausible shape.
- **Conclusion (static):** a demonstrated **contract weakness**, not a demonstrated production failure. Today the failure is fail-closed (F7). A contract weakness is not evidence that production emits
  malformed plans; equally, current producers being consistent does not protect against future producers or regressions.
- **Not covered:** dynamic dispatch, monkeypatching, producers added after this date, behaviour under a real model.
- **Would change the assessment:** any path returning `READY_FOR_COMPILATION` before the plan exists; a second planner; a `compile()` caller other than the Orchestrator.

## 5. Design space and recommendation (proposal only — the owner decides)

Invariants (reworded):
- **I1** — `status == READY_FOR_COMPILATION` ⇒ `execution_plan` is an `ExecutionPlan`. Owned by the Planner; documented and typed (R1), enforced at the handoff (R2).
- **I2** — The Orchestrator does not call the compiler, the Supervisor or execution when a READY result's payload is not an `ExecutionPlan`. (Scope: the READY/payload relationship only.)
- **I3** — For the explicitly enumerated structural defects (R3), `compile()` returns `REJECTED_PRECHECK` instead of raising, without evaluating governance and without emitting Compiler cognitive events.

| Option | Where | For | Against |
| --- | --- | --- | --- |
| O1 | `PlannerResult.__post_init__` raises | One place | Breaks F2 (`PlannerResult()` is READY + `None` and is tested); touches 10 test sites; a raising constructor moves the failure into the Planner path, outside the Orchestrator's compile handling |
| O2 | Orchestrator only | Smallest; correct blame (planner) | Leaves public `compile()` able to raise for any future caller |
| O3 | Compiler only | Fixes I3 where structured rejection is promised | Does not express I1/I2; hides *who* broke the contract; **and, per F13, is not sufficient on its own: a `None` plan would be rejected structurally and then crash at `execution_plan.resource_id` (L482)** |
| O4 | Layered, minimal: R1 + R2 + R3 | Each boundary protects its own contract; correct attribution; no frozen-shape change | Two checks; justified as different failures, not duplicates |

**O4**, with the minimum of each part:

- **R1 (typing/doc, no runtime change).** `execution_plan: Optional[ExecutionPlan] = None` (same-module forward reference; `from __future__ import annotations` is already present). Replace the stale docstring paragraph with the invariant
  "READY ⇒ an `ExecutionPlan`; other statuses carry no plan". Keep the four fields, defaults and the absence of `__post_init__`. The annotation does **not** enforce the conditional invariant; R2 does.
- **R2 (Orchestrator, I2).** After the status check (L438) and **before** `execution_plan = planner_result.execution_plan` (L451) and `compile_plan()`: if `not isinstance(planner_result.execution_plan, ExecutionPlan)`, emit
  `orchestrator.query_failed` with `error_type = "PlannerContractViolation"` (never `PlannerRejection`), the diagnostic carrying **only** the Planner status and the received payload type name (no payload repr),
  and return the existing generic "something went wrong…" response. No compiler, Supervisor or execution call. Add `ExecutionPlan` to the existing lazy import (F14). No new event type.
- **R3 (Compiler, I3).** Validate in this order, never touching an attribute whose type is unverified, accumulating independent errors, one specific message per defect:
  1. root object is an `ExecutionPlan` (otherwise a single error, stop);
  2. `goal_id` is a `str` and not blank after `strip()`;
  3. `steps` is a `list` (tuples rejected, to match the declared `List[PlanStep]`);
  4. `steps` is non-empty (existing message unchanged);
  5. every member is a `PlanStep`;
  6. every `step_id` is a `str` and not blank after `strip()`;
  7. duplicate-ID check **only** over ids that passed 6 (existing message unchanged).
  The three existing checks and messages stay byte-identical. Scope statement: *total over these enumerated structural cases*, not comprehensive runtime validation of every field (§7).
- **Explicitly not proposed:** `__post_init__` enforcement; new fields, statuses, event types, retry policy or execution authority; Supervisor changes; routing structural failures into the DEBT-043 pairing-failure path; ADR-KERNEL-07 changes; a broader Planner status-domain validation project.

### 5.1 The two malformed-input scenarios must not be conflated

| | Scenario A — invalid payload | Scenario B — real `ExecutionPlan`, malformed content |
| --- | --- | --- |
| Example | READY + `None` / `object()` / `dict` | `ExecutionPlan` with an invalid step or `goal_id` |
| Rejected by | Orchestrator (R2) | Compiler (R3) |
| Outcome | `orchestrator.query_failed`, `error_type = PlannerContractViolation`, generic response | `CompilationResult(REJECTED_PRECHECK, precheck_errors=…)` |
| Compiler called | **No** | Yes |
| Governance evaluated / Compiler cognitive event | n/a | **No / No** (Orchestrator's own `query_failed` still follows) |
| Supervisor | **Not invoked** | Invoked once for surfacing only (existing routing); no retry, no execution |
| WorkflowRuntime | Not reached | Not reached |

R3's root-type rejection (`None`, `object`, `dict`) is reachable only by direct callers of `compile()`; through the Orchestrator, R2 catches those first (and F13 is why R2 must exist).

### 5.2 Why R2 and R3 are not duplicates

R2 classifies *who* broke the contract (the planner) and keeps an invalid payload from ever reaching the compiler, the Supervisor invocation (F13) or execution. R3 makes the public compiler entrypoint
safe for any caller on its enumerated domain. They fail with different, attributable outcomes: `PlannerContractViolation` vs `CompilationRejected`.

## 6. Acceptance criteria → test matrix

| Boundary / criterion | Required verification | Layer |
| --- | --- | --- |
| `PlannerResult` typing | `typing.get_type_hints(PlannerResult)["execution_plan"]` is `Optional[ExecutionPlan]` | unit |
| Shape contract | Four fields, defaults and `PlannerResult()` test unchanged and passing | unit |
| Orchestrator, Scenario A | READY + `None`, `object()`, `dict` → `PlannerContractViolation`, generic response; spies: `compile_plan` not called, `SupervisorWorker` not invoked, `WorkflowRuntime.execute` not called | real `Orchestrator.handle()` |
| Diagnostic content | Event text has status and type name only, no payload repr | real `handle()` |
| Compiler root | `None`, `object()`, `dict` → `REJECTED_PRECHECK` with a specific message | unit |
| Compiler `steps` | `None`, `tuple`, `str`, other unsupported collections → `REJECTED_PRECHECK`; no exception | unit |
| Compiler step | non-`PlanStep`; `step_id` empty / `None` / int / whitespace / unhashable → `REJECTED_PRECHECK`; no `TypeError` | unit |
| Compiler goal | non-`str`, empty, whitespace-only `goal_id` → `REJECTED_PRECHECK` | unit |
| Ordering | unhashable duplicate-looking ids do not reach the duplicate check | unit |
| Governance | `evaluate_action()` not called on structural rejection (spy) | unit + integration |
| Events | no Compiler cognitive event on structural rejection | unit |
| Unchanged behaviour | existing empty-steps and duplicate-id cases pass **untouched**; valid plans behave as before | unit + regression |
| Scenario B routing | real `handle()` with a spied `ExecutionRuntime`: exactly one `SupervisorWorker` invocation carrying that `CompilationResult`; no later `compile`/`execute`; `CompilationRejected` event; generic response | integration |
| No malformed input reaches `WorkflowRuntime` | `execute.assert_not_called()` for every malformed row, both scenarios | integration |
| Regression | focused: `test_compiler.py`, `test_planner.py`, `test_orchestrator_recovery.py`, `test_kernel_blocker_resolution.py`; then full suite, `scripts/ci_test_gate.py --allowlist docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt`, `scripts/check_drift.py` | regression |
| Mutation | guard removed; wrong `error_type` (e.g. `PlannerRejection`); R2 guard placed after `compile_plan()`; `isinstance` weakened to truthiness; governance evaluated before rejection; event emitted on rejection; duplicate check moved before id validation; tuples accepted | mutation run (script kept out of the repo unless the owner wants it committed) |
| Independence | exact implementation head reviewed by a session/person who did not write it | process |

**DEBT-043 characterisation migration (PR #120 tests) — do not blanket-replace `AttributeError`:**

| Existing scenario | Expected after the fix |
| --- | --- |
| READY with `None` | `PlannerContractViolation` |
| READY with `object()` / `dict` | `PlannerContractViolation` |
| Real `ExecutionPlan` with an invalid step (old `TestKnownPreExistingCompilerDefect`) | Structured `REJECTED_PRECHECK` → existing Supervisor surfacing → `CompilationRejected` (positive characterisation) |
| Unrelated, genuinely unexpected exception injected into `compile()` | Existing outer-handler containment, **unchanged** — keep a `compile_raises_*` row using a deliberately unrelated exception so failure containment is not weakened |

## 7. Risks, unknowns and residual scope

- **Behaviour changes** (all enforce declared types): `step_id`/`goal_id` as non-`str`, whitespace-only ids, and tuple `steps` pass today (§2) and would be rejected. No test or production code uses such values (F12), but a caller not visible to this study might.
- **Residual scope after O4:** other `ExecutionPlan`/`PlanStep` fields with declared types that downstream code consumes (`resource_id`, `confidence`, `description`, `capability_type`, `error_branch`, `alternatives`, `constraints`) remain unvalidated at runtime; the Planner status domain (arbitrary status strings) is not validated. Either is a separate debt if wanted.
- **Ordering with PR #120.** Its characterisation tests pin the `AttributeError`; the fix must update them. CI runs only for PRs targeting `main`, so a stacked PR would have no CI evidence.
- **Error taxonomy.** `PlannerContractViolation` is another ad-hoc string (F11); the planned `reason_code` taxonomy does not exist yet. Reusing `PlannerRejection` would conflate a contract violation with a legitimate rejection.
- **Frozen-contract question.** No new field, event type, status or authority; one new `error_type` value and stricter validation inside existing contracts. Read as not needing an ADR; K4.2 is a frozen boundary, so this is the owner's call.
- **Spec inconsistency (F10)** remains unresolved in the specification until the owner decides D8.
- **F13 is a static finding**; it was not executed against the real Orchestrator.
- **Not covered:** dynamic dispatch, future producers, behaviour under a real model.

## 8. Decisions needed from the owner (recommendations are proposals, not decisions)

| # | Decision | Recommendation |
| --- | --- | --- |
| D1 | Layering | **O4** (O3 alone is insufficient: F13; O1 not recommended) |
| D2 | `error_type` and user-facing text | `PlannerContractViolation`; existing generic failure response |
| D3 | Reject: non-`str` ids, whitespace-only ids, tuple `steps` | Yes to all three (declared types; behaviour change disclosed in §7) |
| D4 | ADR required? | Not for O4 within the §5 scope limits; owner's call |
| D5 | Sequencing | Independent review and disposition of #120; land #121 separately; implement from a clean `main`-based branch; do not stack; keep DEBT-046 OPEN in the implementation PR |
| D6 | DEBT-046 owner and severity | Owner: a named Cognitive Front-End maintainer; severity per the repository's formal scale (not consulted here) |
| D7 | `compile()`: only assert "no `evaluate_action()` on structural rejection" (a), or also move dependency acquisition (L352–353) below validation (b) | (a) is sufficient for the documented guarantee and changes no ordering in a frozen public entrypoint; (b) is the review's preference and is cleaner but needs a check that nothing relies on the early acquisition (not done). Owner's call |
| D8 | Register the F10 specification inconsistency (and who decides the intended Supervisor routing) as a separate record | Yes, separately; not part of DEBT-046 |
| D9 | Accept the R3 scope limit and residual scope of §7 | Yes |

## 9. Verification plan for any future implementation

Branch from `main` after #120/#121 are disposed (per D5); commit explicit paths only (never `git add -A`: the suite modifies `config/*.toml` and `data/context.sqlite`; `core/orchestrator.py` is entirely CRLF — preserve);
run the focused modules, then the full suite, `scripts/ci_test_gate.py --allowlist docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt`, `scripts/check_drift.py`; run the §6 mutation set; open a PR with exact SHAs,
a reproduction of the pre-fix behaviour, and the residual scope; request independent review of the exact head; do not change DEBT-046's status in the same PR.

## 10. Revision log (Rev 1 → Rev 2)

1. F10 corrected (§3.1): compilation `REJECTED_PRECHECK` **does** reach the Supervisor for surfacing; the specification is inconsistent; routing change split out as D8.
2. R1: reason for the forward reference corrected (same module, not circular import); `get_type_hints()` for the test; "frozen" wording clarified (F1).
3. I2 narrowed to the READY/payload contract; I3 narrowed to enumerated structural cases; residual scope recorded.
4. R3: explicit validation order, `list`-only `steps`, whitespace-only ids rejected; probe evidence added (unhashable id, `steps=None`, tuple, whitespace).
5. New facts F13 (Orchestrator `execution_plan.resource_id` dereferences — O3 alone insufficient) and F14 (lazy import).
6. Scenarios A/B separated (§5.1); test matrix and DEBT-043 migration split accordingly (§6); Supervisor-invocation assertion added; two mutations added.
7. Decisions D7–D9 added.

## 11. Verification performed in this revision (and its limits)

- Read-only unauthenticated clone (`GIT_TERMINAL_PROMPT=0 git clone https://github.com/1h0lde4/ocbrain-v4.1.git`), detached at `cc446f8`; `origin/main` = `cc446f8`; working tree clean after probing.
- Source reads: `core/cognitive/planner.py`, `core/cognitive/compiler.py`, `core/orchestrator.py`, `core/workers/supervisor.py`, the K4.2 specification.
- `git grep` for compiler callers, `PlannerResult(` constructions (production: 3; tests: 10), `execution_plan.resource_id`.
- Probe script (not committed; compiled `PlanStep`/`ExecutionPlan` variants and called `compile()` with default governance; also printed `PlannerResult.__dataclass_params__.frozen` and `typing.get_type_hints`), run with `PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1`.
- **Not performed:** the pytest suite, `ci_test_gate.py`, `check_drift.py`, any mutation run, any execution against the real `Orchestrator`; only the dependencies needed to import the two modules were installed (a full `requirements.txt` install failed with "No space left on device"). No repository change, branch, PR or merge was made.
