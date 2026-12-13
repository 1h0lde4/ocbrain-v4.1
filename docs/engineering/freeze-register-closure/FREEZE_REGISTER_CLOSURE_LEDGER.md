# Freeze register — closure ledger (steps 2 and 3)

Purpose: one place that says what is genuinely open, what is already resolved or withdrawn, and what the final integrated candidate must and must not contain. Documentation only; authorizes nothing. No repository change was made to produce it.

**Authoritative base (selected by the owner):** `docs/freeze-blocker-debt-review-nov2026` @ `a25f200d7c9fadd843d6b036b902c15b3a2f24e9`. History of the moving base before the selection: `c5e2d02` (E-23, E-24, EV-31), `2bfa04e` (E-25, EV-32/33), `b895277` (EV-34 to EV-36), `0c3a619` (E-26 to E-29, ACC-03 source, DEF-11 qualifier), `a25f200` (DEF-06 reproduced, EV-39/EV-40, DOC-08; EVG-04, EVG-07, EVG-09, DEF-14, DEC-07 changed). **Candidates (history):** v4 `7877854` (on `08ba203`) and v5 `6e69a1a`, superseded by the formal candidate below; both stay on the remote as provenance. `main` has since moved to `9e50e37fbdacaaab63988b87a07a1e74ab319ad4` (18 commits; none touch the files the added text cites). Provenance branch `f4cf1e4` is kept.

## Step 2 — overlap of `c5e2d02` with v4/v5
| Item | `c5e2d02` | v4/v5 | Disposition in the final candidate |
|---|---|---|---|
| E-23 | Outcome-pin citation (ACC-06, DEF-03) | My E-23 = DEF-13 "two of four" | **Drop mine.** No semantic overlap; ID collision only |
| E-24 | DEF-13 "two of four" corrected; DRIFT-10 is a prohibition check; 7 calls in 5 files (EV-31) | Same subject as my E-23 | **Drop mine.** E-24 already covers it |
| DEF-13 B1 finding and criteria | Prohibition framing; `learning.py` covered with a documented exception mirroring DRIFT-07's list; "which layers need drift coverage is an owner question" | One-call exception matched on the exact AST expression; named negative tests; DRIFT-10 description correction; scope kept narrow | **Merge:** keep theirs; add only the concrete acceptance additions (one-call AST-matched exception, negative tests, description correction). Say the `compiler.py` call stays outside DRIFT-10's scan *unless the owner decides to cover it* (theirs leaves that to the owner) |
| Open question 12 (DEF-13 scope) | Their criteria already state scope is an owner question | Mine | **Drop mine.** No new question |
| DEF-13 Part D row | Corrected ("does not check or exempt legitimate direct calls …; Low") | Reworded | **Take theirs** |
| DEF-13 evidence row (C1c) | Not changed | Attribution split (`learning.py` REGISTER-ONLY; `compiler.py` boundary) | **Keep mine**, retagged (see F-04) |
| C4 call-site row | EV-31 evidence file holds the inventory | Duplicate diagnostic row | **Drop mine.** Reference EV-31. No new EV id |
| ACC-06 / DEF-03 citation fixes, manifest line | Present | None | No overlap; carry theirs unchanged |
| Everything else in v4/v5 | Untouched by `c5e2d02` | DEF-08 snapshot; §1.6/EVG-08 re-run provenance; §1.9 precedence and authority provenance; §1.3 closure rules and EVG closure references; C2 row references; C3 staleness | **Carry unchanged** (independent review pending) |

