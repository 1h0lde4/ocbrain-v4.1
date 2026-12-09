#!/usr/bin/env python3
"""Verify the AZ2 / R07 run records (read-only; reads files, executes nothing).

usage: verify_r07.py <package dir> <artifacts dir>
  <package dir>    this package (contains recorded/)
  <artifacts dir>  docs/reviews/q4b-independent-review/artifacts (holds the review bundles with the original recorded outputs)

Exit 0 only if every check passes AND the number of checks equals EXPECTED (a script that checks nothing must not pass).
The checks describe what the recorded runs show. They are NOT a disposition of any finding.
"""
import json, re, sys, zipfile
from pathlib import Path

PKG, ART = Path(sys.argv[1]), Path(sys.argv[2])
REC = PKG / "recorded"
EXPECTED = 34
B, M = "base_2491ae4", "main_5642362"

BUNDLES = {  # probe -> (bundle zip, member)
    "rev_probe_i": ("q4b_independent_review_interim_r4_supplement.zip", "outputs/out_rev_i.txt"),
    "rev_probe_j2": ("q4b_review_note_r5_trace_id.zip", "outputs/out_rev_j2.txt"),
    "rev_probe_k": ("q4b_review_note_r7_amendments.zip", "outputs/out_rev_k_probe.json"),
    "rev_probe_j3": ("q4b_review_note_r6_identity.zip", "outputs/out_rev_j3.txt"),
    "rev_probe_j4": ("q4b_review_note_r6_identity.zip", "outputs/out_rev_j4.txt"),
}
results = []


def check(cid, name, ok, observed=""):
    results.append(bool(ok))
    print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} | {name} | {observed}")


def read(rel, ext="stdout"):
    return (REC / f"{rel}.{ext}").read_text(encoding="utf-8", errors="replace")


def rc(rel):
    return int((REC / f"{rel}.rc").read_text().strip())


def review_recorded(probe):
    z, member = BUNDLES[probe]
    with zipfile.ZipFile(ART / z) as zf:
        return zf.read(member).decode("utf-8", errors="replace")


UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TRACE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{3}")
OPID = re.compile(r"(operation_id=)[0-9a-f]{8}")
MEM = re.compile(r'("(?:net_traced_bytes_per_request|bytes_per_request_second_batch)": )\d+')


def norm(t, probe=None):
    """Neutralise values that are random per run: UUIDs, 12-character trace ids, 8-character operation ids, the two memory
    measurements (compared separately with a tolerance). Everything else must be equal.
    Probe K only: the ORDER of the three interaction ids in K1 depends on how three concurrent calls are scheduled and
    differs from run to run (observed between two executions); K1 is compared as a sorted list. The values and the
    number of distinct values are stable and are checked by C5."""
    if probe == "rev_probe_k":
        d = json.loads(t)
        d["K1_interaction_ids_for_[same,same,different]_queries_run_concurrently"]["values"].sort()
        t = json.dumps(d, indent=1)
    t = UUID.sub("<uuid>", t)
    t = TRACE.sub("<trace12>", t)
    t = OPID.sub(r"\1<op8>", t)
    return MEM.sub(r"\1<N>", t).replace("\r\n", "\n").strip()


def mem_values(t):
    return [int(x) for x in re.findall(r'"(?:net_traced_bytes_per_request|bytes_per_request_second_batch)": (\d+)', t)]


# ---------------------------------------------------------------- A: the authentication boundary
def statuses(t):
    return [int(x) for x in re.findall(r"-> HTTP (\d+)", t)]


a1 = statuses(read(f"{B}/control/probe_auth_control"))
check("A1", "baseline tree admits all four control requests", a1 == [200, 200, 200, 200], str(a1))
a2 = statuses(read(f"{M}/control/probe_auth_control"))
check("A2", "main: no token 401, wrong token 401, valid token + non-local Host 400, valid token + local Host 200",
      a2 == [401, 401, 400, 200], str(a2))
err_i = read(f"{M}/original/rev_probe_i", "stderr")
check("A3", "main, unmodified probe I: refused before the handler (exit 1, AssertionError: 400)",
      rc(f"{M}/original/rev_probe_i") == 1 and "AssertionError: 400" in err_i, f"rc={rc(f'{M}/original/rev_probe_i')}")
