r"""Adversarially verify two big agent claims before acting on them:
  (Agent2 H2) ShowLoader uses a fixed expected=4 chunk count; if a dimmer
     sends fewer chunks, EVERY such index pays the full per-index timeout ->
     catastrophic load latency. Check how many chunks a dimmer vs a mover
     actually sends, and time a real live load.
  (Agent3 H3) inspect_channels color_hs only streams on CHANGE, so a static
     look may report color_hs=null even when color is right; check whether the
     Hue/Saturation WHEELS still give the color in params on a static look.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_review_verify
"""

from __future__ import annotations

import asyncio
import os
import time

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import ShowLoader


async def chunk_count(c: EosClient, chan: int) -> list[str]:
    addrs: list[str] = []
    c.on(f"/eos/out/get/patch/{chan}/1", lambda m: addrs.append(m.address))
    await c.send(f"/eos/get/patch/{chan}/1")
    await asyncio.sleep(0.8)
    c.off(f"/eos/out/get/patch/{chan}/1", lambda m: None)
    return [a.split("/")[-3] if "/list/" in a else a for a in addrs]


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    print("\n=== Agent2 H2: chunks per patch index (dimmer vs mover) ===")
    for ch in (1, 2, 5, 10):
        full: list = []
        c.on(f"/eos/out/get/patch/{ch}/1", lambda m, _f=full: _f.append(m.address))
        await c.send(f"/eos/get/patch/{ch}/1")
        await asyncio.sleep(0.7)
        c.off(f"/eos/out/get/patch/{ch}/1", lambda m: None)
        kinds = [a.replace(f"/eos/out/get/patch/{ch}/1", "").split("/list/")[0] or "/base" for a in full]
        print(f"  chan {ch}: {len(full)} chunks -> {kinds}")

    print("\n=== time a full live load_show ===")
    t0 = time.monotonic()
    loader = ShowLoader(c)
    show = await loader.load_live()
    dt = time.monotonic() - t0
    print(f"  load_live: {len(show.channels)} ch, {len(show.groups)} grp, "
          f"{len(show.palettes)} pal, {len(show.effects)} fx in {dt:.1f}s")

    print("\n=== Agent3 H3: static-look color via wheels vs color/hs ===")
    async def key(k):
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.2)
    await key("live")
    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #"); await asyncio.sleep(0.3)
    await c.send("/eos/newcmd", "Chan 10 At Full #"); await asyncio.sleep(0.2)
    await c.send("/eos/newcmd", "Chan 10 Hue 29.6 Saturation 100 #"); await asyncio.sleep(0.8)
    # now it's a STATIC look; select fresh and see what streams
    wheels: dict[str, float] = {}
    hs: dict[str, float] = {}
    c.on("/eos/out/active/wheel/", lambda m: wheels.__setitem__(str(list(m.params)[0]).split("[")[0].strip(), float(list(m.params)[2])) if len(list(m.params))>=3 else None)
    c.on("/eos/out/color/hs", lambda m: (hs.__setitem__("hue", float(list(m.params)[0])), hs.__setitem__("sat", float(list(m.params)[1]))) if len(list(m.params))>=2 else None)
    await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.25)
    await c.send("/eos/newcmd", "Chan 10 #"); await asyncio.sleep(1.2)
    color_wheels = {k: v for k, v in wheels.items() if k in ("Hue", "Saturation", "Red", "Green", "Blue")}
    print(f"  static look -> wheels color: {color_wheels}")
    print(f"  static look -> color/hs stream: {hs or '(empty - did NOT stream on selection)'}")

    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #"); await asyncio.sleep(0.3)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
