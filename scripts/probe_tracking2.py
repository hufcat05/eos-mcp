r"""Nail the remaining tracking-edit syntax over OSC: Cue Only (non-rippling
record), Track (rippling), and Unblock. Tries command keywords and key
presses. Cleans up list 99.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_tracking2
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
    sks: dict[int, str] = {}
    c.on("/eos/out/active/chan", lambda m: chan_txt.__setitem__("t", str(list(m.params)[0]) if m.params else ""))
    c.on("/eos/out/softkey/", lambda m: sks.__setitem__(int(m.address.rsplit("/", 1)[-1]), str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, verify: bool = True) -> bool:
        try:
            await c.newcmd(s, verify=verify)
            await asyncio.sleep(0.3)
            return True
        except EosCommandError as e:
            print(f"   REJECTED: {s}  ({str(e).split('Error')[-1].strip()[:40]})")
            return False

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.2)

    async def level(ch: int) -> str:
        chan_txt["t"] = ""
        await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {ch} #"); await asyncio.sleep(0.45)
        m = _LVL.search(chan_txt["t"])
        return m.group(1) if m else "?"

    await key("live")
    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.newcmd("Chan 10 Thru 13 At Full #")
    await c.newcmd("Record Cue 99 / 1 #"); await asyncio.sleep(0.3)
    await c.newcmd("Chan 10 At 30 #")
    await c.newcmd("Record Cue 99 / 2 #"); await asyncio.sleep(0.3)
    await c.newcmd("Chan 10 At 50 #")
    await c.newcmd("Record Cue 99 / 3 #"); await asyncio.sleep(0.3)

    print("\n--- softkeys while recording a cue (look for Cue Only/Track) ---")
    sks.clear()
    await c.send("/eos/newcmd", "Record Cue 99 / 2 ")  # partial, no enter
    await asyncio.sleep(0.5)
    for n in sorted(sks):
        if sks[n]:
            print(f"   SK{n}: {sks[n]!r}")
    await key("clear_cmdline")

    print("\n--- Cue Only record syntax variants (take chan 11 out of cue 2 only) ---")
    for variant in ("Record Cue 99 / 2 Q_Only #", "Record Only Cue 99 / 2 #",
                    "Cue 99 / 2 Chan 11 At Out Cue_Only #"):
        await c.newcmd("Go_To_Cue 99 / 2 Time 0 #"); await asyncio.sleep(0.3)
        await c.newcmd("Chan 11 At Out #"); await asyncio.sleep(0.2)
        ok = await cmd(variant)
        if ok:
            print(f"   ACCEPTED: {variant}")

    print("\n--- Cue Only via the key (cue_only_track) ---")
    for kname in ("cue_only_track", "q_only", "cue_only"):
        await c.newcmd("Go_To_Cue 99 / 2 Time 0 #"); await asyncio.sleep(0.3)
        await c.newcmd("Chan 11 At Out #"); await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", "Record Cue 99 / 2 ")  # build, no enter
        await asyncio.sleep(0.2)
        await key(kname)
        await key("enter")
        await asyncio.sleep(0.3)
        # check: did chan 11 go out in cue 2 but stay tracking in cue 3?
        await c.newcmd("Go_To_Cue 99 / 2 Time 0 #"); await asyncio.sleep(0.3)
        v2 = await level(11)
        await c.newcmd("Go_To_Cue 99 / 3 Time 0 #"); await asyncio.sleep(0.3)
        v3 = await level(11)
        print(f"   key '{kname}': cue2 chan11={v2}, cue3 chan11={v3} "
              f"(cue-only worked if cue2=0 and cue3 still 100)")
        # reset chan 11 in cue 2 for next iteration
        await c.newcmd("Go_To_Cue 99 / 2 Time 0 #"); await asyncio.sleep(0.2)
        await c.newcmd("Chan 11 At Full #"); await asyncio.sleep(0.2)
        await c.newcmd("Update Cue 99 / 2 #"); await asyncio.sleep(0.3)

    print("\n--- Unblock variants ---")
    await c.newcmd("Cue 99 / 2 Block #"); await asyncio.sleep(0.3)
    for variant in ("Cue 99 / 2 Block Block #", "Cue 99 / 2 Block #"):
        ok = await cmd(variant)
        # read block flag
        dump: list = []
        c.on("/eos/out/get/cue/99/2", lambda m, _d=dump: _d.append(list(m.params)))
        await c.send("/eos/get/cue/99/2"); await asyncio.sleep(0.4)
        c.off("/eos/out/get/cue/99/2", lambda m: None)
        base = next((p for p in dump if len(p) >= 18), None)
        print(f"   after '{variant}': block flag = {base[17]!r}" if base else "   (no read)")

    print("\ncleanup")
    await c.newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
