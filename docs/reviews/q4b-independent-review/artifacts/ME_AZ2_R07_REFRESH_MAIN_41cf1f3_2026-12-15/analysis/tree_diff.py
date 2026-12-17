#!/usr/bin/env python3
"""Compare two `sha256sum` manifests of a source tree (before / after the probe runs).
Prints counts and lists of added, removed and changed files. Exit 1 if any file that was present before changed or
disappeared (i.e. the code under test was modified); added files (runtime artifacts) are reported but do not fail.
usage: tree_diff.py <before manifest> <after manifest> <label>"""
import sys
def load(p):
    d = {}
    for line in open(p, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        if len(line) > 66: d[line[66:]] = line[:64]
    return d
b, a = load(sys.argv[1]), load(sys.argv[2])
added = sorted(set(a) - set(b)); removed = sorted(set(b) - set(a)); changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
print(f"{sys.argv[3]}: files before={len(b)} after={len(a)} | added={len(added)} removed={len(removed)} changed={len(changed)}")
for tag, lst in (("ADDED", added), ("REMOVED", removed), ("CHANGED", changed)):
    for k in lst[:40]: print(f"  {tag} {k}")
    if len(lst) > 40: print(f"  ... {len(lst) - 40} more {tag}")
sys.exit(1 if removed or changed else 0)
