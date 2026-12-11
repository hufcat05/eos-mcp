r"""Confirm whether an effect's TYPE can be set over OSC (typed keyword) vs
softkey-only. Tries to create effects of each type in the Effects display.
Cleans up (effects >= 953).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effect_type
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
    print(f"baseline fx count: {base}")
    # open effects display
    for _ in range(2):
        await c.send("/eos/key/effect", 1.0); await asyncio.sleep(0.05)
        await c.send("/eos/key/effect", 0.0); await asyncio.sleep(0.2)

    for n, kw in ((953, "Step"), (954, "Linear"), (955, "Absolute"), (956, "Relative")):
        await cmd(f"Effect {n} Type {kw} #")
        print(f"  Effect {n} Type {kw} -> echo: {echoes[-1] if echoes else '(none)'}")
        await asyncio.sleep(0.2)

    after = await fx_count(c)
    print(f"\nfx count after type-create attempts: {after} (was {base})")
    print("  -> typed Type keyword creates effects:", after > base)

    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Delete Effect 953 Thru 999 # #")
    print("  fx count after cleanup:", await fx_count(c))
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
