# C-b design v2.5 — corrected normative lifecycle and supervision baseline

> **STATUS UPDATE 2026-12-08 — this document is HISTORICAL as of its writing.** On 2026-12-07 the owner decided Q-B8…Q-B15 **exactly as recommended in §22** ("Authorize C-b with all my recommendations"; handoff item 24), and C-b was implemented in draft PR #131 (held from merge per Q-B11, so it lands with C-d). The statuses "OPEN — owner" in §22, the assessment line below and the statement that no production evidence exists describe the state at the time of writing; the current record is `handoff.md`. The design text itself is unchanged.

**Assessment: READY FOR OWNER DECISIONS.** This is not an acceptance. **Implementation remains unauthorized.** No repository file was created or changed by this work.

Prepared 2026-12-04 (sandbox clock, UTC). Source baseline: `main` = `e08f77e8f138f50d265a74ed4cc0157ad4cc2102` (the C-e merge). Read-only inspection only.

## Evidence legend (used on every claim)

| Class | Meaning |
|---|---|
| **Algorithm** | Reasoning or an isolated prototype outside the repository (`toy_v25.py`; CPython 3.11.15 and 3.12.3, Linux). Not the production class. |
| **Production** | Executed against the real `GraphExecutionWatchdog`. **None exists in this package.** |
| **Integration** | Executed through the real `WorkflowRuntime` call sites. **None exists in this package.** |
| **Source** | Verified against a pinned repository revision (read in this session). |
| **External** | Verified against upstream documentation or CPython source (read in this session). |
| **Unverified** | Evidence unavailable or insufficient. |

---

# A. Independent findings

Severity: **High** = can yield a false lifecycle result or an unbounded hang; **Medium** = contract gap with a reproduced or demonstrated consequence; **Low** = clarity or margin.

| ID | Sev. | Finding and evidence | v2.5 response |
|---|---|---|---|
| F-01 | High | v2.4 `_advance()` tested `_cancel_requested` **before** `task.done()`. A child that finished naturally before its done-callback ran made `stop()` return `TIMED_OUT` while the state was still RUNNING. **Reproduced on the toy** (v2.4 order: `timed_out`; v2.5 order: `stopped`). [Algorithm] | Fixed decision order (§10); `stop()` reconciles first (§9). |
| F-02 | Medium | v2.4 `stop()` waited **before** calling `_advance()`. A late caller that found an overdue escalation did not escalate until its wait ended. **Reproduced**: 50 ms after the late caller arrived, `cancel_calls` was 1 (v2.4) versus 2 (v2.5). [Algorithm] | Reconcile before any wait; wait only while STOPPING (§9, §14). |
| F-03 | High | The v2.4 early-tolerant comparison (`now + RES ≥ when`) lets a phase run up to one clock resolution **early** (measured: escalation after **71.3 ms** for a configured 100 ms, under an emulated 30 ms clock). Plain `≥` with exact timers misses abandonment when a timer fires early (reproduced: `stop()` returned `TIMED_OUT` with the state still STOPPING and no outcome). [Algorithm; Source `base_events.py:1955-1958`] | Model B, not-before semantics (§12). |
| F-04 | Medium | ABANDONED is not termination. `Task.cancel()` is cooperative; asyncio has no forced termination; the watchdog reaps the child **only if the child actually completes**. [External: Task.cancel docs; Algorithm] | Normative non-guarantees (§16). |
| F-05 | Medium | Supervision depends on the owner loop. A loop blocked 0.5 s delayed abandonment from 0.20 s to 0.55 s; a loop that is not running makes no progress; `loop.close()` discards the timers without running them and leaves the watchdog in STOPPING forever. **Measured.** [Algorithm] | Precondition and explicit non-guarantee (§12, §16). |
| F-06 | High | `asyncio.run()` / `asyncio.Runner.close()` cancel all tasks and `gather` them with **no timeout**. An abandoned cancel-suppressing child hangs shutdown indefinitely. **Reproduced on 3.11.15 and 3.12.3** (subprocess killed at the 4 s hard timeout; a child that exits after 1.0 s lets shutdown finish in about 1.0 s). [Algorithm; Source: CPython `runners.py`] | Owner shutdown contract is a stated requirement; decision Q-B14 (§16, §22). |
| F-07 | Medium | v2.4's finalizer had no commit point; a failure part-way could leave inconsistent state or re-retrieve the child exception. | Two-stage finalizer with a single commit point (§15). |
| F-08 | Medium | v2.4 installed timers and cancelled the child without rollback; a failure could leave a half-built supervision state. | Transactional `_request_stop`, irrevocable step last (§11). |
| F-09 | Medium | `start()` was not specified normatively; an eager task factory runs the child's first segment inside `create_task()`, before `_task` is assigned. | Normative `start()`; state and loop set before task creation (§8, §18). |
| F-10 | Low | `cancelling()` always equals the number of `cancel()` calls (the watchdog never calls `uncancel()`), even when the child suppressed the request (observed 1 / 2 / 2). Python's documentation says user code should not generally call `uncancel()`. [Algorithm; External] | Documented; the watchdog never uncancels (§13, I14). |
| F-11 | Low | An ABANDONED child was observable only by reading private fields. | Read-only `state`, `outcome`, `finalized`; optional awaitable is Q-B12 (§5, §22). |
| F-12 | Medium | The v2.4 exception contract (I13) omitted the start-window `RuntimeError`, infrastructure exceptions from timer or cancel installation, and `BaseException` handling. | Full matrix (§17). |
| F-13 | High | If the last external reference to an ABANDONED watchdog is dropped, the watchdog **and its still-pending child can be garbage-collected** when the child's await target is reachable only from the child. **Reproduced** ("Task was destroyed but it is pending!"); a child with a pending loop timer was retained. Python's docs say the loop keeps only weak references to tasks. [Algorithm; External] | Retention is an owner obligation, stated normatively (§16, I18). |
| **F-14** | Medium | **New.** With `stop_timeout == 0` the initial cancel and the escalation are two `cancel()` calls in one loop turn. asyncio **coalesces** them into one `CancelledError`, while `cancelling()` reads 2. A child that suppresses one request never sees a second. **Reproduced on 3.11.15 and 3.12.3.** [Algorithm; Source `tasks.py:235-248`] | Elide the redundant call (Q-B13, §9, §10). |
| **F-15** | Low | **New.** A slack equal to the clock resolution leaves no margin at the equality or floating-point edge. | `TIMER_SLACK_S = resolution + 1 ms` (§12). Measured minimum escalation 101.7 ms for 100 ms. [Algorithm] |
| **F-16** | Low | **New.** Deadlines are absolute from the request. Escalation lateness (slack plus loop latency) is therefore subtracted from the post-escalation window. Under a 0.5 s block both phases fall due in one `_advance()`, so the child gets no post-escalation turn before abandonment is recorded (abandonment delay measured; the missing turn is inferred from the algorithm). [Algorithm] | Documented; alternative is Q-B15 (§12, §22). |

---

# B. Finding-disposition matrix

"Corrected" means corrected **in this design** and exercised on the **toy**. It never means production-verified. "Production evidence required" applies to every corrected row.

| # | Prior finding | v2.5 correction | Evidence still required | Status |
|---|---|---|---|---|
| 1 | IDLE transition, T-B27 | v2.4 fix retained: state is an instance attribute (§9) | Production T-B27 | Corrected |
| 2 | B2 caller-cancellation contract | B2 specified (§13) | Owner decision Q-B10 | Partially corrected (decision OPEN) |
| 3 | Natural-completion race in `_advance()` | F-01 order (§10) | Production T-B31 | Corrected |
| 4 | Late-takeover ordering in `stop()` | F-02 order; Option B (§9, §14) | Owner decision Q-B8; production T-B32 | Partially corrected (decision OPEN) |
| 5 | I15 / remaining-time inconsistency | Model B; wait to `abandon_at + SLACK` (§12) | Production T-B39 | Corrected |
| 6 | ABANDONED invariant | Defined by supervision conditions, not by timer firing (§6) | Production T-B40 | Corrected |
| 7 | Normative `start()` | §8 | Production T-B37, T-B9 | Corrected |
| 8 | Transactional timer installation | §11 | Production T-B33–T-B35 | Corrected |
| 9 | I14 never-raising guarantee | Stated precisely: `_advance`, `_finalize`, `_on_done` never raise `Exception`; `BaseException` propagates and leaves a recoverable state (§10, §15, §17) | Production T-B36 | Corrected |
| 10 | Eager execution compatibility | §18 | 3.12+ production run (not possible on 3.11) | Corrected (3.12 only) |
| 11 | Indefinite abandoned-child retention | Defined and demonstrated (§16); the owner must retain | Owner contract (Q-B14, C-d) | Partially corrected |
| 12 | Event-loop and process shutdown | Documented and reproduced (§16) | Owner policy Q-B14; production T-B41 | Partially corrected |
| 13 | Finalizer half-completion | Two-stage commit (§15) | Production T-B36 | Corrected |
| 14 | Q-B8 scheduler-order wording | Reworded per the assignment (§14) | Owner decision | Corrected wording; decision OPEN |
| 15 | Q-B9 real latency evidence | Protocol defined (T-B45). **Not executed.** | Production measurement | **OPEN** |
| 16 | Q-B10 explicit owner decision | Recommendation with conditions (§22) | Owner | **OPEN** |
| 17 | Q-B11 release control | Recommendation (§22) | Owner | **OPEN** |
| 18 | R1 exact source provenance | Pinned (§3) | None beyond re-check at implementation start | Corrected |
| 19 | T-B16 timer-count semantics | Watchdog-owned timers (≤ 2) are separated from `asyncio.wait()` internal handles; Tasks from Futures (§20) | Production T-B16 | Corrected |
| 20 | T-B25 cooperative / non-cooperative variants | Variants defined (§20) | Integration execution | Partially corrected |
| 21 | T-B30 precise clock testing | T-B30 plus T-B39 define exact semantics; matrix executed on the toy (§12, §20) | Production T-B39 | Corrected |
| 22 | Absence of production and integration evidence | Unchanged: this package is algorithm-level | Production and integration runs | **OPEN** |
| F-01…F-16 | See section A | Each addressed in the section named there | Production tests per §20 | F-01, F-02, F-03, F-07, F-08, F-09, F-12, F-15 Corrected; F-04, F-05, F-10, F-11, F-16 Corrected by documentation; F-06, F-13 **Partially corrected** (owner contract needed); F-14 Corrected pending Q-B13 |

