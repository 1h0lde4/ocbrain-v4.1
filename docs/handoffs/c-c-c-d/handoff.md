# Session Handoff - checkpoint 2 (stage C-d implemented)

Everything below the "Previous checkpoint" heading is history. Where it disagrees with this section, this section wins.

## Update after checkpoint 2 (wins over the text below)
At the owner's instruction ("merge the latest `main` into the work branch and retitle PR #148 to cover C-c and C-d"), `main` `66a6b77` was merged into the work branch: head `d4d2465`, pushed, full CI green on 3.11 and 3.12. PR #148 is retitled and redescribed as C-c + C-d; still draft, on hold, not merged into `main`. Next steps 1-2 and the retitle in step 3 are done; independent review, project state docs and the landing decision remain.

## Original starting prompt (verbatim)
> Resume stage C-d. Read docs/handoffs/c-c-c-d/handoff.md and C-D_IMPLEMENTATION_NOTES.md on branch study/cancellation-contract-final-gap-oct2026-r3, verify the repo state against them, and continue from next step 1. C-c is done; C-d is authorized per the study's recommendations. Do not merge anything without my explicit instruction.

## Later user messages
"Continue" (several), and "token still works" after a sandbox credential error stopped the session for a while. Standing: never merge a PR or into main without explicit instruction.

## Git checkpoint
- Work branch `feat/c-c-c-d-native-cancellation-dec2026`, head `c50c41d` (pushed, remote verified). Draft PR #148 now carries C-c **and** C-d; its title still says C-c only.
- `main` = `66a6b77`, ahead of the branch (the branch holds `main` as of `6ffe057`). Trial merge at `30f7de4` was clean and the new commits touch no C-d file. Not re-merged.
- Nothing was merged into `main`. Draft PR #131 (C-b) still lands with C-d.

## Requirement ledger
| Item | Status | Evidence |
|---|---|---|
| Re-merge main into the work branch (step 1) | DONE at 6ffe057 | 93bbf1a |
| C-c baseline-fail + mutation check | VERIFIED | 7/9 fail pre-C-c; 11/11 caught, 3.11 and 3.12 |
| C-d single finalizer, monotonic graph, counters | VERIFIED | tests/test_workflow_cancellation.py (50) |
| Registry completion signal, SSE termination T-E3a-c | VERIFIED (ASGI transport, not a real Uvicorn socket) | same file |
| CD-5 retention + shutdown policy S2 | VERIFIED | same file, incl. real-process hang/no-hang pair |
| T-R2/3/7-15, T-G4, T-B25, T-V1 | VERIFIED | same file |
| T-G1, T-G2 | covered by C-b tests (not re-mapped one by one) | tests/test_watchdog_supervised_stop.py |
| T-R4-R6, T-G5-G8 (token/cause semantics) | DEFERRED (C-g) | study |
| C-d mutation check | VERIFIED | 17/17 caught, 3.11 and 3.12; (l) is caught as a TIMEOUT, not an assertion |

## Decisions made during implementation (owner may overrule)
- `execution.cancelled.cause = "unattributed"`: a native Task.cancel() carries no typed cause (typed cause is D-03, C-g).
- A decided COMPLETED/FAILED outcome is kept; its missing terminal events are published with `cancelled: true`.
- PENDING and BLOCKED nodes are not relabelled. No checkpoint is written on cancel.
- `main.py` keeps its CRLF endings (notes: preserve), although the standing repo preference is LF for edited files.
- Forced termination at shutdown uses exit code 1 after flushing config and state.

## Failed attempts / pitfalls
- `pytest tests/test_main_shutdown_e2e.py` cannot pass in this sandbox: startup needs huggingface.co (blocked), also in HF offline mode. Run it in CI. Running it together with other suites exceeds the 300 s tool limit.
- `pkill -f <path>` from the tool shell matches and kills the shell itself.
- A watchdog child that has not started yet is cancelled without running; T-B25 lets it start first.

## Verification
- Local, both interpreters: the C-d file 50 passed. Related suites before CD-5: only the 6 `test_audit_fixes` failures from a missing chromadb (also present without the change).
- CI (full suite, both versions) green at ecc8b63 and 30f7de4; at c50c41d 3.12 green, 3.11 was still running when this was written.

