> **SUPERSEDED by Revision 3** (`FREEZE_REMEDIATION_REGISTER_NOV2026.md`). Preserved verbatim as the immutable predecessor; content as of commit `46ee2f4`. Do not use for closure decisions.

# Kernel v1.0 — Freeze Remediation Register, Revision 2

**Status:** PROPOSED control artifact, Revision 2 (2026-11-28T05:45Z, review-sandbox clock). Documentation only. **It authorizes nothing:** no implementation, merge, PR closure, tag, branch-protection change, policy acceptance, risk acceptance or freeze verdict. Every acceptance criterion in Part B is **PROPOSED** and binds no one until the project owner ratifies it.

**Revision 1** is preserved verbatim (apart from a one-line banner) as `FREEZE_REMEDIATION_REGISTER_NOV2026_REV1.md` (content as of commit `dea0ea7`). Git history preserves every intermediate state. Revision 2 changes the *data model*, not just the wording; see §0.

Companions: `FREEZE_BLOCKER_AND_PRE_FREEZE_DEBT_REVIEW_NOV2026.md` (read-only diagnostic baseline, unchanged by design) and `FREEZE_REVIEW_EVIDENCE_NOV2026/` (evidence files, reproduction scripts and `EVIDENCE_MANIFEST.tsv` with SHA-256, executor and limitations per item).

The register is organised as four linked parts joined by immutable IDs: **Part A** decisions (`ACC-` accepted, `DEC-` outstanding), **Part B** remediation (`DEF-` defects, `DOC-` documentation rows), **Part C** evidence (provenance, `EVG-` gaps, PR inventory, search scope), **Part D** freeze disposition. Whether to split them into four files is an owner choice (§E3, question 7).

## 0. Revision log — second-pass review → Revision 2

