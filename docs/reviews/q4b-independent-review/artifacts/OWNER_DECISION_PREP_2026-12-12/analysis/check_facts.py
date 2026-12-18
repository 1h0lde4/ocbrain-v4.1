#!/usr/bin/env python3
"""Re-derive the repository facts the 2026-12-12 preparation drafts rely on (read-only).

usage: check_facts.py <repo> <package dir>
  <repo>         a clone with origin/main fetched (the review branch checkout is fine)
  <package dir>  this package (its parent is the artifacts directory)
Reads git objects, package files and one `git ls-remote`; executes no repository code.
Exit 0 only if every check passes AND the number of checks equals EXPECTED.
A check that fails because `main` moved (F01 to F03) is a signal that a draft needs updating, not an error in the script.
"""
import csv, glob, re, subprocess, sys, zipfile
from pathlib import Path

REPO, PKG = sys.argv[1], Path(sys.argv[2])
ART = PKG.parent
EXPECTED = 17
FZ01_BRANCH = "fix/fz-01-orchestrator-result-channel-dec2026"
# The branch was pushed at 88666a3 (2026-12-12); one documentation commit was added on top at the owner's request (2026-12-15).
FZ01_TIPS = {"88666a3219d84413a10b5ac80ae606dac7541a73", "c4ae5dc35def26b4b98e85fc63925049326166d2"}
results = []


def check(cid, name, ok, observed=""):
    results.append(bool(ok)); print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} | {name} | {observed}")


def git(*a):
    r = subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def show(path):
    rc, out = git("show", f"origin/main:{path}")
    return out.replace("\r\n", "\n") if rc == 0 else ""


ki = show("KNOWN_ISSUES.md")
check("F01", "main's KNOWN_ISSUES.md still says stages C-a to C-d are not started", "stages C-a to C-d are not started" in ki)
check("F02", "main's KNOWN_ISSUES.md does not mention #128", "#128" not in ki, f"mentions={ki.count('#128')}")
rc, subj = git("log", "origin/main", "--format=%h %s")
pr128 = [l for l in subj.splitlines() if "(#128)" in l]
check("F03", "exactly one commit on main carries '(#128)'", len(pr128) == 1, pr128[0][:90] if pr128 else "none")

rc, g1 = git("grep", "-n", "-I", "-E", r"chromadb\.(HttpClient|AsyncHttpClient|Client\()", "origin/main", "--", "*.py", ":!tests")
check("F04", "production code builds no Chroma HTTP/server client", g1.strip() == "", f"matches={len(g1.splitlines())}")
rc, g2 = git("grep", "-n", "-I", "chromadb.PersistentClient(", "origin/main", "--", "*.py", ":!tests")
check("F05", "production code uses the embedded chromadb.PersistentClient", len(g2.splitlines()) >= 1, g2.splitlines()[0][:90] if g2 else "none")
rc, g3 = git("grep", "-n", "-I", "trust_remote_code", "origin/main", "--", "*.py", "*.toml", ":!tests")
check("F06", "no trust_remote_code in production code or config", g3.strip() == "", f"matches={len(g3.splitlines())}")
rc, g4 = git("grep", "-n", "-I", "SentenceTransformer(", "origin/main", "--", "*.py", ":!tests")
sites = [l for l in g4.splitlines() if "import" not in l]
check("F07", "every SentenceTransformer(...) call names a model, never a filesystem path",
      len(sites) >= 2 and not any(re.search(r"os\.path|Path\(|/home|\./", l) for l in sites), f"{len(sites)} call sites")
req, pyp = show("requirements.txt"), show("pyproject.toml")
check("F08", "requirements.txt pins chromadb==0.5.3 and sentence-transformers>=3.0.0,<4.0",
      "chromadb==0.5.3" in req and "sentence-transformers>=3.0.0,<4.0" in req)
check("F09", "pyproject.toml carries the same two pins",
      "chromadb==0.5.3" in pyp and "sentence-transformers>=3.0.0,<4.0" in pyp)

mat = (ART / "ME_RECONCILIATION_MATRIX_SNAPSHOT_3_REV70_2026-11-26/q4b-reconciliation-matrix-v1.2.rev70.md").read_text(encoding="utf-8")
az3 = [l for l in mat.splitlines() if l.startswith("| AZ3 |")]
check("F10", "matrix: AZ3 is 'Not authorized.' and MI-01, MI-02, MI-03, MI-09 rows exist",
      len(az3) == 1 and az3[0].rstrip().endswith("Not authorized. |")
      and all(any(l.startswith(f"| {k} |") for l in mat.splitlines()) for k in ("MI-01", "MI-02", "MI-03", "MI-09")))
