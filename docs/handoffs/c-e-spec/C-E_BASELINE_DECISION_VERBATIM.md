<!-- Preserved VERBATIM from the owner-side decision message that re-froze the C-e baseline. Do not edit. (The HTML entities such as &#x20; are exactly as received.) -->

## **C-e baseline decision: ADOPT**

I recommend re-freezing C-e against the **current&#x20;**`main`, rather than retaining the obsolete `2491ae4` baseline.

Baseline adopted

**Authoritative baseline**

MAIN COMMIT

`cc446f87e72d5f8277da3c293a88ee79a7e872bd`

`.github/workflows/ci.yml` BLOB

`04a996b548540c77f9f418ba47723178de140bb0`

BASELINE REFERENCE

[Current CI workflow on main](https://github.com/1h0lde4/ocbrain-v4.1/blob/cc446f87e72d5f8277da3c293a88ee79a7e872bd/.github/workflows/ci.yml?utm_source=chatgpt.com)

### **1. What I verified**

| Check                      | Result             |
| -------------------------- | ------------------ |
| Current main               | `cc446f8`          |
| Previous frozen baseline   | `2491ae4`          |
| Previous frozen CI blob    | `2016eef`          |
| Current CI blob            | `04a996b`          |
| PR #94                     | Merged November 17 |
| Current CI jobs            | 3                  |
| Current Python test matrix | Python 3.12 only   |
| Allowlist                  | 34 entries         |
| Project Python requirement | `>=3.11`           |

There is an additional useful finding:

**The current workflow blob is identical to the workflow blob at&#x20;**`f9e49dd`**, which is the merge base of your r3 branch.**

I also compared the supporting C-e files between `f9e49dd` and current `main`:

| File                                   | Blob unchanged? |
| -------------------------------------- | --------------- |
| `scripts/ci_test_gate.py`              | Yes             |
| `tests/test_ci_test_gate.py`           | Yes             |
| `D10_KNOWN_ENVIRONMENTAL_FAILURES.txt` | Yes             |
| `requirements.txt`                     | Yes             |
| `pyproject.toml`                       | Yes             |

Therefore, the ten commits that moved main forward did not introduce additional changes to these C-e inputs.

The important CI changes are already incorporated into the new baseline.

### **2. C-e design against the new baseline**

The current workflow has three independent jobs:

1. `drift-and-ownership`
2. `tests`
3. `token-acl-windows`

PR #94 introduced the Windows token ACL verification job. The current workflow also contains newer pinned action revisions.

My decision is to preserve all three existing responsibilities while modifying the test-job architecture.

**Target structure:**

```
CI
│
├── drift-and-ownership
│
├── tests_matrix
│   ├── tests (3.11)
│   └── tests (3.12)
│
├── tests                 [aggregate]
│   └── requires tests_matrix
│       if: always()
│       fails unless matrix result == success
│
└── token-acl-windows
```

The following requirements remain binding:

| Requirement                        | Disposition |
| ---------------------------------- | ----------- |
| Python 3.11 and 3.12 matrix        | Retain      |
| Aggregate job named `tests`        | Retain      |
| `needs: [tests_matrix]`            | Required    |
| `if: always()`                     | Required    |
| Explicit matrix-result validation  | Required    |
| Separate artifacts per interpreter | Required    |
| Existing 34-entry allowlist        | Preserve    |
| Existing pytest exit-code gate     | Preserve    |
| Windows ACL verification           | Preserve    |
| Architecture drift verification    | Preserve    |
| Existing workflow permissions      | Preserve    |
| Branch protection changes          | Prohibited  |

The aggregate job must fail when the matrix fails. Merely adding `if: always()` is insufficient.

### **3. One additional issue discovered**

There is an existing test that the previous C-e design needs to account for.

In `tests/test_ci_test_gate.py`, `_tests_job_steps()` currently retrieves:

```
doc["jobs"]["tests"]["steps"]
```

That assumption becomes invalid when the actual pytest steps move into `tests_matrix` and `tests` becomes the aggregate job.

Consequently, C-e must also update the workflow-wiring tests.

I require additional coverage for:

- Correct matrix configuration.
- Both interpreter versions.
- Unique artifact names.
- Correct aggregate-job dependency.
- Aggregate failure when either matrix leg fails.
- Preservation of the existing pytest gate's fail-closed behaviour.

This is a concrete design integration requirement, not a reason to abandon the accepted architecture.

### **4. Acceptance conditions remain unchanged**

The following evidence remains mandatory before C-e can receive a PASS:

1. Both Python versions execute the complete test suite.
2. Both legs use the same unchanged 34-entry allowlist.
3. Each leg produces independently identifiable test artifacts.
4. The complete Python 3.11 result is available.
5. The intentional-failure experiment demonstrates that the aggregate job becomes red.
6. The restored green run demonstrates successful recovery.

A failing Python 3.11 leg means C-e is not merge-ready.

Merging despite that failure would require a separate owner decision.

No branch-protection modification is included.

### **5. Governance disposition**

| Item                               | Decision                      |
| ---------------------------------- | ----------------------------- |
| Old C-e baseline `2491ae4`         | Superseded                    |
| New C-e baseline `cc446f8`         | Adopted                       |
| CI blob `04a996b`                  | Frozen reference              |
| C-e architecture                   | Previously accepted; retained |
| Newly identified test-wiring issue | Must be addressed in C-e      |
| PRs #92, #77, #30                  | Remain deferred               |
| PR #94                             | Already merged; incorporated  |
| C-b v2.5                           | Independent remaining work    |
| Cancellation implementation        | Not authorized                |

I also verified that your r3 branch is remotely present at exactly `016720ff788f9424891d2e6b2df8527f76e98fbb`. No merge, rebase, push, or branch modification was performed.

## **Final disposition**

C-e baseline blocker resolved

The new baseline is:

```
main:
cc446f87e72d5f8277da3c293a88ee79a7e872bd

.github/workflows/ci.yml:
04a996b548540c77f9f418ba47723178de140bb0
```

**C-e can now use this baseline for its revised implementation specification.** The old workflow assumptions must not be carried forward blindly.

This decision does not itself authorize implementation, branch creation, PR creation, or merging. A separate explicit authorization remains necessary.

The next appropriate deliverable is a revised, self-contained C-e execution specification against this exact baseline, including the newly discovered workflow-wiring test requirement.
