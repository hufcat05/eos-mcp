r"""Settle whether Augment3D position is settable over OSC: patch a fixture,
send `Position X Y Z`, and dump ALL raw patch chunks to see if a position
chunk with the values appears. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_augment3d
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def dump_patch(c: EosClient, chan: int, tag: str) -> None:
    out: list = []
    h = lambda m: out.append((m.address, list(m.params)))  # noqa: E731
    c.on(f"/eos/out/get/patch/{chan}/", h)
    await c.send(f"/eos/get/patch/{chan}/1")
    await asyncio.sleep(0.6)
    c.off(f"/eos/out/get/patch/{chan}/", h)
    print(f"\n[{tag}] all patch chunks for chan {chan}:")
    for a, p in out:
        print("   ", a, p)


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
        print(f"  {s} -> {echoes[-1] if echoes else '(none)'}")

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    await key("patch", taps=2)
    await cmd("Chan 60 Type Martin Mac_Aura_Standard #")
    await cmd("Chan 60 At 360 #")
    await dump_patch(c, 60, "after patch (before position)")

    print("\nset position via candidate keywords:")
    await cmd("Chan 60 Position 1.5 2.5 8 #")
    await dump_patch(c, 60, "after Position 1.5 2.5 8")

    # also try with the patch database / properties path
    await cmd("Chan 60 Position 1 2 3 Enter #")
    await dump_patch(c, 60, "after Position ... Enter")

    await cmd("Chan 60 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
