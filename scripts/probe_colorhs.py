r"""Test the dedicated /eos/colorhs OSC command on the real MAC Aura.

Selects each mover, sends /eos/colorhs <h> <s>, so we can see (on Nomad)
whether the dedicated color command drives the real fixture's color
engine where the command-line Hue/Saturation keywords did not.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_colorhs
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

# (chan, hue, sat, label)
TARGETS = [
    (10, 0.0, 100.0, "red"),
    (11, 120.0, 100.0, "green"),
    (12, 240.0, 100.0, "blue"),
    (13, 30.0, 100.0, "amber"),
]


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)

    for chan, hue, sat, label in TARGETS:
        # select + intensity, then apply colorhs to the selection
        await client.send("/eos/newcmd", f"Chan {chan} At 100 #")
        await asyncio.sleep(0.3)
        await client.send("/eos/colorhs", [hue, sat])
        print(f"  chan {chan} {label}: /eos/colorhs {hue} {sat}")
        await asyncio.sleep(0.5)

    print("\nLook at the 4 MAC Auras: red / green / blue / amber?")
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
