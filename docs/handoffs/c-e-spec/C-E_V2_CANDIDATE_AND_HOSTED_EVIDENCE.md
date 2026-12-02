# C-e v2 — corrected candidate (independent completion receipts) and hosted evidence

Status: **MERGED** (squash, owner-approved) into `main` as `e08f77e8f138f50d265a74ed4cc0157ad4cc2102` on 2026-12-02; VERIFIED local + hosted on PR #122 and by the post-merge CI run on `main` (section 9). The merge is the owner's decision ("You can merge"); residual evidence gaps (section 7) were accepted with it.

Governing inputs: `C-E_BASELINE_DECISION_VERBATIM.md` (re-freeze) and `C-E_V2_CORRECTIVE_ASSIGNMENT_VERBATIM.md` (this assignment). Evidence tags: [FACT] observed directly, [API] read from the GitHub API, [INFER] inferred from a passing step.

## 1. Root cause
The v1 aggregate trusted `needs.tests_matrix.result` alone. A reported (not independently verified by this session) hosted anomaly — a leg cancelled before a runner was acquired while the matrix result still reads `success` — would let a green `tests` check pass with an interpreter missing.

## 2. Corrected design (as implemented)
- Job `tests_matrix` (name `tests (${{ matrix.python-version }})`, `fail-fast: false`, matrix `['3.11', '3.12']`), job outputs `python_311_result` / `python_312_result` mapped from step `record_result`.
- Steps `run_suite` and `exit_code_gate` get ids only; their content is unchanged. Last step `record_result` (`if: ${{ always() }}`) emits exactly ONE receipt for its own interpreter: `success` iff `job.status == success` AND the suite step's `outcome` is `success` or `failure` (skipped/cancelled/empty never counts) AND the existing gate step's `outcome` is `success`. It reads `outcome`, never `conclusion`. Unexpected Python version: no receipt, step fails.
- Aggregate job `tests` (name `tests`, `needs: [tests_matrix]`, `if: ${{ always() }}`), one step, env `MATRIX_RESULT`, `PYTHON_311_RESULT`, `PYTHON_312_RESULT`; fails unless all three equal `success` exactly; no `if`, no `continue-on-error`.
- Changed files: `.github/workflows/ci.yml` (only baseline lines 63–117; 3 lines replaced, 79 added) and `tests/test_ci_test_gate.py` (the pytest+gate lookups repointed to `jobs.tests_matrix`; `_job_is_red` split into `_run_real_steps` + an unchanged-semantics wrapper; 67 new tests). Patch: `c-e-v2-candidate.patch` in this directory (sha256 `156288e5ea01e1090aa075d80b30a7b63acc5fd3b0a7761a30e67e27ca1d3c90`).
- Resulting blobs: `ci.yml` `eca71c50abb3edffd007792bbfa03ce295c45057`, `tests/test_ci_test_gate.py` `9413c6330049bb68242dbe8bbb38a00be79615c3`.

## 3. Baseline (re-verified 2026-12-01, fresh clone)
`main` `cc446f87e72d5f8277da3c293a88ee79a7e872bd`, tree `95cca5153aa531a30ad3a3eb96ae7ed2cac1e1f3`; `r3` `f9449ae0b014c4e3fa1b3c2568fe182e3c04671d`. Blobs: `ci.yml` `04a996b548540c77f9f418ba47723178de140bb0`, `scripts/ci_test_gate.py` `934251744567965d5b4c7919d39bf8554fddaee5`, `tests/test_ci_test_gate.py` `4ebde72d22704ca4fefd111bbd7662459f93430d`, allowlist `e53d36ef0bfaabfd6dc3869c9493e77a1464b182` (34 entries), `requirements.txt` `b9785ae358d8a8af0cf90dc252468c7f28b1c5fa`, `pyproject.toml` `087be960b4eb715bb1a600e0432307c58acd1f8c`. #92 `2b1bfc2`, #77 `94d1150`, #30 `f3215a6`, #94 `ce5c3f8` are MERGED (merge commits on `main`, [FACT]; the earlier "remain deferred" table row is stale). #32 and #33 OPEN [API] (re-read during the E-runs; no merge in `main` history).