## Known limitations
- A cancel that lands during the append of a terminal event can yield that event twice (at-least-once).
- Job logs were not readable from the sandbox; CI evidence is the job conclusion plus the fact that neither C-d test file is on the known-failure list.

## Next steps
1. Confirm CI 3.11 at `c50c41d`.
2. With the owner's say-so: re-merge `main` into the work branch.
3. Independent review of the C-d diff (not done), retitle/redescribe PR #148 to C-c + C-d.
4. Update the project state docs for #105 when the PRs land. Land #131 with C-d only on explicit instruction.

## Transfer status
TRANSFER READY (all work committed and pushed). The GitHub token in the user's preferences has appeared in transcripts and should be rotated.

---

# Previous checkpoint

# Session Handoff — stage C-c + C-d (native cancellation), remaining work

## 1. Handoff Metadata

- Handoff version: 1 (this workstream). The long-running handoff for the study, C-e and C-b is `handoff.md` at the root of this branch (version 12 at the time of writing; a pointer was added as item 26 / version 13).
- Created: 2026-12-10 (sandbox clock, UTC)
- Workstream: **C-c** (worker boundary of issue #105) and **C-d** (WorkflowRuntime boundary + retention/shutdown). C-c is DONE; **C-d is NOT STARTED in code**.
- Source session purpose: implement C-c + C-d as authorized by the owner; stopped by the owner's instruction after C-c to preserve the work and hand the rest to a fresh session.
- Repository: `1h0lde4/ocbrain-v4.1`. Handoff branch (this file): `study/cancellation-contract-final-gap-oct2026-r3`.
- Transfer status: see section 19.

## 2. Original Starting Prompt

The stage was authorized by the owner through a tappable question. Verbatim:

- Question: "How do you want to proceed with C-c and C-d?" — options: "Authorize C-c + C-d with the study's recommendations" / "I'll answer D-01 to D-13 one by one" / "Hold, do not start C-c or C-d".
- **Answer (verbatim): "Authorize C-c + C-d with the study's recommendations"**

"The study" = `docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md` on this branch; its recommendations are the decision register D-01…D-14 (section 18 of the study; summarized in section 10 below). The authorization chain that precedes it (C-e, C-a, C-b, the C-b review, and the standing rule that every stage needs its own authorization) is recorded verbatim in the root `handoff.md`, section 3 items 17–25. Read those first.

## 3. Subsequent User Instructions / Corrections

1. **Verbatim: "update the finished work to the repo, then create the handoff file for the remaining work to be done in a fresh session"** — executed: C-c is committed and pushed (section 7), draft PR #148 opened and green, and this handoff written.
2. Standing rules that still apply (from earlier in the engagement; details in the root handoff and the project memory):
   - Authorization is **per item**: the C-c+C-d authorization does NOT authorize merging any PR, C-g/B2d, or anything else. Every merge needs an explicit owner instruction ("Merge it" style).
   - Q-B11: **C-b (#131), C-c and C-d land together** (back-to-back); #131 and #148 stay DRAFT/HELD until C-d exists and the owner decides.
   - Repo formatting: LF line endings for files written or edited — **except** `core/workers/base.py`, which is mixed (CRLF + one LF-only line) and must keep its endings so diffs stay minimal (the C-c edit did this).
   - Documentation-only fixes normally wait for the next natural doc sync (the owner overrode this explicitly once, for PR #127).
   - Never reproduce or persist the GitHub token that sits in the owner's preferences; use it transiently via `git -c http.extraheader=...`; **it still needs rotating** (owner action).

## 4. Goal, Scope & Success Criteria

### Goal
Close issue #105 and the workflow cancellation gaps: a native `asyncio.CancelledError` must propagate through the worker and workflow layers, leave every graph/event/watchdog state consistent and terminal, never be converted into a failed result, never be retried, and never leak or orphan a supervision child.

### In scope
- **C-c** (done): `AbstractCognitiveWorker.execute()` propagation + bookkeeping (study §11.1; tests T-W1…T-W10).
- **C-d** (remaining): `WorkflowRuntime._run()` terminal finalization on native cancellation at every await; `execution.cancelled` + `workflow.completed{cancelled:true}`; monotonic graph finalization; subscriber termination independent of broadcast success; retention of ABANDONED watchdogs and shutdown policy S2; call-site integration tests T-B25; Orchestrator exclusion test T-V1. Study §11, §9.3–9.5, §13, §21.

### Out of scope (stay excluded)
C-g / B2d: `cancel_reason` typing and `CancelReason` extension (D-03), token/watchdog request semantics (T-R4–T-R6, T-G5–T-G8), `ExecutionGraph.update()` guards. C-f/ADR work. Any merge. Windows/uvloop/3.13+ verification claims.

### Success criteria
Every in-scope acceptance test in section 5 passes on CPython 3.11 and 3.12 locally and in hosted CI; a production mutation check (as done for C-b) shows the new tests discriminate; evidence is committed and reproducible; draft PRs open and green; this handoff updated; **no merge without the owner's explicit instruction**.

## 5. Requirement Ledger

| ID | Requirement | Source | Status | Evidence / notes |
|---|---|---|---|---|
| CC-1 | Worker: native cancellation propagates, never a failed result | study §11.1, T-W2 | **VERIFIED** | PR #148 `9579a6a4`, `tests/test_worker_cancellation.py`; hosted CI run `49760288207` |
| CC-2 | Worker: `worker.started` emission covered; state CANCELLED; post-run keeps COMPLETED; `worker.cancelled{phase,work_completed}`; second cancel propagates at once; bounded cleanup | T-W1, T-W3/W6, T-W4, T-W5 | **VERIFIED** | same |
| CC-3 | Worker: cancellation counted in `total_cancellations`, not `total_failures`; failures/rejections unchanged | T-W8, T-W9, T-W10 | **VERIFIED** | same |
| CC-4 | Mutation check of C-c production code | assignment practice (C-b) | **OPEN (not done)** | baseline-fail check of the C-c tests against pre-C-c `base.py` NOT run yet |
| CD-1 | `_run()`: one terminal-finalization path for a native cancellation at EVERY await after the graph exists (before `watchdog.start()`, the three L-1 sites, post-completion), then re-raise | study §11, L-1, T-R2/R3/R7–R10/R13 | **OPEN** | see notes file |
| CD-2 | Finalizer: stop the watchdog (outcome kept; ABANDONED retained), monotonic graph finalization (root + active nodes → CANCELLED; terminal states never downgraded), `execution.cancelled`, `workflow.completed{success:false,cancelled:true}`, best-effort and bounded, second cancel propagates | study §9.3–9.5, D-05, D-09, D-10, T-R8, T-R12, T-R14 | **OPEN** | existing partial code to replace: `_finalize_cancelled` (counts a cancellation as a FAILURE — must change) |
| CD-3 | Cancellation is a terminal notification, never an ordinary failure; counters: add a workflow cancellation counter, `_total_failures` unchanged | D-05, T-R7/R9 | **OPEN** | |
| CD-4 | Event-stream subscribers terminate when the execution ends **independently of broadcast success** (registry `events()` + SSE route) | study §21.2 B, T-E1–T-E3 | **OPEN** | registry `events()` at `core/runtime/execution_graph.py` ~183; SSE route `interface/api.py` ~271–289 |
| CD-5 | Retention of ABANDONED watchdogs by the owner (`WorkflowRuntime`) + shutdown policy **S2** (report, bounded wait, explicit termination) wired into the process shutdown path | C-b design §16, Q-B14, F-06/F-13 | **OPEN** | `main.py` shutdown (`drain_audit` pattern) and `tests/test_main_shutdown_e2e.py` exist on main |
| CD-6 | T-B25: integration tests of the three `WorkflowRuntime` call sites with cooperative AND non-cooperative children | C-b design §19–20 | **OPEN** | |
| CD-7 | T-V1: Orchestrator (K4.2 path) does not run the evaluator after a propagated cancellation | study §13 | **OPEN** | |
| CD-8 | Mutation check + committed reproducible evidence for C-d (pattern: `docs/handoffs/c-b-v25/production-evidence/`) | engineering practice | **OPEN** | |
| CD-9 | PR(s) + hosted CI green + landing plan with C-b (#131), then handoff update | Q-B11 | **OPEN** | PR #148 exists (C-c only) |

Explicit exclusions (do not do): T-R4–T-R6, T-G5–T-G8, D-03 (`CancelReason`), any merge.

## 6. Current Verified State

**VERIFIED**
- C-c implemented and pushed: `core/workers/base.py` (+67/−11, mixed endings preserved) and `tests/test_worker_cancellation.py` (9 tests). With `tests/test_execution_runtime_cancellation_cleanup.py` (C-a) and `tests/test_execution_runtime.py`: **56 passed on 3.11 and 3.12** locally.
- Hosted CI on PR #148 head `9579a6a4`: run `49760288207` — `tests (3.11)`, `tests (3.12)`, aggregate `tests`, `drift-and-ownership`, `token-acl-windows`, `workflow-claim-windows` all success.
- The only caller of `worker.execute()` in `core/` is `ExecutionRuntime.invoke()` (`core/runtime/execution_runtime.py`); no production or test code depended on the old "cancellation becomes a failed result" behavior.

**IMPLEMENTED BUT NOT VERIFIED:** nothing.
**PROPOSED:** the C-d design in `C-D_IMPLEMENTATION_NOTES.md`.
**DEFERRED:** C-g/B2d items (section 4).
**BLOCKED:** merging (owner decision). **UNKNOWN:** full-suite behavior locally (heavy dependencies such as `chromadb` are not installed in the sandbox; CI is the full-suite check).

## 7. Git / Repository Checkpoint

- Primary repository / remote: `1h0lde4/ocbrain-v4.1` (public).
- **Work branch: `feat/c-c-c-d-native-cancellation-dec2026`, head `9579a6a4e665c27395b7b7083925e7d581ebc79f`** (pushed; remote head verified equal to local).
  - `06ab7f5` feat(runtime): supervised stop (C-b, from PR #131)
  - `fe1e937` fix(runtime): best-effort logging (C-b review follow-up, from PR #131)
  - `e4afd5c` merge of `origin/main` into the branch (clean, no conflicts)
  - `9579a6a` **fix(workers): C-c**
- Base branch: `main` (was `18db156fda4e6f76b8ff1cc63d4b175bf782d90e` when read; it moves often — the owner merges other work continuously; **re-merge `origin/main` before relying on the branch**).
- **PR #148** (draft, "[DRAFT - HOLD] C-c …", base `main`, head `9579a6a4`): green, mergeable state clean at the time. It contains the C-b commits too because the branch is stacked on #131; the PR diff therefore shows C-b + C-c.
- **PR #131** (C-b, draft, head `fe1e937b38468129c447f822728a0c3e84c859f2`): held per Q-B11. Evidence: root `handoff.md` items 24–25 and `docs/handoffs/c-b-v25/production-evidence/`.
- Working tree status at handoff: clean (everything committed and pushed). No stash. No untracked relevant files.
- Submodules: none. Ignored files: `tests/__pycache__` (ignored).
- Handoff commit: the commit of this file on `study/cancellation-contract-final-gap-oct2026-r3` (recorded in the root `handoff.md` item 26 / `git log`).

## 8. Active Files / Modified Files / Artifacts

| Path | Why it matters |
|---|---|
| `core/workers/base.py` | C-c change (`execute()`, `_on_native_cancellation`, `CANCEL_CLEANUP_TIMEOUT_S`, `_total_cancellations`, stats key). **Mixed endings: 438 CRLF + 1 LF-only — preserve** (script pattern: normalize to LF, edit, convert back, restore the single LF-only line) |
| `tests/test_worker_cancellation.py` | C-c tests (LF) |
| `core/runtime/watchdog.py` | C-b supervised stop (already in the branch): `WatchdogStopOutcome`, `WatchdogState`, `stop()` returns the outcome — **C-d must consume it** |
| `core/workflow/runtime.py` | C-d target: `_run()`, `_finalize_cancelled`, `_run_host_claimed`, `_unstopped_runs`, the three `await watchdog.stop()` sites (see notes file for line numbers) |
| `core/runtime/execution_graph.py` | registry, `events()`; monotonic finalization helpers go here or in the runtime |
| `interface/api.py` | SSE route for execution events |
| `main.py`, `tests/test_main_shutdown_e2e.py` | process shutdown path and its e2e test: S2 hook location |
| `docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md` | the authority for C-c/C-d (sections 9, 11, 13, 18, 21) |
| `docs/handoffs/c-b-v25/C-B_DESIGN_V2.5.md` | C-b design (historical banner); §16 (ABANDONED retention/shutdown/S2) and §19 (L-1 per-site states) are inputs to C-d |
| `docs/handoffs/c-c-c-d/C-D_IMPLEMENTATION_NOTES.md` | the C-d design sketch, code-site map, test plan |

Nothing needed for continuation lives outside the pushed repository (sandbox scratch files are not preserved).

## 9. Changes Made

- **C-c** (commit `9579a6a`): `execute()` — the awaited `worker.started` emission is inside a CancelledError guard (`phase="event_emission"`); `_run()` under `phase="run"`; after `_run()` returns, `phase="post_run"`, `work_completed=True` while the `worker.completed` emission is in flight; on `CancelledError` → `await self._on_native_cancellation(...)` then **`raise`** (no `WorkerResult`). `_on_native_cancellation`: state CANCELLED unless `work_completed`; `_cancelled=True`; `_total_cancellations += 1`; one `worker.cancelled{phase,work_completed}` via `asyncio.wait_for(..., CANCEL_CLEANUP_TIMEOUT_S=1.0)`; a second `CancelledError` re-raised at once; other exceptions (incl. the bound's `TimeoutError`) swallowed with a warning. `stats()` gains `total_cancellations`. Docstring documents the propagation.
- No governance, security, schema or migration change. Behaviour change: callers of `Worker.execute()` now see `CancelledError` where they used to see a failed `WorkerResult("Worker cancelled")`; `total_failures` no longer counts cancellations.
- C-b changes are in the branch from #131 (see root handoff).

## 10. Decisions & Rationale

**Owner decisions adopted by "with the study's recommendations"** (study §18 register; full text in the study):
D-01 propagate after bounded cleanup · D-02 reuse existing types with explicit downstream discrimination (every consumer tests the discriminator before reading `success`) · D-03 extend `CancelReason` (**C-g, excluded**) · D-04 ownership-based only · D-05 terminal notification; a request is never a terminal failure · D-06 keep separate; preserve path behaviour in #105 · D-07 native never triggers a token; token explicit and off by default · D-08 cancelled work not auto-resumed; explicit authorization · D-09 COMPLETED retained, post-run cancellation recorded · D-10 emit `workflow.completed{…cancelled:true}`; the Evaluator recognises cancellation (Evaluator guard = C-g) · D-11 order C-a, C-b, C-e then C-c+C-d (plus D-14: PR #81 coordination — PR #81 was closed unmerged 2026-11-20) · D-12 accept after C-f/C-g are scheduled with accountable ownership (scope + owner + dependencies + verification criteria) · D-13 see the study. The fresh session MUST re-read study §18 and §21.2–21.5 for the exact wording of every D-xx that is not spelled out here; do not rely on this summary alone.
C-b decisions Q-B8…Q-B15: decided as recommended (root handoff item 24); S2 (Q-B14) is C-d's job.

**Engineering decisions made in this session**
- Branch strategy: C-c/C-d build on the C-b branch (C-d needs `WatchdogStopOutcome`); `origin/main` merged in (no conflicts). Draft PR to `main` so CI runs (CI triggers only for PRs targeting `main` and pushes to `main`/`h2/**`/`integration/**`).
- `CANCEL_CLEANUP_TIMEOUT_S = 1.0` (class attribute, overridable in tests). A cleanup failure never replaces the cancellation.
- Cancellation is counted separately (`total_cancellations`); `total_failures` untouched.
- `worker.cancelled` payload carries `phase` and `work_completed` in addition to the runtime-added `task_id`/`worker_id` (tests assert only the C-c fields).
- Reopen a decision only on a verified contradiction, a changed dependency, a governance/security concern, or an explicit owner request.

## 11. Investigation Already Performed

- Read the study end to end for §9.3–9.5, §11, §12, §13, §18, §21 (key rows saved in the notes file).
- `WorkflowRuntime._run()` on current main: **partial cancellation handling already exists** — an `except asyncio.CancelledError` inside the `_execute_from` try and `_finalize_cancelled` (stops the watchdog and sets root CANCELLED), but it **counts the cancellation as a failure** (`_total_failures += 1`), covers only a cancel during `_execute_from`, and does not cover the awaits before `watchdog.start()` or the three call sites. `_run_host_claimed` already cancels the token when the caller is cancelled (a workaround for the old swallowing worker) and keeps `_unstopped_runs` (an owner-held registry of runs that did not confirm stop — a precedent for retaining abandoned watchdogs).
- Callers of `worker.execute()`: only `ExecutionRuntime.invoke()` (C-a already handles cleanup order and the no-completion-event rule).
- Existing tests/fixtures: `tests/test_execution_runtime_cancellation_cleanup.py` (SpyStream pattern), `tests/test_watchdog_supervised_stop.py` (C-b; counting-task and fault-injection patterns), `tests/test_workflow_runtime.py`, `tests/test_workflow_instance_guard.py`, `tests/test_main_shutdown_e2e.py`.
- Not investigated yet: the exact registry/graph APIs for monotonic finalization (`ExecutionGraph.update()`, node statuses incl. RETRYING/WAITING), `main.py` shutdown internals, how the Orchestrator evaluator is invoked (T-V1), the SSE route's termination conditions.

## 12. Failed Attempts / Dead Ends

- **The sandbox was reset mid-session and the unpushed C-c commit + merge + scratch notes were lost**; they were rebuilt from the conversation. **Lesson: push after every commit.** Do not leave work only in `/home/claude`.
- First C-c test run compared the whole `worker.cancelled` payload; `_emit_event` adds `task_id`/`worker_id` — assert only `phase`/`work_completed`.
- `git merge` needs `-c user.name=... -c user.email=...` (no global identity); without it the merge silently did not happen.
- Piping `grep ... | cut -c` can emit invalid UTF-8 on this repo (non-ASCII); scan with Python instead.
- Editing `core/workers/base.py` by blindly converting to LF would rewrite the whole file; use the line-ending-preserving script described in section 8.

## 13. Verification Evidence

| Check | Scope | Result |
|---|---|---|
| `pytest tests/test_worker_cancellation.py tests/test_execution_runtime_cancellation_cleanup.py tests/test_execution_runtime.py -p no:cacheprovider -q` | local, 3.12 and 3.11 | 56 passed on both |
| hosted CI run `49760288207` | PR #148 head `9579a6a4` | all jobs success (6) |
| earlier C-b/C-a evidence | see root handoff | unchanged |

Limits: full suite not run locally (missing `chromadb` etc.; CI covers it); the C-c tests were **not** yet checked against the pre-C-c `base.py` (CC-4) or mutation-tested.

## 14. Environment / Tooling Assumptions

- Linux sandbox, CPython 3.12.3 system; 3.11 via `uv`. Rebuild: `export PATH=$PATH:/root/.local/bin; uv venv --python 3.12 venv312; uv venv --python 3.11 venv311; uv pip install --python venvXXX/bin/python pytest pytest-asyncio pyyaml tomli tomli-w pydantic httpx aiofiles aiohttp click rich requests fastapi beautifulsoup4 feedparser datasketch`. (CI installs the real `requirements.txt`.)
- Clone: `git clone --filter=blob:none https://github.com/1h0lde4/ocbrain-v4.1.git`; commit with `-c user.name=Claude -c user.email=noreply@anthropic.com`.
- Network: GitHub/PyPI reachable; job-log/artifact blob host is NOT (raw CI logs unreadable; use step conclusions/annotations).
- Tests modify the tracked file `data/context.sqlite`; run `git checkout -- data/context.sqlite` before committing.
- Push credential: transient `-c http.extraheader=Authorization: Basic …` from the owner's preferences field; never write it to disk/config/repo.
- The root-level `PROJECT_INSTRUCTIONS.md` governs (read it first; it is provided in the project).

## 15. Unresolved Questions / Risks / Blockers

| Item | Evidence | Disposition |
|---|---|---|
| Post-completion cancellation at the workflow level (cancel arrives after `execution.completed`): what exactly to emit | study D-09/D-10 + T-R14 give the principle (COMPLETED retained; record the cancellation) | decide from the study text; ask the owner only if still ambiguous |
| S2 termination semantics in `main.py` (exit code, flush, which awaits) | C-b design §16; `tests/test_main_shutdown_e2e.py` | design with the e2e test; keep termination explicit and logged |
| How C-b/C-c/C-d land together (one combined PR vs stacked merges) | Q-B11 | **owner decision**; do not merge anything |
| `main` moves continuously (76+ commits during this session) | git | re-merge before CI-relevant work; strict up-to-date is required on `main` |
| Full local suite unavailable | sandbox | rely on hosted CI |
| GitHub token still unrotated | owner preferences | owner action |

## 16. Relevant Information / References

- Root `handoff.md` (this branch): items 17–25 (C-e/C-a/C-b chain), section 5 ledger, section 10 decisions.
- Study: `docs/studies/OCBRAIN_CANCELLATION_FINAL_GAP_STUDY_OCT2026.md` §9.3–9.5, §11, §12, §13 (tests), §18 (D-xx), §21.
- C-b: `docs/handoffs/c-b-v25/C-B_DESIGN_V2.5.md` §16, §19, §20; `docs/handoffs/c-b-v25/production-evidence/` (mutation harness and latency script pattern).
- Issue #105 (OPEN, unassigned). PRs: #131 (C-b), #148 (C-c), #128/#122 merged earlier (C-a, C-e).

## 17. Next Steps (in order)

1. **Recover and verify** (section 18). Re-merge `origin/main` into the branch; push.
2. Read `C-D_IMPLEMENTATION_NOTES.md` (design sketch, code-site map, test plan) and the study sections it cites; re-read D-01…D-14 in study §18.
3. **CC-4:** run the C-c tests against the pre-C-c `base.py` (expect the new-behaviour tests to fail) and add a small mutation set; commit the evidence.
4. Implement **CD-1/CD-2/CD-3** in `core/workflow/runtime.py`: outer native-cancellation handling, finalizer (watchdog stop + retention, monotonic graph finalization, `execution.cancelled`, `workflow.completed{cancelled:true}`, bounded, counters). Tests in `tests/test_workflow_cancellation.py` and `tests/test_graph_watchdog_cancel.py` (T-R2, R3, R7–R15 subset, T-G1–G4). **Commit and push after each logical step.**
5. Implement **CD-4** (subscriber termination; T-E1–E3) in the registry and SSE route.
6. Implement **CD-5** (retention + S2 + `main.py` hook; e2e test in the style of `tests/test_main_shutdown_e2e.py`).
7. **CD-6, CD-7:** T-B25 call-site tests (cooperative and non-cooperative children), T-V1.
8. **CD-8:** production mutation check for C-c and C-d; commit harness + raw outputs under `docs/handoffs/c-c-c-d/production-evidence/`.
9. Run related suites on 3.11 and 3.12, `scripts/check_drift.py`; push; refresh PR #148 (or open the agreed PR); wait for hosted CI; record run IDs.
10. Update the root `handoff.md` and this file (statuses, commits, evidence). **Ask the owner** for the landing decision; do **not** merge.

## 18. Resume Instructions

1. Read `PROJECT_INSTRUCTIONS.md`, then this file, then `C-D_IMPLEMENTATION_NOTES.md`, then root `handoff.md` items 17–26.
2. Verify the git state: `git ls-remote origin refs/heads/feat/c-c-c-d-native-cancellation-dec2026` should be `9579a6a4e665c27395b7b7083925e7d581ebc79f` (or a descendant if the owner added commits — report any difference before changing code). Verify PR #148/#131 states and `main`.
3. Clone, rebuild the environments (section 14), check out the work branch, merge `origin/main`, push.
4. Do not repeat completed work (C-c is done and verified). Begin at next step 3.
5. Resolve any mismatch between this file and the repository in favour of the repository, then correct this file.

## 19. Transfer Status

**TRANSFER READY** — all material work (C-c) is committed and pushed to `feat/c-c-c-d-native-cancellation-dec2026` (remote head verified), PR #148 is open and green, this handoff is committed to `study/cancellation-contract-final-gap-oct2026-r3`. Everything not yet implemented is listed above; none of it exists only in local memory.
