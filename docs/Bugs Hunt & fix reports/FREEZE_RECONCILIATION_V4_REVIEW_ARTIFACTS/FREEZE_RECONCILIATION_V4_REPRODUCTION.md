# Reproduction record — freeze register reconciliation (v4, on top of Addendum A)

Status: documentation-only candidate published on branch `docs/freeze-register-reconciliation-v4` for independent review. The review target is that branch's tip commit (its SHA is given in the hand-off message, because a file cannot contain its own commit hash); later changes must go to a new commit or branch, not onto the reviewed SHA. It authorizes nothing: no merge, PR, implementation, ratification of criteria, defect closure, risk acceptance or freeze verdict.

**In this branch:** the reconciled register (in place, same path as on the base), this record, and the patch as a separate artifact (`FREEZE_REGISTER_RECONCILIATION_08ba203_v4.patch`, same folder as this record). `git diff 08ba203…<tip> -- "docs/Bugs Hunt & fix reports/FREEZE_REMEDIATION_REGISTER_NOV2026.md"` is expected to equal the patch file byte for byte.

**Base:** `docs/freeze-blocker-debt-review-nov2026` @ `08ba20331ac7006946863e8a5f05cb5bc3583bf4` (Revision 3 with Addendum A; 10 ahead, 5 behind `main` @ `cc446f87e72d5f8277da3c293a88ee79a7e872bd`), file `docs/Bugs Hunt & fix reports/FREEZE_REMEDIATION_REGISTER_NOV2026.md`. The previous base `e278abe` is superseded: v3 (built on it) is withdrawn and must not be applied.

| Artifact | SHA-256 | Git blob |
|---|---|---|
| Base register (at 08ba203) | `f91e79dd468e93d1a8ebc2ffa5af44abdf9f12ab349ff9c27bf5be3de6748a67` | `24e1ad74e3f9c0d9c6796a823d3f0ae98cdb7a53` |
| `FREEZE_REGISTER_RECONCILIATION_08ba203_v4.patch` | `bcbf774a43fd777eb0d5b21d2307d7bd4afc0607a83a7ac4608a302dc19ad183` | — |
| `FREEZE_REMEDIATION_REGISTER_NOV2026_reconciled_draft_v4.md` | `c46bc930877505cca877094fe678b1e0bc2c1e89dac5a93039d2ac0497dc2e2e` | `88c5800cee26b37521c4af0d86fcb4b241aa968c` |

Both files end with a newline; the last hunk header is `@@ -484,6 +502,7 @@`. A pasted copy without the final newline will not apply as pasted and will not hash to the values above.

**What changed relative to v3:**
- Rebased onto Addendum A; new identifiers are **E-23** and **open question 12** (E-22, ACC-08, DEC-10/11 text, C1d, EV-27 to EV-30 and open questions 10 and 11 are untouched).
- DEF-08: the guarantee is stated as detection of persistent path/content changes; a file modified and restored by teardown within the run is not detected (transient-write monitoring is not proposed).
- DEF-13: the DRIFT-10 description (today "governance sits at the compilation boundary only") is to be corrected to name every permitted governance location; the one-call, AST-expression-matched exception and the narrow DEBT-014 scope are kept; the seven-call inventory stays diagnostic.
- §1.3: for an `EVG` row the Required-to-close cell names its blocking decision and related `DEF`/`EVG` rows; applied to `EVG-01` (DEC-09 blocking; DEF-15 `V`), not yet to the other EVG rows (no typed link is recorded for them and none was invented).
- Not changed (criticisms withdrawn by the reviewer): DEF-14 `DEFERRED` handling and EVG-08's "not applicable" freeze classification.

**Executed check (author-run, one environment):** disposable `git worktree add --detach` at the full base SHA; clean; `git apply --check` OK; `git apply`; `cmp` against the exported draft: byte-identical; `git apply -R --check` OK; 1 file changed, 26 insertions, 7 deletions. The 7 changed/removed base lines are: the §1.6 `PROVISIONAL` sentence, DEF-08 (B1), DEF-13 (B1, C1c, Part D), EVG-01 and EVG-08 (C2) — none belongs to Addendum A. E-1 to E-23 and open questions 1 to 12 each appear once; no table row with a mismatched column count; one `1.9` section; no "two of four" text outside E-23.

**Timestamps:** the sandbox clock read 2026-11-29T16:26Z when the PR heads were refreshed (#91 `68cc469a`, #102 `74e6f0d6`, #114 `d96e6445`, #112 `d1ebecf3`, all unchanged since the previous read); it may differ from the repository's own timestamps.

**Not established:** an independent re-run by a reviewer who did not author this reconciliation; the full repository-wide AST scan (author-reported); that `validation_gate()`'s call is architecturally correct (REGISTER-ONLY); aliases, wrappers and dynamic dispatch.
