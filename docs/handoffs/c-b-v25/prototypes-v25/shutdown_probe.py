"""F-06 / T-B41: what happens to an ABANDONED child at interpreter/event-loop shutdown. Run as a subprocess with a hard timeout."""
import asyncio, os, sys, time
import toy_v25 as T
from toy_v25 import W, St

MODE = sys.argv[1]
KEEP = []                                  # the owner runtime retains abandoned watchdogs (F-13)

def child_factory(exit_after=None):
    async def child():
        t0 = time.monotonic()
        while True:
            try:
                await asyncio.sleep(0.05)
                if exit_after is not None and time.monotonic() - t0 >= exit_after:
                    return
            except asyncio.CancelledError:
                pass                       # suppresses every cancellation, including the shutdown cancel
    return child

async def main():
    exit_after = 1.0 if MODE == "late" else None
    w = W(child_factory(exit_after), stop_timeout=0.05, cancel_grace=0.05)
    w.start(); await asyncio.sleep(0.01)
    out = await w.stop()
    KEEP.append(w)
    print(f"[{MODE}] stop() -> {out.value}; state={w.state.value}; main() is returning now", flush=True)
    if MODE == "report":
        abandoned = [x for x in KEEP if x.state is St.ABANDONED]
        print(f"[{MODE}] owner shutdown report: {len(abandoned)} abandoned child(ren); terminating the process explicitly", flush=True)
        os._exit(3)

t0 = time.monotonic()
if MODE == "runner":
    with asyncio.Runner() as r:
        r.run(main())
else:
    asyncio.run(main())
print(f"[{MODE}] interpreter shutdown completed after {time.monotonic()-t0:.2f} s", flush=True)
