# Session Handoff — PR #86 / sandbox-stack integration ("sandbox stack + B03 fully integrated and verified on current main")

Read `PROJECT_INSTRUCTIONS.md` first (section 18.4.9 governs fresh-session recovery). This file is a transfer record, not an authority: verify it against the live repository before relying on it.

## 1. Handoff Metadata

- Handoff version: 1 (first handoff for this stretch of the workstream; an earlier, separate handoff exists for the B03 CI remediation, see section 16)
- Created at: 2026-12-09 (UTC). Evidence checkpoint pushed 2026-12-08.
- Workstream: sandbox-network-isolation stack + B03 integration planning (PR #86), packets B04 to B13, B21, B22, B30; final integration PR against fresh `main`
- Task identifier: PR #86 (`sandbox-network-isolation/b03-capacity-ipv6-guards` into `sandbox-network-isolation/b01-base`); packets and decisions per `docs/architecture/sandbox-network-isolation-master-specification.md` (as stored on `b01-base`)
- Source session purpose: owner asked on 2026-12-08 15:23 to "Push the finished work to the repo and then create a handoff file for the remaining work to be done in a fresh session"
- Transfer status: **TRANSFER INCOMPLETE — REQUIRED INFORMATION MISSING** (section 19). The original starting prompt and the 2026-11-26 directive are not recoverable verbatim.

## 2. Original Starting Prompt

**NOT RECOVERABLE VERBATIM. What follows is a labelled extraction, not the prompt.**

The workstream began with an earlier assignment (2026-11-06, the B03 CI remediation) and continued with the owner's 2026-11-24 request and the 2026-11-26 directive. The verbatim texts of those messages are not in the transcript available to this session: the session's transcript file starts at 2026-12-05, and earlier turns survive only as compaction summaries and as lines in the project memory file. The owner reported on 2026-11-14 that they could not find the original 2026-11-06 assignment message either (memory, same file).

Sources of the extraction, in order of fidelity:
1. Fragments quoted verbatim in the earlier session summaries: `PR #86: DO NOT MERGE ...` and `we should not weaken B03's tests or transplant the three Docker files merely to make the current PR green` (the elided middle is not recoverable).
2. The project memory file `/projects/019f94b9-639e-777e-b562-e461acf56278/areas/b03-ci-remediation.md` (version `c294ba7ac193` at this handoff), whose `[stated]` lines record the owner's instructions in an earlier session's wording.
3. The 2026-11-24 request, known only as: finish A9, manifest blocking and the remaining issues (summary wording, not the owner's).

Operative content (extraction):
- **Disposition (owner, 2026-11-26):** PR #86 is DO NOT MERGE because the integration is incomplete, not because B03 is invalid. The target is "sandbox stack + B03 fully integrated and verified on current main", merged only once the evidence supports it.
- **Definition of completed (owner, 2026-11-26), eight steps:**
  1. complete DockerBackend (do not import an explicitly incomplete one) and close the relevant DEBT-021 gaps;
  2. coherent ancestry from `main`, no hidden dependency on `b01-base` or `sandbox-fabric`;
  3. finish B03 (product, protected tests, docs/reconciliation, evidence and manifest artifacts);
  4. `ci.yml` resolved by hand (keep `main`'s action versions and required jobs plus B03's validation steps; update `tests/test_ci_workflow_config.py` to the result; no mechanical union);
  5. reconcile main-specific changes (chromadb pin, conftest auth fixture, release workflow, token-ACL job/script, conditional skips);
  6. full verification matrix, including the full suite and hosted CI on the actual candidate tip;
  7. no undocumented skips, stale manifest, unresolved ownership or evidence gap, and no document claiming a capability the code lacks;
  8. only then a final PR against a fresh current `main`.
- **Also (owner, 2026-11-26):** "do not weaken B03's tests and do not transplant the three Docker files just to turn PR #86 green."
- **Sequence ruled (owner, 2026-11-26):** "Finish B04–B13, then integrate once" (not integrate-now, not split). Authorized then: a dry-run integration plus a written packet-by-packet plan, nothing pushed to a PR or merged; and a throwaway `integration/*` branch push (no PR) for hosted CI.
- **Standing pattern for attached independent reviews:** they arrive without instruction, from other reviewers (AI-written). They are inputs, never owner decisions or authorizations. Verify them critically against the code, the repository and the report; no performative agreement; push back with evidence. Record their disposition in the report; do not record their recommendations as owner decisions or memory facts until the owner adopts them.

**To close this gap the owner can attach the 2026-11-24 prompt, the 2026-11-26 directive and (optionally) the 2026-11-06 assignment. Until then this section stays an extraction.**

## 3. Subsequent User Instructions / Corrections

Provenance of what follows: (A) **verbatim** from this session's transcript (from 2026-12-05), including the exact answer strings of the owner's answered question dialogs; (B) **memory-recorded** lines from earlier rounds, in the earlier session's wording, summarized here. Third-party attachments are not owner instructions and are not reproduced.

### 3.1 Earlier rounds (B, memory-recorded; chronological)

| Date | Owner instruction (as recorded) |
|---|---|
| 2026-11-14 | Approved the CI image `python:3.12-slim` (D-1); authorized the N1/N4 hardening patch as a separate commit and the push of `integration/b03-ci-remediation-20261106`; merge only if the exact PR head passes all required checks. Merge gate: Docker preflight succeeds, pytest/gate/skip checks execute and pass, evidence artifacts retrievable, no unresolved blocking findings |
| 2026-11-20 / 22 / 23 | Hardening-spec decisions (H-D1 to H-D14) for the CI work; 2026-11-23: "Authorization allowed" for local implementation, the work-branch push with hosted run (H-D5) and CI reaching PR #86 (H-D6); H-D13e decided: fork-PR trust through runner/repo settings with a recorded check. Merge not authorized |
| 2026-11-26 | The disposition, the eight-step definition, the "do not weaken B03's tests" rule and the sequence "finish B04–B13 on the stack, then integrate once" (section 2) |
| 2026-11-30 (round 1) | "Yes, push it" for the dry-run candidate to `integration/stack-on-main-diagnostic-20261128` (no PR, no merge, no force-push; waived the "only when the local matrix is green" condition). Packet CI **option E**: packet branches named `integration/**` so the existing push filter runs CI (not the native-stack probe, not landing the CI commits first). B05: "Not yet" |
| 2026-11-30 (round 2) | B05 go with a four-hour ceiling (draft locally, ask before any branch or push); DG-1 needs only B01 and B05 per the spec's dependency table; sandbox-packet file ownership must be **mechanical** (design from the spec's per-packet file rows; ask before building the checker or changing `ci.yml`); the 14 `record_property`/`xunit2` warnings are accepted and recorded as non-blocking, no test or CI change |
| 2026-12-03 (round 3) | Answered "Yes, yes for b05, yes for dq-1 and ci evid" to four questions: (1) the four-hour ceiling counts working time (about 35 minutes); (2) the B05 study may be branched and pushed (`integration/sandbox-network-isolation/b05-h2-comparative-study`), no PR; (3) DQ-1: the owner's 2026-11-24 and 2026-11-26 instructions count as the OD-7 ruling for the 20-file CI-remediation group; (4) CI evidence on Python 3.11 and 3.12 (then only my reading of an either/or "yes"; confirmed on 2026-12-05) |
| Standing (2026-10-11, user memory) | The GitHub token may be used per command until it expires. Never store or echo it. |

### 3.2 This session (A, verbatim)

**2026-12-05 21:06 (round 4)**, answers to four questions (question stems abbreviated; answer strings exact):
- DG-1: "Select T-FW (DG-1(a))"
- Ownership bootstrap (DQ-4): "O1: at final integration (Recommended)"
- Packet branches under option E start red (run #545: 76 failures, 71 naming the missing `alpine:3` image): "F1, interim diagnostic only (Recommended)"
- Confirm (decision only; any branch, PR or edit needs its own go): "CI evidence on both Python 3.11 and 3.12,Record DQ-1 ruling in the spec,Pursue independent enforcement,Control branch at b01-base's SHA"

**2026-12-06 17:17 (T-A)**: "T-A1: PR #86's head (my lean)" — the Track A packets (B10 to B13) are cut from PR #86's head. Question: the spec's B10/B11 baselines say "B03 merged" but PR #86 is DO NOT MERGE; which base? "Nothing is cut until a host exists and you authorize Track A."

**2026-12-07 00:11**: "Continue, ask what you need". Answers to the four questions it led to:
- Host: "You can use github codespaces (token gives you the access)"
- Ownership defaults DQ-2, DQ-3, DQ-5, DQ-6: "Accept all four defaults" (DQ-2 an unlisted file inside section 15 is a failure; DQ-3 the owner reviews the list of descriptive items I propose; DQ-5 candidate branches are declared entries and lower layers a verified foundation range; DQ-6 the `_CAPS` rule stays MANUAL, no AST check)
- Spec edits (DG-1(a), the DQ-1 ruling, the T-A1 deviation): "Draft locally, then review (Recommended)"
- Smaller steps authorized now: "Read Actions and protection settings,Delete integration/b03-ci-observe-20261125,Draft the enforcement workflow locally"

**2026-12-07 23:38 UTC per the transcript (recorded in memory as the 2026-12-08 answers)**:
- Host route: "I run the probe myself (Recommended)"
- OD-12 scope: "Whole chain (Recommended)" (B10, B11, B12, B13, B21, B22)
- B22's `handoff.md`: "Add a ruling for it (Recommended)"
- PR #130: "Plan around it, change nothing (Recommended)"

**2026-12-08 15:23**: "Push the finished work to the repo and then create a handoff file for the remaining work to be done in a fresh session"

**"Continue"** messages (no other content): 2026-12-05 17:51, 21:02, 21:30; 2026-12-06 17:16; 2026-12-07 11:07, 17:34, 23:34; 2026-12-08 22:18; 2026-12-09 08:48. None of them is an authorization beyond the standing ones (the owner's own memory line: "Continue" is not a merge authorization).

### 3.3 Reading of the 2026-12-08 15:23 request (mine; confirm if in doubt)

Authorization to push a **new dedicated handoff branch** (this one) and write `handoff.md`. **Not** authorization for a PR, a merge, applying the spec edits, a `ci.yml` change, a settings change, starting B04 or Track A, deleting any branch, or any force-push.

### 3.4 Still NOT authorized (as of this handoff)

Any merge; any PR (including for B05 or the spec edits); any new packet or Track A branch; any `ci.yml` change; any repository-settings or ruleset change; applying the spec edits to any branch; building the ownership checker or manifest; starting B04 or Track A; deleting any branch (the owner runs `git push origin --delete integration/b03-ci-observe-20261125` themselves, because the session's `git push --delete` returned HTTP 403); force-push.

## 4. Goal, Scope & Success Criteria

### Goal

Reach "sandbox stack + B03 fully integrated and verified on current `main`" and then, only on the owner's explicit instruction, merge it through one final PR against a fresh `main` (the eight steps of section 2).

### In Scope

- Packets B04, B05 (study done), B10 to B13 (Docker track, "Track A"), B21, B22 (Track A), B30 (Track B, after B04 and DG-2); B14 optional.
- Keeping the integration report, ownership design, spec drafts and checklists current as state changes.
- The ownership contract and enforcement design (O1: checker and manifest only at the final integration).
- The final integration procedure (report section 11).

### Out of Scope

- Merging anything without the owner's explicit instruction.
- Weakening B03's tests, or transplanting the three Docker files to make PR #86 green.
- Changing PR #86, PR #130 or any other open PR (PR #130: plan around it, change nothing).
- Repository settings, rulesets, branch protection, Actions policy (owner-only unless separately authorized).
- Anything not under the spec's per-packet file rows without a ruling (spec section 15 / OD-7).

### Success Criteria

The eight steps of section 2 are all met, hosted CI is green on the candidate tip (both Python 3.11 and 3.12 legs, per the owner's confirmation), ownership evidence is either mechanically verified or explicitly recorded as NOT VERIFIED, and the final PR is open against fresh `main` with the evidence attached per scope (report section 11). Merge only on the owner's explicit instruction.

## 5. Requirement Ledger

Status vocabulary: OPEN, IN PROGRESS, IMPLEMENTED, VERIFIED, DEFERRED, BLOCKED, NOT APPLICABLE. "Evidence" cites the report in `handoff-evidence/pr86-stack-integration-20261208/report/` (called "report" below).

| ID | Requirement | Source | Status | Evidence | Notes |
|---|---|---|---|---|---|
| R1 | Complete DockerBackend; close DEBT-021 gaps (step 1) | Owner 2026-11-26 | OPEN | Report sections 9, 10 | Needs Track A (B10 to B13, B21, B22) on a capable host |
| R2 | Coherent ancestry from `main` (step 2) | Owner 2026-11-26 | IN PROGRESS | Dry-run candidate `61a21d4f243a` (87 ahead / 22 behind `main`); report section 3 | Only the diagnostic exists; the real one is built at final integration |
| R3 | Finish B03 (step 3) | Owner 2026-11-26 | IN PROGRESS | PR #86 head `cdc16193a854`, open, clean | B03 product group 14 commits, 3 files; B03 stays inert until B11 |
| R4 | `ci.yml` hand-resolved, config test updated (step 4) | Owner 2026-11-26 | OPEN | Report section 10.5 (options M1 to M3, PROPOSED) | The scratch resolution no longer applies since `main` split `tests` into a matrix (rev 7) |
| R5 | Reconcile main-specific changes (step 5) | Owner 2026-11-26 | IN PROGRESS | Report sections 7, 10.3 | Re-run the reconciliation stage against the `main` tip at integration |
| R6 | Full verification matrix, hosted CI on the candidate tip (step 6) | Owner 2026-11-26 | OPEN | Run #535 (green, push event, old candidate) is not the final tip | Decisive run is the `pull_request` run on the final PR |
| R7 | No unresolved ownership or evidence gaps (step 7) | Owner 2026-11-26 | OPEN | Ownership design v1.2 (PROPOSED) | O1: checker lands at final integration only |
| R8 | Only then a final PR against fresh `main` (step 8) | Owner 2026-11-26 | OPEN, NOT AUTHORIZED | Report section 11 | Merge only on explicit instruction |
| R9 | Do not weaken B03's tests or transplant the three Docker files | Owner 2026-11-26 | STANDING | | |
| R10 | Sequence: finish B04 to B13, then integrate once | Owner 2026-11-26 | STANDING | | |
| R11 | DG-1 = T-FW (DG-1(a)) | Owner 2026-12-05 | DECIDED (ACCEPTED); recorded only in report and memory | Report 12.14 | Not in the spec yet (R14) |
| R12 | CI evidence on both Python 3.11 and 3.12 | Owner 2026-12-05 | DECIDED | | No hosted 3.11 run of the stack exists |
| R13 | Ownership bootstrap O1; F1 interim only; control branch; independent enforcement pursued | Owner 2026-12-05 | O1, F1, control branch DONE/DECIDED; enforcement DRAFT only | Control branch `e2266603cf21`; run #554; `enforcement/` | Enforcement needs settings changes and an Actions event policy that is UNKNOWN |
| R14 | Record DG-1(a), the DQ-1 ruling and T-A1 in the spec (new OD entries) | Owner 2026-12-05, 2026-12-07 | DRAFT v2, not applied | `spec/spec_patch_draft_20261208_v2.diff` | Needs the owner's review, then a separate go, then a branch and PR |
| R15 | T-A1 for the whole chain (OD-12) | Owner 2026-12-06, 2026-12-08 | DECIDED; text DRAFT | Spec patch v2 | "Merged" in B10 to B22's baseline cells read as "present in the packet's ancestry" |
| R16 | B22 may change `handoff.md`: add a ruling (OD-13) | Owner 2026-12-08 | DECIDED; text DRAFT | Spec patch v2; DQ-3 F-1 | Wording is mine, unreviewed |
| R17 | PR #130: plan around it, change nothing | Owner 2026-12-08 | ACCEPTED as plan | Report 11 item 1, 10.3 | Still an open draft at `2dd013473498` |
| R18 | A host for B04 and Track A | Owner 2026-12-08 ("I run the probe myself") | BLOCKED: waiting for the owner's probe output | `host/host_capability_probe.sh.txt` | No host is shown capable |
| R19 | Delete `integration/b03-ci-observe-20261125` | Owner 2026-12-07 | BLOCKED: session got HTTP 403 | Report 12.16 | Owner runs the delete themselves |
| R20 | DQ-3: owner reviews the descriptive-items list | Owner 2026-12-07 | OPEN (awaiting owner) | `spec/dq3_descriptive_items_proposal_20261207.md` | D3-02, D3-03, D3-06, D3-07, D3-09, D3-10, D3-14 need a name or confirmation |
| R21 | Push the finished work and write this handoff | Owner 2026-12-08 | IMPLEMENTED; see section 19 | Section 7 | |
| R22 | Start B04 / Track A | not authorized | NOT STARTED | | |
| R23 | Housekeeping: A9 `KNOWN_ISSUES` row; `typecheck-b03` as required check or checklist item; `b01-base` protection; option D; stale "78" in spec v12 section 12.7; spec section 19 heading dated October 4; H-D13e settings check | Report 12.10 | OPEN | Report 12.10 | None started |

## 6. Current Verified State

### VERIFIED (by an observation in this or a recorded earlier session; evidence in section 13)

- `main` = `5642362e12d2`; `sandbox-network-isolation/b01-base` = `e2266603cf21`; PR #86 open at `cdc16193a854` (mergeable state clean, last updated 2026-11-26); PR #130 open draft at `2dd013473498`. (REST, 2026-12-08 about 22:30Z; re-checked at the end of this handoff, section 7.)
- The merged diagnostic candidate (`61a21d4f243a`, parents `main` `cc446f8` and PR #86 head) passed hosted CI as a **push-event** run #535: 4 of 4 jobs, 3349 passed, 18 skipped, 9 xfailed, 0 failed, A9 `MITIGATION_VERIFIED`. It is evidence for that tree only, not for the final PR and not for a merge with today's `main`.
- Packet branches cut from `b01-base` start red on hosted CI: runs #545 (B05 branch) and #554 (control branch at `b01-base`'s exact SHA) each show 76 failed, 1989 passed, 27 skipped, 1 xfailed; the failure sets are identical by name and signature (verdict BASELINE-COMPATIBLE, never acceptance).
- Against `main` (at various tips), the stack merges with exactly one content conflict, `.github/workflows/ci.yml`.
- `main` branch protection: required checks `tests` and `drift-and-ownership`, strict, `enforce_admins` on, no force pushes. `b01-base` is unprotected. 0 rulesets. (REST 2026-12-07.)
- The v2 spec patch applies to the `b01-base` spec file with `patch -p1` and reproduces the stored v2 copy byte for byte (checked 2026-12-08/09; the report's `-p0` is wrong).
- PR #130's CI run #607 fails `main`'s job-set pin test (`tests/test_ci_test_gate.py`) because it adds a `windows-frozen-smoke` job.

### IMPLEMENTED BUT NOT VERIFIED

- None in the repository. (Nothing of this workstream is applied to `main`, to `b01-base` or to PR #86.)

### PROPOSED / DRAFT (local artifacts, pushed here only as evidence)

- Spec edits DG-1(a), OD-10 to OD-13, baseline annotations (draft v2; v1 superseded).
- DQ-3 descriptive-items list v2.
- Ownership contract design v1.2 (O1 chosen by the owner for the bootstrap; the checker and manifest do not exist).
- Independent-enforcement workflow draft (`pull_request_target`, report-only); parsed as YAML only.
- Host capability probe script (draft-2026-12-07); run only in the session container.
- Final-integration `ci.yml` resolution options M1 to M3 (report 10.5).

### DEFERRED

- Option D ("CI baseline first": landing the 12 CI commits on `b01-base`): rejected in round 1 (2026-11-30); DEFERRED/closed unless the owner reopens it.
- B14 (optional packet); B30 (after B04 merged and DG-2 decided).

### BLOCKED

- Host for B04 and Track A (waiting for the owner's probe output).
- Deleting `integration/b03-ci-observe-20261125` (session 403; the owner runs it).
- Codespaces from the session (proxy refuses the endpoints; do not work around).
- Independent enforcement (settings changes; Actions event policy UNKNOWN).

### UNKNOWN

- The repository's Actions event policy (whether `pull_request_target` is allowed): the proxy refuses `actions/permissions` paths.
- Whether a hosted GitHub runner can run B04 (cgroup v1 memory controller) or B10 to B13 (root, iptables variant, Docker daemon and the `alpine:3` image): not tested.
- How a PR displays a push-event run (option E); whether packet runs behave as documented for a branch cut from PR #86's head (not observed).
- The causes of the 4 inferred injector failures in run #545; the hosted kernel version.
- Whether PRs #131 and #132 (new, drafts) affect this workstream beyond the file-level check in section 11 (they touch no workflow, CI-test or sandbox path by name filter).

### Completed / partial / remaining

- Completed (non-repository-applying): dry-run integration and report (rev 15), B05 study (branch, no PR), control branch and run, ownership design v1.2, spec draft v2, DQ-3 list v2, enforcement draft, probe script, settings read.
- Partial: nothing is half-applied to the repository.
- Remaining: everything in section 17.

## 7. Git / Repository Checkpoint

- Primary repository: `1h0lde4/ocbrain-v4.1` (public; owner `1h0lde4`)
- Remote: `origin` = `https://github.com/1h0lde4/ocbrain-v4.1`
- Branch: `handoff/pr86-stack-integration-20261208`
- Base branch: `main` at `5642362e12d236c681158cc47d7e3a87a614e784` (the branch is cut directly from it)
- HEAD before handoff: `cd926e411f5ecc05fe6f803d40c023e890247d93`
- Transfer commit (the implementation state being transferred): `cd926e411f5ecc05fe6f803d40c023e890247d93` — "wip: evidence checkpoint for the PR #86 sandbox-stack integration (drafts only)"; adds only `handoff-evidence/pr86-stack-integration-20261208/` (24 files, 2449 insertions)
- Handoff commit: the commit on this branch that adds `handoff.md` (the tip). Its SHA cannot be written inside the file it commits; find it with `git log -1 --format=%H -- handoff.md` and confirm it with `git ls-remote origin refs/heads/handoff/pr86-stack-integration-20261208`.
- Parent commit of the handoff commit: `cd926e411f5ecc05fe6f803d40c023e890247d93`
- Working tree status: clean after each commit in the scratch worktree
- Relevant untracked files: none in the repository. Non-repository state is listed in section 8.
- Relevant ignored files: none
- Submodules or nested repositories: none relevant
- Remote push status: transfer commit pushed 2026-12-08 (`git ls-remote` showed the remote tip equal to the local SHA). Handoff push: see the final lines of section 19.
- Remote verification status: transfer commit VERIFIED on the remote; handoff commit verified as stated in section 19.
- No PR exists for this branch. No workflow run was started by the push (REST: 0 runs for the branch; the `ci.yml` push filter is `[main, 'h2/**', 'integration/**']`, so `handoff/**` does not trigger it).

**Other remote branches that carry this workstream's earlier work (unchanged; do not delete or force):**

| Branch | Tip | What it is |
|---|---|---|
| `integration/stack-on-main-diagnostic-20261128` | `61a21d4f243a` | Dry-run merge candidate (parents `main` `cc446f8`, PR #86 head). No PR. Run #535 |
| `integration/sandbox-network-isolation/b05-h2-comparative-study` | `4eb5ffce364c` | B05 study (`docs/architecture/sandbox-b05-h2-comparative-study.md`, 1,235 lines). No PR. Run #545 (red) |
| `integration/sandbox-network-isolation/b01-base-control-baseline` | `e2266603cf21` | Control branch at `b01-base`'s exact SHA. Run #554 (red, same failure set) |
| `integration/b03-ci-observe-20261125` | `44b735d7d5d8` | Observe branch. Owner will delete it (R19). A verified bundle was delivered in chat; not in the repo |
| `integration/b03-ci-evidence-20261106`, `-hardening-20261123`, `-remediation-20261106`, `integration/capability-foundation-mission1` | various | Earlier B03 CI work; not touched in this stretch |
| `tmp/b03-ci-remediation-handoff-20261112` and the `handoff/*` branches (e.g. `handoff/sandbox-network-isolation-v4`) | various | Earlier handoffs (see section 16) |

**Open PRs at 2026-12-08 about 22:30Z:** #32, #33, #86, #90, #91, #102, #107, #112, #114, #115, #118, #120, #121, #123, #129, #130, #131, #132.

## 8. Active Files / Modified Files / Artifacts

All under `handoff-evidence/pr86-stack-integration-20261208/` (see its `README.md` for the full index with status and limits, and `SHA256SUMS`). **Nothing else was added or changed in the repository, and no file under `main`'s tree was modified.**

| File | Why it matters to resumption |
|---|---|
| `report/PR86_stack_integration_dryrun_and_plan_20261128_rev15.md` | The current integration report. Sections to read first: 1 (summary), 9 (eight-step status), 10 (packet plan, tracks, CI triggering, host facts, current-main reconciliation, the two bodies of work in PR #86), 11 (final-integration checklist), 12.10 and 12.17 (open items), 13 (limits) |
| `ownership/B_chain_packet_ownership_contract_v1_2_design_20261204.md` | Ownership design (rules S1 to S5, REPORT-ONLY vs ENFORCED, O1 to O3, test plan items 1 to 19 in design section 7, DQ-2 to DQ-8 in section 6). PROPOSED |
| `spec/spec_patch_draft_20261208_v2.diff` (+ v1, + `make_spec_patch.py.txt`) | The spec edits to apply later (R14 to R16). `patch -p1` against `b01-base`'s spec file (sha256 `cda3ce85ff69a9e6008188b9254375bd5a90df6f6a4a6e309e396e4892ab31fb`) |
| `spec/dq3_descriptive_items_proposal_20261207.md` | The DQ-3 list for the owner's review (R20) |
| `enforcement/README.md`, `enforcement/packet-ownership-report.yml.draft.txt` | The independent-enforcement draft and its five preconditions |
| `host/host_capability_probe.sh.txt`, `host/probe_run_session_container.txt` | The probe the owner will run, and its output in the session container (no Docker there) |
| `control-run/*` | Run #545 failure signatures; run #554 vs #545 comparison and the throwaway comparators |
| `settings/*.json` | REST settings reads of 2026-12-07 (several are proxy refusals, not data) |

**Non-repository state (not preserved in the repo; how to reacquire):**

| What | Where it exists | Why it matters | Reacquire |
|---|---|---|---|
| Project memory file `/projects/019f94b9-639e-777e-b562-e461acf56278/areas/b03-ci-remediation.md` | claude.ai project memory (version `c294ba7ac193`) | Holds the owner's recorded answers across all rounds | Read it with the memory tools in a session bound to the same project |
| `checkpoints/b03-ci-observe-20261125.bundle` (5.3 MB) | The session scratchpad and the file delivered to the owner in chat | Backup of the observe branch before the owner deletes it | `git bundle create` from `integration/b03-ci-observe-20261125` (tip `44b735d7d5d8`) while that branch still exists on the remote; delivered copy was verified |
| Run logs (runs #545, #554, #607; run #535's job log), scratch clone `dry/`, worktrees `wt_*`, `dryrun_out/`, `b05/`, `py311/`, `patch_rev*.py` | The previous session's scratchpad (ephemeral) | Raw evidence behind the report's tables | Re-download logs from the Actions runs (run numbers 535, 545, 554, 607; run #554 job IDs `tests` `145828663455`, `drift` `145828663173`). Rebuilding the dry-run: merge `origin/main` into `origin/integration/stack-on-main-diagnostic-20261128`'s second parent, resolve `ci.yml` (report 10.5) |
| The three owner messages of section 2 and the six third-party review attachments | The owner's own records | Original intent | Ask the owner (section 19). Review dispositions are preserved in report 12.1, 12.5, 12.6, 12.12, 12.13 |

## 9. Changes Made

Across the workstream (none of this is applied to `main`, `b01-base` or PR #86):

- **Repository writes performed** (all new branches, no PR, no merge, no force-push, no deletion): the diagnostic branch, the B05 branch, the control branch (all before this handoff), and this handoff branch (this stretch).
- **Behavior / interface / schema / architecture / governance / security changes:** none applied. The integration analysis and the drafts (spec edits OD-10 to OD-13, ownership design, enforcement workflow draft, probe) are documents only.
- **Test changes:** none. (A throwaway comparator and a signature grouper were written as scratch tools; they are kept as `.txt` files.)
- **Documentation changes:** only the files listed in section 8. `CURRENT_STATE.md`, `IMPLEMENTATION_ROADMAP.md` and `KNOWN_ISSUES.md` were deliberately **not** touched: per `PROJECT_INSTRUCTIONS.md` 18.4.7 they change only when the project state they describe changes, and under OD-7 `KNOWN_ISSUES.md` rows go only through their own PR.
- **This stretch's work in order:** 2026-12-08: spec patch v2 (OD-12 whole chain, OD-13) and DQ-3 list v2; report rev 15; 2026-12-08/09: evidence assembly, secret scan, corrected patch-strip instruction (`-p1`), evidence checkpoint commit and push, this handoff.

## 10. Decisions & Rationale (decision ledger)

| ID | Decision | Status | Authority | Evidence | Reopen condition |
|---|---|---|---|---|---|
| D1 | PR #86 DO NOT MERGE; integrate once after B04 to B13 | ACCEPTED | Owner 2026-11-26 | Memory | Owner reopens |
| D2 | Packet CI option E (branches named `integration/**`, push-event runs, no `ci.yml` change) | ACCEPTED | Owner 2026-11-30 | Report 10.1 | A verified defect in push-event runs, or the owner |
| D3 | DG-1(a): T-FW | ACCEPTED (owner 2026-12-05); recorded only in report and memory | Owner | Report 12.13, 12.14 | New evidence against T-FW; the B05 study marks P3 and C3 stay OPEN/PRESENT, which the owner has already weighed |
| D4 | Ownership bootstrap O1: checker and manifest only at final integration; packets before it report-only ("ownership NOT VERIFIED") | ACCEPTED | Owner 2026-12-05 | Design v1.2 | The owner wants mechanical checks earlier (then O2/O3), a conflict with the round-2 "must be mechanical" is recorded in report 12.13 |
| D5 | F1: failures of packet runs compared with run #545 by name and signature; interim diagnostic only, only for packets that cannot change Docker-backed behavior; never acceptance | ACCEPTED | Owner 2026-12-05 | Run #554 vs #545 | The comparator is replaced by the ownership design's comparator |
| D6 | Control branch at `b01-base`'s SHA | DONE | Owner 2026-12-05 | Branch `e2266603cf21`, run #554 | |
| D7 | T-A1: Track A packets cut from PR #86's head; "B03 merged" read as "present in the packet's ancestry" (deviation recorded; reopens F2 for Track A) | ACCEPTED | Owner 2026-12-06 | Report 12.15 | The owner wants the CI group landed on `b01-base` first (option D) |
| D8 | OD-12 covers the whole chain B10, B11, B12, B13, B21, B22, stacked on one another | ACCEPTED; text DRAFT | Owner 2026-12-08 | Spec patch v2 | A spec cell that actually means "merged on the base branch" |
| D9 | OD-13: B22 may change `handoff.md` (B22 only; section 15 list unchanged) | ACCEPTED; text DRAFT | Owner 2026-12-08 | DQ-3 F-1 | |
| D10 | DQ-1: the owner's 2026-11-24 and 2026-11-26 instructions count as the OD-7 ruling for the 20-file CI group | ACCEPTED (owner "yes", my reading of the scope) | Owner 2026-12-03 | Report 12.11 | |
| D11 | DQ-2 (unlisted file inside section 15 fails), DQ-3 (owner reviews the list), DQ-5 (candidate branches are declared entries; foundation range for lower layers), DQ-6 (`_CAPS` rule stays MANUAL) | ACCEPTED | Owner 2026-12-07 | Design v1.2 section 6 ("Decisions I need from you") | |
| D12 | Spec edits: draft locally, review, separate go for the PR | ACCEPTED | Owner 2026-12-07 | `spec/` | |
| D13 | Host route: the owner runs the probe themselves | ACCEPTED | Owner 2026-12-08 | | The owner provides a host |
| D14 | PR #130: plan around it, change nothing | ACCEPTED | Owner 2026-12-08 | Report 11 item 1 | #130 lands or changes |
| D15 | Evidence on Python 3.11 and 3.12 | ACCEPTED | Owner 2026-12-05 | | |
| D16 | Handoff on a new dedicated branch cut from `main`; evidence under `handoff-evidence/<name>/`; scripts and workflow drafts stored with a `.txt` suffix | MY DECISION (convention of earlier handoffs; section 18.4.8.10) | Me | Existing `handoff/*` branches | A repo reason not to |
| D17 | `CURRENT_STATE.md`, `IMPLEMENTATION_ROADMAP.md`, `KNOWN_ISSUES.md` not updated | MY DECISION per 18.4.7 | Me | No project-state change occurred | Project state changes |

**Alternatives considered and rejected/deferred** are in the report (option D "CI baseline first" rejected 2026-11-30; native stacked PRs deferred; H2 deferred behind T-FW; O2/O3 not chosen).

## 11. Investigation Already Performed (investigation ledger)

| Area | Inspected | Result | Evidence | Revisit trigger |
|---|---|---|---|---|
| Stack vs `main` merge | Dry-run merge in a non-shallow scratch clone; `git merge-tree` at each later `main` tip | One content conflict (`ci.yml`) every time; `main` changed nothing under sandbox paths | Report 3, 10.3, 10.5 | `main` moves again (it has moved several times since 2026-11-26; re-run `merge-tree` at integration) |
| Local failure sets | Full suite locally for main, PR #86 head and the merged tree | 52 local failures, all with a proven host cause (no huggingface route, venv path, no Docker) | Report 4, 5 | Different host |
| PR #86 composition | Cherry-pick experiments | B03 product group (14 commits, 3 files) + CI-remediation group (12 commits, 20 files, file-disjoint); both onto `e226660` reproduce PR #86's tree. Only the combined tree has hosted evidence (run #528) | Report 10.4 | |
| Hosted CI of the candidate | Run #535 logs | Green, push event | Report 12.3 | Candidate changes |
| `main`'s `ci.yml` changes (PR #122, #124, #125, #126, #127, #128; later PRs) | Read at each tip | `tests` is now an aggregate over a 3.11/3.12 matrix; the stack's Docker/A9/manifest steps sit in the job that was split | Report 10.5 | Any further `ci.yml` change on `main` |
| CI triggering | `ci.yml` filters, REST run counts of merged packet branches | A PR into `b01-base` gets no `pull_request` CI unless its branch carries PR #86's `ci.yml`; option E sidesteps this | Report 10.1 | |
| B05 H2 study | Experiments on one host | P1 VERIFIED; P2 VERIFIED negative; P3 OPEN; L1/L2 VERIFIED at Docker-CLI level, L3 OPEN, L4 VERIFIED indicative; I1 VERIFIED, I2 UNVERIFIED; C1, C2 VERIFIED; C3 present. Study chooses no design | Report 12.8; the study on the B05 branch | The study's sections 5 to 7 were not re-read in later sessions |
| Run #545 failure grouping | Job log | 71 name the missing `alpine:3` image, 4 inferred injector failures, 1 AF_ALG host-kernel test | `control-run/run545_failure_signatures.txt` | |
| Control run #554 | Job logs | Same 76 failures; BASELINE-COMPATIBLE | `control-run/ctl554_vs_545_comparison.txt` | |
| Ownership measurement | One-diff worksheet | 20 CI paths and 3 B03 paths classified; throwaway | Report 12.9 | |
| Specification | Read as stored at `b01-base` (identical at PR #86's head) | Baseline cells quoted in report 12.15 | | A later spec on another branch/open PR was **not** looked for |
| Settings | REST reads of rulesets, protection | See section 6; Actions policy UNKNOWN | `settings/` | Re-read before relying on it |
| Host | Probe in the session container only | No Docker daemon; no host shown capable | `host/` | The owner's probe output |
| Open PRs touching CI | File lists by REST | #130 changes `ci.yml`, `release.yml`, `apt-publish.yml` (44 files); #107 changes `ci.yml` and CI-gate tests (8 files); #129 changes `release.yml` (1 line); #131 (2 files) and #132 (9 files) touch no workflow, CI-test or sandbox path by name filter (2026-12-09 check; not read in depth) | | Before integration |
| Not yet investigated | The hosted runner's capability for B04 and B10 to B13; #131/#132 contents; whether OD numbers 10 to 13 are free beyond `b01-base` and PR #86's head; the owner's review of any draft | | | |

## 12. Failed Attempts / Dead Ends

| Approach | Result | Cause (evidence) | Retry? |
|---|---|---|---|
| Use GitHub Codespaces as the host (owner's 2026-12-07 choice) | HTTP 403 on `user/codespaces`, the repo's `codespaces/machines`, tunnel hosts (`settings/` files) | The session proxy does not permit these paths ("sessions are bound to their configured repositories"). I did not test with another token | No: do not work around the proxy; the route is now "the owner runs the probe" |
| Read the Actions event policy via `actions/permissions` | Refused by the proxy | Proxy policy | Only the owner can read it in the repo settings |
| `git push --delete origin integration/b03-ci-observe-20261125` (authorized 2026-12-07) | HTTP 403, twice | Not determined which policy refused it | No: the owner runs it. Do not try another route (auto-mode rule: no equivalent workaround) |
| `gh pr view` / `gh pr list` | Blocked (GraphQL) | Proxy | Use REST (`gh api repos/.../pulls/N`) |
| `patch -p0` for the spec diff (stated in report rev 15 and earlier summaries) | Fails: "can't find file to patch" | The diff headers use `a/` and `b/` prefixes | Use `patch -p1` (verified) |
| A recursive `grep` over `/root/.claude` and `/tmp/claude-0` to find earlier owner messages | Timed out (exit 143) | Too broad; only the one session transcript exists there | No: the earlier owner messages are not recoverable that way |
| Recovering the 2026-11-24 prompt and the 2026-11-26 directive verbatim | Not possible from this session | The transcript starts at 2026-12-05 | Only if the owner supplies them |
| Native GitHub stacked PRs as the trigger fix | Not tried | Documentation leaves the case unspecified; not selected | Only if the owner reopens it (option E chosen) |

## 13. Verification Evidence

| Check | Command / source | Scope | Result | Limits |
|---|---|---|---|---|
| Hosted run #528 (id `45736208613`) | REST, `pull_request` on PR #86 head `cdc1619` | PR #86's own tree | success; 2780 passed, 18 skipped, 9 xfailed; A9 `MITIGATION_VERIFIED`; manifest GREEN | Not the merged tree |
| Hosted run #535 (id `46327936598`) | REST, push on `61a21d4` | Merged candidate (old `main` `cc446f8`) | 4/4 jobs success; 3349 passed, 18 skipped, 9 xfailed, 0 failed | Push event; old `main`; 14 extra `record_property`/`xunit2` warnings (accepted by the owner) |
| Hosted run #545 (id `47021895397`) | push on B05 branch `4eb5ffc`; ubuntu-26.04 image `20261129.15.1`; Python 3.12.16 | `b01-base` + study doc | **FAILURE**: 76 failed, 1989 passed, 27 skipped, 1 xfailed; drift job 15/15 pass, ownership step skipped | Baseline red is expected for any packet cut from `b01-base` |
| Hosted run #554 | push on control branch `e226660` (jobs `145828663455`, `145828663173`) | `b01-base` exact SHA | Same 76 failures; comparison script: 0 new, 0 gone, 0 changed signature; VERDICT BASELINE-COMPATIBLE (never acceptance) | Two samples of one runner image; comparison by message text and name |
| Hosted run #607 on PR #130 | Read from the log of `tests (3.12)` | PR #130 head | `tests/test_ci_test_gate.py` job-set pin fails | Other red jobs' causes not read |
| Spec patch | `patch -p1 --dry-run`, apply, `cmp` (2026-12-09) | v1 and v2 against `b01-base`'s spec file (sha256 above) | exit 0; byte-identical to the stored copies; v2 = +15/-9 over 59 lines | Read by me only; unreviewed |
| Enforcement draft | `yaml.safe_load` | `packet-ownership-report.yml.draft.txt` | parses; 1 job, 4 steps | Not linted (no actionlint), not run |
| Report formatting | `python3 -I chk_md.py` | Report rev 15 | 64 tables, 0 mismatches | Formatting only |
| Secret scan | Python regex scan for `ghp_`/`gho_`/`ghs_`/`ghu_`/`ghr_`, `github_pat_`, bearer tokens, private keys, `TOKEN/SECRET/PASSWORD/API_KEY=…`, URL userinfo, plus a check for the values of six token-like environment variables | The 24 files in the evidence directory | 0 hits | Pattern-based; a secret in an unusual form would not match |
| Checksums | `sha256sum -c SHA256SUMS` | 23 files | all OK | |
| Remote verification of the transfer commit | `git ls-remote origin refs/heads/handoff/pr86-stack-integration-20261208` | The branch tip after the evidence push | equals `cd926e411f5ecc05fe6f803d40c023e890247d93` | |
| No workflow run from this push | REST `actions/runs?branch=handoff/pr86-stack-integration-20261208` | | total_count 0 | |
| Probe | Run in the session container (2026-12-07T11:11Z) | Session container only | Output kept; no Docker daemon | Not a candidate host |

Skipped / not done: the packet tests themselves (no packet exists), a hosted run of any final candidate, the Python 3.11 hosted leg, the probe on a real host, any adversarial test of the enforcement design, linting the enforcement workflow.

## 14. Environment / Tooling Assumptions

- Session sandbox: Linux x86_64, Python 3, `git`, `gh` (REST only), `patch`, `sha256sum`; outbound HTTPS via an agent proxy that refuses Codespaces, Actions-permission and some repo-scoped paths and returns HTTP 403 for branch deletion. A non-shallow scratch clone is needed for merge experiments (`git clone` of the repo, full history).
- Auth: the session's GitHub credential comes from the environment. **No secret is stored here.** Per the owner's standing rule, a token may be used per command; never store or echo it.
- CI facts: hosted runner `ubuntu-26.04` image `20261129.15.1`, Python 3.12.16 (run #545). `ci.yml` push filter `[main, 'h2/**', 'integration/**']`; `pull_request` `[main]`; `release.yml` is `workflow_dispatch` only. Branch protection as in section 6.
- Locally the test suite rewrites `config/*.toml` and `data/context.sqlite`; never stage them. Run the suite from a clean checkout.
- Offline-environment deviations during local matrix runs: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` (report 13).
- Tools for a later session: `git`, `gh`, Python 3.11 and 3.12, Docker, root with iptables, iproute2, a cgroup v1 memory controller (for B04's TC-17 preflight; run `host_capability_probe.sh` to see what a host provides).

## 15. Unresolved Questions / Risks / Blockers

| # | Issue | Evidence | Options | Disposition | Needed verification | Safe to continue without it? |
|---|---|---|---|---|---|---|
| U1 | No host shown capable for B04 and Track A | Report 10.2; probe in the container only | Owner runs the probe on a Codespace or a Linux VM and pastes output; or a self-hosted/JIT VM later | WAITING for the owner | Probe output read against B04's TC-17 and B10's acceptance | Not for B04 or Track A; yes for review/drafting work |
| U2 | Spec edits v2 are unreviewed; the owner has not said "apply" | `spec/` | Review, then a separate go: branch plus PR | WAITING | Re-check OD-10 to OD-13 numbers are free at the then-current base | Yes (drafting continues) |
| U3 | The DQ-3 list awaits the owner's names or confirmations (D3-02, D3-03, D3-06, D3-07, D3-09, D3-10, D3-14) | `spec/dq3_...md` | | WAITING | | Yes until the checker is built |
| U4 | Independent enforcement needs settings changes and the Actions event policy (UNKNOWN); under O1 the checker lands at final integration | `enforcement/README.md` | A required check or ruleset; `pull_request_target` from `main` | Separate go per step | A tamper test (design 4.12) | Yes: packets before integration are report-only |
| U5 | Branch `integration/b03-ci-observe-20261125` still exists | Remote | Owner deletes | WAITING | `git ls-remote` | Yes |
| U6 | PR #130 (draft, changes `ci.yml`, fails `main`'s job-set pin) | Run #607 | Plan around; do nothing on it | ACCEPTED | At integration, re-read: if landed, `ci.yml` and both job-set pins take its `windows-frozen-smoke` job | Yes |
| U7 | Other open PRs that change `ci.yml`/`release.yml`: #107 (draft, `ci.yml` and CI-gate tests), #129 (`release.yml`) | File lists 2026-12-09 | | Re-check at integration | | Yes |
| U8 | The original prompt and directive are not recoverable verbatim | Section 2 | Owner attaches them | OPEN | | Yes (operative content preserved in extraction), but the transfer stays incomplete |
| U9 | The `ci.yml` resolution (M1/M2/M3) is a design step against whatever `main` is then | Report 10.5 | M1 (stack steps on both matrix legs) is my lean, PROPOSED | Decide at integration | Both-leg hosted run | Yes |
| U10 | No hosted Python 3.11 run of the stack; the final candidate must be run on both interpreters | Report 13 | | OPEN | Hosted `pull_request` run | Yes |
| U11 | The spec's "merged" baselines are read as "present in ancestry"; B04's row says "merged on the base branch" (may mean the same) | Report 12 limits (rev 12) | | Recorded as the owner-approved deviation | | Yes |
| U12 | Housekeeping items (R23) | Report 12.10 | | OPEN | | Yes |
| U13 | The report's statement of `patch -p0` is wrong | section 12 | Fix in the next report revision | OPEN | | Yes |
| U14 | New draft PRs #131 and #132 not examined in depth | Section 11 | | OPEN | | Yes |
| U15 | The Dependabot alert (7 vulnerabilities on the default branch) shown on push | Push output | Outside this workstream | Not examined | | Yes |

## 16. Relevant Information / References

- **Repository documents:** `PROJECT_INSTRUCTIONS.md` (sections 0, 16.5, 18.4.x, 23, 24); `docs/architecture/sandbox-network-isolation-master-specification.md` on `sandbox-network-isolation/b01-base` (sections 15 and 16, OD-1 to OD-9, DG-1 and DG-2, per-packet rows, baselines); `docs/architecture/sandbox-b05-h2-comparative-study.md` on the B05 branch; `CURRENT_STATE.md`, `IMPLEMENTATION_ROADMAP.md`, `KNOWN_ISSUES.md` on `main`; the ADR index at `docs/architecture/decisions/ADR_INDEX.md` (there is no `ARCHITECTURE_DECISIONS.md` on `main` at `5642362`).
- **Earlier handoffs:** `tmp/b03-ci-remediation-handoff-20261112`, and the review-evidence name the owner gave on 2026-11-20, `handoff-evidence/b03-ci-remediation-20261106-review-20261119/` (earlier B03 CI work; I did not re-check in this stretch whether that path exists on any branch; transfer status of that handoff was also INCOMPLETE for the same missing original); other `handoff/*` branches belong to other workstreams.
- **Project memory:** `/projects/019f94b9-639e-777e-b562-e461acf56278/areas/b03-ci-remediation.md` (owner answers); `ways-of-working.md`, `overview.md`.
- **Report cross-reference:** option labels D, E, F1 to F3 (10.1); M1 to M3 (10.5); DQ-1 to DQ-8 (12.9, design v1.2 section 9); verdict vocabulary BASELINE-COMPATIBLE, TEST-PASSED, TEST-UNVERIFIED, REGRESSION, ACCEPTED (12.12; ACCEPTED is the owner's decision only).
- **Spec facts:** DG-1 decided (a). OD-1 to OD-9 exist at `b01-base`; section 19's heading is dated October 4 (still open). Baseline cells: B10 "DG-1(a); B03 merged"; B11 "B10 merged; B03 merged"; B12 "B11 merged"; B13 "B12 merged"; B14 "B13"; B21 "B02 and B13 merged"; B22 "B21 merged"; B30 "B04 merged; DG-2 decided". B02 is merged on `b01-base` (PR #84), B01 via PR #78.
- **Stack topology:** `main` ← merge-base `7464a84` ← `sandbox-fabric` ← `sandbox-network-isolation/b01-base` (`e226660`) ← PR #86 head `cdc16193a854`.
- **GitHub documentation used (fetched in earlier sessions):** the stacked-PR documents and the `pull_request_target` default-branch behavior; the public-repo restriction on `pull_request_target` from 2026-12-02 unless an Actions event policy allows it (not tested here).
- **Cautions:** the suite mutates tracked config files in a scratch clone (never stage them); `git push --delete` and Codespaces are blocked in this session; GraphQL is blocked (use REST); do not touch PR #86 or PR #130; "Continue" is not a merge authorization.

## 17. Next Steps (in execution order)

| # | Action | Where | Why | Prerequisite | Expected verification |
|---|---|---|---|---|---|
| 1 | Run section 18's verification of this handoff | Fresh clone | Detect divergence before anything else | none | All checks in section 18 pass or the mismatch is recorded |
| 2 | Re-read live state: `main`, `b01-base`, PR #86, PR #130, #107, #129, #131, #132, the `integration/*` and `handoff/*` branches, the open-PR list; note any `ci.yml` change on `main` | REST / `git ls-remote` | `main` moves often; the report is dated | step 1 | A short dated note; if anything moved, add a report revision (rev 16) |
| 3 | Fix the two known report/README inaccuracies in the next revision (`-p0` → `-p1`; line count 1,170) | Report rev 16 | Accuracy | step 2 | `chk_md.py`-style table/fence check |
| 4 | Ask the owner for: the probe output; the original prompt and directive (section 19); review of spec draft v2 and the DQ-3 list; go/no-go per enforcement step; the observe-branch deletion; authorization to start B04 and Track A | Chat (AskUserQuestion where available) | These block all further work | none | Answers recorded in memory as `[stated]` only when the owner states them |
| 5 | When the probe output arrives: read it against report 10.2, B04's TC-17 preflight (`unshare`, `ip netns`, writable cgroup v1 memory controller) and B10's acceptance (root, iptables variant, Docker daemon, `alpine:3`); report capable / not capable per packet | Report | Choose the packet host | Owner's output | A host-by-packet table; no packet run yet |
| 6 | When (and only when) the owner says to apply the spec edits: branch from the then-current base, re-check OD-10 to OD-13 are free (including open PRs and other branches), apply with `patch -p1`, open a PR (which base is the owner's call), run CI | New branch | Records DG-1(a), the DQ-1 ruling, OD-12, OD-13 in the spec | Owner's separate go; spec review | Hosted `pull_request` run green; the spec test (if any) passes |
| 7 | When B04 is authorized and a host exists: B04 on a branch `integration/sandbox-network-isolation/b04-...` (naming per option E), TC-17 preflight, ownership reported as NOT VERIFIED | Capable host | Track B; independent of B03 | Authorization; host | Packet acceptance per spec row; hosted run result compared by F1 only as an interim diagnostic |
| 8 | When Track A is authorized: cut B10 from PR #86's head (OD-12 draft), then B11 on B10, B12 on B11, B13 on B12, B21 on B13, B22 on B21; B14 optional; each with its own evidence; Docker-backed packets are not eligible for F1 | Capable host, root, iptables, Docker, the test image | Complete DockerBackend; close DEBT-021 gaps | Authorization; step 6 (or an explicit decision to proceed before the spec PR) | Each packet's acceptance text; hosted evidence on 3.11 and 3.12 |
| 9 | B30 after B04 is merged and DG-2 is decided (ask the owner for DG-2) | | Track B | DG-2 | |
| 10 | Final integration per report section 11: fresh branch from the then-current `main`; merge the completed stack tip; hand-resolve `ci.yml` and both job-set pins (M1/M2/M3; take #130's job if it landed); reconcile main-specific changes; build the ownership checker and manifest (O1) only with a go; run the full matrix from a clean checkout; compare failure sets and warnings; one optional diagnostic push; evidence per scope; `typecheck-b03` as a required check or a mandatory acceptance line | New branch | Steps 4 to 7 of the owner's definition | All packets done; authorization | Hosted `pull_request` run on the exact candidate tip, both interpreters |
| 11 | Only then open the final PR against fresh `main`. Merge only on the owner's explicit instruction | | Step 8 | | |
| 12 | Housekeeping (R23) as separate items, each with its own go | | | | |

## 18. Resume Instructions

Do these first, in order, before changing anything:

1. Read `PROJECT_INSTRUCTIONS.md` (18.4.9, 18.4.10, 18.4.11) and this file.
2. `git fetch origin`. Confirm the branch `handoff/pr86-stack-integration-20261208` exists on the remote and that `cd926e411f5ecc05fe6f803d40c023e890247d93` is an ancestor of its tip (`git merge-base --is-ancestor cd926e4 origin/handoff/pr86-stack-integration-20261208`). The tip is the handoff commit (the only commit that touches `handoff.md`).
3. `cd handoff-evidence/pr86-stack-integration-20261208 && sha256sum -c SHA256SUMS` (expect 23 OK).
4. Verify live state against section 6/7: `main` `5642362e12d2`, `b01-base` `e2266603cf21`, PR #86 `cdc16193a854` open, PR #130 `2dd013473498` draft, the four `integration/` branches of section 7. Use REST (`gh api`) for PRs (GraphQL is blocked).
5. If anything moved, or the repository contradicts this file, resolve the mismatch (live state wins, section 18.4.9), correct this file, and only then continue.
6. Read the project memory file for the owner's answers, then report sections 11, 12.17 and 13.
7. Start from section 17 step 2. Do **not** redo the dry-run, the ownership design, the B05 study or the settings read unless a verification step fails or the owner asks.
8. Do not start B04 or Track A, apply the spec edits, change `ci.yml`, change settings, open a PR, merge or delete a branch without the owner's explicit go for that action.

## 19. Transfer Status

**TRANSFER INCOMPLETE — REQUIRED INFORMATION MISSING**

Reason: the original starting prompt (2026-11-24, with the 2026-11-06 assignment) and the 2026-11-26 directive could not be preserved verbatim; section 2 is a labelled extraction (section 18.4.8.3 asks for the verbatim prompt, or a faithful extraction clearly labelled, which this is, but the verbatim source is a required element of the completeness gate). Attaching those messages to a fresh session, or to this branch's `handoff.md`, would close the gap.

Gate check (section 18.4.8.9):
- Original task preserved: **extraction only** (see above).
- Material subsequent instructions: preserved (3.1 from memory in the earlier session's wording; 3.2 verbatim).
- Scope, success criteria, requirement ledger, decision ledger, investigation ledger, failed attempts, verification, environment, unresolved items, exact next action: present.
- All material work represented in Git: yes for the documents; the raw logs, the delivered bundle, and the scratch clone are non-repository state, listed with how to reacquire in section 8. Nothing was left uncommitted that belongs to this workstream's transferred state.
- Implementation checkpoint committed and pushed: yes (`cd926e411f5ecc05fe6f803d40c023e890247d93`, verified on the remote).
- Handoff committed and pushed, and remote checkpoint verified: see the commit and `git ls-remote` result reported with this handoff. This file cannot state its own commit SHA.

A transfer may be marked TRANSFER READY only once the original prompt and the 2026-11-26 directive are supplied (or the owner explicitly accepts the extraction) and the handoff push is verified.
