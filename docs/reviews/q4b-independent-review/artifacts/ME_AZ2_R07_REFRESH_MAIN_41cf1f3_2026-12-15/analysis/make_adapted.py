#!/usr/bin/env python3
"""Build the authentication-adapted copies of the original review probes (AZ2, R07).

The ONLY changes are those the DEBT-025 authentication boundary on main forces on an HTTP client:
a bearer token (from OCBRAIN_API_TOKEN) and a Host name the middleware accepts (127.0.0.1 instead of 't').
Every substitution has an expected match count; the script exits 1 if any count differs, so it cannot
silently adapt nothing. Probes J3 and J4 make no HTTP call and are not adapted.
usage: make_adapted.py <package dir>"""
import difflib, sys
from pathlib import Path

pkg = Path(sys.argv[1])
AUTH = '"Authorization": "Bearer " + os.environ["OCBRAIN_API_TOKEN"]'
PLAN = {
    "rev_probe_i.py": [
        ('base_url="http://t", headers={"X-OCBrain-Local": "1"}',
         'base_url="http://127.0.0.1", headers={"X-OCBrain-Local": "1", ' + AUTH + '}', 1)],
    "rev_probe_k.py": [
        ("import asyncio, sys, json, importlib.util, tempfile, pathlib\n",
         "import asyncio, sys, json, importlib.util, tempfile, pathlib, os\n", 1),
        ('H = {"X-OCBrain-Local": "1"}', 'H = {"X-OCBrain-Local": "1", ' + AUTH + '}', 1),
        ('base_url="http://t"', 'base_url="http://127.0.0.1"', 2)],
    "rev_probe_j2.py": [
        ("import asyncio, sys, json, importlib.util, tempfile, pathlib, collections\n",
         "import asyncio, sys, json, importlib.util, tempfile, pathlib, collections, os\n", 1),
        ('H = {"X-OCBrain-Local": "1"}', 'H = {"X-OCBrain-Local": "1", ' + AUTH + '}', 1)],
}
bad, diffs = 0, []
(pkg / "probes/adapted").mkdir(parents=True, exist_ok=True)
for name, subs in PLAN.items():
    src = (pkg / "probes/original" / name).read_text(encoding="utf-8")
    out = src
    for old, new, expect in subs:
        n = out.count(old)
        ok = n == expect
        print(f"{name}: {'OK  ' if ok else 'FAIL'} expected {expect} match(es) of {old[:60]!r}, found {n}")
        bad += 0 if ok else 1
        out = out.replace(old, new)
    (pkg / "probes/adapted" / name).write_text(out, encoding="utf-8")
    diffs += list(difflib.unified_diff(src.splitlines(True), out.splitlines(True),
                                       f"original/{name}", f"adapted/{name}", n=0))
(pkg / "probes/adapted/DIFFS.txt").write_text("".join(diffs), encoding="utf-8")
print(f"{len(PLAN)} probes adapted; {bad} substitution failures")
sys.exit(1 if bad or not diffs else 0)
