r"""Determine which color method drives the custom fixtures by reading the
live parameter wheels (/eos/out/active/wheel/*) after each method.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_color_methods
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

    wheels: list[tuple[str, list]] = []

    def on_wheel(m):
        wheels.append((m.address, list(m.params)))

    client.on("/eos/out/active/wheel", on_wheel)
    await client.subscribe()
    await asyncio.sleep(0.2)

    for k in ("live",):
        await client.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.02)
        await client.send(f"/eos/key/{k}", 0.0)
    await asyncio.sleep(0.2)

    async def set_and_read(label: str, setcmds: list[tuple[str, object]], chan: int):
        await client.send("/eos/newcmd", "Clear #")
        await asyncio.sleep(0.3)
        for addr, args in setcmds:
            await client.send(addr, args)
            await asyncio.sleep(0.4)
        # select the channel to stream its wheels
        wheels.clear()
        await client.send("/eos/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.8)
        # print color-category wheels (look for Red/Green/Blue/Hue/Sat)
        color = [(a, p) for a, p in wheels
                 if any(k in str(p).lower() for k in ("red", "green", "blue", "hue", "sat", "cyan", "magenta", "yellow"))]
        print(f"  [{label}] color wheels for chan {chan}:")
        for a, p in color:
            print(f"      {a}  {p}")
        if not color:
            print("      (no color wheels reported)")

    print("\nA) command-line Hue/Saturation on chan 5 (blue)")
    await set_and_read("Hue/Sat", [("/eos/newcmd", "Chan 5 At 100 Hue 240 Saturation 100 #")], 5)

    print("\nB) /eos/colorhs on chan 5 (red)")
    await set_and_read("colorhs", [
        ("/eos/newcmd", "Chan 5 At 100 #"),
        ("/eos/colorhs", [0.0, 100.0]),
    ], 5)

    print("\nC) command-line Red/Green/Blue on chan 5 (green)")
    await set_and_read("RGB", [("/eos/newcmd", "Chan 5 At 100 Red 0 Green 100 Blue 0 #")], 5)

    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
