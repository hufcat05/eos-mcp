r"""Find the cue-delete syntax that actually works, watching the command
line and re-checking the cue count after each attempt.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_delete
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))

    client.on("/eos/out/user", lambda m: print(f"    CMD {list(m.params)}"))
    await client.subscribe()
    await asyncio.sleep(0.2)

    async def count() -> int:
        try:
            msg = await client.query("/eos/get/cue/99/count",
                                     expect="/eos/out/get/cue/99/count", timeout=2.0)
            return int(list(msg.params)[0])
        except TimeoutError:
            return -1

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)

    print(f"start count: {await count()}")

    async def attempt(label: str, *cmds: str) -> None:
        print(f"\n--- {label}")
        for c in cmds:
            print(f"  send: {c}")
            await client.send("/eos/newcmd", c)
            await asyncio.sleep(0.6)
        print(f"  count now: {await count()}")

    await attempt("A: Delete Cue 99/1 then # (confirm)", "Delete Cue 99 / 1 #", "#")
    await attempt("B: Delete Cue 99/1 Enter Enter (double # in one)", "Delete Cue 99 / 2 # #")
    await attempt("C: Delete Cuelist 99 then #", "Delete Cuelist 99 #", "#")
    await attempt("D: Delete Cue 99/1 Thru 99/9999 then #",
                  "Delete Cue 99 / 1 Thru 99 / 9999 #", "#")

    print(f"\nfinal count: {await count()}")
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
