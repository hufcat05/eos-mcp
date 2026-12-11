r"""Live reconnect verification against Nomad: drop the link mid-session and
confirm the client heals and commands ACTUALLY land afterward (read back).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_reconnect_live
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def read_intensity(c: EosClient, chan: int) -> str:
    txt = {"t": ""}
    c.on("/eos/out/active/chan", lambda m: txt.update(t=str(list(m.params)[0]) if m.params else ""))
    other = 1 if chan != 1 else 2
    await c.send("/eos/newcmd", f"Chan {other} #")
    await asyncio.sleep(0.25)
    await c.send("/eos/newcmd", f"Chan {chan} #")
    await asyncio.sleep(0.5)
    m = _LEVEL.search(txt["t"])
    return m.group(1) if m else "?"


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    await c.subscribe(True)
    print("ping (healthy):", await c.ping(timeout=2.0))
    print("connected:", c.connected)

    print("\n--- simulate the board dropping the link ---")
    await c._teardown(closing=False)  # like a network blip / OSC restart
    print("connected after drop:", c.connected, "(expect False)")

    print("\n--- next op should transparently reconnect to Nomad ---")
    token = await c.ping(timeout=3.0)
    print("ping after drop:", token, "| connected:", c.connected, "(expect True)")

    print("\n--- prove a command actually lands post-reconnect ---")
    await c.go_live()
    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.3)
    await c.send("/eos/newcmd", "Chan 1 At 77 #")
    await asyncio.sleep(0.3)
    lvl = await read_intensity(c, 1)
    print(f"chan 1 readback after reconnect: {lvl} (expect 77)")
    print("RESULT:", "PASS" if lvl == "77" else f"FAIL ({lvl})")

    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
