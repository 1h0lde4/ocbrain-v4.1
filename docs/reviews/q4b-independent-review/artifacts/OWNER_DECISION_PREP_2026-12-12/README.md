# Preparation of the deferred items 2 to 8 (2026-12-12)

**Status: DRAFTS AND PROPOSALS. Nothing in this package is accepted, decided, posted, opened or applied.** Review disposition stays **OPEN, NO PASS**.
It contains text for the owner to accept, edit or reject. The only actions taken to prepare it were reads: repository queries, and one read-only GitHub API call
(the open Dependabot alerts, using the owner's token for that call only). No pull request was opened, no alert was dismissed, no issue was commented on, and no Doc was edited.
Every repository fact below is re-derivable with `analysis/check_facts.py` (read-only; exit 0 only if 17 of 17 checks pass).

Numbering follows the suggestion list in the chat (item 1, token rotation, was dropped by the owner and is not addressed here).

## 2. The two Q4-b brief cards, and a ledger entry

**What the cards are.** Two suggestions laid in the Q4-b brief Doc on 2026-11-26 (text: `ME_OWNER_STATEMENTS_2026-11-26/PROPOSED_Q4B_BRIEF_SUPERSESSION_TEXT.md`): `sg_4lwowi9hh0`, a banner saying the D1 and D2 statements in sections 13, 15, 16, 17 and 22 are superseded by a record at the end; and `sg_eyk5zk5x3t`, a new section 23 with that record. Neither changes any existing text.

**Checklist: accept both only if every item holds.**

| # | Check | Result when this was prepared |
|---|---|---|
| C1 | The banner says the text above is left unchanged as the revision 3 record (platform revision 19) | matches the proposed text |
| C2 | Section 23 cites the owner's answers RD1 and RD2 (2026-11-23) as its sources | matches `OWNER_STATEMENTS.md` (RD1: FZ-D1 option (a); RD2: FZ-D2 option (i)) |
| C3 | Section 23.1 keeps three decisions distinct: FZ-D1 (a); FZ-D2 (i) for stalled and hard-deadline outcomes only, with `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` unaccepted; and the Verification D2 | matches the proposed text |
| C4 | **NEW, fix before accepting.** The FZ-D1 row says "FZ-01 stays OPEN: the structured result channel is not implemented or verified". That was true on 2026-11-26. FZ-01 increment 1 now exists on branch `fix/fz-01-orchestrator-result-channel-dec2026` (pushed 2026-12-12, not merged, not independently verified). | stale as soon as that branch merges |
| C5 | Both are accepted in the Doc's suggestion mode so history text is untouched | n/a (an action for the owner) |
| C6 | After acceptance, a new service-side export of the brief is recorded as a snapshot (never retyped) | see item 7 |

**Proposed replacement for the FZ-D1 row's status cell (C4):** "ACCEPTED (dated Oct 16, 2026; on `main` since 2026-11-20). FZ-01 stays OPEN. On 2026-11-26 the structured result channel was not implemented; increment 1 has since been implemented on a branch and is neither merged nor independently verified (current status: `KNOWN_ISSUES.md`)." The date qualifier keeps the section from going stale again.

**Proposed ledger entry** (for Q4 brief section 10.3, which by RD3 lists candidate decisions and accepts none). It adds a reference block and changes no candidate's status:

> **Decisions recorded elsewhere and referenced here (proposed 2026-12-12; owner to accept).** FZ-D1 option (a), accepted by the owner on Oct 16, 2026: keep the public `handle() -> str` and add a structured internal result consumed by the API; authoritative text in `KNOWN_ISSUES.md` on `main` (PR #83, merge `f9e49dd`). FZ-D2 option (i), accepted by the owner on Oct 16, 2026 for stalled and hard-deadline outcomes only; `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` remain unaccepted; same source. These are not candidates of this ledger, and this entry changes the status of none of them. The owner's confirmations: RD1 and RD2, `ME_OWNER_STATEMENTS_2026-11-23_24/OWNER_STATEMENTS.md`.

The FZ-01 follow-up decisions R1 to R6 stay in the FZ-01 note (`docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md` on the FZ-01 branch); they are not Q4 ledger candidates and are deliberately not copied here.

## 3. AZ3: request text for a content-level search (MI-01, MI-02, MI-03)

Matrix definitions (snapshot 3): **AZ3** "A content-level repository search for the probe outputs and diff output (beyond the file-name scan already done)", currently *Not authorized*. **MI-01** probe outputs (the sender's README says P1 to P6 were produced on `f13bfde`, re-run on `4a4783c` P1 to P8, and P9 on `4a4783c` only). **MI-02** diff output for `4a4783c` and `f13bfde`. **MI-03** original captures for revision-1 preservation.

**Draft authorization (for the owner to issue or edit):** "Authorize AZ3: a read-only, content-level search of the sources below for MI-01, MI-02 and MI-03. No file, branch, PR, issue or Doc may be created, changed or posted as part of it; results are recorded as a new package."

**Sources and method (all read-only):**

1. Every branch, tag and PR head of `1h0lde4/ocbrain-v4.1`: search blob contents (not file names) with the markers below.
2. Issue comments, PR comments and review comments, gists and releases of the same account (API reads with the owner's token per call).
3. Actions artifacts and run logs still retained for runs on `4a4783c` and `f13bfde` (the two raw artifact archives and the two run-level logs are already recovered; look for others).
4. Claude Docs revision history of the three source Docs (`atRev` reads), for MI-03 only.

**Markers** (the keys the original probe scripts emit; derived from `probe_main*.py` inside the recovered `I002` archive, each script prints one JSON object): `P1_failure_counter_delta_per_invoke`, `P2_error_branch`, `P2_evaluator_tool_success_rate`, `P3_retry`, `P4_unknown_worker`, `P5_asyncio_cancel`, `P3b_distinct_task_ids_in_worker_events`, `P3b_worker_event_count`, `P5b_worker.cancelled_events`, `P7_hard_deadline_1s_worker_3s_no_poll`, `P8_event_store_outage_by_emitter`, `Sleeper_asyncio_cancelled`, `stats_delta`. For MI-02, a unified diff between the two commits (search for `diff --git` hunks naming `core/workflow` and `core/runtime`).

**Stop rule and output.** Stop when every source above has been searched. Output: for each hit, the ref, path and SHA-256 of the exact bytes; or an explicit "nothing found" with the coverage actually achieved (which refs, how many comments, which date range). A diff regenerated from git for two immutable commits is derived, not original, and must be labelled so (matrix MI-02). **Limit:** content never uploaded anywhere cannot be found this way.

**If nothing is found, one message to the original author** (draft): "For the Q4-b audit I have your five probe scripts and README, but not the outputs they produced (P1 to P6 on f13bfde, P1 to P8 on 4a4783c, P9 on 4a4783c) or the diff output between those two commits. If you still have them, please send the files unmodified; if you do not, a one-line statement that they are gone is enough."

## 4. Draft pull-request texts (nothing opened; matrix AZ4 and AZ5 stay unauthorized)

### 4a. Review/evidence branch `docs/q4b-independent-review-evidence-nov2026`

Recommendation: do not merge it. It carries a root `handoff.md` (other branches carry their own, which would collide) and 17 evidence packages (counting the one that holds these drafts). If visibility is wanted, a draft PR is enough; it would run CI on a documentation-only change.

> **Title:** [DO NOT MERGE] Q4-b independent review: evidence archive
> **Body:** Documentation only. This branch archives the independent review of the Q4-b brief: the missing-evidence recovery batches, the reconciliation matrix snapshots, the owner statements, and the executed verification packages (AZ1 six-file run, R01/R02, R02-R06, AZ2/R07). Review disposition: OPEN, NO PASS; nothing here accepts or closes a finding. Start with `handoff.md`, then `docs/reviews/q4b-independent-review/artifacts/` (each package has a `SHA256SUMS.txt` and, where it records a run, a verification script with an expected check count). As of its last merge of `main`, it differs from `main` only under `docs/reviews/q4b-independent-review/` and in the root `handoff.md` (`analysis/check_facts.py`, check F17, re-verifies this). **Please close this PR rather than merge it**; it exists for visibility.

### 4b. FZ-01 branch `fix/fz-01-orchestrator-result-channel-dec2026` (pushed 2026-12-12; **opened as draft PR #146 on 2026-12-15 using this text**, with the evidence bullets updated there)

Opening a PR to `main` is what runs CI on Python 3.11 and 3.12. It was done at the owner's choice on 2026-12-15 and CI (run 49504053850) concluded success; the logs were not readable from the sandbox.

> **Title:** fix(fz-01): structured result channel for Orchestrator.handle(), increment 1 (FZ-D1 option (a))
> **Summary.** Implements the owner decision FZ-D1 option (a): `handle() -> str` is unchanged and a structured internal result (`OrchestratorResult`, `Orchestrator.handle_result()`) is consumed by `POST /query`. Before: on the K4.2 branch a failed workflow still produced `outcome: "success"` and `POST /query` returned HTTP 200 `success: true` with an empty answer. After: a workflow failure or a contained exception is a classified failure (`query_failed` event, `success: false` from `/query`, opaque `meta.error_id`); a failed run no longer stores an interaction record, context entry or shadow-learning call; shadow learning is a best-effort hook.
> **Not decided here (deferred by construction, owner decisions):** R1 governance/planner/compilation/clarification/unclassified paths; R2 DEBT-020 constraint misses; R3 streaming and `/brain/v2/query`; R4 HTTP status for failures; R5 what `handle()` returns after a K4.2 failure (unchanged today); R6 the public error vocabulary (only the existing `internal_error` and wording are published). Pinned by tests, not endorsed.
> **Evidence (author-reported):** 29 new tests; mutation check 16 of 16 detected; full suite 8 failed / 3195 passed vs 9 failed / 3164 passed on untouched `main` `4fb2de7` (the 8 are sandbox-namespace tests that fail on `main` in that environment). Python 3.11, CI and real provider behaviour not yet verified.
> **Review notes.** Three commits plus a history-preserving merge of `main`; `core/orchestrator.py` is CRLF in the index and stays CRLF. Design, impact analysis, rollback and the R1 to R6 table: `docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md`. **FZ-01 remains OPEN.**

## 5. Runbook: re-run the RV-A/B probes once issue #105 stage C-c lands

**Why wait.** PR #128 (C-a, merge `5642362`) is inert until `Worker.execute()` propagates cancellation (stage C-c, per its commit message); a re-run before then mostly shows no change.

**Trigger.** Stage C-c merged to `main` (check the issue and `git log origin/main`), or the owner asks earlier.

**Needs authorization** (execution of code; the AZ2 authorization covered the five HTTP findings only): a decision to widen AZ2 to the RV-A/B findings, which touch #105, owned elsewhere. Do not write competing cancellation tests.

**Steps.**

1. Probes: the eight in the r9.1 bundle's cross-baseline comparison: `probe_main`, `probe_main2` to `probe_main5` (from the recovered `I002` archive) and `rev_probe_a2`, `rev_probe_b`, `rev_probe_c` (r9.1 bundle). Recorded outputs for `16d663a`, `ed3d141` and `2491ae4` are in the bundle (`baseline_outputs/`), with `compare_baselines.py` and its normalisation (drop `raised_at`, mask UUIDs and bare 8-hex tokens, round floats).
2. Trees: `git archive` of the post-C-c `main` commit, and of `5642362` as the "C-a only" control; clean directories outside any checkout.
3. Environment: as `ME_AZ2_R07_HTTP_LAYER_MAIN_5642362_2026-12-09/environment/INSTALL_RECORD.txt` (the AZ1 pins, `pip install --no-deps`, detached; poll with `kill -0 <pid>`, never `pgrep -f`).
4. Runner: reuse `analysis/run_all.sh` from the AZ2 package with this probe list (each probe prints JSON; run from the tree root; isolated `HOME`; null-delimited tree manifests before and after).
5. **Pre-register predictions before running.** Write down, from #105's design, which probe outputs are expected to change after C-c (the cancellation rows) and which must not. Do not infer them afterwards.
6. Compare with the normalisation above; record a verification script with a fixed expected check count and false-green checks (tamper, count guard), as AZ2 did.
7. Record as a new package; no finding is reclassified without the owner's process.

## 6. The stale statement about cancellation stages

**Facts (re-derived against `origin/main` `4fb2de7`).** `KNOWN_ISSUES.md` says "**Cancellation is still not solved:** issue #105 remains OPEN and stages C-a to C-d are not started" (the Dec 4 status update). PR #128, merged as `5642362` after that update, implements C-a. `KNOWN_ISSUES.md` does not mention #128. (Later, `docs/architecture/decisions/ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` on `main` began to mention it: section 4.11 records the integration of #128 with the DEBT-028 claim as "implemented, verified locally" against `5642362`. The register is still the stale document.)

**Draft comment for issue #105 (for whoever owns it; not posted):**

> Observation from the Q4-b independent review (documentation only, no code change requested). On `main` `4fb2de7`, `KNOWN_ISSUES.md` still says stages C-a to C-d of the cancellation work are not started, but PR #128 (merge `5642362`) implements C-a: `ExecutionRuntime.invoke()` clears WorkingMemory in a `finally` before the awaited completion event, and a `CancelledError` escaping `execute()` publishes no completion event and propagates. Per its commit message, `Worker.execute()` still turns cancellation into a failed result (stage C-c), so nothing triggers yet. ADR_KERNEL_10 section 4.11 already records how #128 integrates with the instance claim, so the register is the only stale place. Suggest it be updated by the #105 owner. The review does not touch #105 and writes no cancellation tests.

**Suggested replacement sentence** for the register: "Cancellation is still not solved: issue #105 remains OPEN; stage C-a (PR #128, merge `5642362`) is on `main` and inert until C-c; the status of C-b to C-d should be confirmed by the #105 owner." (The review cannot confirm C-b to C-d from the repository alone.)

## 7. Package for the independent reviewer (AC10), and how to corroborate the Doc exports (MI-09)

**Reading order.** `handoff.md` (root); `artifacts/CONSOLIDATED_EVIDENCE_REGISTER_r9_1.md`; the matrix snapshot 3 (`ME_RECONCILIATION_MATRIX_SNAPSHOT_3_REV70_2026-11-26/`); then the executed packages below. The review's own limits must be handed over with it: all evidence is derived (produced by the reviewing session), the Doc exports' production method is only asserted (MI-09), the original probe outputs and diff output are missing (MI-01, MI-02), and CI evidence for the two original commits is full-suite-only.

| Package | What it is | Self-check |
|---|---|---|
| `ME_RECOVERY_BATCH_1`, `..._ADDENDUM_AUTH_GITHUB` | first recovery attempt and authenticated GitHub addendum | manifests (51 and 56 entries) |
| `ME_RECOVERY_BATCH_2_INTAKE_2026-11-18` | owner uploads I001 to I004, snapshots-branch verification | `verify/verify_intake.py` |
| `ME_RECOVERY_BATCH_3_LOGS_INTAKE_2026-11-20` | run-level CI logs I005 to I007 | `verify/` script (33 checks) |
| `ME_RECOVERY_BATCH_4_FILES_ZIP_2026-11-26` | the original `files.zip` | `verify_files_zip.py` (16 checks) |
| `ME_AZ1_SIX_FILE_RUN_2026-11-24` | the six-file run on both commits (170 passed each) | `summarize_az1.py` (22 checks) |
| `ME_RECONCILIATION_MATRIX_*` (three snapshots), `ME_OWNER_STATEMENTS_*` (two) | the matrix and the owner's statements | package checksums |
| `ME_R01_R02_...`, `ME_R02_R06_...` | read-only analysis of the HTTP-layer findings against `main` | `r02_r06_checks.py` (23 checks) |
| `ME_AZ2_R07_HTTP_LAYER_MAIN_5642362_2026-12-09` | executed probes of the five HTTP-layer findings | `verify_r07.py` (34 checks) |
| `GITHUB_GOVERNANCE_SNAPSHOT_2026-11-13`, `ME_INTAKE_TOOLKIT` | governance snapshot; intake tooling | checksums |

Every package has a `SHA256SUMS.txt`; run each from the directory its paths are relative to (Batch 1 and its addendum are relative to the package root, with the list in `manifests/`).

**Questions for the reviewer to answer** (AC10 asks for explicit acceptance, with limitations kept visible): Do the recorded observations support the stated statuses for the five HTTP-layer findings? Is "derived, not independent" evidence acceptable for each use made of it? Which limitation, if any, blocks acceptance?

**MI-09 procedure.** The three source Docs' exports are on branch `docs/verification-3cb-evidence-snapshots-nov2026` (commit `3146c647a4ba6af186f6c3931fe2cdb840054865`) with that branch's `SHA256SUMS`. (1) In a session that can see the Docs, export each Doc at the platform revision recorded in the snapshot manifest (revision 19 for the brief, 28 for the pack, 13 for the Q4 brief). (2) Compute SHA-256 over the exported bytes without any re-encoding. (3) Compare with the committed hashes. Equal bytes at the same revision corroborate the production method; a difference is recorded as a difference, not as a conclusion. Exports of later revisions will legitimately differ. After the owner decides the two brief cards, record a new brief snapshot the same way.

## 8. Dependabot triage (7 open alerts = 4 advisories on 2 packages)

Data: `data/dependabot_open_alerts_2026-12-12.tsv` (read-only API call, 2026-12-12). Each advisory is reported twice, for `requirements.txt` and `pyproject.toml`. All 7 are scope `runtime`.

| Advisory | Package | Severity | What it affects | Patched version | Applies to OCBrain's usage? |
|---|---|---|---|---|---|
| GHSA-36p7-vc44-83pf | chromadb | critical | an authenticated user with `UPDATE_COLLECTION` can run code through the **server** endpoint `/api/v2/tenants/.../collections/{id}` with `trust_remote_code` | none | Probably not as described: production code only builds the embedded `chromadb.PersistentClient` (`modules/base.py`); there is no HTTP client, server or auth configuration. Not tested. |
| GHSA-2wm9-hf6c-p5cr | chromadb | high (8.8) | any authenticated user can read, write, update or delete another **tenant's** collection | none | Same reasoning (multi-tenant server authorization) |
| GHSA-xph7-9rjv-w5fr | chromadb | high (8.8) | `SimpleRBACAuthorizationProvider` ignores which tenant, database or collection a permission applies to | none | Same reasoning |
| GHSA-jhr6-gm9c-rqjv | sentence-transformers | critical (9.8) | loading a model **from a local path** runs custom code from that directory even with `trust_remote_code=False` | 5.6.0 | Low: models are loaded by hub name (`all-MiniLM-L6-v2`); no local path and no `trust_remote_code` appear in production code. Exposure needs an attacker who can write the model directory or cache. |

**Pins.** `chromadb==0.5.3` and `sentence-transformers>=3.0.0,<4.0`, in both `requirements.txt` and `pyproject.toml` (a test, `tests/test_chromadb_pin_agreement.py`, keeps the two in step). The only fix for the sentence-transformers advisory (5.6.0) is outside the `<4.0` pin, so it is a major-version change, not a bump.

**Proposed actions (all owner decisions; none taken):**

1. **chromadb:** do not bump (no patched version exists). Record that the advisories concern the Chroma server/multi-tenant API and that OCBrain uses only the embedded client; re-open if a Chroma server or Docker deployment is ever introduced. Dismissing the alerts in GitHub (reason: vulnerable code not used) is the owner's call.
2. **sentence-transformers:** open a separate packet to evaluate the 5.x line (embedding compatibility with stored vectors, the pin, the test suite); meanwhile document that the model cache and any model directory must not be writable by untrusted parties.
3. **Record the decision** in `KNOWN_ISSUES.md` as a dependency-advisory entry so it is auditable (text to be drafted once the owner picks the dismissal reasons).
4. Keep this work off the review and FZ-01 branches.

**Not verified:** that the embedded client is unaffected in practice (no test or exploit attempt was made); the CVSS of GHSA-36p7 is reported as 0.0 by the API.

## Re-checks after `main` moved (2026-12-13)

`main` moved while this was prepared (`4fb2de7`, `2d1b9b9`, `395131a`, then `566b770`). Two re-checks are recorded as new files; earlier records are not edited.

| Record | Result | How to read it |
|---|---|---|
| `recorded/R02_LOCATOR_AFTER_MAIN_566b770.txt` | the unchanged `analyze_r02.py`, base `2491ae4` to head `566b770`: 8 of 8 located rows UNCHANGED (`interface/api.py` has 6 changed hunks and `core/orchestrator.py` 5, none overlapping the located lines) | the preliminary conclusion of the R01/R02 package (the located code behind the five HTTP-layer findings is unchanged) extends to `566b770`. Still preliminary and still no disposition. |
| `recorded/R02_R06_CHECKS_AFTER_MAIN_566b770_INFORMATIONAL.txt` | the earlier R02-R06 script gives 20 of 23; C05, C06 and C22 now fail | expected signals, not errors. C05 and C06: code changed on `main` since `9e50e37` (DEBT-025 auth, DEBT-028 workflow claims, DEBT-008 EventStream and others). C22: `ADR_KERNEL_10` now mentions #128. The R02-R06 results stay valid for `5642362` and were not re-executed. |

**Open point for the owner:** the AZ2 observations (package 2026-12-09) are for `5642362`. Code has changed on `main` since (auth, claims, EventStream), so refreshing AZ2 on current `main` before the independent review would be a new execution needing its own authorization. The R02 locator result above is evidence that the located code did not move, not a substitute for re-running behaviour.

## Files

`analysis/check_facts.py` (read-only fact check, 17 checks), `data/dependabot_open_alerts_2026-12-12.tsv`, `recorded/CHECK_FACTS_OUTPUT.txt` (run at `main` `2d1b9b9`), `recorded/CHECK_FACTS_OUTPUT_AFTER_MAIN_395131a.txt` (the same 17 checks after `main` moved to `395131a`; identical verdicts), `recorded/R02_LOCATOR_AFTER_MAIN_566b770.txt`, `recorded/R02_R06_CHECKS_AFTER_MAIN_566b770_INFORMATIONAL.txt`, `recorded/CHECK_FACTS_OUTPUT_AT_PUSH.txt` (the 17 checks on the final merged state before the push), `SHA256SUMS.txt`.
