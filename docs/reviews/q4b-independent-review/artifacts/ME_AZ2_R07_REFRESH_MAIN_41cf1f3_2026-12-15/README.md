# AZ2 / R07 refreshed on current main `41cf1f3` (2026-12-15)

**Status: EXECUTED in the reviewing session's sandbox. Evidence class: DERIVED (produced by the reviewing session; not independent).
The review disposition stays OPEN, NO PASS.** Nothing here accepts, closes or resolves a finding, changes a register, or implements anything.

- **Authorization:** the owner chose "Refresh AZ2 on current main" in a tapped multi-select answer on 2026-12-15 ("Anything to do next?"). Scope: the same as the 2026-12-09 AZ2 package: the review's own probes for the five HTTP-layer findings (RV-C1, RV-D3, RV-D4, RV-D5, RV-E1(i)) and the control probe, in throw-away trees; no repository file changed; no PR, merge or implementation.
- **Tested:** `main` `41cf1f34509b134d35ddce02ddedb036a8669658` (98 commits after the `5642362` of the 2026-12-09 package), with the review base `2491ae469edd6ef1267a14604c4f8f40d698f7ea` as the control.
- **Procedure:** identical to `ME_AZ2_R07_HTTP_LAYER_MAIN_5642362_2026-12-09`: its scripts, copied unchanged except for the label of the tested commit; the same five original probes (byte-identical copies), the same authentication-only adaptations (`probes/adapted/DIFFS.txt` is identical to that package's), the same virtual environment and pins (`environment/INSTALL_RECORD.txt`).

## Results

| Check | Result |
|---|---|
| `analysis/verify_r07.py` (the same 34 checks, label changed) | **34 of 34 checks passed (expected 34 checks)** (`recorded/VERIFY_R07_OUTPUT.txt`) |
| `analysis/compare_with_az2_5642362.py` (new): every one of the 15 runs against the same run in the 2026-12-09 package | **16 of 16 checks passed (expected 16 checks)** (`recorded/COMPARE_WITH_AZ2_5642362_OUTPUT.txt`) |
| Authentication boundary, control probe on `main` | no token 401, wrong token 401, valid token with a non-local Host 400, valid token with a local Host 200: unchanged from `5642362` |
| Tree integrity after the runs | main: 593 files before, 595 after, 2 added, 0 removed, **0 changed**; baseline: 5 added, 1 changed (the application rewrites the tracked data file `data/context.sqlite`, as in the earlier package) |

**Reading.** After normalising per-run random values, the observed behaviour of the five HTTP-layer findings on `41cf1f3` is identical to `5642362`: with a token and a local Host, RV-C1, RV-D3 (sharing), RV-D4, RV-D5 and RV-E1(i) reproduce exactly as recorded, and the unmodified probes are still refused at the authentication boundary. This held across 98 commits that changed, among other things, `interface/auth.py`, `interface/auth_audit.py`, `interface/headers.py`, `interface/api.py`, the web UI files, the instance-claim code (`core/workflow/instance_guard.py`, `core/workflow/runtime.py`), the EventStream (`core/events/*`), `core/runtime/*`, `core/workers/base.py` and `main.py` (17 files in the HTTP-layer and runtime paths). `core/orchestrator.py` did not change on `main` in that range. It is an observation on one commit in one environment, not a disposition.

**FZ-01 is not on `main`** (PR #146 is open), so RV-E1(i) still reproduces here by design. These probes were not run on the FZ-01 branch; doing so would show the fix and is a possible follow-up outside this package's scope.

## What this does not show

As in the 2026-12-09 package: the LLM calls and the capability adapter are faked as in the repository's fixture (K3 uses the real `ModelRouterAdapter` over a fake router); no real provider, model or embedding model ran; probes I and K use the ASGI test transport (J2 a real uvicorn on localhost); Python 3.12.3 only, CI pins minus the torch/CUDA chain, one CPU, no network to Hugging Face; no load or race testing. Also: only the five findings were probed. The web UI changes, the audit and header changes and the claim and EventStream changes were not themselves tested, and the RV-A/B cancellation and deadline findings were not run. The throw-away API token existed only in the sandbox and appears in no record.

## Process notes

1. An import smoke test was run in the `main` tree before the runner's first manifest, so that manifest lists 593 files, not the 590 extracted; the 3 extra files are untracked runtime files and no tracked file changed (`environment/TREE_SOURCES.txt`).
2. The runner ran once; no execution was discarded.
3. The comparison script's K1 normalisation was simplified after its first passing run (every K label sorts K1; it is scheduling-dependent) and re-run; the recorded output is from the final version.
4. Tamper tests of the comparison script: a flipped RV-E1(i) observation fails D15; a changed control status fails D07; an appended output line fails D13; reordering K1 alone passes, as intended. The 34-check verifier's own false-green tests are recorded in the 2026-12-09 package and its scripts are unchanged.

## Reproduce

Clean `git archive` trees of `2491ae4` and of `main` `41cf1f3`; the environment recipe of the 2026-12-09 package; then `python3 analysis/make_adapted.py <package>`, `bash analysis/run_all.sh <package> <baseline tree> <main tree> <venv python>`, `python3 analysis/verify_r07.py <package> <artifacts directory>` (34 of 34) and `python3 analysis/compare_with_az2_5642362.py <package> <2026-12-09 package> main_41cf1f3` (16 of 16).

## Files

`analysis/` (five scripts), `probes/original`, `probes/adapted` (with `DIFFS.txt`), `probes/new`, `recorded/` (15 runs plus the two verification outputs and the tree-integrity record), `environment/`, `SHA256SUMS.txt`.
