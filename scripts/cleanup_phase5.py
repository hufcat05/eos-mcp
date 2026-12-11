r"""Delete the scratch focus palettes / presets created while probing.

Usage: .\.venv\Scripts\python.exe -m scripts.cleanup_phase5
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
    for cmd in (
        "Clear #",
        "Delete Focus_Palette 1 Thru 9 #",
        "Delete Preset 1 Thru 9 #",
        "Delete Int_Palette 1 Thru 9 #",
    ):
        await client.send("/eos/newcmd", cmd)
        await asyncio.sleep(0.4)
    await client.close()
    print("cleaned scratch palettes/presets")


if __name__ == "__main__":
    asyncio.run(main())