| # | Second-pass finding | Disposition |
|---|---|---|
| 1 | One status field cannot hold four independent states | ADOPTED — §1.3 closure model; Part B carries four separate fields plus a derived disposition. |
| 2 | Evidence not pinned: "baseline SHA for every row" misleading | ADOPTED — §1.1 reworded; Part C1 gives finding baseline, reproduction target, candidate target and CI target per row; `EVIDENCE_MANIFEST.tsv` adds SHA-256, command, environment, executor, result, limitations. Limit: original run times were not recorded at execution; the manifest uses file times and says so. |
| 3 | DEC-10 too broad for one decision | ADOPTED — DEC-10 (cancellation) and DEC-11 (deadline/timeout) separated; A3 holds a scenario matrix the ADR must fill, including races, cleanup failure and non-terminable providers. |
| 4 | Accepted decisions relied upon exist only implicitly | ADOPTED — A1 lists ACC-01 to ACC-05 with artifact, version, acceptance evidence, scope and reopen conditions; DEC-06 closure now needs all three dispositions. Finding: ACC-03's owner directive is stated to be outside the repository, so its acceptance evidence cannot be checked from it. |
| 5 | DEF-09 criteria allowed an out-of-tree import-time database | ADOPTED — the reviewer is right; DEF-09 now requires that import performs no persistent-storage initialisation at all (E-10). |
| 6 | DEF-08/09 scope too narrow | ADOPTED — whole-tree content comparison, mutation detection, the unattributed writer, and a general (not DEF-01…06-only) provisional-evidence rule (§1.6, §E1). |
| 7 | DEF-15 misnamed; relationship to DEF-07 unresolved | ADOPTED — retitled (E-11); one test-inventory integrity requirement and a negative-test requirement added. Whether DEF-07's suite-shrink item already covers skips is **unknown** (register-only) and stays an open question. |
| 8 | Dependency graph mixes hard and preferred order; DEF-10 vs DEC-01; CI circularity | ADOPTED — typed relationships H/P/V/C/S (§1.4); **DEF-10 → DEC-01 confirmed** (PR #112's `EventStreamSink` appends to the project EventStream); provisional versus qualified CI evidence (§1.6). |
| 9 | DEF-05 needs abuse resistance, not only a bound | ADOPTED as PROPOSED criteria. |
| 10 | No freeze risk-disposition model | PARTLY ADOPTED — Part D adds the field, vocabulary and accepted-risk record. **Every open row is `OPEN RISK`**; no row is set to `MUST FIX` or `ACCEPTED RISK` because those are owner dispositions. The verdict model (PASS / CONDITIONAL PASS / NO-GO, frozen commit, freshness, invalidation) is folded into DEC-04. |
| 11 | Subjective or incomplete criteria (DEF-04/05/11/12/13/16) | ADOPTED in the criteria text; DEF-11 deterministic fixtures are still to be specified by the owner. |
| 12 | Authentication is not authorization; proxy and SSE limits | ADOPTED — DEF-10 requires a route-by-route authorization matrix; DEC-12 asks whether there is one shared credential or individual principals (source reads as one shared bearer token, STATIC). SSE and forwarded-header probes are now stored and scripted (EV-09) but remain in-process only. |
| 13 | EVG-05 should separate exposure, execution boundary, upgrade and risk acceptance | ADOPTED — EVG-05A to EVG-05D. |
| 14 | Stale PR inventory; split DOC-01 | ADOPTED — C3 refreshed at revision time; DOC-01 split. PR #112's head was observed as `6ae30a9` by the reviewer and is `990a0b76` at this revision's read; new PRs #118, #120, #121 recorded. |
| 15 | Priority order | NOTED — all P0 items are addressed; P1/P2 items are addressed except those listed as open in §E3. |
| 16 | Four artifacts joined by immutable IDs | ADOPTED as four parts in one file plus the manifest; evidence is appended against its real SHA and superseded conclusions stay traceable through the errata table. |

Qualifications recorded rather than adopted silently: (a) the review's "do not begin another broad remediation programme" is consistent with this register authorizing none; (b) this review did not retrieve CI artifacts and `EV-10` is reported, not retrieved; (c) two corrections below (E-10, E-12) are the author's own, found while preparing this revision.

## 1. Conventions

**1.1 SHAs and targets.** `fbe1ebdef553b52abf270a819d976d2e078feeef` is the **finding baseline** for rows first identified in the baseline report; `cc446f87e72d5f8277da3c293a88ee79a7e872bd` is `main` at this revision. These are not the evidence targets. Each row's **reproduction target**, **candidate/merge/verification target** and **CI target** are separate and are listed in Part C1. A reader must not infer that evidence was produced at the finding baseline.

**1.2 IDs.** `ACC` accepted decision · `DEC` outstanding decision · `DEF` implementation defect · `DOC` documentation row · `EVG` evidence gap · `EV` evidence item · `E` erratum. IDs are immutable: never reused or renumbered. A superseded row stays, marked `SUPERSEDED BY <id>`. IDs here are local and deliberately do not reuse the project register's `B1…B9` batch labels.

**1.3 Closure model.** Each defect row carries four independent fields. None implies another (`PROJECT_INSTRUCTIONS.md` §0.3, §16.5, §24.2).

| Field | Values |
|---|---|
| Decision | `ACCEPTED` · `PROPOSED` · `OPEN` · `DEFERRED` · `REJECTED` · `N/A` — status of the governing owner decision(s) for the row (Part A). Criteria ratification is separate: every Part B criterion is PROPOSED and closure also requires the owner's ratification of that row's criteria. |
| Implementation | `NOT STARTED` · `IN PROGRESS` (a candidate exists, unmerged) · `COMPLETE` (merged) · `BLOCKED` · `N/A` |
| Verification | `NOT RUN` · `FAILED` · `PASSED` · `INCONCLUSIVE` · `N/A` — `PASSED` requires qualified evidence (§1.6) and an independent review (`IR`) |
| Reconciliation | `PENDING` · `COMPLETE` · `N/A` — whether the project registers (`KNOWN_ISSUES.md`, `CURRENT_STATE.md`) match the latest implementation and evidence |

Displayed disposition is **derived**, never typed in:

| Condition | Derived disposition |
|---|---|
| Decision ACCEPTED or N/A, Implementation COMPLETE or N/A, Verification PASSED, Reconciliation COMPLETE, criteria ratified | `CLOSED` |
| As above but Reconciliation not COMPLETE | `VERIFIED, NOT CLOSED` |
| Implementation COMPLETE, Verification NOT RUN or INCONCLUSIVE | `FIXED, UNVERIFIED` |
| Implementation COMPLETE, Verification PASSED, Decision OPEN or PROPOSED | `NOT ELIGIBLE FOR CLOSURE` |
| Decision OPEN or PROPOSED, or Implementation BLOCKED, with work not yet complete | `BLOCKED` |
| Decision DEFERRED | `DEFERRED` — never closed; the freeze disposition (Part D) needs an explicit owner choice |
| Anything else | `OPEN` |

For an `EVG` row, Implementation is `N/A` and the Verification field is the evidence state. A `DOC` row closes only when the documentation change is merged, checked against the live state and independently reviewed.

**1.4 Relationship types** (never mixed): `H` hard dependency (cannot be implemented or accepted without it) · `P` policy dependency (needs an owner decision) · `V` verification dependency (cannot be independently verified until it holds) · `C` coordination order (recommended sequence; work may proceed independently) · `S` shared scope (same subsystem; neither blocks the other).

**1.5 Freeze disposition** (Part D): `MUST FIX` · `OPEN RISK` (not yet dispositioned; blocks pending decision) · `DEFERRED` (postponed, no risk accepted; does not by itself permit a freeze) · `ACCEPTED RISK` (owner accepts a defined residual risk; only under ratified freeze criteria) · `NOT APPLICABLE` (evidence shows the condition does not apply) · `VERIFIED CLOSED`. `DEFERRED` never becomes `ACCEPTED RISK` implicitly. An accepted risk needs: exact affected feature or deployment boundary; risk description; impact and likelihood; compensating controls; named accountable owner; acceptance date; expiry or reassessment date; reopen events.

**1.6 Evidence classes.** **`IR`** = independent review of a pinned candidate SHA by a reviewer or session that did not author it, against the baseline reproduction. **`CE`** = CI success plus test-collection evidence plus per-test results (log or artifact showing the named tests were collected and passed, not skipped or deselected). **Provisional CI evidence:** a green workflow or full-suite result that may support a finding but cannot alone establish closure. **Qualified CI evidence:** execution, collection, exclusions and gate behaviour meet the accepted verification requirements. Until DEF-07, DEF-08, DEF-09 and DEF-15 are verified for the outcome class relied upon, all CI evidence is provisional.

**1.7 Evidence tags.** `CONFIRMED` (reproduced or traced in live code) · `STATIC` (read, not executed) · `REGISTER-ONLY` (taken from project registers, not re-checked) · `REPORTED` (supplied by the project side, not retrieved here) · `UNVERIFIED`.

**1.8 Owners and authority.** Implementation owner is `UNASSIGNED` for every row; no assignment is recorded and assigning one is an owner decision. The default closure authority is the project owner, on evidence from `IR`. Decisions close only by the owner's written decision. The dated Nov 2 `docs/engineering/DEBT_BRANCH_OWNERSHIP_REGISTER_2026-11-02.md` is a branch/PR snapshot and was not re-inventoried; Part C3 is a fresh partial inventory.

## 2. Errata against the baseline report and Revision 1

| Ref | Earlier text | Corrected / upgraded position |
|---|---|---|
| E-1 | §5.1: namespace tests are not allowlisted, "so CI must pass them on its runner" | That was an **inference**. Observed: CI run `45521998261`, job `tests` — steps "Run test suite", "Upload full test output" and the gate all `success`. The per-test job log lives on a storage host not reachable from the review sandbox, so the eight namespace tests' individual results were **not seen**. Whether CI exercises or skips those tests is open (EVG-01); see also E-8. |
| E-2 | §3.3 DEBT-043: "still echoes the model-derived interpretation" | Imprecise. Live code confirms only the string at `content_anchor.py:317` and that `orchestrator.py:507-511` passes `structured_form["description"]` as the `interpretation`. That this equals the raw request (register: 33 of 33 rows) is **REGISTER-ONLY**. The register lists **three** defects (echo, `"; ".join` step-joining artifact, fixed example text) plus plan truncation; severity Low; dormant while `creative_content_anchor_enabled = false`. |
| E-3 | §2 FZ-07 R-1: STATIC | Behaviour **CONFIRMED** through the gate's own `evaluate()`: two failing parametrized IDs containing `" - "` collapse to one truncated ID (`tests/t.py::test_f[a`); count reconciliation then fails closed (`3 failed but 2 distinct FAILED node ID(s)`); an allowlisted failing ID containing `" - "` appears as a **new** failure (false red). **False green also reproduced, with a precondition:** with a hand-truncated allowlist entry (`tests/x.py::test_p[a`) and one real failing `tests/x.py::test_p[a - b]`, `evaluate()` returned `ok=True` (known failure seen, no new failure); with an empty allowlist the same output is red. The register already documents this limit and states such an entry "must never be written"; none of the 34 current allowlist entries contains `" - "` or is truncated, so it is not exploitable on `main` today without someone adding such an entry. |
| E-4 | §2 FZ-06: STATIC (default factory only) | All three production `CapabilityRequest(...)` sites (`core/capabilities/adapter_runtime.py:62`, `core/workers/capability_executor.py:116`, `core/workers/planner.py:321`) omit `trace_id`, so the `uuid4` default applies; `CapabilityResult` carries no identity field. Traced, not executed. (The register cites `planner.py:298`; the line has moved — see DOC-05.) |
| E-5 | §3.1 DEBT-012: writer "not necessarily a test", not attributed | **Attributed** (§4: DEF-08, DEF-09). Three full-suite runs produced identical tracked-file changes. TOML writers are specific tests; the SQLite change is an **import-time side effect**, identical with no test running. |
| E-6 | §5.3 / §6: SSE routes and proxy headers not probed | Partially probed in-process (EVG-02, EVG-03). Authorized-stream behaviour, real sockets and a real proxy remain untested. |
| E-7 | (assessment of baseline) FZ-05a "externally triggerable" | The creation path requires the bearer token (§5.3 probe: `/executions/*` return 401 unauthenticated), so growth is triggerable by any **authenticated client**, not an anonymous caller. Still unbounded; wording matters for severity. |
| E-8 | §5.1: the 8 `test_namespace_backend.py` failures are "environmental (this sandbox lacks namespace privileges)" | **Wrong cause; corrected.** Namespaces work in the review sandbox (`unshare` succeeds, `/sys/fs/cgroup/memory` is writable, the module's skip condition passes). The 8 failures came from the review venv: the tests run `sys.executable`, a venv path that does not exist inside the backend's chroot, so `os.execvp` fails (`FileNotFoundError`, `core/sandbox/backends/_ns_init.py:97`). Run with the system interpreter, **all 14 tests in the file pass** (4.34 s; `PYTHONPATH=<venv site-packages>:<repo> /usr/bin/python3 -m pytest tests/core/sandbox/test_namespace_backend.py -v -rs`). That is a single environment (system Python, cgroup v1). Classification: **test-environment failure caused by interpreter location**, not a privilege limit and not a sandbox-escape finding; the tests' dependence on `sys.executable` being visible in the chroot is noted but not judged here. The baseline report's "full suite: 8 failed" figure stands as a measurement; its stated cause does not. |
| E-9 | (this register, first version) DEF-02 criteria: "`CancelledError` propagates after cleanup" | **Pre-empted an owner decision; corrected.** Issue #105 states the cancellation contract is a decision not yet taken — (a) re-raise, (b) return a result marked cancelled and have callers honour it, or (c) a hybrid — and also asks whether a cancelled node may ever be retried. DEF-02 criteria are now contract-neutral and a new DEC-10 holds the decision. |
| E-10 | (Rev 1, DEF-09 criteria) "the database is created lazily **or lives outside the tracked tree**"; and the evidence note that `import interface.api` "changes the file" | **Criteria were too weak:** an out-of-tree database still created at import keeps the hidden import-time side effect. Corrected invariant in DEF-09. **Evidence refined:** the stack shows the database is **opened** at import (`core/context.py:34` via `:320`); the in-process hash taken before exit equals the original, while the on-disk bytes differ once the process has exited (`858b5af1…` → `a59c39a2…`; EV-12). So the write happens at connection close, interpreter exit or a WAL checkpoint — an inference; the exact write was not traced. |
| E-11 | (Rev 1, DEF-15) "CI **silently** skips the whole namespace-backend module" | The skip is **not silent**: the summary line reports `14 skipped`. The defect is that CI **permits the entire module to be skipped without failing the gate**, and `-q` shows no skip reason. Retitled. |
| E-12 | (Rev 1, EVG-05) external advisories "read 2026-11-26" | Date not recorded at the time; the review-sandbox clock read 2026-11-27T14:02Z at a later step and 2026-11-28T00:48Z at this revision. Rev 2 says "read during this review; exact date not recorded". |
| E-13 | (Rev 1, §1) "Baseline SHA for every row" | Ambiguous: evidence came from `fbe1ebd`, `cc446f8` and a reported CI run. Replaced by per-row targets (Part C1). |
| E-14 | (Rev 1, §8) closure of DEF-01…06 "depends on" DEF-08/09; "register ordering" shown as a dependency | Hard-coded to six rows and mixed technical dependency with preferred order. Replaced by typed relationships (§1.4) and a general provisional-evidence rule (§1.6, §E1). |
| E-15 | (Rev 1, EVG-06) PR #112 "7 files +704/−13" | Refreshed: head `990a0b76`, 9 files, +1119/−17 at read; the audit sink writes to the EventStream (creates the DEF-10 → DEC-01 policy dependency). |

---

# Part A — Decision register

## A1. Accepted decisions relied upon by this register

These are shown so that no defect row depends on an undocumented understanding. An accepted decision can be superseded; the version column is what was read, not a guarantee of currency.

| ID | Decision (as recorded) | Artifact | Version / merge | Owner acceptance evidence | Effective scope | Reopen conditions | Verified here |
|---|---|---|---|---|---|---|---|
| ACC-01 | **FZ-D1, option (a):** preserve the public `handle() -> str` compatibility contract; provide a structured internal result consumed by the API; do not change `handle()`'s return type; do not use a typed exception as the primary result channel. Does not by itself close FZ-01. | `KNOWN_ISSUES.md`, "Kernel v1.0 Freeze Remediation (Oct 2026)" → owner decision record 2026-10-16 | PR #83 merge `f9e49dd`; read at `cc446f8` | The record itself (owner decisions transcribed into the register); original owner message not in the repo — **UNVERIFIED** | FZ-01 only | As written in the artifact; not extracted here | Text read; acceptance REGISTER-ONLY |
| ACC-02 | **FZ-D2, option (i):** accepted for the stalled/deadline classes only. FZ-02 is recorded as implemented and verified only for provider-failure and stalled/deadline classes. | Same record | Same | Same | FZ-02 stalled/deadline classes | As written; not extracted | Text read; acceptance REGISTER-ONLY |
| ACC-03 | **C-plus containment** for DEBT-043 (owner directive 2026-10-19): at most three genuine plan steps, corrected formatting, an honest representation of intent, an artifact-appropriate question; safe failure when no genuine pairing exists. | `docs/architecture/decisions/ADR_KERNEL_07_CREATIVE_CONTENT_ANCHOR_DETECTOR.md` §10.5 | PR #88 merge `ef1351f` (disposition); PR #117 merge `0ef31d7` (implementation record). **PR #120 (open, head `36c12e94`) rewrites the implementation record** after the first version overstated where the fixed text applies. | The ADR states the owner's directive "is not part of this repository" — **acceptance evidence is outside the repo and UNVERIFIED here** | DEBT-043 clarification response path | Not extracted | Text partly read via the PR #120 diff |
| ACC-04 | **Dependency boundary decisions:** embedded-only boundary for Dependabot #1–#3; for #4 a boundary decision now with an upgrade direction later; `chromadb==0.5.3` pin provisional pending a compatibility study. | `KNOWN_ISSUES.md` DEBT-032 row and Oct 10 sync text; issues #65, #70 | Text as of `main` `cc446f8`; merge SHAs not recorded | REGISTER-ONLY | Alerts #1–#4 only; **#5–#7 were created after and are not covered by name** | Explicit reopen trigger recorded in the DEBT-032 addendum; not restated | REGISTER-ONLY |
| ACC-05 | **FZ-02 pinned outcomes not accepted:** `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` as `success=True` are an implementation constraint, not an approved contract (owner 2026-10-16). | Same FZ owner decision record | Same | Same | FZ-02 residual outcomes | As written | Text read; REGISTER-ONLY |


## A2. Outstanding decisions

| ID | Decision required | Why it matters / depends | Proposed closure condition | Status |
|---|---|---|---|---|
| DEC-01 | **FZ-D3:** which `EventStream` event classes are audit-durable; whether archival or compaction is acceptable. | Blocks DEF-06. `EventStream` is the Law 2 audit record: nothing may be deleted or compacted before this is decided. Also governs DEF-10: PR #112 appends authentication audit records to this EventStream. | Written decision (ADR) enumerating durable classes and the retention/compaction rule; recorded `ACCEPTED`. | OPEN |
| DEC-02 | Outcome policy for `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` (currently pinned `success=True`: an implementation constraint, not an owner-approved contract — `KNOWN_ISSUES.md` FZ decision record). | Blocks DEF-03; determines how DEF-01 classifies them. FZ-D2 covers stalled/deadline only. | Per-class success/failure semantics stated, including where partial text lives. | OPEN |
| DEC-03 | R-1 signature policy (last recorded as `PROPOSED`, not `ACCEPTED`). | Governs when DEF-07's gate may be called freeze-grade. Source documents are not on `main`; not re-verified here. | Owner acceptance after genuine environmental exception chains are observed and independently evaluated (last-recorded condition). | PROPOSED (REGISTER-ONLY) |
| DEC-04 | Ratify the freeze-manifest verdict criteria, re-pin the draft from `488129b`, and **settle the verdict model**: `PASS` / `CONDITIONAL PASS` (if permitted) / `NO-GO`; which dispositions (Part D) are compatible with each; the exact commit to freeze; evidence freshness; what changes invalidate an obtained verdict; the accepted-risk record requirements (§1.5); severity and exposure assessment. | Draft v0.1 exists only on `origin/security/codeql-findings-sep2026`, stale, criteria unratified. A verdict is not portable to a later `main` SHA. No verdict can be rendered until criteria and evidence are reconciled. | Criteria ratified in writing; manifest pinned to a stated SHA; evidence labelled; invalidation rule stated. | OPEN |
| DEC-05 | ADR-KERNEL-09: authorization model for mutating API routes. | Blocks DEF-10's authorization criteria. Authentication is not authorization. | ADR recorded `ACCEPTED` with roles/permissions per route. | PROPOSED |
| DEC-06 | DEBT-012 ownership and scope, three questions: (1) who owns the work; (2) is PR #91 reused or replaced; (3) are DEF-08 and DEF-09 one workstream or two (both writers are now attributed, EV-02/03/12). | Blocks DEF-08 and DEF-09. | A written disposition for **each of the three questions** (an explicit deferral of one is a valid disposition). | OPEN |
| DEC-07 | CTX-AUTH-001b: is the deferral a freeze exception (an `ACCEPTED RISK` with the §1.5 fields) or must-fix? "Deliberately deferred" is not an accepted exception. | DEF-14 holds the deferral; the decision about its freeze status is this one. | Explicit `ACCEPTED RISK` record, or `MUST FIX`. | OPEN |
| DEC-08 | FZ-06 identity: locate an existing accepted decision on end-to-end execution identity, or accept a new one. The decision must define the identities for request, goal/mission, execution, invocation and retry attempt and their parent–child relationships, and replay semantics. | The register records absence of an implementation only; existence of a design decision is **UNVERIFIED**. Blocks DEF-04. | Existing decision located and verified (artifact and SHA) or new ADR `ACCEPTED`. | OPEN |
| DEC-09 | Is executed evidence for the namespace sandbox backend required for the freeze, and by what means (CI on a cgroup-v1-capable runner or container, a dedicated verification host, or the author-run evidence plus owner acceptance)? | Bears on EVG-01 and DEF-15; Law 3 (isolation) rests on this backend for task-runner execution. *Input (a second independent assessment, not an owner decision):* prefer CI-executed evidence — all 14 explicitly passed, none skipped, runner configuration recorded — on a capable runner or container if the hosted runner cannot provide the environment; author-run evidence should not become the default acceptance mechanism. | Written decision stating the required evidence form. | OPEN |
| DEC-10 | **Cancellation contract** (issue #105): representation (re-raise / cancelled-marked result / hybrid), propagation across worker, workflow, router and adapter layers, whether a cancelled node may ever be retried, what the workflow returns, cleanup duties, and shutdown, Ctrl-C and client-disconnect handling. "Hybrid" is not a decision until the A3 matrix is filled. | Blocks DEF-02. The issue states the decision has not been taken. *Input (a second independent assessment, not adopted):* a hybrid — worker cleanup keeps cancellation semantics, cancellation is never a retryable failure, an explicit `CANCELLED` workflow outcome, deadline-driven cancellation reaches node tasks, router and adapter, node timeout and external cancel have distinct reasons and retry rules. | ADR `ACCEPTED` with every applicable A3 cancellation cell filled, plus race, cleanup-failure and non-terminable-provider behaviour. | OPEN |
| DEC-11 | **Deadline and timeout contract:** how the graph budget, node deadline, router deadline and provider/adapter timeouts relate; whether a timeout is a kind of cancellation; retry policy per cause; what the terminal outcome is. | Blocks DEF-16. Referenced by, but separate from, DEC-10. Reproduced symptom: a 0.3 s graph budget did not stop a router-hung node until the router's own 2.0 s deadline (EV-06). | ADR `ACCEPTED` with every applicable A3 deadline cell filled. | OPEN |
| DEC-12 | **Supported deployment topology and principal model:** (a) one event loop, threads, multiple worker processes or multiple application instances (sets the scope of DEF-12's lock and of DEF-05's quotas); (b) one shared bearer credential or individual principals (sets what DEF-10 can authorize and whether audit can name an actor). | Source reads as a single bearer token in one token file (`interface/auth.py` L70-72, L165-167; STATIC); no per-principal identity found by grep. Blocks DEF-10 authorization criteria and DEF-12 scope. | Written statement of the supported topology and principal model. | OPEN |


## A3. Scenario matrix the DEC-10 and DEC-11 ADRs must fill

Every cell is an owner decision; none is pre-filled. Every applicable cell must be filled before either decision is `ACCEPTED`.

| Scenario | Signal | Terminal outcome | Retry policy | Required cleanup |
|---|---|---|---|---|
| External task cancellation | Caller cancels the task | owner | owner | owner |
| Graph deadline exceeded | Budget expiry | owner | owner | owner |
| Node timeout | Node deadline | owner | owner | owner |
| Router timeout | Router deadline | owner | owner | owner |
| Provider/adapter timeout | Adapter deadline | owner | owner | owner |
| Shutdown / Ctrl-C | Process signal | owner | owner | owner |
| Client disconnect | Disconnect signal | owner | owner | owner |
| Cancellation races successful completion | Both within one tick | owner | owner | owner |
| Cleanup itself fails | Exception during cleanup | owner | owner | owner |
| Provider cannot be physically terminated | Remote operation continues | owner | owner | owner |

DEF-02 must prove the implementation follows this matrix, not an independently invented policy. A probe with a faked provider stream does not show that a real remote provider stopped.

---

# Part B — Remediation register

## B1. Implementation defects (class DEF)

Closure fields per §1.3 as of this revision. Evidence for each row is in Part C1; severity and freeze disposition are in Part D. Rows not touched by the `fbe1ebd..cc446f8` diff keep their statuses, **UNVERIFIED at `cc446f8` beyond that diff scope**.

| ID | Finding | Relationships | Proposed acceptance criteria | Decision | Impl. | Verif. | Recon. | Derived disposition | Freeze disp. |
|---|---|---|---|---|---|---|---|---|---|
| DEF-01 | **FZ-01** — `/query` reports success regardless of workflow outcome. | P: ACC-01 (accepted), DEC-02 (class semantics); S: DEF-03, DEF-04; C: before DEF-04 and DEF-05 per the project register (technical necessity not established here) | Implements **FZ-D1 option (a)**: public `handle() -> str` unchanged; a structured internal result consumed by the API; **no** typed exception as the primary result channel. `POST /query` returns `success=False` for failed workflows per DEC-02 classes; failure observable as an event; streaming path consistent. | ACCEPTED | NOT STARTED | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-02 | **FZ-02 cancellation / issue #105** — `Worker.execute()` turns task cancellation into a failed `WorkerResult`; the workflow retry loop then treats it as an ordinary failure and retries. | P: DEC-10; S: DEF-16 | (PROPOSED, contract-neutral, from issue #105) A task cancelled mid-node produces **no retry** and is **not** returned as an ordinary failure; behaviour follows the contract chosen in DEC-10; regression fails on `main` and passes after. Shutdown, Ctrl-C and client-disconnect cancellation, and physical provider-side termination, are UNVERIFIED per the issue and each is verified or explicitly scoped out. | OPEN | NOT STARTED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-03 | **FZ-02 residual outcomes** — `EMPTY_RESPONSE`, `COMPLETED_WITH_PARTIAL_OUTPUT` pinned `success=True`. | P: DEC-02, ACC-05; S: DEF-01 | Per DEC-02, once decided; tests pin the accepted semantics; docs updated. | OPEN | BLOCKED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-04 | **FZ-06 / DEBT-030** — capability requests mint independent `trace_id`s; results carry no identity. | P: DEC-08; C: after DEF-01's failure-event contract per the project register (hard necessity not established here) | A single query yields orchestrator events, workflow-execution records and capability requests joined by one identity chain defined by DEC-08 (request, goal/mission, execution, invocation, retry attempt, with parent–child links); no independent `uuid4` is minted for an in-flow request; a retry is distinguishable from the original attempt while sharing its parent; replay reproduces the same causal links. | OPEN | NOT STARTED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-05 | **FZ-05a** — unknown execution IDs allocate registry state; registry never evicts. | P: DEC-01 (what must stay durable), DEC-12 (quota scope); C: DEF-01, DEF-04 per the project register; S: DEF-06 | (From an independent assessment, adopted as PROPOSED.) Unknown IDs allocate no persistent entry and retrieval never recreates a deleted or nonexistent execution; registry memory has a finite bound; **behaviour at capacity is defined** (admission, eviction, rejection); active executions are protected from eviction; creation is rate- and quota-limited per principal (scope per DEC-12) so one authenticated client cannot fill the global bound; terminal executions are cleaned up deterministically; volatile runtime state and durable audit history use separate retention rules, and nothing DEC-01 requires to be durable is lost. Kept separate from DEF-06. | N/A | NOT STARTED | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-06 | **FZ-05b** — no `EventStore` retention/compaction. | P: DEC-01; S: DEF-05, DEF-10 (same EventStream) | Defined only after DEC-01; must preserve Law 2 audit integrity. | OPEN | BLOCKED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-07 | **FZ-07 residual R-1** — CI gate cuts `FAILED` IDs at the first `" - "`. | P: DEC-03 and the corrective programme's own authorization gate (outside this register); V: governs whether green CI is qualified evidence for every row; S: DEF-15 | Per that programme's scenario-to-verdict contract; not restated here. Candidate PR #107 is a diagnostic draft, not for merge. | PROPOSED | BLOCKED | INCONCLUSIVE | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-08 | **DEBT-012A** — test fixtures persist content changes to tracked config. | P: DEC-06; V: until fixed, CI and full-suite evidence is provisional for rows relying on affected tests; S: DEF-09 | Starting from a clean worktree, the **complete tracked-file content** is unchanged after the relevant test execution (not only `config` and `data`); fixtures isolate writes to temporary paths; the harness **detects** tracked-file mutation (fails the run) rather than cleaning up afterwards; the `<between tests>` writer to `config/settings.toml` is identified; verified over repeated, reordered and partial runs, not one clean run. | OPEN | NOT STARTED | NOT RUN | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-09 | **DEBT-012B** — importing the app mutates tracked `data/context.sqlite`. | P: DEC-06; V: as DEF-08; S: DEF-08 | **Importing application modules must not initialise persistent storage, create or open a database connection, mutate any database, or perform unrequested filesystem writes.** Initialisation happens at an explicitly defined lifecycle boundary and is idempotent. Verified by: a fresh-process import creates no database and opens no connection; import changes no tracked or designated application file; explicit initialisation creates the database at the configured location; repeated initialisation is deterministic; callers of the removed module-level singleton still work (the compatibility and migration impact is assessed first, not assumed trivial); tests cannot share persistent state by accident. Constraints: Law 4, forbidden hidden side effects and hidden mutable globals. | OPEN | NOT STARTED | NOT RUN | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-10 | **DEBT-025** — authorization and durable audit. | P: DEC-05, DEC-01 (audit store is the EventStream, confirmed from PR #112), DEC-12; S: DEF-06; S: PR #118 (web CSP, DEBT-025 follow-up, draft) | Authentication and authorization have **separate** acceptance criteria. Authentication: the existing boundary (probed scope only) plus authorized-stream, real-socket and real-proxy evidence (EVG-02/03). Authorization: a route-by-route matrix — unauthenticated principal; authenticated principal without permission; principal with permission; access to another principal's resources where applicable — for `PUT /config`, `POST /update/install`, `/update/restart`, `/rollback`, `/modules/new`, `/import`; the principal model per DEC-12 and the ADR per DEC-05. Durable audit events for allowed **and** denied mutations, including storage-failure behaviour; the audit store and its retention follow DEC-01 (PR #112 uses the EventStream). | OPEN | IN PROGRESS | INCONCLUSIVE | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-11 | **DEBT-043** — content-anchor clarification defects (three, plus plan truncation). | P: ACC-03 (record under correction in PR #120); V: independent review of merged code; S: DEBT-046 (PR #121) | As selected by the owner (ACC-03, whose implementation record PR #120 is correcting): at most three genuine plan steps, corrected formatting, an honest representation of intent, an artifact-appropriate question; the four outcomes pinned in PR #120 (structural rejection, unexpected exception in `compile()`, safe failure, valid pairing). "Genuine" and "honest" need **deterministic fixtures and an independent semantic review checklist**, to be specified by the owner. The unexpected-exception outcome (`AttributeError` for a missing plan) is a pre-existing weakness now proposed as DEBT-046 (PR #121). | ACCEPTED | COMPLETE | NOT RUN | PENDING | `FIXED, UNVERIFIED` | `OPEN RISK` |
| DEF-12 | **DEBT-028** — no instance-level lock in `WorkflowRuntime`. | P: DEC-12 (topology) | Per the DEBT-028 register row: concurrent `execute()`/`resume()` on one `instance_id` cannot run simultaneously, **within the topology fixed by DEC-12** (a process-local lock does not certify a multi-process or multi-instance deployment). Tests cover execute/execute, execute/resume and resume/resume interleavings. | OPEN | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-13 | **DEBT-014** — DRIFT-10 checks only `intent.py`/`planner.py`. | none | DRIFT-10 covers the full cognitive directory or documents exemptions as DRIFT-07 does, **with an enumerated inventory of every production `evaluate_action()` call site** and a check that each is covered; 30 PASS / 0 FAIL alone does not show coverage. | N/A | IN PROGRESS | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-14 | **CTX-AUTH-001b** — parser-acceptance hardening. | P: DEC-07 | Defined by the owner's disposition (DEC-07). | DEFERRED | NOT STARTED | N/A | COMPLETE | `DEFERRED` | `DEFERRED` |
| DEF-15 | **CI permits the whole namespace-backend module to be skipped without failing the gate** (14 skipped in the reported run; `-q` shows no skip reason). Related in kind to DEF-07's suite-shrink item (E-11). | P: DEC-09; V: EVG-01; S: DEF-07 | One **test-inventory integrity** requirement covering expected discovery, collection, unexpected deselection, unexpected skip, known exclusions with justification, and per-test results. For the namespace backend the expected inventory is the 14 tests of the module, all executed and passed. Either the module runs where it cannot skip (cgroup-v1-capable runner or container), or the gate fails on an unexpected skip in a declared must-run set; skip reasons are recorded (`-rs`); the skip count is asserted. **Negative test:** an unexpected skip is introduced deliberately and the gate must reject it. Overlap with DEF-07's suite-shrink item is unresolved (§E3). | OPEN | NOT STARTED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-16 | **Deadline/token plumbing (issue #105 "related gaps")** — the graph watchdog only sets the workflow token, it does not cancel node tasks; no production caller is reported to thread a cancellation token to the router or `AdapterRuntime`. | P: DEC-11; S: DEF-02 | Behaviour follows the DEC-11 scenario matrix. Deadline enforcement is tested **independently** of externally requested cancellation: a node hung in a provider stream is stopped as DEC-11 requires, not only at the router's own deadline, and the relevant token or deadline reaches the router and adapter paths. | OPEN | NOT STARTED | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |

Candidate PRs are not verification: a PR that is open is `IN PROGRESS`, not `COMPLETE`, and a merged PR is not `PASSED`. DEF-14's "Verification N/A" reflects that no fix exists to verify.


## B2. Documentation rows (class DOC)

Closure test for a DOC row: the documentation change is merged, checked against the live state, and independently reviewed. Updating a register does not fix the underlying defect.

| ID | Drift | Evidence / status | Doc change | Verif. | Derived |
|---|---|---|---|---|---|
| DOC-01a | **DEBT-042** was fixed in code by PR #116 (`_fts_escape()` quotes every token as a literal; uppercase `AND`/`OR`/`NOT`/`NEAR` are now literal terms — an intentional behaviour change to record) while the registers said OPEN / "not fixed". | PR #119 (merge `cc446f8`, 5 files) syncs "DEBT-042 / DEBT-043 state … both stay OPEN". The DEBT-042 row was **not** re-read at `cc446f8`. Local test evidence: 102 tests passed at `fbe1ebd`. | COMPLETE (PR #119, reported) | NOT RUN | `FIXED, UNVERIFIED` |
| DOC-01b | **DEBT-043**: implemented and merged (PR #117) while the registers lagged; PR #120 (open) corrects the ADR-KERNEL-07 §10.5 implementation record; PR #121 (open) registers the related DEBT-046. | `KNOWN_ISSUES.md` DEBT-043 row on `cc446f8`: "fix merged, still OPEN"; PR #120 diff read. | IN PROGRESS | NOT RUN | `OPEN` |
| DOC-02 | DEBT-012 row says `models.toml`/`sources.toml` are "line-ending noise only" and understates `settings.toml`; the SQLite writer is unrecorded. | EV-02, EV-03, EV-12. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-03 | Dependabot recorded as #1–#4; seven are open; #5–#7 are re-detections of #1–#3 on `pyproject.toml` and have no entry. | EV-07; EVG-05. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-04 | `CURRENT_STATE.md` headline sync is Nov 19; the "20 open PRs" figure is the Nov 2 snapshot; the live open-PR count is 14 at this revision (C3). | GitHub API at revision time. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-05 | Line citations drifted: DEBT-030 cites `planner.py:298` (now `:321`); DEBT-043 cites `intent.py:1090` for the `raw_request` assignment (that line is now `_validate_structured_form`). | Live code at `cc446f8`. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-06 | Baseline report errata (E-1 to E-9) and Revision 1 errata (E-10 to E-15) recorded in §2; the baseline is left unchanged by design. | This document. | COMPLETE (this revision) | NOT RUN | `FIXED, UNVERIFIED` |

---

# Part C — Evidence register

## C1. Provenance per defect row

Four different references; none is assumed equal to another. `EV-nn` entries are in `EVIDENCE_MANIFEST.tsv` (SHA-256, command, environment, executor, limitations).

| ID | Finding baseline | Reproduction target | Candidate / merge / verification target | CI target | Evidence items | Evidence detail | Required independent evidence |
|---|---|---|---|---|---|---|---|
| DEF-01 | `fbe1ebd` | `fbe1ebd`, traced; `interface/api.py` not in the `fbe1ebd..cc446f8` diff | none known | n/a | — | `interface/api.py:231` (`handle()`), `:235` (`success=True`); **CONFIRMED** | Regression reproducing the audit scenario (red before, green after); `IR`; `CE`. |
| DEF-02 | `fbe1ebd` (static, `base.py:293`) | `cc446f8`, **executed** | none | n/a | EV-06 | `core/workers/base.py:293-300`. **Executed reproduction (repo's own probe) on `main` @ `cc446f8`:** the task running the workflow was cancelled at 0.5 s with `max_retries=1`; `execute()` returned a result at 2.53 s, `task.cancelled()` was `False`, the node ran **twice**, provider-stream closes at 0.5 s and 2.52 s (`FREEZE_REVIEW_EVIDENCE_NOV2026/issue105_probe_cc446f8.txt`). **CONFIRMED (executed)** | Regression reproducing the probe (red before, green after); `IR`; `CE`. |
| DEF-03 | `fbe1ebd` | `fbe1ebd`, traced | none | n/a | — | `core/runtime/execution_outcome.py:81`; `core/model_router.py:505`; **CONFIRMED** | `IR`; `CE`. FZ-02 is verified only for provider-failure and stalled/deadline classes (register). |
| DEF-04 | `fbe1ebd` | `fbe1ebd`, traced at three sites (not in the diff to `cc446f8`) | none known | n/a | — | E-4: three construction sites, none passes `trace_id`; **CONFIRMED (traced)** | Executed end-to-end demonstration; `IR`; `CE`. |
| DEF-05 | `fbe1ebd` | `fbe1ebd`, traced; **not executed** (the 20,000-ID measurement is REGISTER-ONLY) | none known | n/a | — | `interface/api.py:265`, `:276`; `ExecutionRegistry` methods: `attach_event_stream`, `create`, `get`, `_on_event`, `events`, `ids`; no removal call site found repo-wide (§7); **CONFIRMED (creation), STATIC (absence)** | Re-run of the register's 20,000-random-ID measurement (baseline there: `_graphs`/`_queues` 1 → 20,001 entries, RSS about +89.7 MB) showing the bound; `IR`; `CE`. |
| DEF-06 | `fbe1ebd` | `fbe1ebd`, static only | none | n/a | — | None found in `core/events/` (§7); register measured about 13.4 kB/request, **not re-measured**; **STATIC / UNVERIFIED (growth)** | Measurement of growth before/after; `IR`; `CE`. |
| DEF-07 | `fbe1ebd` | `fbe1ebd`, **executed** (`scripts/ci_test_gate.py` not in the diff to `cc446f8`) | PR #107 head `a0c12b58`, base `2491ae4`, draft diagnostic — not reviewed here | n/a (crafted input, not a CI log) | EV-08 | `scripts/ci_test_gate.py:110`; behaviour **CONFIRMED** (E-3) | `IR` against the original bypass reproductions; the register's F-5 (suite-shrink integrity) is last recorded as mandatory before the gate is called freeze-grade. |
| DEF-08 | `fbe1ebd` | `fbe1ebd`, **executed three times** | PR #91 head `68cc469a`, base `f13bfde` (stale) — not reviewed | CI behaviour not examined | EV-01, EV-02, EV-03 | `FREEZE_REVIEW_EVIDENCE_NOV2026/`: three identical runs; writers `tests/test_module_factory.py`, `tests/test_module_factory_security.py` (all three TOML files), `tests/test_model_router.py` (`models.toml`), plus one `settings.toml` write outside any test body (unattributed); **CONFIRMED** | Preserved before/after diffs (evidence dir); `IR`; `CE`. |
| DEF-09 | `fbe1ebd` | `fbe1ebd`, **executed** (`core/context.py` not in the diff to `cc446f8`) | none | n/a | EV-12 | `core/context.py:320` module-level `context_memory = ContextMemory()` opens the DB at `:34`; reached via `core/orchestrator.py:13`; `import interface.api` alone changes the file (hash `858b5af1…` → `a59c39a2…`, deterministic, equal to the post-suite hash); **CONFIRMED** | Before/after hashes; `IR`; `CE`. |
| DEF-10 | `fbe1ebd` | `fbe1ebd`, **executed** for authentication only (`interface/` not in the diff to `cc446f8`) | PR #112 head `990a0b76`, base `cc446f8`, draft (EventStream sink) — not reviewed; PR #118 head `145c4b9c`, draft (CSP) — not reviewed | n/a | EV-09 | Authentication **VERIFIED** for the probed scope (§5.3 of the baseline and EVG-02/03); one bearer token reaches every mutating route; durable-audit candidate PR #112 (draft) | `IR`; `CE`; adversarial authorization tests. |
| DEF-11 | `fbe1ebd` | `cc446f8`: old echo string absent (grep); behaviour **not executed** | PR #117 merged (head `9571aae`, merge `0ef31d7`); PR #120 head `36c12e94` open | n/a | — | `content_anchor.py:317`; call site `orchestrator.py:507-511`; dormant behind the flag; candidate PR #117 (open, behind `main`); **CONFIRMED (code present)** | `IR` of #117 after rebase; `CE`. Severity Low. |
| DEF-12 | `fbe1ebd` | `fbe1ebd`, static (grep scope in C4) | PR #114 head `d96e6445`, base `ef1351f` (older than `cc446f8`) — not reviewed | n/a | — | No `Lock`/`Semaphore`/claim/in-flight symbol anywhere in `core/workflow/` (§7); candidate PR #114 (open); **STATIC** | Concurrency reproduction; `IR` of #114; `CE`. |
| DEF-13 | `fbe1ebd` | `fbe1ebd`, static | PR #102 head `74e6f0d6`, base `16d663a` (stale) — not reviewed | n/a | — | `compiler.py:388` and `learning.py:668` also call `evaluate_action()`; **STATIC** | `IR`; `CE`. |
| DEF-14 | register only | none | none | n/a | — | **REGISTER-ONLY** | — |
| DEF-15 | `cc446f8` | `cc446f8`: skip gate read from source; author-run 14 passed | none | run `45687838085` on `cc446f8` (**REPORTED**) | EV-05, EV-10 | Reported CI run #523: 14 skipped; skip gate in `test_namespace_backend.py` (`pytestmark`); invocation `pytest tests/ -q --tb=short` (`.github/workflows/ci.yml`, step "Run test suite"); **CONFIRMED (source), REPORTED (CI result)** | `IR`; a CI run in which the 14 appear PASSED and a negative run showing the gate rejects an unexpected skip. |
| DEF-16 | `cc446f8` | `cc446f8`, **executed** | none | n/a | EV-06 | **Executed:** probe 1 on `cc446f8` — a 0.3 s graph budget did not stop a router-hung node; the workflow returned after 2.03 s, when the router's own 2.0 s deadline fired (`issue105_probe_cc446f8.txt`). The code citations in the issue (`watchdog.py:180,196`; `planner.py:321-345`, `capability_executor.py:116-121`, `orchestrator.py:923`) were **not re-traced** here (**REPORTED**). Whether the register's "FZ-02 verified for stalled/deadline classes" is affected by this is not judged here. I did not check whether the register tracks these gaps as separate rows. | `IR`; `CE`. |


## C2. Evidence gaps (class EVG)

For an `EVG` row, Implementation is `N/A`; the evidence state is `NOT RUN` / `INCONCLUSIVE` (partial) / `PASSED`.

| ID | Gap | Observed so far | Required to close | Evidence state | Targets |
|---|---|---|---|---|---|
| EVG-01 | Does CI exercise the namespace sandbox backend (14 tests, `tests/core/sandbox/test_namespace_backend.py`)? | **CI (reported to this review by the project side; not independently retrieved here):** run `45687838085` (#523) at `cc446f8`, test job `139465049762`, pytest exit 0, last line `2521 passed, 14 skipped, 1 xfailed, 3 warnings in 265.47s`; the artifact reportedly shows 14 consecutive `s` markers; the gate step repeats the summary. The module-wide skip condition was read from source at `cc446f8` and needs all of: `unshare --user --map-root-user --net --fork -- true` succeeds, `/sys/fs/cgroup/memory` exists, and is writable. The runner's failing predicate was **not captured** (`stat -fc %T /sys/fs/cgroup` appears in no log); cgroup v2 is an inference. `pytest tests/ -q --tb=short` names neither passed tests nor skip reasons. **Review sandbox (author-run, single environment):** at `cc446f8`, host captured (kernel 6.18.44, `/sys/fs/cgroup` tmpfs with a writable `memory` directory, `unshare` exit 0), system interpreter: **14 passed, 0 skipped** (`FREEZE_REVIEW_EVIDENCE_NOV2026/sandbox_namespace_tests_cc446f8.txt`); also 14 passed at `fbe1ebd`. | Acceptance: all 14 explicitly PASSED, 0 SKIPPED, no setup/collection errors, host configuration and exact SHA recorded, produced inside CI or by a party other than this register's author; plus the runner's `stat -fc %T /sys/fs/cgroup` and the three predicate checks to explain the CI skips. | INCONCLUSIVE | `fbe1ebd` (EV-04), `cc446f8` (EV-05), CI `cc446f8` run `45687838085` (EV-10, REPORTED) |
| EVG-02 | SSE route authentication. | In-process: `/events` and `/executions/{id}/events` return 401 with no token, a wrong token, and a token only in the query string. | Authorized-stream behaviour, a real socket, and the failure/disconnect behaviour. | INCONCLUSIVE | `fbe1ebd` (EV-09) |
| EVG-03 | Reverse-proxy / forwarded headers. | In-process: `X-Forwarded-For`, `X-Forwarded-Host/Proto`, `Forwarded`, `X-Original-URL/X-Rewrite-URL` did not change the 401 outcome; `Host: evil.example` with `X-Forwarded-Host: localhost` returned 400. | A real proxy configuration and socket-level test. | INCONCLUSIVE | `fbe1ebd` (EV-09) |
| EVG-04 | FZ-05b storage growth. | Register-only figure (about 13.4 kB/request). | Fresh measurement at the candidate SHA (DEF-06). | NOT RUN | — |
| EVG-05A | **Current deployment exposure (ChromaDB).** Counts: 4 unique advisories in 7 alert instances — CVE-2026-45830, -45831, -45833 on two manifests (#1–#3 `requirements.txt`, Sep 26; #5–#7 `pyproject.toml`, Oct 10, the date PR #73 added the pin there) plus #4 (sentence-transformers, `pyproject.toml` only). Both manifests declare the affected version; duplicate relationship does not erase that; no alert is dismissed. | No patched chromadb version exists (affected up to 1.5.9; `0.5.3` is inside every range), so the embedded-only boundary is a **risk disposition, not a fix**. CVE-2026-45833 is a post-authentication flaw in the ChromaDB **FastAPI server**: a user with `UPDATE_COLLECTION` submits a collection update naming a malicious model repository with `trust_remote_code: true` (external advisories read during this review, exact date not recorded: Red Hat, HiddenLayer, OSV). CVE-2026-45830/-45831 are also server-side. **Observed:** the only client constructed is the embedded `chromadb.PersistentClient` (`modules/base.py:68`); no `HttpClient`/`AsyncHttpClient`/chroma server start anywhere outside `tests/` (0 hits over `*.py`, `*.toml`, `*.yml`, `*.yaml`); no Dockerfile, compose, service or buildozer file tracked; the Android archive/p4a steps bundle chromadb as a library. CVE-2026-45829 (pre-authentication, `>=1.0.0`) is not alerted only because the pin is below 1.0. | An explicit statement that no supported deployment starts or exposes a Chroma server through another entry point, packaging option or external configuration; reopen if server mode, network clients or untrusted collection-update access is introduced; do not dismiss on the strength of a grep. | INCONCLUSIVE | GitHub state (EV-07); source at `cc446f8` |
| EVG-05B | **sentence-transformers execution boundary (#4, CVE-2026-68770).** Three loading routes: `core/learning/similarity.py:20` (`SentenceTransformer('all-MiniLM-L6-v2')`), `core/memory/backends/memory_vector.py:121`, and **indirectly** `modules/embedding_fn.py:27-33` (ChromaDB's `SentenceTransformerEmbeddingFunction`, from `modules/base.py:75-78`) with names from a fixed `_MODEL_MAP` (unknown module names use the default; a failed load falls back to a hash embedding). | All identifiers are fixed, but the advisory mechanism is a path check (`or os.path.exists(model_name_or_path)`): a directory with a matching relative name in the process working directory is treated as local, so the absence of `trust_remote_code` does **not** show safety. `org/name` identifiers such as `sentence-transformers/all-MiniLM-L6-v2` are relative-path-shaped. | Confirm the process working directory and every model directory cannot be written by untrusted parties; document all three routes; keep the conditional exposure boundary until then. | INCONCLUSIVE | Source at `cc446f8` |
| EVG-05C | **Compatibility and remediation.** External sources (read during this review) state 5.6.0 only adds a `FutureWarning`, the trust gate is to be enforced from 6.0, and v6.0.0 (released 18 Aug) is a major release with breaking changes including a move to transformers v5. I did not confirm the trust-gate wording in the 6.0.0 notes, nor later 6.x versions. | Both manifests pin `sentence-transformers>=3.0.0,<4.0`, which excludes every fixed or enforcing release; `chromadb==0.5.3` is recorded as provisional; moving chromadb to 1.x would put CVE-2026-45829 in scope. | The compatibility study the register says gates the pins, evaluating sentence-transformers 6.x as the real upgrade direction and re-checking chromadb advisories if the pin moves. | NOT RUN | — |
| EVG-05D | **Risk acceptance.** Existing owner decisions are ACC-04 (REGISTER-ONLY). Recommended (independent assessment, not an owner decision): treat #5–#7 as re-detections of #1–#3 under the same boundary, preserve every alert record, dismiss none yet. | Counts: 3 unique chromadb advisories (6 alert instances) + 1 sentence-transformers advisory = 7 alerts. An embedded-only boundary is not a fix. | An owner disposition per alert as an `ACCEPTED RISK` record with the §1.5 fields (scope, compensating controls, owner, dates, reopen events); any GitHub dismissal is the owner's action. | NOT RUN | — |
| EVG-06 | **Candidate and merged PR review.** Inventory in C3; no diff has been reviewed by this review except the files named in notes there. A merged PR is not verification. | See C3. | `IR` of each against an immutable head SHA; record head SHA, merge SHA if applicable, tested SHA and reviewer disposition. | NOT RUN | GitHub API at revision time |
| EVG-07 | CTX-AUTH-001b live status. | **REGISTER-ONLY**. | Trace the live path and state the finding. | NOT RUN | — |
| EVG-08 | Retry-after-cancel (DEF-02). | **OBTAINED** (author-run, single environment, faked provider stream): EV-06 at `cc446f8`. | Independent re-run at the candidate SHA for DEF-02's `IR`; real-provider termination is a separate claim. | PASSED (author-run; independent re-run pending) | `cc446f8` (EV-06) |


## C3. PR inventory (GitHub API, read at revision time: 2026-11-28T05:45Z)

14 open PRs counted. This is a snapshot, not an ownership register; every row is `IR`-outstanding.

| PR | State | Head | Base | Subject | Review state |
|---|---|---|---|---|---|
| #32 | open | `0c5817d2` | `77e2e82` | Dependabot: sentence-transformers requirement — register says do not merge | not reviewed |
| #33 | open | `c0da559b` | `77e2e82` | Dependabot: chromadb 0.5.3 → 1.5.9 — register says do not merge | not reviewed |
| #86 | open | `cdc16193` | `e226660` | B03 capacity and IPv6 guard primitives (inert) | not reviewed |
| #90 | open, draft | `9407db5a` | `f13bfde` | docs(g4): REV3 FTS evidence handoff | not reviewed |
| #91 | open | `68cc469a` | `f13bfde` | DEBT-012 candidate (stale) | not reviewed |
| #102 | open | `74e6f0d6` | `16d663a` | DEBT-014 candidate (stale) | not reviewed |
| #107 | open, draft | `a0c12b58` | `2491ae4` | R-1 diagnostic CI run, not for merge | not reviewed here |
| #112 | open, draft | `990a0b76` (reviewer observed `6ae30a9`) | `cc446f8` | DEBT-025 durable authentication audit; 9 files +1119/−17; `EventStreamSink` | audit module read; not reviewed |
| #113 | open | `e1845a6f` | `ef1351f` | Dependabot: softprops/action-gh-release 3.0.3 → 3.0.4 | not reviewed |
| #114 | open | `d96e6445` | `ef1351f` | DEBT-028 single-flight claim; 9 files | not reviewed |
| #115 | open | `98005cd1` | `cc446f8` | updater redaction test; 1 file | not reviewed |
| #118 | open, draft | `145c4b9c` | `cc446f8` | DEBT-025 follow-up: web `script-src 'self'`; 9 files +783/−975 | description read; not reviewed |
| #120 | open | `36c12e94` | `cc446f8` | docs+test: pin DEBT-043 outcomes; corrects ADR-KERNEL-07 §10.5; 3 files | ADR diff read; not reviewed |
| #121 | open | `eb0e64ef` | `cc446f8` | docs: registers **DEBT-046** (planner → orchestrator → compiler handoff invariants); 1 file +2 | description read; **new debt not assessed in this matrix** |
| #117 | merged | `9571aae6` → merge `0ef31d7` | `fbe1ebd` | DEBT-043 implementation | independent review outstanding |
| #119 | merged | `475e6165` → merge `cc446f8` | — | docs sync of DEBT-042/043 | not re-read |


## C4. Search scope behind the "absence" findings

An absence claim is weaker than a presence claim. Scope used, and what would strengthen each:

| Claim | Scope searched | Would be stronger with |
|---|---|---|
| No eviction/removal of `ExecutionRegistry` entries (DEF-05) | Class method list read in full (`core/runtime/execution_graph.py`); repo-wide Python grep (`core`, `interface`, `scripts`) for `_graphs` / `execution_registry` lines containing `pop(`, `del `, `.clear(`, `remove`, `evict`, `expire`, `ttl` returned **no matches** | An AST-based reference analysis, plus the executed bound measurement |
| No `EventStore` retention (DEF-06) | Grep of `core/events/` and `interface/` for `retention`, `prune`, `compact`, `VACUUM`, `DELETE FROM`, `expire`, `ttl` returned no relevant matches (only unrelated throttling in `interface/auth.py`) | A measured growth run; review of operational scripts outside these paths |
| No instance lock (DEF-12) | Grep of all of `core/workflow/` for `Lock`, `Semaphore`, `_claim`, `in_flight`, `inflight`, `instance_lock` returned **no matches** | A concurrency test that attempts the double `execute()`/`resume()` |
| No identity on `CapabilityResult` (DEF-04) | Class body read (about 14 lines after the declaration) | Full-field read and an executed end-to-end trace |

---

# Part D — Freeze disposition register

**No row is `MUST FIX` or `ACCEPTED RISK`**: those are owner dispositions and none is recorded. Every open item is `OPEN RISK` (blocks pending decision) except DEF-14, which is `DEFERRED` — and a deferral is not an accepted risk. Severity is deliberately left unassigned: no consistent severity exists in the baseline and assigning one is part of DEC-04. Exposure notes below are the known facts only.

| ID | Freeze disposition | Known exposure / impact | Needed to change the disposition |
|---|---|---|---|
| DEF-01 | `OPEN RISK` | `/query` reports success on workflow failure (result integrity) | Structured result contract implemented and verified |
| DEF-02 | `OPEN RISK` | Cancelled work can be retried (duplicate side effects, cost); reproduced with a faked provider | DEC-10 accepted; real-provider termination evidence |
| DEF-03 | `OPEN RISK` | Two outcome classes pinned as success without owner approval | DEC-02 |
| DEF-04 | `OPEN RISK` | Identity discontinuity weakens replay and audit joins | DEC-08 |
| DEF-05 | `OPEN RISK` | An **authenticated** client can grow server memory (register measurement: +~89.7 MB per 20,000 IDs, REGISTER-ONLY) | Bound and capacity behaviour verified |
| DEF-06 | `OPEN RISK` | Unbounded EventStream growth (register: ~13.4 kB/request, REGISTER-ONLY) | DEC-01 |
| DEF-07 | `OPEN RISK` | CI gate misidentifies `" - "` IDs; a hand-truncated allowlist entry yields a false green (reproduced); none present on `main` | DEC-03 and the programme's authorization gate |
| DEF-08 | `OPEN RISK` | Verification runs rewrite tracked config, including `bootstrap_model` llama3 → mistral | Mutation-detecting harness |
| DEF-09 | `OPEN RISK` | Importing the app opens a tracked SQLite database; its bytes change by process exit | Import-side-effect invariant verified |
| DEF-10 | `OPEN RISK` | One shared bearer credential (STATIC) reaches every mutating route; durable audit not on `main` | DEC-05, DEC-12, DEC-01 |
| DEF-11 | `OPEN RISK` | Dormant behind a flag; register severity Low | Independent review; DEBT-046 triage |
| DEF-12 | `OPEN RISK` | Concurrent execute/resume on one instance possible (STATIC) | DEC-12; concurrency test |
| DEF-13 | `OPEN RISK` | Drift gate covers two of four `evaluate_action()` call-site files (STATIC) | Call-site inventory |
| DEF-14 | `DEFERRED` | Parser-acceptance hardening deferred (REGISTER-ONLY) | DEC-07 |
| DEF-15 | `OPEN RISK` | CI may not exercise the sandbox backend at all (14 skipped, REPORTED) | DEC-09; EVG-01 |
| DEF-16 | `OPEN RISK` | Graph budget not enforced until the router's own deadline (reproduced) | DEC-11 |
| EVG-05A | `OPEN RISK` | Server-side ChromaDB flaws; embedded-only boundary recorded (REGISTER-ONLY); no fix exists | `ACCEPTED RISK` record, or owner-directed alternative |
| EVG-05B | `OPEN RISK` | Local-path trust bypass if an untrusted party can write the working directory | Directory-permission confirmation; upgrade study |


**Accepted-risk record (template):** affected feature or deployment boundary · risk description · impact and likelihood · compensating controls · accountable owner · acceptance date · expiry or reassessment date · reopen events. A record missing any field is not an acceptance.

**Verdict model:** to be settled by DEC-04 (see A2). Until then no verdict is eligible, and a verdict obtained for one `main` SHA is not portable to a later one.

---

## E1. Logical constraints (not an authorization to proceed)

- **Policy dependencies (`P`)** are in the Relationships column of B1; the decisions they point to are in A2. Notably DEC-01 governs both DEF-06 and DEF-10's audit store (PR #112 appends to the EventStream), and, in part, DEF-05.
- **Coordination order (`C`):** the project's own freeze register sequences FZ-01 → FZ-06 → FZ-05a. This review established **no technical reason** that DEF-05 needs DEF-01 or DEF-04 first; it is shown as coordination order only.
- **Provisional evidence rule:** a closure claim that relies on CI or the full suite is **provisional** until (a) DEF-07's gate behaviour for the relied-on outcome class is verified, (b) DEF-15's must-run inventory is enforced for the relied-on tests, and (c) the tests relied on are isolated per DEF-08/DEF-09. A green workflow may support a finding; it cannot alone establish closure, so the verification system does not certify itself through an unverified gate.
- DEC-04 gates the freeze verdict, not the defect work.
- No row closes on another row's closure, a passing regression test alone, or a register edit.
- The independent assessment proposed an 11-step order that places verification-integrity work (DEF-07, DEF-08/09) at positions 6–7; this register records that as an open difference for the owner rather than choosing.

## E2. Reproduction notes

Scripts stored with the evidence: `scripts/r1_gate_probe.py`, `scripts/api_auth_probe.py`, `scripts/debt012b_import_attribution.py` (SHA-256 in the manifest). Not stored: the write-spy pytest plugin used for EV-03 (so EV-03 is not re-runnable as is), the upstream #105 probe script (referenced by branch and path), and the original full-suite logs (only their summary lines).

## E3. Open questions

1. Does DEC-06 resolve as one workstream or two now that both writers are attributed?
2. Which code writes `config/settings.toml` outside any test body (`<between tests>`, EV-03)?
3. Does an accepted decision exist for FZ-06 identity (DEC-08), somewhere not on `main`?
4. What evidence form satisfies EVG-01 (DEC-09): CI integration, a dedicated host, or owner-accepted author-run evidence?
5. Does DEF-07's suite-shrink integrity item already cover unexpected skips (DEF-15), or are they independent controls? Register-only; not established here.
6. How does DEBT-046 (PR #121) relate to DEF-11 and to DEF-01's failure classification (compile-time exceptions reaching the outer handler)?
7. Should this register be split into four files (decision, remediation, evidence, freeze disposition)?

## E4. Post-baseline movement and comparison

`origin/main` is `cc446f87` at this revision (the merge of PR #119). Since the `fbe1ebd` finding baseline PR #117 and PR #119 merged. By diff scope the `fbe1ebd..cc446f8` change touches none of the files cited by DEF-01 to DEF-10, DEF-12 or DEF-13 (`interface/`, `core/workers`, `core/capabilities`, `core/runtime`, `core/events`, `core/workflow`, `core/context.py`, `scripts/ci_test_gate.py`, `scripts/check_drift.py`, `config/`); `core/orchestrator.py` changed but line 13 (`from .context import ContextMemory`) is unchanged. Statuses carry over **UNVERIFIED at `cc446f8` beyond that diff scope**. Newer-than-`cc446f8` activity: PR #112's head moved, and #118, #120, #121 appeared (C3).

## E5. Transfer note

- Branch: `docs/freeze-blocker-debt-review-nov2026`. Tip **before** this revision's commit: `dea0ea78d6` (Revision 1 final). A document cannot contain its own commit hash; the Revision 2 commit is the next commit on the branch (`git log -- "docs/Bugs Hunt & fix reports/FREEZE_REMEDIATION_REGISTER_NOV2026.md"`).
- Comparison against `origin/main` @ `cc446f87` at 2026-11-28T05:45Z: behind 5, ahead 7 commits before the Revision 2 commit. The branch is deliberately not synchronized with `main` (no history rewrite, no merge) pending an explicitly authorized reconciliation.
- Changes by this branch are documentation and evidence files only; no code, test, project-register, configuration or policy file is changed. Nothing is merged to `main`.
