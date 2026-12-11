r"""Does Go_To_Cue (what fire_sandbox_cue sends) engage the FOLLOW chain so a
chase auto-advances? Fire cue 99/1 and watch the active cue for a few seconds.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_chase_run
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
    await c.subscribe(True)

    events: list[str] = []

    def on_active(m) -> None:
        p = list(m.params)
        events.append(f"{m.address} {p}")

    c.on("/eos/out/active/cue", on_active)
    c.on("/eos/out/pending/cue", on_active)

    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)

    print("firing Go_To_Cue 99 / 1 and watching for 5s (chase has 0.5s follows)...")
    events.clear()
    await c.send("/eos/newcmd", "Go_To_Cue 99 / 1 #")
    await asyncio.sleep(5.0)

    print(f"\n{len(events)} active/pending-cue events:")
    for e in events[:30]:
        print("  ", e)
    advanced = len({e for e in events}) > 2
    print("\nADVANCED THROUGH MULTIPLE CUES:" , advanced)

    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
