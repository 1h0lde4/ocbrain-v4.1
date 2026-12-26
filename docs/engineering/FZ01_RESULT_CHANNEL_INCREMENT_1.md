# FZ-01 — structured result channel, increment 1

**Status:** IMPLEMENTED (increment 1). **Not independently verified; FZ-01 is not closed.**
Evidence is the test results in section 7: the implementing session's own runs plus the conclusions of the CI run on PR #146 (its logs were not read).

## 1. Governing decisions

* **FZ-D1, option (a)** (owner, accepted Oct 16, 2026; `KNOWN_ISSUES.md`, "Owner decision record"): preserve the public
  `handle() -> str` compatibility contract and provide a structured internal result consumed by the API. Do not change
  `handle()`'s return type and do not use a typed exception as the primary result channel.
* **FZ-D2, option (i)** is already implemented at the worker level (FZ-02): stalled and hard-deadline generations are
  failures, so they reach the orchestrator as `WorkflowResult.success is False`. This increment makes the orchestrator
  and `POST /query` honour that flag. It does not touch the two unaccepted outcomes (`EMPTY_RESPONSE`,
  `COMPLETED_WITH_PARTIAL_OUTPUT`).
* FZ-01 depends on FZ-02 failure classification and on the terminal API/streaming contract; the latter is not decided,
  which is why streaming and `/brain/v2/query` are out of this increment (R3).

## 2. The defect (reproduced before the change)

