r"""Phase 19 rule-5 probe (c): Record_Only vs OTHER-user manual data + sub bleed.

Decides record_sandbox_cue's default. Manual (red) data in Eos is per-user
(Phase 14), and the owner's standing directive is "record this scene" records
the live state AS-IS — desk changes are deliberate. If `Record_Only` from OSC
user 2 DROPS manual levels the designer set at the desk (user 1), then
record_only=True is NOT a safe default on a shared console.

Legs:
  1. cross-user: user-1 client (desk emulation, same mechanism as the Phase 14
     co-typing test) sets Chan 12 @ 40; user-2 client sets Chan 11 @ 50, then
     `Record_Only Cue 98/1 # #`. Fire 98/1 in isolation: is chan 12 in it?
  2. sub bleed: chan 13 @ 60 recorded into Sub 31, manual cleared, sub raised.
     user-2 manual chan 11 @ 50. Record_Only -> 96/1 vs Record -> 95/1.
     Fire each in isolation: chan 13 must be absent from 96/1, present in 95/1.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19c
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError
from eos_mcp.mcp_server import _sample_channel

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
SUB = 31


async def main() -> None:
    desk = EosClient(HOST, port=PORT, mode="1.0", user=1)   # the designer
    us = EosClient(HOST, port=PORT, mode="1.0", user=2)     # the MCP user
    await desk.connect()
    await us.connect()
    await us.subscribe(True)
    await us.go_live()

    async def cmd(client: EosClient, s: str, pause: float = 0.45) -> bool:
        who = "desk" if client is desk else "us  "
        try:
            await client.newcmd(s, verify=True)
            print(f"  [{who}] ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  [{who}] REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def level(chan: int) -> float:
        summary, _hs = await _sample_channel(us, chan, settle=0.5)
        intens = summary.get("Intens") or {}
        return float(intens.get("current", -1))

    print("-- setup --")
    await cmd(us, "Go_To_Cue Out Time 0 #")
    await cmd(us, f"Delete Sub {SUB} # #", 0.6)  # tolerate reject if absent
    for lst in (95, 96, 98):
        await cmd(us, f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)

    print("\n-- leg 1: cross-user manual --")
    await cmd(us, "Chan 11 At 50 #")
    await cmd(desk, "Chan 12 At 40 #")
    await cmd(us, "Record_Only Cue 98 / 1 # #", 0.6)
    await cmd(us, "Go_To_Cue Out Time 0 #", 0.8)
    await cmd(us, "Go_To_Cue 98 / 1 Time 0 #", 0.8)
    l11, l12 = await level(11), await level(12)
    print(f"    98/1 (Record_Only, user 2): chan11={l11:g} chan12={l12:g}")
    if l12 > 0:
        print("    -> captures OTHER users' manual too (desk-safe)")
    else:
        print("    -> DROPS the desk user's manual (record_only default is a hazard)")

    print("\n-- leg 2: sub bleed --")
    await cmd(us, "Go_To_Cue Out Time 0 #", 0.6)
    await cmd(us, "Chan 13 At 60 #")
    await cmd(us, f"Record Sub {SUB} # #", 0.6)
    await cmd(us, "Sneak 0 #", 0.8)           # clear the manual 13
    await cmd(us, f"Sub {SUB} At Full #", 0.8)  # 13 back on, sub-sourced
    print(f"    stage check: chan13={await level(13):g} (expect 60, from the sub)")
    await cmd(us, "Chan 11 At 50 #")
    await cmd(us, "Record_Only Cue 96 / 1 # #", 0.6)
    await cmd(us, "Record Cue 95 / 1 # #", 0.6)
    await cmd(us, f"Sub {SUB} At Out #", 0.6)
    await cmd(us, "Go_To_Cue Out Time 0 #", 0.8)
    await cmd(us, "Go_To_Cue 96 / 1 Time 0 #", 0.8)
    l11, l13 = await level(11), await level(13)
    print(f"    96/1 (Record_Only): chan11={l11:g} chan13={l13:g}"
          f"  -> {'NO sub bleed' if l13 == 0 else 'sub level captured'}")
    await cmd(us, "Go_To_Cue Out Time 0 #", 0.8)
    await cmd(us, "Go_To_Cue 95 / 1 Time 0 #", 0.8)
    l11, l13 = await level(11), await level(13)
    print(f"    95/1 (Record):      chan11={l11:g} chan13={l13:g}"
          f"  -> {'sub bled in (expected for Record)' if l13 > 0 else 'sub NOT captured'}")

    print("\ncleanup")
    await cmd(us, "Go_To_Cue Out Time 0 #", 0.6)
    await cmd(us, f"Delete Sub {SUB} # #", 0.6)
    for lst in (95, 96, 98):
        await cmd(us, f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)
    await desk.close()
    await us.close()


if __name__ == "__main__":
    asyncio.run(main())
