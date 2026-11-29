# Text laid as suggestions in the Q4-b brief (2026-11-26), transcribed from the edit payloads

Not an export of the Doc. The cards may be accepted, rejected or edited in the Doc; this file records what was proposed.

## Card sg_4lwowi9hh0 (banner, inserted at the start of the brief)

**Revision 4 note (proposed 2026-11-26).** The D1 and D2 statements in sections 13, 15, 16, 17 and 22 below are superseded by the record added at the end of this document. All text below is left unchanged as the revision 3 record (platform revision 19).

## Card sg_eyk5zk5x3t (new section at the end of the brief)

## 23. Revision 4 supersession record (proposed 2026-11-26)

This section records what the owner's later statements and the repository now say about D1 and D2. It supersedes nothing silently: the text of sections 1 to 22 is left exactly as it stood at revision 3 (platform revision 19), which is preserved in the document history and as an export on the evidence snapshots branch (commit `3146c647a4ba6af186f6c3931fe2cdb840054865`).

**Sources.** The owner's single-choice answers recorded in the Q4B review repository: RD1 (2026-11-23), the governing D1 record is FZ-D1 option (a), accepted Oct 16, 2026 and on `main`; RD2 (2026-11-23), the D2 the mission means is FZ-D2 option (i). `KNOWN_ISSUES.md` on `main` (PR #83, merge `f9e49dd`, 2026-11-20).

### 23.1 Decisions that must stay distinct

| Decision | Meaning | Status |
|----------|---------|--------|
| FZ-D1 option (a) | Keep the public `handle() -> str`; add a structured internal failure result that the API consumes; do not change the public return type and do not use a typed exception as the primary result channel | ACCEPTED (dated Oct 16, 2026; on `main` since 2026-11-20). FZ-01 stays OPEN: the structured result channel is not implemented or verified |
| FZ-D2 option (i) | Stalled and hard-deadline generations are failures; partial text goes in metadata, not in the successful output | ACCEPTED for those two outcome classes only. `EMPTY_RESPONSE` and `COMPLETED_WITH_PARTIAL_OUTPUT` remain unaccepted |
| Verification D2 | FAILED is a process/outcome result status, never a VerificationVerdict (v1 section 20) | Existing verification constraint used throughout this brief; not changed by the FZ decisions |

The brief's own uses of "D2" mean the Verification D2. The brief does not mention FZ-D2. The two must not be conflated.

### 23.2 Statements superseded

| Where | Statement in revision 3 | Now |
|-------|-------------------------|-----|
| Section 13 | D1 most plausibly means the freeze-remediation D1; identity stays partially confirmed until the owner says so | Identity confirmed by the owner's direction of 2026-10-29 (sections 17 and 22) and again by RD1. Kept as history |
| Section 13 | The D1 contract choice is open among keeping `handle() -> str` with an internal result, changing the return type, or raising a typed exception | Option (a) accepted (FZ-D1; RD1) |
| Sections 15 and 16 | Which D1 is meant is unconfirmed | Superseded by sections 17 and 22, and by RD1 |
| Section 17 | D1 contract choice still requires an explicit owner decision; OPEN | Superseded by RD1 and the `KNOWN_ISSUES.md` record. The Oct 16 acceptance against the Oct 29 direction is resolved by RD1 |
| Section 22 | The contract choice stays open or is not taken | Superseded. None of the Q4-b1 to Q4-b5 candidates is affected |

### 23.3 What does not change

The Verification decisions D1 to D10 are unchanged. The candidate ledger, section 10.3 of the separate Q4 brief, stays the authoritative candidate ledger with no accepted entries; FZ-D1 and FZ-D2 are recorded in `KNOWN_ISSUES.md` and are not entered in the ledger unless the owner authorizes a ledger update.
