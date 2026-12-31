# FZ-01 — Specification, Revision 5 (consolidated)

**Status:** PROPOSED — not ratified · **Implementation authorization:** NOT GRANTED  
**Repository:** 1h0lde4/ocbrain-v4.1 · **Review baseline:** `e08f77e8f138f50d265a74ed4cc0157ad4cc2102` · **Prepared:** 2026-12-10  
**Project state changed by this document:** none.

## How to read this

- This document is the **one authoritative specification** (Part B) and the **one owner decision register** (Part D). It replaces the first packet, Revision 3 and the Revision 4, 4.1 and 4.2 deltas, which are history.
- The **evidence record** is a separate document, *FZ-01 — Evidence Record*: findings, verifications, experiments and the review ledger. This text cites it by identifier (F1–F17, V-1…V-16, E-1…E-13).
- Review status: the specification has had several adversarial review rounds, with every accepted correction folded in. **This consolidated text has not yet had an independent clause-by-clause read.**** Owner dispositions ****(2026-12-10): every register entry is dispositioned at its recommended value (Part F); B.9 C to F**** describes Option S.**
- Evidence labels in section B.14: **[E]** the underlying behavior was demonstrated in a scratch clone; **[S]** verified by reading source; **[N]** new, nothing yet run. **No FZ-01 test has been executed**, because nothing is implemented.
- The owner's recorded selections (Part F) include **Q1(a), Q2(b), Q3 = HTTP 200, M1**, RT-i = Option S and every other entry of the Part D register.

---

# Part B — Specification

## B.1 Title and status

**FZ-01 — Structured failure channel for ****/query****.** Status **PROPOSED**. The owner's decisions are recorded in Part F, but the specification itself is not accepted until B.17 is satisfied.

## B.2 Authority and existing decisions

- **FZ-D1 — ACCEPTED, 2026-10-16, option (a):** preserve `handle() -> str`; add a structured internal result; the API consumes it; no typed exceptions as the primary channel. Does not close FZ-01.
- **FZ-D2 — ACCEPTED, 2026-10-16:** stalled and hard-deadline generations are failures. Not reopened; it does not settle the pinned `EMPTY_RESPONSE` / `COMPLETED_WITH_PARTIAL_OUTPUT`.
- **FZ-D3** is the FZ-05 retention decision and is not used here.
- **Dependencies preserved:** FZ-01 consumes existing FZ-02 classifications (the `success` flag of `WorkflowResult`); FZ-06 builds on the event contract in B.7. Neither is implemented. `DEC-02` has no definition in the baseline; it is read as the two pinned FZ-02 outcomes the owner confirmed this reading on 2026-12-10 (A-2, Part F).

## B.3 Objective and compatibility

Introduce a structured internal query result so `/query` can tell success from failure and never reports as complete a query whose failure is visible to the Orchestrator: through WorkflowResult.success, the K4.2 constraint check, or the legacy per-module error markers. Known exception (L-1, A-1): in K2.2, module failures inside PlannerWorker are not visible at P11.

**handle()**** compatibility, stated precisely:** same `async` interface, signature (`query`, `max_iterations=5`, keyword-only `execution_id=''`), return type `str`, and exactly one execution per call. Its output is **byte-identical to the baseline for every path except two**: **P08b** (`''` becomes the sentence in B.5) and **P14 all-modules-failed** (merged error text becomes the same sentence; legacy only). Callers that use `handle()` observe that new text (T-37).

## B.4 Structured-result contract

New module `core/query_result.py`:

```python
class QueryOutcome(str, Enum):           # closed
    ANSWERED = 'answered'
    CLARIFICATION = 'clarification'
    GOVERNANCE_REJECTED = 'governance_rejected'
    GOVERNANCE_ESCALATED = 'governance_escalated'
    INCOMPLETE = 'incomplete'
    FAILED = 'failed'

class QueryCode(str, Enum):              # closed, safe, stable
    WORKFLOW_FAILED = 'workflow_failed'
    PLANNER_REJECTED = 'planner_rejected'
    COMPILATION_REJECTED = 'compilation_rejected'
    CLARIFICATION_PAIRING_UNAVAILABLE = 'clarification_pairing_unavailable'
    NO_SUITABLE_APPROACH = 'no_suitable_approach'
    CONSTRAINT_VIOLATION = 'constraint_violation'     # INCOMPLETE (Q1a)
    PARTIAL_MODULE_FAILURE = 'partial_module_failure' # legacy INCOMPLETE
    ALL_MODULES_FAILED = 'all_modules_failed'         # legacy FAILED
    INTERNAL_ERROR = 'internal_error'

@dataclass(frozen=True, slots=True)
class QueryResult:
    answer: str
    outcome: QueryOutcome
    code: Optional[QueryCode] = None      # required iff outcome in {FAILED, INCOMPLETE}
    error_ref: Optional[str] = None       # opaque; only where a path already generates one
```

- **Invariants (****__post_init__****):** `code` is non-null **exactly** for FAILED and INCOMPLETE (every other outcome has none); `error_ref` is non-null only for P10, the one exit whose existing behavior generates an opaque reference for the whole result (references embedded in merged module text on P11 and P14, and the API exception branch's meta.error_id, are not QueryResult.error_ref); a FAILED answer is never empty. An ANSWERED answer may be empty (FZ-02's pinned outcomes already yield that).
- No metadata dictionary, no exception text, no raw error field.
- **Shape:** `handle_with_result(self, query: str, max_iterations: int = 5, *, execution_id: str = '') -> QueryResult` carries the existing body and the existing `@async_trace_function(name='orchestrator_v3')` (`orchestrator.py:187`). `handle()` becomes an undecorated wrapper returning `(await self.handle_with_result(...)).answer`. One execution, one span, one trace.
- **Closure rule:** every `return` in `handle_with_result` is an explicit `QueryResult(...)`; no fall-through default. An AST test enforces it (T-18).
- **FZ-02 / DEC-02 compatibility:** classification keys on `WorkflowResult.success`. The pinned `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` arrive as `success=True` → ANSWERED, text unchanged. FZ-D2 stalled/deadline arrive as `success=False` → FAILED(`workflow_failed`). `metadata['partial_output']` never reaches the public answer.

## B.5 Complete outcome classification

Line numbers are `core/orchestrator.py`. Unless stated, the answer is the existing static string.

| ID | Site | Outcome / code | Terminal event | Answer |
|---|---|---|---|---|
| P01 | 251 | GOVERNANCE_REJECTED | `orchestrator.rejected` | existing text |
| P02 | 262 | GOVERNANCE_ESCALATED | `orchestrator.escalated` | existing text |
| P03 | 430 | Q2(b): FAILED / `no_suitable_approach` | `cognitive.planner_impasse_terminal` | existing text |
| P04 | 447 | FAILED / `planner_rejected` | `orchestrator.query_failed` | existing text |
| P05 | 522 | CLARIFICATION | `orchestrator.clarification_requested` | clarification text |
| P06 | 538 | FAILED / `clarification_pairing_unavailable` | `orchestrator.query_failed` | existing fallback text |
| P07 | 544 | FAILED / `compilation_rejected` | `orchestrator.query_failed` | existing text |
| P08a | 681 | ANSWERED | `orchestrator.query_completed` (`outcome='success'`) | workflow output (may be `''`, FZ-02) |
| **P08b** | 681 | **FAILED / ****workflow_failed** | `orchestrator.query_failed` | **the P09 sentence** |
| P08c | 681 | Q1(a): INCOMPLETE / `constraint_violation` | `response_incomplete` (marker) then `orchestrator.query_completed` (`outcome='incomplete'`) | output plus caveat |
| P09 | 697 | FAILED / `internal_error` | `orchestrator.query_failed` | `I'm sorry, something went wrong while processing your request. Please try again.` |
| P10 | 763 | FAILED / `workflow_failed` + `error_ref` | `orchestrator.query_failed` | existing `…WorkflowFailure (ref <ref>)` |
| P11 | 791 | ANSWERED (see L-1) | `orchestrator.query_completed` | workflow output |
| P12 | 805 | FAILED / `internal_error` | `orchestrator.query_failed` | existing `…internal error: <Type>` |
| P13 | 841 | CLARIFICATION | `orchestrator.query_completed` (`outcome='unclassified'`) | existing rephrase text |
| P14 | 931 | by count of `RouteResult.source == 'error'` before merging: none → ANSWERED; some → INCOMPLETE / `partial_module_failure`; all → FAILED / `all_modules_failed` | `query_completed` (`success` or `incomplete`) / `query_failed` | merged output (unchanged); for all-failed the P09 sentence |
| P15 | 940 | FAILED / `internal_error` | `orchestrator.query_failed` | existing `…internal error: <Type>` |
| X1 | raise | **not a result** | none | `BackpressureGuard` `RuntimeError` propagates unchanged to the API exception branch |

**Classification rules**

