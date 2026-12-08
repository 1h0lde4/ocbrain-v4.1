# B-chain packet-ownership contract v1.2: design candidate

**Date:** 2026-12-04 (v1.2). Draft 1 was issued 2026-12-02 and draft 1.1 (a note on DQ-1 and E1) on 2026-12-04; v1.2 supersedes both.
**Status:** PROPOSED. Design only. Nothing here is built, committed to a repository, branched, pushed or wired into CI. It becomes implementation-ready only when DQ-2 to DQ-8 are answered.
**Authority:** your round-2 answer "Yes, make it mechanical" (design a contract and a check from the spec's per-packet "Files" rows; ask before building the checker or changing `ci.yml`), and the independent review of rev 8, verified in the integration report rev 9 §12.12.
**Reads with:** the integration report rev 9 (§10.1, §10.4, §12.9, §12.12) and `docs/architecture/sandbox-network-isolation-master-specification.md` §15, §16 and OD-7 (blob `f62ea931cb4e` at candidate `61a21d4`).

**What changed in v1.2 (against draft 1).**

1. **Composite changes are first-class (§4.9).** Ownership is expressed by scope group, not only by packet. PR #86 is two groups (B03 product, CI remediation); each changed path in a diff belongs to exactly one group; a group's authority is recorded and does not transfer.
2. **The manifest records authority, exact paths and ratification state (§4.1).** The 20-file CI group is listed by exact path and cites DQ-1. The reconciliation-document edit is marked `pending_ratification`; draft 1 listed it under B03 as if ratified.
3. **Control reference and comparison parent are separate, and both are commit SHAs (§4.10).** Draft 1 used one branch name for both.
4. **Bootstrap and enforcement are stated as proof obligations (§4.11, §4.12).** Until independence from the packet is verified, the check is REPORT-ONLY and ownership is recorded as NOT VERIFIED. Under option E, push-event runs cannot be independent at all.
5. **Integration candidates are checked by constituent (§4.13).**
6. **Ownership verdicts and test evidence are kept apart (§4.14).**
7. **The diff call must see renames and deletions (§4.4).** In an experiment (git 2.43.0, a throwaway repository) a rename was reported as the new path only.
8. **Facts from 2026-12-03/04 (draft 1.1).** DQ-1 is answered yes; E1 was observed on a hosted run (run #545: the ownership step skipped on `integration/sandbox-network-isolation/b05-h2-comparative-study`, so nothing about ownership was verified).

## 1. Answers at a glance

1. **The spec's "Files" rows cannot be turned into a checker as written.** Of the 14 packets, the rows name exact paths for part of the content only. Many items are descriptive ("the new module", "one study document", "tests"), two are hunk-level (`_CAPS` only), and one row says "none". A mechanical check needs you to pin the descriptive items (§3, §6 DQ-3).
2. **Today nothing checks the B-chain.** The CI ownership step skips any branch that is not in the H2 manifest, so an `integration/**` or `sandbox-network-isolation/**` branch passes without a check (§2, E1). Under your option E every new packet branch is named `integration/sandbox-network-isolation/<packet>`, so the skip would hit every future packet. PR #86's own config test pins that skip as intended behaviour (E5), so making the step stricter means a deliberate, visible change to that test, not an incidental one (§4.7).
3. **Applying §15 (OD-7) to PR #86's real file list gives a concrete result** (§5): 2 files are in B03's row, 3 more are inside the §15 boundary but not in B03's row (the reconciliation document, and the two existing test files that the CI-remediation group edits), and **18 are outside §15 entirely** (`ci.yml`, four `scripts/ci_*` scripts, `tests/ci/`, CI fixtures, five CI test files). When I measured this (draft 1) I found no recorded ruling that widens §15 to those 18, and OD-7 says anything outside needs a fresh ruling. **You answered DQ-1 yes on 2026-12-03, so the CI group now has an owner ruling; it is not yet written into the specification (DQ-7).**
4. **A check that lives in the PR it judges can be edited by that PR.** The existing step reads the manifest and the checker from the checked-out tree. The design therefore reads the manifest and runs the checker from a trusted ref, and it lists those files as prohibited for every ordinary packet. Repository changes alone cannot make this tamper-proof (§4.5).
5. **I am not asking to build anything yet.** Seven open questions in §6 (DQ-2 to DQ-8) decide the shape; DQ-1 is answered. The bootstrap sequence (DQ-4) decides whether anything can be trusted before the final integration.

## 2. Evidence about the mechanism that exists today

| ID | Finding | Evidence | Status |
|---|---|---|---|
| E1 | The CI ownership step looks up the branch name in `docs/architecture/h2_packet_ownership.json`. If there is no match it prints "skipping cleanly" and succeeds. | `.github/workflows/ci.yml` at `61a21d4`, step "Packet ownership check (only on a recognized packet branch)", lines 48-65 | VERIFIED by reading; **also observed live on run #545 (2026-12-03, branch `integration/sandbox-network-isolation/b05-h2-comparative-study`): skipped cleanly** |
| E2 | The checker compares the head with `main` using a three-dot diff (`--base` defaults to `main`). A stacked packet (B02, B03 on `b01-base`) would therefore be charged for every lower layer. | `scripts/check_packet_ownership.py` `_changed_files()`, `--base` default | VERIFIED by reading |
| E3 | The checker loads its manifest from the working tree (`REPO_ROOT / docs/architecture/h2_packet_ownership.json`), i.e. from the PR's own copy. | same file, `MANIFEST_PATH`, `_load_manifest()` | VERIFIED by reading |
| E4 | Unlisted files are violations; files named in `shared_files_deferred_to_integration` and files owned by another packet are violations; `allowed_files_conditional` entries print a reminder and pass. | same file, `check_ownership()` | VERIFIED by reading |
| E5 | One test file touches the ownership step: `tests/test_ci_workflow_config.py`, class `TestPacketOwnershipStep` (added by PR #86's CI group). It runs the step's bash with the checker **stubbed** (a `python3` shim), so it tests branch recognition, not the checker's verdicts. One parametrised test, `test_b03_branch_is_not_a_declared_packet_branch_and_the_step_skips_explicitly`, **asserts the skip** (exit 0, "skipping cleanly", checker not run) for B03's PR head branch and for a push to `integration/b03-ci-remediation-20261106`. No test in the tree calls `check_ownership()` or exercises its verdict logic. | `git grep -n "check_packet_ownership\|h2_packet_ownership" 61a21d4 -- . ':!docs'` (full output, 19 hits in six files: `ci.yml` 4, `CURRENT_STATE.md` 4, `PROJECT_INDEX.md` 1, `scripts/check_drift.py` 1, `scripts/check_packet_ownership.py` 7, `tests/test_ci_workflow_config.py` 2); the test class read in full | VERIFIED by reading. "No test exercises the verdict logic" is an inference from the grep: any test importing the module by name would have matched |
| E6 | The only statement of a B-chain boundary is spec §15 / OD-7. No file or check enforces it. | spec §15, OD-7; E1 | VERIFIED by reading |
| E7 | B03's own evidence says its files are "Exactly those two, plus this document (inside the OD-7 boundary)". That covers the B03 product group, not the CI group. | reconciliation document, B03 evidence table, line 924 | VERIFIED by reading |

The H2 manifest and checker stay untouched in this design (they serve the `h2/**` packets).

## 3. What the spec supplies

"Mechanical status" asks one question: can a path or a diff rule be written from the spec text alone?

| Packet | "Files" row (spec §16) | Mechanical status |
|---|---|---|
| B00 | none | EXACT: empty allow-list |
| B01 | one new test file; possibly a shared helper under `tests/core/sandbox/` | DESCRIPTIVE. The file exists on `b01-base` (`tests/core/sandbox/test_network_isolation_contract.py`); pin it |
| B02 | `docker_backend.py` (`_CAPS` only); `test_docker_backend.py` or the new suite; the reconciliation document | `_CAPS` only is HUNK-LEVEL. The two test options are EXACT but alternative. "The reconciliation document" has one match in the tree (`docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md`); the spec does not give its path |
| B03 | the new module; new unit tests | Module EXACT (the B03 scope text names `core/sandbox/backends/_sandbox_network.py`). Tests DESCRIPTIVE (new files under `tests/core/sandbox/`) |
| B04 | the suite from B01; the reconciliation document | EXACT once B01's file is pinned |
| B05 | one study document | DESCRIPTIVE; no path in the spec |
| B10 | `scripts/sandbox/provision_network_isolation.sh` (ruled path); tests for TC-05 and TC-20; the reconciliation document | Script EXACT. Tests DESCRIPTIVE |
| B11 | `docker_backend.py`, `_sandbox_network.py`, `test_docker_backend.py` | EXACT |
| B12 | `docker_backend.py`, `_sandbox_network.py`, tests | Two EXACT, tests DESCRIPTIVE |
| B13 | the B01 suite, the reconciliation document; `KNOWN_ISSUES.md` by its own PR | EXACT once pinned. `KNOWN_ISSUES.md` is an "own PR" rule, not a row for this packet |
| B14 | provisioning artifact, `_sandbox_network.py`, tests | EXACT plus DESCRIPTIVE |
| B21 | `docker_backend.py` (`_CAPS`), tests, the reconciliation document | `_CAPS` HUNK-LEVEL; tests DESCRIPTIVE |
| B22 | the reconciliation document, `handoff.md`, `KNOWN_ISSUES.md` (own PR) | EXACT for two; `KNOWN_ISSUES.md` own-PR rule |
| B30 | `namespace_backend.py`, `test_allowed_hosts.py` and the shared suite; `KNOWN_ISSUES.md` (own PR) | Two EXACT; "shared suite" DESCRIPTIVE |

The global boundary (spec §15, ratified as OD-7):

| Allowed | Not allowed without a new ruling |
|---|---|
| `docker_backend.py`; a new `_sandbox_network.py`; tests under `tests/core/sandbox/`; `scripts/sandbox/`; `docs/architecture/` documents; `KNOWN_ISSUES.md` only through its own PR from `main` | `contracts.py`, `admission.py`, `_net_proxy.py`, the frozen addendum and checklist; `namespace_backend.py` outside B30; any change that adds a `SandboxCapability` value |

Two further points from the text. The frozen base prompt, addendum and checklist are matched **by name only** to `docs/architecture/sandbox-fabric-dockerbackend-implementation-prompt.md`, `...-prompt-addendum.md` and `...-checklist.md` (the spec gives no paths; I did not confirm that these are the frozen copies the rulings mean). Every batch also has to keep `scripts/check_drift.py` green, which is a separate existing gate.

## 4. Contract design (PROPOSED)

### 4.1 Manifest

A new file, separate from the H2 manifest, for example `docs/architecture/sandbox_network_packet_ownership.json` (the name from the second independent review; it is a proposal). Illustrative content, not a ratified list:

```json
{
  "schema_version": "1.2",
  "workstream": "sandbox-network-isolation",
  "control": {
    "note": "Which commit this file and the checker were read from is NOT stored here (4.10)."
  },
  "branch_prefixes": ["sandbox-network-isolation/", "integration/sandbox-network-isolation/"],
  "global_prohibited": [
    "core/sandbox/contracts.py", "core/sandbox/admission.py",
    "core/sandbox/backends/_net_proxy.py",
    "docs/architecture/sandbox-fabric-dockerbackend-implementation-prompt.md",
    "docs/architecture/sandbox-fabric-dockerbackend-implementation-prompt-addendum.md",
    "docs/architecture/sandbox-fabric-dockerbackend-implementation-checklist.md",
    "docs/architecture/sandbox_network_packet_ownership.json",
    "scripts/check_sandbox_packet_ownership.py"
  ],
  "own_pr_only": ["KNOWN_ISSUES.md"],
  "scope_groups": {
    "B03-product": {
      "authority": {"kind": "spec_row", "ref": "spec s16 row B03; OD-7 (s15)", "spec_entry": null},
      "transferable": false,
      "files": [
        {"path": "core/sandbox/backends/_sandbox_network.py", "status": ["A"]},
        {"path": "tests/core/sandbox/test_sandbox_network_guards.py", "status": ["A"]},
        {"path": "docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md", "status": ["M"],
         "state": "pending_ratification"}
      ]
    },
    "CI-remediation": {
      "authority": {"kind": "owner_ruling",
                    "ref": "DQ-1: owner message of 2026-12-03 answering yes; owner instructions of 2026-11-24 and 2026-11-26",
                    "spec_entry": null},
      "transferable": false,
      "files": [
        {"path": ".github/workflows/ci.yml", "status": ["M"]},
        {"path": "scripts/ci_a9_verifier.py", "status": ["A"]},
        {"path": "scripts/ci_docker_engine.py", "status": ["A"]},
        {"path": "scripts/ci_docker_preflight.py", "status": ["A"]},
        {"path": "scripts/ci_junit_manifest.py", "status": ["A"]},
        {"path": "tests/ci/ci-constraints.txt", "status": ["A"]},
        {"path": "tests/ci/pytest-execution-manifest.json", "status": ["A"]},
        {"path": "tests/fixtures/ci/a9/docker_29_4_2_socketcall_blocked.json", "status": ["A"]},
        {"path": "tests/fixtures/ci/a9/lab_host_bypass.json", "status": ["A"]},
        {"path": "tests/fixtures/ci/a9/verified_apparmor.json", "status": ["A"]},
        {"path": "tests/fixtures/ci/a9/verified_selinux.json", "status": ["A"]},
        {"path": "tests/fixtures/ci/junit/README.md", "status": ["A"]},
        {"path": "tests/fixtures/ci/junit/pytest9_all_outcomes.xml", "status": ["A"]},
        {"path": "tests/test_ci_a9_verifier.py", "status": ["A"]},
        {"path": "tests/test_ci_docker_engine.py", "status": ["A"]},
        {"path": "tests/test_ci_docker_preflight.py", "status": ["A"]},
        {"path": "tests/test_ci_junit_manifest.py", "status": ["A"]},
        {"path": "tests/test_ci_workflow_config.py", "status": ["A"]},
        {"path": "tests/core/sandbox/test_docker_backend.py", "status": ["M"], "review": "no-weakening review not redone (report 10.4)"},
        {"path": "tests/core/sandbox/test_seccomp.py", "status": ["M"], "review": "no-weakening review not redone (report 10.4)"}
      ]
    }
  },
  "packets": {
    "B03": {
      "branch": "sandbox-network-isolation/b03-capacity-ipv6-guards",
      "base_sha": "e2266603cf215c301af4a6b47124b44730d41f0f",
      "scopes": ["B03-product", "CI-remediation"]
    },
    "B04": {
      "branch": "integration/sandbox-network-isolation/<placeholder>",
      "base_sha": "<full SHA of the cut point>",
      "scopes": ["B04"]
    }
  }
}
```

Illustrative, not a ratified list. The B03 branch name and its `base_sha` (the `b01-base` tip) are real; the B04 entry and its scope group are placeholders for the shape. The 20 CI paths are the 18 outside §15 plus the two existing product tests, from the classification in §5 and Appendix A. Draft 1 listed the reconciliation document under B03 as an ordinary allowed path; it is not named in B03's row, so v1.2 marks it `pending_ratification` (4.9, rule S3). Because the CI group is declared on the B03 branch only and `transferable` is false, B04 cannot use the DQ-1 ruling. Packets already merged below `b01-base` are recorded as `foundation` (4.13), not as packets.

### 4.2 Verdicts

For every changed file the check reports one verdict, using the diff status as well as the path:

| Verdict | Meaning | Default effect |
|---|---|---|
| OK | In the packet's allowed list with a permitted status (for example a new test is `A`, not `M`) | pass |
| CONDITIONAL | In the packet's conditional list; the condition is printed and must be recorded in the packet's evidence | pass, with a visible reminder |
| BOUNDARY | Inside §15 but not in this packet's row | **fail** (see DQ-2) |
| VIOLATION | In `global_prohibited`, owned by another packet, or outside §15 | fail |
| MANUAL | A constraint the check cannot decide (hunk-level without a rule) | printed and recorded as "NOT VERIFIED"; never reported as OK |

The H2 checker uses the same logic (E4). The additions are the status column, the BOUNDARY tier, and MANUAL. v1.2 adds two more file-level verdicts; 4.14 defines the overall result.

| Verdict | Meaning | Default effect |
|---|---|---|
| OVERLAP | The path matches more than one scope group declared for this branch (4.9, S1) | fail |
| PENDING | The matching entry is `pending_ratification` (4.9, S3) | fail; it is a BOUNDARY until the trusted manifest ratifies it |

### 4.3 Which branch is which

1. **Packet branch:** exact name match to a manifest entry. Run the check.
2. **Undeclared branch under either workstream prefix** (`sandbox-network-isolation/` for the existing B01-B03 branches, `integration/sandbox-network-isolation/` for every new packet under option E): fail with "undeclared packet branch". This is the opposite of E1's skip. (`sandbox-network-isolation/b01-base` is the base and is declared as `kind: base`, not as a packet.)
3. **Branch outside the prefix and outside `h2/**`:** not this check's business. It is reported as "not applicable" in a visible line, not as success.
4. **Other `integration/**` branches** (not under the workstream prefix) are the hard case. Option E needs the `integration/**` name for push-event runs, so the diagnostic candidate and the final candidate sit there too. They are neither packets nor the base, so rule 2 does not catch them. I propose a declared `kind: integration_candidate` with an `includes` list and explicit `integration_files` (for example the hand-resolved `ci.yml` and the updated config test). Unrecognized `integration/**` branches then fail, as the fourth review asked. The diagnostic branch `integration/stack-on-main-diagnostic-20261128` would need a declared entry or an explicit exemption; today it passes only because E1 skips it. See DQ-5 for the unsettled part.

### 4.4 What the diff is compared against (comparison parent)

Each packet entry declares `base_sha`: the full commit SHA at which the branch was cut. It is the **comparison parent**. The check:

1. verifies that `base_sha` is an ancestor of HEAD (otherwise "parent not an ancestor": fail) and computes changes from `base_sha` to HEAD, never against `main` (E2);
2. lists changes with `git diff --name-status --no-renames <base_sha> HEAD`. Draft 1 (and the H2 checker) call `git diff base...HEAD --name-only`. In an experiment (git 2.43.0, a throwaway repository) that form reported a pure rename as the new path only; the deleted old path did not appear. `--name-status --no-renames` reported both. A boundary check must see both ends. The hosted runner's git version is not recorded in the run #545 log, and I did not test it there;
3. in a pull-request run, requires the PR's base tip to descend from `base_sha` (otherwise the parent was replaced: fail), and prints both SHAs;
4. fails closed if it cannot compute the ancestry (for example a shallow checkout).

The comparison parent is not the trusted control reference (4.10). They are different commits in general: the cut point is fixed for the life of the branch; the control reference is whichever trusted revision supplies the rules.

### 4.5 Trust and self-protection

- The manifest, the checker and the workflow step that invokes them are listed as prohibited for every packet except a dedicated ownership-infrastructure packet, and that packet may not carry any other scope group (4.9, rule S5).
- The check reads the manifest and runs the checker from the **trusted control reference** (4.10), not from the checked-out tree. Otherwise a PR can pass by editing the rules it is judged by (E3).
- **Limit, stated plainly:** a pull-request run uses the workflow definition from the PR's own merge, so a PR that edits `ci.yml` can remove or neutralize the step, and a push-event run uses the workflow on the pushed commit. Rev 4's R17 (retained in later revisions) and run #528 are the repository evidence that PR-event workflows here come from the PR's own `ci.yml`. A trusted checker invoked by an editable workflow is therefore a report, not a control. 4.12 says what that means for wording and what could change it. A control that exists only in configuration must not be reported as effective (PROJECT_INSTRUCTIONS §14.4).

### 4.6 Hunk-level rules (`_CAPS` only)

B02 and B21 say "`docker_backend.py` (`_CAPS` only)". A path allow-list cannot express that. Two honest options: (a) an AST rule that parses `docker_backend.py` at the parent and at the head and requires everything except the `_CAPS` assignment to be identical; (b) leave it as MANUAL, recorded as "NOT VERIFIED", with the reviewer checking the diff. Option (a) is new code on the guarding path and needs its own tests. This is DQ-6.

### 4.7 Interaction with the existing config test

`TestPacketOwnershipStep` (E5) asserts that a non-declared branch, including an `integration/**` push, skips with exit 0. Any change that makes such a branch fail or run a different check must change that test in the same commit as the `ci.yml` step, and the change has to be stated as a behaviour change (skip becomes fail for the declared prefix), not presented as a refactor. This is the "updated config test" your step 4 already expects alongside the hand-resolved `ci.yml`, and it is not a weakening of B03's tests: it tightens a CI behaviour. The test lives in a file that exists only in PR #86's CI group (E5), so the ownership packet cannot land before that group or without it in its base. That is an ordering constraint for DQ-4. v1.2 refinement: on `b01-base` the test file does not exist, so nothing there pins the skip; PR #86 adds the whole file (931 lines in its diff against `b01-base`), and one of its tests pins B03's own head branch as undeclared (its assertion message says it must become a recognition test if B03 gains a manifest entry). Whichever side lands first changes a test on the other side; 4.11 lists the sequences.

### 4.8 Output and evidence record

The check prints, per packet run: manifest ref and blob hash, packet id, parent and merge-base, one line per file with its verdict, counts per verdict, and the final result. The packet's evidence record copies that block. Where the check was skipped or not applicable, the record says "ownership NOT VERIFIED" (this is the interim rule from rev 6 and it costs nothing).

### 4.9 Scope groups (composite changes)

PR #86 is one pull request with two independent scopes (report rev 9 §10.4): the B03 product group (14 commits, 3 files) and the CI-remediation group (12 commits, 20 files). They are file-disjoint, and cherry-picking both onto `b01-base` reproduces PR #86's tree, but hosted evidence (run #528) covers only the combined tree. A manifest of the form `branch → packet → allowed_files` cannot say which authority covers which path. v1.2 therefore declares **scope groups** and lets a branch name the groups it may contain.

- **S1 (exactly one).** Every changed path in a diff is classified into exactly one scope group declared for that branch. A path matching two groups is OVERLAP (fail); a path matching none is a VIOLATION.
- **S2 (authority recorded, not inherited).** Each group records its authority: a kind (`spec_row`, `owner_ruling`), a reference and a date. A group declared on one branch gives nothing to another branch that does not declare it. A group with `transferable: false` can be declared on one branch only. The DQ-1 ruling covers the 20 paths of the CI-remediation group and no later packet.
- **S3 (no silent ratification).** An entry marked `pending_ratification` is reported as PENDING and fails until the trusted manifest ratifies it. Draft 1 listed the reconciliation-document edit under B03 as if ratified; B03's row does not name it (§5, E7).
- **S4 (evidence per scope).** The output prints counts per scope group. Where hosted evidence exists for the combined tree only, the record says "scope evidence: combined only".
- **S5 (control changes travel alone; my proposal).** The ownership-infrastructure scope (the manifest, the checker, their tests, the invoking step and the config-test change) is declared only for the packet that introduces or changes it, and that packet may not declare any other group. Reason: a change to the control should be reviewable with nothing else in the diff. The independent review did not ask for this; it is a stricter rule that you may drop.

A path may be allowed in several packets (`test_docker_backend.py` appears in B02, B11 and B12); S1 concerns one diff, not a path's history. The ownership-infrastructure scope is not present in PR #86: its 23 files hold no ownership manifest or checker, only `ci.yml` and the config test that pins the existing step, both in the CI group. The two existing product test files that the CI group edits (`test_docker_backend.py`, `test_seccomp.py`) sit inside §15 but belong to other packets' rows. The report's §10.4 flags them for a no-weakening review that has not been redone, and the manifest carries that flag.

### 4.10 Trusted control reference and comparison parent

Two questions, two commits (a full SHA each, never a branch name):

| | Trusted control reference (TCR) | Comparison parent (CP) |
|---|---|---|
| Question it answers | Which rules and which checker judge this branch? | Against what are this branch's changes computed? |
| Value | A commit SHA, printed with the blob hashes of the manifest and checker read from it | The packet's declared `base_sha` (4.4) |
| May move | Yes, through reviewed changes to the control | No, for the life of the branch; changed only by a reviewed change to the manifest |
| Must not come from | The tree being judged | The branch's own claims about its base |

How the TCR is obtained depends on the event:

- **Pull-request run:** the tip of the PR's base ref at job start, captured and printed as a SHA: the manifest the base branch had before the PR. Its strength is that of the base branch. Today `b01-base` has no branch protection and no ruleset (REST, 2026-12-04: HTTP 404 "Branch not protected"; 0 rulesets), so anyone with write access can move it.
- **Push run (option E's packet runs):** there is no base ref in the event. Anything the pushed tree says about its own control reference is the packet's own claim. The honest rule is that a push-event ownership result is **REPORT-ONLY** unless the TCR can be taken from outside the pushed tree (for example a SHA held in repository settings that only an administrator can change; UNVERIFIED, not set up). Under option E every packet's hosted evidence is a push-event run, because a packet PR into `b01-base` gets no `pull_request` run (report §10.1), so ownership for the packets before the final integration is REPORT-ONLY at best.
- **Neither:** a run that cannot establish a TCR prints "no trusted control reference", and its ownership result is NOT VERIFIED.

### 4.11 Bootstrap: how the control becomes trusted

The control cannot declare itself trusted by landing. Three obligations apply to the change that introduces it, and the change alone meets none of them:

1. **Independent verification** by you of the checker, the manifest, the invoking step and the tests, before the first packet is judged by it.
2. **The adversarial test plan (§7) passes on the introducing commit**, with the results recorded.
3. **A recorded canary:** a deliberately violating branch, judged by the checker read from the TCR, is reported as failing; a deliberately tampering branch (one that edits the step, the manifest or the checker) is reported as described in 4.12.

The sequence problem (report rev 9 §12.12): `tests/test_ci_workflow_config.py` does not exist on `b01-base`; PR #86 adds it, and it pins B03's own head branch as undeclared. Options (PROPOSED):

| Sequence | Meaning | Consequence |
|---|---|---|
| O1 | The ownership infrastructure lands only as part of the final integration, as its own scope group (S5), with the config test updated in the same commit. Before then the check runs, if at all, as REPORT-ONLY | No earlier trust is claimed. Packets before the integration carry "ownership NOT VERIFIED"; your acceptance is the gate |
| O2 | It lands first on `b01-base`, and PR #86's pin is changed inside PR #86's CI group | Changes a group you ratified, so it needs its own authorization. Trust before the integration is that of an unprotected branch (4.10) |
| O3 | The CI group lands first (option D of the report's §10.1) | Settled against in round 1; reopening is a new owner decision |

My lean is O1. It is DQ-4.

### 4.12 Enforcement, and what the output may say

| Mode | Condition | Output header | What a pass may be called |
|---|---|---|---|
| ENFORCED | A tamper test is recorded showing that a PR which edits the invoking workflow, the manifest and the checker is still reported as failing, and the TCR comes from outside the judged tree | `mode: ENFORCED` | "ownership VERIFIED" |
| REPORT-ONLY | Anything less, which is today's situation | `mode: REPORT-ONLY (reason)` | "ownership NOT VERIFIED (report only: no violation seen)" |

Today every B-chain run would be REPORT-ONLY: pull-request runs use the PR's own `ci.yml` (R17, run #528), push runs use the pushed commit's, `b01-base` is unprotected, and there are 0 rulesets.

Candidate mechanisms that could reach ENFORCED, all UNVERIFIED, all needing repository-settings changes that I have not made and will not make without your authorization:

- **(i) A workflow that runs from the default branch** and treats the PR's file list as data. GitHub's documentation (fetched 2026-12-04) says `pull_request_target` takes its workflow file from the base repository's default branch, and that checked-out PR code should only be inspected, never executed. GitHub also announced that `pull_request_target` is blocked by default in public repositories from 2026-12-02 unless an Actions event policy allows it. This repository is public and user-owned, and its Actions policy could not be read from this session (UNKNOWN). The mechanism would put a workflow on `main`, outside the B-chain, which needs its own authorization, and it does not help push-event runs, which have no PR.
- **(ii) A ruleset or branch protection on the base branch** that makes the check required. By itself it does not stop a PR from editing the workflow that reports the check, so it supports (i) rather than replacing it.

Until one of them is verified, the checker is described as a reporting mechanism, and your acceptance of each packet is the actual gate.

### 4.13 Integration candidates, checked by constituent

An integration candidate (the diagnostic branch today, the final candidate later) is neither a packet nor the base. v1.2 declares it with constituents:

```json
"integration_candidates": {
  "stack-on-main-diagnostic": {
    "branch": "integration/stack-on-main-diagnostic-20261128",
    "main_sha": "<main at the cut>",
    "constituents": [
      {"kind": "foundation", "id": "sandbox-fabric and b01-base", "range": ["<from>", "<to>"],
       "verification": "not re-checked"},
      {"kind": "packet", "id": "B03", "range": ["<from>", "<to>"],
       "scopes": ["B03-product", "CI-remediation"]}
    ],
    "integration_files": [
      {"path": ".github/workflows/ci.yml", "authority": "owner step 4, 2026-11-26: hand-resolved ci.yml"},
      {"path": "tests/test_ci_workflow_config.py", "authority": "owner step 4, 2026-11-26: updated config test"}
    ]
  }
}
```

- Every commit between `main` and the candidate belongs to exactly one declared constituent range, or is a declared merge commit. Anything else is UNACCOUNTED (fail).
- Each packet constituent is judged by its own scope groups (4.9) from its own comparison parent (4.4).
- Foundation ranges (the layers below `b01-base`, for example PRs #48, #49, #50 and #84) are recorded with their verification status. "not re-checked" prints as NOT VERIFIED and is never counted as OK.
- Files that exist only because of the merge (the hand-resolved `ci.yml`, the updated config test) must be declared in `integration_files` with their authority. A changed file that is in neither a constituent's scope nor `integration_files` is a VIOLATION. The `integration_files` list must be redone at the final integration, because the `ci.yml` resolution depends on `main` as it stands then (report §10.5).
- Open (DQ-5): check by commit ranges or by a tree diff against `main`. Ranges are exact but break when history is rewritten; a tree diff survives that but cannot attribute a file to a constituent.

### 4.14 Ownership verdicts and test evidence are different things

The overall result of the check:

| Result | Meaning |
|---|---|
| PASS | Every file OK or CONDITIONAL; no MANUAL, PENDING or UNACCOUNTED item; mode ENFORCED |
| REPORT-PASS | The same, but mode REPORT-ONLY: **not** an ownership verification |
| INCOMPLETE | Nothing seen is a violation, but MANUAL, PENDING, foundation or CONDITIONAL items remain; they print as NOT VERIFIED |
| FAIL | Any BOUNDARY, VIOLATION, OVERLAP or UNACCOUNTED item, a parent that is not an ancestor, or a malformed or unreadable manifest |
| NOT-APPLICABLE | The branch is outside both prefixes and `h2/**`; printed as a visible line, never as success |

An ownership result says which files changed under which authority. It says nothing about whether the packet works. Test evidence is reported separately, beside the CI execution result and never instead of it, using the vocabulary of report rev 9 §12.12: BASELINE-COMPATIBLE, TEST-PASSED, TEST-UNVERIFIED, REGRESSION, and ACCEPTED (your decision, not a check output). The baseline of run #545 is one run on one runner image (`ubuntu-26.04`, version `20261129.15.1`); names and failure signatures are both compared; and it never establishes TEST-PASSED for the Docker packets (B10 to B13, B21), which need a provisioned Docker environment.

## 5. Result of applying §15 and B03's row to PR #86 (worksheet)

Method: `git diff --name-status e2266603cf21..cdc16193a854` (PR #86's base `b01-base` to its head), each path classified by the spec's own text: B03 scope names `_sandbox_network.py`; "new unit tests" is read as an `A` file under `tests/core/sandbox/`; §15's Allowed and Not-allowed columns are used verbatim. The worksheet is a throwaway script in the session scratchpad. It is not the checker and it is not proposed as its implementation. Its full output is Appendix A.

| Tier | Count | Files |
|---|---|---|
| In B03's row | 2 | `core/sandbox/backends/_sandbox_network.py` (A), `tests/core/sandbox/test_sandbox_network_guards.py` (A) |
| Inside §15, not in B03's row | 3 | the reconciliation document (M), `tests/core/sandbox/test_docker_backend.py` (M), `tests/core/sandbox/test_seccomp.py` (M) |
| Outside §15 | 18 | `.github/workflows/ci.yml`; `scripts/ci_a9_verifier.py`, `ci_docker_engine.py`, `ci_docker_preflight.py`, `ci_junit_manifest.py`; `tests/ci/ci-constraints.txt`, `tests/ci/pytest-execution-manifest.json`; six files under `tests/fixtures/ci/`; five `tests/test_ci_*.py` |
| Prohibited (`contracts.py` and the rest) | 0 | none |

What this says, and what it does not:

- It matches rev 6's scope split (B03 product group of 3 files; CI-remediation group of 20 files = the 18 above plus the two existing test files). The two views agree.
- **The B03 product group respects OD-7** (E7). Its reconciliation-document edit is not in B03's literal row, which shows the rows are incomplete as written: a strict row-only check would flag it, so the owner has to ratify it in the manifest (DQ-3).
- **The CI-remediation group is outside §15.** You asked for that work (2026-11-24: finish A9, manifest blocking and the remaining issues; 2026-11-26: "resolve CI properly with a hand-resolved ci.yml and updated config test"). What I did not find is that request recorded as a ruling under OD-7, which says anything outside §15 needs a fresh ruling. The spec's rulings stop at OD-9 (October 4). Whether your instructions already count as the fresh ruling was your call, not mine; you answered yes on 2026-12-03 (DQ-1), and the ruling is not yet written into the specification (DQ-7).
- No file of PR #86 touches `contracts.py`, `admission.py`, `_net_proxy.py`, `namespace_backend.py` or the frozen documents, and `core/` has no source change from the CI group (rev 6 §10.4). The result concerns scope, not safety.
- Limits: one diff, one packet. B01's own range, the layers below `b01-base`, and the final integration candidate were not classified (§6 DQ-5).

## 6. Decisions I need from you

| ID | Question | Options and my recommendation | Affects |
|---|---|---|---|
| DQ-1 | **ANSWERED yes on 2026-12-03.** Do your 2026-11-24 and 2026-11-26 instructions count as the fresh OD-7 ruling for the 20-file CI-remediation group? | (a) Yes: record them as a new ruling that names the exact paths (a documentation edit that needs your authorization). (b) No: the group needs its own ruling or its own packet, which is the option D split. I recommend (a) if that was your intent, because it makes the boundary explicit without rewriting history | PR #86, rev 7 §12.9, step 7 of your definition |
| DQ-2 | Is "inside §15 but not in the packet's row" a failure or a visible report? | Strict fail (recommended: the H2 checker already treats unlisted files as violations, E4), with the manifest carrying the exceptions you ratify | every packet |
| DQ-3 | Who pins the descriptive items (B01 file, B03 tests glob, B05 study path, B10/B12/B14 test names, B30 "shared suite"), **and do you ratify the B03 reconciliation-document edit** (inside §15, not in B03's row; E7)? | You review a proposed list; I do not decide names. Until ratified the edit is PENDING and fails. Rows I can pin from the tree without a decision are marked in §3 | manifest content |
| DQ-4 | The bootstrap sequence (O1, O2, O3 in 4.11) and the control reference for push runs (4.10) | O1 (my lean): the ownership infrastructure lands with the final integration and is REPORT-ONLY before it. Under option E, push-event runs cannot be ENFORCED without a control reference from outside the pushed tree | 4.5, 4.10, 4.11 |
| DQ-5 | How do `integration/**` candidates and the already-merged lower layers (PRs #48, #49, #50, #84) count? | Declared candidate with constituents and `integration_files` (4.13); lower layers recorded as a `foundation` range that prints as NOT VERIFIED, not re-checked. Unsettled: check by commit ranges or by a tree diff against `main` | final integration, diagnostic branch |
| DQ-6 | Enforce "`_CAPS` only" by an AST rule, or leave it MANUAL? | MANUAL, recorded as NOT VERIFIED, unless you want the extra code for two packets (B02, B21) | B02, B21 |
| DQ-7 | Record the DQ-1 ruling in the specification as a new OD entry (its own PR, per OD-7)? Until then the manifest cites your message, which is a weaker authority than a specification entry | Yes (the same as decision (i) in the report); until then `spec_entry` is null | CI-remediation scope |
| DQ-8 | Pursue an independent enforcement mechanism (4.12), and when? | Not before the sequence is chosen: it needs repository-settings changes and, for (i), a workflow on `main` | ENFORCED mode |

## 7. Test plan for the eventual checker

Written test-first, with fixtures built from small throwaway Git repositories. Negative cases come first because the control is only effective if it fails when it should:

1. Undeclared branch under either workstream prefix fails (the E1 behaviour reversed), including a new `integration/sandbox-network-isolation/<packet>` name.
2. Unrecognized `integration/**` branch fails; the declared candidate passes.
3. A file owned by another packet, a `global_prohibited` file, a file outside §15, and a `KNOWN_ISSUES.md` change in a packet PR each fail.
4. An `M` where `A` is required fails (for example editing an existing test under a "new unit tests" row).
5. A PR that edits the manifest or the checker is judged by the base ref's copy and fails.
6. A branch whose merge-base is not its declared parent fails.
7. A MANUAL item is printed as NOT VERIFIED and is never counted as OK.
8. Replay: the same inputs give byte-identical output.
9. **Workflow tampering.** A PR that edits the invoking step (skips it, always succeeds, swaps the checker path) and the manifest is judged: ENFORCED mode must still report FAIL; without an independent mechanism the run must carry the REPORT-ONLY header and "ownership NOT VERIFIED", never PASS.
10. **Malformed manifests.** Invalid JSON, missing keys, wrong types, duplicate packet or group ids, unknown status codes, a glob that matches nothing, an empty scope list, a scope id that no group declares, a `base_sha` that is not a full SHA: every one fails closed. None is skipped.
11. **Overlapping scope groups.** A path that matches two groups of one branch is OVERLAP and fails. The same path allowed in two different packets, in separate diffs, passes in each.
12. **Renames.** Rename from an allowed path to a prohibited one, rename out of a prohibited path, and rename between two allowed paths each report both ends and judge each. A rename must never be reported as the new path alone.
13. **Deletions, type changes and mode changes.** Deleting a prohibited or other-owned file fails; deleting an allowed file passes only if `D` is a listed status; a type change (`T`) and a mode-only change fail unless declared.
14. **Incorrect parent SHAs.** A `base_sha` that is not an ancestor of HEAD fails; one that equals HEAD (an empty diff) is INCOMPLETE, not PASS; a PR base tip that does not descend from `base_sha` fails; a shallow checkout fails closed.
15. **Unverified conditions.** MANUAL, PENDING, CONDITIONAL and foundation items are printed as NOT VERIFIED and are never counted as OK; the overall result is never PASS while one remains.
16. **Control-reference integrity.** A checker planted in the PR's tree that always passes is not executed; the output prints the TCR SHA and the blob hashes of the manifest and checker it did run.
17. **Push-event labelling.** A push-event run without an outside control reference prints REPORT-ONLY and its reason.
18. **Constituent accounting.** A commit outside every declared range is UNACCOUNTED; a file in no constituent's scope and not in `integration_files` is a VIOLATION; a foundation range prints NOT VERIFIED.
19. **Scope isolation.** The CI-remediation group declared on B03's branch is rejected on any other branch (`transferable: false`); a diff that adds a path from the ownership-infrastructure scope next to any other group fails (S5, if you keep it).

## 8. Not done, and limits

- No checker, no manifest file and no `ci.yml` change exists. No branch was created or pushed.
- The worksheet covered one diff (PR #86 against `b01-base`). B01, B02 and B04 onward were not classified; they have no branch yet or are outside this analysis.
- Statements about how GitHub picks the workflow file for a PR event rest on R17/run #528 and on general GitHub behaviour that I did not re-test for this design.
- The three frozen documents were matched by file name only (§3).
- I did not look for a ruling outside the tree (for example in a PR comment); "no recorded ruling" in §5 means none in the specification (OD-1 to OD-9), `handoff.md`, or any other file that `git grep OD-7` reaches at `61a21d4`.
- The mechanical status column in §3 is my reading of the spec text. It has not been reviewed by you.
- v1.2 limits. No checker exists, so none of §7 has been run. The rename finding is one experiment in one throwaway repository on git 2.43.0. The statements about `pull_request_target` come from GitHub's documentation and changelog pages as fetched, not from a test, and this repository's Actions event policy could not be read from this session. The statement that a PR-event run uses the PR's own `ci.yml` rests on R17 and run #528. The manifest in 4.1 is illustrative: its 20 CI paths come from the §5 classification, the B04 entry is a placeholder, and the reconciliation-document edit is marked PENDING because no one has ratified it.
- Scope S5 (control changes travel alone) is my proposal, not the independent review's.

## Appendix A. Worksheet output (verbatim)

```
diff e2266603cf21..cdc16193a854: 23 files

[ 1] T1 in packet row (exact path, named in B03 scope)
       A core/sandbox/backends/_sandbox_network.py

[ 1] T1 in packet row (new test under tests/core/sandbox/)
       A tests/core/sandbox/test_sandbox_network_guards.py

[ 3] T2 inside s15 boundary, not in B03 row
       M docs/architecture/sandbox-execution-fabric-existing-code-reconciliation.md
       M tests/core/sandbox/test_docker_backend.py
       M tests/core/sandbox/test_seccomp.py

[18] T3 outside s15 boundary (OD-7: needs a fresh ruling)
       M .github/workflows/ci.yml
       A scripts/ci_a9_verifier.py
       A scripts/ci_docker_engine.py
       A scripts/ci_docker_preflight.py
       A scripts/ci_junit_manifest.py
       A tests/ci/ci-constraints.txt
       A tests/ci/pytest-execution-manifest.json
       A tests/fixtures/ci/a9/docker_29_4_2_socketcall_blocked.json
       A tests/fixtures/ci/a9/lab_host_bypass.json
       A tests/fixtures/ci/a9/verified_apparmor.json
       A tests/fixtures/ci/a9/verified_selinux.json
       A tests/fixtures/ci/junit/README.md
       A tests/fixtures/ci/junit/pytest9_all_outcomes.xml
       A tests/test_ci_a9_verifier.py
       A tests/test_ci_docker_engine.py
       A tests/test_ci_docker_preflight.py
       A tests/test_ci_junit_manifest.py
       A tests/test_ci_workflow_config.py
```
