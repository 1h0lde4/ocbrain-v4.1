# R01 and R02 (preliminary): HTTP-layer findings against current `main` (2026-12-04)

**Status: record only, read-only, preliminary.** The review disposition stays OPEN / NO PASS. New files only. **No test, probe or repository code was executed.** AZ2 was not used and
is not needed for R01 to R06; only R07 (finding-specific tests on current `main`) needs it. This record corrects an earlier statement in this review that the whole reassessment
was blocked on AZ2.

## 1. Baselines

- Review baseline: `2491ae469edd6ef1267a14604c4f8f40d698f7ea` (the branch base; the register's probes are normalized-identical on `16d663a`, `ed3d141` and `2491ae4`).
- Current `main` when analysed: `9e50e37fbdacaaab63988b87a07a1e74ab319ad4` (2026-12-04). `main` has moved seven times since the baseline (`6f93444`, `2ebf76a`, `f9e49dd`, `ef1351f`, `cc446f8`, `e08f77e`, `9e50e37`); re-run the script for a newer head.

## 2. R01: the HTTP-layer findings (rows quoted verbatim from the consolidated register r9.1)

Selected as the findings whose subject is an HTTP endpoint or its request handling: RV-C1, RV-D3, RV-D4, RV-D5 and RV-E1 (the HTTP manifestation of FZ-01).
Other register findings concern the workflow runtime and are outside this item.

| ID | Current statement | Status | Evidence (archive: file) |
| RV-C1 | Registry: a repeated `execution_id` shares and overwrites one graph; unknown-id `GET /executions/{id}` grows `_graphs`/`_queues` about 4.2-4.8 KB per request with no eviction; after restart a completed execution appears as an empty `pending` graph with no event replay. Corroborates FZ-05(a). | VERIFIED | r4: out_rev_i.txt |
| RV-D3 | `interaction_id` is the string `interaction:` plus the first 32 of the 64 hexadecimal characters of the SHA-256 digest of the query text (a truncated, 128-bit digest), also passed as `session_id`; identical concurrent queries share it. Existing FZ-06 behavior, not a new defect. | VERIFIED | r7: out_rev_k_probe.json |
| RV-D4 | `/query` always supplies an `execution_id` (so it differs from `instance_id`); the mounted `/brain/v2/query` supplies none, so `execution_id == instance_id`. No event carries both ids on `/query`. `execution.completed` has two schemas by producer (`request_id` vs `execution_id`) and no record carries both. | VERIFIED (ASGI, not a real server) | r6/r7 outputs |
| RV-D5 | Ambient trace id is fresh per request under real uvicorn (4 of 4 requests, my harness, one `httpx` session); in-process sequential calls in one task share it. Non-HTTP callers: voice only (conditional, shipped off); none found for scheduler or CLI. | VERIFIED (HTTP, harness-limited); other callers NOT VERIFIED | r5: out_rev_j2.txt |
| RV-E1 / FZ-01 | Outcome reporting is four separate observations, not one conclusion: (i) adapter failure: workflow reports `success=False`, but `orchestrator.query_completed` says success and `/query` returns 200, `success: true`, empty answer (real `ModelRouterAdapter` over faked router failures); (ii) hard deadline: false workflow success (RV-A1); (iii) progress-event write failure: false workflow failure (RV-B1); (iv) constraint violations: `response_incomplete` coexists with a success completion (constructed). Adapter-level failure mapping (FZ-02 B2a) works for the tested inputs. FZ-01 remains one existing debt. | (i)-(iii) VERIFIED; (iv) VERIFIED, CONDITIONAL; real `ModelRouter`/provider NOT EXECUTED | r7: out_rev_k_probe.json; r8 |

## 3. R02: did the code behind each finding change? (output of `analysis/analyze_r02.py`)

| finding | file | located baseline lines | file changed base..head | overlapping hunks | preliminary classification |
|---|---|---|---|---|---|
| RV-C1 registry / GET /executions/{id} | core/runtime/execution_graph.py | 9 lines, 141..191 | no | none | UNCHANGED (file not changed) |
| RV-C1 registry / GET /executions/{id} | interface/api.py | 2 lines, 212..226 | yes, 6 hunks | none | UNCHANGED at the located code (file changed elsewhere) |
| RV-D4 /query handlers, execution_id | interface/api.py | 6 lines, 161..380 | yes, 6 hunks | none | UNCHANGED at the located code (file changed elsewhere) |
| RV-D5 ambient trace id | core/cognitive/intent.py | 8 lines, 49..1419 | no | none | UNCHANGED (file not changed) |
| RV-D5 ambient trace id | core/cognitive/planner.py | 8 lines, 56..1627 | no | none | UNCHANGED (file not changed) |
| RV-D5 ambient trace id | core/observability/tracer.py | 15 lines, 5..92 | no | none | UNCHANGED (file not changed) |
| RV-E1 outcome reporting (FZ-01) | core/orchestrator.py | 9 lines, 532..902 | yes, 5 hunks | none | UNCHANGED at the located code (file changed elsewhere) |
| RV-D3 interaction_id derivation | core/orchestrator.py | 2 lines, 65..221 | yes, 5 hunks | none | UNCHANGED at the located code (file changed elsewhere) |

The script derives locations by `git grep` at the baseline (a heuristic, since the register cites finding ids and not line numbers) and flags a finding when a diff hunk starts within six lines of a located
line. Full output with resolved SHAs: `analysis/ANALYSIS_OUTPUT.txt`.

## 4. What this does and does not show

- **Shows:** none of the located code was edited between the baseline and `main`. `interface/api.py` (six hunks) and `core/orchestrator.py` (five hunks) changed elsewhere; `core/runtime/execution_graph.py`,
  `core/observability/tracer.py`, `core/cognitive/intent.py` and `core/cognitive/planner.py` did not change at all.
- **Does not show that the findings still reproduce, or that they are resolved.** "Unchanged at the located code" is not a disposition. Resolved, regressed or still-open needs behaviour evidence (R07, AZ2).
- **Reachability changed (R04, from reading the diff and `interface/auth.py`):** the DEBT-025 authentication boundary is attached as the outermost middleware in `interface/api.py`. The module states
  "Default-on, fail-closed": every HTTP request must carry a bearer token except an explicit public allowlist, and in required mode the `Host` header must name this machine; opting out takes an explicit
  `disabled` setting. So a reproduction of RV-C1, RV-D4, RV-D5 or RV-E1 through the HTTP layer now needs authentication, and an unauthenticated probe is rejected before routing. The handlers are untouched.
- **Other changes on `main` since the baseline** (from the earlier drift records, not re-analysed here): the DEBT-043 clarification-response change in `core/orchestrator.py` (hunks away from the located lines), privacy
  containment, DEBT-042 and G4 memory-backend changes, and CI changes (including a Python 3.11 and 3.12 matrix with completion receipts). The draft PR #112 (more auth work) is not on `main`.
- Limits: the location heuristic; the register's own limits (e.g. RV-D4 verified on an ASGI client, not a real server); no behaviour was run.

## 5. Still to do for the reassessment

R03 (CI changes), R05 (privacy change) and R06 (documentation changes) are read-only and can be done without authorization; R04 should be finished by reading `interface/auth.py` against each finding's
preconditions; R07 and R08 need AZ2 (an authorized, token-bearing test of each finding on current `main`).

## 6. Files

`README.md` (this record); `analysis/analyze_r02.py`, `analysis/ANALYSIS_OUTPUT.txt`; `SHA256SUMS.txt` (every file above except itself; check with `cd <this directory> && sha256sum -c SHA256SUMS.txt`).
