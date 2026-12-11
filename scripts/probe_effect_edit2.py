r"""Map the editable-over-OSC surface of effects: attributes (reverse/build/
bounce/parallel), absolute-effect actions, and relative-effect parameters.
Reports accepted vs rejected per command. Cleans up (effects >= 950).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effect_edit2
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.45) -> str:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        echo = echoes[-1] if echoes else "(none)"
        ok = "Error" not in echo and "Syntax" not in echo
        print(f"  {'OK ' if ok else 'NO '} | {s:42s} -> {echo}")
        return echo

    for _ in range(2):
        await c.send("/eos/key/effect", 1.0); await asyncio.sleep(0.05)
        await c.send("/eos/key/effect", 0.0); await asyncio.sleep(0.2)

    print("\n=== relative (linear) effect 950: attributes ===")
    await cmd("Effect 917 Copy_To Effect 950 #")
    for kw in ("Reverse", "Bounce", "Build", "Parallel", "Random", "Positive", "Negative"):
        await cmd(f"Effect 950 {kw} #")
    print("  -- attribute via {Attribute} keyword --")
    await cmd("Effect 950 Attribute Reverse #")

    print("\n=== absolute effect 951: actions ===")
    await cmd("Effect 951 Type Absolute #")
    for s in (
        "Effect 951 Action 1 #",
        "Effect 951 Action 1 At Color_Palette 1 #",
        "Effect 951 Action 1 Color_Palette 1 #",
        "Effect 951 Action 1 Red 100 #",
    ):
        await cmd(s)

    print("\n=== relative effect 952: parameters / pattern ===")
    await cmd("Effect 952 Type Focus #")
    for s in (
        "Effect 952 Parameter Pan #",
        "Effect 952 Parameters Pan #",
        "Effect 952 Pattern 1 #",
        "Effect 952 Pan Tilt #",
        "Effect 952 Horizontal 50 #",
        "Effect 952 Vertical 50 #",
    ):
        await cmd(s)

    print("\n=== step effect: can we even get one + add steps? ===")
    await cmd("Effect 953 Type Step #")           # known to fall back to Linear
    await cmd("Effect 953 Step 1 Thru 5 #")
    await cmd("Effect 953 Step 1 #")

    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Delete Effect 950 Thru 999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
