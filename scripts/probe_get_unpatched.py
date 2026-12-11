r"""Does Eos reply to /eos/get/patch/<chan>/<part> for an UNPATCHED channel?

Determines whether "no reply" can be used as a timeout signal in
ShowLoader.get_patch (raise) vs. "replied empty" (return None / found:false).
Queries a patched channel (10, in test_theater) and an absurd unpatched one
(8500), dumping every /eos/out/get/patch reply.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_get_unpatched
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

    async def dump(chan: int, part: int = 1) -> None:
        got: list = []

        def handler(m) -> None:
            got.append(m)

        prefix = "/eos/out/get/patch/"
        c.on(prefix, handler)
        try:
            await c.send(f"/eos/get/patch/{chan}/{part}")
            await asyncio.sleep(1.5)
        finally:
            c.off(prefix, handler)
        print(f"\n/eos/get/patch/{chan}/{part} -> {len(got)} replies")
        for m in got:
            print(f"  {m.address}  args={list(m.params)[:6]}")

    await dump(10)     # patched (test_theater mover)
    await dump(8500)   # unpatched
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
