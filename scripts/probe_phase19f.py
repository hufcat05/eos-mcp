r"""Phase 19 rule-5 probe (f): WHEN does a Mark flag actually premark?

probe_phase19e: flagging cue 1 did NOT premark cue 2's mover moves — the
mover crawled in cue 2 exactly as unmarked. In that scene cue 1 held NO data
for the mover (never touched at record time). Hypothesis under test: the
marked cue must OWN the fixture at zero (stored intensity 0) for the mark to
have something to premark.

Scene: cue 1 records the mover explicitly At 0 (manual zero -> stored data),
dimmer 1 Full. Cue 2 mover Full at Pan 60/Tilt 40. Also reads BOTH cues'
GET chunks after marking (does the referenced cue gain a flag, e.g. 'R'?).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19f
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

    async def cue_arg16(n: float) -> object:
        got: list = []
        prefix = f"/eos/out/get/cue/{LIST}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{LIST}/{n:g}/0")
            await asyncio.sleep(0.9)
        finally:
            c.off(prefix, got.append)
        for m in got:
            if "/fx/" not in m.address and "/links/" not in m.address \
                    and "/actions/" not in m.address:
                p = list(m.params)
                return p[16] if len(p) > 16 else "<short>"
        return "<no base>"

    async def mover_state(tag: str, settle: float = 2.0) -> None:
        summary, _hs = await _sample_channel(c, MOVER, settle=settle)
        intens = (summary.get("Intens") or {}).get("current")
        pan = summary.get("Pan") or {}
        tilt = summary.get("Tilt") or {}
        moving = [p for p, v in summary.items() if v.get("moving")]
        print(f"    [{tag}] intens={intens} pan={pan.get('current')} "
              f"tilt={tilt.get('current')} moving={moving}")

    print("-- build: cue 1 OWNS the mover at zero --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd(f"Chan {MOVER} Pan 0 Tilt 0 #")
    await cmd("Sneak 0 #", 1.0)
    await cmd("Chan 1 At Full #")
    await cmd(f"Chan {MOVER} At 0 #")          # manual ZERO -> stored data
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd(f"Chan {MOVER} At Full Pan 60 Tilt 40 #")
    await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #", 1.0)
    await cmd("Sneak 0 #", 1.0)

    print("\n-- mark cue 1, read both cues' arg 16 --")
    await cmd(f"Cue {LIST} / 1 Mark #", 0.6)
    print(f"    cue 1 arg16: {await cue_arg16(1)!r}")
    print(f"    cue 2 arg16: {await cue_arg16(2)!r}")

    print("\n-- playback: does cue 1 premark now? --")
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.3)
    await mover_state("during cue 1, marked+owned-zero (expect pan/tilt MOVING dark)")
    await asyncio.sleep(4.0)
    await mover_state("after cue 1 settles (expect dark AT 60/40)")
    await cmd(f"Go_To_Cue {LIST} / 2 #", 0.2)
    await mover_state("during cue 2 fade (expect intensity only)")
    await asyncio.sleep(4.0)

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
