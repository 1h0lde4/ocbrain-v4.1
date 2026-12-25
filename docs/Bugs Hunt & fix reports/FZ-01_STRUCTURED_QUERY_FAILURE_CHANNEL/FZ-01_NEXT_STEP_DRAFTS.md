# FZ-01 — Next-step drafts (NOT authorization)

**DRAFT: nothing here authorizes anything.** Derived only from the specification; adds no decision.

## A. Draft decision-record entry for KNOWN_ISSUES.md (needs authorization to apply)
**FZ-01 — owner dispositions** (specification remains PROPOSED until the independent read passes).

| Item | Disposition | Status |
|---|---|---|
| Q1 | Hard-constraint violation: INCOMPLETE, `constraint_violation`, success=true, output and caveat retained | ACCEPTED |
| Q2 | Exhausted planner recovery budget: FAILED, `no_suitable_approach` | ACCEPTED |
| Q3 | HTTP 200 for every structured outcome | ACCEPTED |
| M | `success` = handling completed with a designed response | ACCEPTED |
| RT-d | Legacy partial module failure: INCOMPLETE, `partial_module_failure` | ACCEPTED |
| RT-e / RT-f / RT-h | meta.outcome and meta.code; fail-closed event projection; SSE outcome frame | ACCEPTED |
| RT-i | Reconciliation helper: Option S (non-terminal roots only) | ACCEPTED |
| A-1 | K2.2 module failures not classified (L-1) | ACKNOWLEDGED |
| A-2 | DEC-02 = the two pinned FZ-02 outcomes | CONFIRMED |
| A-3 / A-4 | Execution-ID reuse; live-delivery residuals incl. E-8 | ACKNOWLEDGED |
| A-5 | Alignment with the K4.2 Diagnostic architecture | ACCEPTED |

This does not close FZ-01. FZ-01 consumes FZ-02 classifications and defines the event contract FZ-06 builds on. CLARIFICATION for P04/P06 was withdrawn by the specification, not rejected by the owner.

## B. Draft implementation authorization request
**Preconditions:** independent read passed; specification ACCEPTED; new pinned base on current main with contracts revalidated (main moves; see Evidence Record section 10); dedicated branch, one PR; CI on Python 3.11 and 3.12 from a clean tree (DEBT-012); implementer is not the verifier.

**Production files:** `core/query_result.py` (new), `core/orchestrator.py`, `interface/api.py`, `core/runtime/projection.py`. Unchanged: workflow/runtime, execution_graph, progress, events, planner, brain_api, main, config, scripts.

**Work packages (one commit each):** 1 QueryResult, handle_with_result, classification, event payloads, side-effect gate (T-01–T-19, T-22–T-24, T-34–T-39, T-42–T-44); 2 non-stream API and Option S helper with guard (T-26, T-27, T-40, T-56, T-58); 3 event projection (T-32, T-41, T-45); 4 multi-module SSE (T-25, T-28, T-28b, T-29–T-31, T-33, T-46, T-54, T-59); 5 compatibility, regression, drift gate (T-57, AC-13).

**Must fail on the baseline:** T-01, T-19, T-23, T-24, T-27, T-29, T-30, T-31, T-33 (failure cases), T-38, T-40 (non-workflow outcomes), T-46, T-56.

**Stop conditions:** a source fact proves false; a required test cannot fail for the stated reason; a gate or suite fails for an unexplained reason; a change falls outside scope. Stop and report; do not edit the specification.

**Rollback:** revert the PR; no migration.

> Authorization wording (owner completes): I authorize implementation of FZ-01 per the accepted specification, on branch ____ from base ____, by ____, to be verified by ____. No other repository change is authorized.
