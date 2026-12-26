# FZ-01 — Independent Read Brief

**For:** the reviewer of specification step B.17.2 · **Under review:** `FZ-01_SPECIFICATION_REV5.md` (at Revision 5.3) · **Baseline:** `e08f77e8f138f50d265a74ed4cc0157ad4cc2102`

## Task
Read the specification clause by clause and decide whether it is a closed, correct and testable contract. Do not reopen the owner decisions recorded in Part F, do not propose new subsystems, do not implement. A first read (of 5.2) did not pass and listed a bounded correction set, applied in Revision 5.3; check those corrections first, then the rest.

The reviewer must not be the author of the specification and should not be the future implementer or implementation verifier.

## Materials
Specification (Part B contract, Part D register, Part F dispositions); `FZ-01_EVIDENCE_RECORD.md` (F1–F17, V-1…V-16, E-1…E-13, review ledger); `repro/` (scripts and setup); a scratch clone at the baseline.

## Checklist
| Clause | Verify | Where |
|---|---|---|
| B.3, B.4 | handle() compatibility wording; QueryResult invariants; P10-only error_ref | orchestrator.py:187; tests/test_architecture_hardening_session.py |
| B.5 | 15 return sites and the raise path; precedence; L-1 | orchestrator.py 251…940; runtime.py:622-628; planner.py:164-254 |
| B.6, crosswalk | public mapping, SSE frames, UI and CLI claims | api.py:219-252, 334-446; index.html:411-416; cli.py:33-39 |
| B.7, B.8 | event names, terminal-emission rule, payload additions, projection allowlist per event type | execution_graph.py:150-193; projection.py; E-9 |
| B.9 | preflight, contained reporting, Option S helper, persistence semantics, guarantee boundary, reuse | api.py:352-368, 424-436; progress.py:43-57; runtime.py:494, 633-648; E-12 |
| B.10–B.14 | callers, side effects, scope; every AC has a test that can fail for the stated reason; evidence labels truthful | the matrix |
| Parts D, F | every entry has a recorded value; no superseded alternative in Part B | text search |

**Highest risk:** B.9 C (the helper), B.7 rule 1, B.8 projection, B.5 P08b/P08c/P14.

## Accepted residuals (do not re-raise without new evidence)
L-1/A-1, A-2, A-3 (execution-ID reuse), A-4 (live delivery, including E-8), A-5, observations O-1…O-7. Option F was not adopted (RT-i).

## Deliver
Per finding: ID, clause, evidence (file:line or command and output), class (VERIFIED/INFERRED/UNRESOLVED), severity, whether it blocks acceptance. Verdict: ACCEPT, ACCEPT WITH CORRECTIONS or REJECT. State what you did not check. Nothing here authorizes any repository change.
