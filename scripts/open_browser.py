r"""Open the Eos Browser over OSC (double-tap Displays). Convenience for
when you need the Browser but don't have the facepanel handy.

Usage: .\.venv\Scripts\python.exe -m scripts.open_browser
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    for _ in range(2):
        await client.send("/eos/key/displays", 1.0)
        await asyncio.sleep(0.05)
        await client.send("/eos/key/displays", 0.0)
        await asyncio.sleep(0.2)
    await client.close()
    print("sent double-tap Displays — the Browser should be open on Nomad")


if __name__ == "__main__":
    asyncio.run(main())
