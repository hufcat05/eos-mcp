r"""Inspect what cues exist on the board and their FULL raw timing data
(follow/hang/link), to diagnose why a 'chase' built as cues won't sequence.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_inspect_cues
       $env:EOS_LISTS="1,99"   # which cue lists to inspect
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def dump_list(c: EosClient, lst: int) -> None:
    # count
    try:
        msg = await c.query(f"/eos/get/cue/{lst}/count",
                            expect=f"/eos/out/get/cue/{lst}/count", timeout=2.0)
        n = int(list(msg.params)[0]) if msg.params else 0
    except TimeoutError:
        print(f"  list {lst}: (no reply)")
        return
    print(f"\n=== cue list {lst}: {n} cues ===")
    if n == 0:
        return

    prefix = f"/eos/out/get/cue/{lst}/"
    for i in range(n):
        collected: list = []
        loop = asyncio.get_running_loop()
        done = loop.create_future()

        def handler(m, _c=collected, _d=done) -> None:
            if m.address.endswith("/count"):
                return
            _c.append(m)
            if len(_c) >= 4 and not _d.done():
                _d.set_result(None)

        c.on(prefix, handler)
        try:
            await c.send(f"/eos/get/cue/{lst}/index", i)
            try:
                await asyncio.wait_for(done, timeout=2.0)
            except TimeoutError:
                pass
        finally:
            c.off(prefix, handler)

        for m in collected:
            if "/list/" in m.address and "/links/" not in m.address and "/fx/" not in m.address and "/actions/" not in m.address:
                args = list(m.params)
                # label is arg 2; print index-tagged args so we can locate follow/hang
                print(f"  {m.address}")
                print(f"    label={args[2]!r}  up(ms)={args[3]} down(ms)={args[5]}")
                print("    raw args: " + ", ".join(f"{j}:{a!r}" for j, a in enumerate(args)))


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    lists = [int(x) for x in os.environ.get("EOS_LISTS", "1,99").split(",")]
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    for lst in lists:
        await dump_list(c, lst)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
