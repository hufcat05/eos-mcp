r"""Phase 16a probe: presets over OSC on Nomad (verify BEFORE encoding).

Questions (none assumed):
  1. /eos/get/preset/count + /eos/get/preset/index/<i> — what chunks/args?
     (expected, from research: base [idx,uid,label,absolute,locked] +
     channels + byType + fx = 4 chunks; confirm live.)
  2. Does `Record Preset N #` record the current live look? `Record_Only
     Preset N #` (capture only manual data)? Is Record_Only a real keyword?
  3. Label as its own command: `Preset N Label X #`.
  4. Overwrite confirm: `Record Preset N #` over an EXISTING preset — does it
     prompt "Please Confirm" (needing `# #`), like cues/subs/effects?
  5. Recall: `Chan <sel> Preset N #` — does it drive the channels?
  6. Delete: `Delete Preset N # #`.

Uses preset 90 + chans 10-12. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_presets
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=9000, mode="1.0", user=2)
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    def on_cmd(m) -> None:
        p = list(m.params)
        if p:
            print(f"    [echo] {p[0]!r}")

    c.on("/eos/out/user/2/cmd", on_cmd)

    last_chan = {"text": ""}
    c.on("/eos/out/active/chan", lambda m: last_chan.__setitem__(
        "text", str(list(m.params)[0]) if m.params else ""))

    async def nc(cmd: str, pause: float = 0.6) -> None:
        print(f"  > {cmd}")
        await c.send("/eos/user/2/newcmd", cmd)
        await asyncio.sleep(pause)

    async def key(k: str) -> None:
        await c.send(f"/eos/user/2/key/{k}", 1.0)
        await asyncio.sleep(0.04)
        await c.send(f"/eos/user/2/key/{k}", 0.0)
        await asyncio.sleep(0.3)

    async def dump_presets() -> None:
        got: list = []
        c.on("/eos/out/get/preset/", got.append)
        try:
            msg = await c.query("/eos/get/preset/count",
                                expect="/eos/out/get/preset/count", timeout=2.0)
            n = int(list(msg.params)[0]) if msg.params else 0
            print(f"  preset count = {n}")
            for i in range(n):
                await c.send("/eos/get/preset/index", i)
                await asyncio.sleep(0.4)
        except TimeoutError:
            print("  preset count: NO REPLY (does this console answer /eos/get/preset?)")
        finally:
            c.off("/eos/out/get/preset/", got.append)
        for m in got:
            print(f"    {m.address}  args={[str(a)[:22] for a in list(m.params)[:8]]}")

    async def read_level(ch: int) -> str:
        last_chan["text"] = ""
        await c.send("/eos/user/2/newcmd", "Chan 999 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/user/2/newcmd", f"Chan {ch} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(last_chan["text"])
        return m.group(1) if m else "?"

    print("\n=== setup ===")
    await key("live")
    await nc("Go_To_Cue Out Time 0 #", 0.4)
    await key("live")
    await nc("Delete Preset 90 # #", 0.4)

    print("\n=== 1. record a preset (Record_Only Preset 90) ===")
    await nc("Chan 10 Thru 12 At 66 #")
    await nc("Record_Only Preset 90 # #", 1.0)
    await nc("Preset 90 Label SMOKE_PRESET #", 0.8)

    print("\n=== 2. read /eos/get/preset/* ===")
    await dump_presets()

    print("\n=== 3. recall: black out, then Chan 10 Thru 12 Preset 90 ===")
    await nc("Go_To_Cue Out Time 0 #", 0.5)
    print(f"  ch10 after blackout: {await read_level(10)}")
    await nc("Chan 10 Thru 12 Preset 90 #", 0.6)
    print(f"  ch10 after recall: {await read_level(10)}  (expect ~66)")

    print("\n=== 4. overwrite confirm: re-record Preset 90 ===")
    await nc("Chan 10 Thru 12 At 33 #")
    await nc("Record_Only Preset 90 #", 1.0)  # single # — does it prompt?
    print("  (watch for 'Please Confirm' echo above => needs # #)")
    await nc("Record_Only Preset 90 # #", 1.0)

    print("\n=== cleanup ===")
    await nc("Go_To_Cue Out Time 0 #", 0.4)
    await nc("Delete Preset 90 # #", 0.4)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
