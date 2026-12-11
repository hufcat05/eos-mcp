r"""Verify the 2026-07-10 manual-test failure mechanism: firing cue 99/1 from
Go_To_Cue Out produces NO color move (color params persist through Out, and
cue 1's stored color equals the persisted color), so a color TIME on cue 1 is
invisible no matter what it's set to.

Reads chan 21's hue via /eos/out/color/hs before and during the cue-1 fire.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_cue1_color_move
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99
LED = 21


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    hs: dict[str, tuple] = {}

    def on_hs(m) -> None:  # noqa: ANN001
        p = list(m.params)
        if len(p) >= 2:
            hs["last"] = (round(float(p[0]), 1), round(float(p[1]), 1))

    c.on("/eos/out/color/hs", on_hs)

    async def read_hue(tag: str) -> None:
        # bounce selection to force a re-stream of the target's color
        await c.newcmd("Chan 9997 #")
        await asyncio.sleep(0.3)
        hs.pop("last", None)
        await c.newcmd(f"Chan {LED} #")
        await asyncio.sleep(0.6)
        print(f"  {tag}: chan {LED} color_hs = {hs.get('last')}")

    await c.newcmd(f"Cue {LIST} / 1 Color Time 8 #")
    await asyncio.sleep(0.4)
    await c.newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.8)
    await read_hue("at Out (before firing cue 1)")

    await c.newcmd(f"Go_To_Cue {LIST} / 1 #")  # fire at cue time (up 5 default)
    await asyncio.sleep(1.0)
    await read_hue("1s into cue 1 (inside an 8s color time)")
    await asyncio.sleep(4.0)
    await read_hue("5s into cue 1")

    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.close()
    print("\nIf all three hues are identical, cue 1 contains NO color move "
          "from the parked state -> its color time can never be seen.")


if __name__ == "__main__":
    asyncio.run(main())
