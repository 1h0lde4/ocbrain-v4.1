"""T-B45: cancellation-latency measurement of the production GraphExecutionWatchdog.supervised stop (C-b).

    python cb_tb45_latency.py --repo /path/to/ocbrain-v4.1

A MEASUREMENT, not a pass/fail test: it records environment, repetitions and raw statistics. The only
assertion is that abandonment is never earlier than the configured minimum. Idle machine; not a production
latency claim. Needs the project's test dependencies (it reuses the test fixtures).
"""
import argparse, asyncio, platform, statistics, sys, time
ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); args = ap.parse_args()
sys.path.insert(0, args.repo)
from tests.test_watchdog_supervised_stop import _deps, GraphExecutionWatchdog, Out   # noqa: E402
import core.runtime.watchdog as wm                                                    # noqa: E402
wm.MAX_STOP_ENVELOPE_S = 120.0     # only so that the 1.0 s + 1.0 s trials fit regardless of the provisional limit


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def line(name, xs):
    ms = [x * 1000 for x in xs]
    return (f"  {name:<58} n={len(ms):<4} min={min(ms):7.2f} median={statistics.median(ms):7.2f} "
            f"p95={pct(ms, 95):7.2f} max={max(ms):7.2f} ms")


async def run_with(factory, n, **kw):
    out = []
    for _ in range(n):
        graph, budget, token, monitor, _s = _deps()
        w = factory(graph, budget, token, monitor, **kw)
        w.start()
        await asyncio.sleep(0.01)
        t0 = time.perf_counter()
        r = await w.stop()
        out.append((time.perf_counter() - t0, r, w))
    return out


async def main():
    print(f"python {platform.python_version()} | {platform.system()} {platform.release()} | machine {platform.machine()} "
          f"| monotonic resolution {time.get_clock_info('monotonic').resolution}")
    r1 = await run_with(lambda *a, **k: GraphExecutionWatchdog(*a, interval_seconds=0.05, **k), 200)
    assert all(r is Out.STOPPED for _, r, _ in r1)
    print(line("real _run(), cooperative: stop() latency", [x for x, _, _ in r1]))

    class Slow(GraphExecutionWatchdog):
        async def _run(self):
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                await asyncio.sleep(0.02)
                raise
    r2 = await run_with(lambda *a, **k: Slow(*a, **k), 50)
    assert all(r is Out.STOPPED for _, r, _ in r2)
    print(line("child with 20 ms cleanup: stop() latency", [x for x, _, _ in r2]))

    class Stubborn(GraphExecutionWatchdog):
        release = False

        async def _run(self):
            while not self.release:
                try:
                    await asyncio.sleep(0.01)
                except asyncio.CancelledError:
                    pass
    for te, cg, n in ((0.05, 0.05, 30), (1.0, 1.0, 4)):
        r3 = await run_with(lambda *a, **k: Stubborn(*a, **k), n, stop_timeout=te, cancel_grace=cg)
        assert all(r is Out.TIMED_OUT for _, r, _ in r3)
        late = [x - (te + cg) for x, _, _ in r3]
        print(line(f"stubborn child, stop_timeout={te} cancel_grace={cg}: lateness beyond {te + cg}s", late))
        assert min(late) >= -1e-3, "abandonment must never be earlier than the configured minimum"
        for _, _, w in r3:
            w.release = True
        await asyncio.sleep(0.05)

asyncio.run(main())
