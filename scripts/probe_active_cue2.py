r"""Follow-up to probe_active_cue: the active-cue push fires on CHANGE. For the
diagnostic to RESTORE the starting cue after a backward walk, it must learn the
CURRENT active cue at start (no Go_To_Cue yet). Test whether:
  (a) `/eos/subscribe 1` re-emits the current active cue, and/or
  (b) there is an on-demand read (try `/eos/get/... ` variants).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue2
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
    c.on("/eos/out/active/cue", lambda m: seen.append((m.address, list(m.params))))

    # Put us on a known cue first so there IS a current active cue.
    await c.subscribe(True)
    await c.newcmd("Go_To_Cue 99 / 1 Time 0 #")
    await asyncio.sleep(0.5)
    seen.clear()
    print("\n(a) toggle subscribe OFF then ON — does it re-emit the active cue?")
    await c.subscribe(False)
    await asyncio.sleep(0.3)
    await c.subscribe(True)
    await asyncio.sleep(0.6)
    print("   seen after re-subscribe:", seen)

    seen.clear()
    print("\n(b) try on-demand reads for the active cue")
    for addr in ("/eos/get/active/cue", "/eos/active/cue", "/eos/cue/active"):
        await c.send(addr)
        await asyncio.sleep(0.4)
        print(f"   after {addr}: {seen}")
        seen.clear()

    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
