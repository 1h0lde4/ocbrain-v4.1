# FZ-01 — Evidence Record

**Companion to:** *FZ-01 — Specification, Revision 5* (`FZ-01_SPECIFICATION_REV5.md`). This record holds the evidence and the review history; the specification cites it by identifier. It is not normative.  
**Baseline:** `e08f77e8f138f50d265a74ed4cc0157ad4cc2102` · **Prepared:** 2026-12-10 (addenda added later) · **Project state changed:** none.

## 1. Method and environment

- **VERIFIED** = established from executable source and/or an experiment; **INFERRED** = follows from code but was not executed; **UNRESOLVED** = not established.
- Scratch clone detached at the baseline; Python 3.12.3; lightweight dependencies only (core modules import without chromadb or sentence-transformers). **Python 3.11 and CI were not run.**
- Experiments use the repository's own harness (`_build_runtime_stack` in `tests/test_runtime_integration.py`), stubbing only the LLM boundary and the capability adapter. The reproduction scripts are in `repro/` next to this file.
- Baseline suites: the named regression suites plus `test_runtime_integration` and the two FZ-02 files, **89 passed**. `scripts/check_drift.py` passes.
- `main` later moved (see section 10). `e08f77e` remains the only basis of every acceptance criterion until a new base is pinned.

## 2. Findings F1–F17

| # | Finding | Evidence | Class |
|---|---|---|---|
| F1 | The K4.2 branch never reads `wf_result.success`; a failed workflow is reported as success | `orchestrator.py:549-556, 580, 676-681`; `api.py:235` hard-codes `success=True`; E-1 | VERIFIED |
| F2 | No structured result exists; `handle()` has 15 return sites and 1 raise path | returns at 251, 262, 430, 447, 522, 538, 544, 681, 697, 763, 791, 805, 841, 931, 940; `BackpressureGuard` raises before `query_started` | VERIFIED |
| F3 | Production runs K4.2; content-anchor is off | `settings.toml` `use_k42_frontend = true`; `main.py` wiring; `creative_content_anchor_enabled = false` | VERIFIED |
| F4 | A failed run executes success-only side effects and overwrites memory | E-2, E-3; `core/memory/backends/sqlite_storage.py:189` | VERIFIED |
| F5 | Evaluator and Reflection legitimately process failure evidence | `evaluator.py:172`; E-2 | VERIFIED |
| F6 | WorkflowRuntime early failures emit no terminal event and leave the root `running` | `runtime.py:520-530, 563-576`; E-4 | VERIFIED |
| F7 | Worker `execution.completed` is not a query-success signal | `execution_runtime.py:211-217`: `success`, `error`, `request_id`, no `execution_id` | VERIFIED |
| F8 | Query events carry only `interaction_id` (except `response_incomplete`) | emissions at `orchestrator.py:244, 255, 413, 441, 510, 527, 539, 676, 692, 758, 785, 800, 837, 926, 935` | VERIFIED |
| F9 | The live queue forwards raw payloads and the endpoint dumps them unfiltered | `execution_graph.py:172-173`; `api.py:281-282`; E-7 | VERIFIED |
| F10 | Multi-module streaming misreports outcomes | `api.py:424-436`; E-5 | VERIFIED (success-path duplicate terminal INFERRED) |
| F11 | Terminal-reporting code is not exception-contained | `progress.py:55-57`; contrast `orchestrator.py:171` | VERIFIED (source) |
| F12 | Registry and endpoint have no backfill and can wait forever | `execution_graph.py:161, 176-188`; `api.py:283-286` | VERIFIED (source) |
| F13 | Callers | `api.py:231, 424`; `brain_api.py:122, 181`; `main.py:451`; `scripts/integration_check.py` (3); tray never calls `handle`; 22 test files; CLI reads only `answer`; UI always streams | VERIFIED |
| F14 | FZ-02 pinned semantics; `DEC-02` has no occurrence anywhere in the baseline | `model_router_adapter.py` pinned mapping | VERIFIED / UNRESOLVED (id) |
| F15 | Test and gate facts | AST signature test reads the `handle` node; no test asserts the `orchestrator_v3` span; no integration test of multi-module streaming, the live endpoint or orchestrator-level `response_incomplete`; DRIFT-07 pins `(file, event type)` pairs (`check_drift.py:421-437`) | VERIFIED |
| F16 | The constraint-violation path emits two query-level events with conflicting meaning | `orchestrator.py:587` then `:676-680` | VERIFIED (source) |
| F17 | Residual disclosure already in the baseline (out of scope) | exception class names in K2.2 and legacy answers (`:805`, `:940`) | VERIFIED |

