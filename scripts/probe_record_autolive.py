r"""Verify the go_live() fix: from BLIND, record_current should now switch
to Live itself and successfully record (the old failure mode recorded
nothing). Also exercises apply_channel_set's auto-live.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_record_autolive
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_fixture import ChannelSet, apply_channel_set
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

    print("\n--- Force BLIND, then use the fixed path ---")
    await key("blind")
    await asyncio.sleep(0.2)
    # apply_channel_set should switch to Live on its own:
    cmds = await apply_channel_set(
        c, ChannelSet(channels=[10, 11, 12, 13], intensity=100)
    )
    print("  apply_channel_set sent:", cmds)
    await asyncio.sleep(0.3)
    # record_current should also ensure Live on its own:
    n = await sb.record_current(label="AutoLive", up=3)
    await asyncio.sleep(0.3)
    count = await sb.count()
    print(f"  recorded num={n}, count now: {count}")
    print("  RESULT:", "PASS" if count == 1 else "FAIL")

    print("\nfinal cues:", [(cu.num, cu.label) for cu in await sb.list_cues()])
    await sb.clear()
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
