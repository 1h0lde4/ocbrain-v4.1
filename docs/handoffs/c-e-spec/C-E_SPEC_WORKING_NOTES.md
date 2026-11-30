# C-e execution specification — WORKING NOTES (not the specification)

Status: investigation notes toward the **revised, self-contained C-e execution specification** that the owner named as the next deliverable
(see `C-E_BASELINE_DECISION_VERBATIM.md`). **Nothing here authorizes implementation, a branch, a PR, a workflow edit or a merge.** The specification itself has **not** been written.

## 1. Owner-frozen baseline (authority = commit + blob identity)

- `main` = `cc446f87e72d5f8277da3c293a88ee79a7e872bd`
- `.github/workflows/ci.yml` blob = `04a996b548540c77f9f418ba47723178de140bb0`

## 2. Independently verified (class: Source)

- At the time these notes were written (sandbox clock 2026-11-30T00:02:31Z), `origin/main` and the `ci.yml` blob were: EQUAL to the owner-frozen baseline.
- Supporting blobs on that main: `scripts/ci_test_gate.py` `934251744567`, `tests/test_ci_test_gate.py` `4ebde72d2270`, `docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt` `e53d36ef0bfa` (34 entries), `requirements.txt` `b9785ae358d8`, `pyproject.toml` `087be960b4eb` (recorded from the earlier check this session; re-verify).
- Current `ci.yml` anchors: `permissions: contents: read` at l.9-10; `jobs:` at l.12 (`drift-and-ownership` l.13, **`tests` l.63**, `token-acl-windows` l.117); all three jobs pin `actions/checkout@3d3c42e5… # v7.0.1`, `actions/setup-python@6d4fd22b… # v7.1.0`, `actions/upload-artifact@cf430e03… # v7.0.2`; the `tests` job runs `runs-on: ubuntu-latest`, `python-version: '3.12'` (l.72), uploads artifact **`name: pytest-output`** (l.100) and ends with the gate step `python3 scripts/ci_test_gate.py … --allowlist docs/architecture/D10_KNOWN_ENVIRONMENTAL_FAILURES.txt` (l.112-115); `token-acl-windows` is `windows-latest`, `timeout-minutes: 10`.
- `tests/test_ci_test_gate.py`: `WORKFLOW = ROOT/".github"/"workflows"/"ci.yml"` (l.33); `_tests_job_steps()` (l.213) reads `jobs.tests.steps`; the workflow-wiring tests using it are `test_workflow_steps_end_to_end` (l.278), `test_workflow_listed_failure_is_tolerated_only_with_exit_code_1` (l.283), `test_workflow_step_one_is_required` (l.294), `test_workflow_does_not_discard_pytest_exit_code` (l.299). They will break when the pytest steps move into `tests_matrix` — C-e must update them (owner requirement §3).
- Python test environment on `main` today: **3.12 only**; the project requires `>=3.11`.

## 3. Discrepancies and unverified items to surface to the owner

1. **The deferred action-pin PRs' content is already on `main`.** `main`'s three action pins equal the pins in PR #30's head `ci.yml` (PRs #77/#92 are subsets), so those PRs' `ci.yml` changes have effectively landed. The owner's table says "PRs #92, #77, #30 — remain deferred". Whether those PRs are still open/superseded could not be read (GitHub API rate-limited). Ask the owner to confirm/record them as superseded for `ci.yml`.
2. **Branch protection is unverified.** `KNOWN_ISSUES.md` DEBT-033 and the packet-G notes disagree on whether `main` is protected and which checks are required (`tests`, `drift-and-ownership` are documented as required in packet G). The C-e design keeps the required-check name `tests` by making the aggregate job `tests`; no branch-protection change is included (owner decision).
3. A run of the existing wiring tests against an *edited* workflow (simulation in a throwaway copy) was **not completed**; the expected breakage of the four tests above is by reading, not yet demonstrated.
4. Full Python 3.11 test-suite viability under the 34-entry allowlist is **unknown** (no 3.11 CI leg exists; the sandbox lacks the CI's heavy dependencies).

## 4. Planned workflow edit (DESIGN, not applied anywhere)

Rename job `tests` (l.63) to `tests_matrix`; give it a name, strategy and per-leg artifact; add a new aggregate job `tests` after it. `drift-and-ownership` and `token-acl-windows` stay byte-for-byte unchanged (they are not part of the matrix).

```yaml
  tests_matrix:
    name: tests (${{ matrix.python-version }})
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ['3.11', '3.12']
    steps:
      # ... existing steps unchanged except:
      #   setup-python:    with: python-version: ${{ matrix.python-version }}   (was '3.12', l.72)  [cache: 'pip' unchanged]
      #   upload-artifact: with: name: pytest-output-${{ matrix.python-version }}   (was pytest-output, l.100)
      # the gate step (ci_test_gate.py + the unchanged D10 allowlist) stays in each leg.

  tests:                      # AGGREGATE - keeps the required-check name
    name: tests
    needs: [tests_matrix]
    if: ${{ always() }}
    runs-on: ubuntu-latest
    steps:
      - name: Require every Python test leg to succeed
        env:
          MATRIX_RESULT: ${{ needs.tests_matrix.result }}
        run: |
          if [ "$MATRIX_RESULT" != "success" ]; then
            echo "::error::Python test matrix did not succeed: $MATRIX_RESULT"
            exit 1
          fi
```

Binding (owner): matrix 3.11 + 3.12; aggregate named `tests` with `needs: [tests_matrix]`, `if: always()` and explicit result validation; per-interpreter artifacts; unchanged 34-entry allowlist and fail-closed exit-code gate; Windows ACL job and drift job preserved; top-level permissions unchanged; **no branch-protection change**. Design detail: the aggregate step runs on its own runner (no checkout needed); a skipped or cancelled matrix result also fails the aggregate (the result must be exactly `success`).

## 5. Test-wiring work C-e must include (owner §3)

- Repoint `_tests_job_steps()` to `jobs.tests_matrix.steps`; keep the four existing workflow-wiring tests meaningful (same assertions about the gate, the unchanged allowlist path and the pytest exit-code handling).
- New coverage: matrix is exactly `['3.11','3.12']` with `fail-fast: false`; both interpreters reach the setup step; artifact names are unique per leg; aggregate job id/name `tests`, `needs == ['tests_matrix']`, condition contains `always()`; the aggregate script fails for `failure`, `cancelled`, `skipped` and passes only for `success` (a dynamic test of the shell fragment is preferred over string matching); `drift-and-ownership` and `token-acl-windows` jobs unchanged; permissions unchanged; the gate invocation and allowlist path unchanged (fail-closed behaviour preserved).

## 6. Evidence plan (owner §4; all mandatory before any PASS)

1. Both Python versions execute the complete suite. 2. Same unchanged allowlist in both legs. 3. Independently identifiable artifacts per leg. 4. A complete Python 3.11 result. 5. **Intentional-failure experiment on the PR branch (never on `main`)** showing the aggregate job red (e.g. a temporary commit that makes one leg fail), **keeping that run**, followed by 6. the **restored green run on the final head**. A red 3.11 leg means C-e is not merge-ready; merging red needs a separate owner decision.

## 7. Not done

The revised self-contained C-e execution specification (stage-gate fields: objective, purpose, dependencies, allowed/out-of-scope, expected files, tests, acceptance, invariants, evidence, exit criteria, owner-intervention conditions), the edited-workflow simulation, and any confirmation of PR #92/#77/#30 state or branch protection.
