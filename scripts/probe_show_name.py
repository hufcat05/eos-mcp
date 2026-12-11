r"""Can we read the loaded show's identity over OSC (name, etc.) so the user
can confirm the right show is live before programming?

Usage: .\.venv\Scripts\python.exe -m scripts.probe_show_name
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

    seen: list[tuple[str, list]] = []
    c.on("/eos/out/", lambda m: seen.append((m.address, list(m.params))))

    await c.subscribe(True)
    await asyncio.sleep(1.0)

    # try a few candidate queries for show/version identity
    for addr in ("/eos/get/version", "/eos/reset/get/version"):
        await c.send(addr)
        await asyncio.sleep(0.3)

    await asyncio.sleep(0.8)
    print("\nshow/version-related /eos/out traffic:")
    for a, p in seen:
        low = a.lower()
        if any(k in low for k in ("show", "name", "version", "filepath", "title")):
            print(" ", a, p)
    print(f"\n(captured {len(seen)} total /eos/out messages)")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
