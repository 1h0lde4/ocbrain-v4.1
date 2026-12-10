"""C-b production mutation check (reproducible).

Applies each mutation to core/runtime/watchdog.py of a checkout, runs
tests/test_watchdog_supervised_stop.py, and reports whether any test failed (CAUGHT) or not.
The original file is always restored.

    python cb_prod_mutations.py --repo /path/to/ocbrain-v4.1 --python /path/to/python [--python ...]

Requirements: the project's test dependencies (pytest, pytest-asyncio, pydantic, ...).
"""
import argparse, re, subprocess, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--python", action="append", required=True)
args = ap.parse_args()
TARGET = Path(args.repo) / "core/runtime/watchdog.py"
SRC = TARGET.read_text(encoding="utf-8")


def sub(old, new, count=1):
    def f(t):
        assert t.count(old) == count, (t.count(old), old[:70])
        return t.replace(old, new)
    return f


def chain(*fs):
    def f(t):
        for g in fs:
            t = g(t)
        return t
    return f


M = {
 "(a) v2.4 _advance order (cancel-request check before done)": sub(
   "        if task.done():                             # completion wins over everything below\n            self._finalize(task)\n            return\n        if not self._cancel_requested:\n            return\n",
   "        if not self._cancel_requested:\n            return\n        if task.done():\n            self._finalize(task)\n            return\n"),
 "(b) stop() does not reconcile before waiting": sub(
   "        self._advance()                             # reconcile BEFORE any wait: finalize a done child, advance overdue phases\n", "        pass\n"),
 "(c) plain >= with exact timers (no slack)": chain(
   sub("escalate_at + self.TIMER_SLACK_S, self._advance", "escalate_at, self._advance"),
   sub("abandon_at + self.TIMER_SLACK_S, self._advance", "abandon_at, self._advance"),
   sub("remaining = (self._abandon_at + self.TIMER_SLACK_S) - loop.time()", "remaining = self._abandon_at - loop.time()")),
 "(d) early-tolerant comparison (now + resolution >= when)": sub(
   "        return self._loop.time() >= when", "        return self._loop.time() + getattr(self._loop, '_clock_resolution', 0.0) >= when"),
 "(e) rollback of installed timers removed": sub(
   "            for handle in handles:\n                try:\n                    handle.cancel()\n                except Exception as exc:\n                    self._log(logging.ERROR, \"graph.watchdog.rollback_timer_cancel_failed execution=%s error=%r\",\n                                 self._label(), exc)\n            raise", "            raise"),
 "(f) _finalized set before the commit": sub(
   "        self._cancel_timers()                       # stage 2: commit (assignments + guarded timer cancels)\n",
   "        self._finalized = True\n        self._cancel_timers()                       # stage 2: commit (assignments + guarded timer cancels)\n"),
 "(g) zero stop_timeout escalation not elided": sub("_ELIDE_ZERO_ESCALATION: bool = True", "_ELIDE_ZERO_ESCALATION: bool = False"),
 "(h) timers not released on ABANDONED": sub(
   "            self._outcome = WatchdogStopOutcome.TIMED_OUT\n            self._cancel_timers()\n", "            self._outcome = WatchdogStopOutcome.TIMED_OUT\n"),
 "(i) stop() waits with wait_for (cancels the child on timeout / raises)": sub(
   "                await asyncio.wait({task}, timeout=remaining)   # never raises the child's exception; never cancels it",
   "                await asyncio.wait_for(task, remaining)"),
 "(j) _check_loop removed": sub("        self._check_loop()\n        if self._state is WatchdogState.IDLE:", "        if self._state is WatchdogState.IDLE:"),
 "(k) exception retrieved twice in the finalizer": sub(
   "        self._cancel_timers()                       # stage 2: commit (assignments + guarded timer cancels)\n",
   "        if self.task_result == 'error':\n            task.exception()\n        self._cancel_timers()                       # stage 2: commit (assignments + guarded timer cancels)\n"),
 "(l) start(): state set after task creation (eager window unsafe)": chain(
   sub("        self._loop = loop\n        self._state = WatchdogState.RUNNING\n        coro = None", "        coro = None"),
   sub("        self._task = task                           # ownership begins here", "        self._loop = loop\n        self._state = WatchdogState.RUNNING\n        self._task = task                           # ownership begins here")),
 "(m) irrevocable cancel() before the timers": sub(
   "            handles.append(loop.call_at(escalate_at + self.TIMER_SLACK_S, self._advance))\n            handles.append(loop.call_at(abandon_at + self.TIMER_SLACK_S, self._advance))\n            task.cancel()                           # the irrevocable step goes LAST\n",
   "            task.cancel()\n            handles.append(loop.call_at(escalate_at + self.TIMER_SLACK_S, self._advance))\n            handles.append(loop.call_at(abandon_at + self.TIMER_SLACK_S, self._advance))\n"),
 "(n) caller CancelledError swallowed inside stop()": sub(
   "                await asyncio.wait({task}, timeout=remaining)   # never raises the child's exception; never cancels it",
   "                try:\n                    await asyncio.wait({task}, timeout=remaining)\n                except asyncio.CancelledError:\n                    pass"),
 "(o) abandonment without waiting for the grace (abandon_at = escalate_at)": sub(
   "        abandon_at = escalate_at + self.cancel_grace", "        abandon_at = escalate_at"),
 "(p) late-takeover grants an extra scheduling turn": sub(
   "        self._advance()                             # reconcile BEFORE any wait: finalize a done child, advance overdue phases\n",
   "        await asyncio.sleep(0)\n        self._advance()\n"),
 "(q) _log() no longer swallows logging failures": sub(
   "        try:\n            logger.log(level, msg, *args)\n        except Exception:\n            pass\n", "        logger.log(level, msg, *args)\n"),
 "(r) the abandonment log bypasses _log()": sub(
   "            self._log(logging.ERROR, \n                \"graph.watchdog.abandoned", "            logger.error(\n                \"graph.watchdog.abandoned"),
}
try:
    for name, fn in M.items():
        out = fn(SRC)
        assert out != SRC, name
        TARGET.write_text(out, encoding="utf-8", newline="")
        row = []
        for py in args.python:
            p = subprocess.run([py, "-m", "pytest", "tests/test_watchdog_supervised_stop.py", "-p", "no:cacheprovider", "-q", "-x"],
                               cwd=args.repo, capture_output=True, text=True, timeout=250)
            fails = sorted({re.sub(r"\[.*", "", l.split("::")[1].split(" - ")[0]) for l in p.stdout.splitlines()
                            if l.startswith(("FAILED", "ERROR")) and "::" in l})
            ver = re.search(r"python(\d+\.\d+)", py) or re.search(r"(\d+\.\d+)", py)
            row.append(f"{'CAUGHT' if p.returncode else '!! NOT CAUGHT !!'} ({', '.join(f[:36] for f in fails[:2])})")
        print(f"{name:<74} | " + " | ".join(row), flush=True)
finally:
    TARGET.write_text(SRC, encoding="utf-8", newline="")
