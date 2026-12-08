# Evidence: PR #86 / sandbox-stack integration planning (2026-12-08 checkpoint)

Companion to `handoff.md` on the same branch (`handoff/pr86-stack-integration-20261208`). This directory preserves the working artifacts of the workstream "sandbox stack + B03 fully integrated and verified on current main" so that a fresh session does not depend on the previous session's scratch directory.

**Nothing here is applied to the repository.** Every spec edit, workflow, script and list below is a local DRAFT or PROPOSED artifact. No pull request, merge, `ci.yml` change, repository-setting change, ruleset or branch deletion was made in producing it. This checkpoint is a recoverable record only: it is neither complete nor verified work.

## Conventions

- "You" in the documents below is the repository owner, addressed by the session that wrote them.
- Scripts and workflow drafts carry a `.txt` suffix so that they are inert in the repository (not executable, not collected by any test or workflow). Rename them to run them.
- The report cites scratch-directory paths (`own/...`, `dryrun_out/...`, `dry/`, `wt_*`). Those paths exist only in the previous session's scratchpad and are **not** in the repository. The files this directory keeps are the ones listed below.
- Status vocabulary follows `PROJECT_INSTRUCTIONS.md` section 0.3 (PROPOSED, ACCEPTED, IMPLEMENTED, VERIFIED, DEFERRED, REJECTED, BLOCKED, UNKNOWN).

## Index

