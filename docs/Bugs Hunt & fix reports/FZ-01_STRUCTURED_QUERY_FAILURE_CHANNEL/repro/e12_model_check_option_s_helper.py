"""E-12: finite-state model of the adopted Option S reconciliation helper (specification B.9 C).

WHAT THIS IS: a model of the SPECIFICATION, not production code. The helper and its once-per-request guard do not exist yet.
 - E-12A derives the terminal / non-terminal split from real production BEHAVIOR (ExecutionGraph stamps completed_at on a terminal
   transition) and compares it with the exact six states T-56 names.
 - E-12C enumerates sequential reuse (two invocations, every outcome pair) and overlapping invocations, with persistence semantics
   taken from the code: record_status = in-memory graph update THEN a status-event append (V-7), so a raised status step normally leaves
   the graph already updated; a graph update that raises exists only by fault injection.
WHAT THIS IS NOT: it does not run the real helper (E-12B needs an implementation: T-56, T-58), does not verify the guard, and does not
cover process restarts (the graph registry is in memory, so a restart leaves no graph and the helper does nothing)."""
import os, sys, asyncio, itertools
REPO = os.environ.get("OCBRAIN_REPO", "/path/to/ocbrain-v4.1")
sys.path.insert(0, REPO)
from core.runtime.execution_graph import ExecutionRegistry, ExecutionStatus as S

# ---------------- E-12A: taxonomy from production behavior ----------------
SIX_NON_TERMINAL = {"pending", "running", "stalled", "recovering", "waiting", "blocked"}   # exactly the states T-56 names
async def terminal_by_behavior():
    out = {}
    for s in S:
        reg = ExecutionRegistry()
        g = reg.create(f"e12-{s.value}", title="t")
        await g.update(g.root.node_id, status=s)
        out[s] = g.root.completed_at > 0.0                # completed_at defaults to 0.0; production stamps it only on terminal transitions
    return out
beh = asyncio.run(terminal_by_behavior())
TERMINAL = {s for s, t in beh.items() if t}
NON_TERMINAL = {s.value for s in S if s not in TERMINAL}
print("E-12A  statuses:", [s.value for s in S])
print("E-12A  terminal (completed_at stamped by production):", sorted(s.value for s in TERMINAL))
print("E-12A  non-terminal:", sorted(NON_TERMINAL))
assert NON_TERMINAL == SIX_NON_TERMINAL, f"T-56 six states differ from production: {NON_TERMINAL ^ SIX_NON_TERMINAL}"
print("E-12A  exact set equality with the six states T-56 names: OK")
assert S.COMPLETED in TERMINAL and S.FAILED in TERMINAL

# ---------------- E-12C: sequential reuse, every outcome pair ----------------
INTENT_STATUS = {"completed": S.COMPLETED, "failed": S.FAILED}
STATUS_OUT = ("ok", "append_fails", "update_fails")        # update_fails exists only by fault injection (in-memory update)
PRODUCTION_STATUS_OUT = ("ok", "append_fails")
EMIT_OUT = ("ok", "fails")                                  # ordinary exceptions occur before commit (V-16); no 'ambiguous' outcome

def invoke(w, intent, so, eo):
    """Option S helper once: returns nothing, mutates w. Guard (spec requirement) = exactly one call per invocation."""
    if w["root"] in TERMINAL: return
    if so in ("ok", "append_fails"): w["root"] = INTENT_STATUS[intent]       # graph is updated before the append
    if eo == "ok": w["events"].append(intent)

n = prod_n = 0; stats = dict(dup_prod=0, dup_inj=0, disagree_prod=0, disagree_inj=0, e8=0, contradictory_inj=0, over_terminal=0)
for init in S:
    for (i1, s1, e1), (i2, s2, e2) in itertools.product(itertools.product(INTENT_STATUS, STATUS_OUT, EMIT_OUT), repeat=2):
        w = {"root": init, "events": []}; invoke(w, i1, s1, e1); invoke(w, i2, s2, e2); n += 1
        production = s1 in PRODUCTION_STATUS_OUT and s2 in PRODUCTION_STATUS_OUT
        if init in TERMINAL and w["events"]: stats["over_terminal"] += 1
        if len(w["events"]) >= 2: stats["dup_prod" if production else "dup_inj"] += 1
        if len(set(w["events"])) == 2 and not production: stats["contradictory_inj"] += 1
        if w["root"] not in TERMINAL and w["events"]: stats["disagree_prod" if production else "disagree_inj"] += 1
        if init not in TERMINAL and w["root"] in TERMINAL and not w["events"]: stats["e8"] += 1
print(f"\nE-12C  sequential reuse: {n} (initial status x two invocations x every outcome pair)")
print("   emitted over a terminal initial root:", stats["over_terminal"])
print("   two terminal events, production-reachable outcomes only:", stats["dup_prod"], "| only with an injected graph-update failure:", stats["dup_inj"])
print("   contradictory event types (injected only):", stats["contradictory_inj"])
print("   non-terminal root with an event, production-reachable:", stats["disagree_prod"], "| injected only:", stats["disagree_inj"])
print("   terminal root set by the helper with no event (the accepted E-8 residual):", stats["e8"])
assert stats["over_terminal"] == 0 and stats["dup_prod"] == 0 and stats["disagree_prod"] == 0

# ---------------- E-12C: overlapping invocations (check, status, emit interleaved) ----------------
def interleavings(a, b):
    if not a: yield list(b); return
    if not b: yield list(a); return
    for rest in interleavings(a[1:], b): yield [a[0]] + rest
    for rest in interleavings(a, b[1:]): yield [b[0]] + rest
steps = lambda who: [(who, "check"), (who, "status"), (who, "emit")]
two = contra = total = 0
for order in interleavings(steps("A"), steps("B")):
    w = {"root": S.RUNNING, "events": []}; passed = {"A": False, "B": False}; intent = {"A": "failed", "B": "completed"}
    for who, step in order:
        if step == "check": passed[who] = w["root"] not in TERMINAL
        elif step == "status" and passed[who]: w["root"] = INTENT_STATUS[intent[who]]
        elif step == "emit" and passed[who]: w["events"].append(intent[who])
    total += 1; two += len(w["events"]) == 2; contra += len(set(w["events"])) == 2
print(f"\nE-12C  overlapping invocations on one ID (all {total} interleavings, intents failed vs completed): "
      f"{two} emit twice, {contra} emit contradictory types  -> the registered A-3 concurrent-reuse residual")
print("\nNot covered: the real helper (E-12B), the real once-per-request guard (T-58), process restart (registry is in memory),")
print("durable exactly-once event creation (not provided by Option S; no uniqueness constraint or idempotency identity).")
