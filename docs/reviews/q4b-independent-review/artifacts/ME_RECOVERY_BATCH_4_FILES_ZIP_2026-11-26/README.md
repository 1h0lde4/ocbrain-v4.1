# ME recovery batch 4: the original `files.zip` (2026-11-26)

**Status: record only.** The review disposition stays OPEN / NO PASS. New files only. Docs-only for the repository.

## 1. Authority and context

- The owner uploaded `files.zip` in the review chat on 2026-11-26, with no accompanying text (intake I008). The assistant asked whether to record it in a
  small addendum, update MI-10 and E20 in the reconciliation matrix, write handoff 1.6 and push; the owner replied "Go ahead and continue".
- This reverses an earlier decision (D-08) to keep the owner's original `files.zip` out of this repository, which rested on the original author's statement
  that the probe scripts are outside the repository. The file is committed here as received, on the owner's go-ahead.

## 2. What was received and verified

| Item | Value |
|------|-------|
| File | `received/I008__files.zip`, byte-identical to the upload (`cmp`) |
| Size | 8443 bytes |
| SHA-256 | `73c4e52440d018d86194e9ccb0db7feb72224263caf5754a5045b30c750d2222` |
| Compared with | the SHA-256 and size recorded by this review for the original (Batch 1, from the owner's earlier file): equal |
| Integrity | zip test passes; every member's data matches its CRC32 |
| Member timestamps | all 2026-10-30 09:12:14 |

| Member | Bytes | SHA-256 | Full hash also in the Q4-b brief rev 19 |
|--------|-------|---------|------------------------------------------|
| `README.md` | 1309 | `fc5ba8aeb31db4a4983600a32233a64c3755ec5c7249b4c8c9e536e1916d5681` | no |
| `probe_main.py` | 8419 | `a761827d450591ddf2d0589b0a65428c5c1703a52f1b1ec4b19b66bfdd87e395` | yes |
| `probe_main2.py` | 3343 | `dc69e68f7818a77b09611fdf6c5a2cfd3c58805d6836fdd18efa6a016535110e` | yes |
| `probe_main3.py` | 2279 | `e1aee93306461167996380d5dd783e525fee780bd6897ee3511d134c6ad1154c` | yes |
| `probe_main4.py` | 4668 | `5ef869ee74f6749e0a65b937b799582a2750e01513e116eb9ee7c0e51a9f23ed` | yes |
| `probe_main5.py` | 1676 | `403f6c37853fe8db33a128d22a8f56faaf2ce96511c7016f862bb60ebe522a11` | no |

All six members are byte-identical to the members of the repack delivered earlier (I002) and their hashes are in the Batch 1 record (S05).
`verify/verify_files_zip.py` recomputes this (16 of 16 checks, exit 0, `verify/VERIFY_OUTPUT.txt`); corrupting one byte of a copy makes it exit 1.

## 3. What this resolves, and what it does not

- RESOLVES MI-10: the original outer archive is recovered and hashed on receipt. The earlier sender's claim about a different source archive is no longer needed for the
  scripts' provenance.
- It matches the hash this review recorded from the owner's earlier file. It is therefore not independent of the owner, and it is not evidence of what the original
  author produced beyond the scripts themselves.
- It covers the probe scripts only. The probe outputs (MI-01), the diff output (MI-02) and the revision-1 captures (MI-03) are still missing.
- The intake register in `intake/` is the cumulative register (I001 to I008); its paths are sandbox-absolute and kept as recorded.

## 4. Files

`README.md`; `received/I008__files.zip`; `intake/INTAKE_REGISTER.tsv`, `intake/ZIP_MEMBERS.tsv`; `verify/verify_files_zip.py`, `verify/VERIFY_OUTPUT.txt`;
`SHA256SUMS.txt` (all files above except itself; check with `cd <this directory> && sha256sum -c SHA256SUMS.txt`).
