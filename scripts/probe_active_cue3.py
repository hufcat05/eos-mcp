r"""Does a FRESH connect + first /eos/subscribe 1 emit the current active cue?
That's the real MCP scenario: the server subscribes once at connect, so if the
console sends active-cue state in the initial burst, a persistent handler can
cache the current cue (needed to RESTORE it after a diagnostic walk-back).
Also try a few more on-demand read forms.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue3
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def put_on_cue() -> None:
    """Separate connection: park the console on cue 99/1 so there IS an active
    cue, then drop the link."""
    c = EosClient(os.environ.get("EOS_HOST", "127.0.0.1"), port=9000, mode="1.0")
    await c.connect()
    await c.subscribe(True)
    await c.newcmd("Go_To_Cue 99 / 1 Time 0 #")
    await asyncio.sleep(0.4)
    await c.close()


async def main() -> None:
    await put_on_cue()
    await asyncio.sleep(0.5)

    c = EosClient(os.environ.get("EOS_HOST", "127.0.0.1"), port=9000, mode="1.0")
    seen: list[tuple[str, list]] = []
    # Register BEFORE subscribing so we catch the initial burst.
    c.on("/eos/out/active/cue", lambda m: seen.append((m.address, list(m.params))))
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    print("\nfresh connect: subscribing now, watching for an initial active-cue burst")
    await c.subscribe(True)
    await asyncio.sleep(1.2)
    print("   seen after initial subscribe:", seen)

    seen.clear()
    print("\nmore read-form guesses:")
    for addr in ("/eos/get/cue/active", "/eos/out/cue/active", "/eos/cmd"):
        await c.send(addr)
        await asyncio.sleep(0.4)
        print(f"   after {addr}: {seen}")
        seen.clear()

    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
