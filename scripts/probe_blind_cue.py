r"""Disprove my own claim that you must FIRE a cue to read its contents. Try
BLIND: go to a cue in Blind and read its stored per-channel levels WITHOUT
changing the live stage. Also re-try direct cue-level OSC queries. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_blind_cue
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LVL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    chan_txt = {"t": ""}
    c.on("/eos/out/active/chan", lambda m: chan_txt.__setitem__("t", str(list(m.params)[0]) if m.params else ""))

    async def nc(s: str) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(0.3)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.04)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.25)

    async def level(ch: int) -> str:
        chan_txt["t"] = ""
        await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {ch} #"); await asyncio.sleep(0.45)
        m = _LVL.search(chan_txt["t"])
        return m.group(1) if m else "?"

    async def read4(label: str) -> dict:
        out = {ch: await level(ch) for ch in (10, 11, 12, 13)}
        print(f"   {label}: {out}")
        return out

    # build a tracked sequence: cue1 all full, cue2 = move chan10 to 30
    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await nc("Chan 10 Thru 13 At Full #")
    await nc("Record Cue 99 / 1 #")
    await nc("Chan 10 At 30 #")
    await nc("Record Cue 99 / 2 #")

    # set a DISTINCT live look so we can tell if reading a cue disturbs the stage
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Chan 10 Thru 13 At 7 #")
    print("\nLIVE stage set to 7 on chans 10-13.")
    await read4("live now")

    print("\n=== read cue 99/2 in BLIND (should NOT change the stage) ===")
    await key("blind")
    await nc("Cue 99 / 2 #")
    blind2 = await read4("BLIND cue 2 (expect 10=30, 11/12/13=100 tracked)")
    await nc("Cue 99 / 1 #")
    await read4("BLIND cue 1 (expect all 100)")

    print("\n=== back to LIVE — was the stage disturbed? ===")
    await key("live")
    live_after = await read4("live after blind read (expect still 7 — UNCHANGED)")

    print("\n=== verdict ===")
    cue_readable = blind2.get(10) == "30" and blind2.get(11) == "100"
    nondestructive = all(v == "7" for v in live_after.values())
    print(f"  cue content readable in Blind: {cue_readable}")
    print(f"  live stage left untouched:     {nondestructive}")
    print(f"  -> CAN read a cue without firing it: {cue_readable and nondestructive}")

    # bonus: does blind show TRACKED vs MOVE? dump the active/chan text in blind
    await key("blind")
    await nc("Cue 99 / 2 #")
    await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.2)
    await c.send("/eos/newcmd", "Chan 11 #"); await asyncio.sleep(0.4)
    print(f"\n  blind active/chan text for a TRACKED chan 11: {chan_txt['t']!r}")
    await c.send("/eos/newcmd", "Chan 10 #"); await asyncio.sleep(0.4)
    print(f"  blind active/chan text for a MOVE chan 10:    {chan_txt['t']!r}")

    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