## 3. Verifications V-1…V-16

| ID | Fact | Citation |
|---|---|---|
| V-1 | A genuine node failure never carries constraint violations: the list starts empty and is filled only `if success and definition.constraints`; a violation then forces `success=False`. An existing test pins it | `runtime.py:610, 622-628`; `tests/test_debt_020_false_completion.py:259` |
| V-2 | The legacy path classifies with `top_k=2`, so P14 sees at most two results and zero is unreachable; a partial failure is one valid plus one error and the merger appends the error text; its text-dropping branches are unreachable from P14 | `orchestrator.py:835-841`; `merger.py:41-49, 56-57` |
| V-3 | `error_ref` is `str(uuid.uuid4())` and the raw text is logged under it | `core/error_ref.py:36` |
| V-4 | ShadowLearner appends `{timestamp, query, answer, module, confidence, meta}` to `.data/learning/shadow_dataset.jsonl` only when `confidence >= 0.7`; no outcome field; nothing in the repository reads the file; K4.2 passes planner confidence, the legacy call hard-codes `1.0` | `core/shadow/shadow_learner.py`; `orchestrator.py:669, 778, 919` |
| V-5 | Routed-event inventory: only ProgressMonitor events, root events, StreamingAPI events and (after FZ-01) orchestrator events carry `execution_id`; worker-level `execution.completed` and `workflow.started/completed/resumed` do not and are not routed | `progress.py:55-73`; `runtime.py:640`; `execution_runtime.py:211-217` |
| V-6 | Web UI: tokens render into the response bubble; an error frame throws and the catch adds a separate `Error: <code>` bubble; frames with neither `error` nor `token` are ignored; an empty answer shows `No response.` Not run in a browser | `index.html:411-416, 420, 483-489` |
| V-7 | Each `record_*` updates the graph, then performs a bare append, so a failed append raises with node state already updated | `progress.py:43-57` |
| V-8 | Constraint messages are built from the measure name and numbers, with no output text | `runtime.py:187-188` |
| V-9 | Nothing sets a root to `cancelled`; the only hits are the enum, its terminal timestamp and the endpoint predicate; the watchdog uses `record_failure` | `execution_graph.py:21, 101`; `api.py:284`; `watchdog.py:193` |
| V-10 | Graph semantics: `update` stamps `updated_at` on every change; `add_node` refreshes the **parent's** `updated_at`; `completed_at` (default `0.0`) is set only on terminal transitions; `create` returns the existing graph for a repeated ID; WorkflowRuntime resets the root to `running` on reuse | `execution_graph.py:84, 96, 99-103, 153-158`; `runtime.py:494` |
| V-11 | Queue semantics: `maxsize=256`; `_on_event` keeps enqueuing after a terminal event and drops the **oldest** item when full; queues are never closed or pruned; the consumer waits without a timeout | `execution_graph.py:161, 168, 172-188` |
| V-12 | EventStream: `query` orders by sequence descending and applies LIMIT before any caller filter; `replay` is an unbounded ascending scan; `subscribe` and `unsubscribe` are public; `append` persists, then notifies; subscriber errors are contained. Wiring: the composition root passes the `get_event_stream()` singleton to the Orchestrator and WorkflowRuntime | `event_stream.py:281, 303-308, 381, 396, 435, 448, 451-468`; `main.py:233`; `orchestrator.py:127`; `runtime.py:263` |
| V-13 | The CLI's post helper handles 401, then calls `raise_for_status()`; the CLI prints only `answer`. A non-2xx response would therefore raise instead of printing the failure answer | `interface/cli.py:33-39` |
| V-14 | Authority and documentation: the K4.2 contract-evolution and diagnostic specification (dated 2026-08-14; authority status not established) plans `FailureRecord` and `reason_code`s and says the orchestrator's ad hoc `error_type` strings are to be replaced; `FailureRecord` does not exist in the baseline. The Kernel section 15 event table lists `orchestrator.query_completed` ('Request finished') and `orchestrator.query_failed` ('Request error') at lines 727-728. ADR-K3.5-01 requires EventStream for events. The drift gate declares contract-class ownership | `docs/architecture/K4_2_CONTRACT_EVOLUTION_AND_DIAGNOSTIC_ARCHITECTURE_SPECIFICATION.md:824`; `KERNEL_ARCHITECTURE_v1.0.md:727-728`; `scripts/check_drift.py` |
| V-15 | On K2.2 (P11) and legacy (P14), a module that **raises** becomes a `RouteResult(source='error')` whose text is `[Error in <module>: <ExceptionType> (ref <uuid>)]`: the exception type name and an opaque reference, with the message logged server-side. A module that **returns** an error-bearing `RouteResult` supplies its own text and was not examined | `core/orchestrator.py:861-862`; `core/workers/planner.py:181-182`; `core/error_ref.py:36` |
| V-16 | Persistence semantics: see section 10 | — |