On the K4.2 branch `Orchestrator.handle()` never read `WorkflowResult.success`. A failed workflow produced
`answer = wf_result.output or ""`, an `orchestrator.query_completed` event with `outcome: "success"`, a persisted empty
interaction, and `POST /query` returned HTTP 200 with `success: true` and an empty answer. Reproduced by the review's
probes K3 and J2 on `main` `5642362` (AZ2 / R07, package `ME_AZ2_R07_HTTP_LAYER_MAIN_5642362_2026-12-09`).
The code comment at the DEBT-020 check named the gap ("this K4.2 branch has no equivalent of the legacy branch's
`if not wf_result.success` handling").

## 3. Design

| Piece | What it is |
|---|---|
| `core/orchestrator_result.py` | `OrchestratorResult` (frozen dataclass): `text`, `success`, `outcome`, `error_type`, `error_ref`, `metadata`. Outcomes: `success`, `workflow_failed`, `internal_error`. |
| `Orchestrator.handle_result()` | Structured entry point. Wraps the former body, now `_handle_impl()` (tracing decorator moved with it, so one `orchestrator_v3` span per query). |
| `Orchestrator.handle()` | Unchanged signature and `str` return type; returns `handle_result(...).text`. |
| `Orchestrator._as_result()` | The single place where a plain `str` from a not-yet-classified path becomes today's ordinary success. |
| `interface/api.py` `POST /query` | Consumes `handle_result()`. A classified failure is HTTP 200 with `success: false`, the already-public wording `I encountered an internal error. Check logs for details.` and the already-public code `internal_error` (constants shared with the exception path), plus `meta.error_id` = the opaque reference when one exists. `result.text` is never echoed. |

**Event/result consistency (limited to what this increment classifies):** a classified failure emits `orchestrator.query_failed`
(never `query_completed`), and the result's `error_type` and `error_ref` equal that event's payload. `outcome` is not an event
field: it is derived from the classification (`WorkflowFailure` -> `workflow_failed`, a contained exception ->
`internal_error`). The guarantee does not extend to the unclassified paths of section 6: planner and compilation rejections
already emit `query_failed` while the result says success, so the result cannot in general be reconstructed from the event
history (that is part of decision R1).

## 4. Behaviour changes (the complete list)

`handle()` returns exactly what it returned before, on every path: decision R5 is deferred, not taken.
The observable changes are these.

| Path | Before | After |
|---|---|---|
| K4.2, workflow failed (`success=False`, no DEBT-020 constraint violations) | event `orchestrator.query_completed` with `outcome: "success"`; an empty or partial interaction written to memory, short-term context and the shadow learner; `/query` answered `success: true` | event `orchestrator.query_failed` (`error_type`, `error_ref`, `execution_id`, `execution_path`); **no interaction record, no short-term context entry and no shadow-learning call**; the evaluation and reflection records written by the unchanged post-execution hooks **are still persisted** (evidence of the failure); `/query` answers `success: false`, `error: "internal_error"`, the standard wording and `meta.error_id`. `handle()` still returns the workflow's output (usually `""`) |
| K4.2, contained unexpected exception | same text, `query_failed` event | same text and event; `success=False` in the result; `/query` as above, without `error_id` (this site has never minted one) |
| Legacy branch, workflow failed | legacy text, `query_failed` event | same text; the event gains `error_ref`; structured failure; `/query` as above |
| Legacy branch / bridge, contained unexpected exception | legacy text | same text; structured failure |
| Shadow-learning exception (K4.2, legacy, bridge) | propagated to the containment: the caller got the apology and a `query_failed` event although the answer had already been produced and (on K4.2) persisted | logged (`Shadow learning failed ... error_type=<type>`, never the message) and dropped; the request outcome is unaffected. Same policy as the non-blocking context save and memory write before it |
| K4.2 success, DEBT-020 constraint note | unchanged | unchanged; the constraint list is exposed in `metadata["constraint_violations"]` |

Unchanged on purpose: the post-execution hooks (EvaluatorWorker, ReflectionWorker) and every R1 path (section 6), which are pinned by tests.

## 5. Impact analysis

* **Architecture:** additive (one module, one method pair, one helper). No runtime-model change (the four-process model is untouched).
* **Governance:** no new authority boundary, capability or autonomous side effect; no governor is bypassed.
* **Event sourcing / replay:** no new event type. `query_failed` is now emitted for runs that previously emitted `query_completed`;
  the payload gains keys additively (`error_ref`; on K4.2 also `execution_id`, `execution_path`). Replays of old histories are
  unaffected. The result/event agreement is limited as stated in section 3.
* **Observability:** the opaque `error_ref` joins the API response (`meta.error_id`), the event and the server log. A
  shadow-learning failure is now a WARNING log line (error type only).
* **Security:** the raw failure text stays in the log and on the internal event channel (CWE-209); regression-tested for
  `handle_result().text`, the `/query` answer and meta. `/query` never echoes `result.text` on failure, so a workflow's partial
  output cannot become an answer.
* **Compatibility:** `handle() -> str` and its return values are unchanged on every path. The `/query` response shape is unchanged
  and a failure uses only the existing public wording and code. Clients that treated every HTTP 200 as success will now see
  failures; that is the point of FZ-01.
* **DEBT-028 / ADR-KERNEL-10 (on `main`):** `WorkflowRuntime.execute()` returns `success=False` with `metadata["claim_failure"]`
  when another caller holds the instance claim; on the K4.2 branch that is now a classified failure like any other. Not
  separately tested here.
* **Data:** a failed K4.2 run no longer writes an interaction record, a short-term context entry or a shadow-learning call.
  Evaluation and reflection records are still written.
* **Rollback:** revert the commits. Nothing migrates; `handle_result()`, the helper and the new module are additive.

## 6. Deliberately not classified or decided: open decisions for the owner

R5 and R6 are **deferred by construction, not decided**: the code publishes nothing new for either. Today the R1 and R2 paths
return `success=True`.

| ID | Question | Why it is open |
|---|---|---|
| R1 | Should governance blocked/escalated replies, `PlannerRejection`, `CompilationRejected`, the ADR-KERNEL-07 clarification request and its presentation-failure fallback, and the "unclassified" reply be failures? | Planner and compilation rejections and the clarification presentation failure already emit `query_failed`, so event/result consistency argues for failure; a clarification request is a completed clarification by design. Governance reject/escalate, planner rejection, compilation rejected and unclassified are pinned unchanged by `TestR1UnclassifiedPathsPinnedUnchanged`; the clarification paths are not covered by a test. |
| R2 | Should a DEBT-020 constraint miss (output kept with a note) be `success=False`? | DEBT-020 chose to keep the output; the structured flag may need a third state. Pinned unchanged. |
| R3 | Streaming (`_stream_response`) and `core/brain_api.py` `/brain/v2/query` still use `handle()`. | The latter's `QueryResponse(answer, latency_ms)` has no `success` field; adding one changes a public contract tied to the undecided terminal API/streaming contract. |
| R4 | HTTP status for a failed query: 200 with `success: false` (today's pattern) or a 5xx? | Public contract. |
| R5 | What should `handle()` return after a K4.2 workflow failure? | Today the workflow's output (usually `""`), so `main.py` and other callers still see an empty answer after a failure; the legacy branch returns an error message with an opaque reference. Changing it alters what existing callers receive. Pinned unchanged by `test_handle_is_unchanged_for_existing_callers_pinned_pending_R5`. |
| R6 | Which error code and wording should API clients see for a failed query? | Only the existing `internal_error` code and wording are published. A finer vocabulary (`workflow_failed`) exists in the structured result but is not exposed; once published it is a contract. |

## 7. Verification (implementing session only; author-reported, not independently executed)

Environment: Python 3.12.3 only (3.11, which CI also runs, is not available here); CI's 2026-11 package pins without the
torch/CUDA chain and no embedding model; one CPU. Behaviour that depends on the embedding model is not exercised.

* **Integrated base:** `main` `4fb2de7` merged into the branch by a history-preserving merge (no rebase), without conflicts.
  `KNOWN_ISSUES.md` was the only overlapping file; `main` had changed only its DEBT-028 row, and the FZ-01 entries were re-read
  against the merged file.
* **New tests:** `tests/test_fz01_result_channel.py`, 29 tests: the result type; the K4.2 failure including the exact persistence
  invariant (no interaction record, context entry or shadow-learning call; evaluation and reflection records still written);
  shadow learning as a best-effort hook; contained exceptions on the three sites (the K4.2 one injected in workflow execution,
  a critical step before persistence); DEBT-020 pinned unchanged including `success is True`; the legacy branch and bridge;
  the R1 paths pinned unchanged (governance reject, governance escalate, planner rejection, compilation rejected, unclassified);
  the `/query` consumer. `tests/test_api_error_disclosure.py` was updated so its fake orchestrator still tests redaction.
* **Mutation check:** 16 deliberate defects were applied to scratch copies and all 16 were detected by the new tests,
  including: the original bug re-enabled, shadow learning no longer best-effort, the shadow log leaking the message, the API
  echoing the orchestrator's text or publishing `workflow_failed` (R6), and the unclassified default or the DEBT-020 case
  becoming a failure (R1, R2).
* **Full suite.** Untouched `main` `4fb2de7`: 9 failed, 3164 passed, 2 skipped, 1 xfailed. This branch: 8 failed, 3195 passed,
  1 skipped, 1 xfailed. The 8 failures are the same sandbox-namespace tests that fail on untouched `main` in this environment
  (they need namespaces this sandbox cannot create); there are no new failures. The ninth baseline failure
  (`test_token_file_is_git_ignored`) passes here only because the work tree is a git checkout.
* **Scratch integration onto current `main`** (`18db156`, 2026-12-15, in a throw-away worktree, author-reported): this branch
  merged onto `main` gave 8 failed, 3496 passed, 1 skipped, 1 xfailed, against 9 failed, 3465 passed, 2 skipped, 1 xfailed on
  untouched `main`; the same 8 environmental failures and no new failure.
* **CI (PR #146, run 49504053850, 2026-12-15, PR head `88666a3`):** `tests (3.11)`, `tests (3.12)` (each with its gate step),
  `token-acl-windows`, `workflow-claim-windows`, `drift-and-ownership` and the aggregate `tests` job all concluded `success`.
  The implementing session could not read the logs from its sandbox, so no test counts are quoted.
* **Not verified:** CI test counts (the logs were not read); real
  provider or model behaviour; streaming and the mounted `/brain/v2` route (unchanged by design); the ADR-KERNEL-07
  clarification paths (no test); a DEBT-028 claim failure through this branch.

## 8. Next increments (suggested, each needs the decision it names)

R1 and R2 (classification), then R3/R4 with the terminal API/streaming contract, then R5/R6 (clients and vocabulary).
