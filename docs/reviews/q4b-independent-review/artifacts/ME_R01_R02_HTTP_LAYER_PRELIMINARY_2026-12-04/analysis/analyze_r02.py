#!/usr/bin/env python3
"""R02 preliminary: does any diff hunk between a baseline and a head overlap the code each HTTP-layer finding rests on?
Read-only (git grep, git diff). Executes no repository code, no test and no probe.
Usage (in a clone that has both refs): python3 analyze_r02.py <repo> <base> <head>
Locations are DERIVED here by git grep at the baseline with the patterns below (a heuristic: the register cites finding ids, not line numbers).
A hunk 'overlaps' when it starts within PAD lines of a located line (old-side line numbers). Exit 1 if any finding has no located code."""
import re, subprocess, sys
repo, base, head = sys.argv[1:4]; PAD = 6
def git(*a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in (0, 1): sys.exit(f"git failed: {a} -> {r.stderr[:200]}")
    return r.stdout
FINDINGS = {
 "RV-C1 registry / GET /executions/{id}": (r"_graphs\b|_queues\b|/executions/\{", ["interface/api.py", "core/runtime"]),
 "RV-D4 /query handlers, execution_id":   (r'/query"|execution_id\s*=', ["interface/api.py"]),
 "RV-D5 ambient trace id":                (r"trace_id|ContextVar", ["core/observability/tracer.py", "core/cognitive/intent.py", "core/cognitive/planner.py"]),
 "RV-E1 outcome reporting (FZ-01)":       (r"query_completed|wf_result\.(output|success)", ["core/orchestrator.py"]),
 "RV-D3 interaction_id derivation":       (r'interaction_id\s*=|"interaction:', ["core/orchestrator.py"]),
}
print(f"base {git('rev-parse', base).strip()}\nhead {git('rev-parse', head).strip()}\n")
print("finding | file | located baseline lines | file changed base..head | overlapping hunks (old start,len) | preliminary classification")
missing = []
for name, (pat, paths) in FINDINGS.items():
    files = {}
    for l in git("grep", "-n", "-E", pat, base, "--", *paths).splitlines():
        p = l.split(":", 3)
        if len(p) >= 4: files.setdefault(p[1], []).append(int(p[2]))
    if not files: missing.append(name); print(f"{name} | - | none located | - | - | NOT LOCATED"); continue
    for f, lines in files.items():
        out = git("diff", "-U0", base, head, "--", f)
        hunks = [(int(m.group(1)), int(m.group(2) or 1)) for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+", out, re.M)]
        ov = [h for h in hunks if any(h[0] - PAD <= ln <= h[0] + max(h[1], 1) - 1 + PAD for ln in lines)]
        cls = "POSSIBLY AFFECTED (behaviour to be verified)" if ov else ("UNCHANGED at the located code (file changed elsewhere)" if hunks else "UNCHANGED (file not changed)")
        print(f"{name} | {f} | {len(lines)} lines, {lines[0]}..{lines[-1]} | {'yes, '+str(len(hunks))+' hunks' if hunks else 'no'} | {ov if ov else 'none'} | {cls}")
if missing: sys.exit(f"no code located for: {missing}")
