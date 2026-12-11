r"""Re-test #2 (custom per-step on-state VALUES over OSC) and #1 (Augment3D
position over OSC). Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_reexamine2
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import ShowLoader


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
        print(f"  {'OK ' if 'Error' not in e and 'Syntax' not in e else 'NO '}| {s:44s} -> {e}")

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.3)

    print("\n=== #2: custom per-step on-state values over OSC ===")
    await key("effect", taps=2)
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #"); await asyncio.sleep(0.5)
    sk = next((n for n, lbl in softkeys.items() if "step" in lbl.lower()), None)
    if sk:
        await softkey(sk)
    await cmd("Effect 950 Step 1 Thru 3 # #")
    await cmd("Effect 950 Step 1 Chan 21 #")
    # select a step and capture all softkeys across both pages
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 Step 1 #"); await asyncio.sleep(0.4)
    page1 = dict(softkeys)
    await key("more_softkeys"); await asyncio.sleep(0.2)
    allsk = {**page1, **softkeys}
    print("  softkeys (both pages) with a step selected:")
    for n in sorted(allsk):
        if allsk[n]:
            print(f"    SK{n}: {allsk[n]!r}")
    on_sk = next((n for n, lbl in allsk.items() if "on" in lbl.lower() and "state" in lbl.lower()), None)
    print("  {On State} softkey:", on_sk)
    # try setting a custom on-state level via softkey then value
    if on_sk is not None:
        await c.send("/eos/newcmd", "Effect 950 Step 1 #"); await asyncio.sleep(0.3)
        await softkey(on_sk)
        await cmd("At 60 #")
        await cmd("60 #")
        await cmd("Chan 21 At 60 #")
    # also try a command-line on-state keyword
    await cmd("Effect 950 Step 1 On_State 60 #")
    await cmd("Effect 950 Step 1 At 60 Enter #")
    await key("live")
    await c.send("/eos/newcmd", "Delete Effect 950 Thru 999 # #"); await asyncio.sleep(0.4)

    print("\n=== #1: Augment3D position over OSC ===")
    await key("patch", taps=2)
    await cmd("Chan 60 Type Martin Mac_Aura_Standard #")
    await cmd("Chan 60 At 360 #")
    loader = ShowLoader(c)
    part = await loader.get_patch(60, 1)
    print(f"  patched: {part.manufacturer + ' ' + part.model if part else '(none)'}; "
          f"position={part.position if part else None}")
    print("  trying command-line position sets:")
    for s in (
        "Chan 60 Position 1 2 3 #",
        "Chan 60 Augment3D 1 2 3 #",
        "Chan 60 XYZ 1 2 3 #",
        "Chan 60 X 1 Y 2 Z 3 #",
    ):
        await cmd(s)
    part2 = await loader.get_patch(60, 1)
    print(f"  position after attempts: {part2.position if part2 else None}")
    await cmd("Chan 60 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
