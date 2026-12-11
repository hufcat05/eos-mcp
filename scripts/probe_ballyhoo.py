r"""Diagnose why a focus effect (Ballyhoo 909) moves pan but not tilt on the
MAC Auras. Applies it and measures the Pan vs Tilt value RANGE over time, with
and without a base pan/tilt position. Also dumps fx 909 + any skill-made
effects (950+). Cleans up its own applies.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_ballyhoo
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

MOVERS = "Chan 10 Thru 13"
_VAL = re.compile(r"\[\s*([\-\d.]+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    wheels: dict[str, list[float]] = {}

    def on_wheel(m) -> None:
        p = list(m.params)
        if len(p) >= 3:
            label = str(p[0]).split("[")[0].strip()
            try:
                val = float(p[2])
            except (TypeError, ValueError):
                return
            if label in ("Pan", "Tilt"):
                wheels.setdefault(label, []).append(val)

    c.on("/eos/out/active/wheel/", on_wheel)

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(pause)

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.2)

    async def measure(tag: str) -> None:
        wheels.clear()
        await c.send("/eos/newcmd", "Chan 10 #")  # select to stream wheels
        await asyncio.sleep(6.0)
        for axis in ("Pan", "Tilt"):
            vals = wheels.get(axis, [])
            if vals:
                rng = max(vals) - min(vals)
                print(f"  [{tag}] {axis}: {len(vals)} samples, "
                      f"range {min(vals):.1f}..{max(vals):.1f} (span {rng:.1f})")
            else:
                print(f"  [{tag}] {axis}: no samples (not moving / not streamed)")

    # dump fx 909 structure
    out: list = []
    c.on("/eos/out/get/fx/909", lambda m: out.append((m.address, list(m.params))))
    await c.send("/eos/get/fx/909"); await asyncio.sleep(0.5)
    c.off("/eos/out/get/fx/909", lambda m: None)
    print("\nfx 909 (Ballyhoo) chunks:")
    for a, p in out:
        print("   ", a, p)

    await key("live")
    print("\n--- A: Effect 909 with NO base pan/tilt ---")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"{MOVERS} At Full #")
    await cmd(f"{MOVERS} Effect 909 #", pause=0.5)
    await measure("no-base")
    await cmd(f"{MOVERS} Effect #")

    print("\n--- B: set base Pan 50 Tilt 50 FIRST, then Effect 909 ---")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"{MOVERS} At Full Pan 50 Tilt 50 #")
    await cmd(f"{MOVERS} Effect 909 #", pause=0.5)
    await measure("base-50/50")
    await cmd(f"{MOVERS} Effect #")

    # list skill-made effects (950+)
    print("\n--- effects 950+ (skill-made) ---")
    try:
        m = await c.query("/eos/get/fx/count", expect="/eos/out/get/fx/count", timeout=2.0)
        n = int(list(m.params)[0]) if m.params else 0
    except TimeoutError:
        n = 0
    found: list = []
    c.on("/eos/out/get/fx/", lambda mm: found.append((mm.address, list(mm.params))))
    for i in range(n):
        await c.send("/eos/get/fx/index", i); await asyncio.sleep(0.12)
    c.off("/eos/out/get/fx/", lambda mm: None)
    for a, p in found:
        if "/list/" in a and len(p) > 2 and float(re.search(r"/fx/([\d.]+)/", a).group(1)) >= 950:
            print(f"   {a}: num={p[0]} label={p[2]!r} type={p[3] if len(p)>3 else '?'}")

    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
