r"""Delete all patched channels so we can re-patch cleanly from the UI.

Usage: .\.venv\Scripts\python.exe -m scripts.clear_patch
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
    # Go to Patch, delete the channel range we use.
    for v in (1.0, 0.0):
        await client.send("/eos/key/address", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.15)
    for v in (1.0, 0.0):
        await client.send("/eos/key/address", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    await client.send("/eos/newcmd", "Delete Chan 1 Thru 100 #")
    await asyncio.sleep(0.4)
    await client.send("/eos/newcmd", "#")  # confirm
    await asyncio.sleep(0.4)
    await client.close()
    print("cleared channels 1-100 (confirm on Nomad if prompted)")


if __name__ == "__main__":
    asyncio.run(main())
