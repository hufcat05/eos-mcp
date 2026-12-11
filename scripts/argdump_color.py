r"""Dump all OSC feedback when selecting a channel that was just set to a
color, to find the color feedback address and confirm the color applied
to custom RGB fixtures.

Usage: .\.venv\Scripts\python.exe -m scripts.argdump_color
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    def dump(msg) -> None:
        a = msg.address
        if a.startswith("/eos/out/ping"):
            return
        if "color" in a.lower() or "rgb" in a.lower() or "hs" in a.lower() or "param" in a.lower():
            print(f"  {a}  {list(msg.params)}")

    client.on("/eos/out/", dump)
    await client.subscribe()
    await asyncio.sleep(0.2)

    for k in ("live",):
        await client.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.02)
        await client.send(f"/eos/key/{k}", 0.0)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)

    print("\nset chan 5 to red, full")
    await client.send("/eos/newcmd", "Chan 5 At 100 Hue 0 Saturation 100 #")
    await asyncio.sleep(0.6)

    print("\nselect chan 5 and dump color-ish feedback:")
    await client.send("/eos/newcmd", "Chan 5 #")
    await asyncio.sleep(0.8)

    print("\nalso try reading param via /eos/get/chan? dumping any param feedback above.")
    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
