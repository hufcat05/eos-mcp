r"""Phase 17 setup: build a small tracking sequence over OSC and LEAVE it in
place, so the manual test can polish it with update_cue via the skill.

Scratch cue list 94:
  94/1  Chan 5 @ Full           (the move)
  94/2  (tracks 94/1)           (downstream — proves track vs cue-only)
  94/3  (tracks 94/2)

Then in the session: tweak cue 1 live (e.g. Chan 5 At 50), call update_cue with
each scope, and fire cue 2 to see whether the change tracked forward.

    .\.venv\Scripts\python.exe -m scripts.setup_phase17

Env overrides: EOS_HOST, EOS_PORT.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 94


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=int(os.environ.get("EOS_PORT", "9000")), mode="1.0")
    await c.connect()
    print("connected; ping:", await c.ping(timeout=2.0))
    await c.go_live()

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(pause)

    print(f"building a 3-cue tracking sequence in scratch list {LIST} ...")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #", 0.4)
    await cmd("Chan 5 At Full #")
    await cmd(f"Record Cue {LIST} / 1 Label Base # #", 0.5)
    await cmd(f"Record Cue {LIST} / 2 Label Tracks # #", 0.5)
    await cmd(f"Record Cue {LIST} / 3 Label Tracks # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #", 0.3)
    await c.close()
    print(f"DONE. Cues {LIST}/1..3 built (chan 5 @ Full, 2 & 3 track). "
          "Now drive update_cue per docs/manual-tests/phase-17.md.")


if __name__ == "__main__":
    asyncio.run(main())
