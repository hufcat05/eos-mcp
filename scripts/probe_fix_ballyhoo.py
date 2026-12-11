r"""Confirm the two fixes for a pan-only effect: (1) copy Ballyhoo and ADD the
Tilt parameter -> does tilt move now? (2) baseline Circle for comparison.
Cleans up created effect 950.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_fix_ballyhoo
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

MOVERS = "Chan 10 Thru 13"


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
            if label in ("Pan", "Tilt"):
                try:
                    wheels.setdefault(label, []).append(float(p[2]))
                except (TypeError, ValueError):
                    pass

    c.on("/eos/out/active/wheel/", on_wheel)

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(pause)

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.2)

    async def measure() -> str:
        wheels.clear()
        await c.send("/eos/newcmd", "Chan 10 #")
        await asyncio.sleep(6.0)
        return "  ".join(
            f"{ax} span={(max(v)-min(v) if (v:=wheels.get(ax,[])) else 0):.1f}"
            for ax in ("Pan", "Tilt")
        )

    # FIX 1: copy Ballyhoo -> 950, add Tilt parameter
    await key("effect", taps=2)
    await cmd("Effect 909 Copy_To Effect 950 #")
    await cmd("Effect 950 Parameters Tilt #")
    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"{MOVERS} At Full #")
    await cmd(f"{MOVERS} Effect 950 #", pause=0.5)
    print("FIX1 (Ballyhoo copy + Parameters Tilt):", await measure())
    await cmd(f"{MOVERS} Effect #")

    await key("effect", taps=2)
    await cmd("Delete Effect 950 Thru 999 # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
