r"""Identify which cue arg is the FOLLOW time (and confirm rate/link), by
recording a cue with a known follow and reading the raw args back. Uses a
scratch list (95) and cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_follow_arg
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    async def cmd(s: str, pause: float = 0.35) -> None:
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)

    # clean slate on scratch list 95
    await cmd("Delete Cue 95 / 1 Thru 95 / 9999 # #")
    await asyncio.sleep(0.3)
    # build a look + record with a KNOWN follow of 3s and up of 2s
    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Chan 1 At 50 #")
    await cmd("Record Cue 95 / 1 Time 2 #")
    await cmd("Cue 95 / 1 Follow 3 #")
    await asyncio.sleep(0.4)

    collected: list = []
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def handler(m) -> None:
        if m.address.endswith("/count"):
            return
        collected.append(m)
        if len(collected) >= 4 and not done.done():
            done.set_result(None)

    c.on("/eos/out/get/cue/95/", handler)
    await c.send("/eos/get/cue/95/index", 0)
    try:
        await asyncio.wait_for(done, timeout=2.0)
    except TimeoutError:
        pass
    c.off("/eos/out/get/cue/95/", handler)

    for m in collected:
        if "/list/" in m.address and all(s not in m.address for s in ("/links/", "/fx/", "/actions/")):
            args = list(m.params)
            print("\ncue 95/1 raw args (up=2000ms, follow=3000ms expected):")
            for j, a in enumerate(args):
                marker = ""
                if a == 3000:
                    marker = "   <-- FOLLOW (3000ms)"
                elif a == 2000:
                    marker = "   <-- up time (2000ms)"
                print(f"  {j}: {a!r}{marker}")

    await cmd("Delete Cue 95 / 1 Thru 95 / 9999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
