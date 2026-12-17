# Update — December 14, 2026 (v19, on top of v18, v17, v16, v14 and v13). Read this before the v8 text below.

Where this update and v8 disagree, this update is newer. Re-verify against the remote before acting.

## December 14 delta (read before v13)
- **#143 MERGED** (`18db156`): the Oct report now records the owner's Firefox-on-Ubuntu click-through. The owner also merged #142 (DEBT-007) meanwhile.
- **#145 MERGED (`41cf1f3`, reviewed head `4d574c8`), carrying #144 (GitHub marked #144 merged too), on the owner's explicit instruction** ("Policy A for now, in the future Policy B. Merge #145 since #144 is included inside it"). `main` = `41cf1f3`, all 9 checks green on it. Contents: POSIX refuse-not-chmod (a token file with any group/other permission bit is refused and left untouched until `ocbrain token --rotate`; effect on existing installs: a hand-made 0644 file or a container secret mounted with a group/other bit is refused after upgrading, mount it 0400) and the running-server privacy re-check (POSIX per request; Windows request-driven, worker thread, one shared flight, `RECHECK_WAIT_S` 2 s then refused; any inspection failure is a remembered refusal). The external reviews' findings were reproduced and fixed first (see the v16 text in git history: a failed inspection used to leave the cached token usable; the inspection used to run on the event loop). Evidence: 17 targeted tests, eight sabotage checks all caught, real POSIX running-server run, Windows runner (one inspection 13-24 ms; event-loop gap 14 ms off the loop vs 264 ms on it; injected timeout 503, 503, then 200). NOT established: a full `main.py` run (chromadb absent); the 1 ms figure is POSIX only.
- **Owner decisions RECORDED on December 14, 2026:** (1) **Policy A for now**: a token is accepted whenever its file is currently private, so after a manual fix or a restart the same token is accepted again though it may have been copied while exposed; rotation is the only revocation. (2) **Policy B in the future**: a token that was ever exposed stays refused until rotated, even across restarts. It needs durable exposure state that does not exist; NOT designed or built; the next DEBT-025 workstream candidate. (3) The POSIX behaviour change from PR #94 is accepted. Recorded in the Windows report and the DEBT-025 register row.

## SCOPE BOUNDARY (given by the owner on December 14, 2026; applies to every later session)
- **Policy A stays closed** unless a CONCRETE DEFECT is found (a reproducible failure, not a preference).
- **Finding 112-01 is its own owner decision** (brief below). It is not bundled with anything else.
- **Do not let the deferred Policy B design or any Windows work (ownership, attacker-controlled directories) expand that scope**, not as a prerequisite, not incidentally. Each is a separate workstream that needs its own go from the owner.

