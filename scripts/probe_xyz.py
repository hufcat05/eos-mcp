r"""Find the full XYZ syntax for Augment3D position over OSC. Cleans up.
Usage: .\.venv\Scripts\python.exe -m scripts.probe_xyz
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    async def cmd(s: str, pause: float = 0.5) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(pause)

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def pos(chan: int) -> tuple:
        out: list = []
        h = lambda m: out.append(list(m.params))  # noqa: E731
        c.on(f"/eos/out/get/patch/{chan}/1/augment3d/position", h)
        await c.send(f"/eos/get/patch/{chan}/1"); await asyncio.sleep(0.5)
        c.off(f"/eos/out/get/patch/{chan}/1/augment3d/position", h)
        return tuple(out[-1][2:5]) if out else ()

    await key("patch", taps=2)
    await cmd("Chan 60 Type Martin Mac_Aura_Standard #")
    for syntax in (
        "Chan 60 Position 1 / 2 / 3 #",
        "Chan 60 Position 4 Position 5 Position 6 #",
        "Chan 60 Position 7 Thru 8 Thru 9 #",
        "Chan 60 Position 1.1 2.2 3.3 Enter Enter #",
    ):
        await cmd("Chan 60 Position 0 #")  # reset X
        await cmd(syntax)
        print(f"  {syntax:46s} -> XYZ={await pos(60)}")
    await cmd("Chan 60 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
