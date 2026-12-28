# API exposure and authentication boundary (DEBT-025)

**Dates:** first written Oct 27, 2026; revised Oct 31, 2026 after the PR #94 review.
**Status of this document:** the exposure facts below were established against the live code (VERIFIED = traced
or executed, as marked). The design decisions are IMPLEMENTED on the branch that carries this file.
**A1 (default-on authentication) was ACCEPTED by the owner on Oct 28, 2026.** Decisions A2-A14 were
authorised as a remediation plan on Oct 31, 2026 and remain open to the owner's review.
**DEBT-025 is not closed** (section 7).

## Corrections to the first version of this report
Review of the first version found three statements that were wrong or incomplete; they are corrected here and
the fixes are below.
1. "The docs trio is schema only." Wrong: `/docs` and `/redoc` loaded scripts from `cdn.jsdelivr.net` into the
   same origin as the UI and its `sessionStorage` token. They are now disabled (A2).
2. "A page using DNS rebinding needs the token, which it cannot know." Incomplete: the `Host` header was never
   validated, so after rebinding the genuine shell and its token prompt loaded under the attacker's origin, and a
   user who typed the token into that prompt gave it to the attacker's page. Closed by A9.
3. "The tray hands the token over in the URL fragment, never sent to the server." True of HTTP, but the whole URL is
   an argument of the browser launcher process, readable by every local user (`/proc/<pid>/cmdline`, `ps`).
   Reproduced with an unprivileged uid; removed by A11.

4. "The Windows ACL ends with exactly one entry." Written from Linux and wrong. The first real Windows run
   (`token-acl-windows`, `windows-latest`) failed: a new file already carries explicit `SYSTEM`,
   `BUILTIN\Administrators` and `OWNER RIGHTS` entries that `/inheritance:r` does not remove, and `/grant:r` alone
   leaves other explicit entries in place. The invariant and the recipe were changed after seeing that (A12, E12).

## 1. Exposure, as established

| # | Fact | Evidence | Status |
|---|---|---|---|
| E1 | The only server launch path binds `127.0.0.1`, hard-coded; only the port is configurable (`global.web_ui_port`). There is no host setting. | `main.py` (uvicorn call) | VERIFIED (read) |
| E2 | The repository ships no Dockerfile or compose file, and no listener other than that uvicorn call exists outside tests and docs. | `grep -rn "uvicorn\|start_server\|HTTPServer\|socket.bind"` | VERIFIED (grep) |
| E3 | `interface.api:app` is an importable ASGI app. It can be served on any address (`uvicorn interface.api:app --host 0.0.0.0`), put behind a proxy, or forwarded. The hard-coded bind is a property of one launcher, **not** a boundary of the API. | code structure; E2 | VERIFIED (reasoning from E1/E2) |
| E4 | Before this change there was no authentication on any route. The only request gate was `CSRFHeaderMiddleware`: non-safe methods need the header `X-OCBrain-Local`. Its value is not checked and is the same constant in the CLI and the web UI: anti-CSRF, not authentication. | `interface/api.py`, `interface/cli.py`, `interface/web/*.html` | VERIFIED (read) |
| E5 | No CORS middleware is installed, so cross-origin browser pages cannot read responses; a cross-origin preflight is rejected. | `grep -rn CORSMiddleware`; real-browser run | VERIFIED (grep, executed) |
| E6 | Runtime route table at this revision: 31 (method, path) pairs: 30 protected and 1 public (`GET /`), plus the `/static/` mount. Enforced by a test that walks the real route table and the `/brain/v2` router. | `app`, `app.openapi()`, `core/brain_api.register()` | VERIFIED (executed) |
| E7 | `web/wizard.html` called `/api/wizard/*`; no such route exists in the Python code, and nothing linked to the page (`index.html`, `settings.html` and `interface/tray.py` open only the root UI and `settings.html`). Its script also used bare `fetch()`. The page and script are removed in PR #118. | `grep -rn wizard` over `*.py`, `*.html`, `*.js` | VERIFIED (grep); removed in PR #118 |
| E8 | The `Host` header was not validated: `Host: evil.example:7437` got 200 for `/`, `/static/auth.js` and `/openapi.json`. | live request, pre-fix | VERIFIED (executed) |
| E9 | In a PyInstaller `--onefile` build the default token path (`Path(__file__)/../data/api_token`) resolved inside the per-run `_MEI…` temp directory: a new token each start, invisible to a separate process. | throwaway Linux build, run twice | VERIFIED (executed, Linux only) |
| E10 | In a packaged install the binary named `ocbrain` is the server (`main.py`), not the CLI; in a pip install `ocbrain` is the click CLI. | `install/build.py`, the deb/service file, `pyproject.toml` | VERIFIED (read) |
| E12 | On Windows (`windows-latest`, built-in Administrator account, elevated): a freshly created file already has explicit `SYSTEM`, `Administrators` and `OWNER RIGHTS` entries, so no `icacls` recipe reaches "one entry" without removing principals that cannot be excluded in practice; `/inheritance:r` removes nothing from them; `/grant:r` leaves any other explicit entry (an added `Everyone` entry survived). `/reset` → `/inheritance:r` → `/grant:r` leaves only the user (SDDL prints this account as `LA`). | `token-acl-windows` job: icacls listing and SDDL, read from the check annotations | VERIFIED (executed on Windows, one runner) |
| E11 | The CLI group's optional `QUERY` argument swallowed the first token under click 8.5: `ocbrain status` posted the text "status" to `/query`. Pre-existing on `main`. | pristine `main`, `CliRunner` | VERIFIED (executed) |

