r"""Probe round 3: cell selection across MULTIPLE channels + master At.

set_channels wants to accept `cells` with a multi-channel selection
("sweep the first three cells of both bars"), but `Chan 96 + 97 Cell 1
Thru 3 At 50 #` is UNVERIFIED syntax. Two bars on 96/97, one experiment:

  A. `Chan 96 + 97 Cell 1 Thru 3 At 50 #` — accepted? Do the cells land
     on BOTH bars (verify by selecting cells on each and reading back)?
  B. `Chan 96 Thru 97 Cell 2 At 70 #` — Thru form across channels.
  C. Master `At` with cells lit: does `Chan 96 At 80 #` (master) coexist
     with per-cell levels (the master scales cells on these profiles)?
     Read master + a cell after.

Self-contained: patches both bars, cleans up both.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_multicell3.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000
CHANS = (96, 97)
ADDRS = (8601, 8701)
CAPTURE = Path(__file__).with_name("multicell_capture3.json")


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    print("ping:", await c.ping(timeout=3.0), "| user:", c.user)
    await c.subscribe(True)

    captured: list[dict] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/active/chan", "/eos/out/active/wheel/1",
                            "/eos/out/cmd", "/eos/out/user")):
            rec = {"address": addr, "params": list(m.params)}
            captured.append(rec)
            print(f"    RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def section(label: str) -> None:
        print(f"\n--- {label} ---")
        captured.append({"section": label})
        await asyncio.sleep(0.3)

    async def cmd(s: str, *, verify: bool = True) -> None:
        print(f"  TX {s}")
        try:
            await c.newcmd(s, verify=verify)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    !! {exc}")
        await asyncio.sleep(0.8)

    await section("setup: patch bars on 96 + 97")
    await c.set_display("patch")
    for chan, addr in zip(CHANS, ADDRS, strict=True):
        await cmd(f"Chan {chan} Type Showline SL_Bar_660_RGBW_8B_18_Grp_MC #")
        await cmd(f"Chan {chan} At {addr} #")
    await c.set_display("live")

    await section("A: multi-channel cell set — Chan 96 + 97 Cell 1 Thru 3 At 50")
    await cmd("Chan 96 + 97 Cell 1 Thru 3 At 50 #")
    for chan in CHANS:
        for cell in (1, 3, 4):
            await cmd(f"Chan {chan} Cell {cell} #")
            await asyncio.sleep(0.6)

    await section("B: Thru across channels — Chan 96 Thru 97 Cell 2 At 70")
    await cmd("Chan 96 Thru 97 Cell 2 At 70 #")
    for chan in CHANS:
        await cmd(f"Chan {chan} Cell 2 #")
        await asyncio.sleep(0.6)

    await section("C: master At with cells lit — Chan 96 At 80, then read")
    await cmd("Chan 96 At 80 #")
    await cmd("Chan 96 #")          # master readback
    await asyncio.sleep(1.0)
    await cmd("Chan 96 Cell 2 #")   # cell readback (does master At change it?)
    await asyncio.sleep(1.0)

    await section("cleanup: all out, unpatch both")
    for chan in CHANS:
        await cmd(f"Chan {chan} Cell 1 Thru 18 At 0 #")
        await cmd(f"Chan {chan} At Out #")
    await c.set_display("patch")
    for chan in CHANS:
        await cmd(f"Delete Chan {chan} # #")
    await c.set_display("live")

    CAPTURE.write_text(json.dumps(captured, indent=1), encoding="utf-8")
    print(f"\nfull verbatim capture -> {CAPTURE}")
    await c.close()
    print("done")


asyncio.run(main())
