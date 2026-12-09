# AZ2 / R07: finding-specific verification of the HTTP-layer findings on main `5642362` (2026-12-09)

**Status: EXECUTED in the reviewing session's sandbox. Evidence class: DERIVED (produced by the reviewing session; not independent).
The review disposition stays OPEN, NO PASS.** Nothing here accepts, closes or resolves a finding, changes a register, or implements anything.

- **Authorization:** the owner answered "Authorised" in the chat on 2026-12-08 to the question "Do you want to authorize AZ2, or have me do the read-only items first?" (after the 22:22 UTC push and before the first AZ2 work file, 22:27 UTC; the exact time was not recorded). The recorded runs are from 2026-12-09 (sandbox clock, UTC); a first execution that was discarded (section 5) ran earlier.
  AZ2 is defined in the reconciliation matrix as "Finding-specific verification on current `main` (R07)". Scope used: the review's own existing probes for the five
  HTTP-layer findings (RV-C1, RV-D3, RV-D4, RV-D5, RV-E1(i)) plus one small control probe. No repository file was changed (the trees are throw-away `git archive` extractions);
  no PR, merge or push is part of the execution.
- **Baselines:** review base `2491ae469edd6ef1267a14604c4f8f40d698f7ea` (control) and `main` `5642362e12d236c681158cc47d7e3a87a614e784` (tested).
- **Verification script:** `analysis/verify_r07.py`, 34 checks, exit 0 (`recorded/VERIFY_R07_OUTPUT.txt`). It fails if any check fails or if the count is not 34.

## 1. What was run

15 recorded runs (`recorded/RUN_INDEX.tsv`), each in a clean extraction, `HF_HUB_OFFLINE=1`, a throw-away random API token per run (never recorded):

| Where | What | Runs |
|---|---|---|
| baseline `2491ae4` | the five original probes, unmodified, plus the control probe | 6 |
| main `5642362` | the five original probes, unmodified, plus the control probe | 6 |
| main `5642362` | probes I, J2 and K adapted for authentication only (a bearer token and Host `127.0.0.1` instead of `t`); `probes/adapted/DIFFS.txt` is the complete diff | 3 |

The adaptation is mechanical (`analysis/make_adapted.py`, every substitution has an asserted match count). Probes J3 and J4 make no HTTP call and were not adapted.
The control probe (`probes/new/probe_auth_control.py`, new) sends `GET /executions/{id}` four ways: no credentials, a wrong token, a valid token with a non-local Host, a valid token with a local Host.

## 2. The authentication boundary, observed (R04 as behaviour)

| Request to `GET /executions/{id}` | baseline | main |
|---|---|---|
| no Authorization, Host 127.0.0.1 | 200 | 401 |
| wrong bearer token, Host 127.0.0.1 | 200 | 401 |
| valid token, Host `t` | 200 | 400 |
| valid token, Host 127.0.0.1 | 200 | 200 |

The unmodified HTTP probes therefore cannot reach a handler on `main`: probe I stopped on `AssertionError: 400`, J2 got 401 on all five of its HTTP calls, and every HTTP call in K got 400
(checks A3 to A5). Reachability is narrower. Whether a token holder is inside the threat model for each finding is the owner's question, not something these runs decide.

## 3. What the executed probes show on `main` (authenticated, local Host)

Compared with (a) the same probes unmodified on the baseline and (b) the review's original recorded outputs read from the committed bundles. After normalising random identifiers
the outputs are equal in all ten comparisons (checks B1 and B2); the two memory figures in probe I are within 1% of the recorded values (B3).

