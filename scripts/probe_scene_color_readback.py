r"""Confirm the scene's color actually lands on the fixtures (the phase-9
smoke read intensity fine but its color readback was empty — a readback bug,
not a tool bug). Here we set the sunset colors and read each fixture's color
wheels cleanly: select once, capture the whole wheel burst.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_scene_color_readback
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

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    wheels: dict[int, tuple[str, float]] = {}
    hs: dict[str, tuple[float, float]] = {}

    def on_wheel(msg) -> None:
        idx = int(msg.address.rsplit("/", 1)[-1])
        p = list(msg.params)
        if len(p) >= 3:
            wheels[idx] = (str(p[0]).strip(), float(p[2]))

    def on_hs(msg) -> None:
        p = list(msg.params)
        if len(p) >= 2:
            hs["v"] = (float(p[0]), float(p[1]))

    c.on("/eos/out/active/wheel/", on_wheel)
    c.on("/eos/out/color/hs", on_hs)

    async def apply_and_read(chan: int, hue: float) -> None:
        # Baseline at a contrasting hue so the target is a real change (Eos
        # only streams parameters that actually change).
        await c.send("/eos/newcmd", f"Chan {chan} Hue 200 Saturation 100 #")
        await asyncio.sleep(0.4)
        wheels.clear()
        hs.clear()
        await c.send("/eos/newcmd", f"Chan {chan} Hue {hue} Saturation 100 #")
        await asyncio.sleep(1.0)
        changed = {
            lbl: round(val)
            for lbl, val in wheels.values()
            if lbl in ("Red", "Green", "Blue", "White")
        }
        hsv = hs.get("v")
        hue_read = f"hue={hsv[0]:.1f} sat={hsv[1]:.1f}" if hsv else "hue=?"
        print(f"  chan {chan}: set Hue {hue} -> {hue_read}  changed wheels {changed}")
        await key("clear_cmd")

    await key("live")
    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.4)
    await c.send("/eos/newcmd", "Chan 5 + 10 + 21 At 85 #")
    await asyncio.sleep(0.3)

    print("\ncolor readback (amber target Hue 29.6; deep-orange target Hue 12):")
    await apply_and_read(5, 29.6)
    await apply_and_read(10, 29.6)
    await apply_and_read(21, 12)

    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
