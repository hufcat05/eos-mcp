r"""Can we CREATE/seed effects over OSC (not just apply built-ins)? Tests
several paths and reports what actually changes the effects list. Cleans up
anything it creates (effects >= 940).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effect_create
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def fx_count(c: EosClient) -> int:
    try:
        m = await c.query("/eos/get/fx/count", expect="/eos/out/get/fx/count", timeout=2.0)
        return int(list(m.params)[0]) if m.params else 0
    except TimeoutError:
        return -1


async def fx_info(c: EosClient, num: int) -> list | None:
    out: list = []
    c.on(f"/eos/out/get/fx/{num}/", lambda m: out.append((m.address, list(m.params))))
    await c.send(f"/eos/get/fx/{num}", )  # direct
    await asyncio.sleep(0.4)
    c.off(f"/eos/out/get/fx/{num}/", lambda m: None)
    for a, p in out:
        if "/list/" in a:
            return p
    return None


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.5) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)

    base = await fx_count(c)
    print(f"\nbaseline fx count: {base}")

    # PATH A: copy an existing built-in effect to a NEW number (editable start)
    print("\n--- A: Effect 917 Copy_To Effect 950 # ---")
    await cmd("Effect 917 Copy_To Effect 950 #")
    print("  echo:", echoes[-1] if echoes else "(none)")
    a_count = await fx_count(c)
    info = await fx_info(c, 950)
    print(f"  fx count now {a_count} (was {base}); effect 950 = {info}")

    # PATH B: create a brand-new effect by number, then set its type
    print("\n--- B: Effect 951 Enter, then Type ... ---")
    await cmd("Effect 951 #")
    print("  echo after 'Effect 951 #':", echoes[-1] if echoes else "(none)")
    b_count = await fx_count(c)
    print(f"  fx count now {b_count}")

    # PATH C: navigate to the Effects display first (Effect Effect), then create
    print("\n--- C: open Effects display (key effect x2), then Effect 952 # ---")
    for _ in range(2):
        await c.send("/eos/key/effect", 1.0); await asyncio.sleep(0.05)
        await c.send("/eos/key/effect", 0.0); await asyncio.sleep(0.2)
    await cmd("Effect 952 #")
    print("  echo:", echoes[-1] if echoes else "(none)")
    await cmd("Type Relative Enter")
    print("  echo after Type Relative:", echoes[-1] if echoes else "(none)")
    c_count = await fx_count(c)
    print(f"  fx count now {c_count}")

    # cleanup any effects we created
    print("\ncleanup: delete effects 950 Thru 999")
    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Delete Effect 950 Thru 999 # #")
    print("  fx count after cleanup:", await fx_count(c), f"(baseline {base})")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
