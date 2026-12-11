r"""Phase 19 rule-5 probe (e): what a Mark FLAG actually does on playback.

The flag is verified (arg 16 toggle) — this probes the SEMANTIC the manual
test will promise: cue 1 carries the mark flag, cue 2 lights a mover at a
new position. Expectation (standard Eos marking): firing cue 1 pre-positions
the mover WHILE DARK (pan/tilt move at 0 intensity), and the cue-2 fade is
then intensity-only (no visible crawl). Baseline run without the mark first:
the crawl must be visible during cue 2, or the test scene proves nothing.

Rig: mover on chan 10 (Mac Aura on the current test theater), dimmer chan 1.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19e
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

    async def mover_state(tag: str, settle: float = 2.0) -> None:
        summary, _hs = await _sample_channel(c, MOVER, settle=settle)
        intens = (summary.get("Intens") or {}).get("current")
        pan = summary.get("Pan") or {}
        tilt = summary.get("Tilt") or {}
        moving = [p for p, v in summary.items() if v.get("moving")]
        print(f"    [{tag}] intens={intens} pan={pan.get('current')} "
              f"tilt={tilt.get('current')} moving={moving}")

    print("-- build: cue 1 dimmer-only, cue 2 mover lit at a NEW position --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    # park the mover at home, dark
    await cmd(f"Chan {MOVER} Pan 0 Tilt 0 #")
    await cmd("Sneak 0 #", 1.0)
    await cmd("Chan 1 At Full #")
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd(f"Chan {MOVER} At Full Pan 60 Tilt 40 #")
    await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #", 1.0)
    await cmd("Sneak 0 #", 1.0)  # nothing manual left

    print("\n-- baseline (NO mark): the crawl should be visible in cue 2 --")
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 1.0)
    await mover_state("during cue 1, unmarked (expect dark, home, still)")
    await cmd(f"Go_To_Cue {LIST} / 2 #", 0.2)  # default fade so the move is visible
    await mover_state("during cue 2 fade, unmarked (expect pan/tilt MOVING with intensity)")
    await asyncio.sleep(6.0)
    await cmd("Go_To_Cue Out Time 0 #", 1.0)

    print("\n-- marked: flag cue 1, expect the move to happen there, dark --")
    await cmd(f"Cue {LIST} / 1 Mark #", 0.6)
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.3)
    await mover_state("during cue 1, marked (expect pan/tilt MOVING at intensity 0)")
    await asyncio.sleep(5.0)
    await mover_state("after cue 1 settles (expect dark AT 60/40)")
    await cmd(f"Go_To_Cue {LIST} / 2 #", 0.2)
    await mover_state("during cue 2 fade, marked (expect intensity rising, pan/tilt STILL)")

    print("\ncleanup")
    await asyncio.sleep(4.0)
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
