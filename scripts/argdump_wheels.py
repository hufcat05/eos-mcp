r"""Dump all parameter wheels a channel exposes, to see if a custom fixture
has real color parameters. Usage: python -m scripts.argdump_wheels [chan]"""

from __future__ import annotations

import asyncio
import os
import sys


async def main() -> None:
    from eos_mcp.eos_osc import EosClient

    chan = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))
    msgs: list[tuple[str, list]] = []
    client.on("/eos/out/active/wheel", lambda m: msgs.append((m.address, list(m.params))))
    await client.subscribe()
    await asyncio.sleep(0.2)
    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)
    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.3)
    await client.send("/eos/newcmd", f"Chan {chan} At 100 Red 0 Green 100 Blue 0 #")
    await asyncio.sleep(0.5)
    msgs.clear()
    await client.send("/eos/newcmd", f"Chan {chan} #")
    await asyncio.sleep(1.0)
    print(f"chan {chan} reports {len(msgs)} wheels:")
    for a, p in msgs:
        print("  ", a, p)
    await client.send("/eos/newcmd", "Clear Sneak #")
    await asyncio.sleep(0.3)
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
