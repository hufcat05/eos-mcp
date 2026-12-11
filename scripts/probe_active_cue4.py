r"""Re-verify — assuming NOTHING — how/when Eos reports the ACTIVE cue.

Why: the 2026-07-09 owner manual test hit a cold active-cue cache. The
operator session, connected to a console parked on 99/2, read active_cue=None
in BOTH diagnostic phases, and the tool falsely declared "no cue is running".
The previously "verified" model (fresh connect + first /eos/subscribe 1
re-emits the active cue) is therefore suspect. This probe replays the real
sequences and logs EVERY /eos/out message around each subscribe, with
timestamps, so we see exactly what the console volunteers and when.

Phases:
  A. conn1: park playback on 99/2 (cues must exist — run scripts.setup_diagnose
     first). conn1 STAYS OPEN, like a real second client.
  B. conn2: fresh connect. Log 3s BEFORE any subscribe (does anything arrive
     unsubscribed?), then subscribe(1) and log 6s. Report cached active_cue.
  C. conn2: subscribe 0 -> wait -> subscribe 1. Log 6s. (Findings claim this
     re-emits nothing — re-verify.)
  D. conn1 fires Go_To_Cue 99/1 then 99/2 while conn2 only listens — does the
     cross-connection push arrive?
  E. conn2 hard close, brand-new EosClient, connect + subscribe. Log 6s.
     (The exact "fresh connect" claim, repeated with another client open.)

Usage: .\.venv\Scripts\python.exe -m scripts.probe_active_cue4
"""

from __future__ import annotations

import asyncio
import os
import time

from eos_mcp.eos_osc import EosClient

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))

# Chatty streams that would drown the log; we only note their first arrival.
NOISY = ("/eos/out/ping", "/eos/out/wheel", "/eos/out/switch", "/eos/out/cmd")


class BurstLog:
    def __init__(self) -> None:
        self.rows: list[tuple[float, str, str]] = []
        self.t0 = time.monotonic()
        self._noisy_seen: set[str] = set()

    def reset(self) -> None:
        self.rows.clear()
        self._noisy_seen.clear()
        self.t0 = time.monotonic()

    def __call__(self, m) -> None:  # noqa: ANN001 — OscMessage
        addr = m.address
        for n in NOISY:
            if addr.startswith(n):
                if n in self._noisy_seen:
                    return
                self._noisy_seen.add(n)
                addr = f"{addr}  [first of noisy family, rest suppressed]"
                break
        params = ", ".join(repr(p) for p in list(m.params)[:4])
        self.rows.append((time.monotonic() - self.t0, addr, params))

    def dump(self, title: str) -> None:
        print(f"\n--- {title} ({len(self.rows)} messages) ---")
        for dt, addr, params in self.rows:
            print(f"  +{dt:6.3f}s  {addr}  ({params})")
        if not self.rows:
            print("  (nothing)")


async def main() -> None:
    # Phase A — park 99/2 on a separate, persistent connection.
    conn1 = EosClient(HOST, port=PORT, mode="1.0")
    await conn1.connect()
    await conn1.subscribe(True)
    await conn1.newcmd("Go_To_Cue 99 / 2 Time 0 #")
    await asyncio.sleep(0.6)
    print(f"A: conn1 parked 99/2; conn1.active_cue = {conn1.active_cue}")

    # Phase B — fresh conn2, full burst logging.
    conn2 = EosClient(HOST, port=PORT, mode="1.0")
    log = BurstLog()
    conn2.on("/eos/out", log)
    await conn2.connect()
    log.reset()
    print("\nB: conn2 connected, NOT subscribed — listening 3s")
    await asyncio.sleep(3.0)
    log.dump("B1: unsubscribed window")
    print(f"    conn2.active_cue = {conn2.active_cue}")

    log.reset()
    await conn2.subscribe(True)
    await asyncio.sleep(6.0)
    log.dump("B2: after FIRST /eos/subscribe 1")
    print(f"    conn2.active_cue = {conn2.active_cue}")

    # Phase C — subscribe toggle.
    await conn2.subscribe(False)
    await asyncio.sleep(1.0)
    log.reset()
    await conn2.subscribe(True)
    await asyncio.sleep(6.0)
    log.dump("C: after subscribe 0 -> 1 toggle")
    print(f"    conn2.active_cue = {conn2.active_cue}")

    # Phase D — cross-connection push.
    log.reset()
    await conn1.newcmd("Go_To_Cue 99 / 1 Time 0 #")
    await asyncio.sleep(1.0)
    await conn1.newcmd("Go_To_Cue 99 / 2 Time 0 #")
    await asyncio.sleep(2.0)
    log.dump("D: conn1 fired 99/1 then 99/2; conn2 listening")
    print(f"    conn2.active_cue = {conn2.active_cue}")

    # Phase E — hard reconnect of conn2 while conn1 stays open.
    await conn2.close()
    conn3 = EosClient(HOST, port=PORT, mode="1.0")
    log3 = BurstLog()
    conn3.on("/eos/out", log3)
    await conn3.connect()
    log3.reset()
    await conn3.subscribe(True)
    await asyncio.sleep(6.0)
    log3.dump("E: brand-new client, connect + first subscribe")
    print(f"    conn3.active_cue = {conn3.active_cue}")

    await conn3.close()
    await conn1.close()


if __name__ == "__main__":
    asyncio.run(main())
