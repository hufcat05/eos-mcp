r"""Phase 19 rule-5 probe (j): mark in the TEXTBOOK case — lit, dark, returns.

Every prior leg used a mover that was dark from the top of the show; no Mark
variant premarked. The classical marking case is different: the fixture is
LIT in cue 1, goes OUT in cue 2, and comes back somewhere NEW in cue 3 — the
premark should execute while it sits dark in cue 2. Mark on cue 3 (the
intensity-up cue, per the operand-order finding), playback via the product's
fire path.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19j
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

    print("-- build: mover LIT home (1) -> OUT (2) -> UP at new spot (3) --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
    await cmd(f"Chan {MOVER} Pan 0 Tilt 0 #")
    await cmd("Sneak 0 #", 1.0)
    await cmd("Chan 1 At Full #")
    await cmd(f"Chan {MOVER} At Full #")               # lit at home
    await cmd(f"Record Cue {LIST} / 1 # #")
    await cmd(f"Chan {MOVER} At 0 #")                  # goes dark
    await cmd(f"Record Cue {LIST} / 2 # #")
    await cmd(f"Chan {MOVER} At Full Pan 60 Tilt 40 #")  # returns, moved
    await cmd(f"Record Cue {LIST} / 3 # #")
    await cmd("Go_To_Cue Out Time 0 #", 1.0)
    await cmd("Sneak 0 #", 1.0)

    print("\n-- baseline: NO mark — cue 3 should visibly crawl --")
    await c.send(f"/eos/cue/{LIST}/1/fire"); await asyncio.sleep(6.0)
    await c.send(f"/eos/cue/{LIST}/2/fire"); await asyncio.sleep(6.0)
    await mover_state("baseline: dark in cue 2 (expect home 0/0)")
    await c.send(f"/eos/cue/{LIST}/3/fire"); await asyncio.sleep(1.0)
    await mover_state("baseline: during cue 3 fade (expect CRAWL: pan/tilt with intensity)")
    await asyncio.sleep(6.0)
    await cmd("Go_To_Cue Out Time 0 #", 1.0)

    print("\n-- marked: Cue 3 Mark — the move should happen dark, in cue 2 --")
    await cmd(f"Cue {LIST} / 3 Mark #", 1.0)
    await c.send(f"/eos/cue/{LIST}/1/fire"); await asyncio.sleep(6.0)
    await mover_state("marked: in cue 1 (lit at home)")
    await c.send(f"/eos/cue/{LIST}/2/fire"); await asyncio.sleep(1.5)
    await mover_state("marked: during/after cue 2 (expect pan/tilt MOVING or MOVED, dark)")
    await asyncio.sleep(5.0)
    await mover_state("marked: settled in cue 2 (expect dark AT 60/40)")
    await c.send(f"/eos/cue/{LIST}/3/fire"); await asyncio.sleep(1.0)
    await mover_state("marked: during cue 3 fade (expect intensity only)")
    await asyncio.sleep(5.0)

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
