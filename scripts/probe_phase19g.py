r"""Phase 19 rule-5 probe (g): isolate the Nomad OSC wedge around Mark.

probe_phase19e and _19f both lost the console mid-run. 19f went quiet
IMMEDIATELY after `Cue 99/1 Mark #` on a scene where the mark premarks for
real (cue 1 owns the mover at zero; cue 2 moves it). The smoke set/cleared
Mark on a moverless cue many times without trouble. Hypothesis: a Mark that
actually creates a premark wedges this build's OSC service (output first,
then the TCP link).

Minimal repro with a PING between every step to see exactly where the
console goes quiet, and — if it survives — whether the premark then works
on playback.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19g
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

    async def alive(tag: str) -> bool:
        try:
            await c.ping()
            print(f"    ping OK   [{tag}]")
            return True
        except Exception as exc:
            print(f"    ping DEAD [{tag}]: {exc}")
            return False

    async def mover_state(tag: str) -> None:
        summary, _hs = await _sample_channel(c, MOVER, settle=1.5)
        intens = (summary.get("Intens") or {}).get("current")
        pan = summary.get("Pan") or {}
        tilt = summary.get("Tilt") or {}
        moving = [p for p, v in summary.items() if v.get("moving")]
        print(f"    [{tag}] intens={intens} pan={pan.get('current')} "
              f"tilt={tilt.get('current')} moving={moving}")

    print("-- build (same owned-zero scene as 19f) --")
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
    await alive("after build")

    print("\n-- the suspect step: Mark on a premarking cue --")
    await cmd(f"Cue {LIST} / 1 Mark #", 1.0)
    ok = await alive("1s after Mark")
    if ok:
        await asyncio.sleep(3.0)
        ok = await alive("4s after Mark")
    if not ok:
        print("    -> WEDGED at Mark. Waiting for the console to come back...")
        for i in range(12):
            await asyncio.sleep(5.0)
            try:
                await c.ensure_connected()
                if await alive(f"recovery try {i + 1}"):
                    ok = True
                    break
            except Exception as exc:
                print(f"    recovery try {i + 1}: {exc}")
    if not ok:
        print("ABORT: console did not come back — restart Nomad by hand.")
        return

    print("\n-- playback: does the premark work (post-wedge or not)? --")
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.3)
    await mover_state("during cue 1, marked")
    await asyncio.sleep(4.0)
    await mover_state("after cue 1 settles (expect dark AT 60/40 if premark works)")
    await cmd(f"Go_To_Cue {LIST} / 2 #", 0.2)
    await mover_state("during cue 2 fade (expect intensity only if premark works)")
    await asyncio.sleep(4.0)
    await alive("after playback")

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await alive("after cleanup")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
