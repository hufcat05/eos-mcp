r"""Verify the effect WORKFLOW over OSC: apply a built-in effect (917 Rainbow
RGB) to the strips, confirm it runs (color cycles), record it into a sandbox
cue, and confirm the cue stores the effect so firing replays it.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effects2
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

STRIPS = "Chan 21 Thru 23"
RAINBOW = 917


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    hs: list[tuple[float, float]] = []
    c.on("/eos/out/color/hs", lambda m: hs.append(tuple(list(m.params)[:2])))

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)

    await c.send("/eos/key/clear_cmdline", 1.0); await asyncio.sleep(0.05)
    await c.send("/eos/key/clear_cmdline", 0.0); await asyncio.sleep(0.1)
    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Cue 99 / 950 Thru 99 / 999 # #")

    print(f"\napply effect {RAINBOW} (Rainbow RGB) to the strips at full")
    await cmd(f"{STRIPS} At Full #")
    hs.clear()
    await cmd(f"{STRIPS} Effect {RAINBOW} #", pause=2.5)
    distinct = len({(round(h, 0), round(s, 0)) for h, s in hs})
    print(f"  color/hs samples while running: {len(hs)}, distinct hues: {distinct}")
    print(f"  -> effect IS RUNNING: {distinct > 2}")

    print("\nrecord it into sandbox cue 99/950, then clear live + fire it")
    await cmd("Record Cue 99 / 950 Label Rainbow Strips #")
    await asyncio.sleep(0.5)

    # read the cue's fx chunk to confirm it stored the effect
    collected: list = []
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def handler(m) -> None:
        if m.address.endswith("/count"):
            return
        collected.append(m)
        if len(collected) >= 4 and not done.done():
            done.set_result(None)

    c.on("/eos/out/get/cue/99/", handler)
    # find index of cue 950
    await c.send("/eos/get/cue/99/count")
    await asyncio.sleep(0.2)
    for i in range(40):
        collected.clear()
        if done.done():
            break
        await c.send("/eos/get/cue/99/index", i)
        await asyncio.sleep(0.2)
        if any("/950/" in m.address for m in collected):
            print("\n  cue 99/950 chunks:")
            for m in collected:
                if "/950/" in m.address:
                    print("   ", m.address, list(m.params))
            break
    c.off("/eos/out/get/cue/99/", handler)

    print("\nfire cue 99/950 and watch color cycle again")
    await cmd("Go_To_Cue Out Time 0 #")
    hs.clear()
    await cmd("Go_To_Cue 99 / 950 #", pause=2.5)
    distinct2 = len({(round(h, 0), round(s, 0)) for h, s in hs})
    print(f"  distinct hues after firing the cue: {distinct2} -> replays: {distinct2 > 2}")

    # cleanup
    await cmd(f"{STRIPS} Effect Enter")
    await cmd("Delete Cue 99 / 950 Thru 99 / 999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