## Step 3 — consolidated findings (deduplicated), grouped by nature
**Group 1 — required integration corrections (author-side, in the final candidate):**
| ID | Finding | Status | Required correction | Verified by |
|---|---|---|---|---|
| F-01 | Identifier collision: my E-23 vs `c5e2d02`'s E-23 | OPEN | Drop my erratum; no new E id | Every E id once, as in the pinned base; no E id added by me |
| F-02 | Duplicate DEF-13 erratum and question 12 | OPEN | Drop both (E-24 and the base's criteria cover them) | Questions stay 1–11 |
| F-03 | Rows that conflict with the moving base: DEF-13 B1 and Part D (`c5e2d02`); EVG-09 (the base's Gap list at `0c3a619` is DEF-06, DEF-14, DEF-10 authorization, DEF-04 and DEF-11; **DEF-03 is not in it** — `2bfa04e` removed DEF-12 and DEF-13 and `b895277` removed DEF-03 once the pin tests were observed (EV-36) — so v5's EVG-09 related-row list, which still carried DEF-03, DEF-12 and DEF-13, must match the base's list) | OPEN | Merge DEF-13 as in the Step 2 table; reconcile EVG-09's closure references to the base's current Gap list; take the base's text for every row it changed unless a Group 1 correction requires otherwise | Only the intended cells differ from the base, plus carried items |
| F-04 | **Evidence discipline:** four places say "CONFIRMED by DRIFT-10's own AST rule" (the E-23 row, DEF-13 criteria, C1c, Part D), but no AST run is in the evidence manifest | OPEN | Retag every surviving claim by what actually supports it: (a) inventory facts (which files contain direct `evaluate_action()` calls; none in `intent.py`/`planner.py`) are supported by EV-31, a text-search inventory — not an AST run; (b) how DRIFT-10 behaves (it iterates `GOVERNANCE_BOUNDARY_FILES`, flags every direct `.evaluate_action(...)` call, and has no exception mechanism, so adding `learning.py` as is would flag its call) is **STATIC**, established by reading `scripts/check_drift.py` at `cc446f8`. **Do not cite EV-31 as evidence that an AST check was executed or passed.** EV-31's own manifest entry says "Text search plus author classification; not an AST analysis"; its command is `git grep -n 'evaluate_action(' origin/main -- '*.py' ':!tests/*'` at `cc446f87e72d5f8277da3c293a88ee79a7e872bd`. Negative claims such as "no direct calls in `intent.py` or `planner.py`" therefore depend on that search's scope and completeness (textual `evaluate_action(` in non-test `.py` files only; aliases, wrappers and dynamic dispatch are not covered) and must be stated with that qualification. Every STATIC claim names the exact reference: `scripts/check_drift.py` at `cc446f87e72d5f8277da3c293a88ee79a7e872bd` (`cc446f8`). Remove these claims entirely from sections being dropped or replaced (my E-23 row, my Part D text) | No "CONFIRMED … AST" text; each surviving claim tagged by its true basis |
| F-05 | `compiler.py` wording absolute where the base leaves coverage to the owner | OPEN | "stays outside DRIFT-10's scan unless the owner decides to cover it" | Read-through |
| F-10 | The v4 and v5 §0 notes are inaccurate or stale in the cumulative text: the v4 note says closure preconditions are "applied to EVG-01 only so far" while v5 applies them to every EVG row; it says the colliding identifiers were "reassigned as E-22 and open question 10" although those are Addendum A's items (mine are E-23 and question 12, both to be dropped anyway); it says the eight-call count "is corrected in C4" although C4's row is to be dropped; it cites "reconciliation drafts v1–v3", which are not in the repository | OPEN (found by the author-side review) | Replace both notes with **one** short, accurate note, or none: the register's own §0 is a revision log, and per-candidate commentary is what produced these contradictions | Read-through; no statement contradicts another |
| F-11 | Three paraphrases in v5's C2 rows go slightly beyond the register's own wording: EVG-04 (DEC-01 "governs its retention policy"; the DEC-01 row decides which EventStream event classes are audit-durable and whether archival or compaction is acceptable); EVG-05C ("gates any change to the dependency pins"; the row says the study "gates the pins"); EVG-05D (DEC-04 as "ratification of the §1.5 freeze risk-acceptance criteria"; DEC-04 ratifies the freeze-manifest verdict criteria and includes the accepted-risk record requirements of §1.5) | OPEN (found by the author-side review) | Use the register's own wording in those three cells | Each cell's claim quotes or closely follows its source row |

**Group 2 — existing content awaiting independent verification (not known defects):**
| ID | Content | Status | Verified by |
|---|---|---|---|
| F-06 | EVG closure references (v5): the 11 changed C2 rows must match Parts A and B | IMPLEMENTED; author-side audit done (every named relationship found in Parts A/B; wording issues are F-11); independent verification still required | Step 1 review |
| F-07 | §1.9 authority provenance and §1.3 closure rule (v5) | IMPLEMENTED, UNVERIFIED | Step 1 review |
| F-08 | v4 content: DEF-08 persistent-change bound, exact one-call exception, re-run provenance, §1.9 precedence, C3 staleness | IMPLEMENTED, UNVERIFIED | Step 1 review of the cumulative diff |

**Group 3 — evidence reproducibility limitation (not a content defect):**
| ID | Limitation | Handling |
|---|---|---|
| F-09 | Hashes, apply checks and counts are author-run in one environment | Reviewer re-runs from the briefs and records their own environment; do not report as a register defect |

**Resolved or withdrawn (no action):** call-site count (docstring example) fixed; C3 staleness restored; exception specificity; closure-precondition scope; attribution split; DEF-08 snapshot bound; reviewers' withdrawn items (DEF-14 `DEFERRED`, EVG-08 "not applicable"); superseded items (`EXECUTED` state, the closure-conditions sentence, EVG-08 `PASSED`); patch transport (final newline) is handled by pinned hashes. **Not defects:** unsigned commits, sandbox clock. **Separate workstream:** the DEBT-046 study stays study-only with owner decisions D1–D9 pending.

## Author-side review of v5 (done at the owner's request; NOT the independent step 1)
I reviewed `6e69a1a` as the brief prescribes. It reduces risk but does not satisfy step 1: I authored the candidate.
- **Reproduction (passes):** parent chain `6e69a1a → 7877854 → 08ba203`; register and patch SHA-256 match; `git diff 7877854..6e69a1a -- register` equals the patch artifact; v5 patch on its parent is byte-identical to the tip and reverse-applies; **08ba203 + v4 patch + v5 patch is byte-identical to the v5 tip register**.
- **Structure (passes):** Addendum A hunks (7) untouched and C1d identical to `08ba203`; E-1…E-23 and questions 1–12 once each; no table column mismatch; C3 PR heads unchanged since recorded (#91, #102, #114, #112).
- **Content audit (EVG-09 and C2):** DEF-03 (DEC-02, ACC-05, ACC-06), DEF-04 (DEC-08), DEF-06 (DEC-01), DEF-10 (DEC-05, DEC-01, DEC-12), DEF-11 (ACC-03), DEF-12 (DEC-12, ACC-07), DEF-13 (none), DEF-14 (DEC-07), DEF-02 (DEC-10) all match the typed dependencies in Part B; DEF-10's authentication criterion does cite EVG-02/03 and has a separate authorization criterion; C1b and C3 exist for EVG-06; DEF-14's subject is CTX-AUTH-001b; DEC-12 does cover the principal model; §1.4 defines H/P/V; the DRIFT-10 description string ("compilation boundary only") exists at `cc446f8`.
- **New findings:** F-10 and F-11 above. Known and unchanged: F-04 (four "CONFIRMED … AST" statements plus the C4 row), F-01 to F-03, F-05.
- **Not checked by me:** anything an independent reviewer would re-run in their own environment (F-09).

## Formal sequence — status
| Step | Status |
|---|---|
| 1. Independent review of v5 (`6e69a1a`, range `08ba203…6e69a1a`) | **Received.** Disposition: revisions required, two bounded findings, no new defect identifiers. Verification limitation: the reviewer checked lineage, changed files, register contents and blob identities but did not execute the apply, byte-identity or reverse-apply checks |
| 2 and 3. Overlap and consolidated findings | Done (this ledger) |
| Base selection | Done: `a25f200d7c9fadd843d6b036b902c15b3a2f24e9` |
| 4. One integrated candidate | **Built and pushed** as commit `bad668f166aee39152c57a1529c05a670f337a35` on `docs/freeze-register-final-candidate` (parent `a25f200`; one commit, three files; patch sha256 `b7f8ac5a…`, register sha256 `5ad7c399…`); no PR |
| 5. Verification | **Author-run, done**, including from the remote objects (apply on the base reproduces the tip register byte for byte; `git diff base..tip` equals the patch artifact; reverse apply; identifiers, tables, untouched rows, base requirement text preserved); independent re-run pending |
| 6. Final independent review, then stop | **Pending** — brief: `INDEPENDENT_REVIEW_BRIEF_final_bad668f.md` |

**Step 1 findings and where they landed:** (1) §0 said no acceptance criterion changed although DEF-08 and DEF-13 criteria are expanded (same defect as F-10): fixed in the candidate. The pushed v5 still carries the wrong sentence; v5 is not amended. (2) The new EVG closure rule was not applied consistently because several C2 entries named a relationship without its type (a refinement of F-06): the rule now requires the type where the register records one and an explicit "no typed relationship is recorded" where it does not, and every C2 entry follows it. The reviewer found the rest of v5 sound (closure rule, authority provenance, EVG-04, EVG-07, EVG-08, ACC-04 scope, DEF-13 clarification).

| Finding | In the formal candidate |
|---|---|
| F-01, F-02 | Corrected: no E id and no open question added; E, EV, ACC, DEC, DOC ids and questions identical to the base |
| F-03 | Corrected: DEF-13 merged into the base's own criteria; Part D row untouched; EVG-09's references follow the base's Gap field at `a25f200` (DEF-06, DEF-14, DEF-10 authorization, DEF-04, DEF-11; no DEF-03) |
| F-04 | Corrected: no "CONFIRMED" or "AST rule" claim in anything added; STATIC claims name `scripts/check_drift.py` at `cc446f87…`; EV-31 is stated as a text-search inventory |
| F-05, DEF-13 tense | Corrected: "must be machine-enforced", "required tests must demonstrate", "must be corrected", "unless the owner decides to cover it" |
| F-06 | Corrected (including relationship types per the step 1 finding); independent verification of the candidate pending |
| F-07, F-08 | Carried; the step 1 review found the content sound apart from the two findings; independent verification of the candidate pending |
| F-09 | Unchanged limitation |
| F-10, F-11 | Corrected: one accurate §0 note; paraphrases use the register's wording |
| ACC-03 | EVG-09 keeps the qualifier: `RD`, source UNVERIFIED, not an independently verified owner decision |
| Base-selection constraint | EV-39/EV-40 mentions unchanged; EVG-04's representative-workflow requirement, EVG-07's owner-statement requirement and EVG-09's Gap field preserved byte for byte |

## Decision and scope rules
**Base-pinning rule (satisfied: the owner selected `a25f200`).** The docs branch keeps advancing, so an integration candidate built on today's tip is stale tomorrow and will conflict again. Step 4 therefore builds on one **explicitly pinned base SHA** chosen by the owner at that time; commits to the docs branch after that SHA are outside this reconciliation and are handled afterwards as ordinary base changes, not by re-opening it. Rows v5 describes (EVG-09 related rows, ACC-03, DEF-11, DEF-12, DEF-13) are re-derived from the pinned base, not carried from v5's text.

Step 4 is **not authorized yet**: wait for the independent review of v5. v5 is cumulative (it contains v4's content), so assessing v5 against `08ba203…6e69a1a` also covers v4; a separate v4 review is not needed. The final candidate preserves the authoritative base and makes only the Group 1 corrections plus anything the step-1 review proves genuine. No new identifiers unless a genuinely new evidence item or unresolved owner question requires one. No resolved finding is reopened. The findings are not separate workstreams: they are folded into one integrated candidate.

## Steps 4–6 — closure path and stop condition
1. **Step 1 (not mine):** independent review of v5 (`6e69a1a`) against its pinned parent, covering F-06 to F-09. I authored v4/v5, so I cannot supply it.
2. **Step 4 (after step 1):** build **one** integrated candidate on the then-current authoritative base (re-verify its SHA first): v5 content minus the dropped items, plus the F-01 to F-05 corrections and any step-1 findings. One branch (the final candidate), no new E/EV/question ids, no other amendments.
3. **Step 5:** verify forward and reverse apply, byte identity, identifiers unique (all E ids and questions as in the pinned base; none added by me), table structure, base content untouched except the merged DEF-13 cells, status columns unchanged, and that every ledger row is resolved or dispositioned.
4. **Step 6 — stop when:** an independent review of the final candidate returns no genuine defect; every ledger row is resolved, withdrawn or an owner decision; hashes are recorded. After that no further author revisions; remaining actions (merge, ratification, closures, risk acceptance, freeze verdict) are owner decisions.
