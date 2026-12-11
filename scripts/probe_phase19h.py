r"""Phase 19 rule-5 probe (h): the Mark flag goes on the INTENSITY-UP cue.

19f/19g proved flagging the DARK cue (cue 1) does not premark — even when it
owns the mover at zero. The reference form's operand order (`Cue 3 Mark Cue 1`
flags cue 3, the mover cue — probe_phase19) suggests Eos marking is "THIS
cue's moves happen earlier": the flag belongs on cue 2, the cue that brings
the mover up. Test both the bare flag (`Cue 2 Mark #`, console picks the
spot) and the explicit reference (`Cue 2 Mark Cue 1 #`).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19h
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError
from eos_mcp.mcp_server import _sample_channel

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99
MOVER = 10


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    async def cmd(s: str, pause: float = 0.6) -> bool:
        try:
            await c.newcmd(s, verify=True)
            print(f"  ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def mover_state(tag: str, settle: float = 1.5) -> None:
        summary, _hs = await _sample_channel(c, MOVER, settle=settle)
        intens = (summary.get("Intens") or {}).get("current")
        pan = summary.get("Pan") or {}
        tilt = summary.get("Tilt") or {}
        moving = [p for p, v in summary.items() if v.get("moving")]
        print(f"    [{tag}] intens={intens} pan={pan.get('current')} "
              f"tilt={tilt.get('current')} moving={moving}")

    async def build() -> None:
        await cmd("Go_To_Cue Out Time 0 #")
        await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
        await cmd(f"Chan {MOVER} Pan 0 Tilt 0 #")
        await cmd("Sneak 0 #", 1.0)
        await cmd("Chan 1 At Full #")
        await cmd(f"Chan {MOVER} At 0 #")
        await cmd(f"Record Cue {LIST} / 1 # #")
        await cmd(f"Chan {MOVER} At Full Pan 60 Tilt 40 #")
        await cmd(f"Record Cue {LIST} / 2 # #")
        await cmd("Go_To_Cue Out Time 0 #", 1.0)
        await cmd("Sneak 0 #", 1.0)

    async def play(tag: str) -> None:
        await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.3)
        await mover_state(f"{tag}: during cue 1")
        await asyncio.sleep(4.0)
        await mover_state(f"{tag}: after cue 1 settles")
        await cmd(f"Go_To_Cue {LIST} / 2 #", 0.2)
        await mover_state(f"{tag}: during cue 2 fade")
        await asyncio.sleep(4.0)

    print("-- leg A: bare flag on the INTENSITY-UP cue --")
    await build()
    await cmd(f"Cue {LIST} / 2 Mark #", 1.0)
    await play("A (Cue 2 Mark)")

    print("\n-- leg B: explicit reference `Cue 2 Mark Cue 1` --")
    await build()
    await cmd(f"Cue {LIST} / 2 Mark Cue {LIST} / 1 #", 1.0)
    await play("B (Cue 2 Mark Cue 1)")

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