## 4. Experiments E-1…E-11

| ID | What was run | Result |
|---|---|---|
| E-1 | Real `/query` (direct call and TestClient with auth opt-out), real K4.2 Orchestrator, WorkflowRuntime and ExecutionRuntime, failing adapter | HTTP 200, `success=true`, `answer=''`, `error=null`; events: root `execution.failed`, `workflow.completed success=False`, then `orchestrator.query_completed outcome=success` |
| E-2 | Side effects after the same failure | `context.save` and interaction `memory.write` called with `''`, `shadow_learner.record_interaction` called; Evaluator and Reflection ran; evaluation recorded `goal_completed=False` |
| E-3 | A successful run, then a failing run for the same query | L1 content went from the good answer to `''`: the failed run overwrote it |
| E-4 | `WorkflowRuntime.execute` with an invalid definition, and with `_execute_from` raising | no `execution.failed`, no `workflow.completed`; root `running` |
| E-5 | Multi-module `_stream_response` with a failing stack, and with a stub returning governance text | SSE carried only `[DONE]`; EventStream held root `execution.failed`, `query_completed success`, then a StreamingAPI `execution.completed` for one ID; graph root `failed` while the response node `completed`; governance text streamed as tokens, then `execution.completed`, root left `pending` |
| E-6 | A request-scoped `EventStream.subscribe` handler in four scenarios (Option F; not adopted) | normal success recorded `execution.completed`; normal failure recorded `execution.failed`; with the root terminal **status** append forced to fail, nothing recorded; with the root terminal **event** append forced to fail, nothing recorded (`handle()` returned `''`); no handler left subscribed |
| E-7 | Raw-error sentinel injected in the failing adapter | the baseline live queue (5 items) held **no** sentinel; it appeared only in worker `execution.completed` and `system.checkpoint` (no `execution_id`) and in the graph node `failure_message` |
| E-8 | The append of the root terminal `execution.node.status` forced to fail, with a failing and a succeeding adapter | both returned the P09 sentence; the graph root was terminal (`failed`, `completed`); no `execution.completed|failed` was persisted; none reached the live queue |
| E-9 | Baseline live-queue inventory for a K4.2 success and a K4.2 failure with a pre-created graph | 5 items each: `execution.node.status` three times, then `execution.node.completed` (success) or `execution.node.failed` (failure), then the root `execution.completed` or `execution.failed`. Node events carry `execution_id, node_id, parent_id, status, summary, current_action, progress, progress_units, updated_at, last_progress_at, metadata` (`metadata` is `{}` unless a caller passes one); root events carry `execution_id, node_id, status, summary`. **No `cognitive.*` or other event type carried `execution_id`**; the persisted types carrying it were the same set |
| E-10 | Model check of the Option F reconciliation rules (not adopted; superseded by E-12) | 1152 starting states: no violation of at most one helper emission, no emission after an observed event, no opposite-type emission, no rewrite of a fresh terminal status; it also exposed a false-alarm warning rule, fixed in the specification |
| E-11 | A new `core/query_result.py` (enum plus frozen dataclass) added untracked to a scratch clone, then `scripts/check_drift.py` run with and without it; the file was removed | Both runs exited 0 with no violations: a new contract module needs no drift-gate declaration. The orchestrator constructing `QueryResult` was not part of this experiment, so the check is repeated on the candidate (AC-13) |