- **K4.2 precedence:** (1) non-empty `wf_result.constraint_violations` → the Q1 outcome; (2) otherwise `not wf_result.success` (including WorkflowRuntime's early failures) → P08b; (3) otherwise P08a. Step 1 is defensive: a genuine node failure never carries violations (V-1).
- **P08b:** no `error_ref`, no `error_id`, no `log_text_and_ref` in the K4.2 branch (the path has none today). The raw `wf_result.error` stays internal in the `orchestrator.query_failed` payload (`error`, `error_type='WorkflowFailure'`), as P09 does; the projection (B.8) removes it from the live endpoint. `wf_result.output` is never exposed on FAILED.
- **P14:** at most two results (`top_k=2`, `orchestrator.py:835`); zero results are unreachable (V-2). Defensive rule: a classifier that receives zero results returns FAILED / `internal_error`, never ANSWERED (T-42).
- **Producer-agreement principle:** each outcome agrees with the terminal event its producer already emits. P04 and P06 are FAILED because their producers already say `orchestrator.query_failed`; offering CLARIFICATION for them would require changing those producers, so that alternative is withdrawn (Part D).
- **Limitation L-1 (K2.2 module failures):** in K2.2, `PlannerWorker` (`core/workers/planner.py:164-254`) turns module exceptions into `RouteResult(source='error')`, merges, writes memory (`:208`) and returns `success=True`. P11 is therefore ANSWERED even if every module failed. Classification is **not uniform** across paths: K4.2 and legacy classify capability or module failures; K2.2 does not. FZ-01 does not change `planner.py`. K2.2 is inactive under the pinned configuration but reachable when `use_k42_frontend` is disabled while a WorkflowRuntime is present (`orchestrator.py:290`, `:734`). Owner acknowledgment: A-1.
- **Not production-reachable by default:** P05, P06 (content-anchor flag off), P10–P12 (K2.2), P13–P15 (legacy). Classified and tested anyway.

## B.6 Public API mapping

**QueryResponse.success****:** `true` when the system completed handling and returned a designed response (answer, clarification, governance decision, or an explicitly flagged incomplete answer); `false` exactly when `outcome == FAILED`. Fulfilment is expressed by `meta.outcome`. The schema `QueryResponse(success, data, answer, error, meta)` is unchanged; `outcome` and `code` are additive keys of the existing `meta` dict (RT-e).

| Outcome | `success` | `error` | `meta` additions | HTTP | Multi-module SSE |
|---|---|---|---|---|---|
| ANSWERED | true | null | `outcome` | 200 | tokens, `[DONE]` (byte-identical to the baseline) |
| CLARIFICATION, GOVERNANCE_REJECTED / ESCALATED | true | null | `outcome` | 200 | tokens, then `data: {'outcome': <value>}`, `[DONE]` |
| INCOMPLETE | true | null | `outcome`, `code` | 200 | tokens, then `data: {'outcome': 'incomplete', 'code': <code>}`, `[DONE]` |
| FAILED | false | the `code` value | `outcome`, `code`, `error_id` only when an `error_ref` exists | 200 (Q3) | tokens, then `{'error': <code>[, 'error_id': <ref>]}` (the family at `api.py:430`), `[DONE]` |

- The additive outcome frame (RT-h) is safe for the web client: `index.html:411-416` reacts only to `item.error` and `item.token` (V-6).
- `meta.code` is present exactly when `QueryResult.code` is non-null. `error` is set only for FAILED; `error_id` is never fabricated.
- **Remediated surfaces — the disclosure guarantee is limited to these:** the non-stream `/query` body, the SSE frames, and `GET /executions/{id}/events`. On them, no raw worker error, exception text or `wf_result.output` appears. On P11 and P14 the failed-module text is built as [Error in <module>: <ExceptionType> (ref <uuid>)] (orchestrator.py:861-862; planner.py:181-182): the exception type name and an opaque reference, never the exception message, which is logged server-side. On P14 all-failed the answer is the P09 sentence instead. A module that returns an error-bearing RouteResult supplies its own text, which FZ-01 does not examine; the class name can appear (O-5). T-57 tests this.
- **Out of scope, pre-existing (O-1):** `GET /executions/{id}` returns `project_graph(...)`, whose `_safe_failure` is a four-keyword denylist truncating to 500 characters, so raw worker text reaches `failure_message` there. EventStream's persisted payloads also keep raw text internally. FZ-01 changes neither, and no FZ-01 test asserts on them. API-owned nodes carry codes only.
- The CLI prints only `answer`, so every FAILED answer is non-empty safe text. The exception branch also gains additive meta.outcome='failed' and meta.code='internal_error', consistent with every other FAILED response, and otherwise keeps `error='internal_error'` and `meta={'error_id': ...}`.

## B.7 Event ownership, semantics and identity

**Exact names emitted by ****core/orchestrator.py****:** `orchestrator.query_started`, `orchestrator.query_completed`, `orchestrator.query_failed`, `orchestrator.rejected`, `orchestrator.escalated`, `orchestrator.clarification_requested`, `orchestrator.response_incomplete`, `cognitive.planner_impasse_terminal`. **Query terminal set:** `orchestrator.query_completed`, `orchestrator.query_failed`, `orchestrator.rejected`, `orchestrator.escalated`, `orchestrator.clarification_requested`, `cognitive.planner_impasse_terminal`. No aliases, no new event types, no new `cognitive.*` emission site (DRIFT-07 pins `(file, event type)` pairs, not payload keys).

**Layers** (several valid events coexist for one query; uniqueness is defined only at the query layer):

- **A, worker:** `execution.completed` from ExecutionRuntime (`execution_runtime.py:211-217`) carries `success` (possibly false), `error`, `request_id`; **no ****execution_id**. Not a query-success signal; unchanged.
- **B, workflow graph:** root `execution.completed` / `execution.failed` (`runtime.py:640`) carry `execution_id`; `workflow.completed` carries `success` and no `execution_id`. WorkflowRuntime's early returns (`:524`, `:569`) emit nothing and leave the root `running`; unchanged and reconciled by the API layer (B.9).
- **C, query:** the terminal set above.
- **D, API:** StreamingAPI `execution.*` and ProgressMonitor `execution.node.*`.

**Rules**

1. **Terminal emission:** every invocation of `handle_with_result` that **returns** a `QueryResult` makes **exactly one** query-terminal emission attempt, one event from the set. **X1 is excluded:** it raises before `query_started` and emits nothing. If the append succeeds, exactly one query-terminal record is persisted. A failed append does not change the classification. `query_started` and `response_incomplete` are not terminals; `query_completed` is never emitted for FAILED.
2. **Identity:** `execution_id` is the argument, copied unchanged into the terminal events iff non-empty. No second ID is generated; a direct caller with no ID gets no key. WorkflowRuntime's own `instance_id` fallback (`runtime.py:484`) is unchanged and not copied. `interaction_id` and `ExecutionRuntime.request_id` are untouched.
3. **Containment:** `Orchestrator._emit_event` keeps catching append failures. The `QueryResult` is computed before, and independently of, emission. Claims stop at append attempted.
4. **Payload additions** (additive JSON):

| Event | Added keys |
|---|---|
| `orchestrator.query_completed` | `execution_id`; label `incomplete` (+ `code`) for P08c and P14-some |
| orchestrator.query_failed | execution_id; outcome='failed'; code; error_ref (P10 only); error_type WorkflowFailure (P08b) or AllModulesFailed (P14) |
| `orchestrator.rejected` / `escalated` / `clarification_requested` | `execution_id` |
| cognitive.planner_impasse_terminal | execution_id; outcome='failed'; code='no_suitable_approach' |
| `orchestrator.response_incomplete` | none (already carries `execution_id`) |

**Outcome crosswalk (authoritative).** One row per outcome; every dimension keeps its existing names and producer contracts.

| QueryResult | Query event (existing name and its native label) | API response | SSE | Execution graph and execution events |
|---|---|---|---|---|
| ANSWERED (P08a, P11, P14 none) | `orchestrator.query_completed`, `outcome='success'` | `success=true`, `meta.outcome='answered'` | tokens, `[DONE]` | root `completed` by WorkflowRuntime, or by the reconciliation over a non-terminal root |
| CLARIFICATION (P05) | `orchestrator.clarification_requested` | `true`, `'clarification'` | tokens, outcome frame | reconciliation `completed` |
| CLARIFICATION (P13, legacy) | `orchestrator.query_completed`, `outcome='unclassified'` | `true`, `'clarification'` | tokens, outcome frame | reconciliation `completed` |
| GOVERNANCE_REJECTED / ESCALATED (P01, P02) | `orchestrator.rejected` / `orchestrator.escalated` | `true`, outcome value | tokens, outcome frame | reconciliation `completed` |
| INCOMPLETE (P08c) | `response_incomplete`, then `orchestrator.query_completed`, `outcome='incomplete'` plus `code` | `true`, `'incomplete'`, `meta.code` | tokens, outcome frame | **root ****failed** (workflow status under DEBT-020) |
| INCOMPLETE (P14 some) | `orchestrator.query_completed`, `outcome='incomplete'` plus `code` | `true`, `'incomplete'`, `meta.code` | tokens, outcome frame | reconciliation `completed` when a graph exists |
| FAILED (P03) | `cognitive.planner_impasse_terminal`, `outcome='failed'`, `code` | `false`, `error=code`, `meta.outcome`, `meta.code` | tokens, error frame, `[DONE]` | reconciliation `failed` |
| FAILED (P04, P06, P07, P08b, P09, P10, P12, P14 all, P15) | `orchestrator.query_failed`, `outcome='failed'`, `code` | `false`, `error=code`, `meta.outcome`, `meta.code`, `meta.error_id` for P10 only | tokens, error frame, `[DONE]` | root `failed` by WorkflowRuntime, or by the reconciliation |
| Raise or exception branch (X1 and any uncaught exception) | none: no query event is emitted | `false`, `error='internal_error'`, `meta.outcome`, `meta.code`, `meta.error_id` | error frame, `[DONE]` | reconciliation `failed` when a graph exists |
| Preflight failure (streaming) | **none:** `handle_with_result` is never invoked, so no query-terminal event exists; only the API's reconciliation `execution.failed` and node events | stream error frame only | `{'error': 'internal_error', 'error_id': <ref>}`, `[DONE]` | reconciliation `failed` |

**How to read the graph column.** Root `execution.completed` and `execution.failed` are **lifecycle** signals of the execution graph, set by WorkflowRuntime or by the API reconciliation. `completed` does not prove a successful workflow or a correct answer, and `failed` does not mean the query failed (P08c). The `orchestrator.*` query events are the authority for the query outcome; FZ-06 should join on `execution_id` and read that outcome from them. Query events keep their native labels for compatibility: `outcome` is added only on `orchestrator.query_failed`, the impasse event and the `incomplete` label, so a consumer must read the table above rather than infer a normalized outcome from every event.

## B.8 EventStream versus ExecutionRegistry, projection and delivered events

- **EventStream** is the canonical append-only log (`KERNEL_ARCHITECTURE_v1.0.md` section 15.1): persist (`event_stream.py:435`), assign sequence, then notify (`:448`); subscriber errors are contained (`:451-468`); persistence errors reach the caller. `query` orders by sequence **descending and applies LIMIT before any caller filter** (`:281`); `replay(since_sequence)` is an unbounded ascending scan.
- **ExecutionRegistry** holds process-local graphs and bounded live queues: `maxsize=256` (`execution_graph.py:161`), routing by `payload['execution_id']` (`:168`), `create` returns the existing graph for a repeated ID (`:153-158`), no backfill, unbounded wait (`:183-188`). `_on_event` keeps enqueuing after a terminal event and drops the **oldest** item when full (`:174-181`); a queue is never closed or pruned. `GET /executions/{id}/events` (`api.py:271-291`) reads this queue and is **not** `EventStream.replay()`.
- A pre-workflow query failure reaches EventStream through `_emit_event`; it reaches the live queue only if its payload carries `execution_id` and a queue exists (always on the stream path, `api.py:219`; on the non-stream path only if a client subscribed first).

**Projection.** `project_event()` is a **new function** in the existing allowlist module `core/runtime/projection.py` (its pattern is tested in `tests/test_execution_inspection.py`). `GET /executions/{id}/events` calls it for every queue item. **It is an allowlist by event type; any type not listed is dropped (fail-closed) and logged.**** The allowlist is per event type: where more than one producer emits a type (execution.completed and execution.failed come from WorkflowRuntime and from the API reconciliation), the allowed set is the union of their safe fields.** Every projected item keeps the registry envelope `event_type`, `timestamp`, `sequence` (`:172-173`) plus its family's fields:

| Family | Producer | Routed today | Free-text sinks | Projection |
|---|---|---|---|---|
| `orchestrator.*`, `cognitive.planner_impasse_terminal` | Orchestrator | once `execution_id` is added | `error`, `error_type`, `impasse_detail`, `constraint_violations` | only `{interaction_id, execution_id, outcome, code, error_ref}` |
| `execution.progress`, `execution.node.status` / `.completed` / `.failed`, `execution.recovery.started` | ProgressMonitor (`progress.py:55-73`) | yes | `summary`, `current_action`, `progress_units`, `metadata` (all call sites pass static strings or `{worker_type}`; failure text sits on the node as `failure_message` and is **not** in the payload) | `execution_id, node_id, parent_id, status, summary, current_action, progress, progress_units, updated_at, last_progress_at`; `metadata` dropped; values pass as emitted, as `project_node` does |
| root and API execution.completed / execution.failed | WorkflowRuntime root events; StreamingAPI and the reconciliation | yes | constraint_violations (no output text, V-8); summary | execution_id, node_id, status, summary, constraint_violations, outcome, code, reconciled: one allowlist per event type, the union of both producers' safe fields |
| worker `execution.completed` | ExecutionRuntime | **no** (no `execution_id`) | raw `error` | stays unrouted (T-45) |
| `workflow.started` / `completed` / `resumed` | WorkflowRuntime | **no** (no `execution_id`) | — | stays unrouted |
| `execution.cancelled` | **no producer at the baseline** | — | — | allowlisted for the future; unsupported (B.9) |
| any other type | — | — | — | **dropped** |

The terminal predicate (`execution.completed|failed|cancelled`, `api.py:283-286`) is **unchanged**: the API layer owns the root reconciliation (B.9), so those types terminate the stream.

**Delivered events by path.** The live endpoint is an **execution-lifecycle stream**, not a complete query-event stream. It stops at the first terminal-predicate event. Query events are persisted whenever the append succeeds and are delivered live only if emitted before that terminal event.

| Path | Delivered, in order | Ends at | Query-terminal event delivered |
|---|---|---|---|
| Pre-workflow outcomes (P01–P07, P09 before a workflow, P13) | ProgressMonitor events, the projected `orchestrator.*` terminal, then the reconciliation event | reconciliation event | yes |
| Early WorkflowRuntime failure (P08b) | ProgressMonitor events, projected `orchestrator.query_failed`, then reconciliation `execution.failed` | reconciliation event | yes |
| P08a, P11 | ProgressMonitor events, root `execution.completed` | root event | no (persisted only) |
| P08b after a node failure, P10 | root `execution.failed` | root event | no |
| P08c | root `execution.failed` with `constraint_violations` | root event | no: `response_incomplete` and `query_completed (incomplete)` follow it |
| Legacy P13–P15 with a pre-existing graph | projected terminal, then reconciliation event | reconciliation event | yes |

**Layering rule.** The graph and root `execution.*` events record **workflow-execution status**; `QueryResult` and the query events record the **handling outcome**. They may differ legitimately: for P08c the root is `failed`, the query is INCOMPLETE and `success` is true under M1; in the E-8 case (a root-status append failure, not repaired under Option S) the root is `completed` and the query is FAILED. The terminal predicate is not changed to hide this.

## B.9 Streaming and API terminal reporting

**A. Non-stream ****POST /query****.**

1. Call `handle_with_result`; build `QueryResponse` per B.6.
2. Run the reconciliation helper (section C) **once** for every outcome, guarded by a local flag in the request scope. It reads the registry; if no graph exists for `execution_id` it does nothing and **never creates one**.
3. Any exception raised by handle_with_result is caught by the existing exception branch (api.py:247-252). That includes a startup exception, X1: the BackpressureGuard overload raised before query_started, so no query event exists. The branch returns HTTP 200 with success=false, error='internal_error' and meta.outcome='failed', meta.code='internal_error', meta.error_id; it also runs the helper as FAILED when a graph exists and the helper has not already run (a pre-workflow overload has no graph unless the client subscribed first).

**B. Multi-module SSE.**

0. **Preflight boundary.** `parser.parse`, `classifier.label`, `decomposer.build` (`api.py:366-368`) and the node creation and RUNNING report (`:352-357`) run before every `try` today; an exception there escapes the generator with no error frame, no `[DONE]` and a graph left `running`. One boundary now covers them: an exception yields: a best-effort failure record on the response node when it exists (record_failure with the code; the node ends failed even if the append raises, because the graph is updated first; if the node was never created or the graph update itself fails, no node state is guaranteed); then the failure code `internal_error`, reconciliation as FAILED, the existing frame `{'error': 'internal_error', 'error_id': <existing helper>}`, then `[DONE]`. Only the shared preflight is wrapped; single-module provider streaming stays out of scope.
1. `result = await orchestrator.handle_with_result(query, execution_id=execution_id)`.
2. **Non-FAILED:** chunk `result.answer` exactly as today; for any outcome other than ANSWERED emit the outcome frame of B.6; report completion; reconcile; `[DONE]`.
3. **FAILED:** chunk `result.answer` (non-empty safe text); report failure with the **code** as its summary; reconcile; emit `{'error': <code>[, 'error_id': <ref>]}`; `[DONE]`.
4. **Exception branch:** report failure with `internal_error` instead of `str(error)`; reconcile; frame unchanged.
5. **Contained reporting.** `record_completion`, `record_failure`, the root status step, the reconciliation emission, the node creation and RUNNING report, and the exception-branch reporting are each wrapped **separately** in one helper that catches `Exception` and logs. Reporting runs before `[DONE]` is yielded. One failure never prevents the next step, never changes the `QueryResult`, never drops the error frame and never raises out of the generator. Each `record_*` updates graph state before its bare append (`progress.py:43-57`), so a failed append leaves node and root state correct.
6. The baseline child-node `execution.completed` (`api.py:434-436`) is replaced by the reconciliation, so a root WorkflowRuntime already completed gets no duplicate.

**C. Reconciliation helper (the single authority; Option S, owner decision RT-i accepted 2026-12-****10****).**

*Scope.* The helper closes the **deterministic** gaps only: no workflow ran (P01–P07, P09 before a workflow, P13), early WorkflowRuntime failures (E-4), preflight failures, and a workflow that crashed mid-run. It does **not** repair event-append failures (E-8), does not subscribe to EventStream, takes no snapshot and never touches a terminal root. This keeps FZ-01 inside the authorization boundary: no new reliability, retry or event-delivery subsystem.

*Definitions.* `intent` is `failed` for a FAILED outcome and `completed` otherwise. A root is **non-terminal** when its status is `pending`, `running`, `stalled`, `recovering`, `waiting` or `blocked`, and **terminal** when it is `completed`, `failed` or `cancelled`. `ExecutionStatus` has no `is_terminal` helper, so this section defines the set.

*Steps.* Each step is contained: an exception is caught and logged, never raised.

1. No graph for E → do nothing. **Never create one.**
2. Root terminal → do nothing: no rewrite, no repair, no event. This covers P08c (root `failed`, query INCOMPLETE) and a terminal root whose own event was never persisted (E-8).
3. Root non-terminal → (a) attempt `monitor.record_status(root, intent)` with the summary strings WorkflowRuntime uses ('Execution completed' or 'Execution failed'); (b) emit exactly one terminal event of the `intent` type, payload `{execution_id, node_id: E, status, summary, outcome, code when present, reconciled: true}`, from the existing source name `StreamingAPI` on the stream and non-stream paths alike. Steps (a) and (b) are independent: a failed status update does not suppress the event, because the live stream terminates on the event and not on the graph status.

*Properties.* The API calls the helper **at most once per invocation**, guarded by a local flag in the request scope (no module state); the helper is not designed for repeat calls. E-12 holds a finite-state model of these rules (single invocation, every outcome pair for sequential reuse, and overlapping invocations). It models this specification, not production code: the helper and the guard do not exist yet, so the guard is verified only by T-58. Persistence semantics, from code (V-16): the status step is record_status, an in-memory graph update followed by a status-event append (V-7), so a raised status step normally means the graph is already updated and only the status event is missing; a graph update that raises needs an injected fault. EventStream.append commits before it returns, so an ordinary store exception means no event was written; only a cancellation (a BaseException the helper does not catch) can leave a persisted event with a raised error. Event meaning: the helper's terminal event is a lifecycle-end notification for this invocation, with outcome intent; it is not proof that the snapshot root is terminal, and emitting only after a successful status update is an alternative that was not adopted. Guard: one local variable per API request, set at helper entry, not shared, not persistent and not synchronized; it does not span requests or restarts, so durable exactly-once event creation is not provided, and repeated terminal events for one execution ID across requests belong to A-3. It emits only over a non-terminal root, so a root that WorkflowRuntime already finished is never emitted over, and no terminal status is ever rewritten. If the status update fails and the event succeeds, a snapshot can show `running`; that needs an injected fault, since `ExecutionGraph.update` mutates an in-memory node. Nothing sets a root to `cancelled` (V-9), so it is simply treated as terminal.

**D. Evidence subscription — not part of the adopted design.** Option S has no evidence subscription, root snapshot, freshness test or repair emission. The Option F contract that had them is preserved in the document history (specification rev 13) and summarized in the Evidence Record, should the owner reopen RT-i.

**E. Guarantee boundary for live delivery (residual A-4).** The endpoint terminates only if all of these hold: (1) a queue exists for E when the event is notified (always on the SSE path, `api.py:219`; on the non-stream path only if a client subscribed first); (2) the terminal event is appended and notified (a failed append, including the helper's own, is contained and not retried); (3) the registry handler enqueues it **and it is still queued when the consumer reads it**. The terminal event is the newest item at insertion, but nothing protects it afterwards: `_on_event` keeps enqueuing and drops the oldest item when full, and a queue is never closed (`execution_graph.py:174-181`). FZ-01 adds only a handful of routed events after a terminal event (fewer than ten, INFERRED), so eviction needs roughly 256 further events for the same ID before the consumer drains.

**Not guaranteed:** delivery when no queue exists; late subscribers (no backfill, FZ-05-adjacent); failure of the helper's own append; retention after enqueue; and, because the helper never touches a terminal root, **a root terminal event whose append failed (E-8) leaves the stream open**, which is the baseline behavior for that fault. All of this is registered for owner disposition as **A-4**.

**F. Execution-ID reuse (A-3).** The API accepts caller-supplied IDs. Overlapping invocations with one ID share graph, queue and root, and the endpoint cannot tell them apart; behavior is undefined at the baseline and FZ-01 adds no exclusivity rule (a new rejection such as HTTP 409) and no invocation identity (forbidden).

- **Concurrent reuse:** both invocations may find the root non-terminal and each emit, giving duplicate or even contradictory terminal events. No guarantee.
- **Sequential reuse:** a terminal root left by an earlier invocation is treated as terminal, so a non-workflow outcome on a reused ID emits no terminal event, and unconsumed events from the earlier invocation can remain in the shared queue (baseline retention, FZ-05-adjacent). A workflow-running invocation resets the root to `running` itself (`runtime.py:494`) and is unaffected.

Both are registered as A-3 and A-4. T-54 covers the sequential case.

**G. Expected web-UI treatment (V-6, source-verified, not run in a browser).** The response bubble shows the safe sentence; a separate `Error: <code>` bubble follows; `refreshInspection` is skipped after a thrown error, as it is today. The outcome frame is ignored.

**H. Single-module SSE.** Out of scope: it bypasses `handle()` and has its own `execution.failed` emission.

## B.10 Caller compatibility

| Caller | Disposition |
|---|---|
| `api.py:231` non-stream `/query` | uses `handle_with_result` |
| `api.py:424` multi-module SSE | uses `handle_with_result` |
| `api.py` single-module SSE | out of scope |
| `brain_api.py:122, 181` | `handle()`; its own response class and simulated streaming unchanged; sees the two documented text changes |
| `main.py:451` voice callback | `handle()`; result discarded |
| `scripts/integration_check.py` (3 calls) | `handle()`; its K2.2 `query_completed execution_path=workflow_runtime` assertion is unaffected |
| 22 test files | continue via `handle()`; API tests that stub `handle` for `/query` or `_stream_response` must stub `handle_with_result` (mechanical, enumerated at implementation) |

## B.11 Side-effect handling (K4.2 branch)

Class 1 = operations gated on outcome != FAILED (they run for every other outcome, including INCOMPLETE); class 2 = legitimately processes failure evidence; class 3 = unchanged because changing it exceeds FZ-01.

| Operation | Baseline on genuine failure | Evidence | Class | Disposition |
|---|---|---|---|---|
| EvaluatorWorker | runs; records `goal_completed=False` from `workflow.completed` | `evaluator.py:172`; E-2 | 2 | unchanged |
| ReflectionWorker | runs on that record | E-2 | 2 | unchanged |
| `context.save` (`:641`) | saves the answer, empty at baseline | E-2 | 1 | skipped when FAILED |
| UnifiedMemory interaction write | writes `''` and **overwrites** the earlier L1 entry | E-3; `core/memory/backends/sqlite_storage.py:189` | 1 | skipped when FAILED |
| `ShadowLearner.record_interaction` (`:669`) | appends query and answer to the shadow dataset when `confidence >= 0.7` (planner confidence in K4.2; the legacy call at `:919` hard-codes `1.0`) | V-4: schema has no outcome field and nothing reads the file | 1 | skipped when FAILED |
| query completion event | `query_completed success` | E-2 | — | replaced by `orchestrator.query_failed` |
| memory governance, evaluator and reflection internals, `quality_score` default | unchanged | — | 3 | untouched |

The gate is `outcome == FAILED`, derived from `wf_result`, applied wherever a branch reaches these operations: K4.2 (`:641-669`) and legacy (`:899-919`). K2.2's orchestrator sites are unreachable on failure (`:755-763` precede `:766-785`); `PlannerWorker`'s own write (`planner.py:208`) is outside the gate (L-1). **INCOMPLETE keeps every baseline side effect**, including ShadowLearner (observation O-2). Under the accepted Q1(a), the retained constraint-violating output plus its caveat is therefore written to context, to L1 memory under the interaction entry and, at planner confidence of 0.7 or more, to the shadow dataset, exactly as at the baseline. FZ-01 does not change that.

## B.12 Scope

**In scope:** a structured result for every `handle()` exit; precise `handle()` compatibility; direct consumption by non-stream `/query` and multi-module SSE; query-terminal classification and emission; existing `execution_id` propagation; root reconciliation with contained reporting and the preflight boundary; the SSE outcome frame; the fail-closed endpoint projection; the side-effect gate; focused tests.

**Production files:** `core/query_result.py` (new), `core/orchestrator.py`, `interface/api.py`, `core/runtime/projection.py`. **Unchanged:** `core/workflow/runtime.py`, `core/runtime/execution_graph.py`, `core/runtime/progress.py`, `core/events/*`, `core/workers/planner.py`, `core/brain_api.py`, `main.py`, `config/settings.toml`, `scripts/*`. **Tests:** new `tests/test_fz01_structured_result.py` and `tests/test_fz01_query_streaming.py`; a projection case beside `tests/test_execution_inspection.py`; mechanical stub updates in existing API tests.

**Out of scope:** FZ-02 redesign and pinned outcomes; FZ-06 identity joining; FZ-05 retention, replay or backfill; worker or workflow identity; WorkflowRuntime redesign; the single-module stream; cancellation and deadlines; router, security hardening, dependencies, memory, evaluator or reflection redesign; execution-ID exclusivity.

**Observations only:** **O-1** snapshot raw-text disclosure (B.6); **O-2** ShadowLearner receives INCOMPLETE answers; **O-3** evaluator `quality_score` read 1.0 on a failed run while its unknown-default is 0.0 (unexplained); **O-4** late-subscriber hang; **O-5** exception class names in K2.2 and legacy answers (`:805`, `:940`); **O-6** `ProgressMonitor._emit` is uncontained elsewhere; **O-7** the endpoint recognizes `execution.cancelled`, which nothing emits.

## B.13 Acceptance criteria

| AC | Criterion | Tests |
|---|---|---|
| AC-1 | `handle()` compatibility exactly as B.3, including the two documented text changes | T-34, T-35, T-36, T-37 |
| AC-2 | Every returning exit yields an explicit `QueryResult` with the B.5 outcome; X1 stays a raise; no default-success | T-01–T-19, T-42, T-44 |
| AC-3 | Genuine K4.2 failure: `success=false`, `error='workflow_failed'`, safe non-empty answer, raw text absent from the remediated surfaces, execution ID preserved | T-01 |
| AC-4 | One query-terminal emission attempt per returning invocation; no `query_completed` after FAILED | T-22, T-23 |
| AC-5 | `execution_id` propagated exactly, never fabricated | T-24, T-26, T-27 |
| AC-6 | Projection is allowlist-by-type and fail-closed; no raw text reaches the live endpoint from any routed family | T-32, T-41, T-45 |
| AC-7 | Streaming: error-frame family, outcome frame, `[DONE]`, no contradictory or duplicate root terminal, correct node states | T-28, T-28b, T-29–T-33 |
| AC-8 | Early WorkflowRuntime failures classified FAILED; root reconciled, through the real API paths | T-19 |
| AC-9 | A failure in FZ-01's own reporting (the helper, the error and outcome frames, Orchestrator._emit_event) never changes the QueryResult or the stream framing, and node state set before a failed append is kept because the graph is updated first. Failures inside the unchanged runtime keep their baseline behavior: a failed root-status append propagates and is classified FAILED(internal_error) via P09 (E-8); a failed root terminal-event append is contained by WorkflowRuntime, so the result follows the workflow result; in both the root stays terminal in memory, no terminal event is persisted, and the stream may stay open (A-4) | T-25 |
| AC-10 | Side effects per B.11 | T-38 |
| AC-11 | brain_api, voice, integration_check and FZ-02 pinned semantics unchanged, apart from the two documented texts | T-37, T-39 |
| AC-12 | One trace and one `orchestrator_v3` span per invocation | T-36 |
| AC-13 | Existing suites, drift gate and CI (3.11, 3.12) pass from a clean tree (DEBT-012) | suites below |
| AC-14 | No new dependency, event type, registry or runtime change | diff review |
| AC-15 | A pre-existing graph is reconciled for every non-stream outcome | T-40 |
| AC-16 | P10 `error_ref` is opaque | T-43 |
| AC-17 | Reconciliation (Option S) emits at most one terminal event per invocation, only for a non-terminal root; it never rewrites or emits over a terminal root | T-25 (c), T-40, T-56, T-58 |
| AC-18 | WITHDRAWN under RT-i = Option S: evidence-gated repair is not part of FZ-01 | none |
| AC-19 | Preflight failures are contained and leave the response node and root correct | T-46 |
| AC-20 | Execution-ID reuse behaves as B.9 F states: concurrent reuse is undefined; sequential reuse over a stale terminal root emits no terminal event (T-54); overlapping reuse is characterized, not constrained (T-59) | T-54 |
| AC-21 | Guarantee boundaries and degraded paths behave as B.9 E states | T-32 (conditional) |
| AC-22 | Failed-module text in P11 and P14-some answers is the exception type plus an opaque reference, P14-all-failed answers carry the P09 sentence only, and no answer carries an exception message | T-57 |

## B.14 Verification matrix

'FAILS' means the test must be shown failing on `e08f77e` and passing on the candidate. **Evidence** shows what was established during review: **[E]** the underlying behavior demonstrated in a scratch clone, **[S]** source-verified, **[N]** new. **No test below has been run as an FZ-01 test.**

| Test | Scope | Baseline | AC | Evidence |
|---|---|---|---|---|
| T-01 | **Primary.** `/query` via TestClient (suite auth opt-out `OCBRAIN_API_AUTH=disabled`, host `localhost`), real K4.2 Orchestrator, WorkflowRuntime and ExecutionRuntime, failing adapter with a **raw-error sentinel**. Asserts FAILED, `success=false`, safe answer and error, sentinel absent from body and live events, ID preserved, `orchestrator.query_failed` emitted, no `query_completed`, evaluator and reflection ran | **FAILS** | 3, 4, 10 | [E] defect reproduced |
| T-02 | P08a | passes | 2 | [S] |
| T-03 | Q1 combinations: node ok, no violations → ANSWERED; node ok with violations → Q1 outcome; node failed, no violations → FAILED (adds an orchestrator-level case to `test_debt_020…:259`); a stubbed `success=False` with violations → Q1 outcome. Caveat non-empty | label fails under Q1(a) | 2 | [S] V-1 |
| T-04–T-07 | P01–P04 | passes | 2 | [S] |
| T-08, T-09 | P05, P06 (content-anchor flag on) | passes | 2 | [S] |
| T-10, T-11 | P07, P09 | passes | 2 | [S] |
| T-12–T-14 | K2.2 P10, P12, P11 (documents L-1) | passes | 2 | [S] |
| T-15–T-17 | Legacy P13; P14 (none, some, all); P15 | passes | 2 | [S] |
| T-18 | AST closure: every `return` constructs `QueryResult`; X1 raises with zero query-terminal events | new | 2 | [N] |
| T-19 | Early WorkflowRuntime failures (`_execute_from` raising; invalid definition at the compile boundary; on current main also a refused instance claim, metadata claim_failure) through the real `/query`, non-stream with a pre-existing graph and multi-module stream; FAILED response, root reconciled, one root terminal | **FAILS** | 8 | [E] early returns reproduced |
| T-20 | Worker `execution.completed success=False` is not read as query success | passes | 4 | [E] |
| T-21 | Root `execution.failed` stays distinct from `workflow.completed` | passes | 4 | [S] |
| T-22, T-23 | One emission attempt per returning outcome; no `query_completed` after FAILED | T-23 **FAILS** | 4 | [E] |
| T-24 | `execution_id` in terminal events; absent for direct callers | **FAILS** | 5 | [S] |
| T-25 | Reporting failure, separating what FZ-01 controls from the unchanged runtime. (a) The root terminal status append fails inside the unchanged ProgressMonitor (E-8): the exception propagates, the result is FAILED(internal_error) via P09, the root stays terminal in memory, no terminal event is persisted and nothing escapes the API. (b) The root terminal event append fails and is contained by WorkflowRuntime: the result follows wf_result, with the same root and event state. (c) FZ-01's own reporting fails (the helper's status update or emission): contained; the QueryResult and the stream framing are unchanged and the error frame and [DONE] are still sent. A failing graph mutation is not tested separately under Option S | new | 9 | (a),(b) [E] E-8 demonstrated; (c) [S] |
| T-26, T-27 | Caller-supplied and API-generated ID into meta, event and live queue; early failure before workflow creation | T-27 **FAILS** | 5 | [S] |
| T-28 | Multi-module success | passes | 7 | [S] |
| T-28b | CLARIFICATION, GOVERNANCE_* and INCOMPLETE streams carry the outcome frame; the ANSWERED stream is byte-identical | new | 7 | [N] |
| T-29 | Multi-module genuine failure: tokens, error frame, `[DONE]`, one root terminal | **FAILS** | 7 | [E] baseline reproduced |
| T-30 | Multi-module planning failure | **FAILS** | 7 | [S] |
| T-31 | Failure with an existing root `execution.failed`: no duplicate or contradictory terminal | **FAILS** | 7 | [E] |
| T-32 | Live endpoint, checking only the fields the projection passes (B.8): the delivered event order for P01, P04, P08a, P08b, P08c and an early WorkflowRuntime failure; for every delivered item the key set is a subset of the B.8 allowlist for its event type plus the envelope, and no raw-failure sentinel (adapter error, exception message, wf_result.error, node failure_message) appears in any value; metadata is never delivered; an unknown event type is dropped; termination assertions are conditional on B.9 E; EventStream.query is read separately to confirm raw text is still stored internally | new | 6, 7, 21 | [E] baseline live queue clean |
| T-33 | P08c: INCOMPLETE query with a `failed` root; reconciliation edge: `completed` root with a FAILED query | **FAILS** for failures | 7 | [E] edge reproduced |
| T-34 | `handle()` equals `.answer`; defaults; keyword-only ID | new | 1 | [N] |
| T-35 | The existing AST signature test (`tests/test_architecture_hardening_session.py`), unchanged | passes | 1 | [S] |
| T-36 | One execution: adapter `call_count == 1`, one `workflow.started`, one trace, one `orchestrator_v3` span (no baseline test exists) | new | 1, 12 | [N] |
| T-37 | brain_api non-stream and simulated stream; voice callback; integration_check; the two documented text changes | passes | 1, 11 | [S] |
| T-38 | FAILED: no interaction write, `context.save` or ShadowLearner call at every call site (K4.2 `:641-669`, legacy `:899-919`); the earlier good L1 entry preserved; INCOMPLETE unchanged; evaluator and reflection still run. `planner.py:208` excluded | **FAILS** | 10 | [E] overwrite reproduced |
| T-39 | FZ-02 pinned `EMPTY_RESPONSE` / `COMPLETED_WITH_PARTIAL_OUTPUT` stay ANSWERED; stalled and deadline stay FAILED | passes | 11 | [S] |
| T-40 | Pre-existing graph and subscribed queue through non-stream `/query`: ANSWERED (workflow-terminal root preserved), CLARIFICATION, REJECTED, ESCALATED, INCOMPLETE (root `failed` preserved), FAILED (root `failed` preserved), FAILED before workflow; no-graph creates nothing | **FAILS** for non-workflow outcomes | 15 | [S] |
| T-41 | Every `_emit_event('…')` literal in `core/orchestrator.py` starts with `orchestrator.` or `cognitive.`; an unknown event type with `execution_id` and a sentinel is dropped by `project_event()` | new | 6 | [N] |
| T-42 | P14 classifier: none, some, all; zero results → FAILED / `internal_error` | new | 2 | [S] V-2 |
| T-43 | P10 `error_ref` matches the UUID4 pattern; raw text absent from every remediated surface (non-stream body, SSE frames, projected live events); logs hold it under that reference and the internal EventStream retains it; logs are not claimed to be the sole location | new | 16 | [S] V-3 |
| T-44 | Q2(b) event metadata (outcome failed, code no_suitable_approach, execution_id) on `cognitive.planner_impasse_terminal` | new | 2 | [N] |
| T-45 | Worker-level `execution.completed` never carries `execution_id`; `workflow.*` is never routed; `ExecutionRuntime.request_id` and the `instance_id` fallback unchanged | passes | 6 | [S] |
| T-46 | Preflight failure injection: parser, classifier, decomposer, node creation and the RUNNING append each failing: error frame, `[DONE]`, response node `failed` whenever it exists and its graph update succeeds (if node creation or the graph update itself fails, only the error frame, [DONE] and a reconciled root are asserted), root reconciled | **FAILS** | 19 | [S] |
| T-54 | Sequential reuse: a workflow-running B resets the root and is unaffected; a non-workflow B over a stale terminal root emits no terminal event and raises nothing; A's queue leftovers are untouched. Documents the A-3 and A-4 residual and asserts no emission | new | 20 | [S] graph semantics |
| T-56 | Option S helper: a non-terminal root (each of pending, running, stalled, recovering, waiting and blocked) gets its status set and exactly one terminal event of the intent type; a terminal root (completed, failed or cancelled) gets none and is not rewritten; no graph means nothing is created; the helper runs at most once per invocation; a failing status update does not suppress the event; a failing emission raises nothing. E-8 (root terminal append fails) is asserted as a documented residual: no exception and the QueryResult is unchanged | FAILS for non-workflow and early-failure outcomes | 17 | [E] E-4, E-5; [model] E-12; [S] |
| T-57 | A module that raises RuntimeError with a sentinel message, through K2.2 (P11) and legacy (P14 some failed): the answer and the SSE output contain the exception type and a reference but never the sentinel; legacy P14 all failed: the answer is exactly the P09 sentence, with no type, no reference and no sentinel; in every case the sentinel is in the log under the reference. Documents O-5 | passes | 22 | [S] V-15 |
| T-58 | Once-per-invocation guard through the real entry points: a spy on the helper shows exactly one call for non-stream and for multi-module SSE, including when an exception is raised after the helper ran; the flag is request-local, so two overlapping requests with different execution IDs do not affect each other | new | 17 | [N] |
| T-59 | Two overlapping invocations with one execution ID: no exception and each emits at most one terminal event. The test records, and does not assert against, the possible duplicate or contradictory events (the registered A-3 concurrent-reuse residual) | new | 20 | [model] E-12; [N] |

**Retained suites:** `test_workflow_failure_disclosure`, `test_debt_020_false_completion`, `test_api_error_disclosure`, `test_architecture_hardening_session`, `test_runtime_integration`, `test_execution_inspection`, FZ-02 tests, API and workflow regression suites, `scripts/check_drift.py`.

## B.15 Rollback

A code revert of the implementation PR. No data migration is expected: no schema or storage format changes, and the event payload additions are additive JSON. The one persisted-data effect is that FAILED runs stop writing L1 entries and shadow-dataset rows. Re-verify against the final diff.

## B.16 Outstanding owner decisions

Part D is the exhaustive register: Q1, Q2, Q3, M, RT-d, RT-e, RT-f, RT-h and the acknowledgments A-1 to A-4, extended by RT-i and A-5 in Part E (RT-i and A-5 accepted 2026-12-10; every entry dispositioned in Part F). No others.

## B.17 Implementation authorization requirements

1. The owner records a written disposition of **every** entry in the Part D register.
2. One independent clause-by-clause read of this text by someone other than its author: against the recorded owner dispositions (Part F), every P01–P15 exit and X1, event semantics, the reconciliation helper, side effects and acceptance criteria. The helper (B.9 C, Option S) is the highest-risk clause.
3. The specification then moves PROPOSED → ACCEPTED, and a separate written implementation authorization is given.
4. A new pinned base SHA on current `main`, after revalidating this specification's contracts against it; a preliminary revalidation at c16b315 (59 commits after the baseline) is in Evidence Record section 10 and must be repeated at the authorization pin, and the FZ-01 production surface has changed since `e08f77e`.
5. One focused PR on a dedicated branch. No register or ADR edits unless project state changes under the authorized process.
6. Clean-tree CI on Python 3.11 and 3.12 (DEBT-012); CI evidence stays provisional until the CI-integrity and test-isolation obligations are verified.
7. An implementer who is not the independent verifier. Verification runs against a pinned candidate SHA and the complete diff, with every FAILS row shown failing at the baseline and passing on the candidate.

---

# Part D — Owner decision register

**Already ACCEPTED, not reopened:** FZ-D1, FZ-D2. FZ-D3 is not an FZ-01 decision. Every entry below is **PROPOSED** until the owner records it; nothing here is an owner acceptance. Part D defines the decisions and their alternatives; Part F records the owner's dispositions and governs the status of every entry, and every alternative is superseded by the recorded value. Part E adds RT-i and A-5 to this register. Owner dispositions recorded 2026-12-10: every entry below is dispositioned at its recommended value; see Part F.

| ID | Decision | Recommended | Alternative (contract below) |
|---|---|---|---|
| Q1 | Retained output after a hard-constraint violation | (a) INCOMPLETE | (b) FAILED retaining the answer |
| Q2 | Exhausted planner recovery budget | (b) FAILED / `no_suitable_approach` | (a) ABSTAINED |
| Q3 | HTTP status for failures | 200 | non-2xx |
| M | Meaning of `success` | M1: handling completed with a designed response | M2: the request was fulfilled |
| RT-d | P14 partial module failure | INCOMPLETE / `partial_module_failure` | ANSWERED |
| RT-e | `meta.outcome` and `meta.code` | add | omit: INCOMPLETE and ANSWERED then differ on non-stream only through the caveat text |
| RT-f | Allowlist-by-type, fail-closed event projection | adopt (required by AC-6 to add `execution_id` to query events safely) | none offered: omitting it means not correlating query events with the execution ID |
| RT-h | SSE outcome frame | add | no frame; structured outcome on non-stream and persisted events only |
| A-1 | K2.2 module-failure limitation L-1 | acknowledge | extension into `planner.py` withdrawn from FZ-01 |
| A-2 | `DEC-02` | confirm it means the two pinned FZ-02 outcomes | name the artifact that defines it |
| A-3 | Reuse of an execution ID, concurrent or sequential (B.9 F): duplicate or contradictory events, or no event over a stale terminal root | acknowledge | exclusivity or invocation-scoped correlation as a separate change |
| A-4 | Live-delivery residuals: no queue, late subscribers, retention after enqueue, a root terminal event whose append failed leaves the stream open (E-8), stale queue content (B.9 E, F) | acknowledge | a stronger delivery guarantee needs registry changes: a separate, FZ-05-adjacent item |
| — | CLARIFICATION for P04 and P06 | **withdrawn by the specification**, not rejected by the owner | the owner may reinstate it as a separate change |

**Verified facts for the decisions.** Q1: DEBT-020 keeps WorkflowRuntime returning `success=False` with the output and `constraint_violations`; the orchestrator appends a caveat, emits `response_incomplete`, then `query_completed outcome='success'` (`orchestrator.py:580-590, 676-680`). Q2: `cognitive.planner_impasse_terminal` fires when the recovery budget is exhausted after repeated planner IMPASSE (`:411-433`); no governance decision is involved. Q3: the exception branch already returns HTTP 200 with `success=false` (`api.py:247-252`); SSE status is committed before the outcome is known; The CLI's post helper calls raise_for_status() (interface/cli.py:39), so a non-2xx response would make the CLI raise instead of printing the failure answer.

**Recommended wording.**

- **Q1(a):** 'When constraint_violations is non-empty, the query result SHALL be INCOMPLETE with code constraint_violation; the answer SHALL be the retained output plus the existing caveat; response_incomplete SHALL precede a query_completed event whose outcome is incomplete.'
- **Q2(b):** 'Exhaustion of the planner recovery budget SHALL yield FAILED with code no_suitable_approach and the existing answer; cognitive.planner_impasse_terminal SHALL be the sole query-terminal event and carry outcome failed and that code.'
- **Q3:** '`POST /query` SHALL return HTTP 200 for every structured outcome; FAILED is communicated by success=false, error=<code> and meta.outcome.'

**Consequence summary.** Q1(a) is the smaller diff and keeps DEBT-020's disclose-and-retain posture; (b) is stricter but classes a usable answer as a failure and changes persistence. Q2(b) is inability, not a deliberate decision, and keeps the taxonomy at six outcomes; (a) adds a member with one producer. Q3 = 200 keeps compatibility and is consistent across stream and non-stream.

## Authoritative outcome and `success` table

| Exit | Outcome (recommended) | `success` M1 | `success` M2 | Alternative offered |
|---|---|---|---|---|
| P01 | GOVERNANCE_REJECTED | true | false | — |
| P02 | GOVERNANCE_ESCALATED | true | false | — |
| P03 | per Q2 | per Q2 | per Q2 | Q2(a) |
| P04 | FAILED / `planner_rejected` | false | false | withdrawn |
| P05 | CLARIFICATION | true | false | — |
| P06 | FAILED / `clarification_pairing_unavailable` | false | false | withdrawn |
| P07 | FAILED / `compilation_rejected` | false | false | — |
| P08a, P11 | ANSWERED | true | true | — |
| P08b, P10 | FAILED / `workflow_failed` | false | false | — |
| P08c | per Q1 | true (a) / false (b) | false | Q1(b) |
| P09, P12, P15 | FAILED / `internal_error` | false | false | — |
| P13 | CLARIFICATION | true | false | — |
| P14 | none → ANSWERED; some → INCOMPLETE; all → FAILED | true / true / false | true / false / false | some → ANSWERED |
| X1 | not a result: exception branch, `success=false`, HTTP 200, as today | false | false | — |

### Contracts of the alternatives (superseded by the dispositions recorded in Part F; kept as history)

| Alternative | Outcome and `success` | `error` / `meta` | Terminal event and added metadata | Streaming | Side effects |
|---|---|---|---|---|---|
| **Q1(b)** | FAILED / `constraint_violation`, `false` | `error='constraint_violation'`; `meta.outcome='failed'`, `meta.code` | `response_incomplete` then `orchestrator.query_failed` with `outcome='failed'`, `code`, `error_type='ConstraintViolation'`, `execution_id`; **no** `query_completed` | tokens of the retained output plus caveat (the one exception to the no-output-on-FAILED rule), then `{'error':'constraint_violation'}`, `[DONE]` | skipped, as any FAILED |
| **Q2(a)** | ABSTAINED (added to `QueryOutcome`), `true` | `error=null`; `meta.outcome='abstained'`; no `meta.code`; `QueryResult.code` is `None` | `cognitive.planner_impasse_terminal` with `outcome='abstained'`, `execution_id`, no code | tokens, outcome frame, `[DONE]` | none: the path returns before any workflow or write |
| **Q3 non-2xx** | unchanged | identical `QueryResponse` body | non-stream FAILED → HTTP 500, and the exception branch also becomes 500; SSE stays 200 | unchanged | unchanged |
| **M2** | per the M2 column | unchanged | events unchanged; graph status still `completed` for every non-FAILED outcome | outcome frames unchanged | unchanged |
| **RT-d: some → ANSWERED** | ANSWERED, `true` | `meta.outcome='answered'`, no code | `query_completed outcome='success'` (baseline) | tokens, `[DONE]` | baseline |
| **RT-e omit** | unchanged | `meta` unchanged | unchanged | unchanged | unchanged |
| **RT-h no frame** | unchanged | unchanged | unchanged | stream identical to the baseline for every non-FAILED outcome | unchanged |

---

# Verdict

## READY FOR THE INDEPENDENT READ — all owner decisions recorded; NOT ACCEPTED

Every Part D entry was dispositioned by the owner on 2026-12-10 at its recommended value (Part F). Every returning exit and X1 is classified; the reconciliation helper is the minimal Option S helper (non-terminal roots only, with no evidence subscription, snapshot or repair), which stays inside the authorization boundary; the live-delivery and reuse residuals, including E-8, are stated and registered as A-3 and A-4; every alternative that remains offered has a contract; every acceptance criterion has a test.

**Specification acceptance needs the independent read in B.17 step 2.** Review rounds found a gap in the reconciliation helper each time it was elaborated, so that read should treat B.9 C as the highest-risk clause.

**Outstanding evidence, not hidden:** no FZ-01 test has been run. The Option S helper, T-46, T-54, T-56 and the SSE outcome frame are verified against source only. The Option F evidence handler was demonstrated in a scratch clone (E-6) and is not part of the adopted design. Not examined: Python 3.11 and CI, the web UI in a browser, `quality_score` (O-3). `DEC-02` is undefined in the baseline (A-2).

**Implementation remains NOT AUTHORIZED.**

---

# Part E — Review addendum (Revision 5.1; extends Part B and the Part D register)

An eighth review pass re-verified the load-bearing claims against `e08f77e`, ran what could be run, and model-checked the reconciliation helper. **Results:** all roughly 120 citations were re-read and none is wrong; the routed-event inventory is complete for the K4.2 path (E-9); an exhaustive model check of the B.9 C rules found no violation of its invariants (E-10). It found four errors, now fixed in place, and **two issues that need an owner decision**.

## E.1 Errors fixed in place

- **False-alarm warning.** B.9 C said to log a warning when the observed terminal type disagrees with `intent`. In P08c the workflow root is `failed` while `intent` is `completed`, so that rule would warn on **every INCOMPLETE query**. The warning now compares only against the root's recorded status.
- **Under-specified calls.** The consolidation dropped the status-step call and the repair payload. B.9 C now fixes them: `record_status(root, intent)` with WorkflowRuntime's summary strings, and the payload `{execution_id, node_id, status, summary, outcome, code, reconciled}` from the existing source name `StreamingAPI`.
- **Inconsistent exception response.** The exception branch carried no `meta.outcome` or `meta.code`, unlike every other FAILED response. It now gains both (`failed`, `internal_error`).
- **Q3 consequence unverified.** The CLI's post helper calls `raise_for_status()` (`interface/cli.py:39`), so the Q3 alternative (non-2xx for FAILED) would make the CLI raise instead of printing the failure answer. That strengthens the recommendation of HTTP 200.

## E.2 Decision RT-i — scope of the reconciliation helper (ACCEPTED by the owner, 2026-12-10: Option S)

**Finding.** The original task states that no new reliability, retry, event-delivery or retention subsystem is authorized. B.9 C to F (a request-scoped evidence subscription, a root snapshot, a freshness test and a repair emission) is an append-failure repair mechanism, and it drew a finding in every review round. The deterministic gaps FZ-01 must close need much less.

|  | **Option S (recommended): minimal** | **Option F: evidence-gated repair (B.9 C to F as written)** |
|---|---|---|
| Helper | If a graph exists and its root is non-terminal: `record_status(root, intent)` (contained), then emit exactly one terminal event of the `intent` type (contained). If the root is terminal or no graph exists: do nothing | The full helper of B.9 C, with subscription, snapshot, stale-root handling and repair |
| Closes | Every deterministic gap: no workflow ran (P01–P07, P09 before a workflow, P13); early WorkflowRuntime failures (E-4); preflight failures; a workflow that crashes mid-run | The same, plus a missing root terminal event after an append failure (E-8), and stale roots under sequential ID reuse |
| Leaves open | **E-8** (root terminal append fails: the stream can stay open); a stale terminal root under sequential reuse (no emission); under concurrent reuse a possible duplicate same-type event. All registered under A-4 | Residuals already listed under A-4 |
| Authorization | Within the stated boundary | Needs the owner to widen it to evidence-gated repair |
| Tests | T-47 to T-53, T-55 and AC-18 are withdrawn; AC-17 and AC-20 are retained in their Option S wording; add **T-56**: a non-terminal root gets exactly one terminal event and a terminal root gets none (no exception, stream state unspecified for E-8). T-25 (a) and (b) become documented-residual checks; T-40 and T-46 reduce to the non-terminal rule (T-51 is withdrawn) | all rows as written in B.14 |

**Recommendation: Option S.** It stays inside the authorization and is far smaller; Option F's added value is limited to infrastructure faults and ID reuse, and it can be taken later as a separate hardening change. **Risk of S:** if persistence flaps at the root terminal, a live subscriber can wait indefinitely, which is the baseline behavior for that fault. The owner may choose F knowing it adds a mechanism the original boundary excludes.

## E.3 Acknowledgment A-5 — alignment with the K4.2 Diagnostic architecture (ACCEPTED by the owner, 2026-12-10)

**Finding.** `docs/architecture/K4_2_CONTRACT_EVOLUTION_AND_DIAGNOSTIC_ARCHITECTURE_SPECIFICATION.md` (dated 2026-08-14; its authority status was not established in this review) plans a Diagnostic System with `FailureRecord` and `reason_code`s, and states that the orchestrator's existing ad hoc `error_type` strings are to be replaced by real `reason_code`s on the same `orchestrator.query_failed` event (line 824). `FailureRecord` does **not** exist in the baseline. FZ-01 adds `QueryCode`, a `code` key and new `error_type` strings.

**Proposed resolution.** (1) `QueryCode` is the public API vocabulary; the event `code` and `error_type` additions are interim internal metadata that the Diagnostic System may later supersede. (2) Minimize new strings: P08b reuses the existing `error_type='WorkflowFailure'` (K2.2 already uses it); `ConstraintViolation` exists only under the Q1(b) alternative and `AllModulesFailed` only on the legacy path. (3) The owner confirms there is no conflict, or names the vocabulary to use. Authority status of that document: **UNRESOLVED**.

## E.4 Impact statement (B.18, required by the project's change rules)

| Dimension | Impact |
|---|---|
| Architecture | One additive module and a wrapper; the validated 4-process runtime model is unchanged |
| Governance (Law 1) | No new autonomous capability; governance rejections and escalations become explicit outcomes; no bypass |
| Replay and event sourcing (Law 2) | Payload additions are additive; new `incomplete` label on `query_completed`; repair events (Option F only) carry `reconciled`. The only non-test consumer of `query_completed` found is `scripts/integration_check.py` (K2.2 path, unaffected). ADR-K3.5-01 is satisfied: EventStream is used |
| Observability | New payload keys, the SSE outcome frame, warning logs for contained reporting failures; no new metrics; one span unchanged |
| Security | Fail-closed projection; no raw error on the remediated surfaces; pre-existing O-1 unchanged |
| Compatibility | Two `handle()` text changes; additive SSE frame; HTTP status unchanged; CLI unaffected at 200 |
| Migration and operations | None; Option F adds two subscriptions per request |
| Documentation | `KERNEL_ARCHITECTURE_v1.0.md` section 15 event table (lines 727-728) stays accurate; an `outcome` note is optional; no ADR change |
| Rollback | Code revert |

## E.5 Clarifications and residuals found

- **Single-module branch (Option F):** the evidence context and root snapshot are established at generator start for both SSE branches; the single-module branch releases them without reconciling.
- **Client disconnect:** reconciliation does not run when the generator is closed; cancellation is out of scope.
- **Drift gate:** the new `QueryResult` contract module passed the gate in a scratch experiment (E-11), so no declaration under `scripts/check_drift.py`'s ownership rules is expected, and scripts/* stays unchanged. If the gate fails on the candidate for another reason, that is reported as a finding and the gate is not edited without separate authorization (AC-13).
- **Node events carry an empty ****metadata**** key;** the projection drops it (E-9).

## E.6 Updated register entries and verdict

| ID | Decision | Recommended | Alternative |
|---|---|---|---|
| RT-i | Scope of the reconciliation helper (E.2) | Option S, minimal (ACCEPTED 2026-12-10) | Option F, evidence-gated repair |
| A-5 | Alignment with the K4.2 Diagnostic architecture (E.3) | acknowledge the proposed resolution (ACCEPTED 2026-12-10) | name the vocabulary to use |

Recommended selections: **Q1(a), Q2(b), Q3 = HTTP 200, M1, RT-i = S.**

**Every register entry was dispositioned by the owner on 2026-12-10 (Part F). READY FOR THE INDEPENDENT READ; NOT ACCEPTED****.** The independent read in B.17 step 2 is still required, and should treat the owner's RT-i choice as fixing which version of B.9 C to F is in force. No FZ-01 test has been run. **Implementation remains NOT AUTHORIZED.**

---

# Part F — Owner disposition record (2026-12-10)

The owner first accepted **RT-i (Option S)** and **A-5**, then instructed **'follow your recommendation'** for everything still open. Each entry is therefore recorded at its **recommended value**. This record is not specification acceptance, and the owner may correct any entry; A-2 in particular records a factual confirmation made through that blanket instruction.

| ID | Decision | Recorded value | Status |
|---|---|---|---|
| Q1 | Retained output after a hard-constraint violation | (a) INCOMPLETE / `constraint_violation`, `success=true` | ACCEPTED |
| Q2 | Exhausted planner recovery budget | (b) FAILED / `no_suitable_approach` | ACCEPTED |
| Q3 | HTTP status for failures | 200 for every structured outcome | ACCEPTED |
| M | Meaning of `success` | M1: handling completed with a designed response | ACCEPTED |
| RT-d | P14 partial module failure | INCOMPLETE / `partial_module_failure` | ACCEPTED |
| RT-e | `meta.outcome` and `meta.code` | add (including the exception branch) | ACCEPTED |
| RT-f | Allowlist-by-type, fail-closed event projection | adopt | ACCEPTED |
| RT-h | SSE outcome frame | add | ACCEPTED |
| RT-i | Scope of the reconciliation helper | Option S, minimal | ACCEPTED |
| A-1 | K2.2 module-failure limitation L-1 | acknowledged | ACKNOWLEDGED |
| A-2 | `DEC-02` | confirmed as meaning the two pinned FZ-02 outcomes, `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` | CONFIRMED |
| A-3 | Reuse of an execution ID | acknowledged | ACKNOWLEDGED |
| A-4 | Live-delivery residuals, including E-8 | acknowledged | ACKNOWLEDGED |
| A-5 | Alignment with the K4.2 Diagnostic architecture | accepted | ACCEPTED |
| — | CLARIFICATION for P04 and P06 | stays withdrawn | — |

**What this fixes in the text.** The following alternatives are **not in force**, and an independent reader should read only the recorded values: Q1(b), Q2(a) and the ABSTAINED outcome, the non-2xx variant of Q3, M2, the RT-d ANSWERED variant, RT-e omitted, RT-h with no frame, and Option F. The contracts for them stay in Part D and Part E as history.

**What remains before acceptance (B.17).**

1. **Step 1** (written disposition of every register entry) is satisfied by this record **as given in the conversation**. Transcribing it into the project's own decision register (the FZ decision record in `KNOWN_ISSUES.md`) is a project-state change that the original task did not authorize, so it needs its own authorization.
2. **Step 2:** one independent clause-by-clause read of this text by someone other than its author, treating B.9 C as the highest-risk clause.
3. **Step 3 onward:** acceptance of the specification, then a separate written implementation authorization, a new pinned base SHA, one focused PR, clean-tree CI on Python 3.11 and 3.12, and an independent implementation verifier.

**Status after this record:** all owner decisions are recorded; the specification is **READY FOR THE INDEPENDENT READ**. It is **not accepted**, no FZ-01 test has been run, and **implementation remains NOT AUTHORIZED.**

---

# Revision 5.2 — change note (2026-12-10)

An independent review of Revision 5 raised eight findings. That review did not check the Evidence Record or the source code, so the source-level checks below are mine. **All eight were verified; none reopens an owner decision.** The text above has been corrected in place.

| Finding | Check | Where fixed |
|---|---|---|
| F-01: the objective promised more than L-1 allows | Confirmed | B.3 narrowed to failures visible to the Orchestrator, with L-1 and A-1 named as the exception |
| F-02: AC-9 contradicted Option S; the preflight node operation was unspecified | Confirmed | AC-9 rewritten (QueryResult and framing never change; node state set before a failed append is kept; a failed graph mutation can lag); B.9 B step 0 prescribes a best-effort `record_failure` on an existing response node; T-46 aligned |
| F-03: T-43 was broader than B.6; P11 and P14 text unproven | Confirmed as a proof obligation, then **checked:** failed-module text on both paths is built as `[Error in <module>: <ExceptionType> (ref <uuid>)]` (`orchestrator.py:861-862`, `planner.py:181-182`), so the exception message is never in the answer; a module that returns an error-bearing result supplies its own text, which is not examined | T-43 narrowed to the remediated surfaces; B.6 states the exception; T-57 and AC-22 added; V-15 |
| F-04: no single outcome crosswalk; preflight events undefined | Confirmed | Crosswalk inserted after the B.7 payload table; preflight failures emit **no** query-terminal event; the graph column is stated to be lifecycle, not query correctness |
| F-05: the review addendum disagreed with B.13; T-56 named three of six states | Confirmed | E.2 corrected (AC-18 withdrawn, AC-17 and AC-20 retained); T-56 covers all six non-terminal states |
| F-06: INCOMPLETE side effects mislabelled | Confirmed | B.11 class renamed 'gated on outcome != FAILED'; the persistence of INCOMPLETE output is stated |
| F-07: drift-gate scope unsettled | **Checked:** adding a new `core/query_result.py` (dataclass and enum) to a scratch clone left the gate at exit 0 with no violations (E-11) | E.5 updated: no declaration needed, `scripts/*` unchanged |
| F-08: superseded alternatives left in normative text | Confirmed | ABSTAINED and the Q1(b) and Q2(a) references removed from B.4 and B.7; DEC-02 shown as confirmed; Part D and Part F authority stated |

**Status after Revision 5.2:** **READY FOR THE INDEPENDENT READ** of this revision. It is **not accepted**, no FZ-01 test has been run, and **implementation remains NOT AUTHORIZED.**

---

# Revision 5.3 — change note

The independent read found that Revision 5.2 did **not yet pass B.17 step 2** and bounded the correction set; a later review of experiment E-12 found two overstated claims. Applied to Part B (Parts D and F are untouched; no owner decision is reopened):

- **AC-9 and T-25** separate a failed root-status append (propagates; classified FAILED via P09) from a failed root terminal-event append (contained by the unchanged WorkflowRuntime; classification follows the workflow result).
- **B.7** drops the Q1(b) `ConstraintViolation` reference; **B.8** uses one allowlist per event type for events shared by WorkflowRuntime and the reconciliation.
- **T-57 and AC-22** are corrected for P14 all-failed; the **P10-only `error_ref`** invariant and the **non-stream startup exception** are stated; **T-32** covers only projected fields.
- **E-12** now models the adopted Option S specification (not production code); **B.9 C** states persistence semantics, the event's meaning (a lifecycle-end notification) and the guard's scope; **T-58** (guard through real entry points) and **T-59** (overlapping reuse) are added.
- **Revalidation** against `c16b315` is recorded in the Evidence Record, section 10; it must be repeated at the pin used for authorization.

**Status:** awaiting a new independent read of this revision. **Not accepted. Implementation remains NOT AUTHORIZED.**
