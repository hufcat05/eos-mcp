r"""Verify Phase 6 set_channels actually applied, by reading live values
back over OSC. Sets color/intensity, then selects each channel and
captures the console's reported hue/sat + intensity feedback.

Usage: .\.venv\Scripts\python.exe -m scripts.verify_phase6
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_fixture import build_set_command, channel_set_from_spec
from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    feedback: list[tuple[str, list]] = []
    client.on("/eos/out/color/hs", lambda m: feedback.append((m.address, list(m.params))))
    client.on("/eos/out/active/wheel", lambda m: None)  # ignore wheels noise
    await client.subscribe()
    await asyncio.sleep(0.2)

    # Live, clear, set a known color on the LED + movers.
    for k in ("live",):
        await client.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.02)
        await client.send(f"/eos/key/{k}", 0.0)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)

    await client.send("/eos/newcmd", build_set_command(
        channel_set_from_spec([5], intensity=80, color="#ff0000")))  # red LED
    await asyncio.sleep(0.5)
    await client.send("/eos/newcmd", build_set_command(
        channel_set_from_spec([10], intensity=100, color="#0000ff")))  # blue mover
    await asyncio.sleep(0.5)

    # Read color back: select chan 5, capture /eos/out/color/hs
    print("\nselecting chan 5 (set to red) ...")
    feedback.clear()
    await client.send("/eos/newcmd", "Chan 5 #")
    await asyncio.sleep(0.6)
    print("  color/hs feedback:", feedback[-3:] if feedback else "none")

    print("selecting chan 10 (set to blue) ...")
    feedback.clear()
    await client.send("/eos/newcmd", "Chan 10 #")
    await asyncio.sleep(0.6)
    print("  color/hs feedback:", feedback[-3:] if feedback else "none")

    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("\nclosed")


if __name__ == "__main__":
    asyncio.run(main())
