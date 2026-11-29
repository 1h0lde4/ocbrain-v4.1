# Owner statement RD4 (2026-11-26), and what arrived with it

**Status: record only.** The review disposition stays OPEN / NO PASS. New files only.

## The statement

Written by the owner in the review chat on 2026-11-26 (verbatim):

> RD4 — Export custody: I accept that no individual custodian is designated. The snapshots branch is the designated custody location for the three exports. This does not imply independent review or additional provenance verification.

It is treated as the owner's statement under the review handoff's convention; the author's identity and authority were not independently verified.

**Effect.** It closes RD4 on the custody question: the snapshots branch (`docs/verification-3cb-evidence-snapshots-nov2026`, commit `3146c647a4ba6af186f6c3931fe2cdb840054865`) is the
custody location and no individual custodian is designated. It does not establish how the exports were produced (MI-09), review or merge the branch (AZ4, AZ5), or change the
disposition. It follows the owner's earlier tap answer of 2026-11-23, which designated the location and left the custodian question open
(see `../ME_OWNER_STATEMENTS_2026-11-23_24/OWNER_STATEMENTS.md`).

## What else arrived in the same message

An analysis of the Q4-b brief against the owner's RD1 and RD2 answers (author not stated), headed "OPEN: revision required". It is not stored here. Each claim in it was
checked against the brief rev 19 export and `KNOWN_ISSUES.md` on `main` (checked at `cc446f8`):

| Claim | Result |
|-------|--------|
| Section 17 says the D1 contract choice still needs an owner decision | VERIFIED outdated: superseded by RD1 and the `KNOWN_ISSUES.md` record (FZ-D1 option (a), ACCEPTED; FZ-01 stays OPEN) |
| Section 13 says D1 identity is partially confirmed | PARTLY: the identity text was already superseded inside the brief (sections 17 and 22); what RD1 newly supersedes is the open contract choice in sections 13, 15, 16, 17 and 22 |
| The brief's "D2" is the Verification D2, not FZ-D2 | VERIFIED: the brief uses D2 only as the Verification D2 (v1 section 20) and never mentions FZ-D2 |
| FZ-D1 / FZ-D2 content, and that they do not settle `EMPTY_RESPONSE` or `COMPLETED_WITH_PARTIAL_OUTPUT` | VERIFIED against `KNOWN_ISSUES.md` |
| The ledger (Q4 brief section 10.3) accepts no candidates and does not contain the FZ decisions | VERIFIED; consistent with RD3 |
| Recommendation: new revision, preserve revision 19, record the supersessions, no silent rewriting | CARRIED OUT as proposed suggestions (below), not as direct edits |

## The Q4-b brief: proposal laid as suggestions (nothing in its text has changed)

The brief is a source Doc, so the revision was laid as two suggestion cards for someone with edit access to accept or reject: a banner (`sg_4lwowi9hh0`, platform revision 20) and a new
section 23 "Revision 4 supersession record" (`sg_eyk5zk5x3t`, revisions 21 and 23). The text as laid is in `PROPOSED_Q4B_BRIEF_SUPERSESSION_TEXT.md`, transcribed from the edit
payloads. The instruction to proceed was the owner's "Go ahead and continue" after the analysis above; the suggestion mode was chosen so that no source text is
changed until the owner accepts the cards. A new snapshot of the brief is to be recorded only after acceptance.

`SHA256SUMS.txt` covers the other two files in this directory.
