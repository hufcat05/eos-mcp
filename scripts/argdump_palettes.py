r"""Argdump: send /eos/get/ip/* and /eos/get/fp/* and log every reply
address + typed args, so we can verify the real palette OSC layout.

Usage: .\.venv\Scripts\python.exe -m scripts.argdump_palettes
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    seen: list[str] = []

    def dump(msg) -> None:
        args = list(msg.params)
        types = [type(a).__name__ for a in args]
        seen.append(msg.address)
        print(f"  {msg.address}")
        print(f"      args={args}")
        print(f"      types={types}")

    client.on("/eos/out/get/", dump)

    for kind in ("ip", "fp"):
        print(f"=== /eos/get/{kind}/count ===")
        await client.send(f"/eos/get/{kind}/count")
        await asyncio.sleep(0.6)
        print(f"=== /eos/get/{kind}/index/0 ===")
        await client.send(f"/eos/get/{kind}/index", 0)
        await asyncio.sleep(0.8)
        print(f"=== /eos/get/{kind}/index/1 ===")
        await client.send(f"/eos/get/{kind}/index", 1)
        await asyncio.sleep(0.8)

    await client.close()
    print(f"\ntotal reply messages: {len(seen)}")


if __name__ == "__main__":
    asyncio.run(main())