### Who can reach the port, and what the boundary changes

| Actor | Before | After |
|---|---|---|
| Remote host | Unreachable only because of E1. Reachable through E3 with full control-plane access. | Needs the token, and a `Host` that names this machine (or an explicitly allowed name). |
| Another OS user on the same machine | Full access (loopback is not per-user). | Needs the token; the token file is owner-only (0600; owner-only ACL on Windows), and the token is never on a command line. |
| A web page via DNS rebinding to `127.0.0.1` | Same-origin after rebinding: full access, and the shell and token prompt reachable. | Refused by the `Host` allowlist before anything is served (A9); the token is still required for every API route. |
| A cross-origin page, ordinary CSRF | Blocked by the custom header (E4/E5). | Unchanged, and now also needs the token. |
| A process running as the **same user** as OCBrain | Full access. | **Unchanged in effect:** it can read the token file. Not defended against. |

## 2. Decisions
All IMPLEMENTED. "Owner ruling" is the state of the owner's own decision.

| ID | Decision | Owner ruling |
|---|---|---|
| A1 | **Default-on bearer token on every route that is not explicitly public.** Loopback binding alone is not an adequate boundary. `/health` stays protected. The opt-out stays explicit and auditable. | **ACCEPTED** (Oct 28) |
| A2 | **Deny by default, pinned allowlist: `GET`/`HEAD` of `/` and `/static/*` only.** The interactive docs are disabled; the schema at `/openapi.json` needs the token. | authorised plan (Oct 31); docs-disabled was chosen over self-hosting the docs UI, reversible |
| A3 | **Pure-ASGI middleware, outermost.** Runs before routing (unknown paths give 401, not 404) and does not buffer SSE. Rejection happens before CSRF, routing or any handler. | authorised plan |
| A4 | **One per-installation secret**: `OCBRAIN_API_TOKEN`, else the token file; `secrets.token_urlsafe(32)`, `O_EXCL`, owner-only; under 32 characters refused; constant-time compare; never logged, never in an event, never on a command line. | authorised plan |
| A5 | **Opt-out is explicit, loud and audited on every transition:** `OCBRAIN_API_AUTH=disabled` or `global.api_auth = "disabled"`; any other value, a typo included, means required; `PUT /config` cannot change it. Disable and re-enable are each logged, emitted (`api.auth_disabled`, `api.auth_enabled`) and persisted (A15). | authorised plan |
| A6 | **Denials are audited with a bounded rate:** WARNING log + `api.auth_denied` (reason, method, sanitised path, client; never the credential), at most 20 per 10 s then a suppressed-count summary. The HTTP body is a generic 401; every request is still rejected. Each window also yields one persisted aggregate (A15). | authorised plan |
| A7 | **Misconfiguration fails closed:** startup abort, or 503 at request time; never open. A directory, dangling symlink, unreadable or short token file is a 503, not a 500. | authorised plan |
| A8 | **Clients carry the token:** the CLI reads env or the token file; `web/auth.js` keeps it in `sessionStorage` only and prompts once per tab; the one SSE stream uses a `fetch`-based reader because `EventSource` cannot send headers. | authorised plan |
| A9 | **`Host` allowlist in required mode:** `localhost`, `127.0.0.1`, `::1`, plus `OCBRAIN_API_ALLOWED_HOSTS` / `global.api_allowed_hosts` for a proxied deployment. Names only, port ignored. Checked before the public allowlist. Not applied under the explicit opt-out. | authorised plan |
| A10 | **Token location and lifecycle:** frozen builds use a per-user directory (`%LOCALAPPDATA%\OCBrain`, `~/Library/Application Support/OCBrain`, `$XDG_DATA_HOME/ocbrain`); the file is re-checked on every request, so `ocbrain token --rotate` or deleting it revokes the old token without a restart. | authorised plan |
| A11 | **The tray never puts the token on a command line.** The page asks once per tab; `ocbrain token --show` prints it. A one-time-code scheme was rejected: a local attacker could win the race to redeem it and obtain the full token. | authorised plan |
| A12 | **Windows:** a new token file (and a rotation temp file) is created by `CreateFileW` with an owner-only, non-inheriting DACL, so it is private from its first instant. On every load the DACL is read as SDDL (SIDs, language-independent) and **no principal other than the current user, SYSTEM, Administrators and OWNER RIGHTS may have an allow entry** (full control is not required). A file that fails is **refused and left untouched** (startup fails, requests get 503, the message names the principals) until the token is replaced (`ocbrain token --rotate`); it is not repaired, and the exposure is **recorded** (Policy B: a fingerprint in a private sidecar file), so it stays refused after a hand fix and after a restart. A file that passes but still inherits from its directory gets `icacls /inheritance:d`, which keeps its entries and grants nothing. The original `/reset`, `/inheritance:r`, `/grant:r` recipe described above is retired (it exposed the token to a second account while it ran: PR #133). Validated by the `token-acl-windows` CI job (`scripts/check_token_acl_windows.py`: ACL listings, SDDL, a second Windows account, races); the unit tests stub `icacls` and prove logic only. See `debt-025-windows-token-second-account-dec2026.md`. | authorised plan |
| A13 | **Baseline security headers** (CSP with no external origin, `nosniff`, `DENY`, `no-referrer`). `script-src 'self'`: the shipped pages keep their script in `/static/*.js` and wire events with `addEventListener` and `data-action`, so an injected inline script or `on*=` attribute does not run (`tests/test_web_csp.py`). `style-src 'unsafe-inline'` stays because the pages still carry `style=` attributes. | authorised plan |
| A14 | **`ocbrain token [--show|--rotate]`** in both entry points (the pip CLI, and `main.py` for packaged installs); the CLI group now runs a known subcommand before treating text as a query (E11). | authorised plan |
| A15 | **Authentication audit records are durable (`EventStream`).** Every disable is persisted before it takes effect, and so is every re-enable that happens while the process runs (`transition_id`, mode, previous mode, source, pid, UTC time). A process that starts in `required` mode writes no record, so the end of a disabled period across a restart is not recorded (section 6 item 16). Denials are persisted as bounded *aggregates*: one record per window (`aggregate_id`, window start and end, total, per-reason counts, logged and suppressed counts, counted losses), never one per request; the log and event flood protection is unchanged. Never persisted: tokens, `Authorization` headers, request paths, client addresses. **Fail closed:** a pending `api.auth_disabled` record keeps the *effective* mode `required` (the opt-out takes effect only once its record is stored); a store failure or timeout is logged, retried after a backoff and never raised into a request; failing to store a denial aggregate or an `api.auth_enabled` record changes nobody's access. At a normal shutdown `main.py` calls `drain_audit()`, which closes the open window and makes one bounded final attempt (5 s, ignoring the retry backoff) to persist what is pending. The flood-protection summary (the warning line and the `throttled` event) is emitted when a window closes, by whichever path closes it (a later denial, the window timer, shutdown); on `main` it appeared only when a later denial arrived, so it now also appears at the end of a quiet window. The `throttled` event and the `api.auth_disabled` announcement are live notifications on the in-process EventBus, not durable records: the suppressed count survives only as the aggregate's `suppressed`, and the `api.auth_disabled` announcement reports a *requested* transition (its payload's `effective` is what is enforced at that moment, `required` until the record is durable); the `EventStream` record is the evidence that the transition took effect. At shutdown, overflow losses that no later aggregate would carry are added to the newest pending aggregate, or queued as a loss-only aggregate. Code: `interface/auth_audit.py`, `interface/auth.py`. | approved specification (owner, Nov 2) |

Rejected: cookie sessions (more state, a CSRF surface, no gain on one machine); a `?token=` query parameter (logs,
history); a one-time bootstrap code in the launcher URL (race, see A11); relying on the bind address alone (E3);
partial protection of only the mutating routes (reads such as `/config`, `/debug`, `/executions/*` are sensitive);
a middleware that fails open when unconfigured (the direct-`uvicorn` case in E3).

## 3. Route table (the test is the authority)
Public (1, plus the `/static/` mount): `GET /`.
Token required (30): `GET /status`, `/health`, `/modules`, `/config`, `/debug`, `/dashboard`, `/introspection`,
`/events`, `/updates`, `/openapi.json`, `/executions/{id}`, `/executions/{id}/events`, `/brain/version`,
`/brain/v2/status`, `/brain/v2/version`; `PUT /config`; `POST /query`, `/train/{module}`, `/distill`, `/export`,
`/import`, `/modules/new`, `/evolve/plan`, `/rollback`, `/update/install`, `/update/restart`, `/brain/v2/query`,
`/brain/v2/distill`, `/brain/v2/export`, `/brain/v2/import`.

## 4. Operating it
* **Show the token:** `ocbrain token --show` (prints only the token; safe in `$(...)`). `ocbrain token` alone prints where
  it lives. In a packaged install the binary `ocbrain` answers the same command before starting anything.
* **Where it lives:** a source checkout, `data/api_token`; a frozen build, the per-user directory in A10; or
  `OCBRAIN_API_TOKEN_FILE`; or the `OCBRAIN_API_TOKEN` environment variable (wins over the file).
* **Use it:** `curl -H "Authorization: Bearer $(ocbrain token --show)" http://127.0.0.1:7437/status`.
* **Rotate or revoke:** `ocbrain token --rotate`, or delete the file. A running server notices on its next request.
  (Not available for an environment-variable token.)
* **Browser:** open the UI and paste the token once per tab. There is no token in the launcher URL.
* **Behind a proxy:** add the public name with `OCBRAIN_API_ALLOWED_HOSTS` or `global.api_allowed_hosts`.
  `uvicorn --root-path` is supported.
* **Monitors** that hit `/health` need the bearer token.
* Tests opt out through one autouse fixture in `tests/conftest.py`; `tests/test_api_auth_boundary.py` re-enables it.

## 5. Interaction with other work
* Control-plane **authorization** stays open (section 7): an authenticated caller can still reach `/update/*`,
  `/config`, `/import`, `/export`, `/distill` and `/rollback`, none of which call `GovernanceKernel`.
* CTX-EXPORT-001 / `import_module()` was bounded only by localhost-bind + CSRF. It is now also behind the token and
  the `Host` allowlist. The path-containment fixes are unchanged.
* Dependabot PRs that bump the pinned actions in `ci.yml` will not touch the new Windows job's pins; bump them together.

## 6. Residual scope (explicit)
1. **Same-user processes can read the token file.** Not defended against. A different mechanism (OS keyring,
   per-process credentials) would be a separate decision.
2. **`style-src 'unsafe-inline'` remains in the CSP** (the pages and their templates still carry `style=` attributes).
   Script no longer has it: `script-src 'self'`, with each page's script in `/static/index.js` and `settings.js`, so
   the browser blocks an injected inline script or `on*=` attribute. That is a mitigation, not a
   guarantee: injected markup, links and style still render, and the token stays readable by any script that does run
   from `'self'`. CSP does not make HTML interpolation safe, and the pages' delegated `data-action` handlers mean
   injected markup could take part in the application's own dispatch, so every value that reaches markup in `index.js`
   and `settings.js` is now handled on purpose: escaped (`escapeHtml`, including every setting label, key and the config
   `value=`), coerced to a finite number (`safeCount`, `safePercent`), built with `textContent` (the module-grid error),
   encoded (`encodeURIComponent` in the training URL), reduced to a class token (the status class), or taken from an
   allowlist (the stage class). `tests/test_web_csp.py` enforces this: it tokenizes the page scripts and fails on any
   `${...}` inside a markup template that is neither wrapped in `escapeHtml(...)` nor on a short, justified reviewed
   list, so a new raw interpolation must be reviewed before it can pass. An HTTP error response is now an error, not
   data: before, a 401 or 500 body `{"detail": ...}` was rendered as a module called "detail" and as an all-off settings
   page. Checked in a real headless Chromium on Linux (a harness outside the repo, not part of CI) against mocked API
   responses, with hostile values for each of these paths, and against the real running application (every GET real;
   mutating calls intercepted). On December 14, 2026 the owner also clicked through the merged pages in **Firefox on Ubuntu**:
   no Content Security Policy message in the console, and the status line, navigation, module cards, a Settings toggle,
   sending a chat message and the separate settings page all worked. Not checked: Windows, macOS, Safari or a frozen build.
3. **No lockout.** Denial logging is bounded; a flood is still answered, at about 400 requests per second measured.
4. **The `Host` allowlist does not apply under the explicit opt-out.**
5. **Whether a browser keeps the `#token=` URL in its history** is no longer relevant to the tray (it sends none),
   but a user can still paste a `#token=` fragment by hand; `auth.js` adopts it.
6. **Windows evidence comes only from the CI job, from one runner.** It ran as the built-in Administrator account
   (elevated; SDDL `LA`) with English display names, and it lists ACL entries; it does not attempt a read as a second
   account. Not tried: a standard (non-admin) user, a domain account, another display language, a file on a non-NTFS
   volume. macOS and a frozen build on Windows/macOS were not run.
7. **A real desktop launcher** (`xdg-open`, Chrome, Firefox, Safari) was not exercised; the no-token-on-a-command-line
   property is tested with a stand-in launcher plus a positive control that shows the detector sees a leak.
8. **Multi-user hosts** were simulated with an unprivileged uid in one container.
9. **`web/wizard.html` targeted routes that do not exist** (E7); removed in PR #118.
10. **The CLI parsing fix (E11) is a minimal change to the group, not a CLI redesign.**
11. The web helpers (`web/auth.js`) are executed under Node against a live server (`tests/test_web_auth_js.py`) and,
    separately and outside CI, in headless Chromium on Linux. The Node run is not browser evidence.
12. **Durable audit records are at-least-once and per process.** A store call that times out can still have landed and is
    then retried, so a duplicate record is possible: `transition_id` identifies a duplicate transition and `aggregate_id` a duplicate aggregate.
    Single-flight protects concurrent flush coroutines, not the storage operation: a timed-out append keeps running in
    its executor thread, so a retry can overlap it and both can land (`tests/test_api_auth_audit.py` pins the retry
    without loss, the duplicate and the overlap). Each worker process keeps its own pending queue and its own denial
    window, so a multi-worker deployment writes one aggregate per worker per window; this was not exercised with
    real multiple processes.
13. **A permanently broken store keeps an opt-out from taking effect.** By design: `disabled` is enforced as `required`
    until `api.auth_disabled` is stored, and the error is logged. The operator has to repair the store.
14. **Aggregates are bounded** (`MAX_PENDING_AGGREGATES`, 100 per process): on overflow the oldest is dropped and the loss
    is counted in a later aggregate. **Queue invariant:** every enqueued record is persisted, still pending, or counted
    in `dropped_aggregates` / `dropped_denials`; nothing is discarded uncounted. It holds because (a) the record being
    handed to the sink is reserved: it is never evicted and its payload is never mutated (the shutdown fold goes to
    another aggregate, or to a loss-only one); (b) a persisted record is removed by identity, never by position or
    equality; (c) accounting is transitive: an evicted aggregate's own `dropped_*` counts are carried on with its
    `total`. Two defects against this invariant were found by review and fixed (an in-flight aggregate could be evicted
    during its own append, after which a different, unpersisted record was removed; and a long outage under-reported
    losses because eviction ignored the counts an aggregate carried). A seeded concurrent stress (25 seeds, random store
    failures and delays, overlapping flushes and enqueues) reconciles every denial and every aggregate exactly. At a normal shutdown `drain_audit()` closes the open window and makes one bounded final
    attempt (5 s) to persist what is pending, including overflow losses not yet reported; after a kill, a crash or a failed
    final attempt, pending records and an open window are lost (logged when the process is still alive). Checked end to
    end with the real `main.py`, a real `EventStream`, a real SIGTERM and SIGINT, a broken store and a locked store
    (`tests/test_main_shutdown_e2e.py`; item 17 gives the latency requirement).
15. **The `EventStream` default path is relative to the working directory** (`.data/events/stream.db`), so where the
    records land depends on how the server is started. A separate defect; not changed here.
16. **Transition records are per process.** A process that starts in `required` mode writes no record, so a disabled
    period that ends across a restart has no `api.auth_enabled`; every start in `disabled` mode does write an
    `api.auth_disabled`. Restoring the previous mode from the last persisted record, or recording the startup mode on
    every start, would close this; neither is implemented (the owner's decision), and a test pins the current
    behaviour. Reading the last persisted mode is only as good as its prerequisites: (1) a stable `EventStream`
    location (item 15), with a compatibility decision for existing databases, because a different working directory
    would show no previous mode; (2) a single server instance, or a concurrency-safe transition, because reading the
    last mode and appending a transition is not atomic; (3) tests for restart from disabled to required and from
    required to disabled; (4) defined behaviour when the previous mode cannot be read.
    **Decision (December 17, 2026): deferred, option A (preserve the current behaviour). The gap remains open.** This is
    a known limitation, not a claim that the audit history is complete. **Do not treat the last `api.auth_enabled` or
    `api.auth_disabled` record as evidence of the current authentication mode:** after a restart it can be wrong (a
    disabled period that ends across a restart has no `api.auth_enabled`). Enforcement is not affected; only
    reconstructing the mode over time from the log is. Restoring a persisted mode would also need a precedence rule
    (the current configuration must win over history), and recording the startup mode would not fix item 15. Reopen only
    for a demonstrated security defect, an established requirement for complete per-start evidence, or an explicit owner
    decision.
17. **Shutdown-latency requirement.** A stop completes within 5 s normally and within 10 s even when the store is
    locked or hung. Measured: 0.4 to 0.5 s; with a locked store 5.4 s. That is SQLite's own busy timeout (5 s), not the
    drain's 5 s bound: the drain gives up after the 2 s per-append timeout, but the blocked worker thread is held until
    SQLite gives up, and `asyncio.run` waits for it. `tests/test_main_shutdown_e2e.py` enforces both bounds.
18. **`get_settings()` returns the effective runtime mode; `resolve_mode()` returns the configured one.** A requested
    opt-out is enforced as `required` until its audit record is durable, so the two can differ. Consumers at this
    revision: the API middleware's settings provider and the startup block, both in `interface/api.py`; nothing else
    reads the mode. A diagnostic that needs the operator's configured preference must call `resolve_mode()`, never
    infer it from the effective mode. Pinned by `test_a_failing_store_keeps_authentication_required` (requested,
    store failing: required, and a valid token still works), `test_a_failing_store_never_weakens_a_re_enable`,
    `test_disable_then_enable_before_the_record_is_stored` (switching back while pending) and the bus-payload test
    (`effective`).
19. **The end-to-end shutdown test is POSIX only.** Windows has no SIGTERM/SIGINT semantics to deliver this way, and
    the Windows CI job covers the token ACL only; shutdown behaviour on Windows is not verified.

## 7. Open findings that this change does not close
* **Authenticated-but-unauthorized control-plane operations.** Authentication establishes who is calling, not
  whether the call is permitted. `/update/install`, `/update/restart`, `PUT /config` (including the mutable
  `global.ollama_host` and `global.web_ui_port`), `/import`, `/export`, `/distill`, `/rollback`, `/modules/new`,
  `/evolve/plan` and `/train/*` have no `GovernanceKernel` evaluation. **Open.**
* **Durable authentication events.** Implemented (A15): transitions and bounded denial aggregates reach the persistent
  `EventStream`. Its limits are §6 items 12 to 19.
