r"""Phase 7 smoke test: drive intensity + color + focus on the real rig
via set_channels (color through Eos's native Hue/Saturation engine).

Sets a vivid, distinct look so a human can confirm:
  chan 1-4   dimmers -> 50%
  chan 5     LED     -> red
  chan 10    Aura    -> green, panned/tilted
  chan 11    Aura    -> blue
  chan 13    Aura    -> amber
  chan 21-23 strips  -> cool

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase7
Release afterwards with: .\.venv\Scripts\python.exe -m scripts.cleanup_phase7
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_fixture import apply_channel_set, channel_set_from_spec
from eos_mcp.eos_osc import EosClient

SETS = [
    channel_set_from_spec([1, 2, 3, 4], intensity=50),
    channel_set_from_spec([5], intensity=100, color="red"),
    channel_set_from_spec([10], intensity=100, color="green", pan=40, tilt=30),
    channel_set_from_spec([11], intensity=100, color="blue"),
    channel_set_from_spec([13], intensity=100, color="amber"),
    channel_set_from_spec([21, 22, 23], intensity=80, color="cool"),
]


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    errors: list[str] = []
    client.on("/eos/out/user", lambda m: (
        errors.append(str(m.params[0]))
        if m.params and "Error" in str(m.params[0]) else None
    ))

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)

    for cs in SETS:
        cmds = await apply_channel_set(client, cs)
        for c in cmds:
            print(f"  -> {c}")
        await asyncio.sleep(0.4)

    await asyncio.sleep(0.3)
    print("\ncommand-line errors:", errors or "none")
    print(">>> Look at Nomad: dimmers 50%, LED red, Auras green/blue/amber,")
    print("    strips cool. Release with: python -m scripts.cleanup_phase7")
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
