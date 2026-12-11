r"""Test whether cue Record depends on being in Live (vs Blind/other),
which would explain why MCP record_sandbox_cue failed where the smoke
(which switches to Live) worked.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_record_display
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    sb = Sandbox(c, 99)

    async def key(k):
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    await sb.clear()
    await asyncio.sleep(0.3)
    print("start count:", await sb.count())

    print("\n--- TEST 1: record from BLIND ---")
    await key("blind")
    await c.send("/eos/newcmd", "Chan 10 Thru 13 At 100 #")
    await asyncio.sleep(0.3)
    n = await sb.record_current(label="From Blind", up=3)
    await asyncio.sleep(0.3)
    print(f"  recorded num={n}, count now: {await sb.count()}")

    print("\n--- TEST 2: record from LIVE ---")
    await key("live")
    await c.send("/eos/newcmd", "Chan 10 Thru 13 At 100 #")
    await asyncio.sleep(0.3)
    n = await sb.record_current(label="From Live", up=3)
    await asyncio.sleep(0.3)
    print(f"  recorded num={n}, count now: {await sb.count()}")

    print("\nfinal cues:", [(cu.num, cu.label) for cu in await sb.list_cues()])
    await sb.clear()
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
