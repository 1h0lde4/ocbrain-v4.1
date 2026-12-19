# Manifest: Verification / CER integration review snapshot

## Source

- Source document: Claude Doc “OCBrain Verification and CER Integration Review: Diagnostic and Decision Inputs (Batches 1–3)”.
- Link: https://claude.ai/artifact/SxzEYBBhGkH56e5v37aqVz
- Doc (project) id: `d245a52b-1ae2-41a9-9c3e-dbbdba039259`; tab file id: `842ebdd3-5669`.
- Created and filled on 2026-12-17 in the source session.

## How the snapshot file was produced

- `integration-review-batches-1-3.md` (66,953 bytes) was re-composed from the Markdown submitted to the Doc (the creation call plus three appended inserts). A file export of the Doc was not available in the source environment.
- At snapshot time the Docs service reported its own Markdown export of the tab as 66,887 bytes. The 66-byte difference is attributed to the byline (a date chip and an author mention rendered as text here) and Markdown normalization; this attribution is UNVERIFIED.
- Edits made to the live Doc after the snapshot are not reflected here. A later session should compare the live Doc revision with this file before relying on either.

## Verbatim file

- `ORIGINAL_AMENDMENT_VERBATIM.md` (19,251 bytes) preserves the Mandatory Amendment as supplied, with one leading HTML comment added as a provenance note.

## Baselines

- Analysis pin: main `18db156fda4e6f76b8ff1cc63d4b175bf782d90e` (2026-12-14). The branch carrying this snapshot is based on that commit so that cited paths and lines resolve exactly as the review saw them.
- Main when the snapshot was prepared: `7a54763075268a326e28eb4dc3002de564576e1d` (2026-12-17), 14 commits after the pin. The commits touch DEBT-025 authentication (`interface/auth.py`, tests, docs) and `KNOWN_ISSUES.md` (DEBT-025 and synchronization lines). A path check found no change to the runtime, orchestrator, API, event store, governance or ADR files the review cites. The review’s `KNOWN_ISSUES.md` line references are valid at the pin.
- Verification branch: `feature/verification-critic-evidence-phase-c` at `3ba858a2f4e14a5f898146c9eceb1badcd4a9a28`; its code equals the code at `fe338edc84a2f0b10358af2d310f62e0ae4c1f70`.

## Integrity

- `SHA256SUMS` lists every other file in this directory. Verify with `sha256sum -c SHA256SUMS` from this directory.
- A matching hash proves only that these bytes are the bytes that were committed. It does not prove the live Doc still reads the same.
