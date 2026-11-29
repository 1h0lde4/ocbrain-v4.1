#!/usr/bin/env python3
"""Recompute the batch 4 intake checks recorded in ../README.md. Run from the repo root:
   python3 docs/reviews/q4b-independent-review/artifacts/ME_RECOVERY_BATCH_4_FILES_ZIP_2026-11-26/verify/verify_files_zip.py
Reads received/I008 in memory and records already in the repo (Batch 1 S05, Batch 2 I002); no network.
Exits 1 if any check fails or the number of checks is not exactly 16."""
import hashlib, pathlib, sys, zipfile
PKG = pathlib.Path(__file__).resolve().parent.parent; ART = PKG.parent
h = lambda b: hashlib.sha256(b).hexdigest()
S05 = (ART / "ME_RECOVERY_BATCH_1/acquisition_records/search_logs/S05_archive_verification.txt").read_text()
I002 = zipfile.ZipFile(ART / "ME_RECOVERY_BATCH_2_INTAKE_2026-11-18/received/I002__ME06_PROBE_SCRIPTS_MEMBER_VERIFIED.zip")
raw = (PKG / "received/I008__files.zip").read_bytes(); z = zipfile.ZipFile(PKG / "received/I008__files.zip")
res = []
def check(label, ok, detail=""):
    res.append(bool(ok)); print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))
check("outer SHA-256 equals the original recorded by this review (Batch 1)", h(raw) == "73c4e52440d018d86194e9ccb0db7feb72224263caf5754a5045b30c750d2222", h(raw))
check("outer size is 8443 bytes", len(raw) == 8443, str(len(raw)))
check("every member's data matches its CRC32 (testzip)", z.testzip() is None)
want = {"probe_main.py", "probe_main2.py", "probe_main3.py", "probe_main4.py", "probe_main5.py", "README.md"}
check("member set is exactly the six original members", set(z.namelist()) == want, str(sorted(z.namelist())))
for n in sorted(want):
    b = z.read(n)
    check(f"{n}: byte-identical to the I002 repack member", b == I002.read(n), f"{len(b)} B")
    check(f"{n}: SHA-256 appears in the Batch 1 S05 record of the original", h(b) in S05, h(b)[:16])
print(f"\nchecks run: {len(res)}; passed: {sum(res)}; failed: {len(res) - sum(res)}")
assert len(res) == 16, f"expected exactly 16 checks, ran {len(res)}"
sys.exit(0 if all(res) else 1)
