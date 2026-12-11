r"""Verify submasters, macros, and extra parameters over OSC before building
tools for them. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_subs_macros_params
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def count(c: EosClient, fam: str) -> int:
    try:
        m = await c.query(f"/eos/get/{fam}/count", expect=f"/eos/out/get/{fam}/count", timeout=1.5)
        return int(list(m.params)[0]) if m.params else 0
    except TimeoutError:
        return -1


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.45) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        e = echoes[-1] if echoes else ""
        print(f"  {'OK ' if 'Error' not in e and 'Syntax' not in e else 'NO '}| {s:42s} -> {e}")

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.2)

    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")

    print("\n=== SUBMASTERS ===")
    print(f"  sub count before: {await count(c, 'sub')}")
    await cmd("Chan 10 Thru 13 At 70 #")
    await cmd("Record Sub 1 Label TestSub #")
    print(f"  sub count after record: {await count(c, 'sub')}")
    await cmd("Sub 1 At Full #")          # fire/bump the sub
    await cmd("Delete Sub 1 # #")
    await cmd("Go_To_Cue Out Time 0 #")

    print("\n=== MACROS ===")
    print(f"  macro count: {await count(c, 'macro')}")
    await cmd("Macro 1 #")                 # fire macro (keyword check)
    await cmd("Macro 901 Enter #")

    print("\n=== EXTRA PARAMETERS (on a mover, chan 10) ===")
    await cmd("Chan 10 At Full #")
    for p in (
        "Chan 10 Zoom 50 #",
        "Chan 10 Iris 50 #",
        "Chan 10 Gobo_Select 2 #",
        "Chan 10 Strobe 5 #",
        "Chan 10 Frost 50 #",
        "Chan 10 Edge 50 #",
        "Chan 10 Diffusion 50 #",
        "Chan 10 Shutter_Strobe 5 #",
        "Chan 10 Red 80 #",
    ):
        await cmd(p)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