check("A4", "main, unmodified probe J2: all four /query calls and the failing-adapter call refused (401)",
      "status codes: [401, 401, 401, 401]" in read(f"{M}/original/rev_probe_j2")
      and "'status': 401" in read(f"{M}/original/rev_probe_j2"), "")
kj = json.loads(read(f"{M}/original/rev_probe_k"))
k_http = [v["http"] if isinstance(v["http"], int) else v["http"]["status"] for k, v in kj.items() if "http" in v]
check("A5", "main, unmodified probe K: every HTTP call refused (400), none reached a handler",
      len(k_http) == 5 and set(k_http) == {400}, str(k_http))
check("A6", "baseline: the five unmodified probes and the control exit 0",
      all(rc(f"{B}/original/{p}") == 0 for p in BUNDLES) and rc(f"{B}/control/probe_auth_control") == 0, "")
check("A7", "main: the three adapted probes and the control exit 0",
      all(rc(f"{M}/adapted/{p}") == 0 for p in ("rev_probe_i", "rev_probe_j2", "rev_probe_k"))
      and rc(f"{M}/control/probe_auth_control") == 0, "")
check("A8", "main: the two in-process probes J3 and J4 (no HTTP) exit 0 unmodified",
      rc(f"{M}/original/rev_probe_j3") == 0 and rc(f"{M}/original/rev_probe_j4") == 0, "")

# ---------------------------------------------------------------- B: reproduction against the review's recorded outputs
for i, p in enumerate(BUNDLES, 1):
    ok = norm(read(f"{B}/original/{p}"), p) == norm(review_recorded(p), p)
    check(f"B1.{i}", f"baseline run of {p} equals the review's recorded output (normalised)", ok)
adapted = {"rev_probe_i": f"{M}/adapted/rev_probe_i", "rev_probe_j2": f"{M}/adapted/rev_probe_j2",
           "rev_probe_k": f"{M}/adapted/rev_probe_k", "rev_probe_j3": f"{M}/original/rev_probe_j3",
           "rev_probe_j4": f"{M}/original/rev_probe_j4"}
for i, (p, rel) in enumerate(adapted.items(), 1):
    ok = norm(read(rel), p) == norm(review_recorded(p), p)
    check(f"B2.{i}", f"main run of {p} ({'adapted' if 'adapted' in rel else 'unmodified'}) equals the review's recorded output (normalised)", ok)
rec_mem = mem_values(review_recorded("rev_probe_i"))
for label, rel in (("baseline", f"{B}/original/rev_probe_i"), ("main", f"{M}/adapted/rev_probe_i")):
    got = mem_values(read(rel))
    ok = len(got) == len(rec_mem) == 2 and all(abs(g - r) <= 0.15 * r for g, r in zip(got, rec_mem))
    check(f"B3.{label}", f"probe I memory per unknown-id request ({label}) within 15% of the review's recorded values",
          ok, f"measured {got} vs recorded {rec_mem}")

# ---------------------------------------------------------------- C: observations on main (adapted runs)
ti = read(f"{M}/adapted/rev_probe_i")
ji = json.loads(ti[: ti.index("\nD4_process_restart:")])
d1 = ji["D1_after_second_run_fails_same_execution_id"]
check("C1", "RV-C1: a repeated execution_id reuses ONE graph object and the second (failed) run overwrites the first",
      d1["same_graph_object"] is True and d1["result"] is False
      and [tuple(x) for x in d1["graph"]] == [("DUP-1", "failed"), ("a", "failed"), ("b", "pending")], str(d1["graph"]))
check("C2", "RV-C1: concurrent runs with the same execution_id share one graph",
      ji["D2_concurrent_same_execution_id"]["graphs_for_id"] == 1, "")
g = ji["D3_unknown_id_GET_growth"]
check("C3", "RV-C1: 2000 unknown-id GETs (valid token, local Host) add 2000 graphs and 2000 queues; no eviction API is present",
      g["graphs_added"] == 2000 and g["queues_added"] == 2000 and ji["D3_eviction_API_present"] == [],
      f"graphs={g['graphs_added']} queues={g['queues_added']} bytes/request={g['net_traced_bytes_per_request']}")
