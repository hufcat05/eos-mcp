r"""Probe the ACTIVE-CUE stream over OSC, for the "why is this light on?"
diagnostic (tracking-origin trace). We already know how to read a live level
and how to walk cues (Go_To_Cue N Time 0); the one thing never verified is:

  * What address + params does Eos stream to tell us WHICH cue is currently
    live? (plan assumes `/eos/out/active/cue/<list>/<num>`) — capture the exact
    format so the reader parses it correctly.

Method: build the canonical tracked sequence in the sandbox (list 99) — chan
10-13 @ Full in cue 1, chan 10 moved to 30 in cue 2 (so 11/12/13 TRACK at 100)
— then Go_To_Cue each and dump every `/eos/out/active/cue*` message. Also
re-confirms the backward-walk trace mechanic end to end (the diagnostic's core).
Cleans up list 99 and blacks out.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient, EosCommandError

_LVL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    chan_txt = {"t": ""}
    c.on(
        "/eos/out/active/chan",
        lambda m: chan_txt.__setitem__("t", str(list(m.params)[0]) if m.params else ""),
    )
    # Capture EVERYTHING under /eos/out/active/cue* so we see the real format.
    active_cue: list[tuple[str, list]] = []
    c.on("/eos/out/active/cue", lambda m: active_cue.append((m.address, list(m.params))))
    # Some builds also report the pending/next cue — capture that too, harmless.
    c.on("/eos/out/pending/cue", lambda m: active_cue.append((m.address, list(m.params))))

    async def cmd(s: str, verify: bool = False) -> None:
        try:
            await c.newcmd(s, verify=verify)
        except EosCommandError as e:
            print(f"   REJECTED: {s} -> {e}")
            return
        await asyncio.sleep(0.35)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    async def level(ch: int) -> str:
        chan_txt["t"] = ""
        await c.send("/eos/newcmd", "Chan 9997 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {ch} #")
        await asyncio.sleep(0.45)
        m = _LVL.search(chan_txt["t"])
        return m.group(1) if m else "?"

    async def show_active(label: str) -> None:
        # Give the console a beat to emit the active-cue push after a Go_To_Cue.
        await asyncio.sleep(0.4)
        print(f"   [{label}] active-cue messages seen:")
        for a, p in active_cue:
            print("     ", a, p)
        active_cue.clear()

    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")

    print("\n=== build a tracked sequence in list 99 ===")
    await cmd("Chan 10 Thru 13 At Full #")
    await cmd("Record Cue 99 / 1 Label AllUp #", verify=True)
    await cmd("Chan 10 At 30 #")  # a MOVE on chan 10 only
    await cmd("Record Cue 99 / 2 Label Move10 #", verify=True)

    print("\n=== active-cue format on Go_To_Cue ===")
    active_cue.clear()
    await cmd("Go_To_Cue 99 / 1 Time 0 #")
    await show_active("after Go_To_Cue 99/1")
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    await show_active("after Go_To_Cue 99/2")

    print("\n=== confirm the backward-walk trace mechanic (chan 12 tracks) ===")
    # At cue 2, chan 12 is 100 (tracked from cue 1). Walking back:
    #   cue 2 -> 12=100, cue 1 -> 12=100  => origin is cue 1 (first appearance).
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    print(f"   cue 2: chan 12 = {await level(12)} (expect 100, TRACKED)")
    await cmd("Go_To_Cue 99 / 1 Time 0 #")
    print(f"   cue 1: chan 12 = {await level(12)} (expect 100, ORIGIN)")

    print("\ncleanup")
    await cmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
