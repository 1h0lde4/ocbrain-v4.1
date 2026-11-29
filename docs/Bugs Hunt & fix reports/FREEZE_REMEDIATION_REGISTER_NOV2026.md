# Kernel v1.0 — Freeze Remediation Register, Revision 3 (with Addendum A)

**Status:** PROPOSED control artifact, Revision 3 (2026-11-28T21:02Z, review-sandbox clock). Documentation only. **It authorizes nothing:** no implementation, merge, PR closure, tag, branch-protection change, policy acceptance, risk acceptance or freeze verdict. Every acceptance criterion in Part B is **PROPOSED** and binds no one until the project owner ratifies it.

**Predecessors preserved verbatim** (with a one-line supersession banner): `FREEZE_REMEDIATION_REGISTER_NOV2026_REV1.md` (commit `dea0ea7`) and `FREEZE_REMEDIATION_REGISTER_NOV2026_REV2.md` (commit `46ee2f4`). Git history preserves every intermediate state.

Companions: `FREEZE_BLOCKER_AND_PRE_FREEZE_DEBT_REVIEW_NOV2026.md` (read-only diagnostic baseline, unchanged by design) and `FREEZE_REVIEW_EVIDENCE_NOV2026/` (evidence, reproduction scripts, `EVIDENCE_MANIFEST.tsv` with SHA-256, executor and limitations, and `branch_candidates_2026-11-28.tsv`).

Four linked parts joined by immutable IDs: **Part A** authority records and decisions, **Part B** remediation, **Part C** evidence, **Part D** freeze-disposition index; then §E (constraints, notes, questions, transfer). The file stays whole by design: splitting it now would add synchronization risk without fixing the control-model issues this revision addresses.

**Reading note — what Revision 3 changed most:** (1) criteria ratification is its own field; (2) observed result, evidence qualification and verification disposition are three separate things; (3) a branch-level survey found **unreviewed implementation branches and ADR drafts** that Revision 2 had recorded as "none known" — these are now linked per row (Part C1b, `EV-24`); (4) key findings were **re-reproduced against `main` @ `cc446f8`** instead of being carried over by diff scope.

## 0. Revision log — third review and author-found corrections → Revision 3

| # | Finding | Disposition |
|---|---|---|
| 1 | Criteria ratification is an unrecorded closure condition; `Decision = ACCEPTED` conflates several facts | ADOPTED — new **Criteria** field (§1.3); `Decision` narrowed to the governing owner decision; implementation authorization is a separate owner act this register records none of. |
| 2 | Observed test outcome mixed with qualified verification (`EVG-08` "PASSED") | ADOPTED — §1.6 separates **observed result**, **evidence qualification** and **verification disposition**; C1a and C2 carry all three; EVG-08 corrected (E-18). |
| 3 | Authority records of different kinds look alike | ADOPTED — A1 typed `OD` / `IC` / `RD` with date, source reference and source-verification status; `ACC-05` split into a negative owner decision and an implementation constraint (`ACC-06`) (E-17). |
| 4 | `DEC-05` may cite a stale ADR number | CHECKED — on `main`, `ADR-KERNEL-09` is Control-Plane Authorization (PROPOSED), so DEC-05's reference is correct; **but** the reviewer's renumbering is real on branches (cancellation ADR 09 → 10) and **three different drafts carry number 10**. A4 now identifies ADRs by path, branch and SHA (E-20). |
| 5 | Part D cannot support a complete freeze assessment | ADOPTED — Part D is now an index in which every DEF, EVG and DEC appears once with its freeze consequence; scope exclusions stated. |
| 6 | Baseline-to-main comparison narrower than the conclusion drawn | ADOPTED and acted on — four revalidation stages (§1.7); stage-3 reproductions re-run at `cc446f8` for DEF-01, 02, 05, 07, 08, 09, 10(authN), 16 (`EV-16` to `EV-22`); the Rev 2 "unchanged by diff scope" wording is corrected (E-19). |
| 7 | CI provisional-evidence rule lacks a qualification epoch | ADOPTED — §1.6: qualification applies only to its recorded target and environment, only after the controls are independently verified, needs a **new** qualifying run, and has invalidation conditions. |
| 8 | No accountability roles | ADOPTED — §B3 defines five roles and independence constraints; every assignment is `UNASSIGNED`. |
| 9 | DEF-02 / DEF-16 mix observations and pending policy | ADOPTED — their criteria are split into contract-independent **observed**, contract-dependent **required (pending DEC-10 / DEC-11)** and **verification**; DEF-03 likewise. |
| 10 | DEF-07's external programme is not pinned | PARTLY ADOPTED — located what exists (Batch 0/1/1A reports, `handoff.md`, candidate branches); the **authorization-request documents were not found on any remote branch by file-name search** and are recorded as unlocated; closure must prevent the actual false-green mechanism, not rely on current allowlist cleanliness. |
| A | (author-found) Unreviewed candidates and proposals missed in Revision 2 | ADDED — `fix/freeze-stream-retention-identity` (no PR, 47 files), three ADR drafts, B03 CI-hardening branches, R-1 branches; Implementation fields corrected from `NOT STARTED` to `IN PROGRESS` where a candidate exists (E-16). **None of these was reviewed for correctness.** |
| B | (author-found) Hosted-runner evidence for EVG-01 exists in the repo | ADDED — `EV-23`: a stored hosted-runner `-rs` artifact (other branch, 2026-11-14) showing all 14 namespace tests SKIPPED, hash-verified against the branch's own checksum files (E-21). |
| C | (Addendum A, 2026-11-29T10:24Z) The proposed cancellation ADR was read in part; the unreviewed freeze branch was characterised with the repo's own probes and its own suite | ADDED — E-22, ACC-08, DEC-10/DEC-11 text, §C1d, `EV-27` to `EV-30`. Candidate observations are author-run and provisional; **not** verification. |

**Reconciliation with the amendment lineage (`f4cf1e4` and the reconciliation drafts v1–v3), applied on top of Addendum A, which is preserved unchanged (E-22, ACC-08, DEC-10/11 text, C1d, EV-27 to EV-30, open questions 10 and 11).** Incorporated: DEF-08 path-and-content snapshot; DEF-13 corrected framing with a one-call, machine-enforced exception requirement (E-23, open question 12, and the DRIFT-10 description to be corrected with the code); independent re-run provenance (§1.6, EVG-08); precedence rules (§1.9); closure preconditions in a narrow form for `DEF` and `EVG` rows (§1.3), applied to EVG-01 only so far (the other EVG rows are not yet audited to the new rule, because the register records no typed link for them and none is invented here); the merge-base staleness analysis with #112 refreshed (C3). Not incorporated: its `EXECUTED` state (superseded by the three concepts in §1.6), and its E-16/E-17/open question 8 identifiers (they collide with IDs already used here; reassigned as E-22 and open question 10). Its C4 count of eight call sites was wrong (a docstring example was counted) and is corrected in C4.

Qualifications recorded rather than adopted silently: (a) "do not begin another broad remediation programme" is consistent with this register authorizing none; (b) this review did not retrieve CI artifacts itself — `EV-10` is reported and `EV-23` came from a stored bundle; (c) the third review was written without access to the branches surveyed here, so some of its recommendations (for example treating `DEC-10` as proposal-free) are refined, not contradicted.

## 1. Conventions

**1.1 SHAs and targets.** `fbe1ebdef553b52abf270a819d976d2e078feeef` is the **finding baseline** for rows first identified in the baseline report; `cc446f87e72d5f8277da3c293a88ee79a7e872bd` is `main` at this revision. Neither is automatically the evidence target. Part C1a gives, per row, the stage-2 impact, the stage-3 reproduction target, the candidate/proposal targets and the CI target.

**1.2 IDs.** `ACC` authority record (any type; see A1) · `DEC` outstanding decision · `DEF` implementation defect · `DOC` documentation row · `EVG` evidence gap · `EV` evidence item · `E` erratum. IDs are immutable: never reused or renumbered; a superseded row stays, marked `SUPERSEDED BY <id>`. IDs here are local and do not reuse the project register's `B1…B9` batch labels.

**1.3 Closure model.** Each defect row carries five independent fields. None implies another (`PROJECT_INSTRUCTIONS.md` §0.3, §16.5, §24.2).

| Field | Meaning and values |
|---|---|
| Decision | Status of the **governing owner decision** for the row (Part A): `ACCEPTED` · `PROPOSED` · `OPEN` · `DEFERRED` · `REJECTED` · `N/A`. It does **not** mean the row's criteria are ratified and does **not** authorize implementation. |
| Criteria | Ratification of **this row's acceptance criteria** by the owner: `PROPOSED` · `RATIFIED` (with ratifying authority and source recorded in the row) · `N/A`. Every Part B criterion is currently `PROPOSED`. |
| Implementation | `NOT STARTED` · `IN PROGRESS` (a candidate exists, unmerged; relevance not necessarily reviewed) · `COMPLETE` (merged) · `BLOCKED` · `N/A` |
| Verification | `NOT RUN` · `FAILED` · `PASSED` · `INCONCLUSIVE` · `N/A` — `PASSED` requires **qualified** evidence (§1.6) and independent review (`IR`); it is never the label for an author-run observation |
| Reconciliation | `PENDING` · `COMPLETE` · `N/A` — whether the project registers (`KNOWN_ISSUES.md`, `CURRENT_STATE.md`) match the latest implementation and evidence |

*Implementation authorization* is a separate owner act. Starting implementation needs `Decision` `ACCEPTED` or `N/A`, `Criteria` `RATIFIED`, and an explicit owner authorization recorded outside this register; **this register records none**.

Displayed disposition is **derived**, never typed in:

| Condition | Derived disposition |
|---|---|
| Decision ACCEPTED or N/A, Criteria RATIFIED, Implementation COMPLETE or N/A, Verification PASSED, Reconciliation COMPLETE | `CLOSED` |
| As above but Reconciliation not COMPLETE | `VERIFIED, NOT CLOSED` |
| Implementation COMPLETE, Verification NOT RUN or INCONCLUSIVE | `FIXED, UNVERIFIED` |
| Implementation COMPLETE, Verification PASSED, Decision OPEN or PROPOSED, or Criteria not RATIFIED | `NOT ELIGIBLE FOR CLOSURE` |
| Decision OPEN or PROPOSED, or Implementation BLOCKED, with work not yet complete | `BLOCKED` |
| Decision DEFERRED | `DEFERRED` — never closed; Part D needs an explicit owner choice |
| Anything else | `OPEN` |

For an `EVG` row, Implementation is `N/A`; the Verification field is the evidence disposition. A `DOC` row closes only when the documentation change is merged, checked against the live state and independently reviewed.

**Closure preconditions (`DEF` and `EVG` rows; `DOC` rows follow their own rule above).** In addition to the table above, a `DEF` or `EVG` row cannot be `CLOSED` unless its acceptance criteria (Part B) or Required-to-close conditions (Part C2) are explicit, its blocking dependencies (`H`, `P`, `V`; §1.4) are satisfied, and every owner decision it needs is recorded in Part A. For an `EVG` row the Required-to-close cell also names its blocking decision (if any) and its related `DEF`/`EVG` rows.

**1.4 Relationship types** (never mixed): `H` hard dependency · `P` policy dependency (needs an owner decision) · `V` verification dependency · `C` coordination order (recommended; work may proceed independently) · `S` shared scope.

