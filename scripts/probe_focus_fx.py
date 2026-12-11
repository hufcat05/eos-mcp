r"""Which built-in focus effects actually move BOTH pan and tilt on the MAC
Auras? Measures pan/tilt range for Circle/Figure8/Spiral/Ballyhoo. Also checks
whether tilt moves at all via a manual command (rules out a dead tilt param).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_focus_fx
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

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.2)

    async def measure(secs: float = 5.0) -> str:
        wheels.clear()
        await c.send("/eos/newcmd", "Chan 10 #")
        await asyncio.sleep(secs)
        bits = []
        for axis in ("Pan", "Tilt"):
            vals = wheels.get(axis, [])
            span = (max(vals) - min(vals)) if vals else 0.0
            bits.append(f"{axis} span={span:.1f}")
        return "  ".join(bits)

    await key("live")
    # sanity: can tilt move at all via a manual command?
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"{MOVERS} At Full Pan 20 Tilt 20 #")
    await cmd(f"{MOVERS} Pan 80 Tilt 80 #")
    print("manual tilt test:", await measure(1.5), "(expect both spans > 0)")

    for num, name in ((901, "Circle"), (903, "Figure 8"), (906, "Spiral"), (909, "Ballyhoo")):
        await cmd("Go_To_Cue Out Time 0 #")
        await cmd(f"{MOVERS} At Full #")
        await cmd(f"{MOVERS} Effect {num} #", pause=0.5)
        print(f"effect {num} {name:10s}: {await measure(6.0)}")
        await cmd(f"{MOVERS} Effect #")

    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
