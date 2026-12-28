# Specification inconsistency record — routing of `REJECTED_PRECHECK` (K4.2)

**Status:** ACCEPTED 2026-12-18 by the project owner (routing decision recorded; the specification text itself is still uncorrected, see below); **owner: K4.2 Cognitive Front-End maintenance; decision authority: project owner** (named 2026-12-18 under the owner's delegation; the owner may replace either). Not part of the DEBT-046 code change; no specification edit and no Supervisor change is made or authorized by this record.
**Basis:** `main` @ `7a54763075268a326e28eb4dc3002de564576e1d` (re-checked 2026-12-18; compiler, orchestrator, supervisor and the specification are unchanged since `5642362`, so the routing facts below hold); the K4.2 specification (`docs/architecture/K4_2_CONTRACT_EVOLUTION_AND_DIAGNOSTIC_ARCHITECTURE_SPECIFICATION.md`) is unchanged since `cc446f8`.

## The inconsistency
| Where | Text |
|---|---|
| 3. Verified Current K4.2 Architecture (L97) | `CompilationResult.status != COMPILED` goes to `SupervisorWorker.invoke()` for visibility/surfacing only |
| §8 Contract Ownership Matrix (L414) | Plan Compilation lists `REJECTED`/`ESCALATED`/`REJECTED_PRECHECK` as outcomes that are surfaced |
| §22 K4.2 Diagnostic Integration (L825) | the Compiler boundary wraps a `FailureRecord` on `REJECTED`/`ESCALATED`/`REJECTED_PRECHECK` |
| §13 SupervisorWorker Contract (L551) | the **Planner's** `rejected_precheck` is "Never reaches Supervisor — unchanged, matches the existing pattern for compilation's own `REJECTED_PRECHECK`" |

The last row says Planner-side rejection matches the Compiler's own `REJECTED_PRECHECK`; the other three place Compiler-side `REJECTED_PRECHECK` among the outcomes that are surfaced to the Supervisor.

## What the code does (at the basis SHA)
| | Planner-side `REJECTED_PRECHECK` | Compiler-side `REJECTED_PRECHECK` |
|---|---|---|
| Decision point | the Planner | the Compiler (`compile()`) |
| Orchestrator behaviour | emits `orchestrator.query_failed` with `error_type` `PlannerRejection` and returns | enters the non-`COMPILED` branch and invokes the `SupervisorWorker` once, when an `ExecutionRuntime` exists |
| Supervisor | not invoked | `_classify_compilation_outcome()` returns `SupervisorOutcome.REJECTED`; surfaced without recompiling, executing or retrying |
| Then | returns | the Orchestrator emits `orchestrator.query_failed` with `error_type` `CompilationRejected` and returns the existing response |

## Owner decision recorded (DEBT-046, D8)
Preserve the existing Compiler-side `REJECTED_PRECHECK` → Supervisor route; record this inconsistency separately, with an explicit owner and decision authority. Criterion A6 of the DEBT-046 acceptance criteria stays provisional until this routing decision is recorded and A6's integration test is revalidated against the implementation base.

## Proposed resolution (not applied)
Correct the §13 parenthetical so it no longer says the Planner's terminal `rejected_precheck` "matches" the Compiler's own `REJECTED_PRECHECK`, and state the two routes as in the table above. Who edits the specification and when is for the named owner to decide.

## To be completed by the owner
Record owner: K4.2 Cognitive Front-End maintenance · Decision authority for the routing: project owner · Date accepted: 2026-12-18 (accepted by the project owner in his own message of that date: "D8: today")
