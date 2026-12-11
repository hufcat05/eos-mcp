r"""Discover Eos's TRACKING + cue-editing surface over OSC, to design the
tracking-aware programming/editing feature. Builds a tiny tracked sequence in
the sandbox (list 99), then probes:
  A. Can we READ a cue's per-channel content over OSC (direct query vs
     fire-and-read-live)?
  B. Does tracking behave as expected (a move in cue 2 leaves others tracking)?
  C. Do the editing commands work: Block, Cue Only, Update, take-a-chan-out?
Cleans up list 99.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_tracking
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
    c.on("/eos/out/active/chan", lambda m: chan_txt.__setitem__("t", str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, verify: bool = False) -> None:
        try:
            await c.newcmd(s, verify=verify)
        except EosCommandError as e:
            print(f"   REJECTED: {s} -> {e}")
            return
        await asyncio.sleep(0.35)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.2)

    async def level(ch: int) -> str:
        chan_txt["t"] = ""
        await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {ch} #"); await asyncio.sleep(0.45)
        m = _LVL.search(chan_txt["t"])
        return m.group(1) if m else "?"

    async def levels(label: str) -> None:
        out = {ch: await level(ch) for ch in (10, 11, 12, 13)}
        print(f"   {label}: {out}")

    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")

    print("\n=== build a tracked sequence in list 99 ===")
    await cmd("Chan 10 Thru 13 At Full #")
    await cmd("Record Cue 99 / 1 Label AllUp #", verify=True)
    await cmd("Chan 10 At 30 #")                       # a MOVE on chan 10 only
    await cmd("Record Cue 99 / 2 Label Move10 #", verify=True)

    print("\n=== B: does tracking work? (fire each, read live) ===")
    await cmd("Go_To_Cue 99 / 1 Time 0 #")
    await levels("cue 1 (expect all 100)")
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    await levels("cue 2 (expect 10=30, 11/12/13=100 TRACKED)")

    print("\n=== A: can we read cue CONTENT/levels directly over OSC? ===")
    dump: list = []
    c.on("/eos/out/get/cue/99/2", lambda m: dump.append((m.address, list(m.params))))
    await c.send("/eos/get/cue/99/2"); await asyncio.sleep(0.6)
    c.off("/eos/out/get/cue/99/2", lambda m: None)
    print("   cue 99/2 chunks (looking for any level/channel data):")
    for a, p in dump:
        print("    ", a, p[:8] if "list/0/" in a and "/0/list/0/" in a else p)
    # cue base chunk fields of interest: 16 mark, 17 block, 18 assert
    base = next((p for a, p in dump if a.endswith("/0/list/0/31")), None)
    if base:
        print(f"   base flags: mark={base[16]!r} block={base[17]!r} assert={base[18]!r}")

    print("\n=== C: editing commands — Block / Cue Only / Update / chan-out ===")
    await cmd("Cue 99 / 2 Block #", verify=True)
    dump.clear()
    c.on("/eos/out/get/cue/99/2", lambda m: dump.append((m.address, list(m.params))))
    await c.send("/eos/get/cue/99/2"); await asyncio.sleep(0.5)
    c.off("/eos/out/get/cue/99/2", lambda m: None)
    base = next((p for a, p in dump if a.endswith("/0/list/0/31")), None)
    print(f"   after Block: block flag = {base[17]!r}" if base else "   (no read)")
    await cmd("Cue 99 / 2 Unblock #", verify=True)

    print("   -- take chan 11 OUT of cue 2 with Cue Only --")
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    await cmd("Chan 11 At Out #")
    await cmd("Record Cue 99 / 2 Cue_Only #", verify=True)
    await cmd("Go_To_Cue 99 / 1 Time 0 #")
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    await levels("cue 2 after Chan 11 Out + Cue_Only (expect 11=0)")

    print("   -- Update: change chan 12 live, Update cue 2 --")
    await cmd("Chan 12 At 60 #")
    await cmd("Update Cue 99 / 2 #", verify=True)
    await cmd("Go_To_Cue 99 / 1 Time 0 #")
    await cmd("Go_To_Cue 99 / 2 Time 0 #")
    await levels("cue 2 after Update 12=60 (expect 12=60)")

    print("\ncleanup")
    await cmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