**1.5 Freeze disposition** (Part D): `MUST FIX` · `OPEN RISK` (not yet dispositioned) · `DEFERRED` (postponed, no risk accepted) · `ACCEPTED RISK` · `NOT APPLICABLE` · `VERIFIED CLOSED`. **Rule:** an `OPEN RISK` item **blocks any freeze verdict** until the owner dispositions it as `MUST FIX` (blocks until verified closed), `ACCEPTED RISK` (permitted only under ratified freeze criteria, DEC-04), `DEFERRED` (does not by itself permit a freeze) or `NOT APPLICABLE` (needs evidence). `DEFERRED` never becomes `ACCEPTED RISK` implicitly. An accepted risk needs: affected feature or deployment boundary; risk description; impact and likelihood; compensating controls; accountable owner; acceptance date; expiry or reassessment date; reopen events.

**1.6 Evidence model — three separate concepts.**

| Concept | Values | Example |
|---|---|---|
| Observed result | `REPRODUCED` · `NOT REPRODUCED` · `OBSERVED` (e.g. skipped, passed as run) · `NOT RUN` | Author-run test passed; hosted run skipped 14 tests |
| Evidence qualification | `NONE` · `PROVISIONAL` · `QUALIFIED` | Author-run, single environment → `PROVISIONAL` |
| Verification disposition | `NOT RUN` · `FAILED` · `INCONCLUSIVE` · `PASSED` | `INCONCLUSIVE` pending independent review |

An author-run pass can raise the observed result and never, by itself, the verification disposition. **`IR`** = independent review of a pinned candidate SHA by a reviewer or session that did not author it and was not the finding's author, against the baseline reproduction. Where an independent re-run is required, the reviewer records the exact revision, environment, commands and inputs used; reading the author's output is not a re-run, and an author-run result stays `PROVISIONAL` and cannot raise the verification disposition. **`CE`** = CI success plus test-collection evidence plus per-test results (log or artifact showing the named tests were collected and passed, not skipped or deselected). **Qualified CI evidence** meets the accepted requirements for execution, collection, exclusions and gate behaviour; **provisional** CI evidence may support a finding but cannot alone establish closure.

*Qualification epoch.* Evidence qualifies **only for its recorded target commit and environment**, and **only after** the controls it relies on (DEF-07, DEF-08, DEF-09, DEF-15, for the outcome class relied upon) have been independently verified. A green run from before that point is **not** retroactively qualified; a **new** qualifying run against the exact target commit and supported environment is required. A qualified result becomes **stale** — requiring reassessment — if the tested code, dependency closure, test selection, configuration, test fixtures, or the CI workflow changes materially.

**1.7 Revalidation stages** (per finding; a later stage is not implied by an earlier one): (1) **original observation** at the finding baseline; (2) **static impact assessment** across the baseline-to-target diff; (3) **reproduction against the current target**; (4) **independent verification** of the exact candidate commit. "No cited file changed" is stage 2. A file can be byte-identical while its behaviour changes (a changed helper, caller, default, dependency, fixture, workflow or test selection), so stage 2 never stands in for stage 3.

**1.8 Evidence tags.** `CONFIRMED` (reproduced or traced in live code) · `STATIC` · `REGISTER-ONLY` · `REPORTED` (supplied by the project side, not retrieved here) · `UNVERIFIED`.

**1.9 Owners and authority.** See §B3. The default closure authority is the project owner on evidence from `IR`. Decisions close only by the owner's written decision.

**Precedence (PROPOSED).** Evidence authority and owner authority are kept apart:

| Situation | Governing rule |
|---|---|
| Baseline report versus an erratum (§2) | The erratum governs how the historical finding is read |
| Older evidence versus newer independently verified evidence | The newer evidence governs only the factual claim and scope it actually verifies |
| Evidence versus an owner decision (`OD` record, A1) | Evidence cannot change an owner decision, accept a criterion, close a defect, authorize implementation or merging, or declare freeze readiness |
| An owner decision versus a proposed register revision or a review | The explicit written owner decision controls; revisions and reviews stay PROPOSED or advisory until ratified |
| Conflicting artifacts with no established resolution | Record an open question (§E3); do not choose the more convenient source |

