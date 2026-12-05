import asyncio, sys
async def main():
    for label, gap in (("two cancel() calls in the SAME turn (stop_timeout=0)", None), ("a loop turn between the calls", 0), ("10 ms between the calls", 0.01)):
        seen = []
        async def child():
            while True:
                try:
                    await asyncio.sleep(3600)
                except asyncio.CancelledError:
                    seen.append(len(seen) + 1)
                    if len(seen) >= 2:
                        raise
        t = asyncio.create_task(child()); await asyncio.sleep(0.001)
        t.cancel()
        if gap is not None:
            await asyncio.sleep(gap)
        t.cancel()
        await asyncio.sleep(0.05)
        print(f"  {label}: CancelledError deliveries to the child = {len(seen)}; task done = {t.done()}; cancelling() = {t.cancelling()}")
        if not t.done():
            t.cancel(); await asyncio.sleep(0.01)
print("python", sys.version.split()[0]); asyncio.run(main())
