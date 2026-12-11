r"""Verify a CUSTOM absolute color chase can be built over OSC (not in the
built-in library): create an absolute effect, set its actions to distinct
colors, apply to the strips, and confirm the color steps through them.
Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_abs_chase
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

STRIPS = "Chan 21 Thru 23"


async def dump_fx(c: EosClient, num: int) -> None:
    out: list = []
    h = lambda m: out.append((m.address, list(m.params)))  # noqa: E731
    c.on(f"/eos/out/get/fx/{num}", h)
    await c.send(f"/eos/get/fx/{num}")
    await asyncio.sleep(0.5)
    c.off(f"/eos/out/get/fx/{num}", h)
    print(f"  effect {num} chunks:")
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

    async def cmd(s: str, pause: float = 0.4) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        e = echoes[-1] if echoes else ""
        print(f"  {'OK ' if 'Error' not in e and 'Syntax' not in e else 'NO '}| {s}")

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    await key("effect"); await key("effect")
    await cmd("Effect 950 Type Absolute #")
    await cmd("Effect 950 Label RGB Chase #")
    print("\nbuild actions (3 distinct colors):")
    await cmd("Effect 950 Action 1 Red 100 Green 0 Blue 0 #")
    await cmd("Effect 950 Action 2 Red 0 Green 100 Blue 0 #")
    await cmd("Effect 950 Action 3 Red 0 Green 0 Blue 100 #")
    await asyncio.sleep(0.3)
    await dump_fx(c, 950)

    print("\napply to strips and watch color cycle (R->G->B):")
    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"{STRIPS} At Full #")
    hs: list = []
    c.on("/eos/out/color/hs", lambda m: hs.append(tuple(round(x) for x in list(m.params)[:2])))
    await cmd(f"{STRIPS} Effect 950 #", pause=0.5)
    await c.send("/eos/newcmd", "Chan 21 #")
    await asyncio.sleep(4.0)
    seen = [h for h in hs if h]
    distinct = sorted(set(seen))
    print(f"  hue/sat samples: {len(seen)}, distinct: {distinct}")
    print(f"  -> custom chase runs through multiple colors: {len(distinct) >= 2}")

    await cmd(f"{STRIPS} Effect #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Effect 950 Thru 999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
