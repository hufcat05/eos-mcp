r"""Phase 19 rule-5 probe (i): do marks execute under OSC-driven PLAYBACK?

19f/g/h: no Mark variant premarked when cues were played via `Go_To_Cue`
jumps. Last suspect: the playback path. Marks may only execute on a real
Go-style transition. Two legs, same owned-zero scene, mark on the
intensity-up cue (2):

  A) the product's own fire path: /eos/cue/<list>/<num>/fire for cue 1,
     wait through it, then fire cue 2 (this is what fire_sandbox_cue sends)
  B) /eos/key/go_0 with cue 2 pending after Go_To_Cue 1

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19i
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

    async def build_and_mark() -> None:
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
        await cmd(f"Cue {LIST} / 2 Mark #", 1.0)

    print("-- leg A: fire addresses (the product's playback path) --")
    await build_and_mark()
    await c.send(f"/eos/cue/{LIST}/1/fire")
    print(f"  sent /eos/cue/{LIST}/1/fire")
    await asyncio.sleep(1.0)
    await mover_state("A: during cue 1 (fired)")
    await asyncio.sleep(5.0)
    await mover_state("A: after cue 1 settles (expect dark AT 60/40 if marks fire)")
    await c.send(f"/eos/cue/{LIST}/2/fire")
    print(f"  sent /eos/cue/{LIST}/2/fire")
    await asyncio.sleep(1.0)
    await mover_state("A: during cue 2 fade (expect intensity only if marks fire)")
    await asyncio.sleep(5.0)

    print("\n-- leg B: Go_To_Cue 1 then the GO key --")
    await build_and_mark()
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 1.0)
    await mover_state("B: in cue 1 (cue 2 pending)")
    await c.press_key("go_0")
    print("  pressed go_0")
    await asyncio.sleep(1.0)
    await mover_state("B: during cue 2 fade after GO")
    await asyncio.sleep(5.0)
    await mover_state("B: cue 2 settled")

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
