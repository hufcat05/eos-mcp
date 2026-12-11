r"""Probe: what clears the active-cue cache DURING the diagnostic's phase-1
operations? smoke_diagnose (2026-07-09) showed the connect dump warms the cache
to (99,2.0), but by the end of diagnose phase 1 it reads None again.

Discovery from the first (broken-setup) run: a channel SELECT triggers a
re-emission of the previous/active/pending cue block. Hypothesis under test:
that re-emission reflects the SENDING OSC USER's playback context — the MCP
talks as user 2 while the cue was fired by the console user, so user 2's
re-emission may say "no active cue" and clobber the truth.

This probe rebuilds the scene first (the earlier run hit an empty list 99 —
the smoke cleans up after itself), then replays phase 1's operations as
user 2, and finally selects a channel as the CONSOLE user for contrast.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue6
"""

from __future__ import annotations

import asyncio
import os
import time

from eos_mcp.eos_osc import EosClient

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99


async def main() -> None:
    # Board (console user, unprefixed commands) owns the state.
    board = EosClient(HOST, port=PORT, mode="1.0")
    await board.connect()
    await board.subscribe(True)

    async def b(s: str, pause: float = 0.4) -> None:
        await board.newcmd(s)
        await asyncio.sleep(pause)

    print("rebuilding scene (list 99) ...")
    await b("Go_To_Cue Out Time 0 #")
    await b(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await b("Chan 10 Thru 13 At Full #")
    await b(f"Record Cue {LIST} / 1 Label AllUp # #", 0.5)
    await b("Chan 10 At 30 #")
    await b(f"Record Cue {LIST} / 2 Label Move10 # #", 0.5)
    await b(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.6)
    print(f"board.active_cue = {board.active_cue}")

    # The MCP-alike client: OSC user 2, like the real server.
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    t0 = [time.monotonic()]

    def log(m) -> None:  # noqa: ANN001
        if "cue" in m.address:
            print(f"    +{time.monotonic() - t0[0]:6.3f}s  {m.address}  {list(m.params)!r}")

    c.on("/eos/out", log)

    async def step(name: str, coro=None, settle: float = 1.0) -> None:
        print(f"\n== {name}")
        t0[0] = time.monotonic()
        if coro is not None:
            await coro
        await asyncio.sleep(settle)
        print(f"    cache -> {c.active_cue}")

    await step("c (user 2) connect", c.connect(), settle=1.0)
    await step("c subscribe(True)", c.subscribe(True))
    await step("c newcmd 'Chan 9997 #' (as user 2)", c.newcmd("Chan 9997 #"))
    await step("c newcmd 'Chan 12 #' (as user 2)", c.newcmd("Chan 12 #"))
    await step("board selects 'Chan 11 #' (console user)", board.newcmd("Chan 11 #"))
    await step("board re-fires Go_To_Cue 99/2", board.newcmd(f"Go_To_Cue {LIST} / 2 Time 0 #"))
    await step("c newcmd 'Chan 12 #' after the re-fire", c.newcmd("Chan 12 #"))

    await c.close()
    await board.close()


if __name__ == "__main__":
    asyncio.run(main())
