r"""Confirm an effect, once recorded into a cue, is STORED in that cue and
REPLAYS when fired. Reads the cue's fx chunk, and re-selects a strip after
firing so color/hs actually streams.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effects3
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

STRIPS = "Chan 21 Thru 23"


async def collect_cue(c: EosClient, lst: int, num: int) -> list:
    """Fetch all chunks for a specific cue number by scanning the index."""
    out: list = []

    def handler(m) -> None:
        if f"/cue/{lst}/{num}/" in m.address:
            out.append(m)

    c.on(f"/eos/out/get/cue/{lst}/", handler)
    try:
        msg = await c.query(f"/eos/get/cue/{lst}/count",
                            expect=f"/eos/out/get/cue/{lst}/count", timeout=2.0)
        n = int(list(msg.params)[0]) if msg.params else 0
        for i in range(n):
            await c.send(f"/eos/get/cue/{lst}/index", i)
            await asyncio.sleep(0.2)
            if any(f"/{num}/" in m.address for m in out):
                break
    finally:
        c.off(f"/eos/out/get/cue/{lst}/", handler)
    return out


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    hs: list = []
    c.on("/eos/out/color/hs", lambda m: hs.append(tuple(list(m.params)[:2])))

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)

    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Cue 99 / 950 Thru 99 / 999 # #")

    await cmd(f"{STRIPS} At Full #")
    await cmd(f"{STRIPS} Effect 917 #", pause=1.0)
    await cmd("Record Cue 99 / 950 Label Rainbow Strips #")
    await asyncio.sleep(0.6)

    chunks = await collect_cue(c, 99, 950)
    print("\ncue 99/950 chunks (looking for the fx chunk + effect number):")
    stored_fx = []
    for m in chunks:
        p = list(m.params)
        print("  ", m.address, p)
        if "/fx/" in m.address:
            # fx chunk args after [idx, uid] are the effect numbers
            stored_fx = [a for a in p[2:] if isinstance(a, (int, float)) and a >= 900]
    print(f"\n  effect numbers stored in the cue: {stored_fx}")

    print("\nclear, fire cue 99/950, then select a strip to watch it cycle")
    await cmd(f"{STRIPS} Effect Enter")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Go_To_Cue 99 / 950 #", pause=0.5)
    hs.clear()
    await cmd("Chan 21 #", pause=2.5)   # selecting makes color/hs stream
    distinct = len({(round(h), round(s)) for h, s in hs})
    print(f"  distinct hues on chan 21 after firing the cue: {distinct} "
          f"-> effect replays from the cue: {distinct > 2}")

    await cmd(f"{STRIPS} Effect Enter")
    await cmd("Delete Cue 99 / 950 Thru 99 / 999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
