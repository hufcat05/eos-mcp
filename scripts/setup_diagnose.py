r"""Set up a tracked scene for the "why is this light on?" diagnostic manual
test, then PARK playback where a channel is lit purely by tracking — so the
owner can ask a fresh skill session "why is this light on?" and get a real
answer.

Builds in sandbox list 99:
  * cue 99/1  — chans 10-13 @ Full  ("everything up")
  * cue 99/2  — chan 10 to 30       (only 10 MOVES; 11/12/13 TRACK at Full)

Then goes to cue 99/2 and leaves it there. Channel 12 (and 11, 13) is now lit at
Full even though cue 2 never set it — the tracking case the diagnostic explains.
Channel 10 is a control: it was SET in cue 2, so it is NOT tracking.

Usage: .\.venv\Scripts\python.exe -m scripts.setup_diagnose
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 99


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    await c.subscribe(True)

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(pause)

    await c.go_live()
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)

    # Record and Label are SEPARATE commands: an inline `Record ... Label X # #`
    # swallows the first `#` into the label (stored as "X #").
    await cmd("Chan 10 Thru 13 At Full #")
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd(f"Cue {LIST} / 1 Label AllUp #")
    await cmd("Chan 10 At 30 #")
    await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await cmd(f"Cue {LIST} / 2 Label Move10 #")

    # Park on cue 2 — chan 12 is lit at Full purely by tracking from cue 1.
    await cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.6)

    print(
        "Ready. Playback is on cue 99/2.\n"
        "  chan 12 (and 11, 13) = Full — LIT BY TRACKING from cue 99/1.\n"
        "  chan 10 = 30 — set in cue 99/2 (control: NOT tracking).\n"
        "Ask a skill session: \"why is channel 12 on?\"\n"
        "Cleanup later: raw_command \"Delete Cue 99 / 1 Thru 99 / 9999 # #\" "
        "then \"Go_To_Cue Out Time 0 #\"."
    )
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
