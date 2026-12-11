r"""Probe: multicell fixtures — patch one on Nomad + hunt per-cell readback.

Task #1 (live-test backlog). Verified facts from the 2026-08-01 real-console
session (NOT re-probed here, but REPRODUCED so we have captures): cell-level
control works (`Chan N Cell a Thru b At x #`), the MASTER channel's Intens
readback lies at 0, cells are not patch parts, cell params latch across cue
playback.

The open hypothesis this probe attacks (rule 5 — "no per-cell readback
found yet" is a hypothesis, not a fact):

  H1. Implicit output follows OUR user's selection (phase-14 fact) — so
      selecting a single cell (`Chan N Cell 3 #`) should stream that
      CELL's params on /eos/out/active/chan + /eos/out/active/wheel/*.
      Set every cell to a DIFFERENT level first; if the wheel values track
      the selected cell, per-cell readback exists.
  H2. Cells might be addressable as decimal channels (`Chan 96.3 #`,
      `/eos/get/patch/96.3/1`) — the channel display shows cells that way.
      Watch the echo for silent reinterpretation.
  H3. The master's active/chan TEXT may carry cell info worth parsing.

Sequence (self-contained, self-cleaning):
  1. Patch a Showline SL Bar 660 (18-cell) on scratch chan 96 @ far address
     over OSC (candidate names probed; silent failure -> read back).
  2. Reproduce the master-lies capture: all cells full, read master.
  3. Per-cell readback experiments (distinct level per cell).
  4. Latching sanity + cleanup: cells out, unpatch 96, back to Live.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_multicell.py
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
ADDR = 8601  # far from everything (test rig tops out well below)
CAPTURE = Path(__file__).with_name("multicell_capture.json")

# Exact string from the real venue's patch first, then shorter variants.
TYPE_CANDIDATES = [
    ("Showline", "SL_Bar_660_RGBW_8B_18_Grp_MC"),
    ("Showline", "SL_BAR_660_RGBW_8B_18_Grp_MC"),
    ("Philips", "SL_Bar_660_RGBW_8B_18_Grp_MC"),
    ("Showline", "SL_Bar_660"),
]


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    print("ping:", await c.ping(timeout=3.0), "| user:", c.user)
    await c.subscribe(True)

    captured: list[dict] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/active", "/eos/out/color",
                            "/eos/out/get/patch", "/eos/out/cmd",
                            "/eos/out/user")):
            rec = {"address": addr, "params": list(m.params)}
            captured.append(rec)
            print(f"    RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def section(label: str) -> None:
        print(f"\n--- {label} ---")
        captured.append({"section": label})  # marker, kept in the capture
        await asyncio.sleep(0.3)

    async def cmd(s: str, *, verify: bool = True) -> None:
        print(f"  TX {s}")
        try:
            await c.newcmd(s, verify=verify)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    !! {exc}")
        await asyncio.sleep(0.6)

    async def read_patch_base() -> list:
        """Direct patch get for CHAN part 1; return the base-chunk args."""
        found: list = []

        def grab(m) -> None:
            if m.address.startswith(f"/eos/out/get/patch/{CHAN}/1/list/0"):
                found.extend(m.params)

        c.on("/eos/out/get/patch/", grab)
        try:
            await c.send(f"/eos/get/patch/{CHAN}/1")
            await asyncio.sleep(1.2)
        finally:
            c.off("/eos/out/get/patch/", grab)
        return found

    # ------------------------------------------------------------ 1. patch
    await section("1. patch the multicell bar over OSC (Patch display)")
    echo = await c.set_display("patch")
    print(f"  patch display echo: {echo!r}")
    resolved: tuple[str, str] | None = None
    for manuf, model in TYPE_CANDIDATES:
        await cmd(f"Chan {CHAN} Type {manuf} {model} #")
        base = await read_patch_base()
        print(f"    patch base after Type {manuf} {model}: {base!r}")
        # base chunk carries the personality strings when the type resolved
        if any(isinstance(a, str) and "660" in a for a in base):
            resolved = (manuf, model)
            break
    if resolved is None:
        print("\n!! no candidate name resolved — library hunt needed; "
              "aborting before level experiments (channel left unpatched)")
        await cmd(f"Delete Chan {CHAN} # #")
        await c.set_display("live")
        await c.close()
        return
    print(f"  => RESOLVED: {resolved[0]} / {resolved[1]}")
    await cmd(f"Chan {CHAN} At {ADDR} #")
    base = await read_patch_base()
    print(f"  patch base with address: {base!r}")
    await c.set_display("live")

    # -------------------------------------------- 2. master-lies reproduction
    await section("2. all cells full; read the MASTER (expect Intens lie=0)")
    await cmd(f"Chan {CHAN} Cell 1 Thru 18 At 100 #")
    await cmd(f"Chan {CHAN} #")  # select master -> implicit output
    await asyncio.sleep(1.5)

    # ------------------------------------------ 3. per-cell readback hunt
    await section("3a. distinct level per cell (10,20,...,60 on cells 1-6)")
    for cell, level in [(1, 10), (2, 20), (3, 30), (4, 40), (5, 50), (6, 60)]:
        await cmd(f"Chan {CHAN} Cell {cell} At {level:02d} #")

    await section("3b. H1: select single cells — do the wheels show the "
                  "CELL's own level?")
    for cell in (1, 3, 6):
        mark = len(captured)
        await cmd(f"Chan {CHAN} Cell {cell} #")
        await asyncio.sleep(1.5)
        recent = captured[mark:]
        wheels = [r for r in recent if "/active/wheel/" in r.get("address", "")]
        chans = [r for r in recent if r.get("address", "").endswith("/active/chan")]
        print(f"    cell {cell}: active/chan={ [r['params'] for r in chans] } "
              f"wheel1={ next((r['params'] for r in wheels if r['address'].endswith('/1')), None) }")

    await section("3c. H2: decimal-channel forms (watch for reinterpretation)")
    await cmd(f"Chan {CHAN}.3 #")
    print(f"  TX /eos/get/patch/{CHAN}.3/1")
    await c.send(f"/eos/get/patch/{CHAN}.3/1")
    await asyncio.sleep(1.2)

    await section("3d. H3: master selection text with mixed cell levels")
    await cmd(f"Chan {CHAN} #")
    await asyncio.sleep(1.5)

    # ------------------------------------------------------- 4. cleanup
    await section("4. cleanup: cells out, unpatch, Live")
    await cmd(f"Chan {CHAN} Cell 1 Thru 18 At 0 #")
    await cmd(f"Chan {CHAN} At Out #")
    await c.set_display("patch")
    await cmd(f"Delete Chan {CHAN} # #")
    await c.set_display("live")

    CAPTURE.write_text(json.dumps(captured, indent=1), encoding="utf-8")
    print(f"\nlast-section verbatim capture -> {CAPTURE}")
    await c.close()
    print("done")


asyncio.run(main())