card = (ART / "ME_OWNER_STATEMENTS_2026-11-26/PROPOSED_Q4B_BRIEF_SUPERSESSION_TEXT.md").read_text(encoding="utf-8")
check("F11", "the proposed card text contains the phrase 'not implemented or verified' (checklist item C4)", "not implemented or verified" in card)
own = (ART / "ME_OWNER_STATEMENTS_2026-11-23_24/OWNER_STATEMENTS.md").read_text(encoding="utf-8")
check("F12", "owner statements: RD1 = FZ-D1 option (a), RD2 = FZ-D2 option (i)",
      "**FZ-D1 option (a), accepted Oct 16, now on main**" in own and "**FZ-D2 option (i): stalled and hard-deadline outcomes are failures**" in own)

rows = list(csv.DictReader(open(PKG / "data/dependabot_open_alerts_2026-12-12.tsv", encoding="utf-8"), delimiter="\t"))
ghsa = {r["ghsa"] for r in rows}
chroma = {r["ghsa"] for r in rows if r["package"] == "chromadb"}
chroma_unpatched = all(r["first_patched_version"] == "" for r in rows if r["package"] == "chromadb")
st = {r["first_patched_version"] for r in rows if r["package"] == "sentence-transformers"}
check("F13", "Dependabot data: 7 alerts, 4 advisories, 3 chromadb advisories with no patched version, sentence-transformers fixed in 5.6.0",
      len(rows) == 7 and len(ghsa) == 4 and len(chroma) == 3 and chroma_unpatched and st == {"5.6.0"}, f"{len(rows)} rows, {len(ghsa)} advisories")

rc, out = subprocess.run(["git", "ls-remote", "https://github.com/1h0lde4/ocbrain-v4.1.git", f"refs/heads/{FZ01_BRANCH}"],
                         capture_output=True, text=True).returncode, subprocess.run(
    ["git", "ls-remote", "https://github.com/1h0lde4/ocbrain-v4.1.git", f"refs/heads/{FZ01_BRANCH}"], capture_output=True, text=True).stdout
check("F14", "the FZ-01 branch on the remote is at one of the two recorded tips", out.split("\t")[0] in FZ01_TIPS, out.split("\t")[0][:12] if out else "absent")

PACKAGES = ["ME_RECOVERY_BATCH_1", "ME_RECOVERY_BATCH_1_ADDENDUM_AUTH_GITHUB", "ME_RECOVERY_BATCH_2_INTAKE_2026-11-18",
            "ME_RECOVERY_BATCH_3_LOGS_INTAKE_2026-11-20", "ME_RECOVERY_BATCH_4_FILES_ZIP_2026-11-26", "ME_AZ1_SIX_FILE_RUN_2026-11-24",
            "ME_RECONCILIATION_MATRIX_SNAPSHOT_3_REV70_2026-11-26", "ME_RECONCILIATION_MATRIX_SNAPSHOT_2_REV53_2026-11-24",
            "ME_RECONCILIATION_MATRIX_v1.2_2026-11-21", "ME_OWNER_STATEMENTS_2026-11-23_24", "ME_OWNER_STATEMENTS_2026-11-26",
            "ME_R01_R02_HTTP_LAYER_PRELIMINARY_2026-12-04", "ME_R02_R06_MAIN_5642362_PRELIMINARY_2026-12-08",
            "ME_AZ2_R07_HTTP_LAYER_MAIN_5642362_2026-12-09", "GITHUB_GOVERNANCE_SNAPSHOT_2026-11-13", "ME_INTAKE_TOOLKIT"]
missing = [p for p in PACKAGES if not (ART / p).is_dir()]
check("F15", "all 16 packages named in the reviewer index exist", not missing, f"missing={missing}")

MARKERS = ["P1_failure_counter_delta_per_invoke", "P2_error_branch", "P2_evaluator_tool_success_rate", "P3_retry", "P4_unknown_worker",
           "P5_asyncio_cancel", "P3b_distinct_task_ids_in_worker_events", "P3b_worker_event_count", "P5b_worker.cancelled_events",
           "P7_hard_deadline_1s_worker_3s_no_poll", "P8_event_store_outage_by_emitter", "Sleeper_asyncio_cancelled", "stats_delta"]
z = zipfile.ZipFile(glob.glob(str(ART / "ME_RECOVERY_BATCH_2_INTAKE_2026-11-18/received/I002*.zip"))[0])
src = "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if re.match(r"probe_main\d*\.py$", n))
absent = [m for m in MARKERS if m not in src]
check("F16", "all 13 AZ3 search markers appear in the original probe scripts", not absent, f"absent={absent}")

rc, names = git("diff", "--name-only", "origin/main", "HEAD")
outside = [n for n in names.splitlines() if not (n.startswith("docs/reviews/q4b-independent-review/") or n == "handoff.md")]
check("F17", "the review branch differs from main only under docs/reviews/q4b-independent-review/ and in handoff.md", not outside, f"outside={outside[:3]}")

passed = sum(results)
print(f"\n{passed} of {len(results)} checks passed (expected {EXPECTED} checks)")
sys.exit(0 if passed == len(results) == EXPECTED else 1)