| Path | What it is | Status | Limits |
|---|---|---|---|
| `report/PR86_stack_integration_dryrun_and_plan_20261128_rev15.md` | The current integration report (rev 15; 1,170 lines by `wc -l`; supersedes rev 1 to 14). Dry-run, failure-set comparison, packet plan (three tracks), ownership design status, the owner's answers per round (sections 12.x), the final-integration checklist (section 11), limits per revision (section 13) | Report; claims carry their own evidence labels | Written from one session's investigation; section 13 lists what was not verified. Cites scratch paths that are not in the repo |
| `ownership/B_chain_packet_ownership_contract_v1_2_design_20261204.md` | Ownership contract design v1.2 (scope groups, rules S1 to S5, REPORT-ONLY vs ENFORCED, bootstrap options O1 to O3, test plan items 1 to 19, open decisions DQ-2 to DQ-8) | PROPOSED, design only. No checker or manifest exists | O1 chosen by the owner; DQ-2, DQ-3, DQ-5, DQ-6 defaults accepted (see `handoff.md`) |
| `spec/spec_patch_draft_20261208_v2.diff` | Draft v2 of the edits to `docs/architecture/sandbox-network-isolation-master-specification.md` (DG-1(a) decision text; OD-10 the 20-file CI group; OD-11 DG-1(a); OD-12 T-A1 for the whole chain with the stacking order; OD-13 B22 may change `handoff.md`; baseline annotations). 59 lines, +15/-9. Apply with `patch -p1` (the headers carry `a/` and `b/` prefixes) against the file as stored at `sandbox-network-isolation/b01-base` (`e226660`; sha256 of that file `cda3ce85ff69a9e6008188b9254375bd5a90df6f6a4a6e309e396e4892ab31fb`) | DRAFT, not applied. Awaiting the owner's review and a separate go | Re-checked on 2026-12-08: `patch -p1 --dry-run` exits 0, applying it reproduces the stored v2 copy byte for byte (`cmp`). **The rev 15 report says `patch -p0`; that is wrong for these headers, `-p1` is correct.** Nobody else has reviewed the text. The OD-10 to OD-13 numbers were checked free at `b01-base` and PR #86's head only |
| `spec/spec_patch_draft_20261207.diff` | Draft v1 of the same edits (38 lines, +10/-5). Superseded by v2 and kept unchanged | SUPERSEDED | |
| `spec/make_spec_patch.py.txt` | Generator of the v2 diff (reads the `b01-base` spec, writes the diff and the edited copy) | Throwaway tool | Not the v1 generator (that one is not kept) |
| `spec/dq3_descriptive_items_proposal_20261207.md` | DQ-3 list v2: 16 candidate descriptive items D3-01 to D3-16 and findings F-1 (B22 `handoff.md` vs section 15, now ruled "add a ruling" and drafted as OD-13), F-2 (B30), F-3 | PROPOSED. Owner review pending (D3-02, D3-03, D3-06, D3-07, D3-09, D3-10, D3-14 ask for a name or a confirmation) | I decide no name |
| `enforcement/README.md` | Notes on the independent-enforcement draft: facts read, the five preconditions, what it cannot do | PROPOSED, UNVERIFIED | Actions event policy UNKNOWN |
| `enforcement/packet-ownership-report.yml.draft.txt` | Draft `pull_request_target` reporting workflow (read-only permissions; the PR's file list is fetched by REST as data; nothing from the PR is checked out or run) | DRAFT. Parsed as YAML only (4 steps); not linted, not run | Calls `scripts/check_packet_ownership.py --files ...`, which does not exist |
| `host/host_capability_probe.sh.txt` | Probe script that reports facts about a candidate host for B04 and Track A (identity, privilege and capabilities, Docker daemon and image, iptables variant, unshare / `ip netns` / cgroup v1 memory, IPv6, AF_ALG, toolchain, one registry HEAD; `--no-network` skips it). Writes no file; does not dump the environment | DRAFT (draft-2026-12-07) | Tested only in the Claude session container. The owner will run it on their own host |
| `host/probe_run_session_container.txt` | Output of that probe in the session container (2026-12-07T11:11Z). Not a candidate host: it has no Docker daemon | OBSERVED | Shows what the probe prints; says nothing about a capable host |
| `control-run/ctl554_vs_545_comparison.txt` | Comparison of the control run #554 (branch at `b01-base`'s SHA) against run #545 (the B05 branch): identical 76 failures, 0 new, 0 gone, 0 changed signature. Verdict BASELINE-COMPATIBLE, never acceptance | OBSERVED | Two samples of one runner image; grouped by message text and name |
| `control-run/compare_failure_sets.py.txt` | Throwaway comparator that produced it | Throwaway tool | Not the comparator the ownership design describes |
| `control-run/run545_failure_signatures.txt` and `.py.txt` | Signature grouping of run #545's 76 failures: 71 name the missing `alpine:3` image, 4 inferred injector failures, 1 AF_ALG kernel test | OBSERVED | The four injector failures are inferred, not proven |
| `settings/*.json` | REST responses of 2026-12-07: 0 rulesets; `main` protection (required checks `tests` and `drift-and-ownership`, strict, `enforce_admins` on, force pushes off); `b01-base` unprotected (404); the Actions-permission and Codespaces paths **refused by the session proxy** (the files contain the refusal, not data) | OBSERVED at that date | Actions event policy remains UNKNOWN. Re-read before relying on any of it |
| `SHA256SUMS` | Checksums of every file above (verify with `cd` into this directory, then `sha256sum -c SHA256SUMS`) | | |

## Not kept here (and how to reacquire)

| Item | Why not kept | How to reacquire |
|---|---|---|
| `checkpoints/b03-ci-observe-20261125.bundle` (5.3 MB git bundle of `integration/b03-ci-observe-20261125`, tip `44b735d7d5d8`) | A binary; a bundle of an existing remote branch. It was verified and delivered to the owner in the chat | The branch itself still exists on the remote (tip `44b735d7d5d8` at the checkpoint). Deleting it is the owner's action (see `handoff.md`) |
| Hosted run logs (run #545 tests and drift jobs; run #554: tests job `145828663455`, drift job `145828663173`; run #607 on PR #130) | Large; machine output | Re-download from the Actions runs (run numbers 545, 554, 607; run #535 is the diagnostic candidate's) |
| `patch_rev*.py` (report builders), `chk_md.py` | Throwaway tooling that built the report revisions | Not needed: the report is kept as built |
| `dry/`, `wt_*`, `dryrun_out/`, `b05/`, `py311/` | Scratch clones, worktrees and outputs | The dry-run merge candidate is on the remote branch `integration/stack-on-main-diagnostic-20261128` (`61a21d4f243a`); the B05 study is on `integration/sandbox-network-isolation/b05-h2-comparative-study` (`4eb5ffce364c`); the control branch is `integration/sandbox-network-isolation/b01-base-control-baseline` (`e2266603cf21`) |
| The 2026-11-24 starting prompt, the 2026-11-26 directive and the three third-party review attachments | The verbatim texts are not recoverable from the available transcript | See `handoff.md` sections 2 and 3 and the transfer status |
