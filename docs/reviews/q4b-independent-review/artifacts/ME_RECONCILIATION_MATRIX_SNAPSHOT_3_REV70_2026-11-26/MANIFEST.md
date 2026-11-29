# Q4B reconciliation matrix: snapshot 3, platform revision 70 (2026-11-26)

**Status: record only.** Working draft, not an acceptance. The disposition stays OPEN / NO PASS. New files only.

## What this is

- Source: the same Claude Doc as snapshots 1 and 2 (link https://claude.ai/artifact/KQ6hriHBnmEkHg8VVY4xQC, artifact slug `94fe1e39-ed0a-4b0a-9a24-6b05340c8c65`). Snapshots 1 (revision 21) and 2
  (revision 53) stay unchanged in their own directories.
- Since snapshot 2 the Doc adds: RD4 closed on custody by the owner's statement of 2026-11-26; statements that said "not yet recorded in the repository" corrected now that the
  records are pushed; MI-10 and E20 updated for the recovered `files.zip` (I008); a row for the DEBT-042 and DEBT-043 changes on `main`; Appendix C, the Q4-b brief supersession map.
- The Doc remains the editable source and may advance past revision 70.

## How the files were produced (no retyping)

Same route as snapshots 1 and 2: the Docs service created export copies of the tab at revision 70 and reported SHA-256 and size; the Artifact tool's asset read copied them into the sandbox;
hash and size were recomputed on the copies and equal the service-reported values; the files were committed unchanged under the names below.

| Repository file | Service asset id | Bytes | SHA-256 (service-reported and recomputed) |
|-----------------|------------------|-------|---------------------------------------------|
| `q4b-reconciliation-matrix-v1.2.rev70.md` | `f746ccb64a292eadfd92a43f3a1ec458` | 51396 | `f267f74a7f567ab209b62fb099bac44392ba0a626c0155215435c56c1b142d93` |
| `q4b-reconciliation-matrix-v1.2.rev70.docx` | `26462a0dd59965e0b0d7012aef87f056` | 27401 | `943264dbaad17f13ea3137eab46d26aab547616378e88c3b6bfc5d906c4672a1` |

## Limits

- Provenance of the service-side export is what the Docs service reports, plus the hash and size match above.
- The owner's v1.0 draft, the external review of v1.1 and the analysis received on 2026-11-26 exist only in the chat and are not stored.
- Repository-state statements inside the matrix are point-in-time (`main` was `cc446f8` when last checked).
- A credential-pattern scan flags the literal word `x-access-token` in evidence row E16 (scan-method text); no token-shaped string is present.
- `SHA256SUMS.txt` covers the three other files in this directory.
