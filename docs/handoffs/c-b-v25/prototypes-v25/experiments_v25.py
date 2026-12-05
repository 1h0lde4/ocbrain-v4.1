"""Experiments for v2.5 (ALGORITHM evidence; toy only): Model A vs B matrix (F-03/T-B39), randomized invariant fuzz (Pass A),
event-loop liveness (F-05), retention / GC (F-13)."""
import asyncio, gc, logging, random, sys, time, weakref
import toy_v25 as T
from toy_v25 import CTask, Out, St, W
from validate_v25 import (prompt, held_cleanup, swallower, busy_swallower, swallow_first, raise_in_cleanup, finish_when, inv, check, Ctx)

PY = f"{sys.version_info.major}.{sys.version_info.minor}"
logging.getLogger("toy.watchdog").addHandler(logging.NullHandler()); logging.getLogger("toy.watchdog").propagate = False


def swallow_first_rel(release):
    async def f():
        first = True
        while True:
            try:
                await release.wait()
                return
            except asyncio.CancelledError:
                if first:
                    first = False
                    continue
                raise
    return f


def install(loop):
    loop.set_task_factory(lambda l, c, **kw: CTask(c, loop=l, **kw))


# ------------------------------------------------------------------ F-03 / T-B39
async def model_matrix():
    loop = asyncio.get_running_loop(); install(loop)
    RES = 0.03; loop._clock_resolution = RES                    # emulate a coarse clock (timers may run up to RES early when the loop is awake)
    rows = []
    for model in ("A", "B"):
        for te, cg in ((0, 0), (0.1, 0), (0.1, 0.005), (0.1, RES), (0.1, 0.1)):
            esc_el, eff_grace, tot = [], [], []
            for rep in range(6):
                class WM(W):
                    MODEL = model
                    TIMER_SLACK_S = RES + 0.001
                    CLOCK_RES = RES
                rel = asyncio.Event()
                w = WM(busy_swallower(rel), stop_timeout=te, cancel_grace=cg)
                w.start(); await asyncio.sleep(0.005); t = w._task
                try:
                    t0 = time.monotonic(); out = await w.stop(); t1 = time.monotonic()
                    want = 1 if te == 0 else 2                 # F-14: with stop_timeout == 0 the redundant escalation cancel() is elided
                    check(out is Out.TIMED_OUT and w.state is St.ABANDONED and t.cancel_calls == want, f"{model} {te} {cg}: {out} {w.state} {t.cancel_calls}")
                    c = t.cancel_times
                    esc = c[-1]                                  # moment of the last cancel() (== the first one when elided)
                    esc_el.append(esc - c[0]); eff_grace.append(w.abandon_time - esc); tot.append(w.abandon_time - c[0])
                finally:
                    rel.set(); await asyncio.sleep(0.02)
            rows.append((model, te, cg, min(esc_el), min(eff_grace), min(tot)))
    return rows


# ------------------------------------------------------------------ Pass A: randomized invariant fuzz
async def one_case(rng, idx, watch):
    rel = asyncio.Event(); gin, grel, rec = asyncio.Event(), asyncio.Event(), {}
    kind = rng.choice(["prompt", "held", "swallow_first", "swallower", "raise_cleanup", "finish_alone", "done_early"])
    te, cg = rng.choice([0, 0.02, 0.05, 0.1]), rng.choice([0, 0.02, 0.05, 0.1])
    gate = asyncio.Event()
    factory = {"prompt": prompt(), "held": held_cleanup(gin, grel, rec), "swallow_first": swallow_first_rel(rel), "swallower": swallower(rel, rng.random() < .4),
               "raise_cleanup": raise_in_cleanup(), "finish_alone": finish_when(gate, RuntimeError("x") if rng.random() < .3 else None), "done_early": finish_when(gate)}[kind]
    w = W(factory, stop_timeout=te, cancel_grace=cg); w.start(); t = w._task; watch.append(w)
    if kind == "done_early":
        gate.set()
    returned = []
    async def caller(offset, cancel_after):
        await asyncio.sleep(offset)
        c = asyncio.ensure_future(w.stop())
        if cancel_after is not None:
            await asyncio.sleep(cancel_after); c.cancel()
        try:
            returned.append(await c)
        except asyncio.CancelledError:
            pass
    callers = [asyncio.create_task(caller(rng.random() * 0.25, rng.random() * 0.15 if rng.random() < 0.4 else None)) for _ in range(rng.randint(1, 3))]
    callers.append(asyncio.create_task(caller(0.4 + rng.random() * 0.2, None)))        # a late caller
    if kind == "finish_alone":
        asyncio.get_running_loop().call_later(rng.random() * 0.5, gate.set)
    asyncio.get_running_loop().call_later(0.2 + rng.random() * 0.5, lambda: (rel.set(), grel.set()))
    await asyncio.gather(*callers)
    for _ in range(200):                                        # quiescence
        if w.state is St.STOPPED: break
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.02)
    check(w.state is St.STOPPED and w.finalized and w.commit_count == 1, f"case {idx} {kind} te={te} cg={cg}: ended {w.state} commit={w.commit_count}")
    check(t.exception_calls <= 1 and t.cancel_calls <= 2 and w.abandon_entries <= 1, f"case {idx}: exc={t.exception_calls} cancels={t.cancel_calls} abandon={w.abandon_entries}")
    check(all(r is w.outcome for r in returned), f"case {idx}: a caller returned {returned} but sticky outcome is {w.outcome}")
    if w.outcome is Out.STOPPED:
        check(w.task_result in ("finished", "cancelled") and w.abandon_entries == 0, f"case {idx}: false STOPPED")
    if w.outcome is Out.TIMED_OUT:
        check(w.abandon_entries == 1, f"case {idx}: TIMED_OUT without ABANDONED")
    return kind, w.outcome.value