## 2. Errata against the baseline report and earlier revisions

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
| E-16 | (Rev 2) candidates recorded as "none known"; Implementation `NOT STARTED` for DEF-01/02/04/05/06; DEC-01/08/10 described without proposals | **Wrong; corrected.** Branch-level survey (`EV-24`): `origin/fix/freeze-stream-retention-identity` @ `e872e09` (no PR; 8 commits; 47 files; touches `interface/api.py`, `core/orchestrator.py`, `core/runtime/execution_graph.py`, `core/events/event_stream.py`, `core/workers/base.py`, `scripts/ci_test_gate.py`, capability files, tests for identity, retention and cancellation, plus unrelated web-egress hardening and dependency constraints; final commit co-authored by Copilot); `ADR_KERNEL_10_CANCELLATION_CONTRACT.md` (PROPOSED); `ADR_KERNEL_10_EVENT_RETENTION.md` ("Implemented in this remediation; not yet promoted to `main`"); `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` (PROPOSED). Implementation fields moved to `IN PROGRESS` where a candidate touches the row's files. **None of these was reviewed for correctness, and an `IN PROGRESS` candidate is not evidence that a row is addressed.** |
| E-17 | (Rev 2) `ACC-05`: "implementation constraint, not an owner-approved contract" listed among accepted decisions; `ACC-03` listed as accepted though its source is outside the repo | Authority records are now typed (A1): `OD` owner decision, `IC` implementation constraint, `RD` reported or recorded directive/disposition. `ACC-05` is the owner's **negative** decision; the pinned `success=True` behaviour is a separate `IC` (`ACC-06`). `ACC-03` is `RD` with an unverified external source. Prefix `ACC` now means "authority record of any type". |
| E-18 | (Rev 2) `EVG-08` evidence state "PASSED (author-run; independent re-run pending)" | Mixed an execution result with a verification state. Now: observed `REPRODUCED`, qualification `PROVISIONAL`, verification `INCONCLUSIVE` pending independent review. |
| E-19 | (Rev 2 §E4 and C1) "unchanged by diff scope" used as support that findings stand at `cc446f8` | That is a stage-2 inference only (§1.7). Stage-3 reproductions were re-run at `cc446f8` for DEF-01, 02, 05, 07, 08, 09, 10 (authentication only) and 16 (`EV-16` to `EV-22`); rows without one remain **NOT REVALIDATED at `cc446f8`**. |
| E-20 | (Rev 2) `DEC-05` cites "ADR-KERNEL-09" without identifying the artifact | On `main` `ADR-KERNEL-09` is `ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` (PROPOSED; PR #110 merge `abd6c4b`), so DEC-05's reference is right. On branch `study/cancellation-contract-final-gap-oct2026-r2` the number 09 had been used for a cancellation ADR and was later renumbered 10 (branch `…-r3`), and **three different drafts carry number 10** across branches. ADRs are now identified by path, branch and SHA (A4); a number alone is not a reference. |
| E-21 | (Rev 2, EVG-01) "the runner's failing predicate was not captured"; hosted evidence limited to the reported run | A stored hosted-runner `-rs` artifact exists on `origin/tmp/b03-ci-remediation-handoff-20261112` (`EV-23`): run `43644902316`, branch `integration/b03-ci-remediation-20261106`, head `a1aaffc3` (not `main`), 2026-11-14 — all 14 `test_namespace_backend.py` tests **SKIPPED** with reason "requires unshare + a writable cgroup v1 memory controller" (19 skipped in total). Zip SHA-256 matches both checksum files on that branch. The reason string merges the unshare and cgroup-v1 conditions, so the failing predicate is still not isolated. |
| E-22 | (Revision 3) DEC-10 / DEC-11: ADR header only read; "whether the same ADR covers deadlines was not read" | ADR §2, §6, §7, §9 read in Addendum A (still not reviewed): it **proposes** that native cancellation propagates and is never retried (Option A), defers token cancellation, leaves disconnect/shutdown (D-06) undecided and lists B2d token propagation and provider-side cancellation as **out of scope** — so DEC-11 (deadlines) is genuinely uncovered. It remains PROPOSED. |
| E-23 | (Rev 2 Part D, carried into Rev 3) DEF-13: "Drift gate covers two of four `evaluate_action()` call-site files" | Inaccurate paraphrase. DRIFT-10 forbids direct calls in `intent.py` and `planner.py` and checks those two files; at `cc446f8` they contain none (CONFIRMED by DRIFT-10's own AST rule). The cognitive-layer call sites are `compiler.py:388` and `learning.py:668`, neither checked. The baseline and the `KNOWN_ISSUES.md` DEBT-014 row word it correctly; the project register rates it Low. |

---

# Part A — Authority records and decisions

## A1. Authority records relied upon

Type: **OD** owner decision (an authorized decision was made) · **IC** implementation constraint (implementers must respect it; not a policy decision) · **RD** reported or recorded directive or disposition (its authoritative source is not established here). An authority record can be superseded; "version" is what was read, not a guarantee of currency.

| ID | Type | Statement (as recorded) | Date | Source reference and version | Source verification | Effective scope | Reopen conditions |
|---|---|---|---|---|---|---|---|
| ACC-01 | OD | **FZ-D1, option (a):** preserve the public `handle() -> str` compatibility contract; provide a structured internal result consumed by the API; do not change `handle()`'s return type; do not use a typed exception as the primary result channel. Does not by itself close FZ-01. | 2026-10-16 | `KNOWN_ISSUES.md`, "Kernel v1.0 Freeze Remediation (Oct 2026)" → owner decision record; PR #83 merge `f9e49dd`; read at `cc446f8` | TRANSCRIBED in the register; original owner message not in the repo (UNVERIFIED) | FZ-01 only | As written in the artifact; not extracted |
| ACC-02 | OD | **FZ-D2, option (i):** accepted for the stalled/deadline classes only; FZ-02 is recorded as implemented and verified only for provider-failure and stalled/deadline classes. | 2026-10-16 | Same record | TRANSCRIBED (same limit) | FZ-02 stalled/deadline classes | As written; not extracted |
| ACC-03 | RD | **C-plus containment** for DEBT-043 (owner directive): at most three genuine plan steps, corrected formatting, an honest representation of intent, an artifact-appropriate question; safe failure when no genuine pairing exists. | 2026-10-19 (per the ADR) | `docs/architecture/decisions/ADR_KERNEL_07_CREATIVE_CONTENT_ANCHOR_DETECTOR.md` §10.5; PR #88 merge `ef1351f` (disposition); PR #117 merge `0ef31d7` (implementation record); **PR #120 (open, head `36c12e94`) rewrites that implementation record** | The ADR states the directive "is not part of this repository" — external source **UNVERIFIED** | DEBT-043 clarification response path | Not extracted |
| ACC-04 | OD | **Dependency boundary decisions:** embedded-only boundary for Dependabot #1–#3; for #4 a boundary decision now with an upgrade direction later; `chromadb==0.5.3` pin provisional pending a compatibility study. | Oct 2026 (Oct 10 sync) | `KNOWN_ISSUES.md` DEBT-032 row and Oct 10 sync text; issues #65, #70 | REGISTER-ONLY | Alerts #1–#4 only; **#5–#7 post-date it and are not covered by name** | Explicit reopen trigger in the DEBT-032 addendum; not restated |
| ACC-05 | OD (negative) | **Pinned outcomes not accepted:** `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` as `success=True` are **not** an approved contract. | 2026-10-16 | Same FZ owner decision record | TRANSCRIBED (same limit) | FZ-02 residual outcomes | As written |
| ACC-06 | IC | **Current pinned behaviour:** the two outcome classes above are `success=True` in code and tests (`core/runtime/execution_outcome.py:81`). Implementers must not change it by accident, and must not treat it as the approved contract, until DEC-02. | n/a | Code at `cc446f8`; read, not executed | CONFIRMED (code) | FZ-02 residual outcomes | DEC-02 |
| ACC-07 | RD | **DEBT-028 disposition:** the guard must coordinate at the actual deployment boundary; an in-memory lock on one `WorkflowRuntime` would not stop a second process; the intended deployment model decides whether an in-process guard suffices or a durable cross-process claim is needed. | 2026-10-28 (per the row; an independent review accepted the reachability assessment) | `KNOWN_ISSUES.md` DEBT-028 row on `main` @ `cc446f8`; echoed in the PROPOSED ADR draft `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` on `fix/debt-028-instance-single-flight-nov2026` (`d96e644`) | In-repo text; the row does not say whether the owner or the review made the disposition | DEBT-028 / DEF-12 scope | Deployment model decided (DEC-12) |
| ACC-08 | RD | **D-14 decided by the owner** (option (b); sequencing policy only; six conditions preserved) as recorded in the PROPOSED cancellation ADR's status history. | 2026-11-03 (rev 2.2) | `ADR_KERNEL_10_CANCELLATION_CONTRACT.md` §9 on `origin/study/cancellation-contract-final-gap-oct2026-r3` @ `016720f` (not on `main`) | Text of the history entry read; the options and the six conditions were **not** read; owner decision otherwise unverified | Sequencing of cancellation work relative to the DEBT-028 / PR #81 reassessment | The ADR's §8 reopen conditions |


## A2. Outstanding decisions

| ID | Decision required | Why it matters / depends / existing proposals | Proposed closure condition | Status |
|---|---|---|---|---|
| DEC-01 | **FZ-D3:** which `EventStream` event classes are audit-durable; whether archival or compaction is acceptable. | Blocks DEF-06. `EventStream` is the Law 2 audit record: nothing may be deleted or compacted before this is decided. Also governs DEF-10: PR #112 appends authentication audit records to this EventStream. **Proposal exists:** `ADR_KERNEL_10_EVENT_RETENTION.md` on `origin/fix/freeze-stream-retention-identity` @ `e872e09` — 90 days by default, no event-type exemptions, expired events deleted rather than archived; status "Implemented in this remediation; not yet promoted to `main`"; **owner acceptance not evidenced; not reviewed.** | Written decision (ADR) enumerating durable classes and the retention/compaction rule; recorded `ACCEPTED`. | OPEN |
| DEC-02 | Outcome policy for `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` (currently pinned `success=True`: an implementation constraint, not an owner-approved contract — `KNOWN_ISSUES.md` FZ decision record). | Blocks DEF-03; determines how DEF-01 classifies them. FZ-D2 covers stalled/deadline only. Authority: ACC-05 (negative), ACC-06 (constraint). | Per-class success/failure semantics stated, including where partial text lives. | OPEN |
| DEC-03 | R-1 signature policy (last recorded as `PROPOSED`, not `ACCEPTED`). | Governs when DEF-07's gate may be called freeze-grade. Source documents are not on `main`; not re-verified here. | Owner acceptance after genuine environmental exception chains are observed and independently evaluated (last-recorded condition). | PROPOSED (REGISTER-ONLY) |
| DEC-04 | Ratify the freeze-manifest verdict criteria, re-pin the draft from `488129b`, and **settle the verdict model**: `PASS` / `CONDITIONAL PASS` (if permitted) / `NO-GO`; which dispositions (Part D) are compatible with each; the exact commit to freeze; evidence freshness; what changes invalidate an obtained verdict; the accepted-risk record requirements (§1.5); severity and exposure assessment. | Draft v0.1 exists only on `origin/security/codeql-findings-sep2026`, stale, criteria unratified. A verdict is not portable to a later `main` SHA. No verdict can be rendered until criteria and evidence are reconciled. | Criteria ratified in writing; manifest pinned to a stated SHA; evidence labelled; invalidation rule stated. | OPEN |
| DEC-05 | ADR-KERNEL-09 — authorization model for mutating API routes. **Artifact:** `docs/architecture/decisions/ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` on `main` (A4). | Blocks DEF-10's authorization criteria. Authentication is not authorization. | ADR recorded `ACCEPTED` with roles/permissions per route. | PROPOSED |
| DEC-06 | DEBT-012 ownership and scope, three questions: (1) who owns the work; (2) is PR #91 reused or replaced; (3) are DEF-08 and DEF-09 one workstream or two (both writers are now attributed, EV-02/03/12). | Blocks DEF-08 and DEF-09. | A written disposition for **each of the three questions** (an explicit deferral of one is a valid disposition). | OPEN |
| DEC-07 | CTX-AUTH-001b: is the deferral a freeze exception (an `ACCEPTED RISK` with the §1.5 fields) or must-fix? "Deliberately deferred" is not an accepted exception. | DEF-14 holds the deferral; the decision about its freeze status is this one. | Explicit `ACCEPTED RISK` record, or `MUST FIX`. | OPEN |
| DEC-08 | FZ-06 identity: locate an existing accepted decision on end-to-end execution identity, or accept a new one. The decision must define the identities for request, goal/mission, execution, invocation and retry attempt and their parent–child relationships, and replay semantics. | The register records absence of an implementation only; **no accepted decision or ADR located**. An implementation of "canonical execution identity propagation" (with `tests/test_canonical_execution_identity.py`) exists on the unreviewed branch `fix/freeze-stream-retention-identity` (E-16). Blocks DEF-04. | Existing decision located and verified (artifact and SHA) or new ADR `ACCEPTED`. | OPEN |
| DEC-09 | Is executed evidence for the namespace sandbox backend required for the freeze, and by what means (CI on a cgroup-v1-capable runner or container, a dedicated verification host, or the author-run evidence plus owner acceptance)? | Bears on EVG-01 and DEF-15; Law 3 (isolation) rests on this backend for task-runner execution. *Input (a second independent assessment, not an owner decision):* prefer CI-executed evidence — all 14 explicitly passed, none skipped, runner configuration recorded — on a capable runner or container if the hosted runner cannot provide the environment; author-run evidence should not become the default acceptance mechanism. Hosted-runner evidence now exists that CI skips the module (`EV-23`, `EV-10`). | Written decision stating the required evidence form. | OPEN |
| DEC-10 | **Cancellation contract** (issue #105): representation (re-raise / cancelled-marked result / hybrid), propagation across worker, workflow, router and adapter layers, whether a cancelled node may ever be retried, what the workflow returns, cleanup duties, and shutdown, Ctrl-C and client-disconnect handling. "Hybrid" is not a decision until the A3 matrix is filled. | Blocks DEF-02. The issue states the decision has not been taken. *Input (a second independent assessment, not adopted):* a hybrid — worker cleanup keeps cancellation semantics, cancellation is never a retryable failure, an explicit `CANCELLED` workflow outcome, deadline-driven cancellation reaches node tasks, router and adapter, node timeout and external cancel have distinct reasons and retry rules. **Proposal exists:** `ADR_KERNEL_10_CANCELLATION_CONTRACT.md` on `origin/study/cancellation-contract-final-gap-oct2026-r3` @ `016720f` — Status **PROPOSED, pending repository owner decision**, revision 2 dated 2026-11-03, with an owner decision register D-01…D-14 in its study. **Read in Addendum A (not reviewed):** for native `CancelledError` it proposes propagation after bounded cleanup — never converted to a `WorkerResult`, never retried (Option A); OCBrain-owned token cancellation (Option B) deferred; disconnect and shutdown policy (D-06) deliberately undecided; D-14 decided by the owner (ACC-08); implementation not authorized. | ADR `ACCEPTED` with every applicable A3 cancellation cell filled, plus race, cleanup-failure and non-terminable-provider behaviour. | OPEN |
| DEC-11 | **Deadline and timeout contract:** how the graph budget, node deadline, router deadline and provider/adapter timeouts relate; whether a timeout is a kind of cancellation; retry policy per cause; what the terminal outcome is. | Blocks DEF-16. Referenced by, but separate from, DEC-10. Reproduced symptom: a 0.3 s graph budget did not stop a router-hung node until the router's own 2.0 s deadline (EV-06). The cancellation ADR does **not** cover deadline enforcement: it records watchdog requests as typed causes, says a request is not a failure (§2.5.4) and that a supervisor timeout is not relabelled a caller cancellation (§2.3), but lists B2d token propagation into the adapter/router and provider-side cancellation as **out of scope**. | ADR `ACCEPTED` with every applicable A3 deadline cell filled. | OPEN |
| DEC-12 | **Supported deployment topology and principal model:** (a) one event loop, threads, multiple worker processes or multiple application instances (sets the scope of DEF-12's lock and of DEF-05's quotas); (b) one shared bearer credential or individual principals (sets what DEF-10 can authorize and whether audit can name an actor). | Source reads as a single bearer token in one token file (`interface/auth.py` L70-72, L165-167; STATIC); no per-principal identity found by grep. Blocks DEF-10 authorization criteria and DEF-12 scope. Authority: ACC-07 for the topology half. | Written statement of the supported topology and principal model. | OPEN |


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

## A4. ADR identification (a number alone is not a reference)

| Number | Artifact | Where | Status as recorded | Notes |
|---|---|---|---|---|
| ADR-KERNEL-09 | `ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` | `main` @ `cc446f8` (PR #110 merge `abd6c4b`) | PROPOSED | The reference used by DEC-05 and DEF-10 |
| ADR-KERNEL-09 (earlier numbering) | `ADR_KERNEL_09_CANCELLATION_CONTRACT.md` | `origin/study/cancellation-contract-final-gap-oct2026-r2` (tip `d0abd4eec2`) | superseded numbering | Renumbered 10 because `main`'s authorization ADR took 09 |
| ADR-KERNEL-10 | `ADR_KERNEL_10_CANCELLATION_CONTRACT.md` | `origin/study/cancellation-contract-final-gap-oct2026-r3` @ `016720f` | PROPOSED, pending owner decision | DEC-10 |
| ADR-KERNEL-10 | `ADR_KERNEL_10_EVENT_RETENTION.md` | `origin/fix/freeze-stream-retention-identity` @ `e872e09` | "Implemented in this remediation; not yet promoted to `main`"; owner acceptance not evidenced | DEC-01; **number collides** |
| ADR-KERNEL-10 | `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` | `origin/fix/debt-028-instance-single-flight-nov2026` @ `d96e644` (PR #114) | PROPOSED | DEF-12; **number collides** |

Cite ADRs as path + branch + SHA. Whichever draft is eventually promoted, the other two numbers will need reallocating; that is an owner/maintainer task this register does not perform.

---

# Part B — Remediation register

## B1. Implementation defects (class DEF)

Five fields per §1.3 as of this revision. Candidate and proposal links are in Part C1b; evidence, observed result and qualification in C1a; freeze consequence in Part D. Rows not re-reproduced at `cc446f8` are **NOT REVALIDATED at `cc446f8`** (C1a).

| ID | Finding | Relationships | Proposed acceptance criteria | Decision | Criteria | Impl. | Verif. | Recon. | Derived | Freeze disp. |
|---|---|---|---|---|---|---|---|---|---|---|
| DEF-01 | **FZ-01** — `/query` reports success regardless of workflow outcome. | P: ACC-01 (accepted), DEC-02 (class semantics); S: DEF-03, DEF-04; C: before DEF-04 and DEF-05 per the project register (technical necessity not established) | Implements **FZ-D1 option (a)**: public `handle() -> str` unchanged; a structured internal result consumed by the API; **no** typed exception as the primary result channel. `POST /query` returns `success=False` for failed workflows per DEC-02 classes; failure observable as an event; streaming path consistent. | ACCEPTED | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-02 | **FZ-02 cancellation / issue #105** — `Worker.execute()` turns task cancellation into a failed `WorkerResult`; the workflow retry loop then treats it as an ordinary failure and retries. | P: DEC-10; S: DEF-16 | **Observed (contract-independent):** cancellation requested at 0.5 s; `execute()` returned at 2.53 s; the task was not cancelled; the node ran twice; the provider stream closed at 0.5 s and again at 2.52 s (EV-06). **Required (contract-dependent; pending DEC-10):** behaviour per the accepted cancellation contract and the A3 matrix — in particular whether cancelled work may ever be retried and what the workflow returns. No requirement is asserted here before DEC-10. **Verification:** a regression that fails on `main` and passes after; the cancellation sources (caller cancel, shutdown/Ctrl-C, client disconnect) each verified or explicitly scoped out; physical provider-side termination is a separate claim a faked stream cannot show. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-03 | **FZ-02 residual outcomes** — `EMPTY_RESPONSE`, `COMPLETED_WITH_PARTIAL_OUTPUT` pinned `success=True`. | P: DEC-02, ACC-05, ACC-06; S: DEF-01 | **Observed:** `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` are pinned `success=True` (ACC-06). **Required (pending DEC-02):** per the owner's per-class semantics. **Verification:** tests pin the accepted semantics; docs updated; `IR`. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-04 | **FZ-06 / DEBT-030** — capability requests mint independent `trace_id`s; results carry no identity. | P: DEC-08; C: after DEF-01's failure-event contract per the project register (hard necessity not established) | A single query yields orchestrator events, workflow-execution records and capability requests joined by one identity chain defined by DEC-08 (request, goal/mission, execution, invocation, retry attempt, with parent–child links); no independent `uuid4` is minted for an in-flow request; a retry is distinguishable from the original attempt while sharing its parent; replay reproduces the same causal links. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-05 | **FZ-05a** — unknown execution IDs allocate registry state; registry never evicts. | P: DEC-01 (what must stay durable), DEC-12 (quota scope); C: DEF-01, DEF-04 per the project register; S: DEF-06 | (From an independent assessment, adopted as PROPOSED.) Unknown IDs allocate no persistent entry and retrieval never recreates a deleted or nonexistent execution; registry memory has a finite bound; **behaviour at capacity is defined** (admission, eviction, rejection); active executions are protected from eviction; creation is rate- and quota-limited per principal (scope per DEC-12) so one authenticated client cannot fill the global bound; terminal executions are cleaned up deterministically; volatile runtime state and durable audit history use separate retention rules, and nothing DEC-01 requires to be durable is lost. Kept separate from DEF-06. | N/A | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-06 | **FZ-05b** — no `EventStore` retention/compaction. | P: DEC-01; S: DEF-05, DEF-10 (same EventStream) | Defined only after DEC-01; must preserve Law 2 audit integrity. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-07 | **FZ-07 residual R-1** — CI gate cuts `FAILED` IDs at the first `" - "`. | P: DEC-03 and the corrective programme's own authorization gate (documents unlocated); V: governs whether green CI is qualified evidence for every row; S: DEF-15 | Per the corrective programme's scenario-to-verdict contract. **The programme's authorization-request documents were not found on any remote branch by file-name search (`EV-24`); they are unlocated and not re-verified.** Located R-1 work: Batch 0/1/1A reports and `handoff.md` on `audit/freeze-remediation-batch0-oct2026`; candidates PR #107 (draft, diagnostic), `fix/ci-gate-r1-structured-report-oct2026`, `fix/ci-gate-r1a-hardening-oct2026`. **Closure must show that the actual false-green mechanism is prevented, including the regression that exposed it** (EV-08/EV-16 reproduce it with a hand-truncated allowlist entry); that none of the 34 current allowlist entries has the malformed shape is data hygiene, not closure. | PROPOSED | PROPOSED | IN PROGRESS | INCONCLUSIVE | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-08 | **DEBT-012A** — test fixtures persist content changes to tracked config. | P: DEC-06; V: until fixed, CI and full-suite evidence is provisional for rows relying on affected tests; S: DEF-09 | Starting from a clean worktree, the **complete tracked-file content** is unchanged after the relevant test execution (not only `config` and `data`); fixtures isolate writes to temporary paths; the harness **detects** tracked-file mutation (fails the run) rather than cleaning up afterwards, and compares a before/after snapshot of file paths **and contents** covering tracked and non-ignored untracked files; ignored files are either included or explicitly excluded, with each exclusion and each permitted output path declared, narrow and justified (a broad exclusion would be a new blind spot), and detection is claimed only within that stated coverage (a clean starting worktree does not by itself protect against writes to ignored paths); a dirty starting state is recorded rather than blamed on the run; the guarantee is detection of persistent path and content changes: a file modified and then restored by teardown within the run is not detected by a before/after snapshot, and detecting every transient write would be a separate write-monitoring requirement that is not proposed here; the `<between tests>` writer to `config/settings.toml` is identified; verified over repeated, reordered and partial runs, not one clean run. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-09 | **DEBT-012B** — importing the app mutates tracked `data/context.sqlite`. | P: DEC-06; V: as DEF-08; S: DEF-08 | **Importing application modules must not initialise persistent storage, create or open a database connection, mutate any database, or perform unrequested filesystem writes.** Initialisation happens at an explicitly defined lifecycle boundary and is idempotent. Verified by: a fresh-process import creates no database and opens no connection; import changes no tracked or designated application file; explicit initialisation creates the database at the configured location; repeated initialisation is deterministic; callers of the removed module-level singleton still work (compatibility and migration impact assessed first, not assumed trivial); tests cannot share persistent state by accident. Constraints: Law 4, forbidden hidden side effects and hidden mutable globals. | OPEN | PROPOSED | NOT STARTED | NOT RUN | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-10 | **DEBT-025** — authorization and durable audit. | P: DEC-05, DEC-01 (audit store is the EventStream, confirmed from PR #112), DEC-12; S: DEF-06; S: PR #118 (web CSP, draft) | Authentication and authorization have **separate** criteria. Authentication: the existing boundary (probed scope only) plus authorized-stream, real-socket and real-proxy evidence (EVG-02/03). Authorization: a route-by-route matrix — unauthenticated principal; authenticated principal without permission; principal with permission; access to another principal's resources where applicable — for `PUT /config`, `POST /update/install`, `/update/restart`, `/rollback`, `/modules/new`, `/import`; principal model per DEC-12, ADR per DEC-05. Durable audit events for allowed **and** denied mutations, including storage-failure behaviour; the audit store and its retention follow DEC-01 (PR #112 uses the EventStream). | OPEN | PROPOSED | IN PROGRESS | INCONCLUSIVE | PENDING | `BLOCKED` | `OPEN RISK` |
| DEF-11 | **DEBT-043** — content-anchor clarification defects (three, plus plan truncation). | P: ACC-03 (record under correction in PR #120); V: independent review of merged code; S: DEBT-046 (PR #121) | As selected by the owner (ACC-03, whose implementation record PR #120 is correcting): at most three genuine plan steps, corrected formatting, an honest representation of intent, an artifact-appropriate question; the four outcomes pinned in PR #120 (structural rejection, unexpected exception in `compile()`, safe failure, valid pairing). "Genuine" and "honest" need **deterministic fixtures and an independent semantic review checklist**, to be specified by the owner. The unexpected-exception outcome is a pre-existing weakness now proposed as DEBT-046 (PR #121). | ACCEPTED | PROPOSED | COMPLETE | NOT RUN | PENDING | `FIXED, UNVERIFIED` | `OPEN RISK` |
| DEF-12 | **DEBT-028** — no instance-level lock in `WorkflowRuntime`. | P: DEC-12 (topology), ACC-07 | Per the DEBT-028 register row: concurrent `execute()`/`resume()` on one `instance_id` cannot run simultaneously, **within the topology fixed by DEC-12** (a process-local lock does not certify a multi-process or multi-instance deployment; ACC-07). Tests cover execute/execute, execute/resume and resume/resume interleavings. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-13 | **DEBT-014** — DRIFT-10 checks only `intent.py`/`planner.py`. | none | DRIFT-10 covers `core/cognitive/learning.py` as DEBT-014 prescribes, with the existing direct call in `validation_gate()` (`learning.py:668`; the `KNOWN_ISSUES.md` DEBT-014 row calls it the ValidationGate call and describes it as architecturally correct; REGISTER-ONLY) permitted by an **explicit, machine-enforced exception that authorizes exactly that one call**, matched on the call's own AST expression (the receiver and argument shape of `governance.evaluate_action(action)`, with an expected count of 1) as well as its file and enclosing function, not the function or the file as a whole (changing the call then needs a deliberate, reviewed update of the exception). The DRIFT-10 description, which today says governance sits at the compilation boundary only, is corrected to name every permitted governance location (the compilation boundary and this single authorized call). At `cc446f8` DRIFT-10 has no exception mechanism (`GOVERNANCE_BOUNDARY_FILES` is a bare tuple; DRIFT-07 has `DRIFT_07_EXCEPTIONS`), so adding the file as it stands would flag that call (CONFIRMED by running DRIFT-10's own AST rule over `learning.py`). Verified by tests showing: the existing call is permitted and reported as an authorized exception, not by ignoring the file; a further direct `evaluate_action()` call added elsewhere in `learning.py` is rejected; a second direct call added inside `validation_gate()` itself is rejected; replacing the authorized call with a different `.evaluate_action()` expression is rejected; direct calls in `intent.py` and `planner.py` remain rejected; the compilation-boundary call in `compiler.py` (line 388) is not flagged and is stated to be an authorized governance call. An authorized governance caller is not the same as a file exempted from governance checks. 30 PASS / 0 FAIL alone does not show coverage. The wider repository-wide inventory of call sites (C4) is diagnostic and is **not** an acceptance condition of this row unless the owner so decides (open question 12). | N/A | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `OPEN` | `OPEN RISK` |
| DEF-14 | **CTX-AUTH-001b** — parser-acceptance hardening. | P: DEC-07 | Defined by the owner's disposition (DEC-07). | DEFERRED | N/A | NOT STARTED | N/A | COMPLETE | `DEFERRED` | `DEFERRED` |
| DEF-15 | **CI permits the whole namespace-backend module to be skipped without failing the gate** (`-q` shows no skip reason; the summary line shows the count). Reported main run: 14 skipped; a stored hosted run on another branch shows the same 14 skipped with the cgroup-v1 reason (E-11, E-21). | P: DEC-09; V: EVG-01; S: DEF-07; S: B03 branches | One **test-inventory integrity** requirement covering expected discovery, collection, unexpected deselection, unexpected skip, known exclusions with justification, and per-test results. For the namespace backend the expected inventory is the 14 tests of the module, all executed and passed. Either the module runs where it cannot skip (cgroup-v1-capable runner or container), or the gate fails on an unexpected skip in a declared must-run set; skip reasons recorded (`-rs`); skip count asserted. **Negative test:** an unexpected skip is introduced deliberately and the gate must reject it. Relation to DEF-07's suite-shrink item and to the B03 branches' skip assertion (which, per its handoff, covers Docker-daemon and test-image skips only) is unresolved (§E3). | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |
| DEF-16 | **Deadline/token plumbing (issue #105 "related gaps")** — the graph watchdog only sets the workflow token, it does not cancel node tasks; no production caller is reported to thread a cancellation token to the router or `AdapterRuntime`. | P: DEC-11; S: DEF-02 | **Observed (contract-independent):** a 0.3 s graph budget did not stop a node hung in the router; the workflow returned at 2.03 s, when the router's own 2.0 s deadline fired (EV-06). **Required (contract-dependent; pending DEC-11):** behaviour per the accepted deadline and timeout contract and the A3 matrix. **Verification:** deadline enforcement tested **independently** of externally requested cancellation, for each A3 deadline row. | OPEN | PROPOSED | IN PROGRESS | NOT RUN | COMPLETE | `BLOCKED` | `OPEN RISK` |

A candidate branch or PR makes a row `IN PROGRESS`; it is not evidence that the row is addressed, and a merged PR is not `PASSED`. DEF-14's Verification `N/A` reflects that no fix exists to verify.


## B2. Documentation rows (class DOC)

Closure test: the documentation change is merged, checked against the live state, and independently reviewed. Updating a register does not fix the underlying defect.

| ID | Drift | Evidence / status | Doc change | Verif. | Derived |
|---|---|---|---|---|---|
| DOC-01a | **DEBT-042** was fixed in code by PR #116 (`_fts_escape()` quotes every token as a literal; uppercase `AND`/`OR`/`NOT`/`NEAR` are now literal terms — an intentional behaviour change to record) while the registers said OPEN / "not fixed". | PR #119 (merge `cc446f8`, 5 files) syncs "DEBT-042 / DEBT-043 state … both stay OPEN". The DEBT-042 row was **not** re-read at `cc446f8`. Local test evidence: 102 tests passed at `fbe1ebd`. | COMPLETE (PR #119, reported) | NOT RUN | `FIXED, UNVERIFIED` |
| DOC-01b | **DEBT-043**: implemented and merged (PR #117) while the registers lagged; PR #120 (open) corrects the ADR-KERNEL-07 §10.5 implementation record; PR #121 (open) registers the related DEBT-046. | `KNOWN_ISSUES.md` DEBT-043 row on `cc446f8`: "fix merged, still OPEN"; PR #120 diff read. | IN PROGRESS | NOT RUN | `OPEN` |
| DOC-02 | DEBT-012 row says `models.toml`/`sources.toml` are "line-ending noise only" and understates `settings.toml`; the SQLite writer is unrecorded. | EV-02, EV-03, EV-12. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-03 | Dependabot recorded as #1–#4; seven are open; #5–#7 are re-detections of #1–#3 on `pyproject.toml` and have no entry. | EV-07; EVG-05. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-04 | `CURRENT_STATE.md` headline sync is Nov 19; the "20 open PRs" figure is the Nov 2 snapshot; the live open-PR count is 14 at this revision (C3). | GitHub API at revision time. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-05 | Line citations drifted: DEBT-030 cites `planner.py:298` (now `:321`); DEBT-043 cites `intent.py:1090` for the `raw_request` assignment (that line is now `_validate_structured_form`). | Live code at `cc446f8`. | NOT STARTED | NOT RUN | `OPEN` |
| DOC-06 | Baseline report errata (E-1 to E-9) and Revision 1 errata (E-10 to E-15) recorded in §2; the baseline is left unchanged by design. | This document. | COMPLETE (this revision) | NOT RUN | `FIXED, UNVERIFIED` |
| DOC-07 | Unmerged branch `fix/freeze-stream-retention-identity` edits `CURRENT_STATE.md` and `KNOWN_ISSUES.md` (+4/+11), including dependency-remediation statements (e.g. `sentence-transformers>=6.0.0,<7.0.0`, "the model-loading gate behavior fix is in 6.0.0"). Register text on an unmerged branch is a proposal, not project state. | `EV-24`; diff read. | NOT STARTED | NOT RUN | `OPEN` |


## B3. Roles and independence

| Role | Responsibility | Independence constraint |
|---|---|---|
| Accountable remediation owner | Ensures the defect is addressed | May also be implementer |
| Implementer | Performs the change | Must not independently verify their own remediation |
| Decision authority | Ratifies the decision and the row's criteria | Project owner by default |
| Independent verifier | Reviews or reproduces the evidence (`IR`) | Not the implementer and not the finding's author where the review is used as independent confirmation — **this review's author cannot be the independent verifier of its own findings** |
| Reconciliation authority | Confirms the registers match the resulting source state | Not the implementer of the change being reconciled |

Every assignment below is `UNASSIGNED`; assigning roles is an owner action. A permissible proposal is not yet an executable remediation-management system.

| ID | Accountable owner | Implementer | Decision authority | Independent verifier | Reconciliation authority |
|---|---|---|---|---|---|
| DEF-01 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-02 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-03 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-04 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-05 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-06 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-07 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-08 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-09 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-10 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-11 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-12 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-13 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-14 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-15 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |
| DEF-16 | UNASSIGNED | UNASSIGNED | project owner (default) | UNASSIGNED | UNASSIGNED |

---

# Part C — Evidence register

## C1a. Provenance, revalidation, observed result and qualification (per defect row)

Stage 2 = static impact over `fbe1ebd..cc446f8`; stage 3 = reproduction at `cc446f8` (§1.7). `EV-nn` entries are in `EVIDENCE_MANIFEST.tsv`. Qualification is `PROVISIONAL` for author-run, single-environment evidence and `NONE` where nothing was run; **no row has `QUALIFIED` evidence** (§1.6).

| ID | Finding baseline | Stage 2 — static impact over the diff | Stage 3 — reproduction at `cc446f8` | Observed result | Qualification | Evidence items |
|---|---|---|---|---|---|---|
| DEF-01 | `fbe1ebd` | `interface/api.py` not in the diff; `core/orchestrator.py` changed (PR #117) — effect on `handle()` **not assessed statically** | **Reproduced** at `cc446f8` at the API layer (mocked `handle()`): `success=True` with the failure text | REPRODUCED | PROVISIONAL | EV-18, EV-25 |
| DEF-02 | `fbe1ebd` (static, `base.py:293`) | `core/workers/base.py` not in the diff | **Reproduced** at `cc446f8` | REPRODUCED | PROVISIONAL | EV-06 |
| DEF-03 | `fbe1ebd` | `core/runtime/execution_outcome.py` not in the diff | Not run (code read) | NOT RUN | NONE | — |
| DEF-04 | `fbe1ebd` | The three construction sites are in files not in the diff | Not run (traced) | NOT RUN | NONE | — |
| DEF-05 | `fbe1ebd` | `interface/api.py`, `core/runtime/execution_graph.py` not in the diff | **Reproduced** at `cc446f8`: 500 authenticated unknown-ID requests → 500 registry entries; no removal method | REPRODUCED | PROVISIONAL | EV-19, EV-26 |
| DEF-06 | `fbe1ebd` | `core/events/` not in the diff | Not run (static) | NOT RUN | NONE | — |
| DEF-07 | `fbe1ebd` | `scripts/ci_test_gate.py` not in the diff | **Reproduced** at `cc446f8` (crafted input) | REPRODUCED | PROVISIONAL | EV-08, EV-16, EV-13 |
| DEF-08 | `fbe1ebd` (3 runs) | `config/` and test files: only PR #117/#119 test and doc changes in the diff | **Reproduced** at `cc446f8`: identical content diff | REPRODUCED | PROVISIONAL | EV-01 to EV-03, EV-21, EV-22 |
| DEF-09 | `fbe1ebd` | `core/context.py` not in the diff; `core/orchestrator.py:13` unchanged | **Reproduced** at `cc446f8`: opened at import; bytes differ after exit | REPRODUCED | PROVISIONAL | EV-12, EV-20, EV-15 |
| DEF-10 | `fbe1ebd` | `interface/` not in the diff | **Authentication only** re-run at `cc446f8`: no bypass found; authorization **not run** | OBSERVED (authN); NOT RUN (authZ) | PROVISIONAL (authN) | EV-09, EV-17, EV-14 |
| DEF-11 | `fbe1ebd` | Changed by PR #117 | Not run: old echo string absent (grep) | NOT RUN | NONE | — |
| DEF-12 | `fbe1ebd` | `core/workflow/` not in the diff | Not run (static) | NOT RUN | NONE | — |
| DEF-13 | `fbe1ebd` | `core/cognitive/` call sites not in the diff | Not run (static) | NOT RUN | NONE | — |
| DEF-14 | register only | — | — | NOT RUN | NONE | — |
| DEF-15 | `cc446f8` | n/a (first observed at `cc446f8`) | Author-run at `cc446f8`: 14 passed. Hosted: 14 skipped (reported main run); stored hosted run on another branch: 14 skipped | OBSERVED (author-run passed; hosted skipped) | PROVISIONAL | EV-05, EV-10, EV-23 |
| DEF-16 | `cc446f8` | n/a | **Reproduced** at `cc446f8` | REPRODUCED | PROVISIONAL | EV-06 |


## C1b. Candidates, proposals and CI targets

Candidates are unreviewed; the branch survey (`EV-24`) examined only the branches named (139 remote branches exist).

| ID | Candidate / proposal / merge target | CI target |
|---|---|---|
| DEF-01 | `origin/fix/freeze-stream-retention-identity` @ `e872e09` (api.py, orchestrator.py, execution_outcome.py; no PR; unreviewed) | n/a |
| DEF-02 | ADR draft `ADR_KERNEL_10_CANCELLATION_CONTRACT.md` (PROPOSED) @ `016720f`; branch `follow-up/fz02-b2d-latent-token-cancellation-oct2026` (token-driven work preserved, per issue #105); freeze branch above (`core/workers/base.py` 6 lines, `tests/test_b2c_cancellation.py`) | n/a |
| DEF-03 | Freeze branch (`core/runtime/execution_outcome.py` +42) | n/a |
| DEF-04 | Freeze branch (`core/capabilities/*`, `core/runtime/execution_context.py`, `tests/test_canonical_execution_identity.py`) | n/a |
| DEF-05 | Freeze branch (`core/runtime/execution_graph.py` +87, tests) | n/a |
| DEF-06 | Freeze branch (`core/events/event_stream.py` +77; ADR draft `ADR_KERNEL_10_EVENT_RETENTION.md`; `tests/test_event_retention.py`) | n/a |
| DEF-07 | PR #107 head `a0c12b58` (draft, diagnostic); `fix/ci-gate-r1-structured-report-oct2026`; `fix/ci-gate-r1a-hardening-oct2026`; freeze branch (`scripts/ci_test_gate.py` +28) — none reviewed | n/a (crafted input) |
| DEF-08 | PR #91 head `68cc469a`, base `f13bfde` (stale) | CI behaviour not examined |
| DEF-09 | none | n/a |
| DEF-10 | PR #112 head `990a0b76` (`feat/debt-025-auth-audit-eventstream-nov2026`, draft; EventStream sink; reviewer observed `6ae30a9`); PR #118 head `145c4b9c` (draft, CSP); `handoff/debt-025-followups-nov2026` | n/a |
| DEF-11 | PR #117 merged (head `9571aae`, merge `0ef31d7`); PR #120 head `36c12e94` open; PR #121 head `eb0e64ef` open | n/a |
| DEF-12 | PR #114 head `d96e6445`, base `ef1351f` (older than `cc446f8`); ADR draft `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` (PROPOSED) | n/a |
| DEF-13 | PR #102 head `74e6f0d6`, base `16d663a` (stale) | n/a |
| DEF-14 | none | n/a |
| DEF-15 | B03 CI-hardening branches (PR #86 `sandbox-network-isolation/b03-capacity-ipv6-guards`, `integration/b03-ci-*`; 86–89 commits ahead; subjects only read). Their handoff states the skip assertion covers Docker-daemon and test-image skips only | Reported main run `45687838085` on `cc446f8` (EV-10); stored hosted run `43644902316` on `a1aaffc3` (EV-23, other branch) |
| DEF-16 | ADR draft `ADR_KERNEL_10_CANCELLATION_CONTRACT.md`; `follow-up/fz02-b2d-latent-token-cancellation-oct2026` | n/a |


## C1c. Evidence detail and required independent evidence

| ID | Evidence detail (as recorded) | Required independent evidence |
|---|---|---|
| DEF-01 | `interface/api.py:231` (`handle()`), `:235` (`success=True`); **CONFIRMED** | Regression reproducing the audit scenario (red before, green after); `IR`; `CE`. |
| DEF-02 | `core/workers/base.py:293-300`. **Executed reproduction (repo's own probe) on `main` @ `cc446f8`:** the task running the workflow was cancelled at 0.5 s with `max_retries=1`; `execute()` returned a result at 2.53 s, `task.cancelled()` was `False`, the node ran **twice**, provider-stream closes at 0.5 s and 2.52 s (`FREEZE_REVIEW_EVIDENCE_NOV2026/issue105_probe_cc446f8.txt`). **CONFIRMED (executed)** | Regression reproducing the probe (red before, green after); `IR`; `CE`. |
| DEF-03 | `core/runtime/execution_outcome.py:81`; `core/model_router.py:505`; **CONFIRMED** | `IR`; `CE`. FZ-02 is verified only for provider-failure and stalled/deadline classes (register). |
| DEF-04 | E-4: three construction sites, none passes `trace_id`; **CONFIRMED (traced)** | Executed end-to-end demonstration; `IR`; `CE`. |
| DEF-05 | `interface/api.py:265`, `:276`; `ExecutionRegistry` methods: `attach_event_stream`, `create`, `get`, `_on_event`, `events`, `ids`; no removal call site found repo-wide (§7); **CONFIRMED (creation), STATIC (absence)** | Re-run of the register's 20,000-random-ID measurement (baseline there: `_graphs`/`_queues` 1 → 20,001 entries, RSS about +89.7 MB) showing the bound; `IR`; `CE`. |
| DEF-06 | None found in `core/events/` (§7); register measured about 13.4 kB/request, **not re-measured**; **STATIC / UNVERIFIED (growth)** | Measurement of growth before/after; `IR`; `CE`. |
| DEF-07 | `scripts/ci_test_gate.py:110`; behaviour **CONFIRMED** (E-3) | `IR` against the original bypass reproductions; the register's F-5 (suite-shrink integrity) is last recorded as mandatory before the gate is called freeze-grade. |
| DEF-08 | `FREEZE_REVIEW_EVIDENCE_NOV2026/`: three identical runs; writers `tests/test_module_factory.py`, `tests/test_module_factory_security.py` (all three TOML files), `tests/test_model_router.py` (`models.toml`), plus one `settings.toml` write outside any test body (unattributed); **CONFIRMED** | Preserved before/after diffs (evidence dir); `IR`; `CE`. |
| DEF-09 | `core/context.py:320` module-level `context_memory = ContextMemory()` opens the DB at `:34`; reached via `core/orchestrator.py:13`; `import interface.api` alone changes the file (hash `858b5af1…` → `a59c39a2…`, deterministic, equal to the post-suite hash); **CONFIRMED** | Before/after hashes; `IR`; `CE`. |
| DEF-10 | Authentication **VERIFIED** for the probed scope (§5.3 of the baseline and EVG-02/03); one bearer token reaches every mutating route; durable-audit candidate PR #112 (draft) | `IR`; `CE`; adversarial authorization tests. |
| DEF-11 | `content_anchor.py:317`; call site `orchestrator.py:507-511`; dormant behind the flag; candidate PR #117 (open, behind `main`); **CONFIRMED (code present)** | `IR` of #117 after rebase; `CE`. Severity Low. |
| DEF-12 | No `Lock`/`Semaphore`/claim/in-flight symbol anywhere in `core/workflow/` (§7); candidate PR #114 (open); **STATIC** | Concurrency reproduction; `IR` of #114; `CE`. |
| DEF-13 | At `cc446f8` the files DRIFT-10 checks (`intent.py`, `planner.py`) contain no direct `evaluate_action()` call and the cognitive-layer call sites are `compiler.py:388` (in `compile()`) and `learning.py:668` (in `validation_gate()`), both unchecked by DRIFT-10 (**CONFIRMED** by DRIFT-10's own AST rule). Two separate justifications: the `learning.py` call is described as architecturally correct in the `KNOWN_ISSUES.md` DEBT-014 row (`REGISTER-ONLY`); the `compiler.py` call sits at the compilation governance boundary named in DRIFT-10's own description in `scripts/check_drift.py` | `IR`; `CE`. |
| DEF-14 | **REGISTER-ONLY** | — |
| DEF-15 | Reported CI run #523: 14 skipped; skip gate in `test_namespace_backend.py` (`pytestmark`); invocation `pytest tests/ -q --tb=short` (`.github/workflows/ci.yml`, step "Run test suite"); **CONFIRMED (source), REPORTED (CI result)** | `IR`; a CI run in which the 14 appear PASSED and a negative run showing the gate rejects an unexpected skip. |
| DEF-16 | **Executed:** probe 1 on `cc446f8` — a 0.3 s graph budget did not stop a router-hung node; the workflow returned after 2.03 s, when the router's own 2.0 s deadline fired (`issue105_probe_cc446f8.txt`). The code citations in the issue (`watchdog.py:180,196`; `planner.py:321-345`, `capability_executor.py:116-121`, `orchestrator.py:923`) were **not re-traced** here (**REPORTED**). Whether the register's "FZ-02 verified for stalled/deadline classes" is affected by this is not judged here. I did not check whether the register tracks these gaps as separate rows. | `IR`; `CE`. |


## C1d. Observations on the unreviewed branch `fix/freeze-stream-retention-identity` @ `e872e09` (Addendum A)

Author-run in throw-away worktrees with the same probes and the repo's own tests; single environment; **PROVISIONAL; not independent review and not verification.** The branch's base (`2ebf76a`) is older than `main`. It shows what the candidate does on these probes, not that it is correct, complete or mergeable. Evidence: `EV-27` to `EV-30`.

| Row | Observation on the branch |
|---|---|
| DEF-01 | `/query` calls `Orchestrator.handle_with_result()` and maps `result.success` / `result.error` (consistent with ACC-01); with a mocked failing `OrchestratorResult` the API returns `success: false`, `error: workflow_failed`. The original probe is **inconclusive** here (it mocks `handle()`, which the branch no longer calls). Not shown: that a real workflow failure produces `success=False`. |
| DEF-02 | Issue #105 probe 2: **one** node attempt (no retry) and one stream close at 0.5 s, but `execute()` still **returns** and `task.cancelled()` is `False` — cancellation is not propagated. The branch therefore encodes a non-retry, non-propagating policy that differs from the PROPOSED ADR's Option A; whether it is acceptable depends on DEC-10. |
| DEF-05 | 500 authenticated unknown-ID requests: all `404`, registry growth 0; the registry now has `_evict_oldest_terminal`, `_prune_expired`, `_remove`. Capacity behaviour, quotas and active-execution protection untested. |
| DEF-07 | The branch's `scripts/ci_test_gate.py` keeps bracketed `" - "` IDs intact; the hand-truncated-entry false green is **not** reproduced. Governed by DEC-03 and the programme's gate. |
| DEF-08 / DEF-09 | Unchanged: same 6 insertions / 35 deletions of tracked config; the database bytes still change by process exit. |
| DEF-16 | Issue #105 probe 1: the 0.3 s graph budget is still not enforced until the router's 2.0 s deadline (workflow returned at 2.05 s). |
| Test suite | 14 failed, 2444 passed, 1 skipped, 1 xfailed: 8 namespace (venv interpreter, E-8), 1 missing `playwright` (environment), and **5 test/code mismatches caused by the branch** — `ModelRouterAdapter` now passes `execution_id=` to `ModelRouter.route()`, which four `test_fz02_stalled_deadline_failure.py` cases and `test_capabilities.py::test_delegates_to_wrapped_model_router` do not accept. `main` @ `cc446f8` passes all five. The branch's own new tests (retention, canonical identity, b2c cancellation, gate): 88 passed. |

## C2. Evidence gaps (class EVG)

For an `EVG` row, Implementation is `N/A`. Each carries the three evidence concepts of §1.6.

| ID | Gap | Observed so far | Required to close | Observed result | Qualification | Verification |
|---|---|---|---|---|---|---|
| EVG-01 | Does CI exercise the namespace sandbox backend (14 tests, `tests/core/sandbox/test_namespace_backend.py`)? | **Reported main run** `45687838085` (#523) at `cc446f8`: `2521 passed, 14 skipped, 1 xfailed, 3 warnings`; skip artifact 14 consecutive `s` (REPORTED). **Stored hosted run** `43644902316` (branch `integration/b03-ci-remediation-20261106`, head `a1aaffc3`, not `main`, 2026-11-14; `EV-23`): `-rs` shows all 14 namespace tests SKIPPED, reason "requires unshare + a writable cgroup v1 memory controller", 19 skipped in total; zip hash matches the branch's checksum files. The reason merges the unshare and cgroup-v1 conditions, so the failing predicate is not isolated; cgroup v2 on the runner is still an inference. **Author-run** at `cc446f8` (system interpreter, cgroup-v1-style host, `EV-05`): 14 passed, 0 skipped. | All 14 explicitly PASSED, 0 SKIPPED, no setup/collection errors, host configuration and exact SHA recorded, produced inside CI or by a party other than this register's author; plus the runner's `stat -fc %T /sys/fs/cgroup` and the three predicate checks. Blocking decision: DEC-09 (open; it decides the required evidence form). Related row: DEF-15 (`V`: this row verifies it). | OBSERVED: skipped in CI (two sources), passed author-run | PROVISIONAL | INCONCLUSIVE |
| EVG-02 | SSE route authentication. | In-process: `/events` and `/executions/{id}/events` return 401 with no token, a wrong token, and a token only in the query string. | Authorized-stream behaviour, a real socket, and the failure/disconnect behaviour. | OBSERVED: in-process 401s (`EV-09`, `EV-17`) | PROVISIONAL | INCONCLUSIVE |
| EVG-03 | Reverse-proxy / forwarded headers. | In-process: `X-Forwarded-For`, `X-Forwarded-Host/Proto`, `Forwarded`, `X-Original-URL/X-Rewrite-URL` did not change the 401 outcome; `Host: evil.example` with `X-Forwarded-Host: localhost` returned 400. | A real proxy configuration and socket-level test. | OBSERVED: in-process (`EV-09`, `EV-17`) | PROVISIONAL | INCONCLUSIVE |
| EVG-04 | FZ-05b storage growth. | Register-only figure (about 13.4 kB/request). | Fresh measurement at the candidate SHA (DEF-06). | NOT RUN | NONE | NOT RUN |
| EVG-05A | **Current deployment exposure (ChromaDB).** Counts: 4 unique advisories in 7 alert instances — CVE-2026-45830, -45831, -45833 on two manifests (#1–#3 `requirements.txt`, Sep 26; #5–#7 `pyproject.toml`, Oct 10, the date PR #73 added the pin there) plus #4 (sentence-transformers, `pyproject.toml` only). Both manifests declare the affected version; duplicate relationship does not erase that; no alert is dismissed. | No patched chromadb version exists (affected up to 1.5.9; `0.5.3` is inside every range), so the embedded-only boundary is a **risk disposition, not a fix**. CVE-2026-45833 is a post-authentication flaw in the ChromaDB **FastAPI server**: a user with `UPDATE_COLLECTION` submits a collection update naming a malicious model repository with `trust_remote_code: true` (external advisories read during this review, exact date not recorded: Red Hat, HiddenLayer, OSV). CVE-2026-45830/-45831 are also server-side. **Observed:** the only client constructed is the embedded `chromadb.PersistentClient` (`modules/base.py:68`); no `HttpClient`/`AsyncHttpClient`/chroma server start anywhere outside `tests/` (0 hits over `*.py`, `*.toml`, `*.yml`, `*.yaml`); no Dockerfile, compose, service or buildozer file tracked; the Android archive/p4a steps bundle chromadb as a library. CVE-2026-45829 (pre-authentication, `>=1.0.0`) is not alerted only because the pin is below 1.0. | An explicit statement that no supported deployment starts or exposes a Chroma server through another entry point, packaging option or external configuration; reopen if server mode, network clients or untrusted collection-update access is introduced; do not dismiss on the strength of a grep. | OBSERVED (source and external advisories read) | PROVISIONAL | INCONCLUSIVE |
| EVG-05B | **sentence-transformers execution boundary (#4, CVE-2026-68770).** Three loading routes: `core/learning/similarity.py:20` (`SentenceTransformer('all-MiniLM-L6-v2')`), `core/memory/backends/memory_vector.py:121`, and **indirectly** `modules/embedding_fn.py:27-33` (ChromaDB's `SentenceTransformerEmbeddingFunction`, from `modules/base.py:75-78`) with names from a fixed `_MODEL_MAP` (unknown module names use the default; a failed load falls back to a hash embedding). | All identifiers are fixed, but the advisory mechanism is a path check (`or os.path.exists(model_name_or_path)`): a directory with a matching relative name in the process working directory is treated as local, so the absence of `trust_remote_code` does **not** show safety. `org/name` identifiers such as `sentence-transformers/all-MiniLM-L6-v2` are relative-path-shaped. | Confirm the process working directory and every model directory cannot be written by untrusted parties; document all three routes; keep the conditional exposure boundary until then. | OBSERVED (source and external advisories read) | PROVISIONAL | INCONCLUSIVE |
| EVG-05C | **Compatibility and remediation.** External sources (read during this review) state 5.6.0 only adds a `FutureWarning`, the trust gate is to be enforced from 6.0, and v6.0.0 (released 18 Aug) is a major release with breaking changes including a move to transformers v5. I did not confirm the trust-gate wording in the 6.0.0 notes, nor later 6.x versions. | Both manifests pin `sentence-transformers>=3.0.0,<4.0`, which excludes every fixed or enforcing release; `chromadb==0.5.3` is recorded as provisional; moving chromadb to 1.x would put CVE-2026-45829 in scope. **Branch claim:** the unreviewed `fix/freeze-stream-retention-identity` sets `sentence-transformers>=6.0.0,<7.0.0` and `transformers>=5.10.0,<6.0.0` and states "the model-loading gate behavior fix is in 6.0.0"; not on `main`. | The compatibility study the register says gates the pins, evaluating sentence-transformers 6.x as the real upgrade direction and re-checking chromadb advisories if the pin moves. | NOT RUN | NONE | NOT RUN |
| EVG-05D | **Risk acceptance.** Existing owner decisions are ACC-04 (REGISTER-ONLY). Recommended (independent assessment, not an owner decision): treat #5–#7 as re-detections of #1–#3 under the same boundary, preserve every alert record, dismiss none yet. | Counts: 3 unique chromadb advisories (6 alert instances) + 1 sentence-transformers advisory = 7 alerts. An embedded-only boundary is not a fix. | An owner disposition per alert as an `ACCEPTED RISK` record with the §1.5 fields (scope, compensating controls, owner, dates, reopen events); any GitHub dismissal is the owner's action. | NOT RUN | NONE | NOT RUN |
| EVG-06 | **Candidate and merged PR/branch review.** Inventories in C1b and C3; no diff reviewed except files named there. A merged PR is not verification. | See C1b, C3, `EV-24`. | `IR` of each against an immutable head SHA; record head SHA, merge SHA if applicable, tested SHA and reviewer disposition. | NOT RUN | NONE | NOT RUN |
| EVG-07 | CTX-AUTH-001b live status. | **REGISTER-ONLY**. | Trace the live path and state the finding. | NOT RUN | NONE | NOT RUN |
| EVG-08 | Retry-after-cancel (DEF-02). | Executed reproduction at `cc446f8` using the repo's own probe (author-run, single environment, faked provider stream): `EV-06`. | Independent re-run at the candidate SHA for DEF-02's `IR`, with the reviewer recording the exact revision, environment, commands and inputs used (reading `EV-06` is not a re-run); real-provider termination is a separate claim. | REPRODUCED | PROVISIONAL | INCONCLUSIVE (independent re-run pending) |
| EVG-09 | **Revalidation coverage:** rows not re-reproduced at `cc446f8` (DEF-03, 04, 06, 11, 12, 13, 14; DEF-10 authorization) remain stage-2 only. | C1a. | Stage-3 reproduction or an explicit statement that none is possible. | NOT RUN | NONE | NOT RUN |


## C3. PR inventory (GitHub API, first read 2026-11-28T00:52Z; re-confirmed 2026-11-28T21:02Z — same 14 open PRs and head SHAs) and unreviewed branches without a PR

14 open PRs counted. A snapshot, not an ownership register; every row is `IR`-outstanding.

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

**Branches without a PR that bear on rows** (`EV-24`; none reviewed for correctness): `fix/freeze-stream-retention-identity` @ `e872e09` (8 commits, 47 files, authored under the `N4Z` identity, final commit co-authored by Copilot, merge base `2ebf76a` older than `main`; mixes freeze-row changes with web-egress hardening and dependency changes — against the project rule not to combine unrelated changes); `study/cancellation-contract-final-gap-oct2026-r2` and `…-r3`; `audit/freeze-remediation-batch0-oct2026`; `fix/ci-gate-r1-structured-report-oct2026`; `fix/ci-gate-r1a-hardening-oct2026`; `follow-up/fz02-b2d-latent-token-cancellation-oct2026`; `tmp/b03-ci-remediation-handoff-20261112` and the `integration/b03-*` branches.


**Base staleness (computed from Git against `main` @ `cc446f87e72d5f8277da3c293a88ee79a7e872bd`; PR heads read from the remote at 2026-11-29T16:26Z by the sandbox clock (which may differ from the repository's own timestamps); a snapshot, not a permanent property of the PR; file-name overlap is not proof of conflict or of behavioural equivalence).** #91: head `68cc469a900adf6c00026c1b8c17f6ec52be00a9`, merge base `f13bfdefcdd197ed1f966de0b1f93037a4168af4`, PR 90 ahead, `main` 190 ahead of the merge base; #102: head `74e6f0d6db1d3e68588e03ad3ee986fe1b088a84`, merge base `16d663ac8449965f774033da46d5063506a772a7`, PR 7 ahead, `main` 131 ahead of the merge base; #114: head `d96e644573266bdfc6006a8cdfd53661041b078e`, merge base `ef1351ffbb011cdfe8f10bb03f8454752f5f9250`, PR 1 ahead, `main` 7 ahead of the merge base; #112: head `d1ebecf3dcf38db682c0c92ffe928a63c064f44a`, merge base `cc446f87e72d5f8277da3c293a88ee79a7e872bd`, PR 16 ahead, `main` 0 ahead of the merge base. For #91, #102 and #114 the only file changed on both sides since the merge base is `KNOWN_ISSUES.md`; #112 has no overlap and is based on `main`, and its remote head now differs from the `990a0b76` recorded in the rows above. A PR reviewed against its own base is evidence about the freeze baseline only if it is revalidated against it or shown equivalent. Reproduce: `git merge-base <main> refs/pull/N/head`; `git rev-list --count <merge-base>..<ref>`; `git diff --name-only <merge-base> <ref>` for each side.

## C4. Search scope behind the "absence" findings

An absence claim is weaker than a presence claim. Scope used, and what would strengthen each:

| Claim | Scope searched | Would be stronger with |
|---|---|---|
| No eviction/removal of `ExecutionRegistry` entries (DEF-05) | Class method list read in full (`core/runtime/execution_graph.py`); repo-wide Python grep (`core`, `interface`, `scripts`) for `_graphs` / `execution_registry` lines containing `pop(`, `del `, `.clear(`, `remove`, `evict`, `expire`, `ttl` returned **no matches** | An AST-based reference analysis, plus the executed bound measurement |
| No `EventStore` retention (DEF-06) | Grep of `core/events/` and `interface/` for `retention`, `prune`, `compact`, `VACUUM`, `DELETE FROM`, `expire`, `ttl` returned no relevant matches (only unrelated throttling in `interface/auth.py`) | A measured growth run; review of operational scripts outside these paths |
| No instance lock (DEF-12) | Grep of all of `core/workflow/` for `Lock`, `Semaphore`, `_claim`, `in_flight`, `inflight`, `instance_lock` returned **no matches** | A concurrency test that attempts the double `execute()`/`resume()` |
| No identity on `CapabilityResult` (DEF-04) | Class body read (about 14 lines after the declaration) | Full-field read and an executed end-to-end trace |
| Production `evaluate_action()` call sites (DEF-13, diagnostic) | AST scan (an `ast.Call` on an attribute named `evaluate_action`, the same rule as DRIFT-10) over every `.py` under `core/`, `interface/`, `scripts/`, `modules/` at `cc446f8`, excluding tests: **7 executable calls in 5 production files** (`core/cognitive/compiler.py:388`, `core/cognitive/learning.py:668`, `core/memory/unified_memory.py:471,775,896`, `core/orchestrator.py:241`, `core/workers/base.py:246`); 2 more in the diagnostic harness `scripts/integration_check.py:119,127` (not production). Textual matches that are not calls (docstrings, comments, strings): `core/governance/governance_kernel.py:295` (a usage example), `core/cognitive/compiler.py:296`, `core/cognitive/learning.py:448`, `core/sandbox/admission.py:8`, `core/workers/base.py:18,207`, `scripts/check_drift.py`, `scripts/integration_check.py:22`. Complete only for statically discoverable direct references under this method and revision | A search that also covers aliases, wrappers, reflective and dynamic invocation; classification of each call (governed / exempt / remediate) if the owner makes the wider inventory a condition |
| Branch-level candidates (all rows) | 12 named branches examined by diffstat, ADR header, commit subjects or stored artifacts (`EV-24`); 139 remote branches exist | A complete per-branch review for each row's candidate; absence of a candidate for a row is **not** established by this survey |

---

# Part D — Freeze-disposition index

An authoritative **index**: every freeze-relevant `DEF`, `EVG` and `DEC` row appears exactly once, with its freeze consequence and a pointer to its detailed record. **Scope exclusions (stated, not silent):** `ACC` authority records are not risks; `DOC` rows are reconciliation preconditions for a verdict, not risks (a verdict needs the registers to match the source); `E` errata are corrections. **No row is `MUST FIX` or `ACCEPTED RISK`** — those are owner dispositions and none is recorded. Severity is left unassigned (part of DEC-04). `OPEN RISK` follows the §1.5 rule: it **blocks any freeze verdict** until dispositioned.

| ID | Kind | Freeze disposition | Known exposure and freeze consequence | Detail |
|---|---|---|---|---|
| DEF-01 | DEF | `OPEN RISK` | `/query` reports success on workflow failure (reproduced at the API layer). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-02 | DEF | `OPEN RISK` | Cancelled work can be retried (reproduced, faked provider). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-03 | DEF | `OPEN RISK` | Two outcome classes pinned as success without owner approval. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-04 | DEF | `OPEN RISK` | Identity discontinuity weakens replay and audit joins. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-05 | DEF | `OPEN RISK` | An **authenticated** client can grow server memory (reproduced: +500 entries / 500 requests). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-06 | DEF | `OPEN RISK` | Unbounded EventStream growth (register: ~13.4 kB/request, REGISTER-ONLY). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-07 | DEF | `OPEN RISK` | CI gate misidentifies `" - "` IDs; hand-truncated allowlist entry yields a false green (reproduced); none present on `main`. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-08 | DEF | `OPEN RISK` | Verification runs rewrite tracked config, including `bootstrap_model` (reproduced at both SHAs). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-09 | DEF | `OPEN RISK` | Importing the app opens a tracked SQLite database; bytes change by process exit (reproduced at both SHAs). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-10 | DEF | `OPEN RISK` | One shared bearer credential (STATIC) reaches every mutating route; durable audit not on `main`. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-11 | DEF | `OPEN RISK` | Dormant behind a flag; register severity Low. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-12 | DEF | `OPEN RISK` | Concurrent execute/resume on one instance possible (STATIC). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-13 | DEF | `OPEN RISK` | DRIFT-10 checks `intent.py` and `planner.py`, which contain no `evaluate_action()` calls; the cognitive call sites `compiler.py` and `learning.py` are unchecked (CONFIRMED by DRIFT-10's own AST rule). Their justifications differ: `compiler.py` is the compilation governance boundary (DRIFT-10's own description); `learning.py` is described as architecturally correct in the project register's DEBT-014 row (REGISTER-ONLY), which rates this item Low. Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-14 | DEF | `DEFERRED` | Parser-acceptance hardening deferred (REGISTER-ONLY). Deferral does not by itself permit a freeze; needs an explicit owner choice (DEC-07) | B1, C1a–c |
| DEF-15 | DEF | `OPEN RISK` | CI skips the sandbox backend module (reported + stored hosted evidence). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| DEF-16 | DEF | `OPEN RISK` | Graph budget not enforced until the router's own deadline (reproduced). Blocks any freeze verdict until dispositioned (§1.5) | B1, C1a–c |
| EVG-01 | EVG | `OPEN RISK` | Sandbox-backend execution in CI unestablished. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-02 | EVG | `OPEN RISK` | SSE authentication evidence partial. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-03 | EVG | `OPEN RISK` | Proxy / forwarded-header evidence partial. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-04 | EVG | `OPEN RISK` | FZ-05b growth not re-measured. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-05A | EVG | `OPEN RISK` | Server-side ChromaDB flaws; embedded-only boundary recorded (REGISTER-ONLY); no fix exists. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-05B | EVG | `OPEN RISK` | Local-path trust bypass if untrusted parties can write the working directory. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-05C | EVG | `OPEN RISK` | Upgrade path (sentence-transformers 6.x; chromadb 1.x scope) not studied. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-05D | EVG | `OPEN RISK` | No accepted-risk record for the seven alerts. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-06 | EVG | `OPEN RISK` | No candidate or merged PR/branch independently reviewed. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-07 | EVG | `OPEN RISK` | CTX-AUTH-001b live status unverified. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| EVG-08 | EVG | `NOT APPLICABLE` (the gap is the independent re-run, tracked under DEF-02) | Reproduction obtained (author-run); independent re-run pending | C2 |
| EVG-09 | EVG | `OPEN RISK` | Rows without a stage-3 reproduction at `cc446f8`. Blocks any freeze verdict until dispositioned (§1.5) | C2 |
| DEC-01 | DEC | `OPEN RISK` | Blocks DEF-06 and DEF-10's audit store; partly DEF-05. An open decision blocks the dependent rows' disposition | A2 |
| DEC-02 | DEC | `OPEN RISK` | Blocks DEF-03; informs DEF-01. An open decision blocks the dependent rows' disposition | A2 |
| DEC-03 | DEC | `OPEN RISK` | Blocks DEF-07's policy. An open decision blocks the dependent rows' disposition | A2 |
| DEC-04 | DEC | `OPEN RISK` | **Blocks the freeze verdict itself** (verdict model, criteria, invalidation). An open decision blocks the dependent rows' disposition | A2 |
| DEC-05 | DEC | `OPEN RISK` | Blocks DEF-10 authorization. An open decision blocks the dependent rows' disposition | A2 |
| DEC-06 | DEC | `OPEN RISK` | Blocks DEF-08, DEF-09. An open decision blocks the dependent rows' disposition | A2 |
| DEC-07 | DEC | `OPEN RISK` | Blocks DEF-14's freeze disposition. An open decision blocks the dependent rows' disposition | A2 |
| DEC-08 | DEC | `OPEN RISK` | Blocks DEF-04. An open decision blocks the dependent rows' disposition | A2 |
| DEC-09 | DEC | `OPEN RISK` | Blocks DEF-15 and EVG-01's evidence form. An open decision blocks the dependent rows' disposition | A2 |
| DEC-10 | DEC | `OPEN RISK` | Blocks DEF-02, DEF-16. An open decision blocks the dependent rows' disposition | A2 |
| DEC-11 | DEC | `OPEN RISK` | Blocks DEF-16. An open decision blocks the dependent rows' disposition | A2 |
| DEC-12 | DEC | `OPEN RISK` | Blocks DEF-10 authorization scope and DEF-12. An open decision blocks the dependent rows' disposition | A2 |


**Accepted-risk record (template):** affected feature or deployment boundary · risk description · impact and likelihood · compensating controls · accountable owner · acceptance date · expiry or reassessment date · reopen events. A record missing any field is not an acceptance.

**Verdict model:** settled by DEC-04. Until then no verdict is eligible, and a verdict obtained for one `main` SHA is not portable to a later one.

---

## E1. Logical constraints (not an authorization to proceed)

- **Policy dependencies (`P`)** are in the Relationships column of B1 and point into Part A. DEC-01 governs DEF-06 and DEF-10's audit store (PR #112 appends to the EventStream) and, in part, DEF-05.
- **Coordination order (`C`):** the project's own freeze register sequences FZ-01 → FZ-06 → FZ-05a. This review established **no technical reason** that DEF-05 needs DEF-01 or DEF-04 first.
- **Provisional-evidence rule and epoch:** §1.6. A closure claim relying on CI or the full suite is provisional until DEF-07, DEF-08, DEF-09 and DEF-15 are independently verified for the relied-on outcome class, **and** a new qualifying run exists against the exact target.
- DEC-04 gates the freeze verdict, not the defect work. No row closes on another row's closure, a passing regression alone, or a register edit.
- The independent assessment proposed an 11-step order placing verification-integrity work (DEF-07, DEF-08/09) at positions 6–7; this register records that as an open difference for the owner.

## E2. Reproduction notes

Scripts stored with the evidence: `scripts/r1_gate_probe.py`, `api_auth_probe.py`, `debt012b_import_attribution.py`, `fz01_query_success_probe.py`, `fz05a_registry_growth_probe.py` (SHA-256 in the manifest). Not stored: the write-spy pytest plugin behind `EV-03` (so it is not re-runnable as is), the upstream #105 probe script (referenced by branch and path), and the raw full-suite logs (summaries only). `EV-23` reached the repo through a user-supplied bundle; this review did not download it from GitHub. `EV-10` is reported, not retrieved.

## E3. Open questions

1. Does DEC-06 resolve as one workstream or two now that both writers are attributed?
2. Which code writes `config/settings.toml` outside any test body (`<between tests>`, EV-03)?
3. Is `fix/freeze-stream-retention-identity` intended to supersede rows here, to be split into focused PRs, or abandoned? Is its retention ADR (status "Implemented in this remediation") an owner decision or an implementation proposal?
4. What evidence form satisfies EVG-01 (DEC-09)? Hosted runs skip the module; the author-run result is provisional.
5. Does DEF-07's suite-shrink item cover unexpected skips (DEF-15), and does the B03 workstream already supply the control (its skip assertion reportedly covers only Docker-related skips)?
6. How does DEBT-046 (PR #121) relate to DEF-11 and to DEF-01's failure classification?
7. Should this register be split into four files (decision, remediation, evidence, freeze disposition)?
8. Where do the R-1 corrective programme's authorization-request documents live (not found on any remote branch by file name)?
9. Which of the three `ADR-KERNEL-10` drafts keeps the number?
10. Is the branch's non-propagating, non-retrying cancellation behaviour intended, given the PROPOSED ADR's Option A? (DEC-10)
11. Should the five branch-caused test mismatches be fixed on the branch, or is the branch to be split before any PR?
12. Does DEF-13 stay as DEBT-014 is written (extend DRIFT-10 to `learning.py` with a machine-enforced exception for exactly the `validation_gate()` call; the project register rates it Low), or become a repository-wide call-site registry (the diagnostic inventory in C4)?

## E4. Post-baseline movement and comparison

`origin/main` is `cc446f87` at this revision (merge of PR #119). Since the `fbe1ebd` finding baseline, PR #117 and PR #119 merged. Stage-2 note: `fbe1ebd..cc446f8` does not touch `interface/`, `core/workers`, `core/capabilities`, `core/runtime`, `core/events`, `core/workflow`, `core/context.py`, `scripts/ci_test_gate.py`, `scripts/check_drift.py` or `config/`; `core/orchestrator.py` changed. **This is not revalidation** (§1.7, E-19); stage-3 results are in C1a. Newer-than-`cc446f8` activity: PR #112's head moved; #118, #120, #121 appeared.

## E5. Transfer note

- Branch: `docs/freeze-blocker-debt-review-nov2026`. Tip **before** this revision's commit: `46ee2f4796` (Revision 2). A document cannot contain its own commit hash; the Revision 3 commit is the next commit on the branch (`git log -- "docs/Bugs Hunt & fix reports/FREEZE_REMEDIATION_REGISTER_NOV2026.md"`).
- Comparison against `origin/main` @ `cc446f87` at 2026-11-28T21:02Z: behind 5, ahead 8 commits before the Revision 3 commit. Deliberately not synchronized with `main` (no history rewrite, no merge) pending an explicitly authorized reconciliation.
- This branch changes documentation and evidence files only; no code, test, project-register, configuration or policy file. Nothing is merged to `main`.
