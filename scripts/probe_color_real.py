r"""Find the color method that drives the real MAC Aura (chan 10), reading
back via the live parameter wheels. Keeps the channel selected so value
changes stream automatically, and prints the resulting color params.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_color_real
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

CH = 10
_LABEL = re.compile(r"^(.*?)\s*\[(.*?)\]\s*$")
COLOR_PARAMS = ("red", "green", "blue", "white", "hue", "saturation")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))

    latest: dict[str, str] = {}

    def on_wheel(m):
        params = list(m.params)
        if params and isinstance(params[0], str):
            mt = _LABEL.match(params[0])
            if mt:
                name = mt.group(1).strip().lower()
                latest[name] = mt.group(2).strip()

    client.on("/eos/out/active/wheel", on_wheel)
    await client.subscribe()
    await asyncio.sleep(0.2)

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)

    def color_snapshot() -> dict[str, str]:
        return {k: latest.get(k, "?") for k in COLOR_PARAMS}

    async def run(tag: str, setup, *, hold_select: bool) -> None:
        await client.send("/eos/newcmd", "Clear #")
        await asyncio.sleep(0.3)
        latest.clear()
        # select + intensity (streams baseline wheels)
        await client.send("/eos/newcmd", f"Chan {CH} At 100 #")
        await asyncio.sleep(0.6)
        await setup()
        await asyncio.sleep(0.8)  # let changed wheels stream
        print(f"  [{tag}] -> {color_snapshot()}")

    print("baseline (just intensity):")
    await run("baseline", lambda: asyncio.sleep(0), hold_select=True)

    print("\nmethods (want RED = red high, green/blue low, sat high):")

    async def colorhs():
        await client.send("/eos/colorhs", [0.0, 100.0])

    await run("colorhs 0/100", colorhs, hold_select=True)

    async def cmd_hue_sat():
        await client.send("/eos/newcmd", f"Chan {CH} Hue 0 Saturation 100 #")

    await run("cmd Hue/Sat", cmd_hue_sat, hold_select=True)

    async def cmd_rgb():
        await client.send("/eos/newcmd", f"Chan {CH} Red 100 Green 0 Blue 0 #")

    await run("cmd RGB", cmd_rgb, hold_select=True)

    async def colorrgb():
        await client.send("/eos/color/rgb", [100.0, 0.0, 0.0])

    await run("/eos/color/rgb", colorrgb, hold_select=True)

    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
