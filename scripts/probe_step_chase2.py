r"""Build a COMPLETE step-based intensity chase entirely over OSC and confirm
it runs: create step effect, add steps, assign a channel + on-state per step,
apply, and watch a channel's level oscillate. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_step_chase2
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

    async def cmd(s: str, pause: float = 0.45) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        e = echoes[-1] if echoes else ""
        print(f"  {'OK ' if 'Error' not in e and 'Syntax' not in e else 'NO '}| {s:46s} -> {e}")

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.3)

    # create step effect 950
    await key("effect"); await key("effect")
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #"); await asyncio.sleep(0.5)
    sk = next((n for n, lbl in softkeys.items() if "step" in lbl.lower()), None)
    if sk:
        await softkey(sk)
    await cmd("Effect 950 Label Step Chase #")

    print("\nadd 3 steps (confirm):")
    await cmd("Effect 950 Step 1 Thru 3 # #")

    print("\nassign a channel + on-state per step (Chan + At in one line):")
    await cmd("Effect 950 Step 1 Chan 21 At Full #")
    await cmd("Effect 950 Step 2 Chan 22 At Full #")
    await cmd("Effect 950 Step 3 Chan 23 At Full #")

    print("\napply to strips and watch chan 21 level oscillate (chase):")
    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    levels: list[str] = []
    c.on("/eos/out/active/chan", lambda m: levels.append((_LEVEL.search(str(list(m.params)[0])) or [None, "?"])[1] if m.params else "?"))
    await cmd("Chan 21 Thru 23 At Full #")
    await cmd("Chan 21 Thru 23 Effect 950 #", pause=0.5)
    await c.send("/eos/newcmd", "Chan 21 #")  # select to stream its level
    await asyncio.sleep(4.0)
    distinct = sorted(set(x for x in levels if x and x != "?"))
    print(f"  chan 21 level samples: {len(levels)}, distinct levels seen: {distinct}")
    print(f"  -> step chase makes the level oscillate: {len(distinct) >= 2}")

    await cmd("Chan 21 Thru 23 Effect #")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Delete Effect 950 Thru 999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
