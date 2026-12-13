# Final independent review brief — freeze register formal candidate

**Review target (pin by SHA, not by branch name):** `bad668f166aee39152c57a1529c05a670f337a35` on `docs/freeze-register-final-candidate`.
**Exact parent = the owner-selected base:** `a25f200d7c9fadd843d6b036b902c15b3a2f24e9` (tip of `docs/freeze-blocker-debt-review-nov2026`). **One commit, three files** (the register modified; the patch and a reproduction record added under `FREEZE_FORMAL_CANDIDATE_REVIEW_ARTIFACTS/`). No PR. `main` has advanced well beyond `cc446f87e72d5f8277da3c293a88ee79a7e872bd`, the register's pinned comparison point; the cited files (`scripts/check_drift.py`, `core/cognitive/learning.py`, `core/cognitive/compiler.py`) are unchanged on `main` as of the last check.
Documentation only; authorizes nothing (no merge, PR, implementation, ratification, closure, risk acceptance or freeze verdict). The author must not modify `bad668f`; any correction goes to a new commit. Keep `docs/freeze-register-reconciliation-v4` (`7877854`), `…-v5` (`6e69a1a`) and `docs/freeze-register-rev2-amendments-v2` (`f4cf1e4`) as provenance; they are superseded by this candidate.

## Reproduce independently (record your own environment and commands)
```bash
git clone https://github.com/1h0lde4/ocbrain-v4.1.git && cd ocbrain-v4.1
git fetch origin docs/freeze-register-final-candidate
T=bad668f166aee39152c57a1529c05a670f337a35; B=a25f200d7c9fadd843d6b036b902c15b3a2f24e9
R="docs/Bugs Hunt & fix reports/FREEZE_REMEDIATION_REGISTER_NOV2026.md"
A="docs/Bugs Hunt & fix reports/FREEZE_FORMAL_CANDIDATE_REVIEW_ARTIFACTS"; P="$A/FREEZE_FORMAL_CANDIDATE_on_a25f200.patch"
git rev-parse $T^                         # must equal $B
git diff --name-status $B $T              # expect: M register, A patch, A reproduction record
git show $T:"$R" | sha256sum              # expect 5ad7c399abb8f33fd8c86f399ac320f5294fe4b6984c769b0d3d6145e25d098f
git show $T:"$P" | sha256sum              # expect b7f8ac5ab094905d100864664036a3aebbbf96ea2e05c5a264d49871950adddb
git diff $B $T -- "$R" | cmp - <(git show $T:"$P") && echo "diff == patch artifact"   # bash
git worktree add --detach /tmp/rv $B && cd /tmp/rv
git show $T:"$P" > /tmp/p.patch && git apply --check /tmp/p.patch && git apply /tmp/p.patch
cmp "$R" <(git show $T:"$R") && echo byte-identical; git apply -R --check /tmp/p.patch && echo "reverse OK"
git diff -U0 $B $T -- "$R" | grep '^@@'   # 9 change blocks: §0 note, §1.3, §1.6, §1.9, DEF-08 cell, DEF-13 cell and evidence row, 11 EVG cells, C3 paragraph
```
Pasted copies must keep the final newline or the hashes and hunk counts will not match.

## Scope: the single commit `a25f200…bad668f`, register diff only (36 insertions, 16 deletions)
Everything else must be byte-identical to the base. Verify, in your own environment:
| Area | Check |
|---|---|
| Preservation | All E, EV, ACC, DEC, DOC identifiers and open questions identical to the base (none added); every DEC, ACC, E and DOC row byte-identical; every status column of the 16 DEF rows identical; only DEF-08 and DEF-13 differ among DEF rows, in the acceptance-criteria cell; the base's EVG-04 (representative real workflow), EVG-07 (owner statement, DEC-07) and EVG-09 Gap text and the EV-39/EV-40 mentions are unchanged |
| §1.3 | Closure preconditions apply to `DEF` and `EVG` rows (`DOC` keeps its own rule); EVG closure references separate closing an evidence gap from the dependencies of related defects; the relationship type is required in the register's `H`/`P`/`V`/`C`/`S` vocabulary where the register records one, with an explicit "no typed relationship is recorded" where it does not |
| C2 (11 rows) | Audit every named relationship, type and decision against Parts A and B. Expected: only EVG-01 → DEF-15 is typed (`V`); for EVG-02/03, -04, -07, -08 and -09 the related DEF row's dependency cell lists no typed link to the EVG row; EVG-05A–D and EVG-06 are untyped; EVG-07's owner statement is DEC-07's; EVG-09's related rows are exactly the base's Gap field (DEF-06, DEF-14, DEF-10 authorization, DEF-04, DEF-11; no DEF-03) |
| §1.6, §1.9 | Re-run provenance (revision, environment, commands, inputs); evidence-versus-owner precedence; authority provenance (an `RD` with unverified source is not a verified owner decision — ACC-03; an `OD` is not applied beyond its scope — ACC-04 covers alerts #1–#4 only) |
| DEF-08 | Snapshot of paths and contents with stated coverage; guarantee bounded to persistent changes (a file modified and restored by teardown is not detected) |
| DEF-13 | Normative wording (must be machine-enforced, required tests must demonstrate); exactly one authorized call matched on its AST expression, file, enclosing function and count 1; negative tests (further call elsewhere in `learning.py`, second call inside `validation_gate()`, replaced expression, `intent.py`/`planner.py` still rejected); `compiler.py` outside DRIFT-10's scan unless the owner decides otherwise; DRIFT-10 description correction. Evidence: STATIC claims name `scripts/check_drift.py` at `cc446f87e72d5f8277da3c293a88ee79a7e872bd`; EV-31 is a text-search inventory, not an AST analysis; the AST-matched tests are acceptance requirements, not executed evidence |
| C3 | Re-derive merge bases and ahead counts for #91, #102, #114, #112 against `main` @ `cc446f87…` (the register's pinned comparison point; the paragraph states that `main` has since advanced) |
| §0 note | Accurate: the DEF-08 and DEF-13 criteria are expanded but remain PROPOSED; no ratification status, disposition, derived status or implementation status changes |
| Structure | Consistent table column counts; no "CONFIRMED" or "AST rule" claim in the added text |

## What was corrected relative to the earlier candidates (for context only)
Dropped: my erratum E-23 and open question 12 (the base already has E-24 and its own DEF-13 criteria); the C4 diagnostic call-site row (EV-31 holds the inventory); the earlier §0 notes; every "CONFIRMED by AST rule" statement; paraphrases beyond the register's wording (EVG-04, EVG-05C, EVG-05D). Added after the v5 review: the §0 correction and the relationship-type requirement. Resolved items are not to be reopened without evidence.

## Known limitations — not register defects
1. Author-run checks only, in one environment; the earlier v5 review did not execute the apply, byte-identity or reverse-apply checks either. Re-run them and record your own environment.
2. `validation_gate()`'s architectural correctness is REGISTER-ONLY (the `KNOWN_ISSUES.md` DEBT-014 row).
3. "No typed relationship is recorded" means the register records none, not that none exists.
4. The pushed v5 branch's §0 note still says no acceptance criterion changed; it is superseded by this candidate and not amended.

## Stop condition
Report only genuine defects against the scoped diff, each with evidence. If none, the author-side work stops. If any, they go into one new commit for one more review, with no new identifiers unless a genuinely new evidence item or unresolved owner question requires one.
