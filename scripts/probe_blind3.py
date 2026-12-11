r"""Decisive test: with LIVE released to 0 (nothing to mask the read), can we
read a cue's stored levels in BLIND? Compare chan 10 across cue 1 (stored 100)
and cue 2 (stored 30) — if blind reports 100 vs 30 while live is 0, cue
contents ARE readable over OSC without firing. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_blind3
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LVL = re.compile(r"\[\s*([\w.]+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    chan_txt = {"t": ""}
    last_cmd = {"t": ""}
    c.on("/eos/out/active/chan", lambda m: chan_txt.__setitem__("t", str(list(m.params)[0]) if m.params else ""))
    c.on("/eos/out/cmd", lambda m: last_cmd.__setitem__("t", str(list(m.params)[0]) if m.params else ""))

    async def nc(s: str) -> None:
        await c.send("/eos/newcmd", s); await asyncio.sleep(0.35)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0); await asyncio.sleep(0.04)
        await c.send(f"/eos/key/{k}", 0.0); await asyncio.sleep(0.3)

    async def level(ch: int) -> str:
        chan_txt["t"] = ""
        await c.send("/eos/newcmd", f"Chan {ch} #"); await asyncio.sleep(0.5)
        m = _LVL.search(chan_txt["t"])
        return m.group(1) if m else f"?({chan_txt['t'][:20]})"

    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await nc("Chan 10 Thru 13 At Full #")
    await nc("Record Cue 99 / 1 #")
    await nc("Chan 10 At 30 #")
    await nc("Record Cue 99 / 2 #")
    # RELEASE live fully to 0 so nothing masks the blind read
    await nc("Go_To_Cue Out Time 0 #")
    print(f"\nlive released. live chan 10 = {await level(10)} (expect 0)")

    await key("blind")
    await nc("Cue 99 / 1 #")
    print(f"echo: {last_cmd['t'][:30]!r}")
    b1_10 = await level(10)
    b1_11 = await level(11)
    print(f"  BLIND cue 1: chan10={b1_10} chan11={b1_11}  (expect 100, 100)")
    await nc("Cue 99 / 2 #")
    b2_10 = await level(10)
    b2_11 = await level(11)
    print(f"  BLIND cue 2: chan10={b2_10} chan11={b2_11}  (expect 30, 100-tracked)")

    await key("live")
    live_10 = await level(10)
    print(f"\nback live: chan10={live_10} (expect still 0 — untouched)")

    print("\n=== VERDICT ===")
    works = b1_10 == "100" and b2_10 == "30"
    print(f"  blind reads cue-1 chan10=100 AND cue-2 chan10=30: {works}")
    print(f"  -> cue contents readable over OSC WITHOUT firing: {works}")

    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await nc("Delete Cue 99 / 1 Thru 99 / 9999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
