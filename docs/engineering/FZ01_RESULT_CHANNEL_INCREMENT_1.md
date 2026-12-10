# FZ-01 — structured result channel, increment 1

**Status:** IMPLEMENTED (increment 1). **Not independently verified; FZ-01 is not closed.**
Evidence is the test results in section 7, run by the implementing session only.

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
| `interface/api.py` `POST /query` | Consumes `handle_result()`. A failure is HTTP 200 with `success: false`, `error` = the outcome code, `meta.error_id` = the opaque reference (same shape as the existing exception path). |

**Rule that keeps the result honest:** the result is derived from the same fact the orchestrator records as its terminal
event. A classified failure emits `orchestrator.query_failed` (never `query_completed`); `error_type` and `error_ref`
in the result equal the event payload. The result can be reconstructed from the event history.

## 4. Behaviour changes (the complete list)

| Path | Before | After |
|---|---|---|
| K4.2, workflow failed (`success=False`, no DEBT-020 constraint violations) | `handle()` returned `""`; event `query_completed` `outcome: "success"`; empty interaction persisted to memory, short-term context and the shadow learner; `/query` `success: true` | `handle()` returns `Sorry, I encountered an internal error: WorkflowFailure (ref <uuid>)` (the legacy branch's existing text); event `query_failed` with `error_type`, `error_ref`, `execution_id`, `execution_path`; **nothing is persisted**; `/query` `success: false`, `error: "workflow_failed"`, `meta.error_id` |
| K4.2, contained unexpected exception | text unchanged | same text; now `success=False`, `outcome=internal_error`; `/query` `success: false`, `error: "internal_error"` (no `error_id`: this site has never minted one) |
| Legacy branch, workflow failed | text unchanged | same text; structured failure; its `query_failed` event gains `error_ref` |
| Legacy branch / bridge, contained unexpected exception | text unchanged | same text; structured failure |
| K4.2 success, DEBT-020 constraint note | text and events unchanged | unchanged; the constraint list is exposed in `metadata["constraint_violations"]` |

Unchanged on purpose: the post-execution hooks (EvaluatorWorker, ReflectionWorker) still run on a failed workflow, as
before. `handle()` changes for exactly one case: a K4.2 workflow failure returns an error message instead of `""`.

## 5. Impact analysis

* **Architecture:** additive (one module, one method pair). No runtime-model change (the four-process model is untouched).
* **Governance:** no new authority boundary, capability or autonomous side effect; no governor is bypassed.
* **Event sourcing / replay:** no new event type. `query_failed` is used for runs that previously (wrongly) emitted
  `query_completed`; the payload gains keys additively (`error_ref`; on K4.2 also `execution_id`, `execution_path`).
  Replays of old histories are unaffected.
* **Observability:** the opaque `error_ref` now joins the response, the event and the server log entry.
* **Security:** the raw failure text stays in the log and on the internal event channel and never reaches the caller
  (CWE-209); regression-tested (`stub failure` must not appear in `handle()` text, `/query` answer or meta).
* **Compatibility:** `handle() -> str` unchanged. `/query` response shape unchanged; a failure now carries
  `success: false`, `error` and `meta.error_id`, which the model already had. Clients that treated every HTTP 200 as success
  will now see failures; that is the point of FZ-01 and is called out in R5.
* **Data:** failed K4.2 interactions are no longer written to memory or the shadow learner (previously an empty answer was).
* **Rollback:** revert the commit. Nothing migrates; `handle_result()` and the new module are additive.

## 6. Deliberately not classified — open decisions for the owner

Not decided here, because each is a product or contract decision. Today these paths return `success=True`.

| ID | Question | Why it is open |
|---|---|---|
| R1 | Should governance blocked/escalated replies, `PlannerRejection`, `CompilationRejected` and the "unclassified" reply be failures? | Planner and compilation rejections already emit `query_failed`, so event/result consistency argues for failure; clarification replies argue against. |
| R2 | Should a DEBT-020 constraint miss (output kept with a note) be `success=False`? | DEBT-020 chose to keep the output; the structured flag may need a third state. |
| R3 | Streaming (`_stream_response`) and `core/brain_api.py` `/brain/v2/query` still use `handle()`. | The latter's `QueryResponse(answer, latency_ms)` has no `success` field; adding one changes a public contract tied to the undecided terminal API/streaming contract. |
| R4 | HTTP status for a failed query: 200 with `success: false` (today's pattern) or a 5xx? | Public contract. |
| R5 | Other `handle()` callers (`main.py` CLI, scripts) now receive an error message instead of `""` after a K4.2 workflow failure. | Compatibility judgment. |
| R6 | The `error` vocabulary (`workflow_failed`, `internal_error`) is now visible to API clients. | Naming is a contract once published. |

## 7. Verification (implementing session only)

Environment: Python 3.12.3; CI's 2026-11 package pins without the torch/CUDA chain and no embedding model; one CPU
(so behaviour that depends on the embedding model, and Python 3.11, are not exercised).

* New tests: `tests/test_fz01_result_channel.py`, 21 tests (result type; K4.2 failure; contained exceptions on three sites;
  DEBT-020 pinned unchanged; legacy branch; the `/query` consumer). Written before the implementation.
* **Mutation check:** 10 deliberate defects (the original bug re-enabled, raw error leaked, failed interaction persisted,
  API ignoring the flag or dropping `error_id`, each failure site misclassified, `handle()` text diverging) were applied
  to scratch copies; all 10 were detected by the new tests.
* Full suite, before the change (untouched `main` `5642362`): 9 failed, 3052 passed, 2 skipped, 1 xfailed.
  After the change: 8 failed, 3075 passed, 1 skipped, 1 xfailed. The 8 failures are the same sandbox-namespace tests that
  fail on untouched `main` in this environment (they need namespaces this sandbox cannot create); there are no new failures.
  The ninth baseline failure (`test_token_file_is_git_ignored`) passed only because the work tree is a git checkout.
* Not verified: a CI run on Python 3.11 and 3.12; real provider or model behaviour; the streaming and mounted
  `/brain/v2` paths (unchanged by design).

## 8. Next increments (suggested, each needs the decision it names)

R1 and R2 (classification), then R3/R4 with the terminal API/streaming contract, then R5/R6 (clients and vocabulary).