## Finding 112-01: decision brief (nothing implemented; waiting for the owner)
**The gap:** a restart into `required` after an opt-out writes no `api.auth_enabled` record (the code only emits it on a transition seen within one process: `_note_mode`, `previous == disabled`). The audit trail can then show an `api.auth_disabled` with no matching `api.auth_enabled`. It is an audit-completeness gap, NOT a fail-open; before #112 there was no durable record at all. Documented (report A15, section 6) and pinned by `test_a_restart_into_required_mode_writes_no_record_documented_limit`.
**Options:**
- **A. Keep as documented** (current). Cost: none. Leaves the gap.
- **B. Restore the previous mode from the last persisted record at startup** (the reviewer's recommendation; about 60 lines plus tests; `EventStream.query`/`replay` exist, so reading is possible). Side effects to accept: (1) a restart that is STILL disabled would stop writing a fresh `api.auth_disabled` per process start (today each start writes one), a change to the Nov 2 contract; (2) it needs the EventStream path anchored first: the default is the cwd-relative `.data/events/stream.db`, so starting from another directory reads an empty store and the fix silently does nothing, and anchoring moves where existing installs' NEW records land.
- **C. Record the startup mode on every start** (a new event type such as `api.auth_started`): no read needed, complete per-start evidence, but a new event type outside the approved Nov 2 spec and one extra record per start.
**STATUS of 112-01 (three things that must not be conflated):**
- **Decision: DEFERRED, Option A (preserve current behaviour).** The owner forwarded a review recommending A as the answer to the decision question on Dec 14; the review itself states it is not ratification, so treat the choice as "A, no change" (it authorizes nothing, so nothing depends on the distinction).
- **Implementation: none authorized.** Restrictions while deferred: no authentication behaviour change; no EventStream path anchoring; no new event types; no test changes made only to accommodate an unapproved design; no Policy B or Windows work.
- **Technical status: the audit-trail gap REMAINS OPEN.** Do not mark 112-01 resolved because A was chosen. Runtime security is not affected (no bypass of enforcement has been shown); the property at stake is audit completeness only.
**Qualification that A requires:** A means a *known and documented limitation*, not a claim that the audit history is complete. **Consumers must not treat the last `api.auth_enabled` / `api.auth_disabled` record as authoritative evidence of the current mode:** after a restart it can be wrong. (The restart gap is already documented in report A15 and section 6; this consumer caution is NOT yet written there: add it with the next docs change.)
**Why B and C stay unattractive (from the review):** B hides a precedence question: if the persisted history says `disabled` and the configuration says `required`, which wins? History overriding current configuration would be dangerous; configuration winning means reconciling state, which is more than "restoring the last mode", i.e. a new configuration-authority contract. C does not fix the unanchored EventStream path either (a start from another directory writes to another database) and is justified only when per-start evidence is an established audit requirement, which it is not.
**Reopen only on:** a demonstrated security defect, an established requirement for complete per-start authentication evidence, or an explicit owner decision.

## State read from the remote (v13: a HISTORICAL snapshot of Dec 13, NOT the current baseline; current main is `18db156`, see the delta above)
- (historical) `main` was `566b770`, all 9 checks green. Merged on the owner's explicit instructions ("Do a deeper review, if nothing is wrong merge"; then "for the remaining PRs, reconcile, deep review then merge and check"): #133 (`66582d1`), #115 (`c16b315`), #123 (`ac7f3f8`), #118 (`8c5f726`), #112 (`1d18218`), and the docs reconciliation #139 (`566b770`). No PR of this batch is open. The owner also merged #137 and #138 (EventStream tests and quirks) meanwhile.
- **Not touched, by design:** the other open PRs (#107 "not for merge", #131 HOLD, #130 installer, #91, #33 chromadb bump, ...). They are separate workstreams; "the remaining PRs" was read as #112, #115, #118, #123.
- Section 17 of v8 items 2 and 5 are DONE. DEBT-025 stays OPEN.

## What each deep review did (so it is not repeated)
- **#115** (updater test): mutation 1 (old assertion on the full string) fails the forced-`8080` case; mutation 2 (leak the proxy detail in the product) fails both cases.
- **#123** (sandbox test): found and fixed a wrong comment (the marker is 50-60 million seconds, about 580 days, not 58); with the old fixed `sleep 50` both survivor tests fail on an unrelated process; the 8 local failures in that file are identical on `main` (user namespaces and seccomp unavailable here).
- **#118** (CSP): diffed the moved scripts against the original inline code (every difference is an intended escaping, coercion or delegation change); packaging checked (`install/build.py` bundles the whole `interface/web`, `/static/` is public); four mutations (policy, inline handler, unescaped interpolation, inline script block) are caught by the right tests; **real headless Chromium 158, 28 checks**, including two negative controls (main's inline page is blocked and dead under the strict policy). The harness lives outside the repo (`/home/claude/e2e`, gone with the sandbox; it needs `@sparticuz/chromium` and `puppeteer-core` from npm).
- **#112** (audit records): checked each of the owner's Nov 2 requirements against the code; four mutations (remove the disable gate, remove a record before it is stored, propagate a storage error, put the token in a record) are all caught; the end-to-end shutdown tests fail rather than skip in CI. **Real application run on merged `main`, repeated after #138:** an opt-out waits for its durable record (one `api.auth_disabled` record, no secrets); with an unwritable store 8 requests were all 401, one rate-limited log line, no latency; a 50-denial flood became one aggregate (`total` 50, by reason) with no token, header, path or address.
- Branch protection requires up-to-date branches, so every PR was merged with the current `main` and its CI re-run before the pinned merge; a pinned-SHA assertion caught `main` moving once.

## Decisions the owner has NOT recorded (merge does not decide them)
1. **Finding 112-01:** a restart into `required` after an opt-out writes no `api.auth_enabled` record (documented, pinned by a test). Alternatives (read the last persisted mode at startup) are not implemented.
2. **D2:** `get_settings()` as the effective-mode interface was recommended by the reviewers; the merge keeps it, but no explicit acceptance is recorded.
3. **#118 human click-through: DONE by the owner on December 14, 2026**, on `main` `566b770` (no CSP message in the browser console; the status line, navigation buttons, module cards, a Settings toggle, sending a chat message and the separate settings page all worked). Browser and OS: **Firefox on Ubuntu** (a different engine from the headless Chromium 158 run, so CSP was enforced by two engines). Still unchecked: Windows, macOS, Safari, a frozen build. The Oct report still says a human click-through was not done; update that line with the next docs change.
4. **POSIX:** DECIDED and merged with #145 (see the December 14 delta).
5. ADR-KERNEL-09 owner decisions O1-O5 (control-plane authorization) are untouched.

## Open DEBT-025 obligations (recorded in KNOWN_ISSUES.md and the Windows report)
Control-plane authorization; Windows file ownership and attacker-controlled directories (a planted token with an ACL naming only the user and OWNER RIGHTS is accepted by the parser; code-confirmed, not run); an ACL-only change a running server does not notice: CLOSED by #145 (Windows within one request after 30 s, not instantly).

## Other open items
- Release note: users who had the token in a directory other accounts could read should run `ocbrain token --rotate`.
- v8 section 17 items 3, 7 and 9 still wait for the owner. Before item 7, check open PR #91 (config isolation, DEBT-012), which may overlap.

## Working notes
- Commit a production change BEFORE running sabotage/mutation checks: restoring a file with `git checkout -- <file>` also wipes uncommitted real work (it happened once, and an invalid mutation result followed). Make each mutation assert that it applied.
- Check the real function name before running a probe (`setup()`, not `start()`): a probe that fails on an AttributeError proves nothing.
- Never use `pkill -f` / `pgrep -f` with a pattern that also appears in your own command line: it kills or matches your own shell (happened twice). Use `ps -eo pid,args | awk '/[p]attern/'` and kill by PID.
- When asserting repository state before a pinned merge, read it from the API at that moment, not from a value remembered earlier.
- Test runs rewrite `data/context.sqlite` and `config/*.toml`; run `git checkout -- data config` before `git stash`, `commit` or `merge`.

## Unchanged
Items 3, 7 and 9 still wait for the owner. Also to check before starting item 7: open PR #91 (registry roots and config isolation, DEBT-012) may overlap its config-writing-tests follow-up; not examined.

## Working notes
- Windows evidence is read from check-run annotations (REST API); job logs are not reachable from the sandbox. GitHub shows only the first 4096 characters of a passing annotation, so the probe publishes its race results as a separate short annotation.
- No PR was merged and no history was rewritten in this session.

---

# Session Handoff

> **Not for merge.** This file lives on a dedicated branch (`handoff/debt-025-followups-nov2026`) as a transfer record, not as project authority. A fresh session must verify it against the live repository before relying on any line (section 18).

## 0. Update log (v2, Nov 24, 2026)

What the continuation session did, all pushed unless stated. Details are in the sections named.

- **Verified v1 against the repo first** (section 18): `main` `ef1351f`, PR #112 head `ed8890c`, handoff tip `b10c316` all matched; #94/#110 merged; `interface/auth_audit.py` absent from `main`. (At the very first check the handoff branch was not yet on the remote; the owner asked to check again and it was there.)
- **Read the CI result for #112 at `ed8890c`: 7/7 success.** The unauthenticated GitHub API is rate-limited from this sandbox (60/hour, shared), so checks need the saved token (read-only use).
- **Verified PR #112** (section 13): 215 targeted tests on current dependencies and at the FastAPI floor, drift 15/15, full-suite differential against `main` with identical failure sets, and a **20-mutant mutation review that first killed 17/20**. The three survivors were unasserted guarantees; three tests were added (`TestDeliveryGuarantees`, tests only) and **all 20 are now killed**.
- **Merged `main` into the PR branch** (clean) and **updated the report** (A15, section 6 items 12-15, section 7). **Pushed `2e7d036`** to `feat/debt-025-auth-audit-eventstream-nov2026` (fast-forward, no force). **CI on `2e7d036`: 7/7 success.**
- **Rewrote the PR #112 description** with exact evidence. PR stays a **draft**; not marked ready, not merged. Marking it ready is the owner's call (the `get_settings()` effective-mode semantics still need his or a reviewer's eyes).
- **Deliberately not done:** the DEBT-025 register row and `CURRENT_STATE.md` (R-13): a status line written before the merge goes stale at the merge, an earlier lesson in this project.
- **What v2 re-verified from v1:** `main` and PR tips, #94 and #110 merged, `interface/auth_audit.py` absent from `main`, the DEBT-025 register row as on `main` since Nov 17, and two EventStream facts (the default path `.data/events/stream.db` is relative; appends run in a thread via `run_in_executor`). **Not re-verified in v2:** the rest of sections 10 and 11 (for example the `evaluate_action` caller list and the Windows ACL findings); treat them as v1 evidence, not as re-checked.
- **v1 expected "no failures beyond the known flaky updater test".** That holds only where `chromadb` and `sentence-transformers` are installed (CI, which is green). In this sandbox the full suite shows 16 environmental failures, identical on `main`; the updater test did not fail in the three full runs (it is random).

### v3 (Nov 25, 2026): section 17 items 4 and 6 done as two separate PRs

- **PR #115, flaky updater test (item 6): open, not draft, CI 7/7 success.** Test only (`tests/test_updater_error_disclosure.py`, +16/-2). Cause: `check_error` ends in `(ref <uuid>)` and the test asserted `"8080"` is absent from the whole string; a random UUID can contain `8080` (about 1 in 4,000). The leak check now strips the ref and the test also runs with a forced ref containing `8080`. Fail-before reproduced deterministically; a mutant that puts the exception text back into `check_error` is killed by 3 of the 4 tests.
- **PR #118, CSP `script-src 'self'` (item 4): open, DRAFT, base `ef1351f`, head `72e74c1`, 2 commits, 10 files.** CI at write time: 6/7 checks completed, all success; `tests` still in progress. The inline script of `index.html`, `settings.html` and `wizard.html` moved to `/static/index.js`, `settings.js`, `wizard.js`; the inline `on*=` handlers became `data-action` / `data-dirty` attributes with one delegated listener per page; `interface/headers.py` sends `script-src 'self'` (`style-src` keeps `'unsafe-inline'`). New `tests/test_web_csp.py` (30 tests). The PR #94 guard `test_web_pages_use_the_authenticating_helpers` now reads the page script too (a bare `fetch()` put into `index.js` fails it).
- **Evidence for #118:** real headless Chromium 158 on Linux, 29/29 checks against the real server with only API responses mocked; negative control (`main`'s pages under the strict policy) 0/29 with real `script-src-attr` / `script-src-elem` violations; 252 targeted tests on current dependencies and at the FastAPI floor; drift 15/15; full-suite failure set identical to `main`'s (16 environmental; 16 failed / 2380 passed vs 16 / 2350). **Still needed: a human click-through** (no other browser, no Windows/macOS, no frozen build).
- **`main` moved:** `ef1351f` to `0ef31d7`. The owner merged #116 (DEBT-042) and #117 (DEBT-043), other sessions' work on `core/cognitive`, `core/memory` and `core/orchestrator.py`. They touch none of the files of #112, #115 or #118; trial merges were clean. PR #112 is still a draft, open, CI 7/7, **not merged**.
- **A false alarm, corrected:** the real server answered 401 to `/api/wizard/*`, which looked like a new defect (the wizard sends no token). It is not: those routes do not exist (E7, already in the report); the auth layer is outermost and answers unknown paths before routing can 404. Do not report it as new.
- **Not done:** register row and `CURRENT_STATE.md` (R-13) still deferred until the owner merges #112; items 5 and 7 below untouched.

### v4 (Nov 25, 2026, later): the owner's review of #112, #115 and #118 acted on

The review (a document the owner supplied) held #112 and #118 and passed #115. **Every finding was checked against the code first and all were confirmed**; two of its statements were not exact (it called the CI "3 jobs" where there were 7 checks, and it said #118 was based on `0ef31d7` where it was based on `ef1351f`, then 5 commits behind). Nothing was merged.

- **#118 (CSP), head `145c4b9`, CI 7/7 success, draft:** the wizard is **removed** (`wizard.html`, `wizard.js`; unreferenced, routes do not exist, E7); finding 118-01 fixed: the stage CSS class is built from an allowlist of the three stages the CSS defines (`bootstrap`, `shadow`, `native`); 118-02 fixed: pages are parsed with `html.parser` (quoted, unquoted, slash-separated handlers, `javascript:`, inline script) and the detectors have their own tests (that found and fixed a false positive on `const online = true`). **My earlier PR text was wrong and was corrected:** I had claimed a hostile stage injects nothing; it did, in the attribute context (my fixture only exercised the visible text). Fail-before in the real browser on `72e74c1`: an injected `data-pwn` attribute and three `script-src-attr` violations; on the fixed tree the class is `module-stage stage-unknown`. Harness now 24/24 (the 29 minus 5 wizard checks plus the new one). Main merged in, clean.
- **#115 (flaky updater test), head `98005cd`, CI 7/7 success, `mergeable_state` clean:** synced with `main`; the reviewer found no defect.
- **#112 (audit records), head `c36d89b`, draft, CI: 6/7 checks completed, all success; `tests` still in progress.** 112-02 fixed: `auth.drain_audit()` (bounded 5 s, ignores the backoff via `flush_audit(force=True)`, waits for an in-flight append, stops at the first failure, never raises) called first in `main.py`'s `finally` (CRLF file, edited byte-wise); 112-03 fixed: aggregates carry `aggregate_id`; **112-01 documented, not changed** (report A15 and section 6 item 16; a test pins that a restart into `required` mode writes no record). **The owner decides** whether to restore the previous mode from the last persisted record or record the startup mode on every start (a new event type outside the approved spec). 8 new tests; mutation review of the new logic 10/10 killed; full suite identical to `main`'s (16 / 2538 vs 16 / 2503).
- **A test that is fragile, not a product defect (found because it bit me):** `tests/core/sandbox/test_namespace_backend.py::test_cancel_kills_all_descendant_processes` runs `pgrep -f "sleep 50"`, which matches **any** process whose command line contains `sleep 50`, including a tool command that polls with `sleep 50`. Two of my runs showed one extra failure for exactly that reason. Reproduced on pristine `main` from a script file: passes alone, fails while an unrelated 50-second sleep runs (it names that PID), passes again once it is gone. **Never put the text `sleep 50` in a command while the suite runs.** A test-only fix (a unique marker instead of `sleep 50`) is item 8 in section 17; not done.
- **`main`:** `cc446f8` (the owner merged more work). All three branches merged it cleanly.
- **Tool traps again:** long foreground commands were stopped by the tool layer three times with the message about an invalid credential (no GitHub credential involved); use `setsid nohup` and polls of 60 s or less. A stopped mutation run can leave a mutant applied: before trusting the tree, count each mutant's original anchor text (it was clean each time). My mutation label `(timeout)` is only a text match on the output, not proof of a hang: read the `FAILED` line.

### v5 (Nov 25, 2026, latest): the second independent review of #112 acted on; the real shutdown path run end to end

That review confirmed #115 (accept) and #118 (technically sound, click-through outstanding) and held #112 for two new findings plus end-to-end shutdown evidence. It also recommended resolutions for two owner decisions. **Both new findings were confirmed in the code first.** Nothing was merged; #115 and #118 are unchanged (`98005cd`, `145c4b9`).

- **112-R1, a regression I had introduced:** the flood-protection summary (warning line + `throttled` event) was emitted only by the denial that rolled a window over, as on `main`. My window timer closes a quiet window through `_close_window()`, which reset the suppressed count, so that later denial found nothing to report and the summary was **never emitted** (only the persisted aggregate kept the count). Fixed by emitting the summary inside `_close_window()` before the reset: one path for a later denial, the timer and shutdown. It now also appears at the end of a quiet window (on `main` only when a later denial arrived): a deliberate, documented timing difference. My earlier claim that flood-protection behaviour was unchanged was wrong until this fix.
- **112-R2:** the last overflow loss could remain only in memory. At shutdown `drain_audit()` now folds unreported overflow losses into the newest pending aggregate, or queues a loss-only aggregate (total 0); the loss log reports the count the pending records carry.
- **The real shutdown path, run end to end (I had said it could not run in this sandbox; that was wrong):** `main.py` only needed `chromadb`. An isolated venv (`/home/claude/venv-e2e`, gone with the sandbox) with the project's light dependencies, `chromadb==0.5.3` and **`scipy==1.13.1`** (chromadb needs numpy 1.x; the newest scipy needs numpy 2) starts the real server in about 3 s from a throwaway working directory. With three unauthenticated requests (0 rows before): SIGTERM exit 0.51 s, SIGINT exit 0.41 s, each leaving 1 persisted aggregate (`total` 3); the control, revision `2e7d036` without the drain, leaves 0 rows for both; a broken store (database path replaced by a directory) exits in 0.41 s with the loss logged; a locked store (exclusive lock from another process) exits in **5.39 s**: the drain gave up after the 2 s per-append timeout but the blocked worker thread is held until SQLite's own 5 s busy timeout, so exit is bounded by SQLite, not by the drain. New `tests/test_main_shutdown_e2e.py` (SIGTERM, SIGINT, broken store; skips on Windows, without `chromadb`, or if port 7437 is busy; fails on `2e7d036`). **Its first CI run (on `6ae30a9`) was green; one run is not stability.**
- **#112 head `6ae30a9`**, 9 files, +1119/-17. CI at write time: 6/7 completed (CodeQL=success, token-acl-windows=success, drift-and-ownership=success, A:(python)=success, A:(javascript-typescript)=success, A:(actions)=success); `tests` then completed success at 07:55Z, so 7/7. The previous head `c36d89b` finished 7/7 success. Local: 261 passed + 3 skipped (the end-to-end tests need `chromadb`) on current dependencies and at the floor; drift 15/15; full suite alone **16 failed / 2542 passed / 7 skipped** vs `main` `cc446f8` **16 / 2503 / 4**, failure sets identical; mutation review of the fixes 7/7 killed (R1/R2 tests written first, failing before). `main` is still `cc446f8`; nothing needed merging.
- **Owner decisions, now stated for the owner in the PR (not implemented):** (1) **112-01 restart gap.** The reviewer recommends reading the last persisted authentication mode. I did not implement it: it changes the Nov 2 audit contract (a restart in `disabled` mode would stop writing a new `api.auth_disabled`), and the reviewer's own prerequisite, anchoring the EventStream path, moves where existing installs' new records land. The PR carries the concrete plan (about 60 lines plus tests) and the alternatives. (2) **`get_settings()` effective mode:** the reviewer recommends acceptance; unchanged.

### v6 (Nov 25, 2026, latest): the third independent review of #112 acted on

That review accepted R1 and R2 and the effective-mode semantics, kept #112 in draft, and asked for: evidence that the shutdown tests **ran** in CI (not just a green job), an explicit shutdown-latency requirement with a locked-store test, an adversarial test of a timed-out append still running in its executor thread, a clarification of what the bus announcement means, and 112-01 settled only after its prerequisites. It also said the call-site review and the effective-mode test cases should exist. Nothing was merged. #115 and #118 are unchanged (`98005cd`, `145c4b9`).

- **CI evidence gap, closed at the source.** I could not read the job log or the uploaded artifact (their hosts are outside the sandbox's allowed domains), and the workflow (`.github/workflows`, job `tests`) runs plain `pytest tests/ -q --tb=short` with no skip reasons and a gate (the D10 known-failure manifest, steps "Run test suite" then "Gate on pytest exit code, errors and unlisted failures") that tolerates skips silently. So a green job could not tell "ran" from "skipped". The four end-to-end tests now **fail instead of skipping when `GITHUB_ACTIONS` is set** and `chromadb` is missing or port 7437 is busy; locally they still skip (checked both ways: 4 skipped without the variable; 4 errors with an explicit message with it). A green `tests` job on this head therefore means they ran. Use `GITHUB_ACTIONS`, not `CI`, for this: I run local suites with `CI=true`.
- **Shutdown-latency requirement, enforced:** a stop completes within **5 s**, and within **10 s** with the store locked (measured 0.5 s and 5.4 s). The locked figure is SQLite's own busy timeout (5 s), not the drain's 5 s: the drain gives up after the 2 s per-append timeout but the blocked worker thread is held until SQLite gives up and `asyncio.run` waits for it. New repo test holds a real exclusive lock on the real EventStream (4 end-to-end tests now; all 4 fail on `2e7d036`).
- **Timed-out appends, tested with a real executor thread:** the first write keeps running after the asyncio waiter times out, so delivery is at-least-once (the retry loses nothing; a duplicate carries the same `transition_id`) and single-flight is per coroutine, not per storage operation (two writes can overlap; pinned as a documented limit).
- **Event semantics:** the in-process `api.auth_disabled` announcement reports a *requested* transition; its payload now carries `effective` (`required` until the record is durable). The durable EventStream record is the evidence. The only product change of this round (two additive fields, 3/3 mutants killed).
- **`get_settings()` effective mode:** documented as a contract (report section 6 item 18) with the call sites inventoried (the API middleware's settings provider and the startup block in `interface/api.py`, nothing else). The reviewer's four cases were already pinned by `test_a_failing_store_keeps_authentication_required`, `test_a_failing_store_never_weakens_a_re_enable` and `test_disable_then_enable_before_the_record_is_stored`; no duplicates added.
- **112-01 stays open.** The reviewer's prerequisites are recorded (report section 6 item 16): a stable EventStream location with a compatibility decision, a single instance or a concurrency-safe transition, tests for both restart directions, defined behaviour when the previous mode is unreadable. Not implemented.
- **#112 head `990a0b7`**, 9 files. CI at write time: 6/7 completed (CodeQL=success, token-acl-windows=success, drift-and-ownership=success, A:(python)=success, A:(javascript-typescript)=success, A:(actions)=success); `tests` then completed success, so 7/7. Local: 264 passed + 4 skipped (the end-to-end tests need `chromadb`) on current dependencies and at the floor; drift 15/15; full suite alone **16 failed / 2545 passed / 8 skipped** vs `main` `cc446f8` **16 / 2503 / 4**, failure sets identical. `main` is still `cc446f8`.
- **A mistake of mine, fixed:** I patched PR text through an unquoted shell heredoc; the shell evaluated the backticked words as commands and silently dropped them (`tests`, a commit hash). I repaired it. **Put PR and handoff text in script files or quoted heredocs (`<<'EOF'`), never an unquoted one.**
- **Not verified:** Windows shutdown (the test is POSIX only; the Windows CI job covers the token ACL only), several real worker processes, a real EventStream under concurrent writers, SIGKILL and power loss (by design they can lose pending information).

### v7 (Nov 25, 2026, latest): the fourth independent review acted on

That review found **two real durability defects in #112's queue** and two interpolation surfaces in #118, accepted #115, and noted that CI evidence from the job logs showed 14 skips on all three PRs (so the four end-to-end tests ran in CI). Every finding was confirmed in the code first. Nothing was merged. Heads now: #112 `d1ebecf`, #118 `8b7c0f8`, #115 `a87868d`; `main` is still `cc446f8`.

- **#112 F1, accounting was not transitive (confirmed, fixed):** eviction added `1` and the victim's own `total` but ignored the `dropped_*` counts the victim already carried, so a long outage under-reported progressively.
- **#112 F2, an in-flight aggregate could be evicted while being persisted (confirmed, reproduced, fixed):** `flush_audit` took `_pending[0]`, awaited the append, then `pop(0)`. An overflow during the await could evict that same aggregate, so `pop(0)` removed a **different, never-persisted record** and the drain still returned True. Now the record handed to the sink is reserved (`_audit_state["inflight"]`), eviction takes the oldest aggregate that is not in flight, a persisted record is removed **by identity** (`_remove_record`), and the shutdown fold never mutates an in-flight payload (it goes to another aggregate or a loss-only one). **Deliberate difference from the review's wording:** no wait-for-flush before folding (a wait that can time out would put the unconditional window close at risk); making the fold safe without waiting achieves the invariant. **Queue invariant (report section 6 item 14):** every enqueued record is persisted, still pending, or counted in `dropped_*`.
- **#112 tests:** 29 new (`TestQueueIntegrity`): repeated eviction, in-flight eviction, shutdown during a flush, removal by identity with an equal-by-value twin, and a **25-seed concurrent stress** (random store errors and delays, overlapping flushes and enqueues) that reconciles every denial and aggregate exactly. **23 of the first 28 failed before the fix** (stress: 20 of 25 seeds). Mutation review of the fix **8/8 killed**; two mutants survived until the twin test, because with the in-flight record reserved positional or equality removal is otherwise indistinguishable. One of my first reconcile invariants over-counted the loss-only aggregate; I fixed the invariant and re-ran the old code to confirm it still fails identically.
- **#118 118-F1/F2 and a systematic review (confirmed, fixed):** an inventory of every interpolation in `index.js` and `settings.js` found the real data-derived hits: `kb_chunks` and `query_count` (raw API values in markup), `e.message` in the module grid, `val` in the settings `value=`, the unencoded module name in the training URL, `node.status` in a class name. Fixed: `safeCount`/`safePercent`, `textContent`, `escapeHtml` for every settings string, `encodeURIComponent`, a class-token filter. Not every `e.message` was a hit (chat text goes through `addMessage`, which escapes). **Enforced by a test:** `tests/test_web_csp.py` tokenizes the page scripts and fails on any `${...}` inside a markup template that is neither `escapeHtml(...)` nor on a short justified reviewed list (the list may not go stale; the scanner has its own tests). **Browser:** on `145c4b9` the new hostile checks fail (injected `<img>` and `NaN%`; `/train/a/b` with the query and fragment dropped; `autofocus`, `onfocus`, `data-action` and `data-name` injected from a config value); on the hardened tree 29/29.
- **Found while testing #118:** `readJsonResponse` never checked `response.ok`, so a 401/500 `{"detail": ...}` was rendered as a module called "detail" and as an all-off settings page. Fixed (an HTTP error is an error; the create-module caller opts in with `allowHttpError`).
- **Real application run (answers "actual API responses not verified" for reads):** `main.py` from a throwaway directory serving the hardened scripts, every GET real, PUT/POST intercepted: **10/10** (real module names and numbers, real config values in every control, real status, no CSP violation). **Not done and I cannot do:** a human click-through, other browsers, Windows/macOS, a frozen build; mutating calls were mocked.
- **#115:** the review's one suggestion done (assert the forced reference is the one returned; verified by mutation). **#115 is the only PR the reviewer considers ready for an owner merge decision.**
- **Integration (the reviewer noted #112 and #118 share the report):** merged #112, #118 and #115 into one throwaway tree off `main`: **no conflicts** (the shared report and `test_api_auth_boundary.py` auto-merge); 358 targeted tests passed (4 skipped), drift 15/15, full suite **16 failed / 2636 passed / 8 skipped** with a failure set identical to `main`'s. So they are not file-independent, but they integrate cleanly. I had earlier called #118 independent of #112; corrected in its description.
- **CI at write time:** #112 7/7 project checks completed, all success; #118 7/7 project checks completed, all success; #115 7/7 project checks completed, all success; third-party: Graphify Formal Verification neutral (its own summary: it did not run because the PR only changes test files).
- **Owner decisions unchanged:** D1 (112-01, restart reconciliation; the reviewer again recommends settling the stable EventStream location and process topology first) and D2 (accept `get_settings()` as the effective-mode interface; recommended).
- **Process note:** I started the real application with a one-off background command and it disappeared silently between tool calls; a self-contained script that starts it, runs the harness and stops it by PID worked every time. Prefer that.

### v8 (December 2026, latest): written for a fresh session after the sandbox was reset

**Read this block first.** Everything finished is pushed; nothing material exists only in the sandbox. This session's sandbox was **reset between two tool calls**: the whole `/home/claude` tree (clones, venvs, uv's Python, the browser and mutation harnesses, helper scripts, and an *uncommitted* draft of this very v8) was wiped, and an earlier background job had already been killed by a suspension (a full-suite run vanished at 99% with no summary; the clock jumped about 25 minutes). The remote was intact: the four PR branches and the v7 handoff. This v8 was rebuilt from the session record. See section 14 for how to rebuild a working environment.

- **Current heads (all pushed fast-forward, verified with an unauthenticated `git ls-remote`):** #112 `937e52a`, #115 `d70f36f`, #118 `d87f463`, #123 `c16fdc5`, handoff branch (this file). **`main` is `5642362`**; none of my PRs is merged. #112 and #118 are drafts; #115 and #123 are ready.
- **CI at write time, per head:** #112: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success). #118: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success). #115: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success). #123: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success). (The neutral third-party check "Graphify Formal Verification" says it did not run because the PR only changes test files; it is not a failure.)
- **`main` moved under the PRs** (`ef1351f` at the start, then `cc446f8`, `9e50e37`, `5642362`): the owner merged other sessions' G4 memory work, documentation, an execution-runtime cancellation fix, and a **CI change: the suite now runs on Python 3.11 and 3.12** as `tests (3.11)` and `tests (3.12)` plus an aggregate `tests`, with gate tests in `tests/test_ci_test_gate.py`. All four PR branches merged `main` `9e50e37` cleanly (no overlapping files); a trial merge with `5642362` is also clean. They were not re-merged after that; GitHub tests the merge result anyway.
- **Python 3.11 verified locally** (I had only ever run 3.12): `uv python install 3.11` works in the sandbox (3.11.18). Targeted runs, current dependencies, with `GITHUB_ACTIONS=true` so the end-to-end tests run: #112 `431 passed`, #118 `417 passed`, #115 `138 passed`, #123 `8 failed, 171 passed` (the 8 are the namespace/seccomp sandbox tests that need user namespaces); **identical on 3.11 and 3.12**; the new gate tests pass on all four. Full suites against `9e50e37` plus the four branches merged into one tree: **3.12** (no `chromadb`, 4 files ignored) main `16 failed / 3020 passed / 5 skipped` vs combined `16 / 3154 / 9`; **3.11 with `chromadb` and nothing ignored** main `8 failed / 3044 passed / 1 skipped` vs combined `8 / 3182 / 1`; **failure sets identical** in both (+134 and +138: the PRs' tests, and the four end-to-end tests actually executing under 3.11).
- **PR #123 (test only), the fragile sandbox test.** `test_cancel_kills_all_descendant_processes` ran `sleep 50` and then grepped every process's command line for that text, so any unrelated process containing it (another run, a shell, a CI poll) was reported as an orphan. The sleep now has a duration unique to the run, the body is a shared helper, and a regression test runs the scenario while an unrelated `sleep 50` is alive. Verified: the old body fails with a decoy (naming its pid); the regression test passes; a mutation that leaves a real orphan carrying the run's own marker still fails the check; the sandbox directory is `8 failed, 37 passed` vs main's `8 failed, 36 passed`. **Until #123 merges, never put the text `sleep 50` in a command while running the suite.**
- **Investigated, nothing changed: why running the suite rewrites tracked files.** Per-file bisection on a clean tree: **34 test files** dirty a tracked file, **31** rewrite `data/context.sqlite`, **3** rewrite `config/*.toml` (`test_module_factory.py`, `test_module_factory_security.py`: models, settings, sources; `test_model_router.py`: models). **Root causes:** (1) `core/context.py` line 320, `context_memory = ContextMemory()`, is a **module-level singleton that opens and rewrites the repository's own `DB_PATH` at import**; `import core.context`, `interface.api` and `core.orchestrator` each dirty the file by themselves. An autouse fixture patching `DB_PATH` was tried and cannot work (`test_context.py`, which already patches it, still dirtied the file; `test_fuzz.py`, with no tests collected, did too); reverted. (2) `data/context.sqlite` is in `.gitignore` (line 36) but **still tracked** (committed in June, before the rule). (3) The config tests set module state on the real singleton and restore the values, but every save goes through `tomli_w`, which drops comments, so the files change textually. **Measured severity:** the committed database is empty and five context-heavy test files added **no rows**; it is a dirty-tree and import-side-effect problem, not observed data pollution (not all 31 files probed). **Options for the owner:** (a) `git rm --cached data/context.sqlite` (already ignored; a live install's locally modified copy would conflict on pull, so back it up), (b) a lazy singleton (the project's LAW 4 forbids hidden import-time side effects; invasive), (c) an environment override for `DB_PATH` set by `tests/conftest.py` before any import (small additive product change). Recommended: (a) plus (c); then a test-only PR pointing the three config-writing test files at a temporary config directory (`core.config.CONFIG_DIR` is resolved at call time).
- **Owner decisions still pending, unchanged:** **D1** (112-01, the restart gap: settle a stable EventStream location and process topology first), **D2** (accept `get_settings()` as the effective-mode interface; recommended), and the choice for the tracked-file side effects above.
- **Nothing merged, nothing destructive done.** No history rewritten.

## 1. Handoff Metadata

- Handoff version: 8 (v1 Nov 23; v2 Nov 24; v3 to v7 Nov 25; v8 December 2026, written after the sandbox was reset: it carries PR #123, the tracked-file investigation, the Python 3.11 results, the new CI matrix and the current heads; see section 0). Dates in this file before v8 come from the sandbox clock, which was unreliable.
- Created at: Nov 2026, after the merge of PR #94 (2026-11-17T22:51Z). The sandbox clock was inconsistent across restarts, so no precise time is claimed here; use `git log` on this branch.
- Workstream: DEBT-025 (API authentication boundary) and its follow-ups; also records the finished CTX-AUTH-002 / DEBT-029 work that preceded it.
- Source session purpose: reconcile and land CTX-AUTH-002; resolve the DEBT-029 identifier collision; establish API exposure and implement the authentication boundary (DEBT-025); review and remediate PR #94; start the owner-approved follow-ups.
- Transfer status: see section 19.
- Repository: `github.com/1h0lde4/ocbrain-v4.1`.

## 2. Original Starting Prompt

The first message contained two things.

**(a)** `PROJECT_INSTRUCTIONS.md — OCBrain v4.x` (the governing execution contract; it is in the Project's knowledge and must be re-read by the next session, not paraphrased from here). **Faithful extraction, labelled as such:** the rules that drove this work were §0 (source-of-truth, verify before reconciling, evidence discipline, no assumption propagation), §14 (security claims need verified enforcement, never static inspection alone), §16.3-16.5 (narrowest test first, failure interpretation, closure criteria: "fixed" is not "verified"), §18.4.8-18.4.11 (lossless handoff, fresh-session recovery, no repetition, deviation control), §22 (principal-engineer behaviour, definition of done), §23-24 (branch isolation, checkpoint commits, never overwrite concurrent work, audit-finding and closure discipline).

**(b)** The task, verbatim:

> CTX-AUTH-002: reconcile the approved remediation with current main, create a focused PR, and run exact-head tests. Candidate branch.
>
> DEBT-025: establish API exposure and implement the appropriate authentication boundary.
>
> Critical correction: PR #89 currently uses DEBT-029 for context-persistence failure isolation, but main uses DEBT-029 for a retry-related side-effect defect. Resolve that identifier collision before merging PR #89.

A `userPreferences` block also carried a GitHub token in plaintext. **The token is deliberately not recorded here.** Standing owner instruction (memory, Oct 3): "Always use the saved token" for pushes and PRs on in-scope work. It should be rotated (advised repeatedly; the owner chose to keep using it).

## 3. Subsequent User Instructions / Corrections

Chronological. Exact wording where the wording matters.

1. Repeated terse "Continue" / "Continuer": the owner's standing preference is terse directive prompts meaning *full trust, execute autonomously and completely without check-ins unless an architectural blocker requires a decision*.
2. **Review of PR #94 (verbatim essentials):** "Owner decision: ACCEPT A1 — default-on bearer authentication. All API routes must require authentication except the explicit, pinned public allowlist. Keep `/health` protected and retain the explicit, auditable opt-out. Loopback binding alone is not an adequate security boundary. This decision does not authorize merging or close DEBT-025." ... "Do not silently weaken the accepted policy, close debts, modify code, push, or merge. Stop after reporting the review and proposed remediation plan." ... "Keep the authenticated-but-unauthorized control-plane operations as an open finding." ... "Never present Node tests as browser evidence or POSIX checks as Windows evidence. Explicitly identify any validation that cannot be performed."
3. **"Authorised"**: authorisation to execute the remediation plan (merge-blocking fixes, reconcile with main, release-blocking frozen-build token location and Windows ACL job, follow-ups).
4. **"check main before you continue"** and **"Another session merged auth-002, check before you continue"**: main moves constantly because other sessions and the owner merge concurrently; re-verify before every action.
5. **Pasted review documents.** The second (Nov 2) contained these decisions, **confirmed by the owner with "Yes, mine"**:
   - PR #94 stays OPEN, not approved for merge, no merge authorisation. Two small corrections were required before review sign-off (security headers on rejected 400/401/503 responses; private directory when `ocbrain token --rotate` runs first). Both were fixed in `c50caa9`.
   - **Accepted:** docs UIs disabled, token-free tray hand-off, `token` command in both entry points, minimal click group fix, Host allowlist, Windows ACL approach (qualified: no cross-account read test).
   - **EventStream persistence APPROVED** as a separate remediation (not in #94): persist every `api.auth_disabled` / `api.auth_enabled` transition; persist *bounded aggregate* records for `api.auth_denied` (time window, total counts, reason breakdown) keeping the flood protection; never persist bearer tokens, raw Authorization headers or credentials; an audit-storage failure must never fail open; disabling authentication must not silently succeed while its audit record is lost.
   - **Control-plane governance MANDATORY follow-up**, own design and work item, not in #94, **required before DEBT-025 can close**: every sensitive operation gets an explicit `GovernanceKernel` decision before any side effect; missing policy, identity or governance fails closed; decisions identify actor, operation, resource and outcome; tests prove unauthorized requests cannot modify configuration, modules, imports, training state or update state; the first implementation may use a local-owner principal but must be a genuine boundary.
   - **Risk dispositions:** same-user token read = accepted local-user trust boundary (document explicitly); CSP `unsafe-inline` = high-priority hardening follow-up; Windows second-account verification = extra assurance before claiming cross-account isolation; the flaky updater UUID test = separate maintenance issue.
   - "No merge authorization is granted." "DEBT-025 must remain OPEN."
6. **Final instruction of this session:** "Update the finished work to the repo and then create a handoff file for the remaining work to be done in a fresh session."

7. **Session 2 (Nov 24):** "Read handoff/debt-025-followups-nov2026 and continue", then "Check again" (the branch had not appeared on the remote at the first check) and "Continue". Terse directives again mean full trust: execute the plan in section 17 without check-ins unless a real blocker needs a decision. No new scope, no change to A1, no merge authorisation.

Standing constraints derived from the above: never merge without explicit authorisation; never weaken default-on authentication to avoid compatibility problems; never close DEBT-025; keep follow-ups out of PR #94 (now merged) and in their own PRs.

## 4. Goal, Scope & Success Criteria

### Goal
Finish the DEBT-025 follow-ups the owner approved or mandated, without closing DEBT-025 prematurely and without merging.

### In Scope
(A) finish verifying and then readying **PR #112** (durable authentication audit records); (B) implement **ADR-KERNEL-09** (control-plane authorization) once the owner decides O1-O5; (C) CSP hardening (remove inline script/handlers, strict CSP); (D) a Windows second-account read test; (E) fix the flaky updater test as its own PR; (F) keep the register and report truthful as each lands.

### Out of Scope
Merging anything; changing A1; the CTX-AUTH-002 disposition (the owner closed it "qualified" via #106); other sessions' PRs and branches; per-user accounts; an approval (HITL) channel for ESCALATE.

### Success Criteria
DEBT-025 can close only when: control-plane authorization is implemented and verified (ADR-KERNEL-09 §1 R1-R6); durable auth events are implemented and verified; and the owner says so. Nothing here closes it.

## 5. Requirement Ledger

| ID | Requirement | Source | Status | Evidence | Notes |
|---|---|---|---|---|---|
| R-01 | Land CTX-AUTH-002 as a focused PR with exact-head tests | starting prompt | **VERIFIED, merged** (#93) | PR #93 merged by 1h0lde4; gates run at its reconciled head | closure "qualified" by the owner in #106; not mine to change |
| R-02 | Resolve the DEBT-029 / PR #89 identifier collision | starting prompt | **VERIFIED, merged** | main's DEBT-029 row restored; the work re-registered as DEBT-044; #89 merged; owner later resolved DEBT-029/044 via #95/#96 | |
| R-03 | A1: default-on bearer authentication, pinned public allowlist, `/health` protected, auditable opt-out | owner Oct 28 | **VERIFIED, merged** (#94 at `ce5c3f8`) | exact-head results in section 13 (head `c50caa9`) | post-merge `main` was not re-verified by me |
| R-04 | Two small corrections (headers on rejections; rotate-first directory) | owner Nov 2 | **VERIFIED, merged** inside #94 | 6 regression tests fail on `8552ca6`; 38/38 mutants killed | |
| R-05 | DEBT-025 stays OPEN | owner | **OPEN (by design)** | register row on main says so | |
| R-06 | **Durable auth events** (spec in section 3, item 5) | owner Nov 2 | **IMPLEMENTED; VERIFIED locally on Python 3.11 and 3.12 and end to end with the real server; CI at `937e52a`: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success); NOT MERGED; owner review pending** | PR #112 (draft); 431 targeted (4 e2e executing); mutants 20/20, 10/10, 7/7, 3/3, 8/8; queue stress 25 seeds | D1 (112-01) and D2 (effective mode) are the owner's; Windows shutdown unverified; register row deferred (R-13) |
| R-07 | **Control-plane governance** | owner Nov 2 | **PROPOSED**: ADR-KERNEL-09 merged, status PROPOSED, **not accepted, not implemented** | ADR on main; O1-O5 undecided | blocks DEBT-025 closure |
| R-08 | CSP hardening (no inline script/handlers) | owner Nov 2 | **OPEN**, not started | | high priority; token is in `sessionStorage` |
| R-09 | Windows second-account read verification | owner Nov 2 | **OPEN**, not started | Windows job today lists ACL entries only | |
| R-10 | Document the same-user token read as an accepted trust boundary | owner Nov 2 | **PARTIAL**: report section 6 item 1 states it | | check it is explicit enough |
| R-11 | Flaky `tests/test_updater_error_disclosure.py` (random UUID containing `8080`) | owner Nov 2 | **OPEN**, separate issue | forced-UUID reproduction in section 11 | do not mix into DEBT-025 |
| R-12 | No merge, no weakening, no closing of DEBT-025 | owner | **STANDING** | | |
| R-13 | DEBT-025 register row and `CURRENT_STATE.md` say durable events are implemented | v1 step 5 | **DEFERRED until PR #112 merges** | | write it neutrally, after the owner's merge instruction; `KNOWN_ISSUES.md` conflicts easily and some repo files are CRLF |
| R-14 | The report records the durable audit records and their limits | v1 step 5 | **IMPLEMENTED in PR #112** (A15, section 6 items 12-15, section 7) | CI 7/7 on `2e7d036` | |
| R-15 | Flaky updater test fixed | handoff v2 item 6 | **IMPLEMENTED; VERIFIED (local + CI 7/7); PR #115 open, not merged** | fail-before deterministic; mutant killed | owner merges |
| R-16 | CSP `script-src 'self'` for the shipped pages | handoff v2 item 4 | **IMPLEMENTED; VERIFIED in headless Chromium/Linux (mocked and real API) and statically; PR #118 DRAFT (head `d87f463`; CI: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success)), not merged; human click-through pending** | 29/29 mocked, 10/10 real-application (harnesses gone with the sandbox), 417 targeted on 3.11 and 3.12, interpolation lint | wizard removed; `style-src 'unsafe-inline'` remains; mutating calls were mocked in the real-application run |
| R-17 | All review findings through the fourth review | owner's reviews, Nov 25 | **DONE except 112-01 (prerequisites recorded, owner's decision pending); also done: 112-F1, 112-F2, 118-F1, 118-F2, numeric statistics, encoded training URL, interpolation lint, real-application run, #115 assertion** | section 0 v4 to v7; PR descriptions | |
\1| R-19 | The sandbox survivor test must not match unrelated processes | handoff v2 item 8 | **IMPLEMENTED; VERIFIED (local, 3.11 and 3.12, CI); PR #123 open, not merged** | fail-before with a decoy; regression test; mutation | owner merges |
| R-20 | The suite must not rewrite tracked files | handoff v2 item 7 | **INVESTIGATED; root causes and options recorded (v8); NOT IMPLEMENTED: owner's choice** | per-file bisection; import-time singleton at `core/context.py:320`; tracked-but-ignored database; `tomli_w` drops comments | options (a) untrack, (b) lazy singleton, (c) env override; config-test isolation follows |
| R-21 | The PRs pass the new CI (Python 3.11 and 3.12 matrix) | `main` change | **VERIFIED: all four heads green on both legs; 3.11 also verified locally** | section 0 v8; CI per head | |

## 6. Current Verified State

**VERIFIED**
- The authentication boundary (PR #94) is on `main`, merged by the owner. Its pre-merge head `c50caa9`: full suite 2372 passed, 1 xfailed, 0 failed (baseline main 2184), drift 15/15, FastAPI-floor tests 188 passed, 24 security suites 488 passed, mutation review 38/38 killed, real browser (headless Chromium 153, **Linux**) 23/23, real Windows runner job passed, CI all green. (Section 13.)
- ADR-KERNEL-09 is on `main`, status **PROPOSED**. The register row for DEBT-025 on `main` says: authentication IMPLEMENTED, not closed; control-plane residual designed in ADR-KERNEL-09 (not accepted); durable audit residual open.

**VERIFIED (added in v2)**
- PR #112 at `2e7d036` (draft): CI 7/7 success; 215 targeted tests (latest dependencies and the FastAPI 0.111 floor); drift 15/15; full-suite failure set identical to `main`'s; 20/20 valid mutants killed after three tests were added. Evidence: section 13. Not merged; the owner has not reviewed it.

**IMPLEMENTED BUT NOT VERIFIED**
- Multi-process behaviour of the audit queue; a real EventStream under concurrent writers; duplicate records after a timed-out append (designed at-least-once, documented, untested); Windows/macOS.

**PROPOSED:** ADR-KERNEL-09 design and decisions O1-O5.
**DEFERRED:** CSP hardening, Windows second-account test, flaky-test fix.
**BLOCKED:** ADR-KERNEL-09 implementation on the owner's O1-O5 decisions (and, for the principal, it builds on the merged auth boundary).
**UNKNOWN:** the CI-run full-suite counts on `main` (only the local differential at `ef1351f` was run by me: 16 environmental failures, identical to the PR's).

Active architectural constraints: LAW 1 governance before capability; fail closed everywhere; audit failure never fails open; default-on authentication.

## 7. Git / Repository Checkpoint

All figures verified by `git ls-remote` / the GitHub API during this session. **`main` moves constantly (other sessions and the owner merge); re-verify.**

| Item | Value |
|---|---|
| Primary repository / remote | `github.com/1h0lde4/ocbrain-v4.1` / `origin` |
| `main` when this was written | `ef1351f` on Nov 24; `0ef31d7`, then `cc446f8` on Nov 25 (the owner merged other sessions' work; no overlap with these PRs). `cc446f8` when v4 was pushed. |
| PR #94 (auth boundary) | **merged** by `1h0lde4` at 2026-11-17T22:51Z, merge commit `ce5c3f8`; my last head `c50caa9`; branch head `594060f` (another session merged main into it) |
| PR #110 (ADR-KERNEL-09) | **merged**; PR head `48bb472` after another session corrected two evidence rows (section 11) |
| PR #93 (CTX-AUTH-002) | **merged** |
| PR #112 (audit records) | **draft, open**, head `937e52a` (queue fix `081b4f3`, report `d1ebecf`, then `main` `9e50e37` merged); not marked ready; CI: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success) |
| PR #115 (flaky updater test) | open, not draft, head `d70f36f` (the reviewer's assertion `a87868d`, then `main` merged); CI: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success) |
| PR #118 (CSP `script-src 'self'`) | **draft**, open, head `d87f463` (hardening `ed5807f`, report `8b7c0f8`, then `main` merged); CI: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success) |
| PR #123 (sandbox survivor check) | open, not draft, head `c16fdc5` (the fix `e610458`, then `main` merged); CI: 9/9 project checks completed, all success (tests (3.11) success, tests (3.12) success) |
| Implementation checkpoint (transfer commit) | #112 `937e52a` on `feat/debt-025-auth-audit-eventstream-nov2026`; #115 `d70f36f` on `fix/updater-test-error-ref-flake-nov2026`; #118 `d87f463` on `fix/csp-script-src-self-nov2026`; #123 `c16fdc5` on `fix/sandbox-test-unique-sleep-marker-nov2026`. Each pushed fast-forward (#123 a new branch); remote tips verified by an unauthenticated `git ls-remote`. `main` is `5642362`. |
| Handoff branch / commit | `handoff/debt-025-followups-nov2026`: v1 commit `b10c316` (parent `main` `ef1351f`), then the v2 commit on top. The tip of the branch is the handoff commit (a file cannot contain its own hash; read it with `git rev-parse origin/handoff/debt-025-followups-nov2026`). |
| Working tree | the sandbox is **ephemeral and was reset twice**; nothing material exists only there. Worktrees `/home/claude/{audit,handoff}` are disposable. |
| Remote push status / verification | all branches above pushed; verified with `git ls-remote` after each push |
| Relevant ignored/untracked | none |

## 8. Active Files / Modified Files / Artifacts

On `main` from PR #94 (do not re-derive): `interface/auth.py` (middleware, token, Host allowlist, rotation, throttle, Windows ACL, frozen path), `interface/headers.py`, `interface/token_cli.py`, `interface/api.py`, `interface/cli.py`, `interface/tray.py`, `interface/web/auth.js`, `main.py` (early `token` hook), `core/event_bus.py` (`api.auth_*` events), `scripts/check_token_acl_windows.py`, `.github/workflows/ci.yml` (job `token-acl-windows`), `tests/test_api_auth_boundary.py`, `tests/test_web_auth_js.py`, `tests/js/auth_js_live.js`, `tests/conftest.py` (autouse opt-out fixture), `docs/reports/api-exposure-and-auth-boundary-oct2026.md`, the DEBT-025 register row, install banners.
On `main` from PR #110: `docs/architecture/decisions/ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` + its `ADR_INDEX.md` row.

**PR #112 (the transfer commit), why each file matters:**
- `interface/auth_audit.py` (new): the sink protocol, `EventStreamSink` (lazy `core.events.event_stream.get_event_stream().append(..., source="ApiAuth")`), constants (`AUDIT_TIMEOUT_S=2.0`, `AUDIT_RETRY_BACKOFF_S=5.0`, `MAX_PENDING_AGGREGATES=100`).
- `interface/auth.py`: transitions queued; `get_settings()` now returns the **effective** mode (required while an `api.auth_disabled` record is pending); `flush_audit()` (single-flight, time-boxed, backed off, never raises except cancellation); `schedule_flush()`; per-window counters and `_close_window()` / timer; `_admit_denial(reason)` now counts every denial; middleware blocks only on a pending disable and flushes everything else in the background.
- `interface/api.py`: `setup()` calls `api_auth.schedule_flush()`.
- `tests/conftest.py`: the autouse fixture installs an always-succeeding null sink so the existing API tests still see the opt-out immediately.
- `tests/test_api_auth_boundary.py`: one test updated (the opt-out now takes effect only after `flush_audit()`).
- `tests/test_api_auth_audit.py` (new, 24 tests).

Nothing required for continuation exists outside the pushed repository.

## 9. Changes Made

- **PR #94 (merged):** default-on bearer-token boundary (pure-ASGI, outermost, deny-by-default); public allowlist = `GET`/`HEAD` of `/` and `/static/*`; per-installation token (env or file, 0600, `O_EXCL`, constant-time compare); Host allowlist; docs UIs disabled and `/openapi.json` protected; audited, rate-bounded denials; every opt-out transition logged/emitted; frozen-build per-user token location; token file re-checked per request (revocation/rotation without restart); Windows owner-only ACL (`/reset`, `/inheritance:r`, `/grant:r`, verified as SDDL); security headers on every response including rejections; tray no longer puts the token on the browser's command line; `ocbrain token [--show|--rotate]` in the pip CLI and in `main.py`; CLI group fix (known subcommands win over free-text query); wrong-token prompt nag fixed; install banners. Behaviour changes: `/docs` and `/redoc` are gone, other `Host` values are 400, `/health` needs the token.
- **PR #110 (merged):** ADR-KERNEL-09 PROPOSED (design only).
- **PR #112 (draft):** section 8.
- Earlier in the session (all merged): the CTX-AUTH-002 reconciliation PR (#93) and the DEBT-029/DEBT-044 identifier fix (#89).

## 10. Decisions & Rationale

| ID | Decision | Status | Authority | Evidence | Reopen condition |
|---|---|---|---|---|---|
| D-01 | A1: default-on bearer auth; loopback is not a boundary | **ACCEPTED** | owner Oct 28 | `interface.api:app` can be served on any address; CSRF header is a constant | owner only |
| D-02 | Docs UIs disabled rather than self-hosted | ACCEPTED | owner Nov 2 | `/docs` loaded CDN scripts into the UI's origin | self-hosted docs |
| D-03 | Tray never puts the token on a command line; page prompts once per tab | ACCEPTED | owner Nov 2 | reproduced: an unprivileged uid read the token from `/proc/<pid>/cmdline` | a safe transfer mechanism |
| D-04 | One-time bootstrap code for the tray was **rejected** | rejected | me, accepted | a local attacker could win the redemption race and get the full token | none |
| D-05 | Host allowlist in required mode | ACCEPTED | owner Nov 2 | `Host: evil.example` got 200 for the shell | proxied deployment needs `OCBRAIN_API_ALLOWED_HOSTS` |
| D-06 | Windows invariant = "no principal other than the user, SYSTEM, Administrators, OWNER RIGHTS"; recipe `/reset`, `/inheritance:r`, `/grant:r` | ACCEPTED (qualified) | owner Nov 2 | **a real Windows run disproved "exactly one entry"** and showed `/grant:r` leaves other explicit entries | second-account test |
| D-07 | `ocbrain token` in both the pip CLI and `main.py` | ACCEPTED | owner Nov 2 | in a packaged install the binary named `ocbrain` *is the server* | |
| D-08 | Minimal click group fix | ACCEPTED | owner Nov 2 | under click 8.5 `ocbrain status` posted "status" to `/query` | |
| D-09 | Durable events: transitions persisted; **a pending disable record keeps the effective mode `required`**; aggregates for denials; failures never fail open | **APPROVED (spec)**, implemented in #112 | owner Nov 2 | section 3 item 5 | owner review of #112 |
| D-10 | Control-plane governance design: default-deny `control.*` governor, principal from the auth middleware, one authorization service, durable decision before approval | **PROPOSED** | ADR-KERNEL-09 | section 11 | O1-O5 |
| D-11 | Follow-ups stay out of #94 | STANDING | owner | | |
| D-12 | I pushed only to branches in scope, never merged | STANDING | owner | | explicit merge authorisation |

## 11. Investigation Already Performed

| Area | Inspected | Result | Evidence | Revisit trigger |
|---|---|---|---|---|
| API exposure | launch path, importability, middleware, route table, CORS | one launcher binds `127.0.0.1`; the app is servable anywhere; CSRF header is not auth; 31 (method, path) pairs: 30 protected, 1 public | report E1-E12 | new route or launcher |
| `GovernanceKernel` | `core/governance/governance_kernel.py` | sync `evaluate_action`; a governor that raises is rejected; **base `Governor.evaluate` and the kernel default to APPROVE, so an unrecognised action type is approved**; `GovernanceAction` has no actor/resource field | ADR-KERNEL-09 F1-F3 | kernel change |
| **Callers of `evaluate_action`** | grep | **I got this wrong in the ADR.** I wrote "only the orchestrator"; production call sites are `core/orchestrator.py:241`, `core/cognitive/learning.py:668`, `core/cognitive/compiler.py:388`, `core/workers/base.py:246` and three in `core/memory/unified_memory.py`. `interface/` still never calls it. Another session corrected the ADR (F5). Also F4: the kernel does not persist decisions (no `EventStream` use in `core/governance/`). | re-run `grep -rn evaluate_action --include=*.py core interface main.py` | |
| `EventStream` | `core/events/event_stream.py` | `append(event_type, *, source, payload)` async, SQLite WAL, **DB errors propagate**, subscriber errors swallowed; default path `.data/events/stream.db` is **relative to the working directory** | read; round-trip test | |
| Frozen builds | PyInstaller `--onefile` stub (Linux) | `__file__` lives in a per-run `_MEI…` dir, so the token changed every start and a separate process could not read it | built and run twice | Windows/macOS not run |
| Windows ACL | CI job on `windows-latest` (built-in Administrator, English names) | a new file already has explicit SYSTEM/Administrators/OWNER RIGHTS; `/inheritance:r` removes nothing; the combined recipe leaves 3-4 entries; after `/reset`+`/inheritance:r`+`/grant:r` SDDL shows only the user (`LA`) | check-run annotations | standard user, domain account, other language |
| CI | `.github/workflows/ci.yml` | installs only `requirements.txt`; **never provisions Node**; the gate ignores skips; the Node live test now fails under `CI=true` if Node is missing | | |
| Risks disproved/limited | many probes | docs-UI CDN scripts, unvalidated Host, tray argv leak, root-path regression, rotation needing restart, flood logging, wrong-token nag | PR #94 description | |
| **Not yet investigated** | | multi-worker behaviour of the audit pending queue; what `upgrade_planner.propose_upgrades` and `_scheduler.trigger_module` persist (ADR marks them UNKNOWN) | | |

## 12. Failed Attempts / Dead Ends

- **One-time bootstrap code in the launcher URL**: rejected, the redemption race hands a local attacker the full token. Do not retry.
- **"A new Windows token file ends with exactly one ACL entry"** (written from Linux): disproved by the real runner. Do not reassert it.
- **`/grant:r` alone as a repair**: leaves explicit entries for other principals.
- **My own incorrect claims, now corrected in the repo:** "docs trio is schema only" (it loaded CDN scripts); "a rebinding page cannot know the token" (the unvalidated Host let the shell and its prompt load under an attacker origin); "the fragment token is never sent" (true for HTTP, but the full URL was a process argument); "the orchestrator is the only caller of the kernel" (section 11).
- **Test-harness mistakes, not product defects:** a fake ASGI `receive()` that replayed `http.request` (failed at FastAPI 0.111); disconnecting early cancelled response bodies; the bundled Chromium ships `--single-process` and `--disable-web-security`, which invalidate multi-context and CORS tests (filter them out); a process scanner that excluded "pytest" also hid the pytest tmp dir.
- **Sandbox hazards (see section 14):** two resets; one destroyed uncommitted work.

- **Mutant design error (v2):** raising the default of `MAX_PENDING_AGGREGATES` survived only because the test overrides that constant; a mutant must change code the test cannot override. Replaced by three mutants of the bound logic.
- **A mutation runner that reported the first line starting with `ERROR`** mislabelled three kills (it picked captured log lines); only `FAILED ` lines identify the test.
- **"Fail-before" by copying the new test file onto `main`** only proves the module is absent. Use mutants.
- **Wizard 401 taken for a new defect** (v3): the auth layer answers 401 to any unknown path before routing; the wizard routes do not exist (E7). Check the report's E-list before calling something new.
- **Harness mistakes, not product defects (v3):** a click on `#thinking-control` fails while it is `display:none` (it appears only while a query runs, on `main` too); a click on `.add-module-btn` races the grid re-render (use a retry); toggles in `settings.js` number 7, not 3 (derive counts from the page). `cut -c` split a multi-byte emoji and made the tool output invalid UTF-8: slice in Python. `/bin/sh` has no process substitution: use `bash -c`.
- **My PR #118 text said a hostile stage injects nothing; it did** (v4): the stage value also reached `class="..."` unescaped, and my fixture only tested the visible text. A fixture must exercise every context a value reaches (text, attribute, URL).
- **A detector with no tests of its own** (v4): my first template-handler regex matched `const online = true`. Detectors need positive and negative tests.
- **A reproduction that is not a control** (v4): a test command containing `sleep 50` made the control fail too. Put the probe in a script file so the launching command line does not contain what is being tested for.
- **I said the real shutdown could not be tested here without trying `main.py`** (v5): it started once `chromadb` was installed in an isolated venv. Try the thing before declaring it untestable; check what is actually missing.
- **A reproduction that changes its own premise** (v5): installing `chromadb` pulled numpy 1.26 and broke the newest scipy; pin `scipy==1.13.1`.
- **A job started with `&` from a script ignores SIGINT** (v5), and Python then leaves it ignored, so `kill -INT` does nothing. Restore the default (`signal.signal(SIGINT, SIG_DFL)` before `exec`) to test Ctrl-C; the repo test does this with `preexec_fn`.
- **A CI job that is green is not evidence a test ran** (v6): the workflow prints no skip reasons and its gate tolerates skips. Make a prerequisite's absence a failure where the CI variable is set, and prove both behaviours locally.
- **An unquoted shell heredoc evaluates backticks** (v6): PR text lost two backticked words silently (stderr said `tests: not found`). Use script files or `<<'EOF'`, and read the stderr.
- **I could not fetch the job log** (v6): the log and artifact URLs point at hosts the sandbox blocks (`x-deny-reason`), so do not plan on reading CI per-test results here.
- **A reconcile invariant that counted the wrong thing** (v7): my first stress/reconcile check counted the loss-only aggregate as a window; every failure was over by exactly one. I confirmed that explanation, fixed the invariant, and re-ran the old code to show it still fails: after changing a test, re-prove it is not vacuous.
- **Equivalent mutants** (v7): positional and equality removal survived until a test built two equal-by-value records and removed the in-flight one from outside. A surviving mutant can mean the code is now protected by another change; write the test that separates them anyway when the review requires the property.
- **A one-off background `main.py` died silently between tool calls** (v7); use a script that starts it, runs the check and stops it by PID.
- **A harness expectation about order** (v7): nested templates complete inner-first; compare scanner output order-insensitively.
- **My own poll command contained the text `sleep 50`** (v8) during a suite run on a tree that still had the fragile test: exactly the trap PR #123 fixes. The failure counts did not change, so the comparison stands, but I stopped using that number.
- **A long background run died at 99% and a background server vanished between calls** (v8): the sandbox was suspended and later reset. A missing summary line means the run did not finish, not that it failed; rerun, in a script that finishes in minutes.

## 13. Verification Evidence

All `CI=true`, Python 3.12.3, `chromadb==0.5.3`, Linux unless stated.

| Head | Check / command | Result |
|---|---|---|
| `c50caa9` (PR #94) | `python3 -m pytest tests -q -p no:cacheprovider --timeout=90 -rfEs` | 2372 passed, 1 xfailed, 0 failed (baseline main `2491ae4`: 2184) |
| | `python3 scripts/check_drift.py` | no FAIL (15 checks) |
| | boundary + Node tests in a venv with `fastapi==0.111.0 starlette==0.37.2 "httpx<0.28"` | 188 passed |
| | 24 security suites (`security|disclosure|auth|export|distill|import|sandbox|traversal|containment`) | 488 passed |
| | mutation review of the boundary (38 mutants) | 38/38 killed |
| | real browser: headless Chromium 153, **Linux**, harness outside the repo | 23/23 |
| | live uvicorn probes, `main.py token`, frozen binary rotate-first | as expected (PR #94 description) |
| | CI | `tests`, `drift-and-ownership`, CodeQL, both Analyze, `token-acl-windows`: success |
| PR #110 branch | full suite, drift | 2184 passed (identical to main); docs only, says nothing about design correctness |
| `ed8890c` (PR #112) | `pytest tests/test_api_auth_boundary.py tests/test_web_auth_js.py tests/test_api_auth_audit.py` | **212 passed** (184 + 4 + 24), per module and together |
| `ed8890c` (PR #112) | CI check runs (GitHub API) | 7/7 completed success: `tests`, `drift-and-ownership`, CodeQL, 3 x Analyze, `token-acl-windows` |
| `2e7d036` (PR #112, v2) | CI check runs | **7/7 completed success** (`tests` finished 10:19Z, 5 min after the push) |
| | the same three modules, current dependencies (FastAPI 0.165.0, Starlette 1.10.0, httpx 0.28.1, click 8.5.1) | **215 passed** (184 + 4 + 27) |
| | the same, at the floor (`fastapi==0.111.0`, `starlette==0.37.2`, `httpx==0.27.2`) | **215 passed** |
| | those plus `tests/test_check_drift.py`; `python3 scripts/check_drift.py` | 249 passed; 15/15 PASS |
| `ed8890c` + 3 tests vs `main` `ef1351f` | full suite, `CI=true`, `--timeout=90`, with `--ignore` of the 4 files that import `chromadb` (`test_break_concurrency`, `test_break_empty_db`, `test_break_security`, `test_system_ctrl`) | PR **16 failed / 2377 passed / 4 skipped / 1 xfailed**; `main` **16 / 2350 / 4 / 1**; failure sets **identical** (8 need `chromadb`; 8 sandbox namespace and seccomp tests this container cannot run). +27 passes = the 24 + 3 new tests. The merged head was **not** re-run in full locally. |
| | mutation review (20 valid mutants; harness outside the repo, gone) | first run 17 killed / 3 survived (request-path background flush, single-flight, loss reported once); 3 tests added; **final 20/20 killed** (two by hang or timeout: per-append timeout removed, single-flight removed) |
| | fail-before: new test file copied onto `main` | collection `ImportError` (module absent): shows absence, not behaviour; the mutation review is the behavioural evidence |
| | trial merge of `main` into the PR branch | clean, no conflicts |
| `72e74c1` (PR #118) | real browser, headless Chromium 158 Linux, harness outside the repo (gone), pages/static/headers from the real server, API responses mocked | **29/29**; negative control (`main` pages under the strict policy) **0/29** with `script-src-attr` and `script-src-elem` violations |
| | `tests/test_web_csp.py` (new) on this branch; on `main`'s pages and policy | 30 passed; fail-before 15 of 30 fail |
| | CSP + boundary + Node live + drift module, current dependencies; at the FastAPI floor | **252 passed**; **252 passed**; drift 15/15 |
| | full suite, `ed8890c`-style differential: this branch vs `main` `ef1351f`, same environment, 4 chromadb files ignored | **16 failed / 2380 passed / 4 skipped / 1 xfailed** vs **16 / 2350 / 4 / 1**; failure sets identical |
| | guard mutation: bare `fetch()` put into `index.js` | caught by `test_web_pages_use_the_authenticating_helpers[index.html]` |
\1| `c36d89b` (PR #112, v4) | targeted: boundary + Node + audit + drift module; current deps; at the FastAPI floor | **257 passed**; **257 passed**; drift 15/15; `main.py` CRLF intact (508 CRLF, 0 bare LF) |
| | full suite alone, 4 chromadb files ignored: this head vs `main` `cc446f8` | **16 failed / 2538 passed / 4 / 1** vs **16 / 2503 / 4 / 1**; failure sets identical (+35 = 27 + 8 new tests) |
| | mutation review of the new drain/id logic (10 mutants; harness outside the repo, gone) | **10/10 killed** by assertion failures (drain without the open window, no forced attempt, no bound, no id, constant id, no `main.py` call, re-raise, spin, no wait for an in-flight append, false success) |
| | the sandbox test that matches any `sleep 50` (`pgrep -f`), clean reproduction on pristine `main` from a script file | passes alone; **fails while an unrelated 50-second sleep runs** (it names that PID); passes again after |
| `145c4b9` (PR #118, v4) | real browser, harness outside the repo (gone): fixed tree; previous commit `72e74c1` | **24/24**; `72e74c1` **22/24**: the new stage check fails there (injected `data-pwn` attribute, class split) and three `script-src-attr` violations |
| | `tests/test_web_csp.py` (43, incl. the detectors' own tests); CSP + boundary + Node + drift module, current deps and floor; drift | 43 passed; **265 passed** and **265 passed**; 15/15 |
| | full suite alone: this head vs `main` `cc446f8` | **16 failed / 2546 passed** vs **16 / 2503**; identical failure sets (+43); a first run showed one extra failure that was the `sleep 50` collision |
\1| `6ae30a9` (PR #112, v5) | targeted: boundary + Node + audit + drift module + e2e file; current deps; at the FastAPI floor | **261 passed, 3 skipped**; **261 passed, 3 skipped** (the e2e tests need chromadb); drift 15/15 |
| | full suite alone, 4 chromadb files ignored: this head vs `main` `cc446f8` | **16 failed / 2542 passed / 7 skipped / 1 xfailed** vs **16 / 2503 / 4 / 1**; failure sets identical (+39 = 27 + 8 + 4) |
| | mutation review of the R1/R2 fixes (7 mutants; harness outside the repo, gone) | **7/7 killed**; the 4 R1/R2 tests were written first: 3 failed before the fix, the rollover case passed (correct baseline) |
| | real server end to end (`main.py`, real EventStream, isolated venv with chromadb) | SIGTERM 0.51 s and SIGINT 0.41 s: 0 rows before, 1 aggregate (`total` 3) after; control `2e7d036`: 0 rows after; broken store: exit 0.41 s, loss logged; locked store (manual): exit 5.39 s, loss logged |
\1\1| `d1ebecf` (PR #112, v7) | targeted: boundary + Node + audit + drift module + e2e file; current deps; at the floor | **293 passed, 4 skipped**; **293 passed, 4 skipped**; drift 15/15; e2e 4 passed in 21 s in the chromadb venv |
| | full suite alone, 4 chromadb files ignored: this head vs `main` `cc446f8` | **16 failed / 2574 passed / 8 skipped / 1 xfailed** vs **16 / 2503 / 4 / 1**; failure sets identical (+71) |
| | queue-integrity tests before and after the fix; the corrected reconcile against the old code; mutation of the fix | **23 of 28 failed before** (stress 20 of 25 seeds), all pass after; the corrected invariant still fails the old code identically; **8/8 killed** |
| `8b7c0f8` (PR #118, v7) | browser, mocked API: this tree; previous `145c4b9`; real application | **29/29**; the new hostile checks fail on `145c4b9`; **10/10** with every GET real |
| | CSP + boundary + Node + drift module; current deps; floor; drift; full suite alone vs `main` | **283 passed**; **283 passed**; 15/15; **16 failed / 2564 passed / 4 / 1** vs **16 / 2503 / 4 / 1**, identical sets (+61) |
| `a87868d` (PR #115, v7) | the test file with the equality assertion; mutation (forced reference not applied) | 4 passed; the forced case fails under the mutation |
\1| v8: the four PRs merged into one tree off `main` `9e50e37` | full suites, 3.12 (no chromadb, 4 files ignored) and 3.11 (chromadb, nothing ignored); targeted per PR on both | 3.12: main `16 / 3020 / 5` vs combined `16 / 3154 / 9`; 3.11: main `8 / 3044 / 1` vs combined `8 / 3182 / 1`; failure sets identical; targeted `431 / 417 / 138 / (8 env + 171)` identical on both interpreters; the new gate tests pass |
| `c16fdc5` (PR #123) | the two survivor tests alone; old body + a decoy; mutation; sandbox directory vs main | 2 passed; the old body **fails** naming the decoy pid; the check still **fails** under the mutation; `8 failed, 37 passed` vs `8 failed, 36 passed` |
| `main` (v8) | per-file bisection of which tests dirty tracked files; which imports dirty `data/context.sqlite`; row counts before and after five context tests | 34 files (31 sqlite, 3 config); `import core.context` alone dirties it; 0 rows added |

**Labels:** the Node live-server test is **not** browser evidence; the browser run is Linux/Chromium only and not part of CI; the Windows evidence is one runner as the built-in Administrator with English names and lists ACL entries only (**no second-account read was attempted**); POSIX checks say nothing about NTFS. **Not performed:** a real desktop launcher, macOS, a frozen build on Windows/macOS, a truly separate host, the second-account Windows test, anything for PR #112 beyond the 212 tests.

## 14. Environment / Tooling Assumptions

- Python 3.12; Node v22 (needed by `tests/test_web_auth_js.py`; under `CI=true` a missing Node **fails** the test).
- The full suite needs `chromadb==0.5.3` (the repo's deliberate pin, DEBT-032) plus the packages in `requirements.txt`. In a fresh sandbox `interface.api` imports with only `pytest pytest-asyncio pytest-timeout httpx pyyaml tomli tomli-w click rich requests aiofiles pydantic fastapi uvicorn[standard] datasketch`, but the full suite needs the rest.
- **The sandbox is unreliable:** background processes die when it restarts; pip downloads were ~250 kB/s with no cache after a reset, so install in short foreground steps under `timeout`; the network allowlist includes `pypi.org`, `github.com`, `api.github.com`, `registry.npmjs.org`. **Commit and push early; a reset destroyed uncommitted work once.**
- Traps: `pkill -f <pattern>` kills your own shell if the pattern is in the command line; `ss` is not installed; test `\r` with Python, not `$'\r'` in `sh`; some repo files are CRLF (`main.py`, `core/event_bus.py`, `tests/conftest.py`, `KNOWN_ISSUES.md`) so edit them preserving line endings.
- Pushing: use `git -c http.extraheader="Authorization: Basic <base64 x-access-token:TOKEN>"` so the token is not stored in the URL or git config.
- The browser/live/mutation harness scripts lived in `/tmp` and `/home/claude/e2e` and are **gone**. To rebuild: `npm i @sparticuz/chromium puppeteer-core` (67 MB Chromium inside the package), launch with `args` filtered of `--single-process`, `--no-zygote`, `--disable-web-security`, `--allow-running-insecure-content`, `--disable-site-isolation-trials`; start the server with `setsid nohup` and match processes by script file name.

- **Nov 24 session environment (ephemeral, gone with the sandbox):** `/home/claude/venv` (current dependencies) and `venv-floor` (the pins above); extra installs `feedparser trafilatura aiohttp beautifulsoup4`; `chromadb` and `sentence-transformers` not installed. Rebuild by the command lists in this section. Worktrees for the mutation run, `main` and this branch were disposable.
- **Tool traps seen on Nov 24:** a `sleep` of 90 s or more inside one tool call was stopped by the tool layer twice with "the credential it was run with is no longer valid" (no GitHub credential was involved); poll with sleeps of 60 s or less. A background `pytest` started with a plain `&` died silently at about 42 percent; `setsid nohup` runs finished. The unauthenticated GitHub API is exhausted for the shared egress address; the saved token (valid for `1h0lde4`, push access, checked read-only first) was used for checks and for one fast-forward push, per the standing owner instruction.
- Running the suite dirties tracked files (section 15): `git checkout -- config data` before committing.
- **Browser harness (v3, rebuilt, gone with the sandbox):** `npm i @sparticuz/chromium puppeteer-core` (the module's export is under `.default`); a launcher that starts `interface.api:app` with `OCBRAIN_API_TOKEN` and `OCBRAIN_API_TOKEN_FILE` set and the working directory outside the repo, with an optional mode that forces the strict policy for a negative control; `puppeteer` request interception serving the real pages and static files and mocking only `/status`, `/modules`, `/config`, `/query`, `/train/*`, `/modules/new` and `/api/wizard/*`; a `securitypolicyviolation` listener installed with `evaluateOnNewDocument`; the token adopted from the `#token=` fragment. Stop servers by PID (`ps -eo pid,comm,args | awk ...`), never `pkill -f`.
- **Real-server harness (v5, gone with the sandbox):** `/home/claude/venv-e2e` (light dependencies + `chromadb==0.5.3` + `scipy==1.13.1` + `pytest-timeout`); `main.py` from a throwaway working directory (its `.data/` lands there; the repo tree stays untouched); the token via `OCBRAIN_API_TOKEN` and `OCBRAIN_API_TOKEN_FILE`; port 7437; a launcher that restores SIGINT before `exec`; the SQLite file read read-only (`file:...?mode=ro`); a lock held by a second process with `BEGIN EXCLUSIVE`; a broken store by renaming the database file and creating a directory at its path. Stop servers by PID.
- **CI facts (v6, from `.github/workflows`):** job `tests` installs the pinned requirements (including `chromadb`) and runs plain `pytest tests/ -q --tb=short`; the gate step tolerates only the failures listed in the D10 known-environmental-failure manifest, fails on ERRORs and unlisted failures, and requires some tests to have passed; it does not treat skips as failures. GitHub sets `GITHUB_ACTIONS=true` on the runner.
- **Rebuilding the environment after the v8 reset (nothing below is in the repo; it was all lost):** (1) `git clone https://github.com/1h0lde4/ocbrain-v4.1.git` and add worktrees for the branches in section 7; (2) a venv with `pytest pytest-asyncio pytest-timeout httpx pyyaml tomli tomli-w click rich requests aiofiles pydantic fastapi "uvicorn[standard]" datasketch feedparser trafilatura aiohttp beautifulsoup4`; without `chromadb` four test files cannot be collected (`test_break_concurrency`, `test_break_empty_db`, `test_break_security`, `test_system_ctrl`: pass `--ignore` for them); (3) for `main.py` and the end-to-end tests, a second venv with `"chromadb==0.5.3"` and **`"scipy==1.13.1"`** (chromadb needs numpy 1.x; the newest scipy needs numpy 2); installing chromadb takes a few minutes, not hours; (4) Python 3.11: `pip install uv`, `uv python install 3.11`, `uv venv --python 3.11`, `uv pip install ...`; (5) the browser harnesses (mocked and real-application) and the mutation harness are gone: the first needed `npm i @sparticuz/chromium puppeteer-core` (import via `.default`) and a launcher for `serve.py`-style real servers; their checks are listed in the PR #118 and #112 descriptions and section 13. The unauthenticated GitHub API is rate-limited from the sandbox; use the saved token read-only for checks.
- **CI logs are not reachable from the sandbox** (their hosts are outside the allowed domains); read check-run conclusions through `api.github.com` instead.

## 15. Unresolved Questions / Risks / Blockers

| Item | Evidence | Options | Disposition | May work continue? |
|---|---|---|---|---|
| **O1** opt-out principal for control-plane auth | ADR-KERNEL-09 §9 | (a) same as owner, (b) deny T3 | recommended: (b) for T3, (a) for T1/T2; **undecided** | design yes, implementation no |
| **O2** reads and `execute.query` | ADR §9 | authn-only vs governed | recommended authn-only + coverage test | as above |
| **O3** T3 initial verdict | ADR §9 | allow with audit vs ESCALATE | recommended allow with audit (no approval channel) | as above |
| **O4** `actor`/`resource` as fields or metadata | ADR §9 | fields (recommended) | undecided | as above |
| **O5** drift rule forbidding `interface/` from calling the kernel | ADR §9 | add | undecided | as above |
| PR #112 `get_settings()` semantics (effective vs resolved mode) | section 8 | review callers | needs owner/reviewer eyes | yes |
| Multi-worker audit behaviour | not tested | each worker keeps its own queue; probably fine | verify | yes |
| EventStream default path is cwd-relative | read | anchor it | separate defect | yes |
| Token plaintext in saved preferences | owner informed | rotate, secret store | owner's call | yes |
| Concurrency | other sessions push to branches and merge | always re-fetch; never overwrite | standing | yes |
| Running the test suite rewrites tracked `config/models.toml`, `config/settings.toml`, `config/sources.toml` and `data/context.sqlite` (also on pristine `main`) | v8 investigation (section 0): 34 test files; an import-time singleton at `core/context.py:320` opens the repo database at import; the database is gitignored but tracked; config saves drop comments | the owner chooses among (a) untrack the database, (b) a lazy singleton, (c) an env override for `DB_PATH` (recommended a + c); then isolate the three config-writing test files | owner's decision | yes: it only dirties the tree (0 rows added in five probed files) |
\1| #112: the real shutdown path | **RESOLVED in v5**: run end to end (SIGTERM, SIGINT, broken and locked store) and covered by `tests/test_main_shutdown_e2e.py`; with a locked store the exit is bounded by SQLite's 5 s busy timeout (5.39 s measured), not by the drain | section 13 | closed | yes |
| #112: the four end-to-end tests start the whole application in CI (startup time, crawlers, port 7437, cold heavy imports) | the first green run (`6ae30a9`) could not prove they ran; v6 makes a missing prerequisite a failure under `GITHUB_ACTIONS` | confirm a green `tests` job on `990a0b7`; if flaky, lengthen the startup bound or make them opt-in by an environment variable, but never silently skippable in CI | closed by the green run on `990a0b7` (a skip would have failed it); one run is not stability | yes: it is a draft |
| #112: Windows shutdown behaviour | the end-to-end test is POSIX only; the Windows CI job covers the token ACL only | a platform-appropriate Windows test (CTRL_BREAK_EVENT or a service stop) if Windows is a supported host | open | yes |
| #112 finding 112-01: a disabled period that ends across a restart has no `api.auth_enabled` | report A15 and section 6 item 16; pinned by a test; the PR carries the options | the reviewer recommends reading the last persisted mode, **only after** (1) a stable EventStream location with a compatibility decision for existing databases, (2) a single instance or a concurrency-safe transition, (3) tests for both restart directions, (4) defined behaviour when the previous mode is unreadable; alternatives: record the startup mode every start, or keep the documented per-process behaviour | owner's decision | yes |
| `tests/core/sandbox/test_namespace_backend.py::test_cancel_kills_all_descendant_processes` fails whenever any process has `sleep 50` in its command line | reproduced on pristine `main` | section 17 item 8 (a unique marker) | not changed | yes |
| Duplicate audit records after a timed-out append (EventStream appends run in a thread, `core/events/event_stream.py` line 228) | read; report section 6 item 12 | accept at-least-once (documented), or dedupe on `transition_id` | owner's call | yes |
| `chromadb` / `sentence-transformers` not installed in this sandbox | 4 files ignored, 8 tests fail on import | install in a longer session | CI covers them | yes |

## 16. Relevant Information / References

- PRs: #94 (merged), #110 (merged), #93 (merged), #89 (merged), #112 (draft), #108 (owner's register reconciliation, merged).
- ADR: `docs/architecture/decisions/ADR_KERNEL_09_CONTROL_PLANE_AUTHORIZATION.md` (its §6 is the test plan T1-T12; its §3 is the inventory of the 11 control-plane operations with handler lines at the time).
- Report: `docs/reports/api-exposure-and-auth-boundary-oct2026.md` (decisions A1-A14, residuals).
- Ownership register: `docs/engineering/DEBT_BRANCH_OWNERSHIP_REGISTER_2026-11-02.md` (implementation owner for DEBT-025 follow-ups was UNASSIGNED).
- Project memory file `debt-025-api-auth` holds the owner's decisions verbatim.
- Commands: `ocbrain token --show|--rotate`, `scripts/check_drift.py`, `scripts/check_token_acl_windows.py` (Windows only, run by the CI job).

## 17. Next Steps

v1 steps 1-6 were carried out in v2 (section 0): CI read, PR #112 verified (fail-before replaced by a 20-mutant review, three tests added), the report updated, the PR description rewritten, nothing merged. What remains, in order:

1. **Verify state first** (section 18). Expected: the four PR heads listed in section 0 v8, #112 and #118 still drafts, none merged; if the owner has reviewed or merged any of them, adapt (item 2).
2. **Owner review of #112, #115, #118** (the owner's step; do not merge). **#115 is the only PR the reviewer considers ready for a merge decision.** Two decisions on #112: **D1** (112-01; the reviewer again recommends settling the stable EventStream location and process topology first, see section 15) and **D2** (accepting the effective-mode `get_settings()`, recommended). The `tests` job is green only if the four end-to-end tests ran (a skip fails under `GITHUB_ACTIONS`). #112 and #118 are not file-independent (shared report and `test_api_auth_boundary.py`), but they integrate cleanly; recheck the combined report after any integration. If the owner merges #112 on an explicit instruction: open a small **docs PR** that updates the DEBT-025 register row (an append-only addendum after the "Superseded Nov 17" bracket; "the durable audit residual remains open" is superseded, not deleted) and `CURRENT_STATE.md` (R-13). Neutral wording, written after the merge. Mind CRLF files. #118 needs a human click-through (no other browser, Windows, macOS or frozen build either).
9. **If the owner chooses to read the last persisted mode (112-01):** first settle the prerequisites in report section 6 item 16 (a stable EventStream location and a compatibility decision, a single instance or a concurrency-safe transition); then implement the plan in PR #112's description (a read method on the audit sink, seed the previous mode at the first `get_settings()` of a process, the four transition cases, defined behaviour for an unreadable store) with tests for both restart directions, extending the end-to-end test with a restart.
3. **ADR-KERNEL-09 implementation** only after the owner decides O1-O5: its own PR(s), following its section 6 T1-T12. Use the corrected caller list (section 11) for the drift rule.
4. **CSP hardening: DONE as PR #118 (draft, CI 7/7); the wizard was removed in it.** Remaining: a human click-through and the owner's review. Later, separate jobs if wanted: remove the `style=` attributes and tighten `style-src`; escape `e.message` and the `settings.js` `value=` interpolations; `encodeURIComponent` in `trainModule`.
5. **Windows second-account test** (own PR, no decision needed): extend `scripts/check_token_acl_windows.py` and the `token-acl-windows` job to create a local user, attempt to read the token file as that user and assert denial; label what it does and does not prove.
6. **Flaky updater test: DONE as PR #115 (open, CI 7/7).** Waiting for the owner to merge.
7. **Tracked-file side effects of the suite (investigated in v8; waits for the owner).** Choose among (a) untrack `data/context.sqlite`, (b) a lazy `context_memory`, (c) an env override for `DB_PATH` (recommended a + c), see section 0 v8 and section 15. Then: a test-only PR that points `test_module_factory.py`, `test_module_factory_security.py` and `test_model_router.py` at a temporary config directory. Separately: anchor the EventStream default path (tied to D1).

8. **Fragile sandbox test: DONE as PR #123** (open, CI green on both Python legs, test only). Waiting for the owner to merge.

Item 5 (the Windows second-account test) can start without the owner, but needs a Windows runner and CI iterations; 7 waits for the owner's choice; 3 is blocked on O1-O5; 2 (review of #112, #115, #118, #123, and D1/D2) is the owner's. **For a fresh session the useful order is: verify state (section 18), rebuild the environment (section 14), then item 2's follow-ups; do not start item 7 or 3 without the owner.**

## 18. Resume Instructions

First, in order:
1. Read `PROJECT_INSTRUCTIONS.md` (Project knowledge).
2. `git fetch origin`; verify `main` (`5642362` when this was written; it moves often, other sessions merge into it), the four PR heads (#112 `937e52a`, #115 `d70f36f`, #118 `d87f463`, #123 `c16fdc5` unless someone pushed) and this branch's tip. Check whether any of the four has been merged (`git merge-base --is-ancestor <head> origin/main`). If `main` moved, trial-merge it into each branch (they merged cleanly at `9e50e37` and at `5642362`). **Resolve any mismatch before changing code.**
3. Verify the handoff against the live repository (a state snapshot goes stale in hours here): are #94/#110 still merged, is `interface/auth_audit.py` still absent from `main`, has anyone changed the DEBT-025 row?
4. Confirm the test environment (section 14) before trusting any green or red. **It does not exist after the v8 sandbox reset: rebuild it first** (section 14, the rebuilding item). Read section 0 v8 before anything else.
5. Begin at step 2 of section 17. Do not redo completed work unless verification contradicts this file. If the repository contradicts it, correct this file; do not choose whichever source is convenient.

## 19. Transfer Status

**TRANSFER READY**: all material work is in Git and pushed (PR #112 branch `937e52a`, PR #115 branch `d70f36f`, PR #118 branch `d87f463`, PR #123 branch `c16fdc5`, and this handoff branch with v8 on top of v7; verified with an unauthenticated `git ls-remote`), nothing material exists only in the sandbox (the sandbox was reset and only unpushed local state was lost: the harnesses and helper scripts, none required), and the next action is defined. This does **not** mean the work is complete: #112 and #118 are drafts, #115 and #123 are open, none is merged, #118 has had no human click-through, finding 112-01, the effective-mode acceptance and the tracked-file choice await the owner, Windows shutdown is unverified, ADR-KERNEL-09 is unimplemented and unaccepted, and DEBT-025 remains OPEN.
