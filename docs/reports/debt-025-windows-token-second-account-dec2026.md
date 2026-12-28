# DEBT-025 — Windows API token file: second-account verification (December 2026)

Follow-up to the November 2, 2026 risk disposition: verify with a second Windows account before
claiming cross-account isolation. **DEBT-025 stays open.**

## Method

`scripts/check_token_acl_windows.py`, run by the `token-acl-windows` CI job, creates a throwaway
standard local user, impersonates it and deletes it afterwards. The token is placed in a directory
whose files `BUILTIN\Users` may read unless the product prevents it. The second account tries to
open the file in a tight loop while the product creates, loads and rotates it (25 rounds each),
while it loads an owner-only read ACL, and while it loads a private file that still inherits its
entries. Controls: the account is not an administrator, it can read an unprotected file and a
deliberately loosened token there, the loop detects a readable file, and only an access refusal
counts as "denied". The real authentication middleware is also driven with the old and new token.

## Findings

1. **Exposure window.** Every end state was private, but while the token was created, loaded or
   rotated, a standard second account opened and read it. Windows ignores the `0600` mode, the token
   was written before the ACL was restricted, and `icacls /reset` re-applied the directory's
   inherited entries on every load.
2. **The first fix (PR #133, `f212639`) covered only the canonical ACL.** It left a file alone only
   if it had one exact ACL (user with full control, protected). Any other ACL went through `/reset`
   again, including an owner-only *read* ACL and a private file that still inherited its entries,
   so the same window reopened (review of #133; confirmed on the runner).
3. **An exposed token was repaired and kept.** A file that other accounts could read was restricted
   again and the same token stayed valid, although those accounts may have copied it.

| Second account, while the product… | before: opened / token read | after (`408c9c5`): opened / read / refused |
|---|---|---|
| creates the file | 7491 / 7487 (`d85f862`) | 0 / 0 / 36284 |
| loads an existing file | 2091 / 2091 (`d85f862`) | 0 / 0 / 37007 |
| rotates it | 5172 / 5172 (`d85f862`) | 0 / 0 / 39883 |
| loads an owner-only read ACL | 3916 / 3916 (`1551f8a`, code of `f212639`) | 0 / 0 / 46741 |
| loads a private file that still inherits | 3922 / 3922 (`1551f8a`, code of `f212639`) | 0 / 0 / 59134 |

On `1551f8a` a loosened token was also repaired, accepted, and the API answered 200 to it.

## Behaviour now

- New token and rotation temp files are created by `CreateFileW` with an owner-only, non-inheriting
  DACL, so no other account can open them at any instant.
- **Confidentiality is the test, not one canonical ACL.** A file is accepted if no principal other
  than the user, SYSTEM, Administrators and OWNER RIGHTS has an allow entry. Full control is not required.
- The only change ever made to an accepted file is `icacls /inheritance:d` when it still inherits:
  it keeps the current entries and grants nothing. `/reset` and `/grant:r` are no longer used.
- **A token file other principals can reach is refused, not repaired:** startup fails and requests
  get 503, the message names the principals, and the file is left exactly as found. **The exposure is
  recorded (Policy B, below): the token stays refused after the ACL is tightened by hand and after a
  restart, until it is replaced.** `ocbrain token --rotate` is the supported recovery. After rotation the
  old token gets 401, the new one 200 (checked through the real middleware on the runner).
- An entry the SDDL parser cannot read now fails closed. A conditional entry used to hide every
  entry after it.
- POSIX is covered by a separate change: see "POSIX" below.

## Supersedes

Row A12 of `api-exposure-and-auth-boundary-oct2026.md` (the `/reset`, `/inheritance:r`, `/grant:r`
recipe on create, load and rotate, and "a loosened ACL is restored") and the wording around it.
That report is also edited by #112 and #118, so it is reconciled after they merge, not here.
Its observation that a new file carries explicit SYSTEM, Administrators and OWNER RIGHTS entries
still holds, and is why those three are allowed.

## For existing installs

If the token file was ever in a directory other accounts can read, run `ocbrain token --rotate`
after upgrading. A token file other accounts can reach is now refused at start with a message
naming them; the same command fixes it.

## What this establishes, and what it does not

Established (each with runner evidence): private creation from the first instant; no second-account
access while the file is created, loaded or rotated, including an owner-only read ACL and a private
file that still inherits; confidential ACLs left as they are; a token file with another principal's
allow entry is refused; rotation replaces an exposed token; the real middleware rejects the old
token and accepts the new one.

**Not established, so DEBT-025 stays open:** untrusted file ownership; attacker-controlled parent
directories (file replacement, reparse points).

## Residual limits and open questions

- **A running server re-checks that the token file is still private.** The cache signature
  (`_file_signature`: modification time, size, inode) does not change when only permissions do, so a
  cached file token is re-checked. POSIX: one `stat` on every request. Windows: **request-driven, not a
  timer**. The first request after the previous *completed* inspection is 30 seconds old
  (`RECHECK_WINDOWS_S`) triggers a new one; an idle server inspects nothing until a request arrives. The
  guarantee is that **no request is served on a verification older than 30 seconds**, and an exposure
  that begins just after a check can therefore go unnoticed for up to that long. The inspection runs in
  a worker thread, never on the event loop. Concurrent requests share one inspection and wait at most 2
  seconds (`RECHECK_WAIT_S`), then are refused; none can rely on the previous verification while it runs.
  **Any failure to inspect (a timeout, undecodable output, an unexpected exception) is a refusal**, set
  before the inspection starts and replaced only by its result; `KeyboardInterrupt`, `SystemExit` and
  cancellation still propagate. A refusal is remembered and the file is left untouched. A refusal because an
  inspection merely *failed* ends with a successful inspection; a refusal because the exposure was
  *observed* is recorded (Policy B) and ends only when the token is replaced. The first load and a rotation still inspect inline (once, not per
  request).
- **Ownership is not checked, and access masks are not inspected.** An account that can create files
  in the token directory before OCBrain does could create a token file it knows, with an ACL naming
  only OCBrain's user and `OWNER RIGHTS` (it is the owner, so that entry means itself). The check
  accepts such an ACL (confirmed against the parser; not run on a Windows runner). The content of a
  token file has been trusted once its ACL passes since before this change; the previous recipe also
  accepted a planted file whose ACL gave the user full control (reasoned from the code, not run).
- **Directory rights are not covered.** The probe gives the second account read access only, not the
  rights to add or delete files, so a replaced file or a reparse point is untested.
- Nothing further on POSIX: it follows the same policy (see "POSIX" below).
- Not tested: rotation while another process holds the old file open; domain accounts; non-NTFS
  volumes; a non-English Windows; the frozen-build default location with a second account.
  Administrators can always take ownership.
- The race checks sample timing over many rounds; they are not a proof over all schedules.

## POSIX (follow-up change)

*Accepted by the owner on December 16, 2026, together with the running-server re-check.*

The same exposure existed on POSIX in another form: a token file with a group or other permission bit
was `chmod`-ed to `0600` and the same token kept, which erases the only record that it was readable.
Now a token file with **any** group or other bit (`0644`, `0640`, `0604`, ...) is refused and left
exactly as found: the launcher stops at start, a bare ASGI server answers 503, and the message says so.
`ocbrain token --rotate` is the supported recovery and revokes the old token; owner-only files
(`0600`, `0400`) are accepted and not touched. Creation was already `0600` from the first instant.

**Effect on existing installs:** a token file that is not owner-only is refused after upgrading. That
includes one a user created by hand with `0644`, and a container or orchestrator secret mounted with a
group or other bit (mount it `0400`). The previous code tightened writable ones silently and failed on
read-only mounts. A running server notices a mode change on its next request, and the exposure is
recorded (Policy B): tightening the mode by hand does not restore the token.

## Policy B: exposure means compromise (implemented December 2026)

History: the owner chose Policy A first (a token is accepted whenever its file is currently private) and
Policy B as the direction, then asked for B. Under A a hand fix, or a restart after one, accepted the same
token again although it may have been copied while exposed. **Under B a token that was ever observed exposed
stays refused until it is replaced**, after a hand fix and after a restart. **Policy B is now the policy of record;
Policy A is superseded** (the owner's instruction to adopt B as the main policy, after a review of this change).

**Design (a record of the choices, for review).** The durable state is a small private sidecar file,
`<token file>.revoked`, in the token file's directory: JSON with a version and a list of
`{sha256, at, reason}`. It holds the **SHA-256 fingerprint of the exposed token, never the token**; it is created
owner-only from its first instant, flushed to disk and then replaced atomically, and bounded to the newest 100 entries.
Within a process every read and write of it is under one lock (on Windows `os.replace` fails while a reader has the
file open).
- *Why a fingerprint, not a flag or marker file:* a marker goes stale: delete the token file, restart, and a
  fresh token would be refused. A fingerprint binds the revocation to the token's value, so replacing the
  token by any means ends it, and putting the old value back is refused again.
- *Why not the EventStream:* its default path is relative to the working directory, and history overriding
  current configuration is a precedence problem (the reviews that closed finding 112-01 as deferred).
- *Why not inside the token file:* clients read the raw token from it.

**What counts as exposure.** Exposure *observed* when the token file is created or loaded, or by the running-server
re-check (POSIX mode, Windows ACL). A failed verification (a timeout, an unexpected exception) is a refusal but
is **not evidence of exposure** and records nothing. Nothing is repaired or rewritten in the token file.

**Failure handling.** An unreadable or corrupt record refuses until the token is rotated; rotation rewrites it
(an unreadable one is replaced by a valid one; if it is not a regular file, the message says to delete it). If the
record cannot be written, the token is still refused for the life of the process. The refusal message says the token was recorded as exposed, when and how, and that it
stays refused until `ocbrain token --rotate`; `ocbrain token` also warns on stderr (stdout stays the token alone).

**Limits.** Tokens exposed *before* this change were never recorded: rotate them if in doubt. Someone who can
delete files in the token's directory can erase the record (the open directory-control issue). The
read-modify-write is not safe across several server processes (a single instance is assumed). The fingerprint
of a random 256-bit token reveals nothing; a hand-chosen weak token could be guessed offline if the record
leaked, which is why the record is private and tokens must be at least 32 characters. Existing installs need no
migration: nothing is recorded until an exposure is observed.

## Evidence boundaries

Established: the unit and failure-injection tests; the real running-server run on POSIX; the Windows
probe on a real runner (real ACL operations, the real `ApiAuthMiddleware`, event-loop responsiveness with
a negative control, an injected timeout). **Not established:** a complete `main.py` run (it needs
`chromadb`, which was not installed where this was tested). The probe drives the middleware with a minimal
ASGI application, not the full OCBrain composition. The 1 ms per-request figure is POSIX over loopback and
says nothing about Windows. **Measured on the GitHub Windows runner (one run each):** one real inspection (`whoami`
and `icacls`) takes 13 to 24 ms. With the inspection in a worker thread the longest event-loop gap while 20 of them
ran (271 ms in total) was 14 ms; the same 20 run on the loop (the control) blocked it for 264 ms, the whole
duration. So a synchronous check would have cost tens of milliseconds every 30 seconds in the normal case; the
serious case is a hung `icacls` (two 20-second timeouts), which is why it is off the loop and bounded.
