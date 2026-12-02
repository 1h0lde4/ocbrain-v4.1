# C-e corrective assignment — verbatim (owner text, preserved unchanged)

Preserved by the executing session on 2026-12-01 (sandbox clock) as the operative requirements for the C-e v2 candidate. The text between the fences is the owner's assignment; nothing in it was edited, summarised or re-worded. The quotation marks are as received.

```text
C-e corrective implementation — independent matrix completion receipts

Priority: HIGH

Objective: Correct the C-e implementation so that GitHub's single required check "tests" can become green only when Python 3.11 and Python 3.12 have independently executed the full test suite and satisfied the existing exit-code gate.

1. Root cause

The proposed aggregate currently relies on:

"needs.tests_matrix.result"

A GitHub Community report dated October 30, 2026 describes a matrix leg cancelled before runner acquisition while the aggregate nevertheless received a successful matrix result.

This is a reported GitHub Actions behavior, not an officially confirmed general defect.

Nevertheless, the design must protect against this scenario.

Required guarantee:

A green aggregate requires:

1. Matrix result exactly "success".
2. Python 3.11 completion receipt exactly "success".
3. Python 3.12 completion receipt exactly "success".

An absent, empty, failed, cancelled, skipped or unexpected receipt must result in a red aggregate.

2. Frozen baseline and authorization

Before editing, reverify:

- Main: "cc446f87…"
- "ci.yml": "04a996b5…"
- "ci_test_gate.py": "934251744567"
- "test_ci_test_gate.py": "4ebde72d2270"
- Allowlist: "e53d36ef0bfa"
- "requirements.txt": "b9785ae358d8"
- "pyproject.toml": "087be960b4eb"
- "r3": "f9449ae"

Resolve complete Git object IDs and record the baseline tree SHA.

Stop if any object differs.

Disposition corrections:

- #92 MERGED — "2b1bfc2"
- #77 MERGED — "94d1150"
- #30 MERGED — "f3215a6"
- #94 MERGED — "ce5c3f8"

#32 and #33 must remain unmerged during C-e.

Execution restrictions:

- Work only in a disposable scratch copy.
- Do not modify the live repository checkout.
- Do not create branches or commits.
- Do not push or open PRs.
- Do not use credentials.
- Do not change repository settings.
- Do not merge anything.

The task is to produce a corrected candidate and evidence for independent owner review.

3. Required technical correction

Keep the existing matrix-plus-aggregate architecture.

Use GitHub Actions' documented matrix-job output mechanism.

A. Independent completion receipts

Define two distinct job outputs:

- "python_311_result"
- "python_312_result"

Map them to the completion-recording step's respective outputs.

Each matrix execution must publish only the output corresponding to its own Python version.

For example, the job-level output mapping should follow this structure:

outputs:
  python_311_result: ${{ steps.record_result.outputs.python_311_result }}
  python_312_result: ${{ steps.record_result.outputs.python_312_result }}

The completion step should dynamically emit exactly one version-specific output.

The other output must remain empty.

Use unique static output names, not a shared result key.

This is important because GitHub does not guarantee matrix execution order. Empty outputs are not set and do not overwrite populated outputs from other matrix executions.

B. Completion recorder

Add an identified final result-recording step.

Place it after the existing test, exit-code-gate and artifact-handling steps.

Use:

"if: ${{ always() }}"

The recorder must inspect:

- Actual "job.status".
- Actual outcome of the full-suite invocation.
- Actual outcome of the existing exit-code gate.
- Exact matrix Python version.

Critical preservation requirement:

Do not interpret a nonzero raw pytest outcome independently of the existing gate.

The existing exit-code gate and allowlist remain authoritative for determining whether the test result is accepted.

The recorder must:

1. Establish that the full-suite invocation actually executed.
2. Reject a skipped or cancelled invocation.
3. Establish that the existing exit-code gate actually executed.
4. Require the gate's actual "outcome" to equal "success".
5. Require "job.status" to equal "success".
6. Emit "success" only when all applicable existing acceptance conditions are satisfied.
7. Otherwise emit a non-success value or leave the receipt absent.

Where the existing workflow intentionally allows pytest to return nonzero so the existing gate can evaluate the exit-code file, preserve that mechanism.

Do not introduce a separate raw pytest-success requirement that invalidates an outcome explicitly accepted by the existing gate.

Use the pre-"continue-on-error" "outcome" where necessary to prevent a tolerated gate failure from being reported as success.

Do not use the gate's post-"continue-on-error" conclusion as sufficient evidence.

Do not change the existing gate implementation.

C. Aggregate job

Retain:

name: tests
needs: [tests_matrix]
if: ${{ always() }}

Pass three values into the aggregate:

MATRIX_RESULT
PYTHON_311_RESULT
PYTHON_312_RESULT

All three must equal "success" exactly.

The aggregate must reject:

- Empty outputs.
- Missing outputs.
- Unexpected strings.
- Failure.
- Cancellation.
- Skipped execution.

Use an explicit Bash gate.

Do not add failure tolerance, "continue-on-error", or conditional skipping to the aggregate gate.

The aggregate must never rely exclusively on the matrix-level result.

4. Preserve existing project behavior

Allowed modified files:

1. ".github/workflows/ci.yml"
2. "tests/test_ci_test_gate.py"

Preserve:

- Python matrix: "['3.11', '3.12']".
- "fail-fast: false".
- Existing setup-python behavior.
- Existing pip cache.
- Unique per-version artifacts.
- Full-suite invocation: "pytest tests/ -q --tb=short".
- Existing exit-code gate.
- Existing allowlist path and contents.
- Existing permissions.
- Existing triggers.
- Existing drift job.
- Existing Windows job.
- Aggregate check name "tests".

No changes to:

- "ci_test_gate.py".
- Allowlist.
- Requirements.
- "pyproject.toml".
- Drift job.
- Windows job.
- Permissions.
- Triggers.
- Action pins.
- Branch protection.
- Cancellation code.
- #76, #81 or #107.

All workflow changes must remain within the original C-e workflow region, baseline lines 63–117.

If this cannot be achieved without changing excluded files or regions, stop and report the conflict.

5. Required tests

Retain all existing wiring tests and the original 11 mutation tests.

Add structural tests for:

- Both job outputs.
- Correct output-to-step mappings.
- Correct Python-version-to-output mapping.
- Exactly one output emitted per matrix execution.
- Completion recorder uses "always()".
- Completion recorder inspects actual job status.
- Completion recorder establishes that the full-suite invocation executed.
- Completion recorder checks the existing gate's actual outcome.
- Aggregate consumes all three values.
- Missing outputs cannot produce a successful aggregate.
- No job-level failure tolerance.

Completion-recorder behavior

Test at least:

Job status| Test invocation| Existing gate| Expected receipt
success| success| success| success
success| failure| success| Follow existing gate policy; do not override an accepted result
failure| failure| success| Non-success
success| skipped| success| Non-success
success| cancelled| success| Non-success
success| success| failure| Non-success
cancelled| cancelled| cancelled| Non-success

If the baseline allowlist accepts a specific nonzero pytest result, test that exact permitted scenario without modifying the allowlist.

Aggregate behavior

Matrix| Python 3.11| Python 3.12| Expected
success| success| success| PASS
failure| success| success| FAIL
cancelled| success| success| FAIL
success| failure| success| FAIL
success| success| failure| FAIL
success| empty| success| FAIL
success| success| empty| FAIL
success| cancelled| success| FAIL
success| skipped| success| FAIL
success| unexpected| success| FAIL

Additional mutations

Every mutation must make the appropriate wiring tests fail:

1. Remove Python 3.11 receipt.
2. Remove Python 3.12 receipt.
3. Swap output mappings.
4. Reintroduce shared output names.
5. Hard-code recorder success.
6. Remove recorder "always()".
7. Remove the full-suite execution check.
8. Remove the existing gate outcome check.
9. Make the aggregate inspect only the matrix result.
10. Make the aggregate tolerate a failed receipt.
11. Conditionally skip the aggregate gate.
12. Introduce job-level "continue-on-error".

The tests must also reject a configuration that allows the existing exit-code gate to fail without causing the matrix job to fail.

Do not prohibit legitimate artifact-handling steps or alter existing gate semantics.

6. Verification

Run the wiring tests on Python 3.11 and 3.12.

Verify:

- All existing tests remain green.
- New tests pass on both versions.
- Every mutation produces the expected failure.
- YAML parses correctly.
- Job names and matrix values are exact.
- Output mappings are correct.
- Missing receipts produce a red aggregate.
- Existing gate and allowlist behavior is preserved.
- No excluded files changed.

Local testing must simulate aggregate inputs and recorder decisions. Do not claim that local tests reproduce GitHub's actual matrix aggregation.

7. Hosted-CI evidence limitations

Separate locally demonstrable evidence from hosted GitHub evidence.

Local evidence:

- Output-generation logic.
- Correct version mapping.
- Aggregate gate behavior.
- Missing-receipt rejection.
- Recorder behavior.
- Mutation resistance.
- Scope confinement.
- Existing gate preservation.

Requires separately authorized real PR execution:

- Actual matrix output aggregation.
- Actual output behavior after a failed matrix leg.
- Actual aggregate behavior in GitHub.
- Full-suite execution on both interpreters.
- Intentional 3.11-only failure.
- Final green run after restoration.

E5 requirements

Use an intentional Python 3.11-only failure that is not covered by the existing allowlist.

Do not modify the allowlist to produce the failure.

Expected:

- Python 3.11 job fails.
- Python 3.12 job succeeds.
- Python 3.12 successful receipt is observable.
- Python 3.11 receipt is either explicitly non-success or absent.
- Aggregate "tests" fails.

Do not require the failed leg's output to be available if GitHub does not publish it. Missing is an acceptable fail-closed result.

Use an actual PR workflow run, not solely "workflow_dispatch".

E6 requirements

Restore the exact original test tree.

Record and compare the pre-experiment and final tree SHAs.

The final hosted run must establish:

- Both successful interpreter receipts.
- Successful matrix result.
- Green aggregate.
- Exact final PR head SHA.

Retain all failed experiment evidence.

Do not rewrite history or erase the failed run.

8. Stop conditions

Stop and report if:

- Any frozen baseline object moves.
- #32 or #33 becomes merged.
- Python 3.11 dependency installation fails.
- A genuine Python 3.11 compatibility failure appears.
- Native crash or ChromaDB exit 132 recurs.
- The receipt mechanism requires excluded files or permissions.
- Existing gate behavior cannot be preserved.
- Hosted behavior cannot be demonstrated.

Never widen the allowlist, change dependencies, suppress failures or retry merely to obtain green.

9. Deliverables

Return:

1. Root-cause description.
2. Corrected C-e specification.
3. Scratch-only workflow diff.
4. Scratch-only test diff.
5. Complete baseline verification.
6. Original mutation results.
7. Additional mutation results.
8. Python 3.11 and 3.12 test results.
9. Existing gate and allowlist preservation evidence.
10. Diff-confinement evidence.
11. Unresolved hosted-CI evidence gaps.
12. Final verdict: PASS or NOT PASS for the locally verifiable candidate.

Do not declare C-e accepted.

Do not create a branch, commit, PR or push.

Final acceptance principle:

The check named "tests" can be green only when both required Python versions independently executed the full intended test suite, satisfied the existing exit-code gate, and produced their own successful completion receipts.

A green matrix summary without independent evidence for both interpreter legs is insufficient.
```

## Follow-up instruction (verbatim, spelling as received)

> Ylu vave authorization to do the necessary to finish work

This was received after the local deliverables were returned. It does not state its scope; the executing session interpreted it as authorization to (a) push the verified candidate to a work branch, (b) open a **draft** PR, (c) gather the hosted evidence E3–E6 the assignment says needs "separately authorized real PR execution", and (d) record the result on this handoff branch — and **not** as authorization to merge, to change `main`, branch protection or any repository setting, or to touch other PRs. If the owner intended a wider or narrower scope, that overrides this interpretation.
