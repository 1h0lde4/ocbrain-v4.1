# DEBT-025 — Windows API token file: second-account verification (December 2026)

Follow-up to the November 2, 2026 risk disposition: verify with a second Windows account before
claiming cross-account isolation. **DEBT-025 stays open.**

## Method

`scripts/check_token_acl_windows.py`, run by the `token-acl-windows` CI job, creates a throwaway
standard local user, impersonates it and deletes it afterwards. The token is placed in a directory
whose files `BUILTIN\Users` may read unless the product prevents it. The second account tries to
open the file after creation, repair and rotation, and in a tight loop while creation, loading and
rotation run (25 rounds each). Controls: the account is not an administrator, it can read an
unprotected file and a deliberately loosened token there, the loop detects a readable file, and
only an access refusal counts as "denied".

## Finding

Every end state was private. While the product was working, it was not.

| Operation (25 rounds) | Before, `d85f862`: opened / token read | After, `a0d3a1d`: opened / token read / refused |
|---|---|---|
| creation | 7491 / 7487 | 0 / 0 / 27115 |
| load of an existing token | 2091 / 2091 | 0 / 0 / 27034 |
| rotation | 5172 / 5172 | 0 / 0 / 31160 |

Causes: Windows ignores the `0600` mode, and the token was written before the ACL was restricted;
on every load, `icacls /reset` re-applied the directory's inherited entries until
`/inheritance:r` removed them.

**Who was exposed:** Windows installs whose token file is in a directory other local accounts can
read (reachable with `OCBRAIN_API_TOKEN_FILE`, or a source checkout in such a directory).
POSIX creation already used mode `0600` and is unchanged.

## Change

- New token files and rotation temp files are created by `CreateFileW` with a protected
  (non-inheriting), owner-only DACL.
- The accepted `/reset`, `/inheritance:r`, `/grant:r (F)` recipe is unchanged but runs only on a
  file that is not already private. Every load still verifies the ACL and fails closed.
- This replaces "restricted again on every load" with "verified on every load".

## For existing installs

If the token file was ever in a directory other accounts can read, run `ocbrain token --rotate`
after upgrading: the earlier code could not keep it from being read.

## Residual limits

- Repairing a file someone has loosened still runs `/reset`, which applies the directory's inherited
  entries for an instant. That file was already exposed; whether a repair should also rotate the
  token is an open policy question.
- Not tested: domain accounts, non-NTFS volumes, a non-English Windows, and the frozen-build
  default location with a second account. Administrators can always take ownership.
- The loop checks sample timing over many rounds; they are not a proof over all schedules.