## 5. Review ledger

Review rounds by the author and by external reviewers. Dispositions are stated honestly, including findings that did not hold as stated.

| Round | Findings | Disposition |
|---|---|---|
| 1 | Second-pass audit S-F13…S-F26 | 13 valid. **S-F13 did not hold as stated:** `orchestrator.query_failed` already matches the `orchestrator.` projection prefix; the packet's unprefixed shorthand caused it. S-F20 resolved by evidence (V-1). Own findings: an allowlist projection module already exists; three wrong citations; F9 was asserted, not tested (E-7); a pre-existing snapshot disclosure (O-1); the first READY verdict was premature |
| 2 | Third audit C-01…C-07, ShadowLearner, B1–B10 | C-02 and C-07 resolved by evidence (V-1, V-2); ShadowLearner disposition now rests on source (V-4); terminal-emission rule rewritten around X1; projection made allowlist-by-type and fail-closed over a completed inventory; alternatives given contracts or withdrawn; ABSTAINED invariant fixed |
| 3 | Fourth review, eleven points | **P1 reproduced** (E-8); K2.2 limitation confirmed (L-1); preflight confirmed outside every `try`; SSE outcome frame added; register made exhaustive; T-32 restated; envelope fields and X1 wording fixed |
| 4 | Fifth review: idempotency of the Option F evidence lookup | Limit case confirmed (`event_stream.py:281`); lookup replaced by a request-scoped subscription (E-6); concurrent reuse bounded as A-3; K2.2 wording qualified |
| 5 | Sixth review: rule-1 counterexample and boundaries | Confirmed; helper split into a status step and an emission step; cancellation excluded (V-9); subscription scope and identity defined; owner-acceptance wording corrected; A-4 added; AC-17…AC-21 added |
| 6 | Seventh review: freshness boundary, queue retention, notification loss | **The `updated_at` freshness rule was refuted** (V-10: `add_node` refreshes the parent's `updated_at`) and replaced by an equality test against a snapshot; the 'terminal event cannot be dropped' claim corrected to 'not protected after enqueue' (V-11); notification loss and the timestamp tie registered in A-4 |
| 7 | Consolidation | One specification, one register, this record |

**Errors in earlier revisions, corrected:** `api.py:265` cited for stream-path graph creation (it is `:219`); a wrong memory-storage path; DRIFT-07 range; the claim that `project_node` truncates `summary` and `current_action` (it truncates only `failure_message`); `execution.cancelled` listed as a root producer (none exists); ShadowLearner confidence described as planner confidence everywhere (legacy hard-codes `1.0`); the V-2 merger description (unreachable branches); the `updated_at` freshness rule.

## 6. Outstanding evidence

- **No FZ-01 test has been run.** Rows marked [S] or [N] in the specification's matrix (B.14) are source-level or new.
- Verified against source only: the Option S helper, T-46, T-54 to T-59, the SSE outcome frame, the preflight boundary, the delivered-event table, the post-terminal event count (fewer than ten, INFERRED).
- Demonstrated in a scratch clone: E-1 to E-13 as described, using existing APIs; nothing was implemented.
- Not examined: Python 3.11 and CI; the web UI in a browser; the cause of `quality_score` reading 1.0 on a failed run (O-3); the real helper and guard (E-12B).
- Unresolved identifier: `DEC-02` (confirmed by the owner as the two pinned FZ-02 outcomes, A-2).

## 7. Addendum — eighth review pass

| ID | What was run | Result |
|---|---|---|
| E-9 | (see section 4) | — |
| V-13, V-14 | (see section 3) | — |

**Round 8 (author's own pass).** About 120 citations re-read, none wrong. Four errors fixed in the specification: the warning rule compared the observed type with `intent` (it would fire on every INCOMPLETE query); the consolidation dropped the status-step call and the repair payload; the exception branch lacked `meta.outcome` and `meta.code`; the Q3 consequence for the CLI was unverified. Two owner decisions added: **RT-i** (the reconciliation helper's append-failure repair sits against the original task's boundary of 'no new reliability, retry, event delivery or retention subsystem') and **A-5** (alignment with the planned K4.2 Diagnostic architecture). An impact statement was added, as the project's change rules require.

## 8. Addendum — owner dispositions

**Recorded:** RT-i accepted (Option S, the minimal reconciliation helper) and A-5 accepted; then 'follow your recommendation' for every other open entry (Part F of the specification).

- The Option F contract (evidence subscription, root snapshot, freshness rule, repair emission; B.9 C to F, tests T-47 to T-55, AC-18) is **not part of the adopted design**. It is preserved in the Claude Docs history of the specification (rev 13) and summarized in sections 4 and 5.
- **E-6** and **E-10** remain as evidence for Option F only.
- **E-8** is now a documented residual under A-4: with Option S the helper never touches a terminal root.
- **E-4, E-5, E-9** are the evidence for Option S.

**Date correction.** Earlier revisions carried dates (2026-12-06, 2026-12-08) that were wrong; owner dispositions are dated 2026-12-10, the day the memory record shows them. Later documents carry approximate dates; the device date at the time of the last edits was 2026-12-13.

## 9. Addendum — Revision 5.2 review

An independent review of Revision 5 (specification only) raised eight findings; the source-level checks behind the corrections:

| ID | Fact | Citation |
|---|---|---|
| V-15 | see section 3 | — |

| ID | What was run | Result |
|---|---|---|
| E-11 | see section 4 | — |

**Round 11.** Eight findings, all verified, none reopening a decision: the objective was narrowed to failures visible to the Orchestrator (L-1); AC-9 was rewritten to match Option S; the disclosure guarantee was limited to the remediated surfaces and P11/P14 were checked (V-15); an outcome crosswalk was added; E.2 and T-56 were corrected; the persistence of INCOMPLETE output was stated; the drift-gate question was answered by experiment (E-11); superseded alternatives were removed from normative text.

## 10. Addendum — E-12, V-16, revalidation (E-13)

**V-16 — persistence semantics.** The execution graph registry is in memory, so root status is not durable and a restart leaves no graph. `ProgressMonitor.record_status` updates the graph first and then appends the status event (V-7), so a raised status step normally means the graph is already updated. A graph update that raises needs an injected fault. `EventStream.append` runs the insert and commit in an executor, then notifies; an ordinary store exception therefore means no event was written, and only a cancellation (a BaseException, which the contained `except Exception` does not catch) can leave a persisted event with a raised error. Option S has no retry, so that ambiguity cannot produce a duplicate within an invocation.

**E-12 — finite-state model of the adopted Option S specification** (`repro/e12_model_check_option_s_helper.py`). It models the **specification**, not production code: the helper and its once-per-request guard do not exist, so the guard is verified only by test T-58. An earlier version overstated this: it assumed the terminal states, checked only that six non-terminal states existed, and modelled the guard as a choice between one and two calls. A review found those defects; the script was rewritten.

| Layer | Result (identical at the baseline and at main `c16b315`) |
|---|---|
| E-12A taxonomy | Terminal status is derived from production behavior: `ExecutionGraph.update` stamps `completed_at` (default `0.0`) only for `completed`, `failed`, `cancelled`. The non-terminal set is exactly `pending, running, stalled, recovering, waiting, blocked`, equal to the six states T-56 names (set equality, not a count) |
| E-12C sequential reuse | 1296 cases (9 initial statuses, two invocations, every outcome pair, status-step outcomes ok, append-fails and update-fails, emission ok or fails). Emission over a terminal root: 0. Two terminal events with production-reachable outcomes: **0**; with an injected graph-update failure only: 72 (36 of them contradictory types). A non-terminal root with an event: 0 production-reachable, 72 injected. A terminal root set by the helper with no event, the accepted E-8 residual: 336 |
| E-12C overlapping invocations | all 20 interleavings of check, status and emit for two invocations (intents failed and completed): 12 emit twice and 12 emit contradictory types, the registered A-3 concurrent-reuse residual |
| Not covered | the real helper (E-12B, needs an implementation: T-56), the real guard (T-58), process restart, and durable exactly-once event creation, which Option S does not provide |

**E-13 — revalidation at current `main`.** Pinned preliminary base `c16b315` (59 commits after the baseline; `main` has moved again since, so the pin must be refreshed at authorization).

- **Changed since the baseline:** `core/workflow/runtime.py` (single-flight claims on `instance_id`, DEBT-028 / ADR-KERNEL-10), `core/runtime/progress.py` (fence-aware `_emit`: only a fenced-out holder's protected event is suppressed; other append errors still propagate), `core/runtime/execution_runtime.py`, `core/events/event_stream.py` (fenced appends; query, replay, subscribe and append semantics unchanged), `core/events/fencing.py` (new), `core/memory/backends/sqlite_storage.py`, `main.py`.
- **Unchanged:** `core/orchestrator.py`, `interface/api.py`, `interface/cli.py`, `interface/web/index.html`, `core/runtime/execution_graph.py`, `core/runtime/projection.py`, `core/workers/planner.py`, `core/merger.py`, `core/error_ref.py`, `core/shadow/shadow_learner.py`, `config/settings.toml`, `scripts/check_drift.py`.
- **Re-run at `c16b315`:** E-1, E-3, E-4, E-5, E-7, E-8, E-9 and E-12 reproduce identically; the regression suites pass (116 tests across the same files plus `test_architecture_hardening_session.py`, where `main` has added tests); the drift gate exits 0.
- **New early-failure path:** `execute()` runs under a single-flight claim keyed on a per-call uuid `instance_id`; a refused claim returns `WorkflowResult(success=False)` with `metadata['claim_failure']` before any graph or root event exists. It classifies as P08b and is covered by the Option S helper; T-19 includes it. Because the claim is keyed on `instance_id` and not on `execution_id`, concurrent reuse of an execution ID is not made exclusive (A-3 unchanged). Under host-scope fencing a fenced-out holder's COMPLETED events can be suppressed, another instance of the accepted E-8 residual.
- **Line map, baseline to `c16b315`** (approximate; re-derive at the pin): `runtime.py` early returns 524 and 569 become about 818 and 870, root RUNNING reset 494 becomes 788, root terminal events 640 becomes 941, `workflow.completed` 673 becomes 975; `progress.py` `_emit` append 55-57 becomes 71-82; `event_stream.py` query 281 becomes 382, replay 303 becomes 404, subscribe 381 becomes 487, unsubscribe 396 becomes 502, append 435 becomes 515 with notify 574; `execution_runtime.py` 211-217 becomes 231-245. `orchestrator.py` and `api.py` citations are unchanged.

**Round 12 (independent review of E-12).** Two false claims were corrected (the terminal set was assumed, and the guard was not modelled). The review's failure matrix was checked against the code: its 'status fails, event succeeds' row, which leaves a non-terminal root with an event and allows a duplicate on a later invocation, is reachable only through an injected graph-update failure, because the status step updates the in-memory graph before its append (V-16). Everything it asked to have established is now stated in the specification (B.9 C): the event is a lifecycle-end notification, not proof that the snapshot root is terminal; the guard is request-local and not durable; and durable exactly-once creation is not provided. Tests T-58 and T-59 were added. No decision was reopened.
