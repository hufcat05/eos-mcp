r"""Follow-up to probe_active_cue4: what EXACTLY does the console emit when NO
cue is active? probe4 proved the connect dump sends BOTH the numeric form
(/eos/out/active/cue/99/2) AND a bare /eos/out/active/cue 1.0 (a completion
percent, NOT "no cue") — so bare-means-none is wrong and we need the real
none-active signature before fixing the parser.

Phases:
  A. conn2 connected + subscribed, parked on 99/2 (setup_diagnose ran).
  B. conn1 fires Go_To_Cue Out — log every /eos/out/*cue* message conn2 sees.
  C. fresh conn3 connects while the console is OUT — log its dump's cue
     messages (what does "no active cue" look like at connect time?).
  D. restore 99/2 and confirm the change push again.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue5
"""

from __future__ import annotations

import asyncio
import os
import time

from eos_mcp.eos_osc import EosClient

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))


def cue_logger(tag: str, t0: list[float]):
    def _on(m) -> None:  # noqa: ANN001
        if "/cue" in m.address or "cue" in m.address.rsplit("/", 1)[-1]:
            dt = time.monotonic() - t0[0]
            print(f"  [{tag}] +{dt:6.3f}s  {m.address}  {list(m.params)!r}")

    return _on


async def main() -> None:
    conn1 = EosClient(HOST, port=PORT, mode="1.0")
    await conn1.connect()
    await conn1.subscribe(True)
    await conn1.newcmd("Go_To_Cue 99 / 2 Time 0 #")
    await asyncio.sleep(0.6)

    conn2 = EosClient(HOST, port=PORT, mode="1.0")
    t0 = [time.monotonic()]
    conn2.on("/eos/out", cue_logger("conn2", t0))
    await conn2.connect()
    await conn2.subscribe(True)
    await asyncio.sleep(1.0)
    print(f"A: parked 99/2; conn2.active_cue = {conn2.active_cue}")

    print("\nB: firing Go_To_Cue Out — conn2's view:")
    t0[0] = time.monotonic()
    await conn1.newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(2.0)
    print(f"   conn2.active_cue = {conn2.active_cue}")

    print("\nC: fresh conn3 connects while console is OUT — its dump:")
    conn3 = EosClient(HOST, port=PORT, mode="1.0")
    t3 = [time.monotonic()]
    conn3.on("/eos/out", cue_logger("conn3", t3))
    await conn3.connect()
    t3[0] = time.monotonic()
    await asyncio.sleep(2.0)
    print(f"   conn3.active_cue = {conn3.active_cue}")

    print("\nD: restore 99/2 — conn2's view:")
    t0[0] = time.monotonic()
    await conn1.newcmd("Go_To_Cue 99 / 2 Time 0 #")
    await asyncio.sleep(2.0)
    print(f"   conn2.active_cue = {conn2.active_cue}")

    await conn3.close()
    await conn2.close()
    await conn1.close()


if __name__ == "__main__":
    asyncio.run(main())
