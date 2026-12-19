# Verification / CER integration review: documentary snapshot (Batches 1–3)

This directory holds a documentary snapshot of a read-only review of how the unmerged Verification contracts and the proposed CER work relate to current main. It is evidence and decision input. It is not an architecture proposal, not a freeze verdict, not a ratification and not an authorization to implement.

| File | What it is |
| --- | --- |
| `integration-review-batches-1-3.md` | The consolidated review (18 sections), pinned to main `18db156` and Verification branch `3ba858a` |
| `ORIGINAL_AMENDMENT_VERBATIM.md` | The Mandatory Amendment (Additional Proof Obligations) exactly as supplied by the owner; the review's governing requirements |
| `MANIFEST.md` | Source, revision, size and baseline facts for this snapshot |
| `SHA256SUMS` | SHA-256 of every other file in this directory |

How to read it:

- Statements are tagged by evidence quality: SRC (source read), CMD (command run), DOC (document claim), BRIEF, RV (independent review probe, not re-run) and PRIOR.
- Nothing in the repository was executed to produce it. No tests were run.
- Open owner decisions are listed in section 16 of the review. None is decided here.
- The work that remains, and how to resume it, is in `handoff.md` at the repository root of this branch.

This branch is a documentation line. It must not be merged into `main` merely to preserve it.
