r"""Find the true boundary of step-content editing over OSC: capture the
softkeys when a step is selected, and test channel membership + the {On State}
softkey path to set a step's level, then apply to see if the chase runs.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_step_onstate
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    softkeys: dict[int, str] = {}
    echoes: list[str] = []
    c.on("/eos/out/softkey/", lambda m: softkeys.__setitem__(int(m.address.rsplit("/", 1)[-1]), str(list(m.params)[0]) if m.params else ""))
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.45) -> str:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        e = echoes[-1] if echoes else ""
        print(f"  {'OK ' if 'Error' not in e and 'Syntax' not in e else 'NO '}| {s:44s} -> {e}")
        return e

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.3)

    await key("effect"); await key("effect")
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #"); await asyncio.sleep(0.5)
    sk = next((n for n, lbl in softkeys.items() if "step" in lbl.lower()), None)
    if sk:
        await softkey(sk)
    await cmd("Effect 950 Step 1 Thru 3 # #")

    # channel membership only (no level)
    print("\nstep channel membership (no level):")
    await cmd("Effect 950 Step 1 Chan 21 #")
    await cmd("Effect 950 Step 2 Chan 22 #")
    await cmd("Effect 950 Step 3 Chan 23 #")

    # capture softkeys with a step selected
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 Step 1 #"); await asyncio.sleep(0.5)
    print("\nsoftkeys with step 1 selected:")
    for n in sorted(softkeys):
        if softkeys[n]:
            print(f"  SK{n}: {softkeys[n]!r}")
    on_sk = next((n for n, lbl in softkeys.items() if "on" in lbl.lower() and "state" in lbl.lower()), None)
    print("  {On State} softkey:", on_sk)

    print("\ntry {On State} softkey then a level:")
    if on_sk:
        await c.send("/eos/newcmd", "Effect 950 Step 1 Thru 3 #"); await asyncio.sleep(0.4)
        await softkey(on_sk)
        await cmd("Full #")
        await cmd("At Full #")
        await cmd("Chan 21 Thru 23 At Full #")

    print("\napply + watch chan 21 level oscillate:")
    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    levels: list[str] = []
    c.on("/eos/out/active/chan", lambda m: levels.append((_LEVEL.search(str(list(m.params)[0])) or [None, "?"])[1] if m.params else "?"))
    await cmd("Chan 21 Thru 23 At Full #")
    await cmd("Chan 21 Thru 23 Effect 950 #", pause=0.5)
    await c.send("/eos/newcmd", "Chan 21 #")
    await asyncio.sleep(4.0)
    distinct = sorted(set(x for x in levels if x and x != "?"))
    print(f"  chan 21 distinct levels: {distinct} -> chase runs: {len(distinct) >= 2}")

    await cmd("Chan 21 Thru 23 Effect #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Effect 950 Thru 999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