---

# C. Complete v2.5 design

This section is self-contained. It does not depend on v2.2, v2.3 or v2.4.

## 1. Executive disposition

**What is being designed.** A supervised stop protocol for the single child task owned by `GraphExecutionWatchdog`: the watchdog starts the child, and `stop()` asks it to end cooperatively, escalates once, and then stops waiting. It never claims to terminate the child.

**What changed from v2.4.** Three correctness defects are fixed (F-01 completion precedence, F-02 late-caller ordering, F-03 clock semantics). Five contract gaps are closed (transactional setup, finalizer commit point, `start()`, exception matrix, ownership and shutdown). Three new findings were made (F-14 zero `stop_timeout` coalescing, F-15 slack margin, F-16 absolute-deadline erosion).

**What the watchdog guarantees (each is a mechanism property, validated on the toy only):**

| # | Guarantee |
|---|---|
| G1 | A child whose `task.done()` is already true at a decision point is classified by its completion, never as `TIMED_OUT`. |
| G2 | No phase (escalation, abandonment) is taken before its deadline. |
| G3 | At most one initial cancel, one escalation, one ABANDONED transition and one finalization commit. |
| G4 | `stop()` creates no task; the watchdog owns at most two timers. |
| G5 | The caller's `CancelledError` propagates unchanged; supervision continues without callers (B2). |
| G6 | An infrastructure failure while arming supervision leaves no partial state and records no cancellation request. |
| G7 | `stop()` never raises the child's exception. |

**What it does not guarantee:**

| # | Non-guarantee |
|---|---|
| N1 | That the child ends. Cancellation is cooperative; ABANDONED means only that supervision is exhausted. |
| N2 | Bounded lateness. Supervision needs a live, running owner loop; a blocked loop delays every phase. |
| N3 | Process or loop shutdown behaviour; an abandoned child can hang `asyncio.run()`. |
| N4 | That an ABANDONED watchdog stays reachable; the owner must retain it. |
| N5 | That the child's cleanup completes or is uninterrupted (escalation intentionally interrupts slow cleanup). |
| N6 | Exact ordering between a completion and a timer callback in the same loop iteration. |
| N7 | Any production or integration behaviour. This package is algorithm-level. |

## 2. Scope, exclusions and authorization boundary

**In scope:** the lifecycle and stop protocol of the watchdog's own child task (§5–§18), its tests (§20), its evidence rules (§21), and its owner decisions (§22).

**Excluded:** implementation, branches, commits, pull requests, pushes; any change to `WorkflowRuntime` (the three `stop()` call sites stay unchanged in C-b, see §19); C-a, C-c and C-d work; any change to C-e (merged); any claim that cancellation integration is closed.

**Authorization:** implementation is **not authorized**. See §25.

## 3. Baseline provenance and source evidence

| Item | Value | Class |
|---|---|---|
| Repository | `1h0lde4/ocbrain-v4.1`, `main` = `e08f77e8f138f50d265a74ed4cc0157ad4cc2102` | Source |
| `core/workflow/runtime.py` | blob prefix `9709d31425da`, unchanged from the handoff's recorded value | Source |
| `core/runtime/watchdog.py` | blob prefix `5e9551f0fab4`, unchanged from the handoff's recorded value | Source |
| `.stop(` call sites in `runtime.py` | lines 523, 568, 649 | Source |
| Production `stop()` today | cancels the task and awaits it with no timeout, no escalation, no ABANDONED state and no outcome (read at `watchdog.py` lines 104–141; `_run()` at 203–207). It can block indefinitely behind a cancel-suppressing child. This is the problem C-b addresses. | Source |
| CPython clock rule | `_clock_resolution = time.get_clock_info('monotonic').resolution` (3.12.3 `base_events.py:422`; 3.11.15 `:401`); `end_time = self.time() + self._clock_resolution` and `if handle._when >= end_time: break` (3.12.3 `:1955-1958`; 3.11.15 `:1904-1907`): timers within one resolution **run early** | External (source) |
| CPython cancel accounting | `Task.cancel()` increments `_num_cancels_requested` (3.12.3 `tasks.py:235`; 3.11.15 `:223`) and otherwise sets `_must_cancel` (`:248` / `:236`); a second `cancel()` in the same turn is absorbed | External (source) |
| CPython shutdown | `_cancel_all_tasks`: `task.cancel()` for every task, then `loop.run_until_complete(tasks.gather(*to_cancel, return_exceptions=True))`, no timeout (3.12.3 `runners.py:197-205`; 3.11.15 `:193-201`); `Runner.close()` calls it | External (source) |
| Python documentation | the event loop keeps only weak references to tasks; asyncio's structured-concurrency components can misbehave if a coroutine swallows `CancelledError`; user code should not generally call `uncancel()`; `cancelling()` is calls to `cancel()` minus calls to `uncancel()` (gh-90908 documentation change) | External |
| Background essays | Smith, "Notes on structured concurrency" and "Timeouts and cancellation for humans" (cancel scopes, cooperative cancellation); PEP 789. Conceptual only. No formal paper analysing watchdog escalation was found. **No conclusion in this design depends on them.** | External (secondary) |
| Earlier upstream issue references (gh-102780, gh-97696, issue 104144) | recorded by an earlier session; **not re-verified in this session** | Unverified |

