r"""Map effect TYPE keywords -> the resulting effect type, by creating an
effect with each candidate keyword and reading its type back. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effect_type2
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def fx_type(c: EosClient, num: int) -> str:
    out: list = []
    h = lambda m: out.append(list(m.params))  # noqa: E731
    c.on(f"/eos/out/get/fx/{num}/", h)
    await c.send(f"/eos/get/fx/{num}")
    await asyncio.sleep(0.4)
    c.off(f"/eos/out/get/fx/{num}/", h)
    for p in out:
        if len(p) >= 4 and p[1]:  # has uid
            return str(p[3])
    return "(absent)"


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    for _ in range(2):
        await c.send("/eos/key/effect", 1.0); await asyncio.sleep(0.05)
        await c.send("/eos/key/effect", 0.0); await asyncio.sleep(0.2)

    candidates = [
        (960, "Step"), (961, "Step_Based"), (962, "Absolute"),
        (963, "Relative"), (964, "Linear"), (965, "Focus"), (966, "Color"),
    ]
    print("\nkeyword -> resulting effect type:")
    for n, kw in candidates:
        await c.send("/eos/newcmd", f"Effect {n} Type {kw} #")
        await asyncio.sleep(0.5)
        t = await fx_type(c, n)
        print(f"  Type {kw:12s} -> {t}")

    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await c.send("/eos/newcmd", "Delete Effect 960 Thru 999 # #")
    await asyncio.sleep(0.5)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
