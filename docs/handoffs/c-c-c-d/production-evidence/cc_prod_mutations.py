#!/usr/bin/env python3
"""C-c production mutation check for core/workers/base.py (stage C-c, PR #148).

Applies single mutations to AbstractCognitiveWorker.execute()/_on_native_cancellation
in a checkout and runs tests/test_worker_cancellation.py after each one. A mutation is
CAUGHT when at least one test fails. The original bytes (mixed CRLF/LF) are always restored.

Usage: python cc_prod_mutations.py --repo <checkout> --python <python> [--python ...]
"""
import argparse, pathlib, subprocess, sys

TARGET = "core/workers/base.py"
TESTS = ["tests/test_worker_cancellation.py"]

# (id, description, old, new) -- old/new are matched on LF-normalised text, exactly once.
MUTATIONS = [
 ("a", "swallow the cancellation again (return failed WorkerResult instead of raise)",
  "                                               work_completed=work_completed)\n            raise\n",
  "                                               work_completed=work_completed)\n            return WorkerResult(success=False, error='Worker cancelled')\n"),
 ("b", "started-emission cancellation not handled (state left RUNNING)",
  "        try:\n            await self._emit_event(\"worker.started\", context, {\n                \"worker_type\": self.worker_type,\n            })\n        except asyncio.CancelledError:\n            # C-c: cancelled while emitting the started event (the state was\n            # left RUNNING before). The cancellation propagates.\n            await self._on_native_cancellation(context, phase=\"event_emission\",\n                                               work_completed=False)\n            raise\n",
  "        await self._emit_event(\"worker.started\", context, {\n            \"worker_type\": self.worker_type,\n        })\n"),
 ("c", "cancellation also counted as a failure",
  "        self._total_cancellations += 1\n",
  "        self._total_cancellations += 1\n        self._total_failures += 1\n"),
 ("d", "cancellation not counted at all",
  "        self._total_cancellations += 1\n", "        pass\n"),
 ("e", "cleanup emission unbounded (no wait_for)",
  "            await asyncio.wait_for(\n                self._emit_event(\"worker.cancelled\", context, {\n                    \"phase\": phase,\n                    \"work_completed\": work_completed,\n                }),\n                timeout=self.CANCEL_CLEANUP_TIMEOUT_S,\n            )\n",
  "            await self._emit_event(\"worker.cancelled\", context, {\n                \"phase\": phase,\n                \"work_completed\": work_completed,\n            })\n"),
 ("f", "second cancellation swallowed during cleanup",
  "        except asyncio.CancelledError:\n            raise\n        except Exception as e:  # includes",
  "        except BaseException as e:  # includes"),
 ("g", "state forced to CANCELLED even when the work had completed",
  "        if not work_completed:\n            self._state = WorkerState.CANCELLED\n",
  "        self._state = WorkerState.CANCELLED\n"),
 ("h", "event payload omits work_completed",
  "                    \"phase\": phase,\n                    \"work_completed\": work_completed,\n                }),",
  "                    \"phase\": phase,\n                }),"),
 ("i", "post_run phase never recorded (work_completed never set)",
  "            work_completed = True\n            phase = \"post_run\"\n", "            pass\n"),
 ("j", "no worker.cancelled event emitted",
  "            await asyncio.wait_for(\n                self._emit_event(\"worker.cancelled\", context, {\n                    \"phase\": phase,\n                    \"work_completed\": work_completed,\n                }),\n                timeout=self.CANCEL_CLEANUP_TIMEOUT_S,\n            )\n",
  "            pass\n"),
 ("k", "failure in cleanup replaces the cancellation (non-cancel exception re-raised)",
  "        except Exception as e:  # includes the bounded-timeout TimeoutError\n",
  "        except ZeroDivisionError as e:  # mutated\n"),
]

def run(py, repo):
    p = subprocess.run([py, "-m", "pytest", *TESTS, "-p", "no:cacheprovider", "-q", "-x"],
                       cwd=repo, capture_output=True, text=True)
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    return p.returncode, tail

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True)
    ap.add_argument("--python", action="append", required=True)
    a = ap.parse_args(); repo = pathlib.Path(a.repo); f = repo / TARGET
    orig = f.read_bytes(); txt = orig.decode("utf-8").replace("\r\n", "\n")
    bad = 0
    try:
        for py in a.python:
            print(f"=== interpreter: {py}")
            rc, tail = run(py, repo); print(f"baseline: rc={rc} | {tail}")
            if rc != 0: print("baseline not green; abort"); return 2
            for mid, desc, old, new in MUTATIONS:
                if txt.count(old) != 1:
                    print(f"({mid}) PATTERN NOT UNIQUE/PRESENT ({txt.count(old)}): {desc}"); bad += 1; continue
                f.write_bytes(txt.replace(old, new).replace("\n", "\r\n").encode("utf-8"))
                rc, tail = run(py, repo)
                verdict = "CAUGHT" if rc != 0 else "SURVIVED"
                bad += rc == 0
                print(f"({mid}) {verdict:8s} | {desc} | {tail}")
                f.write_bytes(orig)
    finally:
        f.write_bytes(orig)
    print("restored original bytes:", f.read_bytes() == orig)
    print("SURVIVORS/ERRORS:", bad)
    return 1 if bad else 0
sys.exit(main())