| Finding | Observation on `main` 5642362 | Checks | Status (review vocabulary; describes the observation, not closure) |
|---|---|---|---|
| RV-C1 registry | A repeated `execution_id` reuses one graph object and the failed second run overwrites the completed first (`DUP-1`: failed / a failed / b pending); concurrent runs share one graph; 2000 unknown-id GETs add 2000 graphs and 2000 queues (about 4.8 KB per request, 4.2 KB in the second batch) with no eviction API; after a restart (7 persisted events) the registry has no graph, a fresh one projects as `pending` and the events endpoint delivers nothing | C1 to C4, B2.1, B3 | VERIFIED on `main` for an authenticated caller. Unauthenticated callers are refused (A2) |
| RV-D3 interaction_id | Two identical queries share one `interaction_id`, a different query gets another (3 queries, 2 distinct) | C5, B2.3 | PARTIALLY VERIFIED: sharing reproduced. The digest derivation (first 32 of 64 hex characters of the SHA-256 of the query text, also passed as `session_id`) is not exercised by the probe; it rests on source reading, and the located code is unchanged (R02) |
| RV-D4 identity | `/query` with a client `execution_id`: `execution_id` differs from `instance_id`; `/brain/v2/query` (none supplied): they are equal; `execution.completed` has two payload schemas (`request_id` and `execution_id`); none of the 8 listed event types carries both ids | C6 to C9, B2.3, B2.4, B2.5 | VERIFIED (ASGI client, not a real server). "No event carries both ids" is checked for 8 event types only, not exhaustively |
| RV-D5 trace id | Real uvicorn, valid token: four `/query` requests (two sequential, two concurrent, one keep-alive connection) see four distinct ambient trace ids | C10, B2.2 | VERIFIED (HTTP, harness-limited, as in the register). Non-HTTP callers: NOT VERIFIED (not run) |
| RV-E1(i) outcome reporting | Failing adapter: the workflow reports `success=false` but `orchestrator.query_completed` says `success` and `/query` returns HTTP 200, `success: true`, empty answer. Reproduced over real uvicorn (repo fixture's failing adapter) and over the real `ModelRouterAdapter` with a fake router raising or returning an `ExecutionOutcome` failure; a normal router answer gives success and the text | C11 to C14, B2.3 | VERIFIED on `main`. RV-E1 (ii) hard deadline, (iii) progress-event write failure and (iv) constraint violations are workflow findings outside this run |

`KNOWN_ISSUES.md` on `main` still records FZ-01 as "OPEN, implementation not started" (R06); the executed observation (i) is consistent with that.

## 4. What this does not show

- **No resolution or regression verdict, and no overall disposition.** These are observations of behaviour on one commit in one environment.
- **Fakes and stubs:** the LLM calls and the capability adapter are faked as in the repository's own runtime-integration fixture; K3 uses the real `ModelRouterAdapter` over a fake router. No real provider, real model or real embedding model ran.
- **Transport:** probes I and K use the ASGI test transport (no real network); J2 runs a real uvicorn on localhost with one httpx client, two concurrent requests at most. No load or race testing.
- **Environment:** Python 3.12.3 (CI used 3.12.15 and now also runs 3.11); package versions are the CI pins of the 2026-11 run for `4a4783c` (AZ1 recipe), not pins from a CI run of `main`; the 19-package torch/CUDA chain is absent; no route to Hugging Face; one CPU. Behaviour that depends on the embedding model is not exercised.
- **PR #128 (C-a):** every workflow run in these probes goes through `ExecutionRuntime`, which on `main` includes C-a. The observations equal the baseline's, so nothing here suggests C-a changed these paths. This is not a test of C-a, and the cancellation and deadline findings (RV-A, RV-B) were not re-run (they are outside the five findings and touch issue #105, owned elsewhere).
- Memory figures per request are indicative (tracemalloc, one process).
- The throw-away API token existed only in the sandbox; it is unrelated to any GitHub token and appears in no record (scan: no bearer-token-shaped string in `recorded/`).

## 5. Process notes and corrections

1. The first execution of the runner was discarded as the recorded run: its tree-integrity check used `xargs` without null delimiters and silently skipped file names containing spaces. The runner was fixed (null-delimited manifests, a `tree_diff.py` helper) and run again on freshly extracted trees; the recorded run is the second. The same script over the first execution's outputs also gives 34 of 34, so the result is not specific to one execution.
2. Tree integrity after the runs (`recorded/TREE_INTEGRITY.txt`): **no source file changed** in either tree. One tracked data file (`data/context.sqlite`) was rewritten by the application and five runtime files appeared under `.data/`, identically in both trees (the helper exits 1 on any changed file, so its exit status 1 here reflects that data file, not code).
3. The order of the three interaction ids in K1 depends on how three concurrent calls are scheduled; it differed between the two executions while the values and the 2-distinct result did not. The comparison therefore sorts K1's list; reordering alone does not fail the script, changing a value does (tested).
4. `EXPECTED` was first set to 33 instead of 34; the script's own count guard caught it. An early tamper test of check C4 used a `sed` that changed nothing and so reported a false green; it was redone in Python with an assertion that the record changed, and now fails C4 as it should.
5. False-green tests run: flipping one RV-E1(i) observation (fails C12 and B2.3), swapping the refused outputs in for the adapted ones (non-zero exit), an empty `recorded/` (non-zero exit), a changed D4 status and wording (fails C4). The last two crash with an exception rather than print FAIL; the exit status is still non-zero.

## 6. Reproduce

Needs a clone with `origin/main` and the base, and the venv recipe in `environment/INSTALL_RECORD.txt` (pins from `ME_AZ1_SIX_FILE_RUN_2026-11-24`, `pip install --no-deps`; start it detached, a foreground install can be killed by a tool timeout):

1. `git archive 2491ae469edd6ef1267a14604c4f8f40d698f7ea` and `git archive origin/main` into two clean directories.
2. `python3 analysis/make_adapted.py <this package>` (rebuilds `probes/adapted/`).
3. `bash analysis/run_all.sh <this package> <baseline tree> <main tree> <venv python>` (about 40 seconds).
4. `python3 analysis/verify_r07.py <this package> <artifacts directory>` (exit 0 only with 34 of 34).

## 7. Files

`analysis/` (`make_adapted.py`, `run_all.sh`, `tree_diff.py`, `verify_r07.py`); `probes/original/` (five original probes, byte-identical to their bundle members, hashes checked), `probes/adapted/` (three adapted copies and `DIFFS.txt`),
`probes/new/probe_auth_control.py`; `recorded/` (stdout, stderr and exit code per run, `RUN_INDEX.tsv`, `TREE_INTEGRITY.txt`, `VERIFY_R07_OUTPUT.txt`); `environment/` (versions, `pip freeze`, pins used, sandbox facts, tree sources);
`SHA256SUMS.txt` (everything above except itself).
