#!/usr/bin/env python3
"""Compare this refresh's recorded runs with the AZ2 package recorded at main 5642362 (read-only; reads files only).

usage: compare_with_az2_5642362.py <this package> <AZ2 5642362 package> <this main label> 
Each of the 15 runs of this package is compared with the same run in the 5642362 package: exit code and stdout, after
neutralising per-run random values (UUIDs, 12-character trace ids, 8-character operation ids, the two memory figures,
and the scheduling-dependent ORDER of K1's interaction ids, which are compared as a sorted list).
The two memory figures of probe I are compared separately with a 15% tolerance.
Exit 0 only if every check passes AND the number of checks equals EXPECTED.
A difference is a recorded fact about behaviour between the two commits; it is not a disposition of any finding.
"""
import json, re, sys
from pathlib import Path

NEW, OLD, NEWLABEL = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
EXPECTED = 16
RUNS = [("base_2491ae4/original/rev_probe_i", "base_2491ae4/original/rev_probe_i"),
        ("base_2491ae4/original/rev_probe_j2", "base_2491ae4/original/rev_probe_j2"),
        ("base_2491ae4/original/rev_probe_k", "base_2491ae4/original/rev_probe_k"),
        ("base_2491ae4/original/rev_probe_j3", "base_2491ae4/original/rev_probe_j3"),
        ("base_2491ae4/original/rev_probe_j4", "base_2491ae4/original/rev_probe_j4"),
        ("base_2491ae4/control/probe_auth_control", "base_2491ae4/control/probe_auth_control")]
RUNS += [(f"{NEWLABEL}/control/probe_auth_control", "main_5642362/control/probe_auth_control")]
RUNS += [(f"{NEWLABEL}/original/{p}", f"main_5642362/original/{p}") for p in ("rev_probe_i", "rev_probe_j2", "rev_probe_k", "rev_probe_j3", "rev_probe_j4")]
RUNS += [(f"{NEWLABEL}/adapted/{p}", f"main_5642362/adapted/{p}") for p in ("rev_probe_i", "rev_probe_j2", "rev_probe_k")]

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TRACE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{3}")
OPID = re.compile(r"(operation_id=)[0-9a-f]{8}")
MEM = re.compile(r'("(?:net_traced_bytes_per_request|bytes_per_request_second_batch)": )\d+')
K1 = "K1_interaction_ids_for_[same,same,different]_queries_run_concurrently"


def norm(t, label):
    if label.endswith("rev_probe_k"):  # K1: the ORDER of the three ids is scheduling-dependent; compare it sorted
        d = json.loads(t); d[K1]["values"].sort(); t = json.dumps(d, indent=1)
    t = UUID.sub("<uuid>", t); t = TRACE.sub("<trace12>", t); t = OPID.sub(r"\1<op8>", t)
    return MEM.sub(r"\1<N>", t).replace("\r\n", "\n").strip()


def rd(base, rel, ext):
    return (base / "recorded" / f"{rel}.{ext}").read_text(encoding="utf-8", errors="replace")


results = []


def check(cid, name, ok, obs=""):
    results.append(bool(ok)); print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} | {name} | {obs}")


for i, (n, o) in enumerate(RUNS, 1):
    same_rc = rd(NEW, n, "rc").strip() == rd(OLD, o, "rc").strip()
    a, b = norm(rd(NEW, n, "stdout"), n), norm(rd(OLD, o, "stdout"), o)
    check(f"D{i:02d}", f"{n.split('/',1)[0]} {n.split('/',1)[1]}: same exit code and normalised stdout as at 5642362",
          same_rc and a == b, f"rc {rd(NEW, n, 'rc').strip()} vs {rd(OLD, o, 'rc').strip()}")
mem = lambda t: [int(x) for x in re.findall(r'"(?:net_traced_bytes_per_request|bytes_per_request_second_batch)": (\d+)', t)]
mn, mo = mem(rd(NEW, f"{NEWLABEL}/adapted/rev_probe_i", "stdout")), mem(rd(OLD, "main_5642362/adapted/rev_probe_i", "stdout"))
check("D16", "probe I memory per unknown-id request within 15% of the 5642362 run", len(mn) == len(mo) == 2 and all(abs(x - y) <= 0.15 * y for x, y in zip(mn, mo)), f"{mn} vs {mo}")
passed = sum(results)
print(f"\n{passed} of {len(results)} checks passed (expected {EXPECTED} checks)")
sys.exit(0 if passed == len(results) == EXPECTED else 1)
