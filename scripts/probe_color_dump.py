r"""Raw dump: what does Eos stream when we select a channel and change its
color via command line? Helps explain why wheel readback came back empty.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_color_dump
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

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    await key("live")
    await c.send("/eos/newcmd", "Chan 10 At 100 #")
    await asyncio.sleep(0.4)
    seen.clear()
    print("\n--- select chan 10 ---")
    await c.send("/eos/newcmd", "Chan 10 #")
    await asyncio.sleep(0.8)
    for a, p in seen:
        print(" ", a, p)

    seen.clear()
    print("\n--- change chan 10 color to Hue 120 (green) ---")
    await c.send("/eos/newcmd", "Chan 10 Hue 120 Saturation 100 #")
    await asyncio.sleep(1.0)
    for a, p in seen:
        print(" ", a, p)

    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