## 4. Local evidence (scratch; Python 3.11.15 and 3.12.3)
- Wiring tests: **134 passed on 3.11 and 3.12** (67 baseline tests retained — every baseline test id passes — plus 67 new). The unmodified baseline test file against the new workflow: 12 failed / 55 passed (why the repoint is required).
- Mutations against the workflow, all turning tests red on both interpreters: original 11 (re-expressed for the new text) **11/11**, additional 12 required by the assignment **12/12**, extra 13 (gate/suite `continue-on-error`, `conclusion` instead of `outcome`, recorder ignoring `job.status`, both receipts emitted, swapped mappings, gate skipped on 3.11, partial suite, third matrix leg, swapped aggregate env, cancelled suite counted as executed, conditionally skipped legs, recorder not last) **13/13**.
- Recorder and aggregate behaviour exercised by running the workflow's own bash fragments with simulated inputs (14 recorder cases x 2 interpreters, 16 aggregate cases, a two-leg merge model in both finish orders, and 10 end-to-end scenarios running the real suite+gate steps with a fake pytest, incl. a real allowlisted failure at exit code 1 that the receipt must NOT override). **The two-leg model is a model of the documented merge semantics, not GitHub.**
- `actionlint` 1.7.12: clean on baseline and candidate; a negative control (reference to a nonexistent job output) is flagged.
- Gate script, allowlist, requirements, pyproject: byte-identical to the frozen blobs. Diff confinement: every change inside baseline lines 63–117; lines 1–62, the drift job and everything from the Windows job on are byte-identical.

## 5. Hosted evidence — draft PR #122 (`ci/c-e-matrix-completion-receipts-dec2026` -> `main`)
Commits: candidate `54cfb665a3db8a1515a6a18a9e8cb55699d6e2f2` (tree `813e02ad671d21595f575558b85b6cc816882213` = **pre-experiment tree**); temporary E5 commit `abc748fae800ce4a4addce0ad1223e33458a2d04`; revert `c5d8a71260526f570fa193096c340680c3a1e4eb` (**final head; tree `813e02ad671d21595f575558b85b6cc816882213` — identical to the pre-experiment tree**, [FACT] by `git rev-parse`). History was not rewritten. PR opened as DRAFT.

**E3/E4 — first run, head `54cfb665`, CI run `46773344765` (event `pull_request`) — all jobs success** [API]
- `tests (3.12)` job `143092315569`: Install deps 89 s, **Run test suite 191 s**, Gate success, Record receipt success.
- `tests (3.11)` job `143092315813`: Install deps 99 s (3.11 installs cleanly), **Run test suite 183 s**, Gate success, Record receipt success.
- Aggregate `tests` job `143095134538`: success. Because its single step exits 0 only when `MATRIX_RESULT`, `PYTHON_311_RESULT` and `PYTHON_312_RESULT` are exactly `success`, both receipts were `success` [INFER]. Artifacts `pytest-output-3.11` (1402 B), `pytest-output-3.12` (1403 B), `drift-report`.

**E5 — intentional failure, head `abc748fa`, CI run `46774377946`** [API]
- Temporary `tests/test_c_e_intentional_failure_py311.py` (assertion fails only when `sys.version_info[:2] == (3, 11)`; not in the allowlist; allowlist untouched).
- `tests (3.11)` job `143095899155`: **failure** (Gate step failed; Record receipt step still ran and succeeded — `always()` works).
- `tests (3.12)` job `143095899162`: **success**.
- Aggregate `tests` job `143099133957`: **failure**; its annotations read: "Python 3.11 completion receipt is 'failure', expected 'success'" and "tests_matrix result is 'failure', expected 'success'". There is **no** annotation for 3.12, so the 3.12 receipt equalled `success` — i.e. a populated receipt survived the later-finishing 3.11 leg, which also declares an (empty) `python_312_result` output. This is hosted confirmation of the "empty outputs do not overwrite populated ones" premise for this ordering (3.12 finished first). The failed 3.11 leg's receipt WAS published as `failure` (absent would also have been acceptable).
- drift and Windows jobs were unaffected (success).

