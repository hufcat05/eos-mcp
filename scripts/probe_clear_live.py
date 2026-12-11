r"""Find a reliable command to release/clear the live rig to black so a
recorded sandbox scene contains ONLY the scene (no leftover manual state).

Uses /eos/out/active/chan as the source of truth: selecting a channel makes
Eos report its current intensity as '<n>  [<level>] ...'. We set a look,
run a candidate clear (with Time 0 so there's no fade to confuse us), settle,
then read each channel back.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_clear_live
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

    last_chan: dict[str, str] = {"text": ""}

    def on_chan(msg) -> None:
        params = list(msg.params)
        if params:
            last_chan["text"] = str(params[0])

    c.on("/eos/out/active/chan", on_chan)

    async def newcmd(cmd: str, pause: float = 0.5) -> None:
        await c.send("/eos/newcmd", cmd)
        await asyncio.sleep(pause)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    async def read_level(chan: int) -> str:
        last_chan["text"] = ""
        # Select a different channel first so reselecting `chan` is a change
        # (Eos only streams active/chan on a selection change).
        await c.send("/eos/newcmd", "Chan 999 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(last_chan["text"])
        return m.group(1) if m else f"?({last_chan['text']!r})"

    targets = [1, 10, 21]

    async def report(tag: str) -> None:
        levels = {ch: await read_level(ch) for ch in targets}
        print(f"  {tag}: " + ", ".join(f"ch{ch}={lv}" for ch, lv in levels.items()))

    await key("live")
    print("\nSet a look (chans 1,10,21 @ 100):")
    await newcmd("Chan 1 + 10 + 21 At 100 #")
    await report("after set")

    print("\n--- candidate A: Chan 1 Thru 9999 At Out Time 0 ---")
    await newcmd("Chan 1 Thru 9999 At Out Time 0 #")
    await asyncio.sleep(0.5)
    await report("after At Out Time 0")

    print("\n--- reset, then candidate B: Go_To_Cue Out Time 0 ---")
    await newcmd("Chan 1 + 10 + 21 At 100 #")
    await report("re-set")
    await newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.5)
    await report("after Go_To_Cue Out Time 0")

    print("\n--- reset, then candidate C: At Out then Go_To_Cue Out ---")
    await newcmd("Chan 1 + 10 + 21 At 100 #")
    await report("re-set")
    await newcmd("Chan 1 Thru 9999 At Out Time 0 #")
    await newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.5)
    await report("after both")

    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