async def fuzz(n, seed0):
    loop = asyncio.get_running_loop(); install(loop)
    hc = []; loop.set_exception_handler(lambda l, c: hc.append(c.get("message", "")[:60]))
    watch, viol, samples = [], [], [0]
    stop_mon = asyncio.Event()
    async def monitor():
        while not stop_mon.is_set():
            for w in list(watch):
                try: inv(w); samples[0] += 1
                except AssertionError as e: viol.append(str(e))
            await asyncio.sleep(0.003)
    mon = asyncio.create_task(monitor())
    res = await asyncio.gather(*[one_case(random.Random(seed0 + i), seed0 + i, watch) for i in range(n)])
    stop_mon.set(); await mon; await asyncio.sleep(0.05)
    leaked = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
    from collections import Counter
    return Counter(res), samples[0], viol[:3], len(leaked), hc[:3]


# ------------------------------------------------------------------ F-05 liveness
def liveness():
    out = {}
    # (a) loop blocked synchronously across both deadlines
    async def a():
        loop = asyncio.get_running_loop(); install(loop)
        rel = asyncio.Event(); w = W(swallower(rel), stop_timeout=0.1, cancel_grace=0.1); w.start(); await asyncio.sleep(0); t = w._task
        async def blocker():
            await asyncio.sleep(0.05); time.sleep(0.5)
        b = asyncio.create_task(blocker()); t0 = time.monotonic()
        await w.stop(); el = time.monotonic() - t0
        rel.set(); await asyncio.sleep(0.02)
        return f"deadline 0.20 s, ABANDONED observed after {el:.2f} s (loop blocked 0.5 s): not hard real-time"
    out["a blocked loop"] = asyncio.run(a())
    # (b)/(c) loop.stop() / loop.close() while STOPPING
    loop = asyncio.new_event_loop(); install(loop); asyncio.set_event_loop(loop)
    rel = asyncio.Event()
    async def setup():
        w = W(swallower(rel), stop_timeout=0.05, cancel_grace=0.05); w.start(); await asyncio.sleep(0)
        asyncio.ensure_future(w.stop()); await asyncio.sleep(0.01); return w
    w = loop.run_until_complete(setup())
    time.sleep(0.3)                                              # the loop is not running: no timer can run
    out["b loop not running"] = f"after 0.3 s with the loop stopped: state={w.state.value}, timers pending={sum(1 for h in w._timers if not h.cancelled())}"
    msgs = []; loop.set_exception_handler(lambda l, c: msgs.append(c.get("message", "")[:50]))
    loop.close()
    out["c loop.close()"] = f"after loop.close(): state={w.state.value}, outcome={w.outcome}, timers cancelled flags={[h.cancelled() for h in w._timers]} (timers were discarded, not run)"
    async def other():
        try: return await w.stop()
        except RuntimeError as e: return f"RuntimeError: {e}"
    out["c2 stop() from a new loop"] = asyncio.run(other())
    del w; gc.collect()
    return out


# ------------------------------------------------------------------ F-13 retention / GC
def retention():
    out = {}
    async def go(kind):
        stopflag = []
        loop = asyncio.get_running_loop(); install(loop); hc = []
        loop.set_exception_handler(lambda l, c: hc.append(c.get("message", "")[:60]))
        if kind == "unreachable":                                 # the child waits on an Event only the child references
            async def child():
                ev = asyncio.Event()
                while True:
                    try: await ev.wait()
                    except asyncio.CancelledError: pass
        else:                                                     # the child keeps a timer pending in the loop (reachable from the loop)
            async def child():
                while not stopflag:
                    try: await asyncio.sleep(0.02)
                    except asyncio.CancelledError: pass
        w = W(child, stop_timeout=0.03, cancel_grace=0.03); w.start(); await asyncio.sleep(0)
        r = await w.stop(); ref = weakref.ref(w); tref = weakref.ref(w._task)
        del w; gc.collect(); await asyncio.sleep(0.1)
        res = (r.value, "watchdog collected" if ref() is None else "watchdog retained", "task collected" if tref() is None else "task retained", "loop handler: " + (hc[0] if hc else "none"))
        stopflag.append(1)                                        # let the retained child end so that asyncio.run() can shut down
        await asyncio.sleep(0.1)
        return res
    for kind in ("unreachable", "timer-reachable"):
        out[kind] = asyncio.run(go(kind))
    return out


if __name__ == "__main__":
    which = sys.argv[1:] or ["matrix", "fuzz", "liveness", "retention"]
    if "matrix" in which:
        print(f"== Model A vs Model B, emulated 30 ms clock (python {PY}); min over 6 runs; seconds")
        print(f"{'model':<6}{'stop_timeout':>13}{'grace':>8}{'min esc elapsed':>17}{'min eff. grace':>16}{'min total':>11}")
        for m, te, cg, e, g, tot in asyncio.run(model_matrix()):
            print(f"{m:<6}{te:>13}{cg:>8}{e:>17.4f}{g:>16.4f}{tot:>11.4f}")
    if "fuzz" in which:
        n = 120
        c, samples, viol, leaked, hc = asyncio.run(fuzz(n, 1000))
        print(f"== fuzz python {PY}: {n} randomized scenarios, {samples} invariant samples, violations={viol}, leaked tasks={leaked}, loop-handler calls={hc}")
        print("   outcomes by child kind:", dict(sorted(c.items())))
    if "liveness" in which:
        print(f"== liveness (python {PY})"); [print("  ", k, "->", v) for k, v in liveness().items()]
    if "retention" in which:
        print(f"== retention / GC (python {PY})"); [print("  ", k, "->", v) for k, v in retention().items()]
