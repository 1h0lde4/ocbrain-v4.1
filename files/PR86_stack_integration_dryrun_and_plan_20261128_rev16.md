# OCBrain: sandbox stack + B03 integration onto current `main`. Dry-run result and packet plan (rev 16)

**Date:** 2026-12-10 (rev 16; rev 1 and rev 2 were issued on 2026-11-28, rev 3 on 2026-11-29, rev 4, rev 5 and rev 6 on 2026-11-30, rev 7 on 2026-12-03, rev 8 and rev 9 on 2026-12-04, rev 10 and rev 11 on 2026-12-05, rev 12 on 2026-12-06, rev 13 and rev 14 on 2026-12-07, rev 15 on 2026-12-08; all fifteen are superseded)

## Revision notes (rev 16)

Rev 16 records what arrived on 2026-12-09 and 2026-12-10 (the host probe output, two independent reviews attached without instruction, your cgroup preference, and a repository attach that let me read PR state again) and updates the live state. **There is no repository write in this revision.** It also records the three local drafts made at your acceptance of 2026-12-10 (§12.19). Live state re-read on 2026-12-10 by REST at about 10:30Z, again by `git ls-remote` and REST at 15:28Z to 15:35Z, and a third time on 2026-12-11 at 08:28Z to 08:50Z (through the attached repository): `main` **`4fb2de714ebc`** (PR #114 merged 2026-12-10T09:24:29Z as `be7519a3fae7`, the value at the first two reads; PR #134 and PR #135 then merged at 20:11Z and 20:22Z, a test fix and ADR-KERNEL-10 acceptance documentation, with no `ci.yml` and no sandbox path); `b01-base` `e226660`; PR #86 open, not a draft, clean, at `cdc1619` (last updated 2026-11-26); the diagnostic, B05, control and observe branches and the handoff branch unchanged at 15:28Z and again on 2026-12-11 at 08:28Z (`61a21d4`, `4eb5ffc`, `e226660`, `44b735d7d5d8`, `a3ae6e1`); #130 still an open draft at `2dd0134` (cut against the old `main` tip); #133 is new and was rewritten on 2026-12-11 (head `f212639ba180`, five files); #134 and #135 were new and are merged; #129's head moved to `2e945da7b12a`; GitHub reports #130 as `dirty` against the current `main`; 18 open PRs (§2).

| # | Change | Result |
|---|---|---|
| R92 | **`main` moved a sixth time, and again overnight** (§10.5, §10.3). | `be7519a3fae7`: PR #114 (DEBT-028) adds an independent Windows job `workflow-claim-windows` to `ci.yml` (+36) and widens the job-set pin in `tests/test_ci_test_gate.py` to five jobs. Against PR #86's head, `git merge-tree` still shows exactly one content conflict, in `ci.yml`. The hand-resolved `ci.yml` and both job-set pins must now carry the fifth job. On 2026-12-10 at 20:11Z and 20:22Z `main` moved again, to `4fb2de714ebc`, through PR #134 (a one-file test fix) and PR #135 (documentation recording the owner's acceptance of ADR-KERNEL-10: one DEBT-028 row of `KNOWN_ISSUES.md` and two ADR files); neither touches `ci.yml` or a sandbox path, and the merge test is unchanged in kind (one conflict, `ci.yml`). |
| R93 | **The host probe output arrived** (§10.6, §12.18). | A GitHub Codespace (Ubuntu 24.04.5, kernel 6.8.0-1070-azure, Docker 29.9.2, cgroup v2 only, iptables legacy, IPv6 on). My reading, PROPOSED: not capable for B04; plausible for Track A (B10 to B13, B21, B22) with three caveats (legacy iptables, a containerized Docker daemon, IPv6 on). |
| R94 | **B04's cgroup v1 requirement is in the backend, not in the spec** (§10.6). | `NamespaceBackend` hardcodes cgroup v1 paths and files (identical on `main` and `b01-base`); no cgroup v2 code path exists in `core/` or `tests/`; the specification never mentions cgroups. Making it run on a v2 host is a backend change, which B04 forbids, so it is a separate scope. Your 2026-12-10 preference (independence from the cgroup version) is recorded in §12.18 with my assessment (PROPOSED). |
| R95 | **B04's baseline has a provenance problem** (§10.6). | `main`'s `namespace_backend.py` is deny-all and cannot produce the F6 behavior that DEBT-040 and the specification attribute to `NamespaceBackend` "on `main`"; only the stack's version (`533e86d3`, identical at `1b61b69`, `b01-base` and the `sandbox-fabric` tip) can. The spec's B04 Baseline cell names `main`'s file while its Acceptance row describes the stack's per-sandbox /30. A baseline ruling is needed: drafted at your acceptance of 2026-12-10 as OD-14 (PROPOSED, §12.19). Checking the history, I also found that `main`'s `KNOWN_ISSUES.md` records DEBT-023 as resolved through code that `main` has never contained (§10.6). |
| R96 | **Two independent reviews were checked** (§12.18). | The cgroup v2 review and the provenance review: facts verified, two recommendations rejected or corrected with evidence (v2 inside B04; the `1b61b69` pin). Inputs, not decisions. |
| R97 | **PR states and file lists re-read by REST** (§2, §10.3). | PR #86 and #130 as recorded; #114 merged; #133 new (token-ACL script); #134 new (one test file, opened 15:03Z); #129's head moved; #132 (not in rev 15) adds two dependency lines to `requirements.txt` and `pyproject.toml`; #120 and #121 change `KNOWN_ISSUES.md`. This replaces the git-ref-only checks I made earlier on 2026-12-09 and 2026-12-10, which could not show open or draft state. Later moves: #133 was rewritten and #134 and #135 merged by 2026-12-11 (§10.3). |
| R98 | **Two small corrections** (§12.17, §13). | `patch -p0` in §12.17 is `patch -p1`. The README's "1,170 lines" for rev 15 is accurate (`wc -l` gives 1,170); the handoff's note that the line count was inaccurate did not reproduce. |
| R99 | **Three local drafts at your acceptance** (§12.19). | OD-14 and OD-15 with spec patch v3 (applies both ways), a host runbook for a disposable cgroup v1 host, and a proposed ADR for host-interface independence. All PROPOSED; nothing ruled, applied, committed or pushed. |
| R100 | **Still waiting on you** (§12.18, §12.19). | Rulings on OD-14 and OD-15, the three read-only host commands, the ADR's four questions, the DQ-3 list, spec draft v2, the observe-branch deletion, the disposition of the two `KNOWN_ISSUES.md` statements of §10.6, and any authorization to start B04 or Track A. |

## Earlier revision notes (rev 15, retained)

Rev 15 records your four answers of 2026-12-08 and updates the local drafts to match. **There is no repository write in this revision.** Live state re-read at 2026-12-08T07:22Z by `git fetch`, `git ls-remote` and REST: `main` `5642362` (push run 558 succeeded); `b01-base` `e226660`; PR #86 open at `cdc1619` (clean, last updated 2026-11-26); the B05, control and diagnostic branches unchanged (`4eb5ffc`, `e226660`, `61a21d4`); the same 16 open PRs as in rev 14, with #130 still a draft at `2dd0134`; eight `integration/*` branches, the observe branch still at `44b735d7d5d8`.

| # | Change | Result |
|---|---|---|
| R87 | **Your 2026-12-08 answers are recorded** (§12.17; in memory). | Host: you run the probe yourself. OD-12: the whole chain. B22's `handoff.md`: add a ruling. PR #130: plan around it and change nothing. |
| R88 | **Specification draft v2** (§12.17). | OD-12 now covers B10, B11, B12, B13, B21 and B22 and records the stacking (B11 on B10, B12 on B11, B13 on B12, B21 on B13, B22 on B21); their "merged" baselines are annotated; OD-13 (B22 may change `handoff.md`, for B22 only) is added. 59 lines, +15/-9 (v1: 38 lines, +10/-5, kept unchanged). Applies cleanly to `b01-base`'s file and reproduces the v2 copy byte for byte. Not applied, branched or pushed. |
| R89 | **The DQ-3 list is at v2** (separate file). | D3-15 and finding F-1 record your decision to add a ruling. |
| R90 | **PR #130 is planned around** (§10.3, §11, §12.17). | §11 item 1 and the watch-list row now say that if #130 lands first, `ci.yml` and both job-set pins take its `windows-frozen-smoke` job and the `ci.yml` stage repeats. I commented nowhere and changed nothing on #130. |
| R91 | **Still waiting on a host** (§12.17). | You run `host_capability_probe.sh`. No host is shown capable until its output arrives. |

### Earlier revision notes (rev 14, retained)

Rev 14 records your answers of 2026-12-07 ("Continue, ask what you need") and what I did with the three actions you authorized. **One repository write was attempted and refused; nothing in the repository changed.** Live state re-read after a long pause at 2026-12-07T23:34Z by `git fetch`, `git ls-remote` and REST (an earlier read at 11:10Z gave the same values): `main` `5642362` (push run 558 succeeded); `b01-base` `e226660`; PR #86 open at `cdc1619` (clean, last updated 2026-11-26); the B05, control and diagnostic branches unchanged; **16 open PRs: the 15 of rev 13 plus a new draft, #130 (R86)**; eight `integration/*` branches on the remote, including `integration/b03-ci-observe-20261125` at `44b735d7d5d8`.

| # | Change | Result |
|---|---|---|
| R78 | **Your 2026-12-07 answers are recorded** (§12.16; in memory). | Host for B04 and Track A: GitHub Codespaces. DQ-2, DQ-3, DQ-5 and DQ-6: my four defaults accepted. Spec edits: draft locally, then review. Authorized now: read the Actions and branch-protection settings, delete the observe branch, draft the enforcement workflow locally. Not stated: authorization to start B04 or Track A. |
| R79 | **Codespaces cannot be used from this session** (§12.16, §10.2). | `user/codespaces` HTTP 403 ("sessions are bound to their configured repositories"); the repository-scoped Codespaces endpoints HTTP 403 "Resource not accessible by integration"; the Codespaces and dev-tunnel hosts refused by the session proxy. No codespace was created and I did not look for a way around the refusals. Still no host shown capable. |
| R80 | **The observe-branch deletion was refused** (§12.16). | `git push --delete` returned HTTP 403 twice. The branch is intact at `44b735d7d5d8` (re-read 2026-12-07T23:34Z). A verified bundle of it exists and is delivered with this revision. The one-line command for you is in §12.16. |
| R81 | **Settings read, read-only** (§12.16). | 0 rulesets; `b01-base` unprotected; `main` protected (required checks `tests` and `drift-and-ownership`, strict, enforce_admins, no required reviews, no force pushes or deletions). The Actions permissions and event policy are UNKNOWN: the proxy refuses every `actions/permissions` path. |
| R82 | **Spec edits drafted locally** (§12.16). | A 38-line diff (+10/-5) adding OD-10 (the 20-file CI group), OD-11 (DG-1(a)) and OD-12 (T-A1), the DG-1 decision text, and a note on B10's and B11's B03 baseline. It applies cleanly to `b01-base`'s file (`patch --dry-run`). Not committed, branched or pushed. Three open points for you are in §12.16. |
| R83 | **Enforcement workflow drafted locally** (§12.16). | A `pull_request_target` reporting workflow plus a README with five preconditions. Parsed as YAML only; not linted, not run, and it calls a checker that does not exist. REPORT-ONLY by design; it gates nothing. |
| R84 | **The DQ-3 list is written** (§12.16, separate file). | 16 rows over B04, B05, B10 to B14, B21, B22 and B30, and three findings. **F-1: B22 names `handoff.md`, which section 15 does not allow**, so B22 cannot touch it without a fresh ruling. |
| R85 | **A host probe script exists** (§12.16, separate file). | Tested only in this session's container: Docker client present but no daemon, root with passwordless sudo, iptables nf_tables, no `ip`. That agrees with §10.2 and is not a candidate host. |
| R86 | **New since my first read: PR #130 (draft, yours) changes `ci.yml`** (§10.3, §12.16). | Opened 2026-12-07T15:36Z against `main`: 44 files, +2901/-1392; no sandbox, `scripts/`, `tests/ci` or drift path. Its `ci.yml` hunks (a step in an existing job and a new `windows-frozen-smoke` job) fall outside both conflict regions of the candidate's `ci.yml` merge, so textually it adds no conflict. **Semantically it matters: `main`'s `tests/test_ci_test_gate.py::test_ci_job_set_and_permissions_are_the_expected_ones` pins the exact job set, and #130's own CI (run #607) fails it**, together with two of #130's new packaging tests (3 failed in `tests (3.12)`). PR #86's `test_ci_workflow_config.py` pins the job set too. I changed nothing on #130. |

### Earlier revision notes (rev 13, retained)

Rev 13 records your answer on the Track A base (T-A1, 2026-12-06) and two moves in the repository since rev 12: `main` moved a fifth time (PR #128) and dependabot's PR #113 was replaced by #129. **There is no repository write in this revision**: no branch, push, PR, merge, `ci.yml` change or deletion. Live state at 2026-12-07T00:09Z: `main` `5642362` (push run 558 succeeded); `b01-base` `e226660`; PR #86 open at `cdc1619` (clean, last updated 2026-11-26); the B05, control and diagnostic branches unchanged; 15 open PRs (#32, #33, #86, #90, #91, #102, #107, #112, #114, #115, #118, #120, #121, #123, #129).

| # | Change | Result |
|---|---|---|
| R74 | **T-A1 is your answer** (§12.15, §12.10 row m). | Track A packets (B10 to B13, B21, B22) are cut from PR #86's head, reading "B03 merged" as "present in the packet's ancestry", recorded as a deviation; F2 is reopened for those packets only. It is in memory. Nothing is cut: Track A is not authorized and no host is shown capable. |
| R75 | **A fact that makes T-A1 workable, verified** (§12.15). | PR #86's head `ci.yml` keeps the push filter `main`, `h2/**`, `integration/**`, so a Track A packet branch named under `integration/**` gets a push-event run of PR #86's workflow, which provisions the test image. A pull request from a packet into PR #86's branch would get none (its pull-request filter lists only `main` and `sandbox-network-isolation/b01-base`). |
| R76 | **`main` moved a fifth time** (§2, §10.5). | `5642362`: PR #128, "fix(runtime): C-a" (`core/runtime/execution_runtime.py` +31/-6 and one new 299-line test file). No workflow, script or sandbox path. Still exactly one content conflict with the candidate (`ci.yml`); the candidate is 87 ahead and 22 behind. The only stack-side mention of `ExecutionRuntime` is a docstring line in `core/sandbox/backend.py`, present on both sides. |
| R77 | **#113 closed unmerged; #129 replaces it** (§10.3). | The same `softprops/action-gh-release` bump (3.0.3 to 3.0.5) in `release.yml` (1 file, +1/-1), open against `main`. |

### Earlier revision notes (rev 12, retained)

Rev 12 follows your selection of T-FW (DG-1(a)). I read the specification's Track A rows (as stored at `b01-base`, `e226660`; identical at PR #86's head) to see what the selection means for the base and the CI of the Track A packets, and I found two things rev 11 did not record, and one wording of mine that overstated. **There is no repository write in this revision**, no branch, push, PR, merge, `ci.yml` change or deletion, and nothing here is recorded as your decision. Live state after 17:16Z on 2026-12-06: **`main` moved a fourth time, to `219651c`** (PR #127, documentation only, merged 2026-12-05 22:32Z; `ci.yml` unchanged); `b01-base` `e226660`, PR #86 open at `cdc1619` (clean, last updated 2026-11-26), the B05, control and diagnostic branches unchanged; 15 open PRs (#127 is no longer among them).

| # | Change | Result |
|---|---|---|
| R69 | **A wording of mine in rev 11 overstated the host position** (§12.14, §10.2). | Rev 11 wrote that §10.2 "shows none" and that Track A is "BLOCKED on a provisioned host". What §10.2 shows is that no host is **shown capable**; the hosted runner's root or `sudo`, iptables and cgroup layout for B10 to B13 were never checked (UNKNOWN), so it is neither ruled out nor shown. Corrected in place in §12.14. |
| R70 | **The specification's B10 and B11 baselines say "B03 merged"** (§12.15). | Spec lines 398 and 417 (B12 and B13 chain on "B11 merged" and "B12 merged"). PR #86 is open into `b01-base` and DO NOT MERGE, so the literal baseline cannot hold before the integration. Not previously recorded. |
| R71 | **B11 to B13 cannot show their hosted-CI acceptance from a packet cut from `b01-base`** (§12.15). | The test-image provisioning (the workflow step, `scripts/ci_docker_preflight.py` and its test) exists only in PR #86's CI group; runs #545 and #554 show the red baseline. F1, which you accepted, excludes packets that change Docker-backed behavior, and B11 to B13 do (`docker_backend.py`). |
| R72 | **One new decision, T-A: the base for Track A packets** (§12.15, §12.10 row m). | Options T-A1 to T-A3, my lean T-A1 as a lean. It reopens F2, which you said needs your explicit say. It blocks cutting any Track A branch, not planning. |
| R73 | **`main` moved a fourth time** (§2, §10.3, §10.5). | `219651c`: PR #127, two documentation files (`CURRENT_STATE.md` +2, `KNOWN_ISSUES.md` +1), no change to `ci.yml`. Still exactly one content conflict with the candidate (`ci.yml`); the candidate is 87 ahead and 21 behind. No option changes. |

### Earlier revision notes (rev 11, retained)

Rev 11 records your answers to the rev 10 questions (2026-12-05, §12.14) and the one repository write they authorized: a control branch at `b01-base`'s exact commit, its hosted run, and the comparison of that run with run #545. **Repository write in this revision: one new branch, `integration/sandbox-network-isolation/b01-base-control-baseline`, at `e2266603cf21` (no new commit, no force, no PR).** Nothing else was pushed, merged, deleted or changed; no `ci.yml` change, no specification or project-document edit. Live state after the push: `main` `76b6514`, `b01-base` `e226660`, PR #86 `cdc1619` (open, clean), the B05 branch `4eb5ffc`, the diagnostic branch `61a21d4`.

| # | Change | Result |
|---|---|---|
| R64 | **Your round-4 answers are recorded** (§12.14, §12.10). | DG-1: T-FW (DG-1(a)). Ownership bootstrap: O1. F1: accepted as an interim diagnostic only. Confirmed: CI evidence on both Python 3.11 and 3.12; recording the DQ-1 ruling in the specification (decision only); pursuing independent enforcement (decision only); the control branch. Your answers are in memory. The second attachment's set was not adopted wholesale; only your answers count. |
| R65 | **DG-1 is selected, and nothing in Track A has started** (§12.14). | The conditionals "if DG-1 selects T-FW" in §1 item 9 and §10 are now satisfied. Track A stays blocked on a host that passes the Docker and iptables preflight (§10.2), and you have not authorized starting it. The selection is not written into the specification. |
| R66 | **Control run #554 reproduces run #545's failure set** (§12.14). | Run #554 (push, exact `b01-base` commit): `76 failed, 1989 passed, 27 skipped, 1 xfailed`. The same 76 test names and the same signatures as run #545 (0 new, 0 gone, 0 changed): BASELINE-COMPATIBLE, never acceptance. Rev 8's inferred statement that the failures also occur without the study document is now tested once. |
| R67 | **An ambiguity in my own question, disclosed** (§12.14). | My preamble said any branch would need its own go; the control-branch option said it authorizes one branch. I took the option text as controlling. |
| R68 | **Stale conditionals and "my reading" statements annotated** (§1, §9, §10, §12.9, §12.10, §12.12, §12.13, §13). | Annotated with "Rev 11", not rewritten, so each earlier statement stays traceable. |

### Earlier revision notes (rev 10, retained)

Rev 10 evaluates a second attachment that arrived on 2026-12-05 at 14:03Z without instruction: another reviewer's reading of rev 8 that ends in a proposed "consolidated owner response", a set of decisions for you to give me. **It is input, not an owner statement. None of its recommendations is recorded as your decision, in this report or in memory, and none has been acted on.** One disclosure: the attachment's text was no longer in my working context when I wrote this (a context compaction removed it, and I found no copy on disk). I checked its claims from the notes I took when I read it. If I describe it wrongly, re-attach it and I will correct §12.13. Live state after 21:00Z on 2026-12-05 is unchanged from rev 9. **There is no repository write in this revision.** No branch, push, PR, merge, `ci.yml` change or deletion.

| # | Change | Result |
|---|---|---|
| R60 | **The attachment's checkable claims were verified** (§12.13). | `main`'s `ci.yml` triggers and the ownership step's clean skip on an undeclared branch hold (read at `76b6514`). Its H2 marks (P2, I2, L3, L4, I1) match the B05 study. |
| R61 | **Five points where the evidence does not carry a recommendation as I read it** (§12.13). | DG-1(a) rests on an unequal comparison; P3 is OPEN and C3 is present, so any decision text must carry those marks; O1 sits uneasily with "mechanical" and with "finish B04 to B13, then integrate once"; a clean control baseline needs a branch you have not authorized; an AST rule for `_CAPS` is new build work (DQ-6). |
| R62 | **No finding of rev 9 changed.** | §12.12 stands. Rows h, j and k of §12.10 stay as written; row l is added. |
| R63 | **Live state re-verified, unchanged.** | `main` `76b6514`; PR #86 open at `cdc1619`, clean, last updated 2026-11-26; `b01-base` `e226660`; the B05 branch `4eb5ffc` (no PR); the diagnostic branch `61a21d4`; the same 16 open PRs as at 13:52Z. |

### Earlier revision notes (rev 9, retained)

Rev 9 evaluates an independent review of rev 8 (attached without instruction; verdict "NEEDS CORRECTION", six points, next milestone "contract v1.2"). I checked every point against the run #545 log, the repository and this report (§12.12). All six hold in substance, one is stronger than the review states, and one needs a qualification. Live state at 2026-12-05T13:52Z: `b01-base` `e226660`, PR #86 open at `cdc1619` (clean), the diagnostic branch at `61a21d4`, the B05 branch at `4eb5ffc` (no PR), `main` at `76b6514`. **There is no repository write in this revision.** No branch, push, PR, merge, `ci.yml` change or deletion.

| # | Change | Result |
|---|---|---|
| R52 | **The independent review was verified point by point** (§12.12). | Points 1, 2, 3 and 5 are correct (point 2 more so than stated); point 4 is correct but mostly already stated (F3 is option D); point 3's ordering constraint was half-stated in the design (§4.7) but not resolved. Disposition table in §12.12. |
| R53 | **Correction to rev 8's account of run #545** (§12.11, §12.12). | Rev 8 called the whole red run a baseline reason and named "the A9 test". By message text: **71 of the 76 failures name the missing `alpine:3` image**; 4 D-10 injector tests are inferred to follow from it (not shown); **1** (`test_af_alg_is_unreachable_on_this_host_regardless_of_seccomp`) has a different cause: the hosted kernel created an `AF_ALG` socket, so the test's premise failed, and PR #86's CI group removes that test. No A9 or `AF_VSOCK` test is among the 76. |
| R54 | **Stale DQ-1 text removed** (§9 row 7, §11 item 5, §12.9, §12.10). | DQ-1 is answered. Requirement 7 stays OPEN for other evidence gaps; ownership stays NOT VERIFIED. |
| R55 | **"Settled" changed to "my reading"** (§9 row 4, §10.5, §12.10 row e, §12.11). | Rev 8 wrote "evidence policy settled: both interpreters". Your "yes" answered an either/or question, so both interpreters is my reading, not a confirmed decision. M1 stays PROPOSED integration work, not done, not verified. |
| R56 | **F-options clarified and F1 narrowed** (§12.10 row h, §12.11, §12.12). | F3 is option D, settled against in round 1; F2 adds a PR #86 ancestry dependency. F1 is an interim diagnostic for packets that cannot change Docker-backed behavior, never acceptance evidence; its baseline is one run on one runner image. |
| R57 | **Bootstrap circularity confirmed and refined** (§12.12). | The config test with the ownership pin exists only in PR #86's CI group (absent on `b01-base`) and pins B03's own head branch as undeclared. Three sequences O1 to O3; my lean O1; your decision (DQ-4, §12.10 row j). |
| R58 | **Ownership design v1.2 delivered, design only** (§12.9, §12.12). | Adds scope groups, SHA-pinned control and comparison references, bootstrap options, enforcement limits, candidate constituents, verdict semantics, and a rename gap I found by experiment in the existing checker's diff call. Nothing is built. |
| R59 | **`main` moved a third time** (§10.5, rev 9 update). | `76b6514`: PR #126, documentation only. Still exactly one content conflict (`ci.yml`); the candidate is 87 ahead and 20 behind. |

### Earlier revision notes (rev 8, retained)

Rev 8 records your round-3 answers ("Yes, yes for b05, yes for dq-1 and ci evid"), the push of the B05 branch and its hosted run, and a second move of `main`. Live state at 2026-12-04T00:31Z: `b01-base` `e226660`, PR #86 open at `cdc1619` (clean), the diagnostic branch at `61a21d4`, the new B05 branch at `4eb5ffc`, and `main` at `9e50e37`. **The only repository write in this revision is the push of one new branch, `integration/sandbox-network-isolation/b05-h2-comparative-study` (authorized).** No PR, merge, probe, specification edit, `ci.yml` change or deletion.

| # | Change | Result |
|---|---|---|
| R45 | **Your round-3 answers are recorded** (§12.11). | Working-time reading of the B05 ceiling confirmed; B05 branch and push authorized; DQ-1 yes; CI evidence "yes" to an either/or question, which I read as both interpreters. The last two are my readings; correct them if wrong. |
| R46 | **B05 is on a branch** (§12.11). | `4eb5ffc`, one added file, parent `b01-base`, no PR; verified by REST; drift check 15/15 locally; secret scan clean. |
| R47 | **The hosted run on that branch (#545) is red** (§12.11). | `76 failed, 1989 passed`. **Rev 9 correction:** 71 of the 76 failures name the missing `alpine:3` image; 4 D-10 injector failures are inferred from it; 1 `AF_ALG` kernel test has a different cause (§12.12). Rev 8's phrase "the A9 test" was wrong. `b01-base`'s workflow provisions no Docker image. The added file is documentation only. **Consequence: every packet branch cut from `b01-base` starts red under option E.** |
| R48 | **`main` moved a second time** (§10.5, rev 8 update). | `9e50e37`: PR #124 (memory G4) and PR #125 (a print-only step in `ci.yml`'s `tests_matrix`). Still exactly one content conflict (`ci.yml`), 84 `main`-side files, nothing under sandbox paths; the candidate is now 87 ahead and 18 behind. |
| R49 | **DQ-1 answered yes** (§12.9, §12.11). | The 20-file CI group has an owner ruling behind it; ownership no longer argues for option D. The specification is not edited; recording the ruling there is decision (i). |
| R50 | **CI evidence on both interpreters** (§10.5, §12.11). | **Rev 9: my reading of an either/or "yes", not a confirmed decision.** If it is what you meant, it is M1's evidence policy for the final integration. M1 is PROPOSED; nothing built. |
| R51 | Ownership design: E1 now observed live. | On run #545 the ownership step skipped on a real packet-branch name. |

### Earlier revision notes (rev 7, retained)

Rev 7 records what happened after your round-2 answers (B05 four-hour ceiling, DG-1 order, mechanical ownership, warnings accepted), and what I found when I re-checked live state before writing it. **Nothing was pushed, created, merged, deleted or changed on GitHub in this revision.** Live state at 2026-12-03T02:33Z: `b01-base` `e226660`, PR #86 open at `cdc1619` (clean), the diagnostic branch at `61a21d4`, and **`main` moved** to `e08f77e` (§10.5).

| # | Change | Result |
|---|---|---|
| R38 | **Your round-2 answers are recorded** (§12.7). | B05 authorized with a four-hour ceiling and no branch or push; DG-1 needs only B01 and B05; sandbox-packet ownership must be mechanical (design now, ask before building or changing `ci.yml`); the 14 warnings are accepted and recorded with no test or CI change. |
| R39 | **B05 is delivered as a local draft** (§12.8). | One study document, 1,233 lines, 12 sub-questions each marked VERIFIED, UNVERIFIED or OPEN with its evidence and environment; real Docker 29.10.0 experiments on a Firecracker VM. No design chosen. Not branched, not pushed. Two things need you: whether my reading of the ceiling (working time, about 35 minutes, not wall-clock) is right, and whether the study may go on a branch. |
| R40 | **`main` moved and the reopen condition of §10.3 fired** (§10.5). | One commit, `e08f77e` (PR #122): `tests` becomes an aggregate over a Python 3.11/3.12 matrix and per-interpreter completion receipts. `git merge-tree` against it still shows exactly one content conflict (`ci.yml`) and no change under sandbox paths, but **my hand-resolution no longer applies and the new one is a design question**, not a text merge. |
| R41 | **First evidence on Python 3.11** (§10.5). | Main now runs 3.11. PR #86's head: all 315 Python files compile under 3.11.18; a six-file subset (B03 guards and the CI group's tests) gives 703 passed under 3.11.18. Indicative only: no full suite, no hosted 3.11 run of the stack. |
| R42 | **Ownership design drafted** (§12.9). | The spec's "Files" rows are not mechanical as written; applying §15 (OD-7) to PR #86's 23 files gives 2 in B03's row, 3 inside §15 but outside B03's row, 18 outside §15; the config test pins today's skip; a check that lives in its own PR can be edited by that PR. Six decisions (DQ-1 to DQ-6) are yours. Design only. |
| R43 | **Watch list updated** (§10.3). | #122 landed. New or changed since rev 6: #123 (touches `tests/core/sandbox/test_namespace_backend.py`, a reopen path), #124 (memory backend only), and #114, #115, #118, #120, #121 checked: no overlap. |
| R44 | Warnings (§12.3). | Closed by your answer: accept and record; nothing changed. |

### Earlier revision notes (rev 6, retained)

Rev 6 answers a fourth independent review. I re-checked live state after a pause first: `main` `cc446f8`, `b01-base` `e226660`, PR #86 open at `cdc1619`, the diagnostic branch still at `61a21d4`, no new branch or PR in the stack. Then I checked each claim against the code, the specification and the API. Nothing was pushed, created, merged or deleted in this revision.

| # | Change | Verdict on the review's claim |
|---|---|---|
| R28 | The #528 explanation is confirmed, and the limit line in §13 is corrected. | Holds, and I had it in rev 4 (R17). Run #528 now **demonstrates** the documented behavior here: PR #86 targets `b01-base`, whose own `ci.yml` lists only `main`, yet it got a `pull_request` run, so the PR's own workflow file was used. Qualification: "a basis for subsequent PRs after the change reaches the target branch" cannot happen while PR #86 is DO NOT MERGE, and option E does not depend on it. |
| R29 | §10.3 now lists the 13 `main`-only `core/` files and adds two stronger static results. | Holds, and the review's file lists match mine (13 `main`-only core files; 7 stack-side `core/sandbox` paths). Candidate vs `main` is 87 ahead, 0 behind (API-verified). Its worry that shared infrastructure may matter semantically is answered more strongly than rev 5 did: the transitive import closure of `core/sandbox/` (13 non-test modules) contains **none** of `main`'s changed modules, and **no Python file outside `tests/` and `core/sandbox/` references `core.sandbox` at all**, by import or by string. |
| R30 | Ownership: skip confirmed; recommendations recorded (§12.6). | Holds. Already R25. The checker text matches the review's quote. The sandbox-ownership data can be derived from the spec's per-packet "Files" rows; building or adopting a checker, or making the skip visible in `ci.yml`, is CI scope that needs your authorization. |
| R31 | **B04 environment and preflight weakness verified** (§10.2). | Holds. `NamespaceBackend` runs `unshare --user --map-root-user --mount --pid --fork --net --uts` and uses cgroup v1 **memory and pids** controllers. The repo's `_namespaces_available()` in `test_allowed_hosts.py` checks user and net namespaces, `ip netns list` and the memory directory only; the preflight in `test_namespace_backend.py` checks user and net namespaces and the memory directory only. Neither checks the pids controller or the mount, pid and uts namespaces. Qualification: spec B04's file list is the B01 suite and the reconciliation document, so the stronger gate belongs in TC-17's own gate, not in those two existing files. |
| R32 | **A spec ordering ambiguity that decides whether B04's host blocks Track A** (§10, §12.6). | New. The dependency table says DG-1 needs B01 and B05 only; the Oct 4 "Ruled execution order" says "B00; then B01, B02, B03 and B05; then B04; then DG-1". B05 does not wait for B04 on either reading. Whether DG-1 waits for B04 is your ruling. |
| R33 | **B10 to B13 and B21, B22 are conditional on DG-1(a)** (§1 item 9, §10). | Holds, and my "principal objective" wording in rev 4 was too unconditional. The spec runs P2 only after DG-1(a), and "no effort goes into the firewall path before H2 has been evaluated". Your sequence answer, "Finish B04 to B13, then integrate once", presumes DG-1(a). |
| R34 | A9 handling (§12.6). | Agreed with my existing default: a green verdict needs no separate owner disposition. Qualification: the verifier states its own limit ("a measurement of this host at this time, nothing more"), so it is a per-run record; the stale A9 row in `main`'s `KNOWN_ISSUES.md` is a separate documentation question (OD-7, own PR). |
| R35 | Warnings (§12.3, §12.6). | Same recommendation as mine: accept as non-blocking, record the metadata loss, do not touch unrelated tests. I do not adopt the review's invented label. |
| R36 | **Open PRs into `main` that touch reopen-condition paths** (§10.3). | New, found while checking: draft #107 (`ci.yml`, `scripts/ci_test_gate.py`, `scripts/ci_gate_report.py`, two tests), draft #112 (changes the `_api_auth_opt_out` fixture in `tests/conftest.py`), #113 (`release.yml`), #33 and #32 (`requirements.txt`). Nothing merged; watch list only. |
| R37 | Not reproduced or not established. | "112 B03 tests": `test_sandbox_network_guards.py` collects 224 items here, and I did not find 112 in the PR body; immaterial. The review says it did not read the job logs; I did (§12.3). Whether the docs say a push-event check shows on a PR: the GitHub page I fetched ("About status checks") does not say, so that stays UNKNOWN for option E until the first packet shows it. |

### Earlier revision notes (rev 5, retained)

Rev 5 records what happened after you answered the three rev 4 questions: **push the diagnostic candidate (yes)**, **packet CI scheme: option E** (`integration/**` branch names), **B05: not yet**. I did exactly the authorized push and nothing else: no PR, no merge, no packet branch, no probe, no change to branch protection or project documents, and the branch is still on the remote.

| # | Change | Result |
|---|---|---|
| R21 | **Diagnostic push executed** (§12.3). | Commit `61a21d4f243a65cb63a1da728c0dd0dd904fd8cc` to the new branch `integration/stack-on-main-diagnostic-20261128`. Before the push I re-verified the local SHA, tree `0336524f…`, both parents, and that the remote branch did not exist. After it, the REST API shows the same SHA, tree and parents on the remote, no PR for the branch, `main` still `cc446f8`, PR #86 still open at `cdc1619`. One plain push of one new ref; no force. |
| R22 | **Hosted result: green** (§12.3). | Run 46327936598 (number 535, event `push`): `drift-and-ownership`, `tests`, `typecheck-b03`, `token-acl-windows` all `success`. In `tests`: 3349 passed, 18 skipped, 9 xfailed, **0 failed** (346 s); A9 `MITIGATION_VERIFIED`; JUnit manifest check GREEN; execution-checks verdict GREEN; every step success; six artifacts uploaded. |
| R23 | **Comparison with `main` and the PR head** (§12.3). | `main` run #523: 2521 passed, 14 skipped, 1 xfailed (2536). PR head run #528: 2780, 18, 9 (2807). Candidate run #535: 3349, 18, 9 (3376). The candidate's total equals the total my local clean run collected on the same tree (3234 + 52 + 89 + 1 = 3376), so the hosted and local inventories match. The 18 skips and 9 xfails equal the PR head's. No failure in any of the three runs. |
| R24 | **New observation, not a failure: 14 extra pytest warnings** (§12.3). | The candidate run has 17 warnings against 3 on `main` #523 and on the head #528. The 14 extra are `PytestWarning: record_property is incompatible with junit_family 'xunit2'`, from `tests/test_debt042_fts5_literal_queries.py:166`. That file exists only on `main` (DEBT-042) and calls `record_property("sqlite_version", ...)`; the stack's CI step pins `-o junit_family=xunit2`. The property is dropped from the JUnit XML. The manifest checker ignores `properties` children, which is why it stayed GREEN. This is an interaction of two changes that neither side shows alone, and my local failure-set comparison could not see it because it compares failures, not warnings. Disposition open (§12.3). |
| R25 | The ownership half of `drift-and-ownership` **skipped**, as rev 3 predicted (§12.3). | Log: "Branch 'integration/stack-on-main-diagnostic-20261128' is not one of this manifest's declared packet branches ... skipping cleanly". The green job is a drift verdict only. |
| R26 | Your answers recorded (§10.1, §12.2, §12.5). | Option E is chosen; B05 waits. One unknown remains for E and I will demonstrate it on the first real packet rather than assume it: how a PR's checks list shows a push-event run for its head commit. |
| R27 | §11 and §10.3 updated. | The final procedure now compares the pytest warning summary as well as the failure set. |

### Earlier revision notes (rev 4, retained)

Rev 4 answers a third independent review. I checked its claims against the live repository, the GitHub API, the accepted specification, and a scratch clone before accepting any of them. Several hold and are now in the plan; two premises do not hold and I say why. The review is an input, not an authorization: nothing was pushed, created or merged.

| # | Change | Verdict on the review's claim |
|---|---|---|
| R14 | Refs and counts re-verified (§2 unchanged): `main` `cc446f8`, `b01-base` `e226660`, PR #86 head `cdc1619`, open, 26 commits, 23 files. `b01-base` is 60 ahead and 240 behind `main`; the PR head is 86 ahead and 240 behind. | Holds. |
| R15 | New **§10.3, current-main reconciliation stage.** | Partly holds. Its premise is a misreading: the files it lists (`docker_backend.py`, `namespace_backend.py`, `admission.py`, `contracts.py`, `_net_proxy.py`, `_seccomp.py`, sandbox tests) were changed on the **stack** side. `main` changed **zero** files under sandbox paths, and the only file changed on both sides is `ci.yml`. The conclusion still stands: "one textual conflict" is not proof of compatibility, so reconciliation is an explicit stage with its own evidence (§10.3, §11). |
| R16 | New **§10.4, the two bodies of work inside PR #86.** | Holds and is cheaper than expected. 14 B03 commits touch 3 files; 12 CI commits touch 20 files; no file is in both; the CI commits change no `core/` source. Applying the CI group and then the B03 group to `b01-base` in a scratch worktree is conflict-free and gives a tree identical to PR #86's head. |
| R17 | Run #528 recorded precisely (§10.1); **missing-CI gap restated wider** (§10.1, §9, §1 item 10); new options D and E. | Half holds. Run #528 (`pull_request`, head `cdc1619`, 3 of 3 jobs green) was already in rev 3, and it validates the PR merge ref against `b01-base`, not `main`. The inference "stop treating the missing-CI problem as unresolved" does **not** hold: `b01-base`'s own `ci.yml` filters `pull_request` to `main` only, and merged PRs #78 and #84 (both into `b01-base`) have **no** workflow runs at all. Only #86 gets CI, because its head carries the filter entry. A packet branch cut from `b01-base` gets no PR-event CI. |
| R18 | §10 now states the spec's dependency table precisely (DG-1 needs B01 and B05; B10 needs DG-1(a) and B03; B21 needs B02 and B13). | Holds. B01 and B02 are already merged into the shared trunk, so they are satisfied rather than open; DG-1, outcome (a) specifically, is the real link between Track C and Track A. |
| R19 | §10 opens with **what actually fixes network isolation** (B10 to B13, then B21, B22). | Holds and verified in code: no product module imports the B03 module, and a test pins that until B11. |
| R20 | §12.3 adds the pre-push facts I verified read-only; §12.5 records my disposition of every recommendation. | The review's GO on the diagnostic push matches my recommendation, but a review cannot authorize it. Your earlier "yes" was conditioned on the local matrix being green. |

### Earlier revision notes (rev 3, retained)

Rev 3 answers a second independent review, which proposed native GitHub stacked PRs, two separate dependency chains, a B-chain ownership manifest, and corrections on A9, B04 and B30. I checked each claim against GitHub's documentation, the master specification, the test files and this host before accepting it. Most hold; where the evidence is weaker or says otherwise I say so.

| # | Change | Verdict on the review's claim |
|---|---|---|
| R6 | §10.1 now covers **native GitHub stacked PRs** (documented since 2026-10-06, trunk can be any branch, Actions trigger "as if each PR targets the base of the stack"). | Holds, with a gap: the docs do not say the exact-name `branches` filter matches upper PRs when the trunk is a non-default branch, nor what linking an existing PR (#86) does, nor draft or force-push behavior. A probe (not run, needs authorization) is specified. The documented merge cascade makes "never merge upper PRs while #86 is DO NOT MERGE" a hard rule. |
| R7 | §10 restructured into **three tracks**: Docker (B03, B10 to B13, B21, B22), NamespaceBackend (B04, B30), research (B05, DG-1). | Holds: the spec says B04 depends on B01 only and DG-2 "does not gate DockerBackend work". Added caveat: the tracks edit the same suite file and reconciliation document. |
| R8 | §10.2 B04 host readiness **corrected**. | Holds: the spec needs a namespace environment, not Docker, and the 14 existing NamespaceBackend tests are not TC-17. My rev-2 "partial candidate" claim was too generous. Preflight: this host lacks `ip` (iproute2); the hosted runner fails the cgroup v1 condition. Neither satisfies the gate as written. |
| R9 | A9 handling corrected (§12.1). | Holds against the spec: §1 lists A9, C3 and D9 as non-goals. I had agreed with the first review without checking §1. The A9 verifier remains a CI gate the final candidate must pass; whether an A9 disposition is recorded is your question to answer. |
| R10 | B30 outcome now depends on DG-2's three outcomes. | Holds: option (c) leaves DEBT-040 open. |
| R11 | §11 adds explicit `typecheck-b03` and ownership acceptance items. | Holds: `typecheck-b03` is not a required check on `main`. |
| R12 | B-chain ownership manifest and checker evaluated (§10.1). | Design agreed, with cautions (new guarding code needs its own packet and tests; exact per-packet file lists needed). |
| R13 | CI cost concern checked: the repo is public and a run takes about 6 minutes. | Minor here; keep the full workflow on every PR first. |

### Earlier revision notes (rev 2, retained)

| # | Change | Why |
|---|---|---|
| R1 | **Corrected an error in the §10 plan.** Rev 1 said packet PRs run `drift-and-ownership` with the ownership check and implied chained PRs would get CI. Neither holds. The `pull_request` filter is exactly `[main, sandbox-network-isolation/b01-base]` (pinned by a test, no wildcards), and the ownership check only covers the five H2 packets (D3, D7, D10, D11, D12). New §10.1. | The independent review flagged the trigger problem; I verified it against `ci.yml`, `tests/test_ci_workflow_config.py` and `scripts/check_packet_ownership.py`, and found the ownership gap the review did not mention. |
| R2 | Re-ran the merged tip from a **clean checkout**. Same 52 failed / 3234 passed / 89 skipped / 1 xfailed and the same failure set (§4). | The scratch tree had been dirtied by my earlier runs (the test suite rewrites tracked `config/*.toml` and `data/context.sqlite`); this removes the doubt that the first run started from a modified tree. |
| R3 | Added host-capability evidence for B04, B30 and the S5 question (§10.2): hosted runners skip all 18 NamespaceBackend/`allowed_hosts` tests; this session's host runs 14 of them. | Needed for the review's host-preflight recommendation. |
| R4 | The diagnostic push now has an exact, locally prepared commit (`61a21d4`, same tree and parents as `7aeaf10`) (§12). | Review condition: identify the exact pushed SHA and compare tree and parents. |
| R5 | (rev 2's §12; replaced by §12.1 in rev 3) §12 now states my disposition on each of the review's recommendations, including two places where I qualify it. | Review response. |

Everything else was unchanged from rev 1 at that point.

---

**Original date (rev 1):** 2026-11-28
**Disposition (owner, 2026-11-26):** PR #86: DO NOT MERGE. Reason: integration incomplete, not because B03 is fundamentally invalid.
**What this document is:** the result of the authorized dry-run (merge of the stack into current `main` in a scratch clone, local verification matrix) and the written packet-by-packet plan.
**What was NOT done:** nothing was pushed, no branch or PR was created, nothing was merged, no project document or PR status was changed, the repository checkout was not touched. Everything below that was built lives in the session scratchpad.

Status vocabulary follows PROJECT_INSTRUCTIONS §0.3: VERIFIED, IMPLEMENTED, PROPOSED, DEFERRED, BLOCKED, UNKNOWN. "VERIFIED" means a command was run and its output read, with the scope stated.

---

## 1. Summary

1. The stack merges into current `main` with exactly **one** textual conflict (`.github/workflows/ci.yml`). I resolved it by hand and updated `tests/test_ci_workflow_config.py` to match instead of weakening it. IMPLEMENTED in the scratch clone only. **Rev 7: that was against `main` `cc446f8`. Against the new `main` `e08f77e` there is still exactly one content conflict (`ci.yml`), but that resolution no longer applies (item 13, §10.5).**
2. **The merge adds no test failure beyond what `main` and the unmerged PR head already show in the same environment**, except one Docker-only test (A9) that this host cannot run. VERIFIED by comparing the three failure sets (§4.2).
3. This host cannot produce an all-green local matrix, and I could not make it do so. Every red has a proven cause on this host: no route to huggingface.co (43 tests), my venv path sitting outside the namespace chroot (8 tests), no Docker daemon and no reachable container registry (A9 plus 76 Docker tests). Hosted CI is the only environment that can settle the Docker-dependent part.
4. The same PR head already passed hosted CI with 0 failures (run 45736208613, number 528: 2780 passed, 18 skipped, 9 xfailed; A9 `MITIGATION_VERIFIED`; JUnit manifest GREEN). That run is the evidence for the stack's own tests. It is not evidence for the merged tree.
5. The real work between here and a mergeable state is the sandbox network packet work (B04, B05, DG-1, DG-2, B10 to B13, B21, B22, B30). It needs two owner decisions (DG-1, DG-2) and a host with root, Docker and iptables, which this session does not have.
6. Two product observations surfaced that I did not fix and did not record anywhere (§8): `get_model()` fails hard offline, and the seccomp/`AF_ALG` mitigation plus the `allowed_hosts` fix exist only on the stack.
7. **The packet tracks cannot start yet.** As configured, a PR whose base is another packet branch, or whose branch was cut from `b01-base`, gets no `pull_request` CI at all (item 10), and the ownership check does not cover the B-chain (§10.1). Native GitHub stacked PRs may solve the trigger without a workflow change, but GitHub's documentation leaves the exact case (non-default trunk, existing PR #86 as bottom) unspecified, so it has to be shown on a real PR first. Rev 5: you chose option E (branch names under `integration/**`), which needs no workflow change (§10.1); the packet tracks still wait on the decisions listed below.
8. **The plan is now three tracks, not one chain** (§10): B04 and B30 do not depend on B03, B05 and DG-1 are research, and the Docker track is B03, B10 to B13, B21, B22. B04 has no host today: this host lacks iproute2 and the hosted runner fails the cgroup v1 condition (§10.2).
9. **B03 does not fix network isolation, and neither does this integration.** B03 is deliberately inert: no product module imports it, and a test pins that until B11 (§10). **If DG-1 selects T-FW**, the corrective work is B10 to B13 (C2 PASS for Docker), then B21 (A1) and B22, on a provisioned host. If DG-1 selects H2 or a hybrid, the spec says a supplement replaces its sections 4, 7 and 10 first, the sequence changes, and B03's capacity guards must be reconciled (spec B03 risks row). B05 is therefore on the critical path. Integrating B03 is a prerequisite step, not the security fix. **Rev 11: you selected T-FW, DG-1(a), on 2026-12-05 (§12.14). The host condition remains and nothing in Track A has started.**
10. **The CI-trigger gap is wider than rev 3 said.** A PR into `b01-base` gets `pull_request` CI only if its branch already carries PR #86's `ci.yml`, because `b01-base`'s own `ci.yml` lists `main` only. PRs #78 and #84 had no runs. The push-event route through `integration/**` branch names needs no workflow change (§10.1, option E).
11. **Reconciliation with current `main` is an explicit stage, not an inference** (§10.3): `main` changed 80 files and none under sandbox paths (at `cc446f8`; 81 files at `e08f77e`, still none under sandbox paths, item 13); the only file changed on both sides is `ci.yml`; direct imports show no overlap; the failure-set comparison (§4.2) is the behavioral evidence; the hosted push-event run on the candidate is green (item 12); the final PR-event run is still pending.

12. **The merged candidate passed hosted CI as a push-event run (rev 5).** Run 46327936598 on commit `61a21d4`: 4 of 4 jobs green; 3349 passed, 18 skipped, 9 xfailed, 0 failed; A9 `MITIGATION_VERIFIED`; JUnit manifest GREEN. The Docker rows that could not run locally ran there. This is evidence for the merged tree, not for the final PR: it is a `push` event, it closes no packet or DEBT-021 gap, and the ownership half of the drift job skipped. One interaction needs a decision: 14 new `record_property`/`xunit2` warnings (§12.3, R24).

13. **`main` moved on 2026-12-02 and the reopen condition of §10.3 fired (rev 7).** One commit, `e08f77e` (PR #122, "run the suite on Python 3.11 and 3.12 with independent completion receipts"), changes `.github/workflows/ci.yml` (82 lines) and `tests/test_ci_test_gate.py` (318 lines). Against it the stack still has exactly one content conflict (`git merge-tree`; stack side 42 files, `main` side 81, the only file on both sides is `ci.yml`) and `main` still changed nothing under sandbox paths. But `tests` is now an aggregate job over a `tests_matrix` job, and the stack's Docker, A9 and manifest steps, four static artifact names and the config test's pins all sit in the job that was split. My earlier hand-resolution no longer applies. The diagnostic candidate is now 87 commits ahead of and 1 behind `main`; run #535 stays evidence for the tree it ran, not for a merge with the new `main`. The resolution belongs to the final integration from fresh `main` (§11), and §10.5 sets out the options. Nothing was pushed. **Rev 8: `main` moved again, to `9e50e37` (PR #124, memory G4; PR #125, a print-only step in `tests_matrix`). Still exactly one content conflict, in the same file; 84 `main`-side files; the candidate is now 87 ahead and 18 behind (§10.5, rev 8 update).** **Rev 9: and again, to `76b6514` (PR #126, documentation only); still one conflict, in the same file; the candidate is 87 ahead and 20 behind (§10.5, rev 9 update).**

**Answered since rev 7 (round 3, §12.11):** the B05 ceiling reading (working time, confirmed); the B05 branch and push (done; run #545 is red; 71 of its 76 failures name the missing image, §12.11 and §12.12); DQ-1 (yes: your 2026-11-24 and 2026-11-26 instructions count as the OD-7 ruling for the CI group); CI evidence on both interpreters (my reading of your "yes"). **Rev 9: an independent review of rev 8 was verified and its corrections applied (§12.12); the CI-evidence "both interpreters" is my reading, not a confirmed decision.** **Still pending your decision** (full list in §12.10): (a) DG-1 itself, now that its inputs are on a branch and in §12.8; (b) the red-baseline policy for packet branches under option E (§12.11, §12.12, decision h) and the ownership bootstrap sequence (decision j); (c) whether to record the DQ-1 ruling in the specification (decision i), and the other ownership questions DQ-2 to DQ-6 (§12.9); (d) where B04 runs; (e) the A9 `KNOWN_ISSUES` row, `typecheck-b03`, `b01-base` protection, option D, and the housekeeping items. The only things I have pushed are the two authorized branches: the diagnostic branch and the B05 branch.

**Answered in rev 14 (2026-12-07, §12.16):** the host for B04 and Track A (you chose Codespaces; it is not reachable from this session, so there is still no host shown capable); DQ-2, DQ-3, DQ-5 and DQ-6 (my defaults, accepted); the specification edits (drafted locally, awaiting your review); the three authorized actions (settings read, done as far as the proxy allows; observe-branch deletion refused with HTTP 403 and not done; enforcement workflow drafted locally). Not authorized and not started: B04, Track A, any push, PR, setting or `ci.yml` change.

**Answered in rev 15 (2026-12-08, §12.17):** the host route (you run the probe script yourself; nothing is shown capable until its output arrives); OD-12 (the whole chain, not only B03); B22's `handoff.md` (add a ruling, drafted as OD-13); PR #130 (plan around it, change nothing). The specification edits are at draft v2 and still not applied. Not authorized and not started: B04, Track A, any push, PR, setting or `ci.yml` change.

**Updated in rev 16 (2026-12-10 and 2026-12-11, §10.5, §10.6, §12.18, §12.19):** the probe output arrived (a Codespace: not capable for B04, plausible for Track A with three caveats); `main` moved (PR #114 added a fifth CI job; still one conflict); B04's cgroup v1 requirement lives in `NamespaceBackend`, not in the specification, and B04's baseline names `main`'s backend although the specification's own acceptance row and DEBT-040 describe the stack's; two independent reviews were verified and partly corrected; you stated a preference for independence from the cgroup version (my assessment is PROPOSED). Not authorized and not started: B04, Track A, any push, PR, setting, specification application or `ci.yml` change. Since then: `main` moved again (`4fb2de714ebc`; no `ci.yml` or sandbox path); your acceptance of 2026-12-10 produced three local drafts (OD-14 and OD-15 with a spec patch, a host runbook, a proposed ADR; §12.19); and `main`'s `KNOWN_ISSUES.md` records DEBT-023 as resolved through code that `main` has never contained (§10.6). Still waiting on you: rulings on OD-14 and OD-15 and the items of §12.18 and §12.19.

---

## 2. Live state re-verified on 2026-11-28 (and again in rev 4, rev 6 and rev 7)

| Item | Value | Evidence |
|---|---|---|
| `main` | **`4fb2de714ebc`** (rev 16: moved 2026-12-10T09:24:29Z to `be7519a3fae7` by PR #114, DEBT-028, §10.5, and on 2026-12-10 at 20:11Z and 20:22Z to `4fb2de714ebc` by PRs #134 and #135, which touch no `ci.yml` and no sandbox path; `5642362` until PR #114; rev 15: unchanged, re-read 2026-12-08T07:22Z; rev 14: unchanged since rev 13; rev 13; since rev 12: PR #128, a runtime fix, merged 2026-12-06 23:56Z; `219651c` in rev 12; since rev 11: PR #127, documentation only, merged 2026-12-05 22:32Z; `76b6514` in rev 9 to rev 11; `9e50e37` in rev 8; `e08f77e` in rev 7; `cc446f8` through rev 6; since rev 8: PR #126, documentation only, merged 2026-12-04 02:16Z; before that PR #124 on 2026-12-03 21:06Z and PR #125 at 21:24Z) | REST `git/ref/heads/main` |
| `sandbox-network-isolation/b01-base` | `e226660` | `git ls-remote` |
| PR #86 head | `cdc1619`, open, base `b01-base`, mergeable_state clean (applies to `b01-base` only) | REST `pulls/86` |
| Hosted run 45736208613 | `pull_request` event on `cdc1619`, conclusion success; jobs `drift-and-ownership`, `typecheck-b03`, `tests` all success | REST `actions/runs/...` |

All unchanged since the audit. Rev 4 re-check: `main` is still `cc446f87e72d`, `b01-base` still `e2266603cf21`, PR #86 still open at `cdc16193a854` (26 commits, 23 files); run 45736208613 is run number 528. Rev 6 re-check after a pause: all of this was unchanged, and the diagnostic branch was still at `61a21d4`. **Rev 7 re-check (2026-12-03T02:33Z): `b01-base` `e2266603cf21`, PR #86 `cdc16193a854` (open, clean) and the diagnostic branch `61a21d4f243a` are unchanged; `main` moved to `e08f77e8f138` (§10.5); no new branch under `sandbox-network-isolation/`.** The remote still has the same six `integration/*` branches. **Rev 8 re-check (2026-12-04T00:31Z): `b01-base`, PR #86 (open, clean) and the diagnostic branch are unchanged; `main` is at `9e50e37`; the remote has a seventh `integration/*` branch, the B05 branch at `4eb5ffc` (§12.11), with no PR; the open PRs are #32, #33, #86, #90, #91, #102, #107, #112, #113, #114, #115, #118, #120, #121 and #123 (#124 and #125 merged).** **Rev 9 re-check (2026-12-04T14:20Z and 20:02Z, and again 2026-12-05T13:52Z): `b01-base`, PR #86 (open, clean, last updated 2026-11-26), the diagnostic branch and the B05 branch are unchanged; the open-PR list is the same 15 plus one new PR, #127 (documentation only, §10.3); `main` is `76b6514`; the B05 branch still has 0 PRs; REST shows 0 repository rulesets and `b01-base` unprotected (HTTP 404 "Branch not protected"); `main`'s push run 552 on `76b6514` succeeded.** **Rev 12 re-check (2026-12-06T17:16Z): `b01-base`, PR #86 (open, clean, last updated 2026-11-26), the diagnostic branch, the B05 branch and the control branch are unchanged; `main` is `219651c` (§10.5); the open PRs are #32, #33, #86, #90, #91, #102, #107, #112, #113, #114, #115, #118, #120, #121 and #123 (#127 merged); the remote has eight `integration/*` branches, the eighth being the rev 11 control branch.** **Rev 13 re-check (2026-12-07T00:09Z): `b01-base`, PR #86 (open, clean, last updated 2026-11-26), the diagnostic branch, the B05 branch and the control branch are unchanged; `main` is `5642362` (§10.5); the open PRs are #32, #33, #86, #90, #91, #102, #107, #112, #114, #115, #118, #120, #121, #123 and #129 (#128 merged; #113 closed unmerged and replaced by #129); the remote still has eight `integration/*` branches.** **Rev 14 re-check (2026-12-07T23:34Z, after a long pause; an earlier read at 11:10Z agreed): `main` `5642362` (push run 558 succeeded), `b01-base` `e226660`, PR #86 (open, clean, `cdc1619`, last updated 2026-11-26), and the diagnostic, B05 and control branches are unchanged from rev 13; the 15 open PRs of rev 13 are unchanged and one is new, #130 (draft; §10.3 watch list, §12.16); the remote has eight `integration/*` branches, `integration/b03-ci-observe-20261125` among them.** **Rev 15 re-check (2026-12-08T07:22Z): `main` `5642362` (push run 558 succeeded), `b01-base` `e226660`, PR #86 (open, clean, `cdc1619`, last updated 2026-11-26), the diagnostic, B05 and control branches, the observe branch (`44b735d7d5d8`) and the 16 open PRs of rev 14 are unchanged; #130 is still a draft at `2dd0134` (updated 2026-12-07T16:29Z).** **Rev 16 re-check (2026-12-10, REST at about 10:30Z, then `git ls-remote` and REST at 15:28Z to 15:35Z, through the attached repository): `main` `be7519a3fae7` at both 2026-12-10 reads and **`4fb2de714ebc`** at the 2026-12-11 read (§10.5); `b01-base` `e226660`; PR #86 open, not a draft, mergeable_state clean, `cdc1619`, last updated 2026-11-26; the diagnostic, B05, control and observe branches and the handoff branch (`a3ae6e1`) unchanged at 15:28Z and at 08:28Z on 2026-12-11; #130 still an open draft at `2dd0134`, base `main` at the old tip `5642362e12d2`; #114 merged; #133 is new (open draft, head `d85f862d6257`); #134 and #135 are merged (2026-12-10T20:11Z and 20:22Z); #133's head moved again on 2026-12-11 to `f212639ba180` (five files); GitHub reports #130 as `dirty` against the current `main` (checked 2026-12-11, cause not examined); #129's head moved from `723c18de` to `2e945da7b12a`; the 18 open PRs on 2026-12-11 are #32, #33, #86, #90, #91, #102, #107, #112, #115, #118, #120, #121, #123, #129, #130, #131, #132 and #133.**

---

## 3. The dry-run

**Where:** scratch clone, branch `dryrun/integration-main`, tip `7aeaf10` = merge of `origin/main` (`cc446f8`) and PR #86 head (`cdc1619`). `7aeaf10` itself was never pushed; its tree was pushed as `61a21d4` after your authorization (§12.3). Local git identity "Claude" / noreply@anthropic.com.

**Conflicts:** one, `.github/workflows/ci.yml`. Nothing else conflicts, including `KNOWN_ISSUES.md` and the other shared documents.

**`ci.yml` resolution (hand-built, not a mechanical union):**
- Jobs in order: `drift-and-ownership`, `tests`, `typecheck-b03`, `token-acl-windows`.
- `main`'s `token-acl-windows` job is preserved unchanged in shape.
- The stack's `tests` hardening is preserved: Docker Engine provisioning, evidence uploads, A9 and JUnit manifest record steps, the single verdict step, and the `typecheck-b03` job.
- Action pins follow `main`'s v7 set: `actions/checkout` `3d3c42e5…` (v7.0.1), `actions/setup-python` `6d4fd22b…` (v7.1.0), `actions/upload-artifact` `cf430e03…` (v7.0.2). Six old-pin `uses:` lines were re-pinned.
- The `integration/**` push trigger from the stack is kept. The `pull_request.branches` entry for `b01-base` is kept while PR #86 is open (the filter applies to the target branch).

**`tests/test_ci_workflow_config.py` (updated with the workflow, not loosened):**
- Job set now includes `token-acl-windows`; expected action SHAs are the v7 set; `uses` count is 14 (3 + 6 + 3 + 2).
- New test `test_the_windows_token_acl_job_keeps_its_shape_and_runs_the_real_check` pins the Windows job's runner, timeout, step shape, Python version, the exact `run` command, and that `scripts/check_token_acl_windows.py` exists.
- Result: 57 passed. Three mutations (M1, M2, M3) were each caught by the intended test. VERIFIED.

---

## 4. Local verification matrix (dry-run tip `7aeaf10`)

Environment: Linux 6.18, Python 3.12.3, fresh venv from `pip install -r requirements.txt -c tests/ci/ci-constraints.txt`, `pip check` reports no broken requirements, `chromadb==0.5.3` equals `requirements.txt`, pytest 9.2.0 and pytest-asyncio 1.5.0 match the pins. Run with `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1` (see deviations in §13).

| # | Check | Command / scope | Result | Status |
|---|---|---|---|---|
| 1 | Workflow config tests | `tests/test_ci_workflow_config.py` | 57 passed; 3 mutations each fail the intended test | VERIFIED |
| 2 | Main-only affected tests + CI-script tests | main's changed test files, `test_ci_*` | 801 passed | VERIFIED |
| 3 | Architecture drift | `scripts/check_drift.py` | 15 of 15 green. This is the drift half of the `drift-and-ownership` job only; the ownership half does not apply to this branch (§10.1) | VERIFIED (drift) |
| 4 | Full suite, merged tip | `pytest tests/ -q --tb=short -rfEs -o junit_family=xunit2 --junitxml=…` | **52 failed, 3234 passed, 89 skipped, 1 xfailed** (3376 collected, 100 s) | see §4.2 and §5 |
| 4a | Same, from a **clean checkout** of `7aeaf10` (new worktree, 0 changes before the run) | same command | **52 failed, 3234 passed, 89 skipped, 1 xfailed** (161 s); failure set byte-identical to row 4 | VERIFIED (rev 2) |
| 5 | Control: pristine `main` (`cc446f8`) | same command, worktree | 51 failed, 2484 passed, 1 xfailed (2536) | VERIFIED |
| 6 | Control: unmerged PR head (`cdc1619`) | same command, worktree | 50 failed, 2667 passed, 89 skipped, 1 xfailed (2807) | VERIFIED |
| 7 | CI test gate | `scripts/ci_test_gate.py` with the D10 allowlist | RED: 18 failures not on the list | host-limited, §6 |
| 8 | A9 verifier | `scripts/ci_a9_verifier.py check` | `INFRASTRUCTURE_ERROR` (no Docker, no LSM) | host-limited, §6 |
| 9 | JUnit manifest | `scripts/ci_junit_manifest.py check` | RED: 93 red entries; **0** environment/pin problems when run with the venv interpreter | host-limited, §6 |

Cross-check: the unmerged head's local total (2667 + 89 + 50 + 1 = 2807) equals the hosted run's total (2780 + 18 + 9 = 2807), so the test inventory I ran is the one hosted CI ran.

### 4.2 Failure-set comparison (the key result)

| Set difference | Count | Members |
|---|---|---|
| merged minus `main` | **1** | `tests/core/sandbox/test_docker_backend.py::test_a9_af_vsock_socketcall_bypass_is_mitigated_by_the_container_deny_rule` (needs Docker) |
| merged minus head | 2 | `test_debt_044_context_persistence.py::test_d_legacy_orchestrator_save_failure_is_non_blocking_and_sanitized`, `test_workflow_failure_disclosure.py::test_a_successful_workflow_run_is_unchanged`. Both are `main`-only tests and both fail on pristine `main` here. |
| `main` minus merged | 0 | |
| head minus merged | 0 | |

So the merge neither fixes nor breaks anything on this host relative to its two parents; the one new red is a test that cannot run here at all.

---

## 5. Classification of the 52 local failures

Rule applied (PROJECT_INSTRUCTIONS §16.4): a failure is called environmental only with evidence that removes the environmental cause and flips the result.

| Class | Count | Cause | Evidence that settles it | Status |
|---|---|---|---|---|
| Hugging Face reachability | 43 | `core/learning/similarity.py::get_model()` catches only `ImportError`. With no route to huggingface.co, `SentenceTransformer(...)` raises `OSError`, the PlannerWorker pipeline fails, and every test that goes through it fails. | (a) With a deterministic stub embedder on `PYTHONPATH` (nothing in the repo changed), all 43 pass: `43 passed in 2.75s`. (b) The same code on the hosted PR head ran 0 failures. (c) 34 of the 43 are already in `docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt`. | VERIFIED environmental |
| Namespace backend | 8 | The tests run `sys.executable` inside a chroot that bind-mounts only `/bin`, `/lib`, `/lib64`, `/usr`. My venv interpreter lives under the scratchpad, so `execvp` fails with ENOENT. | With `/usr/bin/python3.12` as `sys.executable` and the venv's site-packages on `PYTHONPATH`: `tests/core/sandbox/test_namespace_backend.py` 14 passed. Same 8 fail on pristine `main`. | VERIFIED artifact of my venv path |
| A9 (Docker) | 1 | Needs a Docker daemon and an image. The verifier reports `INFRASTRUCTURE_ERROR`, `lsm_backend=none`. | `docker` client exists, no daemon socket; Docker Hub, ghcr.io and mcr.microsoft.com all refused by the session proxy (HTTP 403), so no image can be pulled. I did not try to work around that. | **UNVERIFIED locally**; hosted PR head: A9 `MITIGATION_VERIFIED`, `deny_rule: OBSERVED_BEHAVIORAL`, `lsm_backend: apparmor` (a measurement of that host at that time) |

Not failures but not run either. The 89 skips break down (from the JUnit XML) as: 76 `test_docker_backend` and 8 `test_network_isolation_contract` (B01) tests, all "requires a reachable Docker daemon"; 4 `test_allowed_hosts` tests ("requires unshare + iproute2 + a writable cgroup v1 memory controller"); and 1 seccomp test (this kernel has no `AF_ALG`). The single xfail is `test_creative_content_anchor` (ADR-KERNEL-07 D-4), unrelated to the stack. All 89 skipped tests (76 + 8 + 4 + 1) are UNVERIFIED locally; the Docker and B01 ones rest on hosted CI.

---

## 6. What the three CI gates say on this host, and why not to read them as hosted verdicts

- **Test gate:** exit 1. 18 failures not on the D10 list: the 8 namespace tests, the A9 test, and 9 Hugging Face tests that are newer than the allowlist (`test_context_scope_security` 1, `test_debt_044_context_persistence` 1, `test_module_factory_security` 2, `test_planner_worker::TestCtxScope001PlannerCallerWiring` 4, `test_workflow_failure_disclosure` 1). I did **not** add them to the allowlist; D10 says not to widen it silently, and on hosted CI they pass.
- **A9 verifier:** exit 1, `INFRASTRUCTURE_ERROR`, red by design when the deny rule was not verified on the host.
- **JUnit manifest:** exit 1. 93 red entries = unlisted failures, 8 namespace entries, the A9 entry, the Docker-runtime entries observed as SKIP, and one unapproved skip (`test_production_filter_blocks_af_alg_socket_creation`, kernel lacks `AF_ALG`). Run with the system `python3` it also reported three environment/pin problems; those were an artifact of using the wrong interpreter and disappear (0 problems) with the venv interpreter, which is how CI runs it.

None of these three can be green here. They are the reason hosted CI on the real candidate tip is required (§11). Rev 5: that run now exists as a push-event run and is green (§12.3).

---

## 7. Main-specific changes (step 5 of your definition)

Comparison of the merged tip against `main` (`cc446f8`):

| Item | Result |
|---|---|
| `requirements.txt` (chromadb pin) | identical to `main`; installed `chromadb==0.5.3` |
| `tests/conftest.py` (auth fixture) | identical to `main` |
| `.github/workflows/release.yml` | identical to `main` |
| `scripts/check_token_acl_windows.py` | identical to `main`; job preserved in `ci.yml` and pinned by the new config test |
| `tests/ci/ci-constraints.txt` | +14 lines, new from the stack (the pins above) |
| `.github/workflows/ci.yml` | +249 / −3 versus `main` (the B03 hardening plus the hand merge) |
| Conditional skips on `main` | no `main`-owned test file differs; `main`-only affected tests pass (801); pristine `main` shows the same environmental failures as the merge |

IMPLEMENTED and tested locally. The `token-acl-windows` job itself only runs on a hosted Windows runner, so its behavior on the merged tip is UNVERIFIED until hosted CI.

---

## 8. New observations (not fixed, not recorded in project documents)

1. **`get_model()` is not offline-safe.** `core/learning/similarity.py` handles `ImportError` only. Offline or with the model uncached, `OSError` propagates and the PlannerWorker pipeline fails. The file is identical on `main`. `KNOWN_ISSUES.md` does not mention it (searched). It sits awkwardly with LAW 5 (local-first). Status: observation; whether it becomes a KNOWN_ISSUES entry or a fix is your call. It is also the reason 9 post-D10 tests are not on the allowlist.
2. **The seccomp/`AF_ALG` mitigation and the `allowed_hosts` fix exist only on the stack.** `main`'s code has no `AF_ALG` handling; `main`'s `KNOWN_ISSUES.md` records the mitigation only as a `sandbox-fabric` commit. Whether `main`'s own `NamespaceBackend` is exposed was not determined. This is the unassessed strategy S5 from the audit (§12, item 7).
3. **The 8 namespace tests need an interpreter under `/usr`, `/bin` or `/lib`.** On hosted runners they are environmental skips (the manifest tolerates SKIP or PASS, not FAIL). Anyone running the suite from a venv elsewhere gets 8 red tests that are not product failures.
4. **The test suite rewrites tracked files.** After a full run, `config/models.toml`, `config/settings.toml` and `config/sources.toml` show as modified in worktrees of pristine `main`, of the PR head and of the merge alike, and `data/context.sqlite` additionally in the `main` and merged ones (observed with `git status` after each run; the PR-head worktree did not list the sqlite file). It is therefore not caused by the merge. It matters for working-tree safety (never stage these) and because a second run in the same tree does not start from the committed state. Status: observation; I did not look into which tests write them.

---

## 9. Your eight-step definition of "completed": status now

| # | Requirement | Status | Where it stands |
|---|---|---|---|
| 1 | Resolve sandbox-fabric/DockerBackend status; complete it; close the relevant DEBT-021 gaps | OPEN | Completion is Track A in §10. A1 and C2 close through B13 and B21. A9: the spec lists it as a non-goal, the CI A9 gate must pass on the final candidate, and `main`'s row says UNVERIFIED; whether a disposition is recorded is your decision (§12.1). C3 and D9 are BLOCKED; D9 is out of scope under the 2 October ruling. |
| 2 | B01/B02 to B03 coherent ancestry, no hidden dependency | IMPLEMENTED (scratch) | The merge is coherent: one root, no hidden dependency on `b01-base` beyond the stack itself. VERIFIED on the scratch tree; the real fresh-base branch does not exist yet. |
| 3 | Finish B03: product, protected tests, docs, evidence/manifest | IN PROGRESS | B03 product and tests pass on hosted CI for the PR head. The B03 docs patch does not apply to `main`'s reconciliation document (it lacks sections 8 to 22), so docs reconciliation belongs to the integration step. |
| 4 | Resolve CI properly | IMPLEMENTED (scratch) against `cc446f8` only; **reopened in rev 7** by PR #122 (and touched again by #125 in rev 8); CI evidence on both interpreters is my reading of your "yes" to an either/or question, not a confirmed decision (§12.11, §12.12); M1 is PROPOSED; not hosted-verified | §10.5 first, then §3. For the merged tip into `main` the `pull_request` filter matches (base `main`). For the packet tracks it does not (§10.1). In fact any branch whose `ci.yml` lacks the `b01-base` filter entry gets no `pull_request` CI even when it targets `b01-base` (PRs #78 and #84 had none): a CI-design gap, not yet resolved. **Rev 11: CI evidence on both interpreters confirmed (§12.14).** |
| 5 | Reconcile main-specific changes | IMPLEMENTED against `cc446f8`, locally verified except the Windows job; **`ci.yml` and `tests/test_ci_test_gate.py` reopened in rev 7; reopened again in rev 16 (PR #114 added a fifth job and its pin; open PR #133 changes the token-ACL script)** | §7, §10.5. |
| 6 | Full verification matrix | PARTIAL | §4 plus the hosted push-event run on the candidate (§12.3: run #535, 4 of 4 jobs green, Docker tests executed). Open: the `pull_request`-event run on the final PR, each packet's own evidence, and a hosted Python 3.11 result for the stack (§10.5). The warning disposition is settled: accept and record (§12.7). |
| 7 | Resolve every evidence gap | OPEN | Known gaps: packet-PR CI triggering (§10.1); ownership not enforced for the B-chain (§10.1); no host shown capable of B04/B10 to B13/B21/B30 (§10.2; rev 16: the Codespace is not capable for B04 and plausible for Track A with caveats, §10.6); Docker-dependent rows unverified locally (§5); A9 closure evidence on the final candidate (§12.1 item 2); `get_model()` offline behavior and the 9 post-D10 tests (§8, §12.1 item 8); the Python 3.11 leg (§10.5); the ownership decisions DQ-2 to DQ-6 and the bootstrap sequence (§12.9, §12.12); the failure-baseline qualification for packet runs (§12.12). The DQ-1 component is resolved (answered yes, 2026-12-03; not yet written into the specification); the requirement stays OPEN because the other gaps remain. |
| 8 | Final PR against current `main` | NOT STARTED | Checklist in §11. |

---

## 10. Packet plan (three tracks instead of one chain; rev 4 adds the lead paragraphs, §10.3 and §10.4)

Source: `docs/architecture/sandbox-network-isolation-master-specification.md` (ACCEPTED baseline T-FW; §11 gate chain, §16 batches, OD-1 to OD-9). The spec stays authoritative; nothing here changes its scope or requirements. Rules that bind every packet: own branch, own PR, own evidence; a PR merges only on your explicit instruction; `contracts.py`, `admission.py`, `_net_proxy.py` and the frozen documents stay untouched (OD-7); `KNOWN_ISSUES.md` changes only through its own PR (OD-7); a capability enters `_CAPS` only in the batch that records its evidence.

**What actually fixes network isolation (added in rev 4).** B03 is deliberately inert. `core/sandbox/backends/_sandbox_network.py` is imported by tests only, and `tests/core/sandbox/test_sandbox_network_guards.py` fails if any production file references it ("the B03 guards must stay inert until B11 wires them"); the spec's own result row for B03 reads "Two inert, tested guards". Integrating B03, or the integration candidate in this report, therefore closes no isolation gap. The corrective results are B10 (reviewed host-firewall provisioning), B11 (per-sandbox networks, with the B03 guards wired in; this packet must change the inertness pin deliberately), B12 (fixed-port proxy, behavioral canary, fail-closed `create()`), B13 (gate evidence; **C2 PASS for Docker**), B21 (re-claim `NETWORK_ALLOWLIST`; **A1 PASS**) and B22 (reconciliation). That sequence is Track A's objective **if DG-1 selects T-FW**. The spec runs it only then ("Phase P2: T-FW implementation (only after DG-1(a))"; "No effort goes into the firewall path before H2 has been evaluated"), so B05 is on the critical path, and your earlier sequence answer, "Finish B04 to B13, then integrate once", presumes DG-1(a). The sequence also needs a host with root, Docker and iptables.

**Dependencies as the spec states them (§16 table, verified in the merged tree):** B04 on B01; B05 on B00; DG-1 on B01 and B05 (your decision); DG-2 on B04 (your decision); B10 on DG-1(a) and B03; B11 on B10 and B03; B12 on B11; B13 on B12; B21 on B02 and B13; B22 on B21; B30 on B04 and DG-2. B01 and B02 are already merged into the shared trunk `b01-base` (PRs #78 and #84), so those links are satisfied. The open cross-track link is **DG-1, outcome (a)**: Track C gates Track A. DG-2 does not gate Track A.

**Ordering ambiguity in the spec (rev 6).** The dependency table gives DG-1 the dependencies B01 and B05 only, and the Oct 4 "Ruled execution order" reads "B00; then B01, B02, B03 and B05; then B04; then DG-1". On the table, DG-1 can follow B05 alone. On the ruled order, DG-1 waits for B04, and B04 has no host today (§10.2), which would block all of Track A on an environment problem that DG-2 does not even gate. B05 precedes B04 in both. I do not choose between them; it is your ruling (§12.6).

Rev 2 planned one chain on top of PR #86. The spec's dependency table does not support that: **B04 depends on B01 only** (its baseline is "B01 merged on the base branch"), **B05 on B00 only**, and **DG-2 "does not gate `DockerBackend` work"**. Making B04 and B30 wait for B03 would add a dependency the spec does not have. So:

| Track | Chain (per spec §16) | Trunk | Starts when |
|---|---|---|---|
| **A: DockerBackend isolation** | B03 (PR #86, exists) → B10 → B11 → B12 → B13 → B21 → B22; B14 optional; DEBT-041 after B13 and B21 (OD-8) | `sandbox-network-isolation/b01-base` | only if DG-1 selects T-FW **(rev 11: DG-1(a) selected; a provisioned host is still required, §12.14)** |
| **B: NamespaceBackend** | B04 → DG-2 (your decision) → B30 | `sandbox-network-isolation/b01-base` | B04 any time a host passes the TC-17 preflight (§10.2) |
| **C: comparative research** | B05 → DG-1 (your decision) | none (a study document) | any time; needs no host |

**Already in the stack (not in this plan):** B00, B01 (PR #78), B02 (PR #84), B03 (PR #86).

| Track | Packet | Depends on | Delivers | Gate / acceptance | Host (as the spec states it) | Outcome |
|---|---|---|---|---|---|---|
| C | **B05** H2 bounded study | B00 | One study document; four criteria each marked VERIFIED, UNVERIFIED or OPEN with evidence | Document only; no implementation | none | Input to DG-1 |
| C | **DG-1** mechanism selection | B01, B05 | Your decision | Decision recorded | none | Unblocks B10 only if T-FW |
| B | **B04** `NamespaceBackend` F6 audit | B01 | TC-17: B01's cases parametrized over `NamespaceBackend`, strict expected-failure markers naming DEBT-040, findings section, the F24 probe as a committed case | F6 case fails for the documented reason and is strict; sibling case evaluated and recorded | **namespace environment** (`unshare`, `ip netns`, cgroup); cases skip with a reason when unavailable; the spec itself notes "where it skips in CI the evidence is local". Docker is not required | Input to DG-2 |
| B | **DG-2** disposition | B04 | Your decision among (a) remediate, (b) withdraw `NETWORK_ALLOWLIST` from `NamespaceBackend` and reopen DEBT-023, (c) time-limited advertised-but-unproven exception | Decision recorded | none | Selects B30's form |
| B | **B30** | B04, DG-2 | Per DG-2 (table below) | Per DG-2 | namespace environment; for remediation also a provisioned host and a prefix-keyed rule design ("by analogy; NOT TESTED" in the spec) | see below |
| A | **B10** provisioning artifact | DG-1(a), B03 | `scripts/sandbox/provision_network_isolation.sh`, TC-05 and TC-20 | Both pass on a host with root; exact rule text and OD-6 fields recorded | root, Docker, iptables | Reproducible provisioned host |
| A | **B11** per-sandbox networks | B10, B03 | Per-sandbox networks under D10/D11 lifecycle | New tests, existing 88 `DockerBackend` tests and the full `tests/core/sandbox` suite pass; orphan check clean | provisioned host | Lifecycle correctness |
| A | **B12** fixed-port proxy, canary, fail-closed `create()` | B11 | Enforcement verified at every create | With rules removed `create()` refuses and leaves nothing | provisioned host | B01's contract cases can pass |
| A | **B13** gate evidence, C2 closure | B12 | Flips the B01 red gates; records C2 with evidence | G1 (TC-03, TC-04), G3 (TC-01, TC-02), G4 (TC-06 to TC-13, TC-21), G5 (TC-05, TC-20), G6 (TC-14, TC-15) | provisioned host | **C2 PASS (Docker)**; DEBT-039 and DEBT-040 for Docker |
| A | B14 IPv6 equivalence (optional) | B13 | Proven IPv6 branch instead of "refuse" | TC-15 on an IPv6-capable host | IPv6 host | Only if you want it |
| A | **B21** re-claim `NETWORK_ALLOWLIST` | B02, B13 | `_CAPS` 8 to 9 of 12; paired-claim invariant holds | G8 (TC-18); full suite passes | provisioned host, Docker | **A1 PASS** |
| A | **B22** reconciliation | B21 | What changed and what did not; tally sums to 28 | Document consistency | none | Accurate record |
| A | DEBT-041 hardening | B13, B21 (OD-8) | Drop `NET_RAW`; defense in depth | Not on the critical path | provisioned host | Optional |

**B30 outcome depends on DG-2 (corrected in rev 3; rev 2 said B30 "closes DEBT-040"):**

| DG-2 outcome | B30 result | DEBT-040 |
|---|---|---|
| (a) remediate | Bring `NamespaceBackend` under the contract; TC-17 passes | closed for `NamespaceBackend` only after evidence |
| (b) withdraw the claim | Remove `NETWORK_ALLOWLIST` from `NamespaceBackend` and reconcile DEBT-023, a deliberate behavior change on `main` | per the spec's reconciliation of the withdrawal |
| (c) accepted exception | Record the divergence, keep the strict markers in place | **stays OPEN** |

**Per-packet obligations that are easy to miss**
- Every packet that adds or changes Docker or contract tests re-enrols `tests/ci/pytest-execution-manifest.json` in the same PR (104 entries today). At B13 the 8 `b01-xfail:*` entries change from expected XFAIL to expected PASS; a strict XPASS left unenrolled turns the manifest red. B04's new TC-17 cases need entries too.
- `tests/test_ci_workflow_config.py` changes in the same PR as any `ci.yml` change.
- Gated runs need the OD-6 record: commit SHA, branch and base, host fingerprint, kernel, Docker and iptables variant, provisioning state, exact command, result, timestamp, cleanup and baseline check.
- **The two tracks meet in the same files.** The B01 suite `tests/core/sandbox/test_network_isolation_contract.py` is edited by B04 (TC-17 parametrization), B13 (marker flips) and B30 (the "shared suite"); the reconciliation document is edited by B04, B10, B13, B21 and B22 (the "Files" rows of the spec). Independent dependency chains therefore do not mean independent merges: neither track's CI sees the other's edits, and the final integration has to combine them in a stated order and re-run everything. This is a cost of the two-track structure, not a reason to avoid it.
- The "shared files deferred to integration" list in `h2_packet_ownership.json` is the H2 mechanism. For the B-chain the corresponding rule is OD-7 in the spec, which nothing enforces mechanically today (§10.1). Rev 7: you chose mechanical enforcement; a design draft and a first measurement against PR #86's files are in §12.9.

### 10.1 CI triggering, stacking and ownership for the packet tracks

**Verified in this repository**

| Fact | Evidence |
|---|---|
| `pull_request` runs only for PRs whose base is `main` or exactly `sandbox-network-isolation/b01-base`; the filter is pinned by a test that forbids wildcards | `.github/workflows/ci.yml` lines 3 to 10; `tests/test_ci_workflow_config.py` lines 94 to 97 |
| `push` runs only for `main`, `h2/**`, `integration/**`; no manual trigger is allowed | `ci.yml` line 5; `test_push_trigger_is_preserved`; `test_the_workflow_listens_to_exactly_push_and_pull_request` |
| Established convention: PRs #78, #84, #86 all target `b01-base` | REST `pulls?state=all` |
| **(rev 4)** `b01-base`'s own `ci.yml` (`e226660`) has `pull_request.branches: [ main ]`; the `b01-base` entry exists only from PR #86's CI commits. `main`'s `ci.yml` also lists `main` only | `git show e226660:.github/workflows/ci.yml`; same for `cc446f8` and `cdc1619` |
| **(rev 4)** Merged PR #78 (head `d3af4ef`) and merged PR #84 (head `9e4f429`), both into `b01-base`, have **zero** workflow runs for their head commits. PR #86 (head `cdc1619`) has exactly one: run #528, event `pull_request`, `tests`, `drift-and-ownership` and `typecheck-b03` all `success` | REST `actions/runs?head_sha=...` (rev 4 check) |
| `b01-base` has no branch protection and the repo has no rulesets | REST `branches/...`, `rulesets` |
| The ownership check covers only D3, D7, D10, D11, D12 (`h2/**` branches), diffs against `main` by default, and skips every other branch. B03 is undeclared. `drift-and-ownership` was green on PR #86 because the ownership half skipped | `ci.yml` ownership step; `check_packet_ownership.py`; manifest |
| The repo is public, so hosted-runner minutes are not billed; the `tests` job took 347 s, `drift-and-ownership` 17 s, `typecheck-b03` 16 s on the PR-head run | REST `repos/...`, `actions/runs/45736208613/jobs` |

**Native GitHub stacked PRs: what the documentation says (read 2026-11-28)**

| Statement | Source |
|---|---|
| Generally available since 2026-10-06 on all github.com plans | [changelog](https://github.blog/changelog/2026-10-06-stacked-pull-requests-generally-available) |
| "The first, or bottom, pull request targets the stack's trunk ... though it can be any branch" | [About stacked PRs](https://docs.github.com/en/pull-requests/get-started/about-stacked-prs) |
| "GitHub Actions workflows trigger as if each pull request in the stack targets the base of the stack"; a `pull_request` workflow for `main` "runs for every pull request in the stack" | [Stacked pull requests reference](https://docs.github.com/en/pull-requests/reference/stacked-pull-requests) |
| `github.event.pull_request.stack` exists only for stacked PRs; fields `number`, `size`, `position` (1 = bottom), `base.ref`, `base.sha` | [Optimizing CI for stacked PRs](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/optimizing-ci-for-stacked-pull-requests) |
| Branch protection, required checks and CI are evaluated against the stack's trunk; merge requirements come from the bottom PR's base | reference page; about page |
| Merging a mid-stack PR also merges the PRs below it; the stack lands as a single atomic operation; all branches must be in the same repository | about page; reference page |

**What the documentation does not say (UNKNOWN until demonstrated)**
1. Whether the exact-name filter `branches: [main, 'sandbox-network-isolation/b01-base']` matches upper PRs of a stack whose trunk is a **non-default** branch. The docs only use `main` in their examples and say the `branches` filter detail "isn't spelled out"; the second review's conclusion is an inference from the general rule.
2. What linking an existing open PR (PR #86) as the bottom of a stack does to that PR.
3. Whether a draft PR in a stack blocks the atomic merge, and how to unlink a PR from a stack.
4. Whether `gh stack` rebase and sync operations force-push. Your standing rule is no force-push without authorization, so I would use plain pushes and the web interface only.

**Options (PROPOSED, none implemented)**

| Option | Mechanism | Assessment |
|---|---|---|
| **N. Native stack, trunk `b01-base`** (second review's recommendation) | No `ci.yml` or config-test change if the exact-name filter matches by the trunk rule; `stack.*` metadata available to workflows | Cleanest if unknown 1 is confirmed. Cost and risk: merge cascade (merging any upper PR also lands PR #86 and everything below it into `b01-base`, which contradicts DO NOT MERGE); trunk unprotected, so the green checks gate nothing; unknowns 2 to 4 |
| **A. Accumulation branch, exact name** (first review's fallback; the existing convention) | New exact-name branch from `cdc1619`, one filter entry, config test updated; packet PRs target it | Works without any stack feature; makes PR #86 largely redundant; changes `ci.yml` and the test |
| **B. Scoped glob** `'sandbox-network-isolation/**'` | Replace the exact entry | Works; reverses the deliberate "no wildcards" decision. Reject unless a separate need appears (both reviews agree) |
| **C. Push-event runs on the existing branch names** | none | Rejected, as in rev 3: `sandbox-network-isolation/**` branches match no push filter. See E for the naming variant |
| **D. CI baseline first** (rev 4, from the scope split in §10.4) | Land the 12 CI commits (no product source) as their own change on `b01-base`, so every later packet branch inherits the `pull_request` filter and the Docker, A9 and manifest gates | Makes B04 and every Track A packet get PR-event CI with no per-packet `ci.yml` edit. Needs your authorization (a new branch and PR structure and a merge into `b01-base`, which contradicts DO NOT MERGE while #86 is open). UNKNOWN: whether the CI group passes alone on `b01-base` (not run); only the combined tree is covered by run #528 |
| **E. Push-event CI through branch naming** (rev 4; the third review's diagnostic-push mechanism applied to packets) **CHOSEN by you in rev 5** | Name each packet branch `integration/sandbox-network-isolation/<packet>`. The existing `push` filter `integration/**` already matches, so no `ci.yml` or config-test change is needed; the run is on the branch tip | Works today and tests the exact tip. Costs: departs from the `sandbox-network-isolation/<packet>` convention; the run is a `push` event, not a `pull_request` event (the final PR still gets the decisive PR-event run); the ownership half of `drift-and-ownership` skips on these branches. UNKNOWN, not demonstrated: that a PR's checks list and merge box show a push-event run for its head SHA (checks attach to the commit, so I expect yes) |

**What the `b01-base` filter fact changes (rev 4).** Deferring the native-stack probe, as the third review recommends, is fine for the diagnostic push, which needs no stack. It is not a fix for the packets: before the first packet branch is created I need one of N, A, D or E settled, because a Track B branch cut from `b01-base` (the spec's baseline for B04) carries `pull_request: [ main ]` and would get no PR-event CI. Cutting packet branches from `cdc1619` instead would give them the filter but would put B03 and the CI group into the ancestry of B04, a dependency the spec does not have. Option E is the only route that needs no authorization beyond creating the branch; D and A change structure; N needs the probe.

**Rev 5: you chose E.** Consequences to carry into every packet: branches are named `integration/sandbox-network-isolation/<packet>`; a packet PR into `b01-base` gets no `pull_request`-event run, so each packet's CI evidence is the push-event run on its tip, with the run id recorded; the ownership half of `drift-and-ownership` skips on these branches (R25); the first real packet must show how the PR displays the push-event checks, and until then that is UNKNOWN, not assumed. The diagnostic run (#535) already shows the mechanism itself works: a branch under `integration/**` runs all four jobs on its exact tip. **Rev 8: the first real packet branch (B05) has now run, and its `tests` job is red for reasons that belong to the base, not to the packet: `b01-base`'s workflow provisions no Docker image, and 71 of the 76 failures name the missing image; 4 more are inferred to follow, and 1 is a host-kernel test (§12.11, §12.12). Every packet cut from `b01-base` will start from that red baseline. How a PR would display the push-event run is still UNKNOWN: the B05 branch has no PR.**

**Conditions I would attach to option N**
1. No upper PR is ever merged while PR #86 stays DO NOT MERGE; upper PRs are opened as drafts; the stack is used for review and PR-event CI only.
2. Every packet run records `github.event_name`, the PR's `base.ref`, and `stack.base.ref`, `stack.position`, `stack.size`; a packet PR without `stack` metadata is not accepted as a valid stacked packet.
3. Decide how `b01-base` is gated: protect it with the intended checks (an admin action I will not take without authorization) or record a manual owner check per packet.
4. No force-push anywhere.

**Probe (needs your explicit authorization: it creates remote branches and draft PRs). It does not touch PR #86.**
1. Create `sandbox-network-isolation/probe-stack-1` from `cdc1619` (so its `ci.yml` carries the `b01-base` filter entry) and open a draft PR into `b01-base`.
2. Create `sandbox-network-isolation/probe-stack-2` one trivial commit above it and open a draft PR with base `probe-stack-1`, linked as a stack.
3. Record whether `drift-and-ownership`, `tests` and `typecheck-b03` run on **both** PRs as `pull_request` events, the `stack` fields, and the run ids.
4. Close both PRs without merging; delete both branches. Never attempt a merge.

Pass: both PRs get all three jobs as `pull_request` events (unknown 1 confirmed). Fail: option A. The probe cannot answer unknown 2 (effect on PR #86); that stays a risk to accept or avoid separately, and option A avoids it.

**Ownership for the B-chain (second review's proposal, evaluated)**
- Proposal: a separate `docs/architecture/sandbox_network_packet_ownership.json`, one entry per packet with its expected immediate base, permitted files, conditional files and shared-file restrictions; a checker that identifies the packet by exact branch name, verifies the direct base against the declared parent, compares the head against its immediate parent instead of `main`, fails on an undeclared branch under the workstream prefix, and records stack position, size and trunk. B03 declared explicitly, or its exemption recorded.
- Assessment: sound, and it closes the gap the spec relies on (OD-7). It keeps the H2 manifest untouched. Cautions: it is new code on the guarding path, so it needs its own packet, tests and a `ci.yml` change with the matching config-test update; the stack-aware parts depend on the probe result; and the per-packet file lists come from the spec's "Files" rows, which are partly descriptive ("the new module") and need to be made exact by you or by an explicit proposal reviewed by you.
- Until it exists, a green `drift-and-ownership` must not be read as ownership verification for these branches.

### 10.2 Host-capability facts

**B04 (TC-17) preflight, using the gate the repository itself uses** (`tests/core/sandbox/test_allowed_hosts.py::_namespaces_available`: `unshare --user --map-root-user --net --fork -- true`, `ip netns list` returns 0, `/sys/fs/cgroup/memory` exists and is writable):

| Prerequisite | This session's host | Hosted Ubuntu runner (job 139629977884) |
|---|---|---|
| `unshare` | present (util-linux 2.39.3); `unshare -n true` works | not isolated by the log |
| iproute2 (`ip`) | **not installed**; `apt-get -s install iproute2` reports "Unable to locate package" (package index not refreshed, so installability is UNKNOWN) | not isolated by the log |
| writable cgroup v1 memory controller | present (`/sys/fs/cgroup/memory` exists; the 14 `NamespaceBackend` tests ran and passed here) | the 14 `NamespaceBackend` tests skip with "requires unshare + a writable cgroup v1 memory controller"; the 4 `allowed_hosts` tests skip with the same plus iproute2 |
| `ip netns list` succeeding | untested (no `ip`) | untested |
| **TC-17 itself** | does not exist yet; UNVERIFIED | does not exist yet; UNVERIFIED |

Reading: **neither host satisfies the B04 gate as written.** This host is at least one prerequisite short (iproute2) and I have not shown it is only one; the hosted runner fails the cgroup condition for every `NamespaceBackend` test. Rev 2 said this host was a partial candidate on the strength of 14 passing `NamespaceBackend` tests; that was too generous. Those tests check general backend behavior, not the contract: `test_network_isolation_contract.py` states that "only `docker` is registered" and that `NamespaceBackend` equivalents are TC-17 in B04. The correct next check is the actual B04 preflight followed by TC-17, not another generic namespace run.

**What `NamespaceBackend` actually needs, against what the existing preflights check (rev 6, from the code):**

| Requirement of `NamespaceBackend` | In `test_allowed_hosts.py::_namespaces_available` (4 tests) | In `test_namespace_backend.py` preflight (14 tests) |
|---|---|---|
| `unshare` with user and net namespaces | checked | checked |
| mount, pid and uts namespaces (`unshare --mount --pid --fork --uts`) | **not checked** | **not checked** |
| `ip netns` (iproute2) | checked | not checked (not needed by those tests) |
| cgroup v1 memory controller, writable (`memory.limit_in_bytes`, `memory.swappiness`) | checked | checked |
| cgroup v1 **pids** controller, writable (`/sys/fs/cgroup/pids`, `pids.max`) | **not checked** | **not checked** |

Consequence: on a host that passes either preflight but lacks a writable pids controller or permission for the extra namespaces, the tests would error instead of skipping. I have not shown that on any host: this session's host has a writable `/sys/fs/cgroup/pids` and no `ip`. Spec B04 says cases "skip with a reason when namespaces or `ip netns` are unavailable" and "where it skips in CI the evidence is local", and its acceptance needs the F6 case to fail strictly for the documented reason, so a skip is not an acceptable B04 result and the hosted runner (which fails the cgroup v1 condition) can never produce it. B04's file list is the B01 suite and the reconciliation document, and `namespace_backend.py` is out of scope, so the complete preflight (all five rows) belongs in TC-17's own gate in the suite file; the two existing test files are outside B04's files and stay untouched. A host that meets the whole list: user, mount, pid, net and uts namespaces; `unshare`; iproute2 with `ip netns`; writable cgroup v1 memory and pids controllers with permission to create, configure and remove child cgroups. Docker is not a B04 prerequisite.

**B10 to B13 and B21 (Docker, iptables):**

| Fact | Evidence |
|---|---|
| Hosted runner: Docker works, an image pulls, A9 produced `MITIGATION_VERIFIED` (behavioral deny rule, AppArmor) | run 45736208613, job 139629977884 |
| Hosted runner: the `AF_ALG` seccomp test did not skip (no `AF_ALG` line in a log that prints every skip reason, 0 failed, manifest GREEN). An inference from the absence of a skip line | job log |
| Hosted runner: root or `sudo`, iptables provisioning, cgroup layout for B10 to B13: not checked | UNKNOWN |
| This session's host: no Docker daemon; Docker Hub, ghcr.io and mcr.microsoft.com refused by the session proxy | §5 |

So no available host is shown capable of Track A's provisioning requirement either. A controlled Linux VM is the fallback both reviews mention; it is not available in this session.

**Rev 14 update (2026-12-07).** You chose GitHub Codespaces as the host. This session cannot create or reach one (§12.16): the user-scoped Codespaces path, the repository-scoped Codespaces endpoints and the Codespaces and dev-tunnel hosts are all refused, and I created nothing. So no host is shown capable, as before. `own/host_capability_probe.sh` reports the facts this section lists (Docker daemon and image, root and capabilities, iptables variant, unshare, `ip netns`, cgroup v1 memory, IPv6, Python versions). Its only run so far is in this session's container, which has a Docker client but no daemon, no `ip`, and an `AF_ALG` socket refused by the kernel; that matches the findings above and makes it no candidate. It has not been run on a Codespace or on a hosted runner.

**Rev 16 update (2026-12-10):** the probe output arrived (2026-12-09T14:58Z, a GitHub Codespace). The reading against B04's preflight and B10's acceptance is in §10.6: that host is not capable for B04 and plausible for Track A with three caveats. The sentence above that the probe "has not been run on a Codespace" is therefore historical (rev 14).

### 10.3 Current-main reconciliation stage (added in rev 4)

The third review asked for reconciliation against `cc446f8` to be an explicit stage. It is. What is established in rev 4 (from the non-shallow scratch clone `dry/`; `aud_main_side.txt` and `aud_head_side.txt` list the files):

| Fact | Value |
|---|---|
| Merge-base of `main` and the stack | `7464a84` |
| `main` since the merge-base | 240 commits, 80 changed files: 26 under `tests/`, 16 under `docs/`, 13 under `core/`, 9 under `interface/`, 4 under `scripts/`, 2 under `.github/`, the rest top-level files or smaller directories |
| Stack side (merge-base to PR #86 head) | 86 commits (60 to `b01-base`, 26 in PR #86), 42 changed files |
| Files changed on **both** sides | exactly one: `.github/workflows/ci.yml` (hand-resolved, §3) |
| Files `main` changed under sandbox, docker, namespace, `_net_proxy`, `_seccomp`, `admission` or `contracts` paths | **0** |
| Product sources under `core/sandbox/` that import a module `main` changed | none (direct imports, AST scan) |
| Sandbox tests that import a module `main` changed | none directly; every test inherits `tests/conftest.py`, which `main` changed (the auth fixture, `interface.auth`) |
| Behavioral evidence | The full suite on the merged tip fails exactly where `main` and the PR head already fail, plus the Docker-only A9 test (§4.2) |

Reading: the files named in the third review's list are stack-side changes, so they cannot conflict with `main` textually. Its conclusion that a clean textual merge proves nothing about compatibility is correct, and the table above is the evidence for compatibility, not the conflict count. The scan covers direct imports only; transitive coupling, Docker and Windows behavior, and hosted behavior remain open.

**Rev 6 additions.** The 13 `main`-only files under `core/`: `core/cognitive/content_anchor.py`, `intent.py`, `planner.py`; `core/workers/planner.py`; `core/orchestrator.py`; `core/merger.py`; `core/model_router.py`; `core/capabilities/adapters/model_router_adapter.py`; `core/context.py`; `core/error_ref.py`; `core/event_bus.py`; `core/privacy.py`; `core/memory/backends/sqlite_storage.py`. None is under `core/sandbox/`. The seven stack-side sandbox paths are `admission.py`, `_net_proxy.py`, `_sandbox_network.py`, `_seccomp.py`, `docker_backend.py`, `namespace_backend.py` and `contracts.py`. Candidate against `main` is 87 commits ahead and 0 behind (API). Static coupling, both directions: the transitive import closure of `core/sandbox/` is 13 non-test modules and none was changed by `main`; no Python file outside `tests/` and `core/sandbox/` mentions `core.sandbox`, by import or by string. So the shared-infrastructure changes have no static path to the sandbox package; what remains is `tests/conftest.py`, CI, and anything dynamic that a static scan cannot see.

**Stage definition.** (1) Candidate checkpoint: the facts above plus the diagnostic hosted run (done in rev 5, green, §12.3). (2) Final integration, from a fresh base on the then-current `main` (§11): repeat the file-intersection, import scan and failure-set comparison, because `main` is still moving (240 commits so far); require the `pull_request`-event run on the actual PR. **Reopen condition:** any change on `main` under `core/sandbox/**`, `tests/core/sandbox/**`, `tests/ci/**`, or to the scripts the CI group edits, or to `tests/conftest.py`.

**Watch list (rev 6): open PRs into `main` that touch this stage's reopen-condition paths.** None is merged, so none changes anything yet; each would need the stage repeated if it lands first.

| PR | State | Paths of concern | Note |
|---|---|---|---|
| #107 `fix/ci-gate-r1a-hardening-oct2026` | draft, "NOT for merge", `mergeable_state` dirty, last updated 2026-11-02 | `ci.yml` (the one file also changed by the stack), `scripts/ci_test_gate.py`, `scripts/ci_gate_report.py`, two gate tests | The stack's design keeps `ci_test_gate.py` unchanged (H-D8). If this ever lands, `ci.yml` is hand-resolved again and the gate contract is rechecked. Rev 7: it also edits `tests/test_ci_test_gate.py`, which #122 has since rewritten (318 changed lines); its `mergeable_state` is still dirty (checked 2026-12-03) |
| #112 `feat/debt-025-auth-audit-eventstream-nov2026` | draft, updated 2026-11-28 (rev 15); rev 16: head `937e52a4ad0d`, updated 2026-12-09T15:03Z | `tests/conftest.py`: the `_api_auth_opt_out` fixture, which your step 5 names (rev 16: still +12/-1; the PR has nine files, others under `interface/` and `tests/`, plus `main.py` +8/-0, which #114 and #132 also change) | Re-run the conftest reconciliation if it lands |
| #113 | **closed unmerged** (rev 13), replaced by **#129** (open, dependabot, same bump 3.0.3 to 3.0.5) | `.github/workflows/release.yml` | Action-version bump. Rev 16: #129's head moved to `2e945da7b12a` (was `723c18de` on 2026-12-09; updated 2026-12-10T09:26Z); its file list is still one line in `release.yml` (+1/-1) |
| #33, #32 | open (dependabot) | `requirements.txt` (chromadb 0.5.3 to 1.5.9; sentence-transformers range) | Step 5's chromadb pin; recheck the CI pins and the offline-model observation in §8 |
| **#122 (merged 2026-12-02, `e08f77e`)** | **landed** | `ci.yml` (`tests` becomes an aggregate over a 3.11/3.12 matrix), `tests/test_ci_test_gate.py` | **The reopen condition fired.** Details and options in §10.5 |
| **#123** `fix/sandbox-test-unique-sleep-marker-nov2026` (rev 7) | open, not draft, updated 2026-12-02 (rev 15); rev 16: head `c16fdc53f9b2`, updated 2026-12-09T15:03Z, file list re-read and unchanged (the same one file, +41/-17) | `tests/core/sandbox/test_namespace_backend.py` (+41/-17; a test-only flake fix, per its body) | A reopen path (`tests/core/sandbox/**`). The stack does not change that file, so no textual conflict (checked against the stack-side file list). It matters for B04, whose host runs this backend's tests; repeat the stage if it lands first |
| **#124** `fix/g4-0013-sqlite-error-classification` | **merged 2026-12-03 (`dcea09c`)** | `core/memory/backends/sqlite_storage.py`, `core/memory/unified_memory.py`, a new 2,692-line test file, two small test edits | Outside every reopen path; now part of `main` (§10.5, rev 8 update) |
| **#125 (merged 2026-12-03, `9e50e37`)** | **landed** | `ci.yml` (+19 lines: a print-only SQLite-runtime step in `tests_matrix`, before the suite) | The `ci.yml` reopen path fired a second time. Additive; no pin on it in `main`'s gate test (§10.5) |
| **#126 (merged 2026-12-04, `76b6514`)** | **landed** | `CURRENT_STATE.md` (+2), `KNOWN_ISSUES.md` (+3/-2), `README.md` (+3/-3), the DEBT ownership register (+2), `docs/reports/SESSION4C_REPORT.md` (+1/-1), a new 81-line G4 closure record | Documentation only; no `ci.yml`, no sandbox path. `CURRENT_STATE.md` and `KNOWN_ISSUES.md` are documents the §11 item 6 reconciliation edits, so the final integration starts from their new text |
| **#127** `docs/c-e-closure-record-dec2026` (rev 9) | **landed** (merged 2026-12-05 22:32Z as `219651c`, rev 12; open in rev 9 to rev 11) | `CURRENT_STATE.md` (+2), `KNOWN_ISSUES.md` (+1) | Documentation only, base `main`; touches the same two documents as #126. Outside every reopen path |
| #115, #118, #120, #121 (rev 7; file lists re-read in rev 16, 2026-12-10 about 15:30Z) | open (#115 head `1beb235`, #118 `d87f463` draft, #120 `36c12e9`, #121 `eb0e64e`) | #115: one file, `tests/test_updater_error_disclosure.py` (+18/-2). #118: nine files under `interface/`, `tests/` and one report, none a reopen path. #120: `KNOWN_ISSUES.md` (+1/-1), one ADR file, one new test under `tests/core/cognitive/`. #121: `KNOWN_ISSUES.md` (+2/-0) | No overlap with `.github`, `core/sandbox`, `tests/core/sandbox`, `tests/ci`, the CI scripts, requirements or sandbox documents; #112 still changes `tests/conftest.py`. **New in this reading:** #120 and #121 edit `KNOWN_ISSUES.md`, a document the §11 item 6 reconciliation edits (as #126 and #127 did), so a landing before the final integration changes the text that reconciliation starts from. (#114 was in this row until rev 15; it has since been redone and merged, and it does touch `ci.yml`: see its own row below) |
| **#130** `fix/installer-apt-packaging` (rev 14) | **open draft** (yours; opened 2026-12-07T15:36Z; head `2dd0134`); its CI (run #607) is red | `ci.yml` (+69: a step in an existing job and a new `windows-frozen-smoke` job), `release.yml`, `pyproject.toml`, `requirements.txt`, `main.py`, `install.sh`, 44 files in all; **no** sandbox, `scripts/`, `tests/ci` or drift path | **A reopen path (`ci.yml`) with a semantic effect.** Textually it adds no conflict with the candidate's `ci.yml` (two conflict regions with and without it). But `main`'s job-set pin (`tests/test_ci_test_gate.py`, 4 jobs) fails on it, and PR #86's `test_ci_workflow_config.py` pins the job set as well. If it lands first, the hand-resolved `ci.yml` and both pins take the new job; repeat the stage. Details in §12.16 **Rev 15: you chose to plan around it and change nothing on it (§12.17); it is still an open draft at `2dd0134`.** Rev 16 (2026-12-11): GitHub reports its mergeable_state as `dirty` against the current `main`; I did not examine why and did not test it against the new `main`. |
| **#114** "fix(workflow): single-flight claim on instance_id, redone anew" (DEBT-028; rev 16) | **landed** (merged 2026-12-10T09:24:29Z as `be7519a3fae7`; listed as open until rev 15) | 16 files by the REST list: `ci.yml` (+36, the `workflow-claim-windows` job), `tests/test_ci_test_gate.py` (+6/-1, the job-set pin), `KNOWN_ISSUES.md`, `config/settings.toml`, `main.py`, ADR files, files under `core/events/`, `core/runtime/` and `core/workflow/`, new tests; **no** sandbox path by name | **The `ci.yml` reopen path fired a third time.** Details in §10.5, rev 16 update. #130's job-set pin failure now also needs the fifth job, and #130 is still cut against the old `main` tip: whether it merges cleanly with the new `main` was not tested |
| **#133** "fix(auth): Windows API token was readable by other local users while being written (DEBT-025)" (rev 16; first seen on 2026-12-10 as "Windows API token file: second-account read probe", rewritten on 2026-12-11) | **open draft** (head `f212639ba180`, updated 2026-12-11T07:26:51Z, mergeable_state `behind`; the head was `d85f862d6257` on 2026-12-10) | Five files: `scripts/check_token_acl_windows.py` (+286/-2), `tests/test_check_token_acl_windows.py` (+94), `interface/auth.py` (+90/-4), `tests/test_api_auth_boundary.py` (+48/-11) and a report under `docs/reports/` (+54); no workflow, no sandbox path, not `tests/conftest.py` | Touches the token-ACL script, one of the `main`-specific items of your step 5. `interface/auth.py` and the auth-boundary test are in the area of the conftest auth fixture of the same step; I did not read their hunks, so whether that fixture is affected is UNKNOWN. Repeat the step-5 check if it lands first |
| **#131** "[DRAFT - HOLD, lands with C-d] feat(runtime): C-b super ..." (rev 16; not in rev 15's list) | open draft (head `fe1e937b3846`, updated 2026-12-10T01:43Z) | `core/runtime/watchdog.py` (+275/-10) and `tests/test_watchdog_supervised_stop.py` (+1,438) | Outside every reopen path by name |
| **#132** "feat(companion): add owner-controlled QR pairing for Android Companion" (rev 16; not in rev 15's list) | open draft (head `1bf4a6190442`, updated 2026-12-08T12:38Z) | Nine files: `interface/companion_pairing.py` (+790), `interface/web/companion.html`, `interface/api.py`, `interface/tray.py`, `main.py`, `config/settings.toml`, `tests/test_companion_pairing.py`, and **`requirements.txt` (+2) and `pyproject.toml` (+2)**: it adds `qrcode>=8.0` and `cryptography>=44.0.0` | **A requirements path.** It does not touch the chromadb pin or any line PR #86's side changes (PR #86's side changes none of `requirements.txt`, `pyproject.toml`, `config/settings.toml` or `main.py` against the merge-base with `main`, checked 2026-12-10); if it lands first, rerun the step-5 dependency check and the offline-model observation of §8 with the two new packages, which I did not assess |
| **#134** "test: wait for the worker instead of sleeping a fixed time in the claim tests" (rev 16) | **merged** 2026-12-10T20:11:39Z (head `f2925420c65b`; opened 2026-12-10T15:03:50Z; into `main` `be7519a3fae7`; merge commit `081706b293d2`) | One file, `tests/test_workflow_instance_guard.py` (+23/-9): the test file that #114's new `workflow-claim-windows` job runs | No `ci.yml`, no sandbox path; relevant only because the job it feeds is now one of the five in both job-set pins |
| **#135** "docs: record the owner's acceptance of ADR-KERNEL-10 (Dec 10, 2026)" (rev 16) | **merged** 2026-12-10T20:22:25Z (head `b5951393283d`; merge commit `4fb2de714ebc`, the present `main`) | Three files: `KNOWN_ISSUES.md` (+1/-1, the DEBT-028 row only; the DEBT-023 and DEBT-040 rows are identical before and after), `ADR_INDEX.md` and `ADR_KERNEL_10_WORKFLOW_INSTANCE_CLAIM.md` | Documentation only; it changes the text that the step-6 reconciliation of `KNOWN_ISSUES.md` starts from, in one unrelated row |

### 10.4 Two bodies of work inside PR #86 (added in rev 4)

| Group | Commits | Files | Content |
|---|---|---|---|
| **B03 product** | 14: `b74bbdd` to `a887e14` | 3: `core/sandbox/backends/_sandbox_network.py`, `tests/core/sandbox/test_sandbox_network_guards.py`, the reconciliation document | Inert capacity and IPv6 guards, successive hardening rounds, evidence sections 22 to 22.9 |
| **CI remediation** | 12: `5dbdf8f` to `cdc1619` | 20: `ci.yml`, four `scripts/ci_*` scripts, `tests/ci/` constraints and manifest, six fixtures, five CI test files, and two existing product test files | Docker provisioning and preflight, A9 verifier, JUnit execution manifest, pinned toolchain, `typecheck-b03`, `pull_request` filter. **No `core/` source change** |

Facts: no file appears in both groups. Cherry-picking the 12 CI commits and then the 14 B03 commits onto `e226660` (scratch worktree `wt_split_a/`, local only) applies without conflict and produces tree `221866d4db0d9bfa2468d92da24f5f5b58169cc4`, identical to the tree of PR #86's head. The groups are therefore independent at tree level, and run #528 covers the combined tree. It does not show that either group passes alone.

The CI group modifies two existing product test files, which is the part of the CI scope a reviewer should read for "no weakening": `tests/core/sandbox/test_docker_backend.py` (+104, -95) and `tests/core/sandbox/test_seccomp.py` (+229, -22). Two test names are removed and 13 added. The removed ones were host-state-dependent checks: `test_a9_af_vsock_socketcall_bypass_is_consistent_with_lsm_state` asserted that the bypass was open when no LSM was active, and `test_af_alg_is_unreachable_on_this_host_regardless_of_seccomp` documented that this kernel refuses `AF_ALG` anyway. The replacements are `test_a9_af_vsock_socketcall_bypass_is_mitigated_by_the_container_deny_rule` and twelve seccomp tests (production filter blocks `AF_ALG` and `AF_VSOCK`; probe failure modes). Marker lines mentioning skip or xfail went from 5 to 7 and from 5 to 13 (a `grep` count, not a semantic count). I have not redone an equivalence review of each replacement in this revision.

Recommendation: keep one PR, but present evidence per scope in the final PR (B03 product; CI remediation; each later packet). The B03 group pairs with Track A; the CI group is shared infrastructure that every packet's PR-event CI depends on (§10.1). Splitting PR #86 into two PRs is option D's mechanism and is your decision; nothing is done.

---

### 10.5 Rev 7: what `main`'s CI change does to the hand-resolution

**Fact base (all read-only; scratch clone `dry/`, `origin/main` fetched at 2026-12-02).**

| Fact | Value | Evidence |
|---|---|---|
| New `main` | `e08f77e`, one commit after `cc446f8`: "ci: run the suite on Python 3.11 and 3.12 with independent completion receipts (C-e) (#122)"; `main`'s own runs on it are green (push run 542) | REST and `git log` |
| What it changes | `.github/workflows/ci.yml` (82 changed lines), `tests/test_ci_test_gate.py` (318 changed lines); 241 commits on `main` since the merge-base; its message says gate script, allowlist, requirements, drift and Windows jobs, triggers and the check name `tests` are unchanged | `git diff cc446f8 origin/main`; commit message |
| New job shape | `tests_matrix` (`name: tests (<ver>)`, `fail-fast: false`, Python `['3.11','3.12']`) runs the old steps once per interpreter. Each leg records only its own receipt as a job output (`python_311_result`, `python_312_result`). The aggregate `tests` job (name preserved, `needs: [tests_matrix]`, `if: always()`) is green only if the matrix result and both receipts are exactly `success` | the diff |
| Step wiring that `main`'s test pins | the `record_result` step is the last step; `run_suite` < artifact upload < `exit_code_gate` < `record_result`; the receipt is `success` only if `job.status` is success and the suite and gate steps ran and the gate succeeded | `tests/test_ci_test_gate.py` at `e08f77e`, lines 450 and 451 |
| Conflicts with the stack | `git merge-tree --write-tree origin/main cdc1619`: one content conflict, `.github/workflows/ci.yml`. Stack side 42 files, `main` side 81, the only file on both sides is `ci.yml`. No `main` file under sandbox, docker, namespace, `_net_proxy`, `_seccomp`, `admission` or `contracts` paths | `git diff --name-only`; `git merge-tree` |
| The stack's `tests` job | 14 steps on one interpreter (`python-version: '3.12'`): checkout, Python setup, dependency install, then 32-bit toolchain, pinned Docker Engine provisioning, Docker preflight and test-image provisioning, the suite, the A9 and manifest verdicts, the gate, and a final "fail unless A9 and manifest passed" step. Four `upload-artifact` steps with **static** names (`docker-engine`, `docker-preflight`, `pytest-output`, `test-execution-evidence`) | `ci.yml` at `61a21d4` |
| The stack's config test | `tests/test_ci_workflow_config.py` addresses the `tests` job directly: 8 uses of `_steps("tests")` and 2 of `["jobs"]["tests"]` (for example the job `env` pin) | grep at `cdc1619` |

**What this means, and what I do not know.**

1. **The stack's steps now sit in a job that runs twice.** Moving them under `tests_matrix` unchanged would run the Docker provisioning, the A9 build and the manifest check on both interpreters. GitHub's `upload-artifact` rejects a second upload with the same name on one workflow run. I did not test that here; it is documented behavior, and `main` itself renamed its `pytest-output` artifact to `pytest-output-<ver>` in the same change. The other three static names would need the same treatment.
2. **The Docker-dependent tests need provisioning on any leg that runs them.** Locally the 76 Docker runtime tests fail without a daemon (§4.2), and they ran on the hosted candidate only because the stack provisions Docker first. So running the full suite on a leg without the provisioning steps would fail those tests, and excluding them would be a coverage change that I do not propose without your ruling. I have not run this on a hosted leg, so "fail, not skip" is established for the local host only.
3. **Where the stack's "fail unless A9 and manifest passed" step goes matters.** It must come before `record_result` (that step must stay last), and a failing step makes `job.status` non-success, so the receipt would record failure and the aggregate would turn red. That is consistent with `main`'s design, but whether `main`'s 134 gate tests accept the extra steps in between is UNKNOWN until tried.
4. **The config test needs repointing, not weakening.** Its pins on `tests` (including the Docker image env pin) have to move to `tests_matrix`, as `main` did for its own gate test, each still asserting the same property. That is the "updated config test" of your step 4, redone.
5. **The 3.11 leg has no evidence for the stack on a hosted runner.** `requires-python` is `>=3.11` in both trees, so 3.11 was always supported on paper. Indicative local results only: all 315 Python files of PR #86's head compile under Python 3.11.18 with no syntax error, and a six-file subset (`test_sandbox_network_guards.py` and the five CI-group test files) gave **703 passed, 0 failed under 3.11.18** in a fresh venv with only `pytest` and `PyYAML` (one config warning: unknown `asyncio_mode`, because the plugin was not installed). Limits: not the full suite; no Docker, namespace or network-dependent test ran; the interpreter is 3.11.18 on this host, not the runner's.

**Options for the resolution (PROPOSED; nothing tried, nothing to decide today).**

| Option | Shape | Consequence |
|---|---|---|
| M1 | All the stack's steps inside `tests_matrix`, on both legs; per-version artifact names; the final A9/manifest step before `record_result` | Smallest change to both contracts and symmetrical, which matches `main`'s own rule that each leg publishes only its own receipt. Costs a second Docker provisioning and A9 build per run (the repo is public, so the cost is wall-clock) |
| M2 | The stack's Docker, A9 and manifest steps only on one leg (3.12) | Does not work for the Docker tests on the other leg unless those tests are excluded there (point 2), so it needs a coverage ruling |
| M3 | A separate evidence job for Docker, A9 and manifest, added to the aggregate's `needs` | Changes the required-check topology that `main` kept deliberately stable, and the manifest check reads the full suite's JUnit output, so it would need that output passed between jobs |

My lean is M1, as a lean and not a recommendation to act on: it is untested, and the resolution should be done once, at the final integration from fresh `main` (§11 item 1), because `main` moved again today. What I would like from you now is only a steer on one policy question, which is decision (e) in §12.10: should the stack's Docker, A9 and manifest evidence be required on both interpreters, or is one enough? **Rev 8: you answered "yes" to that either/or question; I read it as both interpreters, which is M1's evidence policy (§12.11). **Rev 9: that is my reading, not a confirmed decision, and M1 remains PROPOSED integration work: not done, not verified.** The resolution itself still happens at the final integration.**

**Rev 8 update (2026-12-04T00:31Z): `main` moved again.** `main` is now `9e50e37`, 17 commits after `e08f77e`. PR #124 brought the memory backend's G4 migration (`core/memory/backends/sqlite_storage.py`, `core/memory/unified_memory.py`, a new 2,692-line test file, small edits to `tests/test_session4b_memory_hardening.py` and `tests/test_session4c_architecture.py`). PR #125 adds 19 lines to `ci.yml`: a print-only step, "Record the SQLite runtime this leg loads", in `tests_matrix` before "Run test suite"; per its message it never gates, and `tests/test_ci_test_gate.py` has no reference to it (grep for `sqlite`). `main`'s own run 549 on `9e50e37` is green. Re-check against the stack: `git merge-tree` of `main` with the diagnostic candidate still shows exactly one content conflict, in `ci.yml`. Against the original merge-base `7464a84`, `main` has 84 changed files (258 commits) and PR #86's head has 42 (86 commits); the only file on both sides is `ci.yml`, and none of the 84 `main`-side files has `sandbox`, `seccomp` or `docker` in its path. The #125 step is additive and sits before the suite, so it does not change the options above, but the final `ci.yml` resolution has to carry it as well. The diagnostic candidate is now 87 commits ahead of and 18 behind `main`. I read #124's three small edits (`unified_memory.py` +4/-1, `tests/test_session4b_memory_hardening.py` +5/-1, `tests/test_session4c_architecture.py` +7/-2): the two test edits only change where the memory tests look for the SQLite trigger and column DDL (the module source instead of `_init_sync`), and `unified_memory.py` passes `migrate=True` explicitly. None touches sandbox code, and I found no interaction with the stack's files by reading. Reading is not a test, so only the full suite on the integrated tree can show it; that is a final-integration step (§11).

**Rev 9 update (2026-12-04T20:02Z): `main` moved a third time.** `main` is now `76b6514`, two commits after `9e50e37`: PR #126 ("docs: close G4 on the owner-amended FTS/SQLite scope ...") and its branch commit. It changes six files, all documentation: `CURRENT_STATE.md`, `KNOWN_ISSUES.md`, `README.md`, the DEBT ownership register, `docs/reports/SESSION4C_REPORT.md`, and a new `docs/reports/g4-fts-correctness/G4_CLOSURE_RECORD_DEC2026.md`. `git merge-tree` of `main` with the diagnostic candidate still shows exactly one content conflict, in `ci.yml`. Against the original merge-base `7464a84`, `main` has 86 changed files (260 commits) and PR #86's head has 42; the only file on both sides is `ci.yml`. The candidate is 87 commits ahead of and 20 behind `main`. `main`'s push run 552 on `76b6514` succeeded. Re-checked 2026-12-05T13:52Z: `main` is still `76b6514`; PR #127 (documentation only) is open against it.

**Rev 12 update (2026-12-06T17:16Z): `main` moved a fourth time.** `main` is now `219651c`, one commit after `76b6514`: PR #127 ("docs: record the merged CI stage C-e (3.11/3.12 matrix with independent completion receipts)"), merged 2026-12-05 22:32Z. It changes two documents, `CURRENT_STATE.md` (+2) and `KNOWN_ISSUES.md` (+1), and no workflow, script or test file; `ci.yml` is identical to the `76b6514` version, so the statements of §12.13 about its triggers stand. `git merge-tree` of `main` with the diagnostic candidate still shows exactly one content conflict, in `ci.yml`. The candidate is 87 commits ahead of and 21 behind `main`. `main`'s push run 555 on `219651c` succeeded. The added text records that PR #122 landed and that the required check `tests` aggregates the 3.11 and 3.12 legs with independent completion receipts, which this report already carries (§10.3, R40). It is outside every reopen path.

**Rev 13 update (2026-12-07T00:09Z): `main` moved a fifth time.** `main` is now `5642362`, one commit after `219651c`: PR #128 ("fix(runtime): C-a - clear WorkingMemory first and publish no completion event on cancellation in ExecutionRuntime.invoke"), merged 2026-12-06 23:56Z. It changes `core/runtime/execution_runtime.py` (+31/-6 by `git diff --numstat`) and adds `tests/.../test_execution_runtime_cancellation_cleanup.py` (299 lines); no workflow, script or sandbox path. `git merge-tree` of `main` with the diagnostic candidate still shows exactly one content conflict, in `ci.yml`. The candidate is 87 commits ahead of and 22 behind `main`. `main`'s push run 558 on `5642362` succeeded. PR #86's side does not touch `core/runtime/`, and the only `ExecutionRuntime` text in `core/sandbox/backend.py` is a docstring present on both sides. It is outside every reopen path.

**Reopen condition status.** Fired twice (#122, and #125 through `ci.yml`; #124 and #126 touched no reopen path). Open PRs that would fire it again if they land first: #123 (`tests/core/sandbox/`), #112 (`tests/conftest.py`), #107 (`ci.yml` and the gate scripts). The candidate branch is not rebuilt: it stays a record of the stage as it stood at `cc446f8`.

**Rev 16 update (2026-12-10): `main` moved a sixth time.** `main` was `be7519a3fae7` at that read (it has moved again since: see the re-check at the end of this section), the merge of PR #114 ("fix(workflow): single-flight claim on instance_id, redone anew", DEBT-028; merged 2026-12-10T09:24:29Z), one step after `5642362`. By the REST file list it changes 16 files: `ci.yml` (+36: a new job `workflow-claim-windows` on `windows-latest`, Python 3.12, that runs `tests/test_workflow_instance_guard.py` with a subset of dependencies and emits failure annotations; it is independent, not a dependency of `tests` and not a required check), `tests/test_ci_test_gate.py` (+6/-1: the job-set pin now lists five jobs, `drift-and-ownership`, `tests_matrix`, `tests`, `token-acl-windows` and `workflow-claim-windows`), `KNOWN_ISSUES.md`, `config/settings.toml`, `main.py`, an ADR and its index entry, new and changed files under `core/events/`, `core/runtime/` and `core/workflow/`, and new tests. None is under `core/sandbox/`, `tests/core/sandbox/` or `tests/ci/` by name; I read only the `ci.yml` and gate-test hunks. `git merge-tree --write-tree` of `main` with PR #86's head `cdc16193a854` (merge-base `7464a84fa869`; 86 commits on PR #86's side, 272 on `main`'s; run at about 10:30Z and re-run at about 15:35Z with the same result) still reports exactly one conflicted path, `.github/workflows/ci.yml` (result tree `39ae020d92bc`). This run used PR #86's head and not the stale candidate `61a21d4`, so its commit counts are not comparable with the earlier lines; the conflict count is. **Effect on M1 to M3:** none on their shape. The resolved `ci.yml` has to carry `workflow-claim-windows` as `main` has it, and both job-set pins (`main`'s `tests/test_ci_test_gate.py` and PR #86's `tests/test_ci_workflow_config.py`) have to list the union of the jobs: by my reading (untested) `main`'s five plus the stack's `typecheck-b03`, and `windows-frozen-smoke` if #130 lands first. The new job's behavior with the stack's tree is UNVERIFIED (it runs only on Windows and imports none of the sandbox code). **Reopen condition status:** fired a third time, by #114 (`ci.yml` and the gate test); #133 (open draft, the token-ACL script and its test, no workflow) is new and touches a step-5 item. **Rev 16 re-check (2026-12-11):** `main` is now `4fb2de714ebc` after PR #134 (one test file) and PR #135 (documentation recording the owner's acceptance of ADR-KERNEL-10: `KNOWN_ISSUES.md` +1/-1, the DEBT-028 row, plus two ADR files); neither touches `ci.yml` or a sandbox path. `git merge-tree --write-tree` of the new `main` with PR #86's head gives the same single conflict (`.github/workflows/ci.yml`), result tree `f98bd4998ab3` (86 commits on PR #86's side, 277 on `main`'s). #133 was rewritten (five files, §10.3).

### 10.6 Rev 16: the host probe result, and two B04 findings (cgroup and baseline)

**Probe result.** You ran `host_capability_probe.sh` (draft-2026-12-07) on a GitHub Codespace and pasted the output (run at 2026-12-09T14:58:52Z). I did not see the host; everything below is from your paste.

| Fact | Value |
|---|---|
| OS, kernel, size | Ubuntu 24.04.5 LTS; Linux 6.8.0-1070-azure; 4 CPUs; 15,993 MiB; the probe's `virtualization` line says `docker` |
| Privilege | user `codespace` (uid 1000), in group `docker`; passwordless sudo: yes; effective capabilities of the user process: none; `CAP_NET_ADMIN` is in the bounding set |
| Docker | client and daemon 29.9.2-2 (above the 29.8.0 floor of H-D13c); daemon reachable; reported as containerized; cgroup version 2, driver cgroupfs; storage overlayfs; security options apparmor (default profile), seccomp (builtin), cgroupns; `alpine:3` not present locally; the registry HEAD returned 401 (reachable; no pull was tried) |
| Firewall tooling | `iptables` and `ip6tables` 1.8.10 **legacy**; `nft` 1.0.9 present; the probe's rule listing printed one line for `INPUT` and found no `ocbsbx` rules |
| Namespaces and cgroups | `unshare --user --map-root-user --net` ok; `ip netns list` ok; `/sys/fs/cgroup` is `cgroup2fs`; **no `/sys/fs/cgroup/memory` and no `/sys/fs/cgroup/pids`** |
| IPv6 | 2 addresses on interfaces; `disable_ipv6` is 0 for `all` (spec section 9 reads that as on) |
| Kernel fact behind run #545's one non-image failure | an `AF_ALG` socket can be created: allowed |
| Toolchain | Python 3.11.9 and 3.12.3; git 2.56.0; `venv` ok |

**Reading against the specification (PROPOSED; a reading of facts, not a judgment of the host; each packet's acceptance text decides).**

| Packet | Reading | Why |
|---|---|---|
| B04 (TC-17) | **Not capable on this host** | The repository's own preflight, `_namespaces_available()` in `tests/core/sandbox/test_namespace_backend.py` (and a copy in `test_allowed_hosts.py` on the stack), requires `unshare --user --map-root-user --net --fork` to succeed and `/sys/fs/cgroup/memory` to exist and be writable; this host has no such directory, so TC-17's cases would skip, and B04's acceptance needs the F6 case to fail strictly, which a skip is not. The hosted runner has the same limit (its 14 `NamespaceBackend` tests skip, §10.2) |
| B10 to B13, B21, B22 | **Plausible, with three caveats** | A Docker daemon, root by sudo, `unshare` and `ip netns` are present. (1) iptables is the **legacy** variant: the specification records only nf_tables as tested and legacy as untested (risk R4), so B10 here would be the first legacy evidence, not a confirmation. (2) The daemon is containerized: the rules and the `ocbsbx+` bridges would live in the Codespace container's network namespace, not on the VM, so the evidence record must say so, and whether it carries to a real host is yours to decide (PROJECT_INSTRUCTIONS 14.4). (3) IPv6 is on: spec section 9 refuses networked sandbox creation when IPv6 is on or unknown, so once B11 wires the guard in, the Docker host tests would hit the refusal unless IPv6 is disabled for `all` and `default`; whether this host allows that sysctl was not tested |
| B14 (optional) | Not assessed | The two IPv6 addresses may be loopback and link-local only; routable IPv6 was not probed |

**What the probe leaves unclear.** (a) The one-line `iptables -S INPUT` count fits the policy line alone, but an error message is also one line; `sudo iptables -w -S INPUT` settles it. (b) `alpine:3` was not pulled. (c) The `iptables` alternative (`update-alternatives --display iptables`) and whether global-scope IPv6 exists (`ip -6 addr show scope global`) are not in the probe. (d) The probe does not test mount, pid or uts namespaces or the pids controller, which the repository's two preflights do not check either (§10.2). I offered three read-only commands for (a) and (c); no answer yet.

**B04's cgroup requirement (checked against the code on 2026-12-09 and 2026-12-10).**

| Check | Result |
|---|---|
| Where the cgroup v1 requirement is | `core/sandbox/backends/namespace_backend.py` hardcodes `/sys/fs/cgroup/memory` and `/sys/fs/cgroup/pids`, writes `memory.limit_in_bytes`, `memory.swappiness` and `pids.max`, and detects OOM through `memory.failcnt`, which exists only in v1. The cgroup lines are identical on `main` and on `b01-base` |
| Whether the specification says anything | No: the master specification never mentions cgroups. The v1 gate is in the test files' skip condition and in the backend |
| Any v2 code path | None: no `memory.max`, `memory.events`, `cgroup2`, `cgroup.subtree_control` or `cgroup.controllers` anywhere in `core/` or `tests/` on `main` (the clone at `5642362`) or on `b01-base` (`git grep`, 2026-12-10) |
| What changing it would mean | Making `NamespaceBackend` run on a v2-only host is a change to `namespace_backend.py`, which B04's row lists as out of scope; deciding remediation or withdrawal belongs to DG-2 and B30. It is a separate scope, not a change to B04's acceptance |
| Hosted CI today | The hosted runner is cgroup v2 in effect (its 14 `NamespaceBackend` tests skip, §10.2), so the backend has no hosted coverage: INFERRED from the skips, not measured |
| External direction (read 2026-12-09) | systemd v258 removed cgroup v1 support (LWN, 2025-08-29, which also reports warnings from v253 and v257 disabling it unless forced with `SYSTEMD_CGROUP_ENABLE_LEGACY_FORCE=1`; systemd's own NEWS file could not be fetched); Docker Engine 29 deprecated cgroup v1 and "will continue to be supported until May 2029" (Docker's deprecation page); Kubernetes moved v1 into maintenance mode in 1.31 (its blog), and KEP-5573 targets 1.35 for deprecation with removal "no earlier than 1.38" (the KEP page, read 2026-12-10; its status then was BETA, and I did not confirm that it shipped as targeted) |

Consequence (INFERRED): `NamespaceBackend` only works on hosts that current systemd can no longer provide by default, which is an input to DG-2 (remediate or withdraw). B04's findings section is the place to record it once B04 runs.

**B04's baseline provenance.**

| Item | Fact |
|---|---|
| `namespace_backend.py` blob ids (git) | `main` and `f63e9ab`: `b058fd7f`; `1b61b69`, `b01-base` and the `sandbox-fabric` tip: `533e86d3`. The two files differ by 273 diff lines (+152/-21): the stack's adds the named-netns, veth, per-sandbox /30 (`10.200.0.0/16`) and `AllowlistProxy` wiring and declares `NETWORK_ALLOWLIST` |
| What `main`'s backend does | Deny-all: it runs the payload under `unshare ... --net` and declares `NET_NAMESPACE` and `NETWORK_DENY_DEFAULT`; no `NETWORK_ALLOWLIST` anywhere in `core/sandbox`; `admission.py` rejects non-empty `allowed_hosts` ("no Phase 1 backend enforces yet"). I found no veth, named-netns, proxy or `10.200` code |
| What DEBT-040 says (`KNOWN_ISSUES.md` on `main`) | `NamespaceBackend` "(on `main`, which claims `NETWORK_ALLOWLIST`)" connected through gateway `10.200.0.1` (seen from `10.200.0.2`) to a `0.0.0.0` listener, "by an unmodified-backend scratch probe on one host". Commit `f63e9ab` (2026-10-03, a DockerBackend implementation session) changed only that document; the probe is not in the repository |
| The specification | Its current-evidence paragraph for `NamespaceBackend` says it "advertises `NETWORK_ALLOWLIST` on `main`" (false for `main`'s source); B04's Acceptance row, about the sibling case, says "`NamespaceBackend` allocates a distinct /30 per sandbox, which may already prevent it" (true only of the stack's file); only B04's Baseline cell names `main`'s file |
| `1b61b69` | An ancestor of `b01-base`, 249 commits earlier; it contains no file of the B01 suite (`b01-base` has `tests/core/sandbox/test_network_isolation_contract.py`), so B04 cannot run there. `admission.py` (`cf704293`) and `_net_proxy.py` (`c603deaa`) are also identical at `1b61b69`, `b01-base` and the `sandbox-fabric` tip |
| `main`'s history (read 2026-12-10 and 2026-12-11; 819 then 824 commits) | `NETWORK_ALLOWLIST` was never added to `namespace_backend.py` on `main` (`git log -S` returns nothing; two commits, both 2026-09-12, ever touched the file); `_net_proxy.py` was never added (`--diff-filter=A` returns nothing). `1b61b69` (2026-09-13, "Sandbox-fabric: close DEBT-023 (allowed_hosts via veth+netns+proxy)") is an ancestor of `b01-base`, of the `sandbox-fabric` tip and of PR #86's head, and **not** of `main` |
| DEBT-023 on `main` (`KNOWN_ISSUES.md` line 104; found 2026-12-10, re-checked 2026-12-11) | Recorded as "Resolved (Sept 13, 2026)" through `NamespaceBackend._setup_allowlisted_network()` and `_net_proxy.py`, citing "commit `1b61b69` on `sandbox-fabric`". Neither exists in `main`'s source: no file under `core/` or `tests/` contains `_setup_allowlisted_network`, `AllowlistProxy` or `NETWORK_ALLOWLIST`, and `main`'s `admission.py` still rejects `allowed_hosts`, which is DEBT-023's original symptom. The record is open about the branch of the commit; its status "Resolved" is true of `sandbox-fabric` and not of `main` |

Reading (PROPOSED, mine): the F6 observation attributed to `main` came from a tree with the stack's networking (probably `sandbox-fabric`); this is an inference, since the probe's source tree is not recorded. B04 cannot exercise F6 against `main`'s backend at all, because admission rejects `allowed_hosts`. My lean is therefore that B04 audits the stack's `NamespaceBackend`: a branch cut from `b01-base` (`e2266603cf21`), with the three blob ids above recorded in the evidence, and the specification's "`main`'s" cell read as stale. That needs your ruling, recorded like OD-12 (drafted at your acceptance of 2026-12-10 as OD-14 and OD-15, both PROPOSED: §12.19). The DEBT-040 row's "on `main`" statement would then be corrected through its own PR (OD-7), not inside B04, whose files are the suite and the reconciliation document; B04's findings section can record the provenance problem. **Integration effect (INFERRED):** merging the stack into `main` brings `NamespaceBackend` with `NETWORK_ALLOWLIST` advertised and the observed F6 exposure to `main`, where today `main`'s backend does not advertise it; this bears on step 7 of your definition and on DG-2. Until integration, two statements on `main` (DEBT-023 "Resolved" and DEBT-040's "on `main`") describe code that `main` does not contain. Step 7 ("no document claiming a capability the code lacks") is judged on the final candidate, where they are true, but anyone auditing `main` today is misled; whether to qualify them in their own PR (OD-7) or leave them until integration is yours. A second inference for DG-2: withdrawing `NETWORK_ALLOWLIST` after integration would restore `main`'s present behavior (admission rejects `allowed_hosts`), not change it.

---

## 11. Checklist for the final integration PR (step 8)

1. Cut a fresh branch from the then-current `main` tip; merge the completed stack tip (merge commit, both reviews recommend S1; your decision); resolve `ci.yml` and the config test again against whatever `main` looks like by then (rev 7: `main`'s `tests` job is now a 3.11/3.12 matrix plus an aggregate, so this is a design step, §10.5). Merge Track A and Track B in a stated order, because they edit the same suite file and reconciliation document (§10). Run the reconciliation stage of §10.3 against that `main` tip. **Rev 15 (plan around PR #130, §12.17):** at that time, re-read the open PRs that change `ci.yml` (#130, #107, and #129 for `release.yml`). If #130 has landed, `ci.yml` and both job-set pins (`tests/test_ci_test_gate.py` and PR #86's `tests/test_ci_workflow_config.py`) take its `windows-frozen-smoke` job; if it is still open, record that in the PR. **Rev 16 (2026-12-10):** `main` now carries `workflow-claim-windows` (PR #114), so the job-set pin in `tests/test_ci_test_gate.py` is five jobs; the hand-resolved `ci.yml` and both pins must carry it (plus `windows-frozen-smoke` if #130 landed), #133 (the token-ACL script) and #132 (two added dependency lines in `requirements.txt` and `pyproject.toml`) are to be re-read for step 5, and #134 (merged on 2026-12-10) edited the test that the new job runs.
2. Re-run the drift check, the config tests and the full local matrix **from a clean checkout** (the suite rewrites `config/*.toml` and `data/context.sqlite`; never stage them); compare the failure set against the then-current `main` and the stack tip (method of §4.2). Compare the pytest warning summary too: the candidate run carried 14 extra warnings that a failure-set comparison cannot show (§12.3).
3. Optional diagnostic (done once in rev 5 for the current candidate; repeat on the final tip): push to an `integration/**` branch (no PR) for a hosted run on the exact candidate tip. A push-event run is not a `pull_request`-event run; the PR-event run on the final PR is the decisive one.
4. Required checks on `main` are `tests` and `drift-and-ownership`; the rule is strict, `enforce_admins` is on, no force-push. **`typecheck-b03` is not required**, and B03's acceptance includes a clean mypy run. So the final procedure must require it explicitly: either as an added required check (an admin change I will not make without authorization) or as a mandatory line in the owner's acceptance checklist.
5. **Ownership:** record whether the ownership check was mechanically verified for the final branch or skipped. A green `drift-and-ownership` with the ownership step skipping is not ownership verification. Rev 7: a design draft exists (§12.9); until a checker lands and its enforcement is independent of the packet it judges (§12.12), write "ownership NOT VERIFIED" in each packet's evidence. DQ-1 is answered (yes, 2026-12-03) for the 18 CI files outside §15 and the 20-file CI group; recording it in the specification and DQ-2 to DQ-6 remain open.
6. Documentation at integration: CURRENT_STATE.md, IMPLEMENTATION_ROADMAP.md and the reconciliation document updated so no document claims a capability the code lacks; `KNOWN_ISSUES.md` rows only through their own PR (OD-7). **Rev 16:** that includes the DEBT-040 statement that `NamespaceBackend` on `main` shows the F6 behavior, which `main`'s source contradicts (§10.6); it is corrected through its own PR, not inside B04.
7. Evidence attached: hosted run links, gate and manifest outputs, the raw A9 observation record from the final candidate, the OD-6 records from B13 and B21, the failure-set comparison. Present it per scope (B03 product, CI remediation, each later packet; §10.4).
8. Only then open the PR; merge only on your explicit instruction.

---

## 12. Decisions and authorizations needed (rev 7)

The independent reviews are inputs, not authorizations. Your round-2 and round-3 answers authorize exactly what they say (§12.7, §12.11) and nothing else. The only repository write since rev 7 is the push of the B05 branch. There is no merge, no PR, no probe PR, no other packet branch, no `ci.yml` change, no branch-protection or project-document change, and no deletion of any remote branch. Nothing in §12.8 to §12.12 has been done beyond what they name.

### 12.1 Where the first two reviews and I stand (rev 3, retained; the third review is in §12.5; your answers to rev 4's questions are in §12.2, §12.3 and §12.5)

| Item | Review 1 | Review 2 | My assessment (verified) | Needed from you |
|---|---|---|---|---|
| Diagnostic push of `61a21d4` | Conditional yes | Authorize, separately from the stack strategy | Agree; independent of everything else (§12.3) | Explicit yes or no |
| Trigger solution | Fix first; options A or B | Native GitHub stacks | Native stacks are real and documented, but the non-default-trunk trigger, PR #86 linking, draft behavior and force-push behavior are not documented (§10.1). Probe first; option A is the fallback | Authorize the probe, or choose A directly |
| Stack shape | One chain on PR #86 | Two stacks plus research | **Review 2 is right**: the spec makes B04 depend on B01 only and says DG-2 does not gate Docker work. Caveat: the tracks share two files (§10) | Confirm three tracks |
| Intermediate stack merges | n/a | Prohibited while #86 is DO NOT MERGE | Agree; documented merge cascade makes it a hard rule | Confirm |
| `b01-base` protection | n/a | Resolve explicitly | Agree: a stack inherits its trunk's rules, and this trunk has none. An admin change; I will not make it unasked | Protect it, or accept a manual per-packet gate |
| B-chain ownership | gap not raised by this review | New manifest and checker | Design agreed (§10.1); needs its own packet and exact per-packet file lists | Choose: build it, or accept review-only enforcement of OD-7 |
| A9 | In scope, closed only on final-candidate evidence | **Not a closure objective**: spec §1 lists A9, C3, D9 as non-goals; but the existing CI gate must pass | **Review 2 is right on the spec**, and I should have checked §1 before agreeing with review 1. Two questions: (i) the A9 verifier is already a CI gate and the final candidate must pass it (not in doubt); (ii) is recording an A9 disposition in `KNOWN_ISSUES.md` (own PR, OD-7) part of what you call complete? Your 2026-11-26 wording was "close the relevant DEBT-021 gaps", which the spec's scope does not settle | Answer (ii). Default if you say nothing: A9 stays a CI gate only and no row changes |
| C3, D9 | Out | Out | Agree; D9 would reverse the 2 October ruling | Confirm |
| B04 host | Preflight first | Namespace environment, actual TC-17 preflight; not Docker | Agree, and my rev-2 "partial candidate" was too generous (§10.2): neither host satisfies the gate as written | Decide where B04 will run; installing iproute2 here is untested |
| B30 outcome | n/a | Depends on DG-2's three outcomes | Agree; rev 2 was wrong to say it closes DEBT-040 (§10) | none |
| B05 | Authorize | Authorize | Needs no host; not started | Authorize or decline, with a time box |
| DG-1, DG-2 | After B05, after B04 | After B05, after B04 | Agree | Yours |
| Integration form | S1 merge commit | n/a | No objection | Confirm |
| S5 (seccomp/`AF_ALG`, `allowed_hosts`) | Separate assessment | Separate assessment | Agree. Added: a NamespaceBackend half cannot be evidenced on the hosted runner (§10.2) | When to run it |
| `get_model()` offline; tracked-file mutation by tests | Separate track | Separate track; plus clean-checkout rule | Agree; I already ran the merged tip from a clean checkout (§4, row 4a) | When to record them |
| `typecheck-b03` not required on `main` | not raised | Make it an explicit acceptance item | Agree (§11, item 4) | Required check, or checklist |
| CI cost of repeated runs | n/a | Keep the full workflow on every PR first | Agree; the repo is public and a run takes about 6 minutes, so cost is wall-clock only | none |
| Pins | Keep exact | n/a | Agree | none |

### 12.2 Execution order

1. Diagnostic push: **DONE** and green (§12.3).
2. The trigger scheme: **option E chosen** (§10.1). Ownership enforcement: **you chose mechanical** (§12.7); the design is drafted (§12.9) and building it needs your go. Still to decide: `b01-base` protection.
3. Track C: B05. **Authorized with a four-hour ceiling (round 2); the working-time reading confirmed and the branch authorized (round 3).** The study is pushed to `integration/sandbox-network-isolation/b05-h2-comparative-study` (§12.11); no PR. B05 does not wait for B04 (dependency table: B05 on B00; ruled order: B05 before B04). Then DG-1, which on your reading of the dependency table needs only B01 and B05 (§12.7); the decision is yours.
4. Track B: settle where B04 runs (the full host list in §10.2, not only iproute2 and the memory controller), then B04 with the complete preflight in TC-17's own gate; then DG-2. B04 branches from `b01-base`, not from B03. You ruled that DG-1 needs only B01 and B05 (§12.7), so this step does not block Track A's decision point; B04 still needs its host.
5. Track A: only after DG-1 selects T-FW and a host passes the Docker/iptables preflight: B10 to B13, then B21, B22; B14 optional.
6. B30 according to DG-2.
7. Final integration from fresh `main` (§11), combining the tracks in a stated order.

### 12.3 The diagnostic push: specification, execution and result (specified in rev 2, executed in rev 5)

- **Commit:** `61a21d4f243a65cb63a1da728c0dd0dd904fd8cc`, prepared locally on the branch `integration/stack-on-main-diagnostic-20261128` in the scratch clone. **Pushed in rev 5 after your authorization.**
- **Identity with the tested tree (checked):** tree `0336524fcb2459b4079990560a7d104a127dadd7`, identical to the tree of `7aeaf10`; parents `cc446f87e72d5f8277da3c293a88ee79a7e872bd` (`main`) and `cdc16193a854b2732238ee87970bf68be51f2d72` (PR #86 head). Only the commit message differs: the original said "never pushed", which would be false once pushed.
- **Conditions I will observe:** push to the new `integration/**` branch only; no PR; no force-push; no change to any file or to the commit; after the push verify with `git ls-remote` and the REST API that the remote SHA, tree and parents match; record the run ids and conclusions of every job, the A9 classification, the manifest verdict and the pytest summary.
- **How to read the result:** diagnostic evidence for the merged tree, run as a **push** event. It is not the `pull_request`-event run the final PR needs, it closes no packet or DEBT-021 gap, and it is not integration acceptance. Neither this authorization nor any of the others above implies permission to merge PR #86, create packet PRs, change branch protection or integrate into `main`.
- **Expected outcome:** the `tests` job should behave like the PR-head run (0 failures, A9 verified, manifest GREEN), plus the `token-acl-windows` job; if anything else happens, that is the finding.

**Pre-push facts verified read-only in rev 4:**
- The candidate is a merge commit with parents `cc446f87e72d` and `cdc16193a854`, both already on the remote, so the push adds one commit and its tree objects. Its tree equals `7aeaf10`'s; the four tracked files that test runs rewrite (`config/models.toml`, `config/settings.toml`, `config/sources.toml`, `data/context.sqlite`) are byte-identical in the candidate, `main` and the PR head (the scratch working tree is dirty with those rewrites, which a push of the commit does not carry).
- Differences: 42 files against `main`, 81 against the PR head.
- Workflows on the candidate tip: `ci.yml` and `release.yml`. A push to `integration/**` triggers `ci.yml` only (jobs `drift-and-ownership`, `tests`, `typecheck-b03`, `token-acl-windows`; `permissions: contents: read`; no secrets). `release.yml` is `workflow_dispatch` only, so a push does not start it.
- The remote has no branch of that name, and no probe or other `sandbox-network-isolation/` branch beyond `b01-base`, `b01-contract-suite`, `b02-net-namespace-gate` and `b03-capacity-ipv6-guards`; `main` is still `cc446f87e72d` (re-checked in rev 4). Five other `integration/*` branches exist (`b03-ci-evidence-20261106`, `b03-ci-hardening-20261123`, `b03-ci-observe-20261125`, `b03-ci-remediation-20261106`, `capability-foundation-mission1`); none collides with the candidate name.

**Execution and result (rev 5).** Authorized by your answer "Yes, push it", which also waives the 2026-11-26 condition that the local matrix be green (every local red has a proven host cause, §5). Executed as specified: one plain push of the explicit SHA to the new ref; verified afterwards through the REST API (ref, tree, parents; no PR; `main` and PR #86 unchanged).

| Run | Event, commit | `tests` job | Skipped | xfailed | Failed | Total | A9 | JUnit manifest |
|---|---|---|---|---|---|---|---|---|
| `main` #523 (id 45687838085) | push, `main` `cc446f8` | 2521 passed | 14 | 1 | 0 | 2536 | not in `main`'s workflow | not in `main`'s workflow |
| PR head #528 (id 45736208613) | `pull_request`, `cdc1619` | 2780 passed | 18 | 9 | 0 | 2807 | `MITIGATION_VERIFIED` | GREEN |
| **Candidate #535 (id 46327936598)** | push, `61a21d4` | **3349 passed** | 18 | 9 | **0** | 3376 | `MITIGATION_VERIFIED` | GREEN |

- Jobs on #535: `drift-and-ownership` (id 141550930609), `typecheck-b03` (141550930366), `token-acl-windows` (141550930588), `tests` (141550930771); all `success`. The `tests` job's 15 gating and evidence steps all succeeded, including Docker Engine provisioning, the Docker preflight, the pytest-exit-code gate and the A9 and manifest verdict step. Six artifacts were uploaded (`docker-engine`, `docker-preflight`, `pytest-output`, `test-execution-evidence`, `drift-report`, `mypy-b03`).
- Consistency: the 18 skipped are the same environmental skips as on the PR head (14 NamespaceBackend and 4 `allowed_hosts`); the 9 xfailed are the 8 B01 strict expected failures plus the one `main` already had; the manifest check, which enrols the Docker runtime identities and those eight, is GREEN.
- `drift-and-ownership` skipped its ownership half on this branch (not a declared packet branch); a green job here is a drift verdict only.
- **Warnings: 17 on the candidate, 3 on `main` #523 and on #528.** The 14 extra are `record_property is incompatible with junit_family 'xunit2'`, one per parametrized case of `test_original_fourteen_queries_find_their_entry` in `tests/test_debt042_fts5_literal_queries.py` (`main`-only test; calls `record_property("sqlite_version", ...)`), meeting the stack's `-o junit_family=xunit2` (`ci.yml`, pinned by `tests/test_ci_workflow_config.py`). Effect: the SQLite version property is not written into the JUnit XML. Nothing in `scripts/` or `tests/ci/` reads it (the manifest checker ignores `properties`), so no gate changes. **Options (PROPOSED, nothing done):** (a) accept and record it as a known, harmless warning for the integration; (b) at integration, in a separate small commit, drop the `record_property` call from that `main` test (metadata only; I have not asked who wants the value); (c) change the JUnit family: rejected, it is the manifest checker's pinned contract. **Rev 7: you chose (a), "Accept and record", with no test or CI change (§12.7).** Option (b) is not planned. I have changed nothing.
- **How to read it:** diagnostic evidence for the merged tree as a **push** event, including the Docker and A9 rows that no local run could cover. It is not the `pull_request`-event run the final PR needs, it closes no packet or DEBT-021 gap, and it is not integration acceptance. The remote branch `integration/stack-on-main-diagnostic-20261128` still exists; deleting it needs your authorization.

### 12.4 Still open, unchanged

H-D13e recorded-settings check (owner), deletion of the throwaway remote branch `integration/b03-ci-observe-20261125` (`44b735d`), the stale "78" figure in spec v12 §12.7 (not edited). Each needs its own authorization. The new remote branch `integration/stack-on-main-diagnostic-20261128` joins this list: it stays until you say otherwise. Rev 7: `main` has moved, so it is now 1 behind; it remains a record of the stage as it stood at `cc446f8`, not a candidate. Rev 8: the B05 branch `integration/sandbox-network-isolation/b05-h2-comparative-study` (`4eb5ffc`) joins the remote branch list; deleting it needs your authorization too.

### 12.5 Third review: disposition of each recommendation (rev 4)

| Item | Third review | My position, after verification | Needed from you |
|---|---|---|---|
| Diagnostic push of `61a21d4` | GO, with identity, no-PR and no-change conditions | Agree on the conditions and on the value. A review is not an authorization, and your earlier "yes" required a green local matrix, which this host cannot give (every red has a proven host cause, §5). Pre-push facts are in §12.3 | **Answered "Yes, push it"; done, result in §12.3** |
| Native-stack probe | DEFER | Agree for now. Not a fix for the packets: the trigger scheme must be settled before the first packet branch (§10.1, options N, A, D, E) | **Answered: E** (§10.1) |
| Accumulation strategy | A manually gated integration branch | Needs a concrete mechanism. Exact-name branch plus a filter entry (A) changes `ci.yml` and its test; branch naming under `integration/**` (E) changes nothing | **Answered: E** (§10.1) |
| A9 | No additional disposition; keep the CI gate | Same as my default and consistent with spec §1 (A9 is a non-goal) | Confirm, or say otherwise |
| Ownership manifest and checker | DEFER | Acceptable provisionally. Until it exists, OD-7 is review-only and the final checklist records ownership as verified or skipped (§11, item 5). If your step 7, "no unresolved ownership", means packet-file ownership, this cannot be deferred | Say which reading you intend |
| B05 | Bounded research, four-hour ceiling, before DG-1 | B05 is a document-only study with no host need, so it is cheap. The go and the time box are yours | **Answered: not yet** |
| B04 environment | Select only after a candidate passes the full preflight | Agree (§10.2) | None |
| `typecheck-b03` | Explicit acceptance item; no protection change | Agree (§11, item 4) | Confirm |
| Housekeeping | Defer | Agree | None |
| B30 | Keep the conditional DEBT-040 rule | Agree (§10) | None |
| Add a reconciliation stage | Required | Added (§10.3). Its file list was a misreading, its conclusion stands | None |
| Separate the 14 B03 and 12 CI commits | Required | Added (§10.4); verified and file-disjoint. Evidence per scope: yes. Splitting the PR: your call | Decide on option D |
| Record run #528 | Required | Already in rev 3; now precise (§10.1). Its inference about the CI trigger does not hold | None |
| Enforcement path as principal objective; milestone renamed "current-main integration candidate validated" | Adopt | Adopted as Track A's objective, conditional on DG-1(a) (§10, §12.6). I use the milestone name for the interim checkpoint only: your earlier answer, "Finish B04 to B13, then integrate once", stands, and the checkpoint replaces none of the eight steps | Confirm |

**Where the third review is wrong or incomplete:** (1) its list of files "identified" by the comparison is stack-side, not `main`-side; (2) "stop treating the missing-CI problem as unresolved" is contradicted by PRs #78 and #84, which had no CI, and by `b01-base`'s own `ci.yml`; (3) it treats three tracks as sharing predecessors, but B01 and B02 are already in the shared trunk and the real cross-track link is DG-1(a); (4) it does not say what a packet branch is cut from, which decides whether the packet gets CI at all.

### 12.6 Fourth review: disposition of each point (rev 6)

| Item | Fourth review | My position, after verification | Needed from you |
|---|---|---|---|
| #86's self-enabled PR workflow | Explanation valid | Agree; it is rev 4's R17 and run #528 demonstrates it. It gives #78 and #84 no retroactive CI | None |
| Option E and PR display | Sensible to test on the first packet; push checks are eligible per GitHub docs | Agree to test. The docs page I fetched does not state it, so it stays UNKNOWN until shown | None |
| 13 `main`-only core files, single overlap | Document them | Done (§10.3), with the stronger static results | None |
| Ownership on the diagnostic branch | Skips; do not reuse the H2 manifest blindly; separate sandbox packet contract if mandatory; unrecognized `integration/**` branches should not silently pass; resolve before declaring a real packet complete | Agree on the facts and the direction. The contract fields the review lists (packet, branch, owner, allowed, conditional and prohibited files, dependencies) can be derived from the spec's per-packet "Files" rows. Writing it, or making the skip visible in `ci.yml`, is tooling or CI scope that needs your authorization. Interim, no code: each packet's evidence record states "ownership NOT VERIFIED (skipped)" | Whether step 7's "unresolved ownership" means packet-file ownership |
| B03 is inert | Keep "inert" explicit | Agree; already §10 | None |
| B10 to B13, B21, B22 conditional on DG-1 | Required | Adopted (§10, §1 item 9). Your sequence answer presumes DG-1(a) | Confirm |
| 14 warnings | Accept, record the metadata loss, no unrelated test edits, optional environment artifact | Same as my option (a). The environment artifact is worth doing only if the SQLite version is needed as reproducibility evidence | Accept (a), or choose (b) |
| A9 | A green verdict needs no separate owner disposition | Agree with my default. Per-run record only; the stale `KNOWN_ISSUES.md` row is a separate OD-7 question | None, unless you want that row updated |
| B04 environment | Dedicated VM or self-hosted runner; full list; preflight weakness; skip is not a result | Verified (§10.2). The stronger gate goes into TC-17's gate, not into the existing test files; the host is yours to provide | Where B04 runs |
| B05 independent of B04 | Authorize after B00 baseline and time box | Agree it does not wait for B04. B00's baseline holds (`b01-base` carries B01 and B02) | Go and time box |
| Retain the diagnostic branch and PR #86 | Yes | Agree; nothing deleted, merged or promoted | None |
| "Next work is not another broad integration exercise" | Ownership semantics, B04 preflight, B05 | Agree | None |

**Where the fourth review is incomplete:** (1) it does not mention the spec's ruled order, which puts B04 before DG-1 although the dependency table does not (§10); (2) "after the workflow change reaches the target branch" cannot apply while PR #86 is DO NOT MERGE; (3) the preflight fix belongs in TC-17's gate, not in the existing files; (4) it does not note that nothing outside `core/sandbox/` uses the sandbox package, which is the strongest answer to its shared-infrastructure concern, nor the open PRs on the watch list. **Where it corrected me:** B10 to B13 as an unconditional "principal objective", and my rev 3 reliance on the repository's own preflight without checking it against what the backend needs.

---

### 12.7 Your round-2 answers (rev 7) and what I did with each

| Question (rev 6) | Your answer | What I did, and did not do |
|---|---|---|
| B05: go and time box | "Yes, four-hour ceiling (Recommended)"; the option text says to draft locally, to stop at the ceiling and report each of the four criteria as VERIFIED, UNVERIFIED or OPEN (IPv6 stays UNVERIFIED without an IPv6-capable host), and that no branch or push happens without asking | Drafted locally and delivered (§12.8). No branch, no push |
| Does DG-1 wait for B04? | "DG-1 needs only B01 and B05" (the dependency-table reading) | Recorded. The spec's ruled order ("B00; then B01, B02, B03 and B05; then B04; then DG-1") reads differently; I follow your ruling and note that it is yours to make |
| Ownership of the sandbox packets | "Yes, make it mechanical": design a contract and a check from the spec's per-packet "Files" rows; ask before building or changing `ci.yml` | Design drafted (§12.9). Nothing built; `ci.yml` untouched |
| The 14 `record_property` / `xunit2` warnings | "Accept and record (Recommended)": no test or CI change | Recorded (§12.3). Nothing changed |

Standing limits that these answers do not change: no merge of PR #86, no PR creation, no probe PRs, no packet branch other than B05's (round 3, §12.11), no branch-protection change, no project-document or PR-status change, no deletion of `integration/stack-on-main-diagnostic-20261128` or `integration/b03-ci-observe-20261125`, and no start of B04 or Track A. "Continue" is not a merge authorization.

### 12.8 B05 outcome (rev 7; branched and pushed in rev 8, §12.11)

**Deliverable:** `B05_H2_comparative_study_20261130.md`, one study document with a comparison table, 1,233 lines (107.7 KB), delivered to you as a file. As of rev 8 it is also on the branch in §12.11; the repository copy differs from the delivered file in four changed lines and one added paragraph. It chooses no design and implements nothing, as the spec's B05 row requires.

**Environment (every experiment states it):** Firecracker microVM, kernel 6.18.44-fc, Ubuntu 24.04.5, Docker Engine 29.10.0, containerd v2.4.2, runc 1.5.3, cgroup v1, overlay2, iptables nf_tables v1.8.10, `ipv6.disable=1`. The proxy under test is `_net_proxy.py` from the candidate (blob `c603deaa8ac6`), unmodified.

| Mark | Sub-question | Answer in one line |
|---|---|---|
| P1 VERIFIED | Host privilege beyond the Docker socket for the H2 topology? | None needed: a caller with only the `docker` group, an empty capability bounding set and `no_new_privs` built the address-less network, the sidecar and the sandbox, and could not change iptables |
| P2 VERIFIED (negative) | Does the address-less bridge alone close F6 against a `NET_RAW` sandbox? | No, on this host: UDP datagrams reached a host service bound to `0.0.0.0` (3 of 3) at `rp_filter` 0; 0 of 3 at `rp_filter` 1 or 2; with `NET_RAW` dropped the raw socket cannot be created; TCP cannot complete |
| P3 OPEN | Can that be closed without a host privilege? | Dropping `NET_RAW` per container is Docker-API-only and removed the path; `rp_filter` is a host-wide root sysctl. Sufficiency and portability not established |
| L1, L2 VERIFIED (Docker CLI level) | Create/destroy order; orphans | Out-of-order removal fails loudly; losing the sidecar leaves the sandbox with no path; orphans occur at every failure point tried and a label sweep finds and removes all |
| L3 OPEN | Interaction with D10/D11 classification inside `DockerBackend` | Not testable without backend code (out of scope); a sidecar death is a new cause that classification would have to attribute (REASONED) |
| L4 VERIFIED (indicative) | Cost per cycle | One extra container and attachment; about 2.2x wall time per create+destroy cycle (5 cycles, one host) |
| I1 VERIFIED | IPv4 exposure for an ordinary sandbox | Removed: no address and no connected route on the host bridge; host listener unreachable |
| I2 UNVERIFIED | IPv6 exposure | This kernel has IPv6 disabled and Docker refused `--ipv6` networks; the documentation read says nothing about the bridge's IPv6 state in `isolated` mode |
| C1 VERIFIED | Sandbox reaches the sidecar and nothing else? | ICC off blocks the sidecar too; with ICC on, on a pair-only internal network, the sandbox reached the sidecar and, with ordinary sockets, nothing else |
| C2 VERIFIED | `AllowlistProxy` unchanged in a sidecar? | Yes; it must bind the sidecar's address on the sandbox-side network |
| C3 VERIFIED (present) | Is the sidecar's own egress a second F6? | Yes, without a host rule: it reaches host services bound to `0.0.0.0` through its network's gateway |

**What this gives DG-1 (it does not decide it).** H2 removes the host provisioning for the topology (P1). It does not by itself close F6 against a `NET_RAW` sandbox (P2), and it adds a second F6 on the sidecar's egress (C3). IPv6 and the D10/D11 interaction are not settled (I2, L3). The spec's DG-1 criteria are privilege and provisioning burden, lifecycle risk, IPv4/IPv6 behavior, complexity and evidence strength; the study marks each. Per B05's own rule, if DG-1 selects H2 or a hybrid, a supplement replaces the spec's sections 4, 7 and 10 first and B03's capacity guards must be reconciled.

**Time accounting, disclosed.** The ceiling was "four hours". My working time was about 35 minutes (three blocks: 2026-11-30 11:14Z to about 11:23Z, 21:07Z to about 21:30Z, and 2026-12-01 09:23Z to the build). Wall-clock from the first start to delivery is about 22 hours because of two usage-limit pauses and an overnight pause. **I read the ceiling as working time; on a wall-clock reading it was exceeded. You confirmed the working-time reading on 2026-12-03.**

**Corrections made while writing it (all in the study's §8):** a probe's AF_PACKET socket lacked a protocol and saw no frames even on the control (that result is marked INVALID and was redone); one lifecycle script hung on a bare `wait` and L4 was re-run alone; a timing ratio was first written as 2.3x and recomputed to 2.2x from the recorded values. Every quantitative claim in the study was cross-checked against the recorded outputs by script.

**Rev 8: both questions were answered yes (§12.11).** The study is on the branch; the repository path (`docs/architecture/sandbox-b05-h2-comparative-study.md`) was my choice because the spec gives none. Say if you want it renamed before any PR.

### 12.9 Ownership design status (rev 7; design only)

Full design: `B_chain_packet_ownership_contract_design_20261202.md` (delivered as a file). Summary of what it found:

- **The spec's "Files" rows cannot be checked mechanically as written.** For the 14 packets, some rows give exact paths, many are descriptive ("the new module", "one study document", "tests"), two are hunk-level (`_CAPS` only in B02 and B21), and one says "none". A check needs you to pin the descriptive items.
- **Today nothing checks the B-chain.** The CI step skips any branch not in the H2 manifest, so `integration/**` and `sandbox-network-isolation/**` branches pass unchecked, and under option E every new packet branch would be skipped. PR #86's own config test (`TestPacketOwnershipStep`) pins that skip, so tightening it is a deliberate, visible test change. The checker's verdict logic has no test of its own that I could find.
- **A first measurement.** Applying §15 (OD-7) and B03's "Files" row to PR #86's 23 files: **2** are in B03's row (`_sandbox_network.py`, `test_sandbox_network_guards.py`); **3** are inside §15 but not in B03's row (the reconciliation document and the two existing test files the CI group edits); **18** are outside §15 entirely (`ci.yml`, four `scripts/ci_*` scripts, `tests/ci/`, six CI fixtures, five `tests/test_ci_*.py`); none is on the prohibited list. This matches §10.4's split (a 3-file B03 group and a 20-file CI group). B03's own evidence already says its files respect OD-7. **I found no recorded ruling that widens §15 to the CI files**; OD-7 says anything outside needs a fresh ruling.
- **A check inside its own PR can be edited by that PR.** The existing step reads its manifest from the checked-out tree. The design reads the manifest and runs the checker from a trusted ref. No repository change alone makes this tamper-proof, because a PR-event run uses the PR's own `ci.yml` (run #528 shows that here); the defences are review and branch protection, which is an admin action I have not taken.

| ID | Decision | My recommendation |
|---|---|---|
| DQ-1 | Do your 2026-11-24 ("finish A9, manifest blocking and the remaining issues") and 2026-11-26 ("resolve CI properly with a hand-resolved `ci.yml` and updated config test") instructions count as the fresh OD-7 ruling for the 20-file CI group? | If that was your intent, record them as a ruling that names the exact paths (a documentation edit needing your authorization). If not, the group needs its own ruling or packet, which is option D. **Answered yes in round 3 (§12.11)** |
| DQ-2 | Is "inside §15 but not in the packet's row" a failure or a report? | Fail, as the H2 checker already treats unlisted files; the manifest carries the exceptions you ratify **Rev 14: ACCEPTED (2026-12-07).** |
| DQ-3 | Who pins the descriptive items? | You review a list I propose; I do not decide names **Rev 14: ACCEPTED (2026-12-07); the list is written (`dq3_descriptive_items_proposal_20261207.md`, §12.16) and awaits your review.** |
| DQ-4 | Which ref is trusted for the manifest, and in what order do they land? | **Unresolved (rev 9):** the contract needs a trusted position, but the config test that pins the step exists only in PR #86's CI group, which is DO NOT MERGE. Sequences O1 to O3 are in §12.12; my lean is O1 **Rev 11: O1 selected (§12.14).** |
| DQ-5 | How do `integration/**` candidates and the merged lower layers count? | A declared candidate entry; lower layers recorded as a verified foundation range, not re-checked **Rev 14: ACCEPTED (2026-12-07).** |
| DQ-6 | Enforce "`_CAPS` only" by an AST rule or leave it MANUAL? | MANUAL, recorded as NOT VERIFIED, unless you want the extra code for two packets **Rev 14: ACCEPTED (2026-12-07): MANUAL, recorded NOT VERIFIED.** |

**Rev 8: DQ-1 is answered (yes, §12.11).** The 20-file CI group has an owner ruling behind it, and ownership alone no longer argues for option D. The manifest in the design would carry those 20 paths as declared content citing your 2026-11-24 and 2026-11-26 instructions. I have not written the ruling into the specification. The rest of the design is unchanged, except that run #545 now shows E1 on a real packet-branch name: the ownership step skipped on `integration/sandbox-network-isolation/b05-h2-comparative-study`.

**Rev 9: ownership by scope (from the independent review of rev 8, §12.12).** PR #86 is a composite change. By §10.4 its 26 commits and 23 files fall into two file-disjoint groups, each with its own authority. The B03 product group (14 commits, 3 files) rests on the specification's B03 row plus your ratification of the reconciliation-document edit, which the row does not literally name (DQ-3). The CI-remediation group (12 commits, 20 files) rests on DQ-1, your 2026-11-24 and 2026-11-26 instructions, answered yes. Neither authority carries over to the other group's files, and the CI group's ruling is not a ruling for any later packet. Design v1.2 (delivered as a file, design only) expresses this as scope groups: within one diff each changed path belongs to exactly one group. Only the combined tree has hosted evidence (run #528); that each group passes alone is not established (§10.4).

Limits: the measurement covers one diff. The check, the manifest and any `ci.yml` change do not exist and need your go.

### 12.10 Still open (consolidated, rev 7)

| # | Item | Needed from you | Safe to continue without it? |
|---|---|---|---|
| a | B05 branch: **done** (§12.11). Remaining: is `docs/architecture/sandbox-b05-h2-comparative-study.md` the path you want? | Only if you want it renamed (before any PR) | Yes |
| b | DG-1: **ANSWERED in rev 11 (§12.14): T-FW, DG-1(a)** | The decision. Its inputs now exist: the B3 study, the spec, B01, and the B05 draft (§12.8) | Yes for planning; Track A cannot start without it |
| c | **Rev 14: DQ-2, DQ-3, DQ-5 and DQ-6 ACCEPTED as defaults (§12.16); the DQ-3 list awaits your review; nothing is built.** Ownership DQ-2 to DQ-6 (§12.9); DQ-1 answered yes | Review the design; then build or not | Yes: record "ownership NOT VERIFIED" per packet meanwhile |
| d | **Rev 15: you will run `host_capability_probe.sh` yourself and paste the output; waiting for it (§12.17).** **Rev 14: you chose Codespaces; it is not reachable from this session, so this is still open (§12.16).** Where B04 runs, and with what environment (§10.2) | Where | Yes for other tracks |
| e | **CONFIRMED in rev 11 (§12.14).** CI evidence under main's 3.11/3.12 matrix: **"yes" to an either/or question; my reading is both interpreters, not separately confirmed** (§12.11) | Confirm both, or say one | Yes: the resolution happens at final integration from fresh `main` |
| f | A9 `KNOWN_ISSUES` row (default: CI gate only, no row change; OD-7, own PR) | Say if you want the row updated | Yes |
| g | **Rev 14 (§12.16): the observe-branch deletion was authorized and refused with HTTP 403, so the branch still exists; settings read: `b01-base` unprotected, 0 rulesets, Actions policy UNKNOWN.** `typecheck-b03`: required check or checklist item; `b01-base` protection; option D (split PR #86); H-D13e settings check; deletion of `integration/b03-ci-observe-20261125`; the stale "78" in spec v12 §12.7; fate of the diagnostic branch | Each needs its own authorization | Yes |
| h | **ANSWERED in rev 11: F1, interim diagnostic only (§12.14).** **(rev 8, narrowed in rev 9)** Packet branches under option E start red (§12.11, §12.12). F1 is an interim diagnostic for packets that cannot change Docker-backed behavior; F2 adds a PR #86 ancestry dependency; F3 is option D, settled against in round 1 | Accept F1 as an interim diagnostic only, or say otherwise; F2 and F3 each reopen a settled decision and need your explicit say | Yes for documentation-only packets; decide before B04 |
| i | **Rev 15: draft v2 (OD-12 whole chain, OD-13 for `handoff.md`), still not applied (§12.17).** **Rev 14: the edit is DRAFTED LOCALLY (OD-10 to OD-12 and the DG-1 record), not applied; it awaits your review (§12.16).** **Decision CONFIRMED in rev 11; the edit is not done and needs your go (§12.14).** **(rev 8)** Record the DQ-1 ruling in the specification as a new OD entry (its own PR, per OD-7)? | Yes or no | Yes |
| j | **ANSWERED in rev 11: O1 (§12.14).** **(rev 9)** Ownership bootstrap sequence (DQ-4, §12.12): O1 ownership lands only at the final integration and is report-only until then; O2 lands first on `b01-base` and amends PR #86's pin; O3 is option D | Pick; my lean is O1 | Yes: "ownership NOT VERIFIED" per packet meanwhile |
| k | **Rev 14: the workflow is DRAFTED LOCALLY (not pushed, not run); five preconditions in §12.16; the Actions event policy is UNKNOWN.** **Decision CONFIRMED in rev 11 (pursue); nothing changed, each change needs your go (§12.14).** **(rev 9)** Independent enforcement of the ownership check (a required status check, or a trusted-base workflow; each needs repository-settings changes, §12.12) | Whether to pursue it, and when | Yes: until then the check is described as report-only and your acceptance is the gate |
| l | **ANSWERED in rev 11: not adopted wholesale; your answers are in §12.14.** **(rev 10)** The second attachment's recommended decision set (§12.13) | Say which of its recommendations, if any, you adopt as your own decisions. Until you do, none is recorded or acted on | Yes |
| m | **ANSWERED in rev 13: T-A1 (§12.15).** **(rev 12)** Track A base (T-A, §12.15): which base the Track A packets (B10 to B13, B21, B22) are cut from, given that the specification's baselines say "B03 merged" and PR #86 is DO NOT MERGE | Pick T-A1, T-A2 or T-A3, or say otherwise. T-A1 reopens F2 | Yes for planning; it blocks cutting any Track A branch |
| n | **ANSWERED in rev 15: plan around it, change nothing (§12.17).** **(rev 14)** PR #130 (your draft) changes `ci.yml` and fails `main`'s job-set pin (§12.16, R86) | Whether the plan should be sequenced around it (land #130 before or after the integration), and whether you want the pin failure reported on #130 itself; I changed nothing there | Yes: it is a draft and nothing depends on it today |

Next work I can do without authorization, in this order of value: re-verify live state when you next write; extend the ownership measurement to B01's and B02's ranges (read-only); and, if you accept F1 as an interim diagnostic, prepare a read-only script that compares a packet run's failures with the baseline of run #545 by test name and by signature (the signature grouping of §12.12 is its starting point). I will not open a PR, start B04 or Track A, create any other branch, or change `ci.yml`.

### 12.11 Round-3 answers (rev 8) and what I did

Your message: "Yes, yes for b05, yes for dq-1 and ci evid".

| My question (rev 7) | Your answer, and my reading | What I did, and did not do |
|---|---|---|
| B05: is the working-time reading of the four-hour ceiling right? | "Yes": confirmed | Recorded in the study, this report and memory |
| B05: may the study go on a branch and be pushed? | "yes for b05": yes to the branch and push (no PR) at the name I proposed. The path was left to me; I used `docs/architecture/sandbox-b05-h2-comparative-study.md` | Done (below). No PR |
| DQ-1: do your 2026-11-24 and 2026-11-26 instructions count as the OD-7 ruling for the 20-file CI group? | "yes for dq-1": yes, they count | Recorded here and in memory only. The specification is not edited; that needed a separate authorization (decision i) |
| (e) CI evidence: both interpreters or one? | "ci evid" with "yes": an either/or question answered yes. **My reading: both** (the first alternative, M1's policy). Correct me if you meant one | Recorded as my reading, not as a confirmed decision; nothing built |

**B05 branch (facts).** `integration/sandbox-network-isolation/b05-h2-comparative-study`, commit `4eb5ffce364c36912edce180c87f218f25f5f91e`, parent `e2266603cf21` (`b01-base`), tree `dfe9db7e5ec0`, one added file, `docs/architecture/sandbox-b05-h2-comparative-study.md` (1,235 lines). The repository copy differs from the file I delivered on 2026-12-01 in four changed lines (status, authorization, time accounting, the §10 paragraph) and one added paragraph (an Appendix B note on scratch paths); nothing else. Scope, checked by hand: one added file under `docs/architecture/` (inside §15 and B05's "one study document" row); no product, test, CI or other document touched. Checks re-run on 2026-12-04 in the worktree at `4eb5ffc`: `scripts/check_drift.py` 15 of 15 PASS (0 violations); a scan of the file for GitHub-token, private-key, AWS-key and `password`/`token`/`secret` assignment patterns found nothing. The push used a per-command token that is not stored or printed. By REST on 2026-12-04: the ref points at `4eb5ffc`; the commit has the one parent `e226660` and diffs against `b01-base` as one file, +1,235 lines; `b01-base` and PR #86 are unchanged; the diagnostic branch is unchanged at `61a21d4`; no PR exists for the branch.

**Hosted run #545 (id 47021895397, push event, on `4eb5ffc`): FAILURE.** Rev 9 correction: 71 of the 76 failures name the missing image; the rest are a different matter (§12.12).

| Job | Result | Reading |
|---|---|---|
| `drift-and-ownership` | success | 15 of 15 drift checks PASS. The ownership step printed "not one of this manifest's declared packet branches ... skipping cleanly", so it verified nothing about ownership |
| `tests` | failure | `76 failed, 1989 passed, 27 skipped, 1 xfailed`: 75 in `tests/core/sandbox/test_docker_backend.py` and 1 in `tests/core/sandbox/test_seccomp.py` (`test_af_alg_is_unreachable_on_this_host_regardless_of_seccomp`). First Docker error: `DockerBackendError: could not resolve digest for 'alpine:3': error: no such object: alpine:3`. The gate printed `76 failure(s) not in the known-failure list`. Signature breakdown, and the different cause of the seccomp failure: §12.12 |

ESTABLISHED: the branch is `b01-base` plus one documentation file; the 76 failures are in two files the commit does not touch; `b01-base`'s `tests` job has six steps (checkout, Python, install, suite, upload, gate) and none provisions Docker or the test image, whereas the stack's CI group in PR #86 adds that provisioning; and by message text 71 failures name the missing `alpine:3` image (signature table, §12.12). INFERRED, not shown: that the 4 injector failures (`assert 0 >= 1`) follow from the same cause, and that the same failures would occur on `b01-base` without my file. DIFFERENT CAUSE: the one `test_seccomp.py` failure is not an image failure (§12.12). REST shows 0 workflow runs on the `b01-base` branch and 0 on the merged packet branches `b01-contract-suite` and `b02-net-namespace-gate`, so no hosted run of a `b01-base` tree existed before this one; I did not run a separate control.

**Consequence for option E.** Every packet branch cut from `b01-base` runs `b01-base`'s old workflow and starts red on these failures, so "each packet's CI evidence is the push-event run on its tip" (§10.1) cannot be a green run for such a packet. Options (PROPOSED, nothing done):

| Option | What it means | Cost |
|---|---|---|
| F1 | Accept the red baseline as an interim diagnostic and compare each packet run by test name **and** failure signature (§12.12), the method of §4.2 extended. Run #545 is the recorded baseline, qualified in §12.12 | Nothing to build. The result is "BASELINE-COMPATIBLE", not a green check and never acceptance; usable only for packets that cannot change Docker-backed behavior |
| F2 | Cut packets from a base that carries the CI group (for example the PR #86 head) | Puts B03 and the CI commits into every packet's ancestry, which the dependency table in §10 does not support (B04 depends on B01 only, B05 on B00 only) and which your 2026-11-26 note about not transplanting files argues against |
| F3 | Land the CI group on `b01-base` first. **This is option D of §10.1** | Settled against in round 1 (you chose E); reopening it is a new owner decision, not a free pick |

My lean (rev 9, narrowed after the independent review): F1 only for packets that cannot change Docker-backed behavior, such as documentation-only B05. It is not evidence for B10 to B13 or B21, which need a provisioned Docker environment (§10.2, OD-6). The CI execution result (red) and the comparative assessment (baseline-compatible or not) are reported separately and never merged into one status. This is decision (h) in §12.10. Still UNKNOWN: how a PR displays the push-event run.

**What your answers change.**
- **DQ-1 yes:** the 20-file CI group has an owner ruling behind it. Ownership is no longer a reason for option D (a split of PR #86 may still be chosen for other reasons, such as separate evidence). In the contract design the manifest carries the group as declared content naming the 20 paths and citing your two instructions. DQ-2 to DQ-6 stay open. I did not edit the specification or any project document; recording the ruling there as a new OD entry (its own PR under OD-7) is decision (i).
- **CI evidence on both interpreters (my reading of your "yes", not separately confirmed):** if both is what you meant, the final integration would run the stack's Docker provisioning, preflight, A9 and manifest steps on both legs of `tests_matrix` with per-version artifact names (M1, PROPOSED integration work: not done, not verified) and repoint the config test to `tests_matrix`. The Python 3.11 evidence gap stays open until a hosted run exists (§10.5). **Rev 11: you confirmed both (§12.14).**
- **`main` moved a second time** (§10.5, rev 8 update).

**Not done:** no PR for the B05 branch; no specification or project-document edit; no `ci.yml` change; no change to any other branch.

### 12.12 Independent review of rev 8: disposition (rev 9)

An independent review of rev 8 arrived without instruction. I treated it as input to verify, not as an authorization. Its verdict is "NEEDS CORRECTION — NOT READY FOR IMPLEMENTATION". Nothing is being implemented, and no repository change follows from it.

| # | Review point | Verdict | Evidence | What I did |
|---|---|---|---|---|
| 1 | PR #86 is a composite changeset; the manifest needs separate scope groups; no cross-scope implicit permission | **Correct.** Two qualifications below | §10.4: 14 + 12 commits, 3 + 20 files, file-disjoint, run #528 covers only the combined tree. Draft 1.1's manifest is `branch → packet → allowed_files` (§4.1) with no scope concept, and its illustrative JSON listed the reconciliation document under B03 as if ratified although B03's row does not name it | Design v1.2 adds scope groups and marks the reconciliation document `pending_ratification` (§12.9) |
| 2 | F1 is comparative, not acceptance evidence; reconcile R47 with §12.11; the seccomp failure needs its own diagnosis; a name-only comparator is insufficient | **Correct, and stronger than stated** | Signature table below. The seccomp failure is not an image failure, and it is not the A9 test | R47 and §12.11 corrected; F1 narrowed; baseline qualified; verdict vocabulary adopted |
| 3 | The ownership checker has a bootstrap circularity; separate the trusted control reference from the comparison parent; independent enforcement | **Correct in substance, with a refinement** | Below. Draft 1.1 already states the ordering constraint (§4.7) but does not resolve it, and its §4.4 and §4.5 use one ref (the base branch name) for both roles | v1.2 separates the two roles, pins both by commit SHA, lists sequences O1 to O3 and the enforcement limits |
| 4 | Option E stands; F3 reopens a settled choice; keep CI execution and comparative assessment separate | **Correct, and mostly already stated.** F3 *is* option D | §10.1 labels D "CI baseline first"; rev 8's F3 row already said "You chose E over this in round 1". Rev 8 never recommended F3 (its lean was F1) | F3 now says it is option D; decision (h) no longer offers F2 and F3 as free picks; the two results are reported separately |
| 5 | Five corrections (§9 req. 7, §11 item 5, §12.9, R47, §10.5) and the either/or reading | **All correct** | §9 row 7 and §11 item 5 still carried DQ-1 as open; §12.9 had no per-scope paragraph; §9 row 4 and §12.10 row e called both-interpreters "settled" or "answered" | All fixed in this revision (R54, R55). Requirement 7 stays OPEN |
| 6 | Closed versus open | **Agreed** | Table below | Adopted |
| 7 | Next milestone: contract v1.2 as a design candidate, no implementation | **Accepted as design only** | Within your round-2 "design now, ask before building" | v1.2 delivered as a file. It is not "implementation-ready" until DQ-2 to DQ-6 and the bootstrap choice are answered |

**Qualifications to point 1.** (a) The review's third scope, ownership infrastructure, is not in PR #86: the 23 files of §12.9 contain no ownership manifest or checker, only `ci.yml` and the config test that pins the existing step, both in the CI group. It is the scope of a future packet. (b) A path may be allowed in several packets (`test_docker_backend.py` appears in B02, B11 and B12), so the invariant is "within one diff each changed path maps to exactly one scope group", not "a path belongs to one packet for ever". The invariant the review states, that authorization for one scope gives no implicit permission for another, is adopted unchanged.

**Run #545, failure signatures (point 2).** Computed from the saved job log by `own/run545_failure_signatures.py`; output in `own/run545_failure_signatures.txt`. Grouping is by message text.

| Signature | Count | Cause status |
|---|---|---|
| `DockerBackendError: could not resolve digest for 'alpine:3'`, raised directly | 68 | ESTABLISHED by the message: the image is not present |
| the same error raised inside a subprocess (`test_d5_non_regular_files_...`) | 1 | ESTABLISHED by the traceback (`_resolve_image_digest`, `docker_backend.py` line 588) |
| TC-16 harness: `image 'alpine:3' is not present locally` | 1 | ESTABLISHED by the message |
| TC-16 harness: `create() failed for 4 of 4`, digest error inside | 1 | ESTABLISHED by the message |
| failure injector saw 0 hits (`assert 0 >= 1`), four D-10 tests | 4 | INFERRED: the injected Docker call was never reached, and sibling tests show `create()` failing earlier at the digest step; not tested |
| `AF_ALG` test: the socket was CREATED | 1 | DIFFERENT CAUSE: the test asserts the host refuses `AF_ALG`; on the hosted kernel it did not. The kernel version is not in the log (UNKNOWN). PR #86's CI group removes this test and adds tests of the production filter (§10.4) |

71 + 4 + 1 = 76. No A9 or `AF_VSOCK` test is among the 76; rev 8's "the A9 test" was wrong. The baseline is one sample: one run, runner image `ubuntu-26.04` version `20261129.15.1`, Python 3.12.16. It must be re-qualified whenever the runner image changes, and it cannot show that a changed behavior inside an already-failing test is harmless.

**Adopted verdict vocabulary for packet evidence (PROPOSED).** Each result is reported with the CI execution result alongside, never instead of it.

| Result | Establishes |
|---|---|
| BASELINE-COMPATIBLE | No new failure and no changed failure signature relative to a qualified baseline (name and signature both compared). Never acceptance |
| TEST-PASSED | The required test executed and passed in a provisioned environment |
| TEST-UNVERIFIED | The required test skipped, could not run, or ran only against the unprovisioned baseline |
| REGRESSION | A new failure, or a changed signature or cause |
| ACCEPTED | Your decision, taken after the functional and ownership obligations are met. It is not an output of any check |

B10 to B13 and B21 need TEST-PASSED in a provisioned Docker environment; §10.2 shows no host capable of them.

**Bootstrap circularity (point 3), verified.** `tests/test_ci_workflow_config.py` is absent on `b01-base` (its tree has only `scripts/check_packet_ownership.py` and `docs/architecture/h2_packet_ownership.json`); PR #86 adds the whole file (931 lines in the diff against `b01-base`). Its parametrised test `test_b03_branch_is_not_a_declared_packet_branch_and_the_step_skips_explicitly` pins B03's own head branch as undeclared, and the test's own assertion message says that if B03 gains a manifest entry it must become a recognition test. Whichever side lands first therefore changes a test on the other side.

| Sequence | What it means | Cost |
|---|---|---|
| O1 | Ownership infrastructure lands only as part of the final integration, as its own scope group, with the config test updated in the same commit. Until then the check, if run at all, is report-only and your acceptance is the gate | No earlier trust is claimed; packets before the integration carry "ownership NOT VERIFIED" |
| O2 | Ownership lands first on `b01-base`; PR #86's pin is then changed inside PR #86's CI group | Changes a group you ratified, so it needs its own authorization |
| O3 | The CI group lands first (option D) | Settled against in round 1 |

My lean is O1 because it keeps every earlier decision and claims nothing the repository cannot enforce. It is your decision (DQ-4, §12.10 row j).

**Enforcement independence.** A check that a packet's own workflow can edit away is a report. Today the repository has 0 rulesets, `b01-base` is unprotected, and a pull-request run uses the PR's own `ci.yml` (run #528). Two candidate mechanisms, both UNVERIFIED and both needing repository-settings changes that I have not made: (i) a workflow that runs from the default branch instead of the PR and treats the PR's file list as data; (ii) a ruleset or branch protection on the base branch that makes the check required. By itself (ii) does not stop a PR from editing the workflow that reports the check, so it supports (i) rather than replacing it. GitHub's documentation, as fetched, says `pull_request_target` takes its workflow file from the base repository's default branch and warns against running checked-out PR code; GitHub also announced that `pull_request_target` is blocked by default in public repositories from 2026-12-02 unless an Actions event policy allows it. This repository is public and user-owned, and its Actions event policy could not be read through this session's proxy (UNKNOWN). Until one mechanism is verified, the check is described as report-only.

**What the checker's diff call does with renames (found while checking point 3).** The existing H2 checker lists files with `git diff base...HEAD --name-only`. In a throwaway repository (git 2.43.0) a pure rename was reported as the new path only; the deleted old path did not appear. `--name-status --no-renames` reported both. A checker that guards a boundary must see the deletion, so v1.2 requires the second form and adds rename and deletion cases to its test plan. The hosted runner's git version is not recorded in the log; I did not test it.

**Closed and open, after rev 9.**

| Item | Status |
|---|---|
| DQ-1: OD-7 ruling for the CI group | ANSWERED yes (2026-12-03); not written into the specification |
| Option E | SELECTED (round 1) |
| Mechanical-ownership objective | SELECTED (round 2) |
| B05 branch push | DONE (`4eb5ffc`, no PR) |
| CI evidence on both interpreters | My reading of an either/or "yes"; NOT separately confirmed |
| DQ-2 to DQ-6 | OPEN |
| Ownership bootstrap sequence (DQ-4) | OPEN: O1, O2, O3 |
| Independent enforcement | UNVERIFIED; no required check, no ruleset |
| Failure-baseline qualification | One run, one image; 4 causes inferred; seccomp cause diagnosed |
| Docker functional verification (B10 to B13, B21) | OUTSTANDING: no provisioned environment |
| Final integration against current `main` | NOT COMPLETED |

**Not done:** no implementation, no manifest, no checker, no `ci.yml` change, no branch, no PR, no specification or project-document edit. Design v1.2 is a local file.

### 12.13 Second attachment: a "recommended decision set" (rev 10)

A second attachment arrived without instruction. It reads rev 8 and ends with a "consolidated owner response" for you to give me. I treated it as input to verify. It is not an owner statement, and your "Continue" messages are not an adoption of it. **Disclosure:** its text was lost from my working context by a compaction before I wrote this, and I found no copy on disk. What follows rests on the notes I took when I read it; where I describe a recommendation I give it as I recorded it, not as a quotation. Re-attach it if I have it wrong.

**What I could check, and the result.**

| Claim | How checked | Result |
|---|---|---|
| `main`'s `ci.yml` triggers on push for `main`, `h2/**` and `integration/**`, and on pull request for `main` only | Read `.github/workflows/ci.yml` at `origin/main` (`76b6514`) | Holds |
| The ownership step skips cleanly on a branch the manifest does not declare | Same file: the step "Packet ownership check (only on a recognized packet branch)" prints that it is skipping when no manifest entry matches | Holds |
| H2 marks P2 (VERIFIED negative), I2 (UNVERIFIED), L3 (OPEN), L4 (VERIFIED, about 2.2x), I1 (VERIFIED) | B05 study §2 and §4 against my §12.8 | Match |
| Repository state is as rev 9 recorded | REST and `git fetch` after 21:00Z on 2026-12-05 | Unchanged (R63) |

**Where the evidence does not carry a recommendation as I read it.** These are not objections to your choosing any of them. They are what I would want written next to the decision.

| # | Topic | What the evidence says | What a decision text should carry |
|---|---|---|---|
| a | DG-1(a), select T-FW | The study's §5 states that the T-FW column "is not re-run; it is what the specification and the B3 study record". Its evidence-strength row gives T-FW "several experiments, one host family" and H2 one host, one engine version, tested at Docker CLI level, each experiment once. H2 was probed and failed on two rows (P2 negative, C3 present). T-FW was not probed again in B05, and B10 to B13, its provisioned-host tests, do not exist because no capable host does (§10.2). On the `NET_RAW` row the recorded T-FW result (F28, "closed by the destination match, with `NET_RAW` present") is the stronger one. The comparison is still a measured failure against a recorded result that has not been re-run. The study's §6 says it "selects nothing" | The asymmetry, with the T-FW result cited as B3-study evidence and not as VERIFIED here. The §1 item 9 consequence stands: selecting T-FW means B10 to B13 and a host that passes the preflight. The decision is yours; this report recommends neither mechanism |
| b | P3 and C3 | P3 is OPEN: dropping `NET_RAW` removed the path, but sufficiency and portability are not established, and the study lists "a targeted bypass study" as what would settle it (§7). C3 is VERIFIED present, and §5 records "no native fix found" | P3 as OPEN and C3 as VERIFIED (present), in the study's own wording |
| c | O1 against "mechanical" and "finish B04 to B13, then integrate once" | Under O1 the ownership infrastructure lands at the final integration (§12.12). For every packet before that, the check is absent or report-only, because a push-event run cannot be independent. Your round-2 answer was that sandbox-packet ownership must be mechanical, and your sequence ruling puts all of B04 to B13 before the integration. Both hold for those packets only if "mechanical" is read as "mechanical at the integration". O2 would give an earlier mechanical check but changes the pin inside PR #86's CI group, which needs its own authorization; O3 is option D | Which reading you intend. Until then each packet carries "ownership NOT VERIFIED" |
| d | A clean control baseline on `b01-base` | `b01-base` is not under the push filter, and it has 0 runs. A run of exactly `e226660` needs a new branch under `integration/**`. Round 1 authorized the diagnostic push and round 3 the B05 branch; nothing authorizes a control branch. Run #545 is the nearest baseline (`b01-base` plus the study document), one sample on one runner image | An explicit go for a control branch, or acceptance of run #545 as the interim baseline with its limits (§12.12) |
| e | An AST rule for "`_CAPS` only" (DQ-6) | Design v1.2 leans MANUAL, recorded as NOT VERIFIED, because the rule is extra checker code for two packets. Building any checker is outside round 2's "design now, ask before building" | A separate go to build, if you want it |

Recommendations I could not find a reason to qualify, and which remain yours: that CI evidence covers both Python 3.11 and 3.12 (row e of §12.10), recording the DQ-1 ruling in the specification (row i), pursuing independent enforcement (row k), and the housekeeping items (row g). The evidence neither supports nor contradicts them. Row k still needs repository-settings changes, and the repository's Actions event policy is UNKNOWN (§12.12).

**Not done (as of rev 10; rev 11 pushed one control branch and recorded your answers, §12.14):** no repository write, no manifest, no checker, no branch, no PR, no `ci.yml` change, no specification or project-document edit, no memory entry about the recommended set.

### 12.14 Round-4 answers (rev 11) and what I did

You answered the rev 10 questions on 2026-12-05. They are recorded in memory as your decisions; nothing from the second attachment counts except through these answers.

| Question | Your answer | What I did, and did not do |
|---|---|---|
| DG-1: select a mechanism? | **T-FW, DG-1(a)** | Recorded here and in memory. Not written into the specification (a specification edit; needs your authorization). The basis shown to you was the comparison of §12.13 row a: H2's measured gaps (P2 negative, C3 present, P3 OPEN) against a T-FW result that the B3 study records and B05 did not re-run. Track A (B10 to B13, then B21, B22) becomes the objective. Nothing in it has started: B10 needs a host with root, Docker and iptables; §10.2 shows no host capable, and the hosted runner is UNKNOWN for it (root or `sudo`, iptables and the cgroup layout were not checked), so it is neither ruled out nor shown; and starting Track A is not authorized. Where earlier sections say "if DG-1 selects T-FW", read "it has"; the host condition stays |
| Ownership bootstrap (DQ-4) | **O1** | Recorded. The ownership infrastructure lands only in the final integration, as its own scope group, with the config test updated in the same commit (design v1.2). Packets before it carry "ownership NOT VERIFIED" and any check is report-only. The question said that this holds with your round-2 "mechanical" only if it means mechanical at the integration, and you chose O1, so that is now the working reading; say if it is wrong |
| Red baseline (row h) | **F1, interim diagnostic only** | Recorded, and applied for the first time below. F1 compares a packet's failures with run #545 by name and signature, only for packets that cannot change Docker-backed behavior, and is never acceptance |
| Confirm: CI evidence on both Python 3.11 and 3.12 | **Confirmed** | Recorded. It is no longer my reading of an either/or "yes". The hand-resolution of `ci.yml` (M1 to M3) is still PROPOSED work at the final integration from fresh `main` |
| Confirm: record the DQ-1 ruling in the specification | **Confirmed as a decision** | Not done. A new OD entry in its own documentation-only PR (OD-7) needs your separate go |
| Confirm: pursue independent enforcement | **Confirmed as a decision** | Not done. It needs repository-settings changes, and the repository's Actions event policy is UNKNOWN (§12.12). Each change (a ruleset, a trusted-base workflow, a policy) needs your separate go |
| Confirm: control branch at `b01-base`'s SHA | **Confirmed** | Done: `integration/sandbox-network-isolation/b01-base-control-baseline` at `e2266603cf215c301af4a6b47124b44730d41f0f`, pushed with an explicit-SHA refspec (a dry run first). No new commit, no force, no PR. The branch name is mine; renaming means deleting and pushing again, which needs your go. **An ambiguity of my own:** the question's preamble said any branch would still need its own go, while this option's text said it authorizes one branch. I took the option text as controlling because it is the more specific. If you meant the preamble, the branch is easy to delete on your word |

**Control run #554 against run #545.**

| Item | Result |
|---|---|
| Run | #554, id 47569449705, `push` event on the control branch, commit `e2266603cf21`; runner image `ubuntu-26.04` version `20261129.15.1`, the same as run #545 |
| `drift-and-ownership` job | success; the ownership step skipped cleanly because the branch is not declared in the manifest (log lines read) |
| `tests` job | failure: `76 failed, 1989 passed, 27 skipped, 1 xfailed, 3 warnings` (run #545: the same counts, 3 warnings) |
| Comparison (`own/compare_failure_sets.py`, output `own/ctl554_vs_545_comparison.txt`) | 0 new failing names, 0 no longer failing, 0 changed signatures: **BASELINE-COMPATIBLE** relative to run #545 (the verdict vocabulary of §12.12; never acceptance) |
| What it settles | Rev 8 inferred that run #545's 76 failures would also occur without the study document. They do, on the exact `b01-base` commit: TESTED once. The red baseline is a property of `b01-base`'s CI job (it provisions no Docker image), not of the study branch |
| What it does not settle | That either run's failures are acceptable. That a changed behavior inside an already-failing test would be caught. The cause of the four injector failures (inferred, §12.12). The hosted kernel version behind the `AF_ALG` failure (not in the log). Two runs on one runner image are two samples of one environment |

**Observation, not investigated.** The push output said GitHub found 7 vulnerabilities on the default branch (3 critical, 4 high). I did not look at them. Memory already records the PR #86 security alerts as unclassified; this is a count from `main`'s Dependabot page.

**State after rev 11.**

| Item | Status |
|---|---|
| DG-1 | ANSWERED: T-FW (DG-1(a)); not in the specification |
| Track A (B10 to B13, B21, B22) | The objective; no host shown capable and the hosted runner UNKNOWN (§10.2); base decided in rev 13: PR #86's head (T-A1, §12.15); not authorized to start |
| Ownership bootstrap (DQ-4) | O1 SELECTED; ownership NOT VERIFIED until the final integration |
| F1 | ACCEPTED as an interim diagnostic only; first application above |
| CI evidence on both interpreters | CONFIRMED |
| DQ-1 ruling in the specification | Decision CONFIRMED; edit NOT DONE |
| Independent enforcement | Decision CONFIRMED to pursue; UNVERIFIED; nothing built or changed |
| Control branch | DONE; run #554 BASELINE-COMPATIBLE with #545 |
| DQ-2, DQ-3, DQ-5, DQ-6 | OPEN (DQ-6 default MANUAL, no AST rule, unless you ask) |
| Where B04 runs, DG-2 and B30 | OPEN |
| Requirement 7 (no unresolved ownership) | OPEN |
| Docker functional verification (B10 to B13, B21) | OUTSTANDING: no provisioned environment |
| Final integration against current `main` | NOT COMPLETED |

**What I need from you next, none of it blocking planning.** A host for Track A, or your word that one will exist (OD-6, §10.2). Whether and where B04 runs. A go for the specification edits (the DG-1 record and the DQ-1 OD entry, each its own documentation-only PR). A go for each independent-enforcement step. DQ-2, DQ-3, DQ-5. The housekeeping items of row g.

### 12.15 What DG-1(a) means for Track A's base and CI (rev 12)

Read-only. Source: the master specification as stored at `b01-base` (`e226660`; `git diff` against PR #86's head shows no change to that file), saved as data in `own/spec_b01base.md`. Everything marked PROPOSED is mine and is yours to decide.

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| 1 | The Track A baselines name B03 as **merged**, and each packet chains on the one before | Spec B10 "Baseline: DG-1(a); B03 merged" (line 398); B11 "B10 merged; B03 merged" (417); B12 "B11 merged" (436); B13 "B12 merged" (455). Elsewhere the spec says "merged on the base branch" (B04, line 350). PR #86 is open into `b01-base` and DO NOT MERGE (your 2026-11-26 disposition) | The literal baseline cannot hold before the final integration. A Track A packet must carry B03 in its ancestry without B03 being merged, or wait. Neither is the spec's wording. I read "merged" as "merged on the workstream's base branch"; that reading is mine |
| 2 | A packet cut from `b01-base` cannot show B11's acceptance in hosted CI | B11 changes `docker_backend.py`, `_sandbox_network.py` and `test_docker_backend.py`; its acceptance is "the existing 88 `DockerBackend` tests and the full `tests/core/sandbox` suite still pass". On `b01-base` the hosted job fails 76 tests (runs #545 and #554) because the test image is never provisioned. The provisioning (the workflow step "Docker preflight and test-image provisioning", `scripts/ci_docker_preflight.py`, `tests/test_ci_docker_preflight.py`) is absent on `b01-base` and present at PR #86's head, and both files are in the 20-file CI group | F1, which you accepted, covers only packets that cannot change Docker-backed behavior, so it does not apply to B11 to B13. B12 and B13 name "a provisioned host" in their own acceptance; B11's acceptance can be run on the same host |
| 3 | Carrying PR #86's head in the ancestry would meet both 1 and 2 | PR #86's head holds B03 and the CI group (§10.4); the tree is identical to cherry-picking both onto `b01-base` | This is the F2 of rev 8 (a base carrying the CI group), which you said reopens a settled decision and needs your explicit say. It would be a recorded deviation from the spec's "merged", and each packet's diff against `b01-base` would be composite (B03's 3 files, the CI group's 20 files and the packet); design v1.2's scope groups and its comparison parent are meant for that. The packets would depend on PR #86's head staying as it is |
| 4 | The hosted runner is not ruled out for B10 to B13, and not shown | §10.2: root or `sudo`, iptables provisioning and cgroup layout "not checked"; run 45736208613 shows Docker working and an image pulling | Settling it needs a probe run, which needs a branch with a changed workflow; none is authorized. UNKNOWN stays |

**Decision T-A (PROPOSED; the choice is yours).**

| Option | What it means | Cost |
|---|---|---|
| T-A1 | Cut Track A packets from PR #86's head, reading "merged" as "present in the packet's ancestry"; record it as a deviation | Reopens F2; the packets depend on PR #86's head being left as it is (I have not touched PR #86 and plan no rewrite); composite diffs for ownership |
| T-A2 | Merge PR #86 into `b01-base` first, so the baselines hold literally | Reverses your DO NOT MERGE disposition for PR #86, which you set because the integration is incomplete; not available without your reversal |
| T-A3 | Cut packets from `b01-base`; take their evidence only from the provisioned host; hosted CI is reported as not applicable | Keeps F1 and option E as they are; the hosted run stays red and says nothing about B11 to B13; the ancestry of the final integration then has to reconcile each packet's base with PR #86 |

My lean is T-A1, as a lean: it is the only option that keeps both your DO NOT MERGE and a hosted result for the Docker-backed packets. It needs your explicit say, and it does not start anything: no Track A branch is cut until you answer, and a host (or the hosted runner shown capable) is needed in any case.

**Answered in rev 13: T-A1** (2026-12-06; in memory).

| Point | State after the answer |
|---|---|
| Base for the Track A packets (B10 to B13, B21, B22) | PR #86's head, pinned by SHA (`cdc16193a854` today). "B03 merged" is read as "present in the packet's ancestry". A recorded deviation from the spec's wording |
| F2 | Reopened for the Track A packets only. F1 and option E stay as you accepted them for packets that cannot change Docker-backed behavior, which includes B04 (cut from `b01-base` unless you say otherwise) |
| CI for a Track A packet | A push-event run of PR #86's workflow on an `integration/**` branch (R75). It provisions the test image, so a hosted result for the Docker-backed tests becomes possible. A hosted run is still not acceptance for B10 to B13, whose own acceptance names a provisioned host |
| Ownership | Composite diffs against `b01-base` (B03's 3 files, the CI group's 20 files, the packet). Under O1 the checker lands only at the final integration, so these packets carry "ownership NOT VERIFIED" |
| A constraint I will keep | I will not push to PR #86's branch or rewrite it. Any change to B03 after a Track A packet exists would move that packet's ancestry and force a rebase of every packet above it |
| Where the deviation is recorded | This report and memory. Recording it in the spec or in a packet's reconciliation document is an edit that needs your go (it belongs with the DG-1 record and the DQ-1 entry of §12.14) |
| Not settled | A host for Track A (no host shown capable; the hosted runner UNKNOWN, §10.2); your authorization to start Track A; the first packet's branch name |

**Not done:** no branch, no PR, no change to PR #86, no specification edit.

---

### 12.16 Round-5 answers (rev 14) and what I did

Your answers of 2026-12-07 are in memory. Nothing below was pushed, committed to a branch or applied to the repository.

| Your answer | What I did | State |
|---|---|---|
| Host for B04 and Track A: "You can use github codespaces (token gives you the access)" | Read-only probes with the session's `GITHUB_TOKEN` environment variable. `user/codespaces`: HTTP 403, "sessions are bound to their configured repositories". `repos/1h0lde4/ocbrain-v4.1/codespaces`, `.../codespaces/machines` and `.../codespaces/permissions_check`: HTTP 403, "Resource not accessible by integration". `github.dev`, `global.rel.tunnels.api.visualstudio.com` and a Codespaces forwarded-port host: refused by the session proxy ("no rule or network setting allows this host"). **No codespace was created.** I did not retry with the token from your settings: the user-scoped path is refused by the proxy whatever the token, and the tunnel hosts are refused too, so a codespace could not be reached from here even if it existed | **BLOCKED from this session.** I could not tell whether the session's `GITHUB_TOKEN` is the token in your settings (the 403 wording is GitHub's for an app credential). The refusals I can name: the session's repository binding, that 403, and the proxy's host policy. Host for B04 and Track A: **none shown capable** |
| DQ-2, DQ-3, DQ-5, DQ-6: "Accept all four defaults" | Recorded in memory; the DQ-3 list written (below) | DQ-2, DQ-5 and DQ-6 **ACCEPTED** as design decisions, nothing built. DQ-3: **list PROPOSED, awaiting your review** |
| Spec edits: "Draft locally, then review" | Drafted (below) | **DRAFT**, not applied |
| Authorized: read Actions and branch-protection settings | REST reads (table below) | **Done as far as the proxy allows**; the Actions policy is UNKNOWN |
| Authorized: delete `integration/b03-ci-observe-20261125` | `git push --delete`, twice | **NOT DONE**: HTTP 403 both times. I tried no other route: a refusal of the session's push path is a policy answer, not an error to route around |
| Authorized: draft the enforcement workflow locally | Drafted (below) | **DRAFT**, local only |

**Settings facts (read-only REST, 2026-12-07).**

| Setting | Result |
|---|---|
| Rulesets | 0 |
| `b01-base` branch protection | none (HTTP 404 "Branch not protected") |
| `main` branch protection | required checks `tests` and `drift-and-ownership`; branch must be up to date; `enforce_admins` on; no required reviews; force pushes and deletions off |
| Actions permissions, workflow permissions, selected actions | UNKNOWN: HTTP 403 "Access to this GitHub Actions path is not permitted through this proxy" |

What this changes: nothing protects `b01-base`, so no check stands between a push and every B-chain branch cut from it. PR #86's ownership step, and any workflow I draft, gate nothing until a ruleset or a required check exists. That is a settings change and needs your go.

**The observe-branch deletion.** `integration/b03-ci-observe-20261125` is intact at `44b735d7d5d8`. A bundle of it (5.3 MB; `git bundle verify` reports a complete history) is delivered with this revision, so a copy outlives this session. To delete the branch yourself: `git push origin --delete integration/b03-ci-observe-20261125`. If you would rather I retry from a session that permits it, say so; I will not try another route from this one.

**Specification edits (drafted; v1 `spec_patch_draft_20261207.diff`, superseded by draft v2 in §12.17).** 38 lines, +10/-5, against the specification as stored at `b01-base`; `patch --dry-run` applies it cleanly. It changes the status line (DG-1 decided, DG-2 preserved), adds the DG-1(a) decision text with its inputs and recorded limits (T-FW results are those of the B3 study and were not re-run in B05; P3 stays OPEN), annotates the B03 baseline of B10 and B11, adds OD-10 (the 20-file CI group, by path, "ratified by the instructions of 2026-11-24 and 2026-11-26"), OD-11 (DG-1(a)) and OD-12 (T-A1), and corrects two statements that would otherwise contradict them (the "still open" line and one section 20 non-claim). Three open points for you:

| # | Point | Why it matters |
|---|---|---|
| 1 | OD-12 annotates only the **B03** baseline. B11's "B10 merged", B12's "B11 merged", B13's "B12 merged" and the baselines of B21 and B22 are not annotated | The packets being stacked on one another is my assumption, not a ruling. Say whether OD-12 should cover the whole chain **Rev 15: ANSWERED, the whole chain (§12.17).** |
| 2 | The heading of section 19 reads "rulings of October 4 2026" and the new rows are dated December | I did not change the heading; it is your document's wording |
| 3 | OD-10 to OD-12 assume those numbers are free | I checked `b01-base` and PR #86's head, not every branch; UNVERIFIED elsewhere |

**Enforcement workflow (drafted; `enforcement_draft/`).** `pull_request_target` from the default branch, so a PR cannot edit the workflow that judges it; read-only permissions; the PR's file list read by REST as data; no PR code checked out or run; every `${{ }}` value passed through `env`. Five preconditions before it means anything: (1) a checker with a file-list interface exists (the H2 checker takes `--packet`; under O1 the checker lands only at the final integration); (2) the workflow runs from `main`, which needs a PR into `main` outside the B-chain; (3) the Actions event policy allows `pull_request_target` in this public repository (GitHub announced it blocked by default from 2026-12-02 unless a policy allows it; UNKNOWN here); (4) a required check or ruleset makes the result matter; (5) a tamper test is recorded. Whether GitHub honors the default-branch rule for a PR whose base is `b01-base` is UNVERIFIED and needs a real run. Push-event runs of packet branches stay REPORT-ONLY.

**The DQ-3 list (`dq3_descriptive_items_proposal_20261207.md`).** 16 rows over B04, B05, B10 to B14, B21, B22 and B30; B01 and B02 are in `b01-base` (PRs #78 and #84) and B03 is PR #86's head, so they fall in the foundation range (DQ-5). Three findings: **F-1** B22's Files row names `handoff.md`, and section 15 and OD-7 do not mention it (0 matches for "handoff" in section 15), so B22 needs a fresh ruling or an amendment to section 15; I found no such ruling in the specification's OD table (UNKNOWN whether one exists outside it). **Rev 15: you chose to add a ruling; it is drafted as OD-13 (§12.17).** **F-2** B30 option (a) says "extend provisioning" and option (b) says "adjust its tests", but the Files row names neither the provisioning script nor `test_namespace_backend.py`; it depends on DG-2. **F-3** Three rows locate things only in their Scope text (where B04's F24 case, B10's privilege documentation and B12's canary digest live).

**The host probe (`own/host_capability_probe.sh`).** It reports facts and judges nothing: it writes no file, pulls nothing, starts no container, and does not print the environment (it reports only whether a few variables are set). Two checks create something transient and discard it in the same command (a user and network namespace, and an `AF_ALG` socket). The one network request is a HEAD to Docker Hub; `--no-network` skips it. Run in this session's container: Docker client 29.10.0 but no daemon (`/var/run/docker.sock` absent); root, passwordless sudo, `CAP_NET_ADMIN` effective; iptables 1.8.10 (nf_tables) and no installed rule matching `ocbsbx`; no `ip` (iproute2); `unshare --user --map-root-user --net` works; `/sys/fs/cgroup` is `tmpfs` with a writable cgroup v1 memory directory; `AF_ALG` socket creation refused; Python 3.11.18 and 3.12.3 present; `/proc/net/if_inet6` unreadable.

**New since the first read: PR #130.** At 23:34Z a new open PR appeared: #130 `fix/installer-apt-packaging`, "fix(installer): make Debian APT install and packaged runtime durable" (draft, opened by you at 2026-12-07T15:36Z, base `main`, head `2dd0134`, 44 files, +2901/-1392). What I read (REST, `git merge-tree` in the scratch clone, and the hosted log of run #607): (1) it touches no sandbox path, no `scripts/`, no `tests/ci` and no drift or H2 path; it changes `.github/workflows/ci.yml` (+69: a "Validate installer and Python package metadata" step in an existing job and a new `windows-frozen-smoke` job), `release.yml`, `pyproject.toml`, `requirements.txt`, `main.py`, `install.sh` and others. (2) Merged with the diagnostic candidate, `ci.yml` has two conflict regions with #130's head and two with `main` alone (lines 70 to 97 and 320 to 468, against 70 to 97 and 313 to 461; the second shifts by the 7 lines of #130's added step), and #130's step (merged line 200) and job (line 488) sit outside both: textually it adds no conflict. That test used the old candidate, which is 22 commits behind `main`, not a hand-resolved tree on current `main`. (3) Semantically, `main`'s `tests/test_ci_test_gate.py::test_ci_job_set_and_permissions_are_the_expected_ones` asserts that the job set is exactly `drift-and-ownership`, `tests_matrix`, `tests` and `token-acl-windows`. Run #607 on #130's head reports it failing: `tests (3.12)` has 3 failed and 3078 passed, the 3 being this test and two of #130's own new tests in `tests/test_packaging_paths.py`. `tests (3.11)`, `tests` and `windows-frozen-smoke` are red too; I did not read those causes. PR #86's `tests/test_ci_workflow_config.py` pins the job set as well (`sorted(doc["jobs"]) == sorted(JOBS)` at `cdc1619`). So if #130 lands before the integration, the hand-resolved `ci.yml` and both pins need the new job and the `ci.yml` reconciliation stage (§10.3) repeats; if the integration lands first, #130 meets the stack's pins. I changed nothing on #130, did not comment on it and did not rerun anything. Row n of §12.10 asks what you want done.

**Routes to a host (your choice; none is started).**

| Route | What it gives | What it needs |
|---|---|---|
| 1. You start a Codespace or any Linux VM with Docker and root, run the probe script, and paste the output | The facts for §10.2, B04's TC-17 preflight and B10's acceptance. Not a host I can run packets on | Only you. I read the output against the spec |
| 2. The session's network and token settings change so that Codespaces becomes reachable | A host I could work on | Both the token's Codespaces scope and the proxy's host policy would have to change; I cannot see whether that is possible from here |
| 3. A probe branch under `integration/**` whose push-event run executes the probe on a GitHub-hosted runner | Settles the "hosted runner UNKNOWN" row of §10.2 (root, iptables, cgroup layout) | A new branch and a new workflow file: its own authorization. Not started |

### 12.17 Round-6 answers (rev 15) and what I did

Your answers of 2026-12-08 are in memory. Nothing below was pushed, committed to a branch or applied to the repository.

| Your answer | What I did | State |
|---|---|---|
| Host route: "I run the probe myself (Recommended)" | Nothing to build: the probe script was delivered with rev 14. Run it on a Codespace or any Linux VM with Docker and root with `bash host_capability_probe.sh` (add `--no-network` to skip its one registry HEAD request) and paste the output back | **WAITING for the output** (rev 15). **Rev 16: the output arrived on 2026-12-09; see §10.6 and §12.18.** I will read it against §10.2, B04's TC-17 preflight (`unshare`, `ip netns`, a writable cgroup v1 memory controller) and B10's acceptance (root, the iptables variant, a Docker daemon and the `alpine:3` image). It gives facts about one host at one time; it is not a packet run |
| OD-12: "Whole chain (Recommended)" | Draft v2: OD-12 covers B10, B11, B12, B13, B21 and B22 and records the stacking (B11 on B10, B12 on B11, B13 on B12, B21 on B13, B22 on B21); the "merged" baseline cells of B11 (reworded in v2), B12, B13, B21 and B22 are annotated (B10's was annotated in v1). B21's cell keeps "B02 merged" as a fact, since B02 is merged on `b01-base` (PR #84) | **DRAFT v2**, not applied. B14 (optional) reads "B13" without "merged" and is untouched; B30 is Track B and outside OD-12 |
| B22's `handoff.md`: "Add a ruling for it (Recommended)" | OD-13 drafted: B22 may change `handoff.md` at the repository root, for B22 only; section 15's list is unchanged; any other root file, or `handoff.md` in another batch, needs a fresh ruling | **DRAFT**: the wording is mine and awaits your review. The DQ-3 list is at v2 (D3-15, F-1) |
| PR #130: "Plan around it, change nothing (Recommended)" | §11 item 1 and the watch-list row now say that if #130 lands first, the hand-resolved `ci.yml` and both job-set pins take its `windows-frozen-smoke` job and the `ci.yml` stage repeats. No comment on #130, no rerun, nothing changed there | **ACCEPTED as the plan.** #130 is still an open draft at `2dd0134` (updated 2026-12-07T16:29Z) |

**Specification draft v2 (`spec_patch_draft_20261208_v2.diff`; the edited copy is `own/spec_draft_v2/`).** 59 lines, +15/-9 against the specification at `b01-base`; v1 (38 lines, +10/-5) is kept unchanged. `patch -p1` applies it cleanly and reproduces the v2 copy byte for byte (**rev 16 correction:** rev 15 said `-p0`; the diff headers carry `a/` and `b/` prefixes, so `-p0` run from the repository root fails with "can't find file to patch at input line 3"; re-checked 2026-12-09 against `b01-base`'s file, sha256 `cda3ce85ff69a9e6008188b9254375bd5a90df6f6a4a6e309e396e4892ab31fb`, with `patch -p1 --dry-run`). Added over v1: the baseline annotations of B12, B13, B21 and B22; the B11 annotation reworded to cover B10 as well as B03; the OD-12 text (whole chain, with the stacking order, taken from the spec's own baseline cells); and OD-13. Still open for review: the section 19 heading "rulings of October 4 2026" (unchanged), and that OD-10 to OD-13 are free numbers (checked at `b01-base` and PR #86's head only).

**Still open for you (none is started).**

| # | Item | What it needs |
|---|---|---|
| 1 | The probe output | You run the script and paste the output |
| 2 | Review of spec draft v2 and, after it, a separate go to apply it | Applying it needs a branch and a PR into `b01-base` or `main`, which are not authorized |
| 3 | Review of the DQ-3 list (D3-02, D3-03, D3-06, D3-07, D3-09, D3-10, D3-14 ask for a name or a confirmation) | Your answers; I decide no name |
| 4 | Each independent-enforcement step (a ruleset or required check, the workflow on `main`) | A separate go per step; the Actions event policy is UNKNOWN |
| 5 | Deleting `integration/b03-ci-observe-20261125` | You run `git push origin --delete integration/b03-ci-observe-20261125`, or authorize a session that permits it. A verified bundle was delivered with rev 14 |
| 6 | Authorization to start B04 and Track A | Not stated; B04 and Track A also need a host |

### 12.18 Round-7 (rev 16): what arrived on 2026-12-09 and 2026-12-10, and what I did

Nothing below was pushed, committed to a branch or applied to the repository. Your probe facts and your 2026-12-10 cgroup preference were appended to the project memory file for this workstream; the two independent reviews are inputs and are not recorded there.

| What arrived | What I did | State |
|---|---|---|
| The probe output (Codespace, 2026-12-09T14:58Z) | Read it against the specification's B04 and B10 rows and §10.2; verdicts in §10.6 | **READ.** Verdicts PROPOSED; three read-only commands offered to settle two unclear points; no answer yet |
| Independent review "cgroup v2 as the target" (attachment `6b076b0d`) | Checked its facts against sources and its recommendation against the code (table below) | Facts mostly VERIFIED; the B04 recommendation does not fit the code. An input |
| Independent review "B04 source baseline and provenance" (attachment `c564aa70`) | Checked every cited hash, commit and claim (table below) | Core finding VERIFIED and extended; the pin and one scope point corrected. An input |
| "check again, you can also use the token" (2026-12-10) | Re-read refs with `git ls-remote`; tested the token (valid; the response lists no OAuth scopes); repository-scoped REST still returned 403 because the repository was not attached to the session; my first attach request (push access) was denied by the session's auto-mode check, and I tried no other route | Superseded by the next row |
| "retry attaching `1h0lde4/ocbrain-v4.1` to this session with push access" | Retried; it attached. I used it only for read-only calls (REST for PR #86, #130, #114 and #134, the open-PR list twice, and file lists for #112, #114, #115, #118, #120, #121, #123, #129, #131, #132, #133 and #134; `git ls-remote`), no clone, no push. The token was used per command and not stored | **DONE.** PR state re-read (§2, §10.3). The settings in your preferences hold the token in plain text; I suggest rotating it |
| Your cgroup preference, 2026-12-10 (verbatim below) | Recorded; assessment below (PROPOSED) | RECORDED as your stated preference; it does not answer the B04 route question |
| "draft report rev 16 locally with these updates" | This file; nothing committed, branched or pushed | **DRAFT** |

**Your 2026-12-10 preference (verbatim):** "i prefer if ocbrain be independent of what cgroup version present and be able to handle either version or any future one (remember, ocbrain must be future proof), what do you think".

**My assessment (PROPOSED; not a decision).**

1. The principle fits the architecture already in place: backends declare capabilities (`CGROUP_MEMORY`, `CGROUP_PIDS`), admission fails closed when a capability is missing, and `DockerBackend` delegates resource limits to Docker, so only `NamespaceBackend` is tied to a cgroup version.
2. "Handles any future version" can only mean "detects what is present, uses an implementation it has tested, and does not advertise `CGROUP_MEMORY` or `CGROUP_PIDS` when none passes a start-up self-test (create, limit, read back, join, clean up)". It cannot mean "works on a layout nobody has seen". An unknown layout must fail closed, and a new implementation is added behind the interface with its own tests.
3. v1 and v2 differ in semantics, not only in paths (controller enablement and delegation, the no-internal-process rule, swap handling instead of swappiness, `memory.events` instead of `memory.failcnt`). Equivalence has to be tested per implementation and not assumed (PROJECT_INSTRUCTIONS 14.4). These are my understanding of the kernel interface, not re-verified in this session.
4. Cost and sequencing: the work needs hosts for both versions to verify, and v1 hosts are disappearing, so v2 would be primary (and would give `NamespaceBackend` its first hosted CI coverage) and v1 a compatibility path tested where a host exists. It does not belong inside B04 or inside the eight steps. Because DG-2 decides whether `NamespaceBackend` is remediated or withdrawn, the sensible order is: B04 as written (findings), then DG-2, then, if it is remediated, version-independent resource control as part of that scope.
5. The same pattern applies to other host interfaces in this workstream (the iptables variant, IPv6, AppArmor): depend on a verified capability, not on one historical interface. A new architecture rule is yours to adopt (an OD or ADR entry); at your acceptance of 2026-12-10 I drafted one as a proposed ADR, still PROPOSED (§12.19).

**Dispositions of the two independent reviews** (inputs; none of their recommendations is an owner decision):

| Review | Claim or recommendation | Check | Disposition |
|---|---|---|---|
| cgroup v2 | systemd 258 removed v1 | Two secondary sources (the article, and LWN quoting the change: warnings from v253, disabled in v257 unless forced, removed in v258); systemd's own NEWS could not be fetched | VERIFIED (secondary sources) |
| cgroup v2 | Docker Engine 29 deprecated v1, supported until May 2029 | Docker's deprecation page, quoted | VERIFIED |
| cgroup v2 | Kubernetes 1.35 deprecated v1 | KEP-5573 targets 1.35 for deprecation (removal no earlier than 1.38); the blog says maintenance mode since 1.31 | PARTLY CONFIRMED: targeted in the KEP; whether 1.35 shipped it was not checked |
| cgroup v2 | "TC-17 requires v1; revise TC-17 to verify v2" | The v1 requirement is in the backend and the test skip gates, not in TC-17 or the specification; TC-17 cannot run on a v2-only host without a backend change | REJECTED as stated; v2 support is a separate scope |
| cgroup v2 | One v2 VM serves B04 and Track A | Right for Track A (I retract my own bundling of cgroup v1 into the Track A host); wrong for B04, which needs a v1 host to run the existing backend | PARTLY ADOPTED |
| cgroup v2 | Make v2 the primary architectural principle | An architecture decision; see your preference above | PROPOSED; yours |
| provenance | Blob ids of `namespace_backend.py` at `main`, `f63e9ab`, `1b61b69`, `b01-base` | Recomputed with `git rev-parse` | VERIFIED exactly |
| provenance | `main`'s backend is deny-all and admission rejects `allowed_hosts` | Read in the code | VERIFIED |
| provenance | The F6 claim "on `main`" has a provenance problem | Confirmed, and the specification carries the same problem (§10.6), which the review did not note | VERIFIED and extended |
| provenance | Pin B04 to commit `1b61b69` | That commit has no B01 suite and is 249 commits before `b01-base`; the same file blob is at `b01-base` | REJECTED: pin `b01-base`'s SHA and record the three blob ids |
| provenance | B04's reconciliation must correct the provenance | The findings section can; the DEBT-040 row is outside B04's files and goes through its own PR (OD-7) | PARTLY ADOPTED |
| provenance | Establish the networked configuration before reading an isolation result | Already required by the specification (TC-01's positive and negative controls; every injecting test asserts that its injection fired) | ALREADY COVERED |
| provenance | The preflight does not check the pids controller | Matches §10.2; verified on `b01-base`'s `test_allowed_hosts.py` | ALREADY RECORDED |
| provenance | Add an `ip netns add` and veth creation probe | A reasonable host-qualification step; it changes state transiently, so it would be a labelled probe v2 | ACCEPTED as a suggestion; not drafted |

**Still open for you (none is started).**

| # | Item | What it needs |
|---|---|---|
| 1 | B04's route: run as written once on a disposable cgroup v1 VM as local evidence, or open a separate scope first | Your answer (your preference suggests a separate scope should exist; it does not say that B04 waits for it). Drafted as OD-15 (PROPOSED) and a host runbook: §12.19 |
| 2 | B04's baseline: the stack's `NamespaceBackend` at `b01-base` (my lean) or `main`'s | Your ruling. Drafted as OD-14 (PROPOSED) with spec patch v3: §12.19 |
| 3 | The three read-only commands on the Codespace (`sudo iptables -w -S INPUT`, `update-alternatives --display iptables`, `ip -6 addr show scope global`) | You run them |
| 4 | Whether to adopt "depend on a verified capability, not a historical interface version" as an architecture rule | Your decision. Drafted as a proposed ADR with four open questions: §12.19 |
| 5 | Review of spec draft v2 and the DQ-3 list; any go to apply them | As in §12.17, items 2 and 3 |
| 6 | Deleting `integration/b03-ci-observe-20261125` (still at `44b735d7d5d8`) | You run the delete |
| 7 | Authorization to start B04 and Track A, and a host for each | Not stated |

### 12.19 Round-8 (rev 16): your acceptance of 2026-12-10, three local drafts, and what moved overnight

At 2026-12-10T20:54Z you wrote "I accept your proposals", in answer to my offer to draft three things locally. I read that as authorization to draft those three things locally, and as nothing more: nothing was ruled, applied, committed, pushed or started, and no host exists.

| Draft | Files (all local, in the delivery set) | State and checks |
|---|---|---|
| **OD-14** (B04's baseline) and **OD-15** (B04's evidence route), with the consequential edits to the specification | `B04_baseline_and_route_rulings_DRAFT_20261210.md`; `spec_patch_draft_20261210_v3_incremental.diff` (apply after v2); `spec_patch_draft_20261210_v3_cumulative.diff` (against the specification at `b01-base`) | **DRAFT; both rows PROPOSED.** Six edits, each anchored once. `patch -p1 --dry-run` and apply, by both routes (v2 then the incremental, and the cumulative alone), give the same file, sha256 `187c8640c38d82d939c721447d6cebb942fab8db7638e24de31dfaa96f647da8`. The rows give the full blob ids and the `b01-base` SHA; the document sets out the rejected alternatives and the reopen conditions |
| **B04 host runbook** (a disposable cgroup v1 host) | `B04_cgroup_v1_host_runbook_DRAFT_20261210.md` | **DRAFT.** The preflight conditions and the commands the stack's backend runs are verified in the code; the way to boot a cgroup v1 host is partly UNVERIFIED (the document says which part), and the existing probe decides whether a host qualifies. No host, VM or run exists |
| **Proposed ADR**: host-interface independence | `ADR_PROPOSED_host_interface_independence_DRAFT_20261210.md` | **DRAFT; PROPOSED.** Your 2026-12-10 sentence is its Origin; five acceptance criteria, six rules, a design sketch whose cgroup v2 details are UNVERIFIED, five alternatives, a test plan, and four open questions (D-1 to D-4) for you. The ADR number is left open |

**Found while drafting (both are VERIFIED facts about `main`, and neither is a ruling).**
1. `NETWORK_ALLOWLIST`, `AllowlistProxy` and `_setup_allowlisted_network` have never existed on `main`, yet `main`'s `KNOWN_ISSUES.md` records DEBT-023 as resolved through them (§10.6). The record names the branch of the commit, so it is candid, but "Resolved" reads as true of `main`.
2. `DockerBackend` is not on `main` at all (`main`'s `backends/` holds `namespace_backend.py`, `stub_backend.py` and helpers). I had been saying "`DockerBackend` delegates resource limits to Docker": that is true of the stack's file (`--memory` and `--pids-limit`), not of anything on `main`.

**What moved overnight (2026-12-11 08:28Z to 08:50Z).** `main` is `4fb2de714ebc` (§10.5, §10.3); the sandbox-side branches and PRs, the handoff branch and PR #86 are unchanged; #133 was rewritten; #134 and #135 merged; #130 is reported `dirty`; 18 PRs are open. The facts the drafts rest on were re-verified at the new tip: the same blobs for `namespace_backend.py` and `admission.py`, the symbols still absent, the DEBT-023 and DEBT-040 rows byte-identical, the same single merge conflict.

**Not done, not authorized.** Ruling on OD-14 or OD-15; applying either patch to any branch; any PR; creating a host; starting B04 or Track A; editing `KNOWN_ISSUES.md`; deciding DG-2; adopting the ADR.

## 13. Deviations, limits and evidence index

**Deviations from the CI step environment (all disclosed):**
- `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`. Without them, each embedding backend instance retried against the blocked huggingface.co with backoff and the run slowed to a few tests per five minutes (stopped at about 2650 of 3376). Offline mode produces the same failure class immediately. It does not bypass the proxy.
- The venv lives in the scratchpad, which is why the 8 namespace tests fail locally.
- The diagnostic stub (`sentence_transformers` replacement) and the system-interpreter run were used only to prove causes. They are not part of the matrix and nothing in the repository was changed for them.

**Limits:**
- Locally, nothing verifies the merged tree on Docker or Windows. The hosted push-event run #535 executed both and was green (§12.3). What is still absent is a `pull_request`-event run, each packet's own evidence, and any run of the final candidate.
- The 76 Docker runtime tests and the 8 B01 strict xfails were not executed locally.
- The packet plan follows the spec as written; I did not re-derive the gates, and the host question (OD-6) is open.
- GitHub's rule that a `pull_request` run uses the workflow file of the PR's merge commit is documented behavior, and run #528 demonstrates it here: PR #86 targets `b01-base`, whose own `ci.yml` lists only `main`, yet it got a run. What is still untested is the native-stack case (what the probe in §10.1 is for) and how a PR displays a push-event run (option E).
- The native-stack behavior in §10.1 comes from documentation only. Nothing was tried on GitHub: no stack, no probe PR, no push.
- The import scan in §10.3 covers direct imports only. The scope split in §10.4 is a local cherry-pick experiment: it shows tree identity with PR #86's head, not that either group passes CI alone.
- No `pull_request`-event run exists for the merged tip, and none can until a PR into `main` exists. The diagnostic run (#535) is a `push`-event run.
- **Rev 7 limits.** The merged candidate was not rebuilt against `e08f77e`; the new conflict result comes from `git merge-tree` and a file-list comparison, not from running the suite. The Python 3.11 result is a six-file subset under 3.11.18 with only `pytest` and `PyYAML` installed, plus a compile check of 315 files; no hosted 3.11 run of the stack exists. The `upload-artifact` name-collision behavior is documented, not tested here. The ownership measurement covers one diff and uses a throwaway worksheet, not a checker. B05 is a draft that has had no reviewer other than me, and its experiments come from one host.
- **Rev 16 limits.** The probe facts are from your paste; I did not see the host, and the verdicts of §10.6 are my reading of them. The statements about cgroup v2 semantics (§12.18, assessment points 3 and 4) come from my general knowledge of the kernel interface and were not re-verified in this session. The "no v2 code path" result is a grep for four identifiers over `core/` and `tests/`, not a review of every file. I did not run `NamespaceBackend` or the probe on any host. The probe values were checked line by line against your pasted output. That the hosted runner is cgroup v2 is inferred from the 14 skipped tests of §10.2 (a run on an older image), not read from a current runner. The `git merge-tree` of 2026-12-10 (run at about 10:30Z and again at about 15:35Z with the same result) used PR #86's head, not a hand-resolved tree and not a suite run; of PR #114 I read the `ci.yml` and gate-test hunks and the file list only; the file lists of #112, #115, #118, #120, #121, #123, #129, #131, #132, #133 and #134 were read by file name and line counts, with patch text read only for #132's two dependency hunks. PR states are REST responses at three moments (2026-12-10 at about 10:30Z and at 15:28Z to 15:35Z, and 2026-12-11 at 08:28Z to 08:50Z). Web sources: systemd v258 comes from two secondary sources (an article and LWN, 2025-08-29; systemd's own NEWS could not be fetched); the Kubernetes statements are from a blog page read only in part and from KEP-5573 (read 2026-12-10; whether 1.35 shipped it was not checked); the Docker quotation is from the documentation page, read on 2026-12-09. The specification text cited is the file as stored at `b01-base`; I did not look for a later specification on another branch or in an open PR. The provenance reading (§10.6, "probably `sandbox-fabric`") is an inference; the probe's source tree is not recorded anywhere. The two independent reviews were unsigned attachments; I treated them as inputs and checked them against the repository. The three drafts of §12.19 were checked by applying the patches to copies of the specification and by re-reading the cited code on `main` `4fb2de714ebc` and on `b01-base`; I ran no test and no backend; the runbook's recipe for a cgroup v1 host is partly UNVERIFIED (its own section says which part), and the ADR's cgroup v2 mechanics come from my general knowledge. The 2026-12-11 read of PR states is one moment (08:28Z to 08:50Z); #133's new hunks were not read, and the reason #130 is `dirty` was not examined.
- **Rev 15 limits.** OD-12's extension and OD-13 are my drafts of your answers; you have not reviewed the wording. The stacking order in OD-12 is read from the specification's own baseline cells (B11 "B10 merged", B12 "B11 merged", B13 "B12 merged", B21 "B02 and B13 merged", B22 "B21 merged"); it is not tested. The probe script has still been run only in this session's container. #130's state was re-read by REST at 2026-12-08T07:22Z (open, draft, head `2dd0134`); its CI was not re-read.
- **Rev 14 limits.** The Codespaces refusals were observed with the session's `GITHUB_TOKEN` environment variable; I did not test with the token in your settings and do not know whether the two are the same, so I cannot say that a Codespace could be created with it. The settings reads are REST responses of 2026-12-07; the Actions policy is UNKNOWN; I read protection for `main` and `b01-base` only. I did not determine which policy refused the branch deletion. The probe script was run only in this session's container (not on a Codespace or a hosted runner); its claim to print no secrets was checked only there (a scan for the values of token-like environment variables found none). The specification draft was checked with `patch --dry-run` and by reading, and nobody else has reviewed it. The enforcement draft was parsed as YAML only: no actionlint, no run. The DQ-3 list reads the specification text at `b01-base`; its paths were checked with `git ls-tree` on `b01-base` and on the B05 branch. For PR #130, the conflict test used `git merge-tree` against the old candidate `61a21d4f243a` (22 commits behind `main`), not a hand-resolved tree on current `main`; the failing tests were read from the log of `tests (3.12)` only, and the causes of the other red jobs were not read.
- **Rev 13 limits.** T-A1 is your choice among options I wrote; its costs are my assessment, and I have not cut or run any Track A packet. The claim that a packet branch gets a push-event run rests on the `on:` block of PR #86's head `ci.yml` and on the behavior seen for the B05 and control branches (runs #545 and #554); it was not observed for a branch cut from PR #86's head. The diffstat of PR #128 was read from `git diff --stat` and `git log`; I did not review the runtime change itself.
- **Rev 12 limits.** I read the specification as stored at `b01-base` (one file, identical at PR #86's head) and did not look for a later spec on another branch or in an open PR. The "merged" reading of the baselines is mine; B04's row says "merged on the base branch" and the others may mean the same. The hosted-CI finding rests on the grep of two workflow files, the presence or absence of two files, and the two red runs; I did not run a Track A packet. The 88 versus 76 counts are the spec's and the runs' own numbers and I did not reconcile them. The hosted runner's capability for B10 to B13 remains UNKNOWN.
- **Rev 11 limits.** The control run is one run on one runner image, the same image as run #545, so the pair is two samples of one environment. The comparison groups failures by message text and by name; it is a throwaway script (`own/compare_failure_sets.py`), not the comparator the ownership design describes. The four injector failures remain inferred, and the hosted kernel version is not in the log. The control branch's name is mine. DG-1(a) rests on the comparison in §12.13 row a: nothing about T-FW was verified on this host or through `DockerBackend`, and the Python 3.11 leg of the final CI is untested. I downloaded the run logs as data and did not execute anything from them.
- **Rev 10 limits.** The second attachment's text was not available when I wrote §12.13 (lost at a context compaction); my account of its recommendations comes from notes taken when I read it and may differ in wording or emphasis. I read `ci.yml` at `origin/main` and the B05 study; I did not run anything. The control-baseline point (§12.13, row d) rests on the push filter and the REST run counts already recorded in §10.1.
- **Rev 9 limits.** The signature grouping is by message text; it does not prove the cause of the four injector failures, and the hosted kernel version is not in the log. The rename finding comes from one throwaway repository on git 2.43.0. The `pull_request_target` statements come from GitHub's documentation and changelog pages as fetched through WebFetch, not from a test; the repository's Actions event policy could not be read through this session's proxy. The review's claims were checked against the log, the repository and this report; its recommendations on design were evaluated, not adopted wholesale (§12.12). `main`'s third move was checked by `git merge-tree` and file lists; the suite was not run on a merge with `76b6514`.
- **Rev 8 limits.** Run #545 is one run on one tree; that its 76 failures would also occur on `b01-base` without the documentation file was inferred, not tested (rev 11: tested once on the exact `b01-base` commit, run #554, §12.14). The second `main` move was checked by `git merge-tree` and a file-list comparison; the suite was not run on a merge with `9e50e37`. Two of my readings of your answers ("yes" to the either/or CI-evidence question, read as both interpreters; the DQ-1 "yes", read as "they count") are readings, and the B05 repository path was my choice. How a PR displays a push-event run is still UNKNOWN.

**Evidence (scratchpad `/tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/`):**
- Merged scratch tree: `dry/` (tip `7aeaf10`); control worktrees `wt_main/` (`cc446f8`) and `wt_head/` (`cdc1619`).
- Full-suite outputs: `dryrun_out/full/` (merged, dirty-tree run), `dryrun_out/clean_merged/` (merged, clean checkout `wt_merged/`, rev 2), `dryrun_out/ctl_main/`, `dryrun_out/ctl_head/`; failure sets `dryrun_out/full.failed`, `clean_merged.failed` (identical to `full.failed`), `ctl_main.failed`, `ctl_head.failed`.
- Diagnostic candidate, **pushed in rev 5**: branch `integration/stack-on-main-diagnostic-20261128` (local in `dry/` and on the remote), commit `61a21d4f243a65cb63a1da728c0dd0dd904fd8cc`. Hosted run 46327936598 (number 535). Downloaded read-only: `hosted_diag_tests_job.log` (the candidate's `tests` job) and `hosted_main523_tests_job.log` (`main` run #523's `tests` job), for the summary and warning comparison.
- Hosted job log (downloaded read-only): `hosted_tests_job.log` (18 `SKIPPED` lines, 0 mentions of `AF_ALG`).
- Diagnostics: `dryrun_out/diag_stub_nonsandbox.txt` (43 passed), `dryrun_out/diag_namespace_sysexe.txt` (14 passed).
- Gate runs: `dryrun_out/gate/` (system interpreter, superseded for the manifest) and `dryrun_out/gate_venv/` (venv interpreter, authoritative).
- Runner scripts: `run_full_suite_dry_offline.sh`, `run_full_ctl.sh`, `install_venv_dry.sh`.
- Earlier reports: `PR86_integration_ancestry_audit_20261126_rev2.md` (current audit), `PR86_integration_ancestry_audit_20261126.md` (superseded), `PR86_stack_integration_dryrun_and_plan_20261128.md` (rev 1 of this document, superseded).
- Independent review of rev 1: attachment `93940cba-attachment.txt` (its claims about the trigger filter were verified against `ci.yml`, the config test and the REST API; see §10.1).
- Second independent review (native stacked PRs, two tracks, B-chain ownership): attachment `5e3fde85`. Its claims were checked against the GitHub documentation linked in §10.1, spec §1 and §16, `tests/core/sandbox/test_allowed_hosts.py`, and this host (§10.2). Disposition table: §12.1.
- Third independent review (current-main integration, B03 vs CI scope, enforcement path): attachment `d6a85892`. Claims checked in rev 4 against the REST API (refs, PR #86, compare, runs for PRs #78, #84, #86), the spec §16 table, the non-shallow scratch clone and the merged workflows. Disposition table: §12.5.
- Rev 4 scratch outputs: `aud_main_side.txt`, `aud_head_side.txt` (changed-file lists, merge-base to `main` and to PR #86 head), `aud_grpB03.txt`, `aud_grpCI.txt` (file lists of the two PR #86 groups), worktree `wt_split_a/` (CI group then B03 group cherry-picked onto `e226660`; tree identical to PR #86's head; local only), `patch_rev4.py`.
- Fourth independent review (rev 5 and the diagnostic integration): attachment `9882e0f3`. Checked in rev 6 against the code (`namespace_backend.py`, `test_allowed_hosts.py`, `test_namespace_backend.py`, the candidate's `ci.yml` ownership step and manifest), the spec (ruled execution order, B03, B04, DG-1, DG-2), the API (candidate vs `main`; open PRs into `main`), and a static import scan. Disposition table: §12.6.
- Rev 6 scratch outputs: `aud_pr_<number>.txt` (files changed by each open PR into `main`), `patch_rev6.py`.
- Rev 7 scratch outputs: `B05_H2_comparative_study_20261130.md` and the experiment tree `b05/` (scripts in `b05/*.sh`, outputs in `b05/out/*.txt`, index in the study's Appendix A); `own/B_chain_packet_ownership_contract_design_20261202.md`, `own/worksheet_classify.py`, `own/pr86_vs_b01base_classification.txt`, `own/stack_side.txt`, `own/main_side_now.txt`; `own/compile311.py` and `py311/subset_311.txt` (Python 3.11 check; venv `py311/v311/`); `patch_rev7.py`. Live checks of 2026-12-02T18:46Z and 2026-12-03T02:33Z were REST calls whose output is not stored.
- Rev 16 scratch outputs (this session's scratchpad, `/tmp/claude-0/-home-claude/35ef644c-cc8b-58f5-aba2-65c2a4b93d25/scratchpad/`, not the scratchpad named above): `ocbrain-handoff-checkout/` (the handoff branch plus fetched refs and commits `f63e9ab` and `1b61b69`), `ocbrain-main/` (a shallow clone of `main` at `5642362`, used for the code greps), `spec_b01base.md` (the specification as stored at `b01-base`), `nsb_b01base.py` and `nsb.diff` (the two `namespace_backend.py` files and their diff), `mt/` and `mt_out.txt` (the `git merge-tree` of 2026-12-10; in that repository `main` is the ref `mainnow`), `live15/` (the 15:28Z refs and REST dumps: `refs15.txt`, `open15.json`, `pr134.json`, `files112.json`, `files115.json`, `files118.json`, `files120.json`, `files121.json`, `files123.json`, `files132.json`, `files134.json`), `pr86.json`, `pr130.json`, `pr114.json`, `openprs_auth.json`, `files114.json`, `files129.json`, `files131.json`, `files133.json` (REST responses, read as data), `rev16/patch_rev16.py` and `rev16/second_pass.py`, `drafts16/` (the three drafts, the two v3 patches, `build_v3.py` and the apply-test work trees), and, in `live15/`, the 2026-12-11 reads (`refs16.txt`, `open16.json`, `cmp_main.json`, `pr133b.json`, `files133b.json`, `pr134b.json`, `pr135.json`, `pr130b.json`, `pr86b.json`; in `mt/` the new `main` is the ref `refs/tmp/main1211`). The probe output itself is in your message and is not stored in a file. The two independent reviews are attachments `6b076b0d` and `c564aa70` and are not stored in the repository.
- Rev 15 scratch outputs: `patch_rev15.py`; `own/spec_patch_draft_20261208_v2.diff` and `own/spec_draft_v2/` (v2; v1 is unchanged); `own/make_spec_patch.py` (v2) and `own/make_spec_patch.py.bak_v1`; `own/dq3_descriptive_items_proposal_20261207.md` (now v2). Live checks at 2026-12-08T07:22Z to 07:24Z were `git fetch`, `git ls-remote` and REST calls whose output is not stored. Your 2026-12-08 answers were appended to the project memory file for this workstream.
- Rev 14 scratch outputs: `patch_rev14.py`; `own/spec_patch_draft_20261207.diff` and `own/spec_draft/`; `own/make_spec_patch.py`; `own/enforcement_draft/`; `own/host_capability_probe.sh` and `own/probe_run_session_container.txt`; `own/dq3_descriptive_items_proposal_20261207.md`; `settings/*.json` (the REST responses); `checkpoints/b03-ci-observe-20261125.bundle`. `pr130_run/` (the hosted log of `tests (3.12)` on PR #130's head). Live checks at 2026-12-07T11:09Z to 11:10Z and at 23:34Z were `git fetch`, `git ls-remote`, `git merge-tree` and REST calls whose output is not stored.
- Rev 13 scratch outputs: `patch_rev13.py`. Live checks at 2026-12-07T00:09Z were `git fetch`, `git ls-remote`, `git merge-tree`, `git diff --stat` and REST calls whose output is not stored. Your T-A1 answer was appended to the project memory file for this workstream.
- Rev 12 scratch outputs: `own/spec_b01base.md` (the specification as stored at `b01-base`, saved by `git show` and read as data), `patch_rev12.py`. Live checks after 17:16Z on 2026-12-06 were `git fetch`, `git ls-remote` and REST calls whose output is not stored.
- Rev 11 scratch outputs: `ctl_run/tests_job.log` and `ctl_run/drift_job.log` (hosted logs of run #554, downloaded and treated as data), `own/compare_failure_sets.py`, `own/ctl554_vs_545_comparison.txt`, `patch_rev11.py`. The push was verified with `git ls-remote`; the run's status came from live REST calls whose output is not stored beyond the logs. Your round-4 answers were appended to the project memory file for this workstream.
- Rev 10 scratch outputs: `patch_rev10.py`. The second attachment is not stored in the scratchpad. REST and `git fetch` checks after 21:00Z on 2026-12-05 were live calls whose output is not stored.
- Rev 9 scratch outputs: `own/run545_failure_signatures.py` and `own/run545_failure_signatures.txt` (signature grouping of the run #545 log), `renexp.*/` (the rename experiment), `own/B_chain_packet_ownership_contract_v1_2_design_20261204.md` (design v1.2), `patch_rev9.py`. REST checks of 2026-12-04T14:20Z, 2026-12-04T20:02Z and 2026-12-05T13:52Z were live calls whose output is not stored.
- Rev 8 scratch outputs: `b05_repo/sandbox-b05-h2-comparative-study.md` (the committed copy), the worktree `wt_b05/` (commit `4eb5ffc`), `b05_run/tests_job.log` and `b05_run/drift_job.log` (hosted logs of run #545, downloaded and treated as data), `own/main_side_now2.txt` (`main`-side file list at `9e50e37`), `patch_rev8.py`. REST checks of 2026-12-03T14:20Z, 2026-12-04T00:31Z and the push verification were live calls whose output is not stored; the pytest totals above come from the saved job log.
- GitHub documentation used for §10.1 (read while preparing rev 3): the changelog entry of 2026-10-06, "About stacked PRs", the stacked pull requests reference, and "Optimizing CI for stacked PRs" (URLs in the §10.1 table).
- Hosted evidence: run 45736208613, `tests` job 139629977884 (summary and A9 lines quoted in §1 and §5).
