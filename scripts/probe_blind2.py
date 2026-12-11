r"""Rigorously test reading cue contents in BLIND. Confirms blind state via the
command echo prefix (LIVE:/BLIND:), then dumps ALL /eos/out traffic when
selecting a channel in a blind cue to find where the cue's stored value comes
from. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_blind2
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

    last_cmd = {"t": ""}
    c.on("/eos/out/cmd", lambda m: last_cmd.__setitem__("t", str(list(m.params)[0]) if m.params else ""))
    seen: list = []
    c.on("/eos/out/", lambda m: seen.append((m.address, list(m.params))))

    async def nc(s: str) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(0.35)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.04)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.3)

    # build cue1 (all full), cue2 (move chan10 -> 30; 11-13 track full)
    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await nc("Chan 10 Thru 13 At Full #")
    await nc("Record Cue 99 / 1 #")
    await nc("Chan 10 At 30 #")
    await nc("Record Cue 99 / 2 #")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Chan 10 Thru 13 At 25 #")   # distinct live look = 25

    print(f"\nafter a LIVE command, echo prefix: {last_cmd['t'][:25]!r}")

    print("\n=== enter BLIND, confirm via echo prefix ===")
    await key("blind")
    await nc("Chan 1 #")    # any command to get an echo
    print(f"  after entering blind, echo prefix: {last_cmd['t'][:25]!r}  "
          f"(should start 'BLIND')")

    print("\n=== go to cue 2 in blind, select chan 11 (a TRACKED chan), dump streams ===")
    await nc("Cue 99 / 2 #")
    seen.clear()
    await c.send("/eos/newcmd", "Chan 9997 #"); await asyncio.sleep(0.2)
    await c.send("/eos/newcmd", "Chan 11 #"); await asyncio.sleep(0.8)
    print("  /eos/out traffic on selecting blind chan 11 (cue 2; stored=100 tracked):")
    for a, p in seen:
        if any(k in a.lower() for k in ("active", "chan", "wheel", "color", "cue")):
            print("   ", a, p[:3] if len(p) > 3 else p)

    print("\n=== also: try a direct cue-channel level query ===")
    for addr in (
        "/eos/get/cue/99/2/0/chan",
        "/eos/get/cue/99/2/chan",
        "/eos/get/chan/11/cue/99/2",
    ):
        seen.clear()
        await c.send(addr); await asyncio.sleep(0.4)
        got = [a for a, _ in seen if "out/get" in a]
        print(f"   {addr} -> {got[:3] if got else '(no reply)'}")

    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
