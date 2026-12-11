r"""Verify Hue/Saturation color works on the real MAC Aura (chan 10) by
setting it and reading /eos/out/color/hs back.

Usage: .\.venv\Scripts\python.exe -m scripts.verify_color_hs
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_fixture import build_set_command, channel_set_from_spec
from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))

    hs: list[list] = []
    client.on("/eos/out/color/hs", lambda m: hs.append(list(m.params)))
    await client.subscribe()
    await asyncio.sleep(0.2)

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)

    for label, spec in [("red", "red"), ("green", "green"), ("blue", "blue"), ("warm", "warm")]:
        cmd = build_set_command(channel_set_from_spec([10], intensity=100, color=spec))  # default hs
        hs.clear()
        await client.send("/eos/newcmd", cmd)
        await asyncio.sleep(0.6)
        # reselect to refresh feedback
        await client.send("/eos/newcmd", "Chan 10 #")
        await asyncio.sleep(0.5)
        latest = hs[-1] if hs else None
        print(f"  {label:6} via '{cmd}'  -> color/hs feedback: {latest}")

    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
