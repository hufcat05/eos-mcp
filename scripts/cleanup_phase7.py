r"""Release the Phase 6 manual levels (Clear Sneak).

Usage: .\.venv\Scripts\python.exe -m scripts.cleanup_phase6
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
    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()
    print("released manual levels")


if __name__ == "__main__":
    asyncio.run(main())