d4 = [l for l in ti.splitlines() if l.startswith("D4_process_restart:")]
check("C4", "RV-C1: after a process restart (7 persisted events) the registry holds no graph, a fresh graph projects as 'pending' "
      "and the events endpoint delivers nothing (no replay from persisted history)",
      len(d4) == 1 and '"registry_had_graph_before_request": false' in d4[0]
      and int(re.search(r'"persisted_events_mentioning_id": (\d+)', d4[0]).group(1)) > 0
      and '\\"status\\": \\"pending\\"' in d4[0]
      and "no event within 0.6s (no replay from persisted history)" in d4[0], f"line length {len(d4[0])}" if d4 else "missing")
kj2 = json.loads(read(f"{M}/adapted/rev_probe_k"))
k1 = kj2["K1_interaction_ids_for_[same,same,different]_queries_run_concurrently"]
vals = k1["values"]
check("C5", "RV-D3: two identical queries share one interaction_id, a different query gets another (3 queries, 2 distinct)",
      k1["distinct"] == 2 and len(vals) == 3 and len(set(vals)) == 2 and all(v.startswith("interaction:") for v in vals), str(vals))
k2a = kj2["K2 /query with client execution_id"]
k2b = kj2["K2 /brain/v2/query (no execution_id field)"]
check("C6", "RV-D4: /query with a client execution_id: execution_id != instance_id",
      k2a["http"] == 200 and k2a["execution_ids_in_events"] == ["CLIENT-X"] and k2a["execution_id_equals_instance_id"] is False, str(k2a["execution_ids_in_events"]))
check("C7", "RV-D4: /brain/v2/query (no execution_id): execution_id == instance_id",
      k2b["http"] == 200 and k2b["execution_id_equals_instance_id"] is True, "")
j3 = read(f"{M}/original/rev_probe_j3")
ok_block = j3.split("== adapterfail")[0]
check("C8", "RV-D4: execution.completed has two payload schemas on the success path ('request_id' and 'execution_id')",
      "keys=['duration_ms', 'error', 'request_id', 'success', 'worker_id', 'worker_type']" in ok_block
      and "keys=['execution_id', 'node_id', 'status', 'summary']" in ok_block, "")
check("C9", "RV-D4: none of the listed event payloads (8 event types, success and failure paths) carries both execution_id and instance_id",
      not any("execution_id" in l and "instance_id" in l for l in j3.splitlines() if "keys=" in l), "not exhaustive: 8 event types")
j2 = read(f"{M}/adapted/rev_probe_j2")
check("C10", "RV-D5: real uvicorn, valid token: four /query requests (2 sequential, 2 concurrent) see four distinct ambient trace ids",
      "status codes: [200, 200, 200, 200]" in j2 and "distinct ambient trace ids at handle() entry: 4 of 4 requests" in j2, "")
check("C11", "RV-E1(i): real uvicorn /query over a failing adapter returns HTTP 200, success true, empty answer",
      "adapter failure via real /query: {'status': 200, 'success': True, 'error': None, 'answer': ''" in j2, "")
bad_variants = [kj2["K3 real ModelRouterAdapter: router raises RuntimeError"],
                kj2["K3 real ModelRouterAdapter: router returns ExecutionOutcome PROVIDER_FAILURE"]]
ok = all(v["workflow.completed.success"] == [False] and v["orchestrator.query_completed.outcome"] == ["success"]
         and v["http"] == {"status": 200, "success": True, "error": None, "answer": ""} for v in bad_variants)
check("C12", "RV-E1(i): real ModelRouterAdapter, provider exception and ExecutionOutcome failure: workflow.completed success=false, "
      "orchestrator.query_completed outcome='success', HTTP 200 success=true, empty answer", ok, "")
good = kj2["K3 real ModelRouterAdapter: router returns normal answer"]
check("C13", "RV-E1(i) control: a normal router answer gives workflow success=true and the answer text",
      good["workflow.completed.success"] == [True] and good["http"]["answer"] == "a real answer", "")
check("C14", "the registered capability adapter in every K3 case is the real ModelRouterAdapter (the fake was cleared)",
      all(v["adapters_registered"] == ["ModelRouterAdapter"] and v["fake_adapter_calls"] == 0
          for k, v in kj2.items() if k.startswith("K3")), "")

passed = sum(results)
print(f"\n{passed} of {len(results)} checks passed (expected {EXPECTED} checks)")
sys.exit(0 if passed == len(results) == EXPECTED else 1)
