r"""Phase 19 rule-5 probe (d): sub-bleed leg re-run with settled, repeated reads.

probe_phase19c leg 2 read chan13=11.2 in the Record_Only'd cue — neither
0 (excluded) nor 60 (captured), i.e. probably a mid-fade transient, not
truth. Same scenario, but every read waits 2s after the fire and samples
TWICE; a stable pair is the answer, a changing pair means we're still
watching a fade.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19d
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

    async def level2(chan: int) -> tuple[float, float]:
        out = []
        for _ in range(2):
            summary, _hs = await _sample_channel(c, chan, settle=0.5)
            out.append(float((summary.get("Intens") or {}).get("current", -1)))
            await asyncio.sleep(0.5)
        return out[0], out[1]

    print("-- setup --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Sub {SUB} # #", 0.6)
    for lst in (95, 96):
        await cmd(f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)

    print("\n-- build: chan 13 sub-sourced, chan 11 manual --")
    await cmd("Chan 13 At 60 #")
    await cmd(f"Record Sub {SUB} # #", 0.6)
    await cmd("Sneak 0 #", 1.2)
    await cmd(f"Sub {SUB} At Full #", 1.2)
    a, b = await level2(13)
    print(f"    stage: chan13={a:g}/{b:g} (expect stable 60, sub-sourced)")
    await cmd("Chan 11 At 50 #")
    await cmd("Record_Only Cue 96 / 1 # #", 0.6)
    await cmd("Record Cue 95 / 1 # #", 0.6)
    await cmd(f"Sub {SUB} At Out #", 1.0)
    await cmd("Go_To_Cue Out Time 0 #", 1.0)
    a, b = await level2(13)
    print(f"    after sub out + GTQ Out: chan13={a:g}/{b:g} (expect stable 0)")

    print("\n-- fire each cue in isolation, settled reads --")
    await cmd("Go_To_Cue 96 / 1 Time 0 #", 2.0)
    a11, b11 = await level2(11)
    a13, b13 = await level2(13)
    print(f"    96/1 (Record_Only): chan11={a11:g}/{b11:g} chan13={a13:g}/{b13:g}")
    stable = a13 == b13
    print(f"    -> chan13 {'STABLE' if stable else 'STILL MOVING'}; "
          f"{'NO sub bleed' if stable and a13 == 0 else 'sub captured' if stable else 'inconclusive'}")

    await cmd("Go_To_Cue Out Time 0 #", 1.0)
    await cmd("Go_To_Cue 95 / 1 Time 0 #", 2.0)
    a11, b11 = await level2(11)
    a13, b13 = await level2(13)
    print(f"    95/1 (Record):      chan11={a11:g}/{b11:g} chan13={a13:g}/{b13:g}")

    print("\ncleanup")
    await cmd("Go_To_Cue Out Time 0 #", 0.6)
    await cmd(f"Delete Sub {SUB} # #", 0.6)
    for lst in (95, 96):
        await cmd(f"Delete Cue {lst} / 1 Thru {lst} / 9999 # #", 0.6)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