**Baseline movement during this work:** `main` moved from `e08f77e8…` to `76b651428ed2c64c484f3311b0f7f81a4a19bfc4` (the owner's separate G4 memory/FTS work: PRs #124, #125, #126). At that head `core/workflow/runtime.py` (`9709d31425da`) and `core/runtime/watchdog.py` (`5e9551f0fab4`) are **byte-identical** to the values this design was written against, so the provenance above holds; `ci.yml` gained one print-only step from #125 and the C-e matrix, receipts and aggregate are intact. #32 and #33 remain open and unmerged. Re-check at the start of any implementation (§25).

Not inspected in this session: any `core/` module other than the two named files and the call-site lines; Python 3.13/3.14 behaviour; Windows; non-stdlib event loops.

## 4. The seven original requirements and their final dispositions

| # | Requirement | Final disposition in v2.5 |
|---|---|---|
| 1 | IDLE transition (v2.3 pseudocode assigned locals) | Fixed and retained (§9); T-B27 retained |
| 2 | Caller cancellation versus escalation (R10) | B2 specified (§13); owner decision Q-B10 OPEN |
| 3 | T-B25 per-site states; combined test; abandoned late completion | Per-site states preserved (§19); T-B28 and T-B29 retained |
| 4 | ABANDONED | Redefined by supervision conditions (§6, §16) |
| 5 | R1 integration limitation | Preserved exactly (§19) |
| 6 | Q-B8 / Q-B9 | Q-B8 reworded (§14); Q-B9 OPEN (§22) |
| 7 | Pinned inherited specs | State table, invariants, finalizer restated in full (§6, §7, §15) |

## 5. Attributes and configuration contract

**Attributes** (instance attributes only; no module-level mutable state):

| Attribute | Initial | Set | Cleared |
|---|---|---|---|
| `_state` | IDLE | by the transitions in §6 | never cleared (terminal STOPPED) |
| `_task` | None | `start()`, after `create_task` returns | finalization commit |
| `_loop` | None | `start()`, **before** task creation | finalization commit; start rollback |
| `_cancel_requested` | False | `_request_stop` commit | never |
| `_escalated` | False | `_advance`, **before** the escalation call | never |
| `_escalate_at`, `_abandon_at` | None | `_request_stop` commit (absolute loop times) | never |
| `_timers` | [] | `_request_stop` commit | ABANDONED entry; finalization; rollback |
| `_outcome` | None | first of: NOT_STARTED, TIMED_OUT, or finalization | never (sticky, immutable) |
| `_finalized` | False | finalization commit, **last** | never |
| `task_result` | None | finalizer stage 1: `finished`, `cancelled` or `error` | never |
| `child_exception` | None | finalizer stage 1 | never |

**Read-only observability** (§5, F-11): `state`, `outcome`, `finalized`. They create no task, touch no graph, event stream or token. Outcome values: `STOPPED`, `CHILD_ERROR`, `TIMED_OUT`, `NOT_STARTED`.

**Configuration:**

- `stop_timeout` and `cancel_grace` are **keyword-only**, finite, real, **non-bool**, ≥ 0 (`TypeError` for non-numbers and `bool`, `ValueError` otherwise).
- Envelope: `stop_timeout + cancel_grace ≤ MAX_STOP_ENVELOPE_S`, validated at construction. **`MAX_STOP_ENVELOPE_S` is OPEN (Q-B9).** Whatever is accepted must be ≥ the sum of the accepted defaults.
- Defaults 1.0 s and 1.0 s are **provisional** (backward compatible with v2.4). A 30 s value is **not** accepted on the analogy of external container shutdown defaults.
- Class-level tunables: `TIMER_SLACK_S` (§12) and the zero-`stop_timeout` elision flag (Q-B13). These are class attributes, not hidden globals.

## 6. Complete state transition table

States: **IDLE** (never started; nothing owned), **RUNNING** (owner loop established; child task owned once `_task` is assigned), **STOPPING** (initial cancel requested; deadlines and two timers established), **ABANDONED** (supervision exhausted; child may still be pending; task retained), **STOPPED** (finalization committed, or NOT_STARTED recorded).

| # | From | Trigger and guard | Mutations | To |
|---|---|---|---|---|
| T1 | IDLE | `start()` succeeds | `_loop`, `_state` set, then `_task`, done-callback | RUNNING |
| T2 | IDLE | `start()` fails creating the child | coroutine closed; `_loop`, `_task` cleared | IDLE |
| T3 | IDLE | `stop()` | `_outcome = NOT_STARTED` | STOPPED |
| T4 | RUNNING | child observed done (callback or reconcile) | finalization commit; outcome `STOPPED` or `CHILD_ERROR`; flags stay False | STOPPED |
| T5 | RUNNING | `stop()` with the child pending | two timers, initial `cancel()`, deadlines, `_cancel_requested` | STOPPING |
| T6 | RUNNING | `stop()` and arming fails | full rollback; exception propagates | RUNNING |
| T7 | STOPPING | child observed done | finalization commit; outcome STOPPED or CHILD_ERROR | STOPPED |
| T8 | STOPPING | escalation due and not yet escalated | `_escalated = True`, then the cancel call unless elided | STOPPING |
| T9 | STOPPING | abandonment due (so escalation due) | `_state`, `_outcome = TIMED_OUT`, timers cancelled | ABANDONED |
| T10 | ABANDONED | child observed done | finalization commit; **outcome stays TIMED_OUT** | STOPPED |
| T11 | ABANDONED | child never completes | none | ABANDONED (retained) |
| T12 | STOPPED | `stop()` | none; returns the sticky outcome | STOPPED |
| T13 | any | `start()` when not IDLE | none; `RuntimeError` | unchanged |
| T14 | RUNNING, STOPPING, ABANDONED | `stop()` from another loop | none; `RuntimeError` | unchanged |

**Properties that must hold in each state** (the invariant checker used in the algorithm validation tests exactly these):

| State | Required |
|---|---|
| IDLE | no task, loop, flags, deadlines or timers; outcome unset; not finalized |
| RUNNING | loop set; flags False; deadlines and timers unset; outcome unset; not finalized. `_task` is None only inside `start()` (the eager window) |
| STOPPING | task and loop owned; cancel requested; both deadlines set; **exactly two** timers; outcome unset; not finalized |
| ABANDONED | task retained; cancel requested **and** escalated; outcome TIMED_OUT; not finalized; timers released. **The abandonment timer need not have fired**: a `stop()` caller may enter ABANDONED first. |
| STOPPED | `_task`, `_loop` cleared; no timers; outcome set; finalized, or outcome NOT_STARTED |

A child may be **done but not yet finalized** in RUNNING, STOPPING and ABANDONED until the done-callback or a reconcile runs.

**Ownership.** The watchdog owns the child from the assignment `_task = task` (T1) until the finalization commit (T4, T7, T10). In ABANDONED it keeps owning it, indefinitely if the child never ends. Before the assignment (the eager window) the watchdog exposes only `state` and `stop()` raises.

## 7. Normative invariants

Each invariant is testable (mapping in Pass B).

| ID | Invariant (v2.5 wording) |
|---|---|
| I1 | The watchdog is single-use: `start()` is accepted once; a failed `start()` that created nothing returns to IDLE. |
| I2 | It is bound to one owner loop and is not thread-safe; foreign threads marshal onto the owner loop with `run_coroutine_threadsafe`. |
| I3 | Only the watchdog creates, cancels, awaits, retrieves and clears its child. `stop()` creates no Task and does not mutate the graph, events or token. |
| I4 | At most one initial cancellation and one escalation, decided in await-free code and only while the child is pending. With the zero-`stop_timeout` elision the escalation is a phase marker with no second `cancel()` call (Q-B13). |
| I5 | A caller's `CancelledError` propagates unchanged and is never stored. |
| I6 | One guarded finalizer with a single commit point (§15). |
| I7 | The outcome is sticky and immutable once recorded. |
| I8 | **Completion precedence.** The first observed `task.done()` state at an `_advance()` or `stop()` decision point determines completion; no extra scheduling turn is granted to a child. Exact ordering between a completion and a timer callback in the same iteration is **not** guaranteed (N6). |
| I9 | Decision code (`_advance`, `_request_stop`, the first-caller section of `stop()`) contains no `await`. |
| I10 | A caller waits at most until `abandon_at + TIMER_SLACK_S`; it never waits once abandonment is due. |
| I11 | At most one ABANDONED transition. |
| I12 | A child cannot stop its own watchdog (`RuntimeError`, no mutation). |
| I13 | Exception propagation is exactly the matrix in §17. |
| I14 | Supervision runs only through `_advance()`, the two watchdog-owned timers and `stop()` callers: no driver task, no `shield()`, no `uncancel()`. `_advance`, `_finalize` and `_on_done` never raise `Exception`. |
| I15 | One clock contract: Model B, not-before (§12). |
| **I16** | The finalizer commits in two stages; the child's result is retrieved at most once; `_finalized` is set last; every step before it is idempotent. |
| **I17** | Escalation is taken only after its deadline, and abandonment only after escalation was attempted or elided. |
| **I18** | An ABANDONED watchdog is retained by its owner; the watchdog itself does not guarantee its own reachability (F-13). |

## 8. Normative `start()` algorithm

```text
start():
  require _state is IDLE                   else RuntimeError (state unchanged)
  loop = asyncio.get_running_loop()        # RuntimeError if no loop; nothing mutated yet
  _loop = loop; _state = RUNNING           # BEFORE the task exists: eager-safe (F-09)
  try:
      coro = child_factory()               # the real class: self._run()
      task = loop.create_task(coro)        # an eager factory may run the first segment HERE
  except BaseException:
      close coro if it was created (ignore close errors)
      _state = IDLE; _loop = None; _task = None
      re-raise
  _task = task                             # ownership begins here
  task.add_done_callback(_on_done)         # if the task is already done, asyncio schedules the callback
```

Preconditions: state IDLE; a running loop. Mutations: as shown. Errors: `RuntimeError` (not IDLE, or no running loop); anything raised by the factory or `create_task` propagates after rollback. Concurrency: await-free, so no interleaving. While `_task is None` (eager window), `stop()` raises `RuntimeError`, `start()` raises (state is RUNNING), and a read of `state` returns RUNNING.

## 9. Normative `stop()` algorithm

```text
async stop():
  _check_loop()                                   # RuntimeError for RUNNING/STOPPING/ABANDONED on another loop
  if _state is IDLE:    _state = STOPPED; _outcome = NOT_STARTED; return _outcome      # T3
  if _state is STOPPED: return _outcome                                               # T12
  task = _task
  if task is None:                 raise RuntimeError("stop() during start()")        # eager window
  if task is current_task():       raise RuntimeError("self-call")                    # I12
  _advance()                                       # RECONCILE FIRST (F-01, F-02): finalize a done child, advance overdue phases
  if _state is RUNNING:                            # child still pending, no request yet
      _request_stop(loop, task)                    # transactional (§11); may raise after rollback
      _advance()                                   # zero-valued phases are due immediately
  while _state is STOPPING:
      remaining = (_abandon_at + TIMER_SLACK_S) - loop.time()
      if remaining > 0:
          await asyncio.wait({task}, timeout=remaining)   # never raises the child's exception; never cancels the child
      _advance()
  return _outcome                                  # STOPPED / CHILD_ERROR / TIMED_OUT; never None
```

Postconditions: the return value equals the sticky outcome. A late caller never restarts or extends the deadlines. `asyncio.wait()` creates a waiter Future and an internal timeout handle; neither is a Task nor a watchdog-owned timer (T-B16 accounting). Progress: each loop iteration either waits (time advances) or `_advance()` finalizes or abandons.

## 10. Normative `_advance()` algorithm

```text
_advance():                                         # await-free, idempotent
  if _finalized: return
  task = _task
  if task is None: return
  if task.done(): _finalize(task); return           # completion wins over everything below (I8)
  if not _cancel_requested: return
  now = loop.time()
  if not _escalated and now >= _escalate_at:
      _escalated = True                             # "attempt made": set BEFORE the call
      if stop_timeout == 0 and ELIDE_ZERO_ESCALATION:
          pass                                      # F-14: a same-turn second cancel() adds no delivery, only inflates cancelling()
      else:
          try: task.cancel()
          except Exception: log                     # never retried (I4)
  if _state is STOPPING and now >= _abandon_at:
      _state = ABANDONED; _outcome = TIMED_OUT
      cancel the timers (each guarded); log once at ERROR
```

Per-branch pre/post conditions are in Pass A. `_advance` is invoked by the two timers and by `stop()` callers. It never raises `Exception`; a raised `cancel()` is logged and the escalation is not retried.

## 11. Timer installation, rollback and scheduling semantics

```text
_request_stop(loop, task):                          # await-free; called only in RUNNING with a pending child
  escalate_at = loop.time() + stop_timeout
  abandon_at  = escalate_at + cancel_grace
  if not finite(escalate_at) or not finite(abandon_at): raise RuntimeError   # nothing mutated
  handles = []
  try:
      handles += [loop.call_at(escalate_at + TIMER_SLACK_S, _advance)]
      handles += [loop.call_at(abandon_at  + TIMER_SLACK_S, _advance)]
      task.cancel()                                  # the irrevocable step goes LAST
  except BaseException:
      for h in handles: try h.cancel() except Exception: log
      raise                                          # state stays RUNNING; nothing recorded
  _timers = handles; _escalate_at, _abandon_at = ...; _cancel_requested = True; _state = STOPPING   # commit: assignments only
```

- **No partial state:** any failure before the commit rolls back every installed timer and records no request.
- A rollback `cancel()` failure is logged; the stale handle is **inert** because `_advance()` returns at the `not _cancel_requested` guard.
- A raised `task.cancel()` may already have been partially counted inside asyncio. The watchdog records no request, so a retry calls `cancel()` again and `cancelling()` can read 2 (documented; T-B35).
- The watchdog owns **at most two timers**. The handle that `asyncio.wait()` creates internally is not counted (T-B16).

## 12. Clock-resolution and deadline contract

**Selected: Model B, "not-before".**

- Deadlines are absolute loop times fixed at the first request.
- Timers are installed at `deadline + TIMER_SLACK_S`; every comparison is strict `loop.time() >= deadline`.
- `TIMER_SLACK_S = time.get_clock_info("monotonic").resolution + 0.001` s. Because asyncio runs a handle when `handle._when < now + resolution`, a timer at `deadline + resolution + 1 ms` cannot run before `now > deadline + 1 ms`: the comparison is always true when a timer fires, with a 1 ms margin far above floating-point rounding (F-15).
- A caller waits until `abandon_at + TIMER_SLACK_S`, so it never wakes early and never spins.

**Consequence (contract):** a phase is **never taken before** its deadline. It may be taken **late** by up to the slack plus event-loop latency; lateness has no upper bound if the loop is blocked (N2). The contract is "not before", never "at" or "within". `stop_timeout` and `cancel_grace` are minimums, not timers with tolerances.

**Measured on the toy, emulated 30 ms clock, busy child (min over 6 runs, seconds; CPython 3.12.3 / 3.11.15; Algorithm):**

| Model | stop_timeout | cancel_grace | min escalation elapsed | min effective grace | min total |
|---|---|---|---|---|---|
| A (early-tolerant) | 0.1 | 0 | **0.0713** / 0.0716 | 0.0000 | 0.0713 |
| A | 0.1 | 0.005 | 0.0713 / 0.0715 | 0.0102 / 0.0102 | 0.0816 |
| A | 0.1 | 0.03 | 0.0714 / 0.0713 | 0.0306 / 0.0306 | 0.1020 |
| A | 0.1 | 0.1 | 0.0714 / 0.0713 | 0.1021 / 0.1020 | 0.1735 |
| **B (selected)** | 0.1 | 0 | **0.1019** / 0.1017 | 0.0000 | 0.1019 |
| B | 0.1 | 0.005 | 0.1018 / 0.1020 | 0.0102 / 0.0102 | 0.1120 |
| B | 0.1 | 0.03 | 0.1019 / 0.1020 | 0.0306 / 0.0306 | 0.1325 |
| B | 0.1 | 0.1 | 0.1020 / 0.1021 | 0.1020 / 0.1020 | 0.2040 |

Model A escalated up to 28 ms (of a 100 ms window) early. Model B was never early. Zero for both values is "immediate" in both models.

**Cost of Model B (F-16).** Because deadlines are absolute, escalation lateness is subtracted from the post-escalation window. Measured: with the loop blocked 0.5 s across a 0.2 s envelope, abandonment was observed at 0.55 s; both phases were then due in one `_advance()`, so the child gets no post-escalation turn (inferred from the algorithm). Alternative: rebase `abandon_at` on the actual escalation time (Q-B15). Recommendation: keep absolute.

**Not verified:** the real Windows clock resolution (`ci.yml` now runs a Windows job, but none of this was run there); non-stdlib loops such as uvloop (`TIMER_SLACK_S` must be overridable, and a loop whose timers can run earlier than one resolution would break the contract); CPython 3.13 and later. These are Unverified.

## 13. Caller cancellation and concurrent callers

**Recommended contract B2 (owner decision Q-B10).**

- A caller cancelled during `stop()` receives its own `CancelledError` unchanged (I5). `asyncio.wait()` never cancels the child, so the child's cleanup is not interrupted by the caller's cancellation.
- The watchdog's two timers stay armed. Escalation and abandonment proceed **without any caller** (algorithm tests T-B2, T-B28, T-B42).
- Concurrent callers share one set of deadlines, one initial cancel, one escalation and one finalization; each waits until `abandon_at + TIMER_SLACK_S` and returns the same sticky outcome (T-B5, T-B6).
- Cancellation accounting: the watchdog never calls `uncancel()`. After a request, `cancelling()` equals the number of `cancel()` calls even if the child suppressed it (observed 1 / 2 / 2). Python's documentation says user code should not generally call `uncancel()`. The child owns its own accounting.
- **Option A (v2.3-style, for comparison only):** a cancelled caller leaves the child supervised only by later callers. Recorded in the v2.4 package (reproduced by the earlier session; not re-run here): a cancelled sole caller left the watchdog STOPPING indefinitely and a cancel-suppressing child never escalated. B2 must not be silently replaced by A.
- Correction to earlier text: B2 reaps the child **only when the child actually completes**.

## 14. Late takeover and boundary precedence

**Rule (Q-B8, recommended Option B):** the first caller fixes the deadlines; later callers reuse them and never restart or extend them. The first observed `task.done()` state at an `_advance()` decision point determines completion precedence. **No extra scheduling turn is granted to the child.** Exact concurrent boundary ordering between a completion and a timer callback is not guaranteed; scheduler independence is **not** claimed.

| Trace | Situation | Required behaviour (all executed on the toy) |
|---|---|---|
| 1 | Escalation overdue, abandonment not yet due, timers never ran | Escalate **before** waiting, then wait only the remaining time (cancel_calls 2 within 50 ms; v2.4 gave 1) |
| 2 | Both deadlines overdue | Escalate, abandon, return `TIMED_OUT` with **no scheduling turn** (a `call_soon` sentinel did not run) |
| 3 | Escalation already done by its timer; abandonment overdue, its timer not executed | Abandon at once; no second escalation; no extra turn |
| 4 | Child already done, done-callback pending | Finalize in `stop()`: `STOPPED`, `cancel_calls == 0` |
| 5 | Concurrent callers at the same deadline | One abandonment, one escalation, same outcome |

**Cost of Option B:** a child that would have finished one turn later is recorded `TIMED_OUT` and later completes into STOPPED with the sticky outcome. **Option A** (one extra turn before deciding) makes the result depend on ready-queue contents and effectively extends the deadline by a turn; it stays documented for comparison.

## 15. Complete finalizer contract

`_on_done(task)` is the registered done-callback; it calls `_finalize(task)` and logs (never raises) any `Exception`.

```text
_finalize(task):
  if _finalized or task is not _task: return        # repeated or late callbacks are no-ops
  if not task.done(): log; return
  # stage 1: classification, retrieval AT MOST ONCE
  if task_result is None:
      try:   cancelled -> ("cancelled", None) else exc = task.exception(); ("finished" if exc is None else "error", exc)
      except CancelledError: ("cancelled", None)
      except Exception as e:  ("error", e); log "retrieval failed"        # diagnostic failure is recorded, never lost
      task_result, child_exception = ...
  # stage 2: commit (assignments, plus guarded timer cancels)
  cancel timers (each guarded; a failure is logged and the stale handle is inert)
  if _outcome is None: _outcome = CHILD_ERROR if task_result == "error" else STOPPED
  _task = None; _loop = None; _state = STOPPED
  _finalized = True                                  # LAST
  after the commit: log (a logging failure is swallowed)
```

- **Sticky outcome:** a child that ends after ABANDONED keeps `TIMED_OUT`; its result is still retrieved so no "exception never retrieved" message is produced.
- **Recovery:** if a `BaseException` escapes stage 2 (simulated with `KeyboardInterrupt`), `_finalized` stays False, `task_result` is kept, and the next `_advance()` or `stop()` completes the commit **without re-retrieving** the exception (`exception_calls` unchanged). Executed on the toy.
- **Failure matrix (each injected on the toy):** exception retrieval failing → state STOPPED, outcome CHILD_ERROR, one retrieval attempt; timer cancel failing → STOPPED, error logged; logging failing → lifecycle unaffected; repeated or late callbacks → one commit.
- I14: `_advance`, `_finalize` and `_on_done` do not raise `Exception`; `BaseException` propagates and leaves a recoverable state.

## 16. ABANDONED ownership, retention and shutdown

ABANDONED means the supervision deadline is exhausted. The child may still be alive.

- **Ownership:** the watchdog keeps `_task` and `_loop` and keeps the done-callback registered. Timers are released. Later `stop()` calls return `TIMED_OUT` and issue no cancel. When the child eventually ends, the finalizer retrieves its result and moves to STOPPED with the outcome still `TIMED_OUT`.
- **No forced termination exists in asyncio.** The watchdog reaps the child only if it completes. No claim of termination, reaping or leak-freedom is made.
- **Retention (F-13, I18):** nothing in the watchdog keeps an ABANDONED watchdog reachable. Reproduced on both interpreters: a child awaiting an object reachable only from itself was collected together with the watchdog ("Task was destroyed but it is pending!"); a child with a pending loop timer was retained. Python's documentation states the loop keeps only weak references to tasks. **The owner must hold abandoned watchdogs** (for example in an owner-held collection keyed by `state`). An intentionally retained ABANDONED child is not a leak.
- **Loop closure (F-05):** `loop.close()` discards pending timers without running them. A watchdog in STOPPING stays in STOPPING forever; a later `stop()` from another loop raises `RuntimeError`. Ownership is then orphaned.
- **Process shutdown (F-06):** `asyncio.run()` and `Runner.close()` cancel every task and wait for all of them with no timeout. Reproduced (3.11.15 and 3.12.3, subprocess): an abandoned cancel-suppressing child hangs shutdown; a child that exits after 1.0 s lets it end in about 1.0 s; an owner that enumerates abandoned watchdogs and terminates the process explicitly exits in 0.17 s.
- **Required owner contract (a requirement on the owner, not delivered by C-b):** retain abandoned watchdogs; at shutdown enumerate them, report them, and apply a bounded policy. Options (Q-B14): **S1** wait indefinitely (asyncio's default; can hang); **S2** report, wait a bounded time, then terminate the process explicitly (demonstrated); **S3** run children that cannot be trusted to cancel in a separate process (out of C-b's scope). **Recommendation: S2**, to be specified with C-d.

## 17. Exception propagation matrix

| Operation | Raised | Notes |
|---|---|---|
| Construction | `TypeError` (non-number, `bool`), `ValueError` (non-finite, negative, envelope exceeded) | before any state exists |
| `start()` | `RuntimeError` (not IDLE; no running loop) | state unchanged |
| `start()` | anything from the factory or `create_task` | after rollback: coroutine closed, state IDLE |
| `stop()` | `RuntimeError`: wrong loop (RUNNING/STOPPING/ABANDONED); self-call; during `start()`; non-finite computed deadline | **no mutation**; may replace an in-flight exception in a `finally` with the original as `__context__` |
| `stop()` | infrastructure exceptions from `call_at` or `task.cancel()` (for example `OSError`) | after full rollback; state RUNNING; the exception propagates |
| `stop()` | the caller's `CancelledError` | unchanged; supervision continues (B2) |
| `stop()` | **never** the child's exception | recorded in `child_exception`, logged once |
| `_advance`, `_finalize`, `_on_done` | none (`Exception` is caught and logged) | `BaseException` propagates and leaves a recoverable state |
| Logging | failures swallowed | never alter the lifecycle |

## 18. Runtime compatibility and task-factory requirements

- **Python:** the project requires ≥ 3.11. Algorithm validation ran on CPython **3.11.15 and 3.12.3** (Linux), including asyncio debug mode with `-X dev -W error`. 3.13 and later: Unverified.
- **Eager task factory** (3.12+): supported under these requirements. `start()` sets `_state` and `_loop` before task creation; `_task` is None during the child's first segment; inside that window `stop()` raises `RuntimeError`, `start()` raises, and `state` reads RUNNING; a child that finishes or fails in its first segment is classified normally; a creation failure closes the coroutine. Executed on 3.12 only (T-B37); on 3.11 the factory does not exist.
- **Custom task factories:** the factory must return an `asyncio.Task`-compatible object providing `cancel()`, `done()`, `cancelled()`, `exception()` and `add_done_callback()`. A factory that executes code eagerly must not call `stop()` re-entrantly. The test suite uses a counting `Task` subclass as the supported-substitute example. Other factories: Unverified.
- **Other loops:** uvloop, `ProactorEventLoop` (Windows), trio-asyncio: Unverified.

## 19. L-1 integration limitation (preserved exactly)

The three existing `WorkflowRuntime` call sites (`runtime.py` lines 523, 568, 649) remain unchanged in C-b. The three failure states stay separate.

**Site :523, validation failure.** At the join: graph created; root RUNNING; status event emitted; `_total_failures` incremented; no `workflow.started`; no execution terminal events; no `workflow.completed`. After caller cancellation: `execute()` raises `CancelledError`; root remains RUNNING; terminal workflow events remain absent; the failure result is lost.

**Site :568, unexpected `_execute_from` exception.** At the join: `workflow.started` emitted; node events through the failure; root RUNNING; `_total_failures` incremented. After caller cancellation: `execute()` raises `CancelledError`; graph and events remain at their join state; no `execution.failed`; no `workflow.completed`; the failure result is lost.

**Site :649, normal end.** At the join: root terminal; `execution.completed` or `execution.failed` emitted; `workflow.completed` not yet emitted. After caller cancellation: `execute()` raises `CancelledError`; execution appears complete at one level while `workflow.completed` is missing; the result is lost.

**Restrictions:** no cancellation-integration-closure claim; no claim that `WorkflowRuntime.execute()` still meets its never-raises contract; C-b alone is not a completed cancellation solution; **C-d remains a required follow-on gate.** B2 reaps the child only when the child actually completes.

## 20. Complete test matrix

**Accounting rules.** Watchdog-owned timers are counted separately from `asyncio.wait()` internal handles; Task creation is separate from Future creation; an intentionally retained ABANDONED task is not a leak; generous margins (≥ 100 ms) except where exact clock semantics are the subject; the toy is algorithm evidence only.

**Status key.** *Alg-run* = executed on the toy, 3.11.15 and 3.12.3 (3.12 only where noted). *Prod-req* = a production test is required and **has not been executed**. *Int-req* = integration run required, **not executed**. No row is production-verified.

### Retained v2.4 tests T-B1 … T-B30 (original purposes and state assertions retained)

| ID | Purpose | Invariants | Status |
|---|---|---|---|
| T-B1 | prompt child; `stop()` → STOPPED; task and timers cleared; `cancel_calls == 1`; no exception retrieval; no new tasks | I3, I4, I6 | Alg-run; Prod-req |
| T-B2 | child held in cleanup; caller cancelled during the join (long bounds): caller `cancelled()`, `cancelling() == 1`, `cancel_calls == 1`, STOPPING, task owned, cleanup uninterrupted | I5, I14 | Alg-run; Prod-req |
| T-B3 | `try/finally: await stop()` cancelled twice: second cancel propagates, `cancelling() == 2`, `cancel_calls == 1` | I5 | Alg-run; Prod-req |
| T-B4 | cancel-suppressing child, small bounds: `TIMED_OUT`; ABANDONED once; `cancel_calls == 2`. **Corrected:** elapsed ≥ `stop_timeout + cancel_grace` (not-before), upper bound only generous | I4, I10, I11, I15 | Alg-run; Prod-req |
| T-B5 | 3 concurrent callers, child swallows the first cancel: all STOPPED, `cancel_calls == 2`, one finalization | I4, I6 | Alg-run; Prod-req |
| T-B6 | 2 concurrent callers, child held in cleanup: `cancel_calls == 1`, one finalization | I4, I6 | Alg-run; Prod-req |
| T-B7 | child raises in cleanup; variant after `TIMED_OUT`: CHILD_ERROR or sticky TIMED_OUT; one retrieval | I6, I7, I13 | Alg-run; Prod-req |
| T-B8 | already done (returned, raised, cancelled): `cancel_calls == 0`; no timers | I8 | Alg-run; Prod-req |
| T-B9 | IDLE `stop()` then `start()`; double start; start after completion or stop: `RuntimeError`, state unchanged | I1 | Alg-run; Prod-req |
| T-B10 | in-flight `ValueError`/`CancelledError` in `try/finally: await stop()`: the in-flight exception wins; an I13 `RuntimeError` replaces it with the original as `__context__` | I13 | **Prod-req (not run on the toy)** |
| T-B11 | `stop()` on a quiescent child changes no token, event or graph | I3 | **Prod-req (needs the real graph)** |
| T-B12 | the real `_run()` held at each await. I1 `sleep(interval)`: graph unchanged, no watchdog events, token not set. I2 `graph.snapshot()`: same. I3 root's `execution.node.failed` emit: root FAILED, that event absent or persisted-not-broadcast, work node RUNNING, token not set. I4 work node's emit: root FAILED with its event, work node FAILED in graph with event absent or persisted-not-broadcast, token not set. I5 `record_recovery` emit (staged extension): nodes RECOVERING, event absent, token not set. **Prohibited:** token set; any node COMPLETED or a status regression; duplicate events for a node; an event persisted without its preceding graph write; any change attributable to `stop()`. Partial states asserted as current behaviour (H7/C-g), no rollback assumed | I3 | **Prod-req (needs the real watchdog)** |
| T-B13 | the real watchdog under debug: real `ProgressMonitor`, `ExecutionGraph`, `EventStream` on a temp store; `PYTHONASYNCIODEBUG=1`, `-W error::RuntimeWarning -W error::ResourceWarning`, handler receives zero calls; healthy run (≥ 2 real `inspect()` cycles at 0.05 s, then `stop()`); child-error run (`inspect()` raises later: CHILD_ERROR, one retrieval, one WARNING); one injection run (T-B12 I4) | I6, I13 | **Prod-req** (toy debug run done: Alg-run) |
| T-B14 | child finishes late after `TIMED_OUT`: STOPPED, outcome stays TIMED_OUT, no cancel | I7, I11 | Alg-run; Prod-req |
| T-B15 | late callers: (a) after both deadlines → `TIMED_OUT`, **no scheduling turn**; (b) child already done → STOPPED; (c) between deadlines; (d) deadlines unchanged | I8, I10 | Alg-run; Prod-req |
| T-B16 | any path: no Task created by `stop()`; ≤ 2 watchdog-owned timers; no driver. **Corrected accounting** (see rules) | I3, I14 | Alg-run; Prod-req |
| T-B17 | child finishes in the same turn before its callback, then `stop()`: `cancel_calls == 0`, STOPPED, one finalization | I8 | Alg-run (= T-B31) |
| T-B18a–c | completion well before the escalation deadline / between the deadlines / well after abandonment | I4, I11 | Alg-run; Prod-req |
| T-B19 | wrong loop while RUNNING/STOPPING/ABANDONED; IDLE and STOPPED from any loop; marshalled call | I2, I13 | Alg-run (= T-B44); Prod-req |
| T-B20 | invalid configuration (negative, NaN, infinite, `bool`, non-number, envelope exceeded) raises at construction; zero allowed. **Added:** `stop_timeout == 0` semantics (Q-B13) | I4 | Alg-run; Prod-req |
| T-B21a–d | cancelled child on the callback path; `stop()` finalizing first; repeated finalize; finalizer on a pending task | I6, I16 | Alg-run (via T-B36, T-B17); Prod-req |
| T-B22 | non-finite computed deadline: `RuntimeError`, state RUNNING, no cancel, no timers | I13 | Alg-run; Prod-req |
| T-B23 | `stop()` immediately after `start()`: body never runs; `task_result == cancelled`; `cancel_calls == 1` | I4 | Alg-run; Prod-req |
| T-B24 | child calls `stop()` on itself: `RuntimeError`, `cancel_calls == 0`, child ends CHILD_ERROR | I12 | Alg-run; Prod-req |
| T-B25 | the three real `WorkflowRuntime` sites (§19): hold the join with a gated slow-cancel child, cancel the workflow task, assert the exact per-site states. **Added:** a **cooperative** child (ends on cancel) and a **non-cooperative** child (suppresses cancel) per site | L-1 | **Int-req (not executed)** |
| T-B26 | child with cleanup slower than `stop_timeout`: escalation interrupts the cleanup (intended) | I4, N5 | Alg-run; Prod-req |
| T-B27 | `stop()` on a never-started watchdog, then `start()`: `NOT_STARTED`, STOPPED, sticky, `start()` raises (fails on v2.3's pseudocode) | I1, I7 | Alg-run; Prod-req |
| T-B28 | child enters slow cleanup after the first cancel; the sole caller is cancelled: at the escalation deadline `cancel_calls == 2`; variant (b) cancel-suppressing child → ABANDONED by timers | I5, I14 | Alg-run; Prod-req |
| T-B29 | abandoned child later completes (returns / raises): retrieved once; `task_result`/`child_exception` set; STOPPED; sticky TIMED_OUT; collectable | I6, I7 | Alg-run; Prod-req |
| T-B30 | a timer fires early by up to the clock resolution. **Corrected for Model B:** it must never take a phase before its deadline and must never leave abandonment missed; the plain-comparison variant is retained as a mutation that must fail | I15 | Alg-run (with T-B39) |

### New tests (IDs T-B31 … T-B48)

| ID | Purpose | Invariants | Status |
|---|---|---|---|
| T-B31 | done child before its done-callback, then `stop()`: STOPPED, `cancel_calls == 0`, one commit; cancellation-completion variant | I8 | Alg-run; v2.4 order reproduced as failing; Prod-req |
| T-B32 | late caller before abandonment (traces 1–3, 5 of §14); no extra scheduling turn (sentinel); deadlines unchanged | I8, I10, I11 | Alg-run (white-box: timers cancelled, deadlines moved); Prod-req |
| T-B33 | first `call_at` fails: RUNNING, no cancel, no timers; retry works | I13, G6 | Alg-run; Prod-req |
| T-B34 | second `call_at` fails: timer 1 rolled back; rollback-`cancel()` failure logged and inert | G6 | Alg-run; Prod-req |
| T-B35 | initial `task.cancel()` fails: timers rolled back, no recorded request; retry works (cancel called twice in total, documented) | G6 | Alg-run; Prod-req |
| T-B36 | finalizer fault injection: retrieval, timer cancel, logging failing; partial finalization recovery; repeated callbacks | I6, I14, I16 | Alg-run; Prod-req |
| T-B37 | eager task factory: window invariants; immediate finish and error; factory failure | I1, I3 | Alg-run on **3.12 only**; Prod-req |
| T-B38 | same-time completion versus timers: outcomes restricted to {STOPPED, TIMED_OUT}, one commit; **no ordering asserted** | I8, N6 | Alg-run (40 trials: both outcomes observed); Prod-req |
| T-B39 | sub-resolution grace: zero; positive below resolution; equal; greater; both deadlines due in one `_advance` | I15, I17 | Alg-run (matrix in §12); Prod-req |
| T-B40 | indefinitely pending abandoned child: ABANDONED, `TIMED_OUT`, task retained, unfinalized, no false completion claim | I11, I18 | Alg-run; Prod-req |
| T-B41 | runtime shutdown interaction (subprocess, hard timeout) | N3, F-06 | Alg-run (4 modes × 2 interpreters); Prod-req |
| T-B42 | caller cancelled during `asyncio.wait`: propagates; no extra cancel; child not cancelled by the wait; timers stay armed | I5, I14 | Alg-run; Prod-req |
| T-B43 | post-abandonment completion (returns and raises) | I6, I7 | Alg-run (with T-B14/T-B29); Prod-req |
| T-B44 | wrong-loop and stopped-lifecycle matrix incl. `run_coroutine_threadsafe` | I2 | Alg-run; Prod-req |
| T-B45 | **real cancellation-latency measurement** of the production watchdog, separate from T-B12 correctness. Record: environment, Python version, OS, clock resolution, workload, repetition count, raw observations, summary statistics, limitations. Toy numbers are not production latency evidence | Q-B9 | **NOT EXECUTED** |
| T-B46 | `stop_timeout == 0`: escalation elided; coalescing demonstrated; both zero → immediate `TIMED_OUT` without yielding | I4, I17, F-14 | Alg-run; Prod-req |
| T-B47 | retention: collected versus retained ABANDONED watchdog (F-13) | I18 | Alg-run; Prod-req |
| T-B48 | model-based randomized lifecycle fuzz (120 scenarios, state-table invariants sampled every 3 ms, sticky outcome, at most 2 cancels, one commit) | I1–I11, I16 | Alg-run (24,240 and 24,120 samples, no violation) |

Also executed on the toy: the v2.4 defect reproductions (F-01, F-02, F-03), cancellation accounting (F-10), `start()` failure rollback (F-09), and the liveness experiments (F-05).

**Mutation requirement for production:** the production suite must fail against (a) the v2.4 `_advance` order, (b) wait-before-advance, (c) plain-`≥` comparisons with exact timers, (d) an early-tolerant comparison, (e) rollback removed, (f) `_finalized` set before the commit, and (g) an unelided zero-timeout escalation. The toy's reproductions of (a)–(c) failed as expected; (d)–(g) are specified, not run.

## 21. Evidence classification and acceptance criteria

**Evidence inventory (this package):**

| Claim | Class |
|---|---|
| State machine, pseudocode, invariants, exception matrix | Algorithm (reasoning + toy) |
| 33 scenarios pass on 3.12.3, 32 on 3.11.15 (T-B37 needs 3.12); also pass in asyncio debug mode with `-X dev -W error`; 120-scenario fuzz with no violation | Algorithm |
| v2.4 defects F-01, F-02, F-03 reproduced; F-06, F-13, F-14 reproduced | Algorithm |
| CPython source and documentation statements (§3) | External |
| Current `stop()` behaviour; call-site lines; blob prefixes | Source |
| Anything about the real `GraphExecutionWatchdog` or `WorkflowRuntime` | **Unverified** (no Production or Integration evidence) |

**Acceptance criteria (all required before implementation could be considered; acceptance belongs to the owner):**

1. Owner decisions Q-B8, Q-B10, Q-B11, Q-B12, Q-B13, Q-B14, Q-B15 recorded; Q-B9 either measured (T-B45) and decided, or explicitly left provisional.
2. Production tests T-B1…T-B44, T-B46, T-B47 pass against the real watchdog on every supported interpreter, plus the §20 mutation set failing as specified.
3. T-B45 executed and its raw record kept.
4. T-B25 executed through the real call sites with cooperative and non-cooperative children (integration).
5. The owner shutdown contract (§16) is specified for C-d or an equivalent gate.
6. Prerequisite order respected (§25).

## 22. Owner-decision register

Recommendations are mine; **none is accepted.**

| ID | Decision | Recommendation | Conditions / notes | Status |
|---|---|---|---|---|
| Q-B8 | Late takeover | **Option B** (no extra scheduling turn; reworded without scheduler-independence claims) | Option A stays documented | OPEN — owner |
| Q-B9 | Envelope (`MAX_STOP_ENVELOPE_S`, defaults) | Keep provisional 1.0 s + 1.0 s; define MAX ≥ the accepted defaults' sum; **measure** first (T-B45); no 30 s value by analogy | Separate functional verification from latency measurement | **OPEN** |
| Q-B10 | Timer-driven supervision (B2) | **B2**, conditional on: timer installation failure-safe (designed, toy-validated); owner loop operational (a **precondition**, not a guarantee); task owned after abandonment (yes, with owner retention); indefinite pending defined (§16); shutdown consequences acknowledged (F-06); no forced-termination claim (none made) | Option A documented, not silently reverted to | OPEN — owner |
| Q-B11 | C-b before C-d | **Land back-to-back**, unless an **enforceable** release hold exists covering production release, deployment, packaging and distribution, and any other route by which C-b-only behaviour could reach users; an informal warning is insufficient | | OPEN — owner |
| Q-B12 | Awaitable observability (a Future resolved at finalization) | **Defer**: polling `state` suffices for C-b; adding a Future creates no task but widens the API | Revisit with C-d | OPEN — owner (engineering default: defer) |
| Q-B13 | `stop_timeout == 0` semantics | **Elide** the redundant escalation `cancel()` (cancelling stays 1); alternatives: reject 0, or allow the coalescing | F-14, T-B46 | OPEN — owner |
| Q-B14 | Shutdown policy for abandoned children | **S2** (report, bounded wait, explicit termination); S1 and S3 as alternatives | Specified with C-d; required before any production release of B2 | OPEN — owner |
| Q-B15 | Absolute versus rebased post-escalation grace | **Absolute** (backward compatible, deterministic); rebased gives a true minimum post-escalation window but lets the total envelope stretch under a loaded loop | F-16 | OPEN — owner |

## 23. Unresolved questions and residual risks

- No production or integration evidence exists. All results are toy results; a defect in the production code or the real call sites is possible regardless of the toy.
- Cancellation latency (Q-B9) is unmeasured.
- Windows clock resolution, non-stdlib loops, and CPython 3.13+ are unverified.
- Hosted-loop liveness (blocked loops) is documented, not mitigated.
- Process-shutdown hang (F-06) and retention (F-13) are **not solved by C-b**; they need the owner contract (Q-B14).
- `T-B38` cannot assert boundary ordering; only the allowed outcome set is testable.
- The raised-`cancel()` retry leaves `cancelling()` at 2 (T-B35); asyncio offers no way to undo it.
- L-1: the three call sites still lose results on caller cancellation until C-d.
- An abandoned child holding external resources keeps them; the watchdog cannot release them.

## 24. v2.4 → v2.5 change log

1. `_advance()` order: finalized → no task → **done** → not requested → escalate → abandon (F-01).
2. `stop()` reconciles with `_advance()` before any wait; waits only while STOPPING; no extra turn (F-02).
3. Clock contract changed from early-tolerant (Model A) to **not-before (Model B)** with `TIMER_SLACK_S = resolution + 1 ms` (F-03, F-15). I15 rewritten; `due()` removed.
4. State table: ABANDONED no longer requires the abandonment timer to have fired.
5. Transactional `_request_stop` with the irrevocable cancel last (F-08).
6. Two-stage finalizer with one commit point and recovery (F-07).
7. Normative `start()` (F-09) and an eager-window rule.
8. Exception matrix extended (F-12); I13 and I14 reworded.
9. ABANDONED ownership, retention and shutdown specified (F-04, F-06, F-13); invariants I16–I18 added.
10. Zero-`stop_timeout` escalation elision proposed (F-14); absolute-deadline consequence documented (F-16).
11. Test matrix: T-B1…T-B30 retained, T-B4/T-B16/T-B20/T-B25/T-B30 corrected, T-B31…T-B48 added.
12. Evidence classes applied to every claim; no toy result is promoted.
13. New open decisions Q-B12…Q-B15.

## 25. Next-stage authorization requirements

**Implementation is not authorized and this document does not request it.** Before any implementation could begin:

1. The owner reviews v2.5 and records decisions Q-B8…Q-B15 (or leaves them explicitly provisional).
2. The owner gives a separate, explicit authorization naming the scope. The agreed order is C-e (done), then **C-a**, then C-b, then C-c with C-d; C-a needs its own explicit authorization first.
3. A fresh baseline check of `main`, `runtime.py` and `watchdog.py` against §3, and of #32/#33.
4. The production test plan (§20) and the shutdown contract (§16) are accepted as the entry gate.
5. Nothing may reach users as C-b-only behaviour unless Q-B11's conditions hold.

---

# Pass A, Pass B, Pass C (independent consistency checks)

## Pass A — algorithm versus state model

| Branch | Preconditions | Permitted mutations | Resulting state | Errors | Concurrency and timer interaction |
|---|---|---|---|---|---|
| `start()` not IDLE | any | none | unchanged | `RuntimeError` | none |
| `start()` no loop | IDLE | none | IDLE | `RuntimeError` | none |
| `start()` creation fails | IDLE | `_loop`, `_state` then rolled back | IDLE | propagates after `coro.close()` | await-free; no callback registered |
| `start()` succeeds | IDLE | `_loop`, `_state`, `_task`, callback | RUNNING | — | eager first segment runs before `_task` is set; `stop()` rejects |
| `stop()` IDLE | IDLE | `_outcome` | STOPPED | — | none |
| `stop()` STOPPED | STOPPED | none | STOPPED | — | none |
| `stop()` early checks | RUNNING/STOPPING/ABANDONED | none | unchanged | `RuntimeError` (loop, start window, self) | before any mutation |
| `_advance` done | task done | finalization commit | STOPPED | none (`Exception` logged) | idempotent; timers cancelled in the commit; a later timer firing is a no-op |
| `_advance` not requested | RUNNING, pending | none | RUNNING | — | first `stop()` caller proceeds to arm |
| `_request_stop` | RUNNING, pending | timers, `cancel()`, then commit | STOPPING | infra errors after rollback | await-free; commit is assignments only |
| `_advance` escalate | STOPPING, due, not escalated | `_escalated`, cancel unless elided | STOPPING | cancel failure logged | flag set first, so never retried |
| `_advance` abandon | STOPPING, due | state, outcome, timers | ABANDONED | none | whichever of timer or caller observes it first; one transition |
| `stop()` wait loop | STOPPING | none | STOPPING until `_advance` changes it | caller's `CancelledError` | `asyncio.wait` never cancels the child; timers stay armed |
| `_finalize` stage 1 | done task, `task_result is None` | classification only | RUNNING/STOPPING/ABANDONED (unchanged) | retrieval failure recorded | at most one retrieval |
| `_finalize` stage 2 | stage 1 done | commit, `_finalized` last | STOPPED | `BaseException` leaves recoverable state | repeated callbacks no-op |

**Result.** No branch writes a state the table forbids. This was also checked mechanically: a state-table checker ran against the toy after each of the sampled points in 120 randomized scenarios (24,240 samples on 3.12, 24,120 on 3.11), with zero violations (Algorithm; the sampling is not exhaustive).

## Pass B — invariants versus tests

| Invariant | Falsifying test(s) |
|---|---|
| I1 | T-B9, T-B27 |
| I2 | T-B19 / T-B44 |
| I3 | T-B1, T-B11, T-B16 |
| I4 | T-B5, T-B6, T-B46, T-B48 (≤ 2 cancels) |
| I5 | T-B2, T-B3, T-B42 |
| I6 | T-B7, T-B21, T-B36, T-B48 |
| I7 | T-B14, T-B29, T-B43 |
| I8 | T-B8, T-B17/T-B31, T-B38 (allowed set only) |
| I9 | **Uncovered by behaviour.** Proposed structural production test: assert by AST that `_advance`, `_request_stop` and the first-caller section contain no `await`; the `call_soon` sentinel in T-B32 shows no loop turn on one path only |
| I10 | T-B4, T-B15, T-B32 |
| I11 | T-B4, T-B15(d), T-B48 |
| I12 | T-B24 |
| I13 | T-B10, T-B22, T-B33–T-B35 (matrix §17) |
| I14 | T-B16, T-B36, T-B42; AST check for `shield`/`uncancel` absence (**proposed**) |
| I15 | T-B30, T-B39 (matrix in §12), mutation (c)/(d) |
| I16 | T-B36, T-B21 |
| I17 | T-B39, T-B46 |
| I18 | T-B40, T-B47 |

**Tests mapped to invariants:** every test in §20 carries its invariant column. **Uncovered invariants, stated explicitly:** I9 and the "no `shield`/`uncancel`" half of I14 need the proposed structural tests; I2's thread-safety half is documented, not provable by a test. **No test claims more than the design permits:** T-B38 asserts an allowed outcome set, not an ordering; T-B45 is marked not executed; no toy row is labelled production.

## Pass C — lifecycle and shutdown

| Path | Owner at each step | False success? | Unretrieved exception? | Silently abandoned cleanup? |
|---|---|---|---|---|
| Natural completion (RUNNING→STOPPED) | watchdog until the commit | No (G1; T-B17) | No (stage 1 retrieves once) | n/a |
| Child error | watchdog until the commit | No: CHILD_ERROR, never STOPPED | No | n/a |
| Stop, child cooperates (STOPPING→STOPPED) | watchdog | No | No | No |
| Stop, escalation resolves it | watchdog | No | No | Cleanup may be **interrupted** by the escalation (N5, T-B26) — documented, not silent |
| Abandonment, child later completes | watchdog (ABANDONED keeps the task) | No: outcome stays TIMED_OUT | No (T-B29) | Documented |
| Abandonment, child never completes | watchdog retains the task; **owner must retain the watchdog** | No: no completion claimed | n/a (not done) | **Yes by nature** (N1), reported by one ERROR log and visible as ABANDONED |
| Caller cancelled | watchdog (timers) | No | No | No |
| Concurrent stops | watchdog | No | No | No |
| Finalizer failure | watchdog; recovery by the next `_advance` | No | Retrieval is attempted once and failures recorded | n/a |
| **Loop shutdown / `loop.close()` while STOPPING or ABANDONED** | **Orphaned: no owner is defined by C-b** | State frozen non-terminal; no success claimed | The pending child is destroyed or hangs shutdown (F-06) | Yes |
| Interpreter shutdown (`asyncio.run`) | the runner cancels and waits without a timeout | n/a | n/a | An abandoned child can hang the process |
| Dropped last reference to an ABANDONED watchdog | **Undefined** unless the owner retains it | n/a | Child may be collected pending (F-13) | Yes |

**Finding of Pass C.** Four rows have an owner that C-b cannot define (loop closure, interpreter shutdown, dropped reference, a never-ending child). No row produces a false success state or an unretrieved exception **inside the watchdog's contract**. The statement "no lifecycle path has an undefined owner" is therefore **not** claimable for C-b alone; it becomes claimable only if the owner contract in §16 (Q-B14) is accepted and implemented. This is stated in §1 (N3, N4), not hidden.

---

# D. Final acceptance assessment

**READY FOR OWNER DECISIONS.**

Basis: every normative element the assignment lists is specified; the algorithm is self-consistent against its state table (Pass A); every invariant has a falsifying test or an explicitly proposed one (Pass B); the lifecycle trace found no false-success or unretrieved-exception path inside the watchdog (Pass C).

Why this is not stronger: there is **no production or integration evidence**; Q-B9 latency is unmeasured; shutdown and retention need the owner contract; and eight owner decisions are open. **Not ACCEPTED.** I did not use the NO PASS label because the remaining items are owner decisions and evidence gates, not missing design.

# E. Owner decisions (recommendation ≠ acceptance)

See §22. In one line each: Q-B8 Option B; Q-B9 keep defaults provisional and measure; Q-B10 B2 with the six conditions; Q-B11 back-to-back landing unless an enforceable hold; Q-B12 defer; Q-B13 elide the zero-timeout escalation; Q-B14 shutdown policy S2; Q-B15 absolute grace. **All OPEN.**

# F. Authorization status

**Implementation remains unauthorized.** No branch, commit, pull request, push or repository file was created or changed for this work; `main` and the handoff branch were only read. The prototypes and logs are outside the repository (attachments).

---

# Execution record

**Inspected (read-only):** `main` `e08f77e8…`; `core/workflow/runtime.py` and `core/runtime/watchdog.py` (blob prefixes and the lines named in §3); the handoff, the verbatim assignment and the verbatim v2.4 package on the handoff branch; CPython 3.11.15 and 3.12.3 `asyncio` sources (`base_events.py`, `tasks.py`, `runners.py`).

**Researched:** Python documentation and source on cancellation, `uncancel`, task retention, `asyncio.run` and `Runner`; background material on structured concurrency (Smith, AnyIO, PEP 789). Upstream issues gh-102780, gh-97696 and issue 104144 were **not** re-verified.

**Executed (all on the toy, outside the repository):** 33 scenario functions (3.12.3) and 32 (3.11.15; T-B37 skipped), normal and in asyncio debug mode with `-X dev -W error`; the Model A/B matrix; a 120-scenario fuzz with a state-table invariant checker; liveness, retention and coalescing experiments; the shutdown probe (4 modes, both interpreters, subprocess hard timeout). Reproduced v2.4 defects F-01, F-02, F-03 and demonstrated F-06, F-13, F-14. One toy bug was found and fixed during the work (a duplicate directory name in a test); one design refinement came from the data (slack changed from 2× resolution to resolution + 1 ms after the first matrix run).

**Not executed:** anything against the production `GraphExecutionWatchdog` or `WorkflowRuntime`; T-B45; Windows; CPython 3.13+; uvloop; the production mutation set (d)–(g).

**Files:** `c-b-v25-validation-log.txt` (raw output) and `c-b-v25-prototypes.zip` (toy, scenarios, experiments, probes; stdlib only).
