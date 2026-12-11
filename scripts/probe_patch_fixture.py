r"""Confirm fixture-type patching over OSC end to end: in Patch, set a
channel's Type + address, read it back, and confirm it's a real multi-param
fixture (not a generic dimmer). Spare channel 60; cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_patch_fixture
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import ShowLoader


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.5) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        print(f"  {s}\n    -> {echoes[-1] if echoes else '(none)'}")

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    loader = ShowLoader(c)

    await key("patch", taps=2)
    print("\npatch chan 60 as a Martin MAC Aura at address 301:")
    await cmd("Chan 60 Type Martin Mac_Aura_Standard #")
    await cmd("Chan 60 At 301 #")
    await asyncio.sleep(0.4)

    part = await loader.get_patch(60, 1)
    if part is None:
        print("  patch read: (empty)")
    else:
        print(f"  patch read: manuf={part.manufacturer!r} model={part.model!r} "
              f"address={part.address} part_count={part.part_count}")
        from eos_mcp.eos_caps import channel_capabilities
        from eos_mcp.eos_show import Channel
        caps = channel_capabilities(Channel(num=60, parts=[part]))
        print(f"  derived capabilities: color_model={caps.color_model} "
              f"has_color={caps.has_color} has_focus={caps.has_focus}")

    print("\ntry an ETC LED type too (ColorSource):")
    await cmd("Chan 61 Type ETC_Fixtures ColorSource_Spot_Deep_Blue_Direct #")
    p61 = await loader.get_patch(61, 1)
    print(f"  chan 61: {p61.manufacturer + ' ' + p61.model if p61 else '(empty/failed name)'}")

    print("\ncleanup: unpatch 60-61")
    await cmd("Chan 60 + 61 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
