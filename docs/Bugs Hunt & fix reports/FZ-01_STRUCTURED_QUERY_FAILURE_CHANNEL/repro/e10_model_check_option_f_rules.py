"""Exhaustive model check of the B.9 C reconciliation helper (spec text only; nothing in the repo is touched)."""
import itertools
TERM = {"completed", "failed"}
class W:  # world
    def __init__(s, status, ctag, root0, observed, intent, status_ok, emit_ok, subscribed=True, other_events=()):
        s.status, s.ctag, s.root0 = status, ctag, root0
        s.observed = list(observed); s.intent = intent; s.status_ok = status_ok; s.emit_ok = emit_ok
        s.subscribed = subscribed; s.emitted = []; s.warn = 0; s.next_tag = 100; s.rewrote_fresh = False
def fresh_terminal(w): return w.status in TERM and (w.status, w.ctag) != w.root0
def helper(w):
    # 1. status step
    if not fresh_terminal(w):                      # non-terminal or stale
        if w.status_ok:
            if w.status in TERM and (w.status, w.ctag) != w.root0: w.rewrote_fresh = True
            w.status, w.ctag = w.intent, w.next_tag; w.next_tag += 1
    # 2. emission step
    if not w.subscribed: return
    if w.observed:
        if w.status in TERM and w.observed[-1] != w.status: w.warn += 1   # R5 text warns on intent; model counts both
        return
    if w.status == "cancelled": return
    if fresh_terminal(w): t = w.status
    else: t = w.intent                              # non-terminal / stale, status step failed
    if w.emit_ok:
        w.emitted.append(t); w.observed.append(t)
statuses = ["pending", "running", "completed", "failed", "cancelled", "stalled"]
bad = []; n = 0
for status, ctag, r0, obs, intent, sok, eok in itertools.product(
        statuses, [1, 2], [None, ("completed", 1), ("failed", 1), ("pending", None)],
        [(), ("completed",), ("failed",)], ["completed", "failed"], [True, False], [True, False]):
    # reachable: a terminal root with ctag==1 and equal root0 is 'stale'; keep all combos
    w = W(status, ctag, r0, obs, intent, sok, eok)
    before_obs = len(w.observed)
    for call in range(3):
        helper(w)
    n += 1
    # I1: at most one helper emission over repeated calls
    if len(w.emitted) > 1: bad.append(("I1 >1 emission", status, ctag, r0, obs, intent, sok, eok, w.emitted))
    # I2: never emits when an event was already observed
    if before_obs and w.emitted: bad.append(("I2 emit despite observed", status, ctag, r0, obs, intent, sok, eok, w.emitted))
    # I3: emitted type opposite to a fresh-terminal root status (at call time) -- check on final state
    if w.emitted and w.status in TERM and not w.rewrote_fresh and w.emitted[0] != w.status and (w.status, w.ctag) != r0:
        bad.append(("I3 emitted type != final root status", status, ctag, r0, obs, intent, sok, eok, w.emitted, w.status))
    # I4: a fresh terminal root set during the invocation is never rewritten
    if w.rewrote_fresh: bad.append(("I4 rewrote a fresh terminal status", status, ctag, r0, obs, intent, sok, eok))
print("states x 3 calls checked:", n, "| counterexamples:", len(bad))
from collections import Counter
print(Counter(b[0] for b in bad))
for b in bad[:6]: print("  ", b)
print("\nWarn-on-intent false alarm check (spec text: warn when observed type disagrees with root status OR intent):")
# P08c: root fresh 'failed' (workflow), observed 'failed', intent 'completed'  -> spec text would warn
w = W("failed", 5, ("pending", None), ["failed"], "completed", True, True)
disagree_intent = w.observed[-1] != w.intent
print("  P08c normal run: observed != intent ->", disagree_intent, "=> a warning would fire on every INCOMPLETE query under the spec text")
