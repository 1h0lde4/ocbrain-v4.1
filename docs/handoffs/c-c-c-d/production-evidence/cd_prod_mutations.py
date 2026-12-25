#!/usr/bin/env python3
"""C-d production mutation check. One mutation at a time against the real sources; a mutation is
CAUGHT when tests/test_workflow_cancellation.py fails (or times out). Original bytes are always restored.
Usage: python cd_prod_mutations.py --repo <checkout> --python <python> [--only a,b]"""
import argparse, pathlib, subprocess, sys
RT, EG = "core/workflow/runtime.py", "core/runtime/execution_graph.py"
TESTS = "tests/test_workflow_cancellation.py"
M = [
 ("a", RT, "swallow: no re-raise after finalization", "start_time=start_time,\n            )\n            raise\n", "start_time=start_time,\n            )\n            return WorkflowResult(workflow_id=definition.workflow_id, instance_id=instance_id, success=False)\n"),
 ("b", RT, "no mark_finished", "            execution_registry.mark_finished(execution_id)\n", "            pass\n"),
 ("c", RT, "cancellation counted as failure", "        self._total_cancellations += 1\n", "        self._total_cancellations += 1\n        self._total_failures += 1\n"),
 ("d", RT, "graph not finalized", "            graph.cancel_active_nodes()\n", "            pass\n"),
 ("e", RT, "node_states left RUNNING", "            self._cancel_node_states(node_states)\n", "            pass\n"),
 ("f", RT, "watchdog not stopped by finalizer", "            if progress.watchdog_outcome is None:\n", "            if False:\n"),
 ("g", RT, "terminal events unbounded", "            async with asyncio.timeout(self.CANCEL_FINALIZE_TIMEOUT_S):\n", "            async with asyncio.timeout(3600):\n"),
 ("h", RT, "execution.cancelled even for a decided outcome", "                if root_status is ExecutionStatus.CANCELLED:\n", "                if True:\n"),
 ("i", RT, "no workflow.completed from finalizer", "                if not progress.workflow_completed_emitted:\n", "                if False:\n"),
 ("j", RT, "decided outcome event not published", "                elif not progress.execution_event_emitted:\n", "                elif False:\n"),
 ("k", RT, "decided outcome event duplicated", "                elif not progress.execution_event_emitted:\n", "                elif True:\n"),
 ("l", RT, "abandoned watchdog not retained", "        if outcome is WatchdogStopOutcome.TIMED_OUT:\n            self._retain_abandoned(watchdog)\n        return outcome\n", "        return outcome\n"),
 ("m", RT, "cleanup never reports timed_out", "            cleanup = \"timed_out\"\n", "            cleanup = \"complete\"\n"),
 ("n", EG, "terminal root rewritten", "        if self.root.status not in TERMINAL_STATUSES:\n", "        if True:\n"),
 ("o", EG, "never-started nodes relabelled", "            if node.status in ACTIVE_STATUSES:\n", "            if node.status not in TERMINAL_STATUSES:\n"),
 ("p", EG, "events() ignores the finished signal", "            if finished.is_set():\n                return\n            getter", "            getter"),
 ("q", EG, "events() does not drain before ending", "        while True:\n            try:\n                item = queue.get_nowait()", "        while True:\n            if finished.is_set():\n                return\n            try:\n                item = queue.get_nowait()"),
]
def run(py, repo):
    try:
        p = subprocess.run([py, "-m", "pytest", TESTS, "-p", "no:cacheprovider", "-q", "-x"], cwd=repo,
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"
    return p.returncode, (p.stdout.strip().splitlines() or [""])[-1]
ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); ap.add_argument("--python", required=True)
ap.add_argument("--only"); a = ap.parse_args(); repo = pathlib.Path(a.repo); bad = 0
for mid, rel, desc, old, new in M:
    if a.only and mid not in a.only.split(","): continue
    f = repo / rel; orig = f.read_bytes(); txt = orig.decode()
    if txt.count(old) != 1:
        print(f"({mid}) PATTERN NOT UNIQUE/PRESENT ({txt.count(old)}): {desc}"); bad += 1; continue
    try:
        f.write_bytes(txt.replace(old, new).encode()); rc, tail = run(a.python, repo)
    finally:
        f.write_bytes(orig)
    bad += rc == 0
    print(f"({mid}) {'SURVIVED' if rc == 0 else 'CAUGHT':8s} | {desc} | {tail}", flush=True)
print("SURVIVORS/ERRORS:", bad)
