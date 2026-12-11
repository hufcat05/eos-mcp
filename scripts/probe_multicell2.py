r"""Probe round 2: multicell detection, cell-count discovery, cell color.

Round 1 (probe_multicell.py) DISPROVED "no per-cell readback": selecting a
cell streams that cell's own values, and the active/chan text switches
personality to `Fixture_Internal_Parts ..._Pixel @ <cell addr>` — a clean
cell-vs-master discriminator. `Chan N.3 #` is an alias (echoes as Cell 3).

What the tooling still needs, live:

  A. `Cell 1` on a NON-multicell channel (dimmer chan 1, mover chan 12):
     error? silent? — this is the cheap "is it multicell?" detection test.
  B. Cell bounds on the 18-cell bar: Cell 18 (last), Cell 19 (past the
     end), Cell 0 — error, clamp, or silent? -> cell-COUNT discovery.
  C. Cell RANGE selection text (`Cell 2 Thru 4 #`) — what does active/chan
     show (first cell? something else)?
  D. Per-cell COLOR readback: give cell 3 a distinct color, then select
     cell 1 vs cell 3 — do the color wheels + /eos/out/color/hs track the
     selected cell?

Self-contained: repatches the bar on scratch chan 96 @ 8601, cleans up.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_multicell2.py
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
CHAN = 96
ADDR = 8601
CAPTURE = Path(__file__).with_name("multicell_capture2.json")


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    print("ping:", await c.ping(timeout=3.0), "| user:", c.user)
    await c.subscribe(True)

    captured: list[dict] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/active", "/eos/out/color",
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

    # ------------------------------------------------------- setup: repatch
    await section("setup: repatch the bar on chan 96")
    await c.set_display("patch")
    await cmd(f"Chan {CHAN} Type Showline SL_Bar_660_RGBW_8B_18_Grp_MC #")
    await cmd(f"Chan {CHAN} At {ADDR} #")
    await c.set_display("live")

    # ----------------------------------------------------------------- A
    await section("A1: Cell 1 on a DIMMER (chan 1) — the detection test")
    await cmd("Chan 1 Cell 1 #")
    await asyncio.sleep(1.0)
    await section("A2: Cell 1 on a MOVER (chan 12, Mac Aura)")
    await cmd("Chan 12 Cell 1 #")
    await asyncio.sleep(1.0)

    # ----------------------------------------------------------------- B
    await section("B: cell bounds on the 18-cell bar")
    for cell in (18, 19, 25, 0):
        await cmd(f"Chan {CHAN} Cell {cell} #")
        await asyncio.sleep(1.0)

    # ----------------------------------------------------------------- C
    await section("C: cell RANGE selection text")
    await cmd(f"Chan {CHAN} Cell 2 Thru 4 #")
    await asyncio.sleep(1.0)

    # ----------------------------------------------------------------- D
    await section("D: per-cell COLOR — cell 3 red, cell 1 blue, then select each")
    await cmd(f"Chan {CHAN} Cell 3 At 30 #")
    await cmd(f"Chan {CHAN} Cell 3 Red 100 #")
    await cmd(f"Chan {CHAN} Cell 3 Green 0 #")
    await cmd(f"Chan {CHAN} Cell 3 Blue 0 #")
    await cmd(f"Chan {CHAN} Cell 1 At 10 #")
    await cmd(f"Chan {CHAN} Cell 1 Red 0 #")
    await cmd(f"Chan {CHAN} Cell 1 Green 0 #")
    await cmd(f"Chan {CHAN} Cell 1 Blue 100 #")
    for cell in (1, 3):
        await section(f"D-select: Cell {cell} (expect its own color)")
        await cmd(f"Chan {CHAN} Cell {cell} #")
        await asyncio.sleep(1.5)

    # ------------------------------------------------------------ cleanup
    await section("cleanup")
    await cmd(f"Chan {CHAN} Cell 1 Thru 18 At 0 #")
    await cmd(f"Chan {CHAN} At Out #")
    await c.set_display("patch")
    await cmd(f"Delete Chan {CHAN} # #")
    await c.set_display("live")

    CAPTURE.write_text(json.dumps(captured, indent=1), encoding="utf-8")
    print(f"\nfull verbatim capture -> {CAPTURE}")
    await c.close()
    print("done")


asyncio.run(main())
