r"""Phase 1 smoke test: connect, ping, disconnect.

Run with: .\.venv\Scripts\python.exe -m scripts.smoke_phase1

Defaults match the Phase 1 manual test (port 9000, OSC 1.0 framing).
Override via env: EOS_HOST, EOS_PORT, EOS_MODE.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    print(f"connecting to {host}:{port} (OSC {mode}) ...")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected")
    try:
        token = await client.ping(timeout=2.0)
        print(f"ping token: {token}")
    finally:
        await client.close()
        print("closed")


if __name__ == "__main__":
    asyncio.run(main())
