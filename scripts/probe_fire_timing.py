r"""Which fire path plays a cue back at its RECORDED time?

Hypothesis: `Go_To_Cue <l>/<n> #` uses the console's Go-To-Cue Setup time
(default 5s), NOT the cue's stored time — so previews ignore cue timing.

Cue 99/1 is recorded with stored up = 1s. Each fire path is measured by a
CHECKPOINT read ~2s after firing (re-select chan 1 and read its level):
  - a 1s fade reads ~100 at the checkpoint
  - a 5s Go-To-Cue-default fade reads ~40-60
Paths:
  A. Go_To_Cue 99 / 1 #              (current fire_sandbox_cue path)
  B. Go_To_Cue 99 / 1 Time 1 #       (explicit time from the stored value)
  C. /eos/cue/99/1/fire              (the OSC fire address)

Usage: .\.venv\Scripts\python.exe -m scripts.probe_fire_timing
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    c = EosClient(os.environ.get("EOS_HOST", "127.0.0.1"), port=9000, mode="1.0", user=2)
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    last: dict[str, str] = {"v": ""}

    def on_chan(m) -> None:
        p = list(m.params)
        if p:
            mt = _LEVEL.search(str(p[0]))
            if mt:
                last["v"] = mt.group(1)

    c.on("/eos/out/active/chan", on_chan)

    async def read_level() -> str:
        last["v"] = ""
        await c.newcmd("Chan 999 #")
        await asyncio.sleep(0.2)
        await c.newcmd("Chan 1 #")
        await asyncio.sleep(0.35)
        return last["v"] or "?"

    async def setup_cue() -> None:
        await c.newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
        await asyncio.sleep(0.4)
        await c.newcmd("Go_To_Cue Out Time 0 #")
        await asyncio.sleep(0.4)
        await c.newcmd("Chan 1 Thru 4 At Full #")
        await asyncio.sleep(0.3)
        await c.newcmd("Record Cue 99 / 1 # #")
        await asyncio.sleep(0.5)
        await c.newcmd("Cue 99 / 1 Time 1 #")
        await asyncio.sleep(0.3)

    async def measure(tag: str, fire) -> None:
        await c.newcmd("Go_To_Cue Out Time 0 #")
        await asyncio.sleep(0.6)
        await fire()
        await asyncio.sleep(1.45)  # checkpoint lands ~2.0s in (read takes ~0.55s)
        at2 = await read_level()
        await asyncio.sleep(4.0)  # by ~6s even a 5s fade is done
        at6 = await read_level()
        verdict = (
            "CUE TIME (1s)" if at2 in ("100", "FL", "Full")
            else f"SLOW fade (level {at2} at ~2s)"
        )
        print(f"  {tag}: level@2s={at2} level@6s={at6} -> {verdict}")

    await setup_cue()
    print("\nA. Go_To_Cue 99 / 1 #  (current preview path)")
    await measure("A", lambda: c.newcmd("Go_To_Cue 99 / 1 #"))
    print("\nB. Go_To_Cue 99 / 1 Time 1 #  (explicit stored-up time)")
    await measure("B", lambda: c.newcmd("Go_To_Cue 99 / 1 Time 1 #"))
    print("\nC. /eos/cue/99/1/fire")

    async def fire_addr() -> None:
        await c.send("/eos/cue/99/1/fire")

    await measure("C", fire_addr)

    print("\ncleanup")
    await c.newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.3)
    await c.newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
