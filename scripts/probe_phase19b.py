r"""Phase 19 rule-5 probe (b): Record_Only manual-only capture, deconfounded.

probe_phase19 fired the Record_Only'd cue INSIDE list 99, where cue 1's
tracked state pollutes playback — chan 10 reading 100 there says nothing
about what cue 2 CONTAINS. Here each record lands as the FIRST cue of its
own empty list (98 = Record_Only, 97 = Record), so firing it shows exactly
the recorded content.

Stage under record: chan 10 @ Full sourced from CUE 99/1 playback,
chan 11 @ 50 MANUAL. Expectation if Record_Only is manual-only for cues:
98/1 contains only chan 11; 97/1 contains both.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19b
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError
from eos_mcp.mcp_server import _sample_channel

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    async def cmd(s: str, pause: float = 0.45) -> bool:
        try:
            await c.newcmd(s, verify=True)
            print(f"  ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def level(chan: int) -> float:
        summary, _hs = await _sample_channel(c, chan, settle=0.5)
        intens = summary.get("Intens") or {}
        return float(intens.get("current", -1))

    print("-- setup --")
    await cmd("Go_To_Cue Out Time 0 #")
    for lst in (97, 98, 99):
        await cmd(f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)
    await cmd("Chan 10 At Full #")
    await cmd("Record Cue 99 / 1 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #", 0.6)

    print("\n-- stage: chan 10 from CUE playback, chan 11 MANUAL --")
    await cmd("Go_To_Cue 99 / 1 Time 0 #", 0.8)
    await cmd("Chan 11 At 50 #")
    await cmd("Record_Only Cue 98 / 1 # #", 0.6)
    await cmd("Record Cue 97 / 1 # #", 0.6)

    print("\n-- fire each in its OWN list (no tracking possible) --")
    await cmd("Go_To_Cue Out Time 0 #", 0.8)
    await cmd("Go_To_Cue 98 / 1 Time 0 #", 0.8)
    l10, l11 = await level(10), await level(11)
    verdict = "manual-only CONFIRMED" if l10 == 0 and l11 > 0 else "NOT manual-only"
    print(f"    98/1 (Record_Only): chan10={l10:g} chan11={l11:g}  -> {verdict}")

    await cmd("Go_To_Cue Out Time 0 #", 0.8)
    await cmd("Go_To_Cue 97 / 1 Time 0 #", 0.8)
    l10, l11 = await level(10), await level(11)
    verdict = "full-stage CONFIRMED" if l10 > 0 and l11 > 0 else "UNEXPECTED"
    print(f"    97/1 (Record):      chan10={l10:g} chan11={l11:g}  -> {verdict}")

    print("\ncleanup")
    await cmd("Go_To_Cue Out Time 0 #", 0.6)
    for lst in (97, 98, 99):
        await cmd(f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
