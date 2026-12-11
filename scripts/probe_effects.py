r"""Discover what eos-mcp can do with EFFECTS over OSC (before building a
chase/effect tool). Queries the effects list, then tests applying + recording
+ firing an effect on the strips, reading back to see if it actually runs.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effects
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

    seen: list[tuple[str, list]] = []
    c.on("/eos/out/", lambda m: seen.append((m.address, list(m.params))))

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)

    # 1) how many effects exist, and what are they?
    try:
        msg = await c.query("/eos/get/fx/count", expect="/eos/out/get/fx/count", timeout=2.0)
        n = int(list(msg.params)[0]) if msg.params else 0
    except TimeoutError:
        n = -1
    print(f"\n/eos/get/fx/count -> {n}")
    if n > 0:
        for i in range(min(n, 30)):
            seen.clear()
            await c.send("/eos/get/fx/index", i)
            await asyncio.sleep(0.25)
            for a, p in seen:
                if "/get/fx/" in a and "/count" not in a:
                    print(f"  fx[{i}] {a} {p}")

    # 2) can we CREATE a simple effect over the command line? (effects display)
    print("\n--- try creating effect 902 (step type) via command line ---")
    seen.clear()
    await cmd("Effect 902 Enter")          # enter the effect editor for 902
    await cmd("Type Step Enter")           # set it to a step effect (if CLI allows)
    for a, p in seen:
        if "cmd" in a:
            print("  cmd-echo:", p)
    # re-check count
    try:
        msg = await c.query("/eos/get/fx/count", expect="/eos/out/get/fx/count", timeout=2.0)
        n2 = int(list(msg.params)[0]) if msg.params else 0
    except TimeoutError:
        n2 = -1
    print(f"  fx count after create attempt -> {n2}")

    # 3) can we APPLY an effect to channels and see it run? (use 902 if it exists)
    print("\n--- try applying an effect to the strips (chans 21 Thru 23) ---")
    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Chan 21 Thru 23 At Full #")
    seen.clear()
    await cmd("Chan 21 Thru 23 Effect 902 #", pause=1.5)
    print("  active/effect-ish traffic after applying:")
    for a, p in seen:
        if any(k in a.lower() for k in ("fx", "effect", "active/chan")):
            print("   ", a, p)

    # cleanup
    await cmd("Chan 21 Thru 23 Effect Enter")   # clear effect from selection
    await cmd("Go_To_Cue Out Time 0 #")
    print("\n(If create/apply did nothing, effects may be partly UI-only — "
          "we'll design around whatever works.)")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