**E6 — restored, final head `c5d8a712`, CI run `46775460153`** [API]
- `tests (3.12)` `143099622321` success; `tests (3.11)` `143099622868` success; aggregate `tests` `143102547282` success; `drift-and-ownership`, `token-acl-windows`, CodeQL jobs success.
- Check-runs on the exact final head include `tests` (github-actions) and `drift-and-ownership`, both success — the two contexts branch protection requires. PR `mergeable_state` = `clean` (draft).
- All failed-experiment evidence retained (run `46774377946` and commit `abc748fa` remain).

## 6. Branch protection (read via API with the repository token, 2026-12-01)
`main` is protected; required status checks: `tests` and `drift-and-ownership` (`strict: true`, i.e. the branch must be up to date with `main` before merging). This resolves the earlier "unverified" item: the aggregate keeps the required name `tests`, so no settings change is needed. New checks `tests (3.11)` / `tests (3.12)` appear but are not required.

## 7. Limits and unresolved items
- **Raw logs and artifact contents could not be read:** the job-log/artifact redirect host (`*.blob.core.windows.net`) is outside the sandbox network allowlist. Pytest summary counts for the hosted runs are therefore NOT recorded; evidence is step conclusions, durations, check-runs, annotations and artifact names/sizes. The receipt values for E3/E6 are inferred from the aggregate step passing; the 3.11 receipt value for E5 is read directly from annotations. The owner can open the runs in the UI or allow that host.
- Not exercised hosted: a failure injected into 3.12 only; the reported "leg cancelled before runner acquisition" anomaly itself (cannot be triggered deliberately); aggregate behaviour when a leg is cancelled.
- Python 3.11: dependencies installed and the full suite passed the gate in the hosted runs; no 3.11-specific failure, native crash or exit 132 was indicated by the step conclusions of the three runs. The E5 3.11 failure is attributed to the intentional test (the only change in that commit; E6, which removes only it, is green), but the log could not be read to confirm the failing test id.
- `strict: true` means the PR must be brought up to date with `main` if `main` moves before any merge.
- Whether "Ready for review"/merge happens is the owner's decision; nothing was merged, and no setting, `main`, other PR (#32, #33, #76, #81, #107) or the allowlist was touched.

## 8. Handling notes
- The push credential came from the owner's preferences field; it was used transiently through a one-off `http.extraheader` (never written to `.git/config`; verified after each push) and is not reproduced anywhere in the repository. It sits in plaintext in the preferences field — **rotate it**.
- One slip, harmless: the first commit attempt forgot `git add`, so the PR branch briefly pointed at `main`'s own commit (`cc446f8`) before the real commit was pushed (fast-forward).

## 9. Merge (version 5)
- Owner approval: "You can merge" (after an independent review was pasted; its claims were re-verified read-only first: ahead 3 / behind 0, three unsigned commits with `required_signatures: false`, no rulesets, required reviews or CODEOWNERS, `enforce_admins: true`, squash allowed).
- Actions: PR retitled and its body rewritten (evidence complete; the do-not-merge text removed), marked ready, **squash-merged** pinned to head `c5d8a71260526f570fa193096c340680c3a1e4eb` with an explicit commit message (the E5 experiment commit `abc748fa` and its revert stay in the PR history only).
- Result [FACT, `git`]: `main` = `e08f77e8f138f50d265a74ed4cc0157ad4cc2102`, parent `cc446f87e72d5f8277da3c293a88ee79a7e872bd`, tree `813e02ad671d21595f575558b85b6cc816882213` (identical to the PR's final tree); changed files `.github/workflows/ci.yml` (`eca71c50…`) and `tests/test_ci_test_gate.py` (`9413c633…`) only; gate, allowlist, requirements and pyproject blobs unchanged.
- Post-merge CI [API]: push-triggered run `46868405540` on `e08f77e8…` — `tests (3.11)`, `tests (3.12)`, aggregate `tests`, `drift-and-ownership`, `token-acl-windows` all success.
- Not done (by design): branch `ci/c-e-matrix-completion-receipts-dec2026` not deleted; no setting, ruleset, branch protection or other PR touched. The token still needs rotating.
