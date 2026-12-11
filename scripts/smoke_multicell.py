r"""Live smoke: multicell cell-aware tooling (task #1) via the REAL tools.

Drives the actual MCP tool surface (create_app + call_tool) against a live
Nomad — the same code path the skill uses — and checks every promise:

  1. patch_fixture puts an 18-cell Showline bar on scratch chan 96 @ 8601
  2. set_channels(cells=...) lights cells 1-9, zeros 10-18 (the
     'half stuck on' look)
  3. inspect_channels auto-detects multicell, discovers 18 cells, reports
     the per-cell truth (1-9 at 100, 10-18 at 0) and the master-readback
     warning — while the MASTER reads 0 (the trap that used to mean
     'the bar is dark')
  4. set_channels cells color: cells 1-3 green — per-cell color reads back
  5. a plain dimmer stays plain (no fabricated cells)
  6. cleanup: cells zeroed, bar unpatched, console back on Live

RESULT: PASS/FAIL per check, summary at the end. Self-cleaning.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\smoke_multicell.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

HOST = "127.0.0.1"
PORT = 9000
CHAN = 96
ADDR = 8601

checks: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def unwrap(result: object) -> dict:
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    raise AssertionError(f"unexpected result shape: {result!r}")


async def main() -> None:
    from eos_mcp.mcp_server import create_app, reset_state_for_tests

    reset_state_for_tests()
    app = create_app()
    print("connect")
    await app.call_tool("connect_console", {"host": HOST, "port": PORT})

    try:
        print("\n1. patch the bar")
        r = unwrap(await app.call_tool("patch_fixture", {
            "channels": [CHAN], "manufacturer": "Showline",
            "model": "SL_Bar_660_RGBW_8B_18_Grp_MC", "address": ADDR,
        }))
        check("patch_fixture resolved the personality",
              "660" in str(r), str(r.get("channels", r))[:90])

        print("\n2. half the bar on via cells")
        r = unwrap(await app.call_tool("set_channels", {
            "channels": [CHAN], "cells": list(range(1, 10)), "intensity": 100,
        }))
        check("cells 1-9 command", "Cell 1 Thru 9" in " ".join(r["commands"]),
              str(r["commands"]))
        check("latching note present", any("LATCH" in n for n in r.get("notes", [])))
        r = unwrap(await app.call_tool("set_channels", {
            "channels": [CHAN], "cells": list(range(10, 19)), "intensity": 0,
        }))
        check("cells 10-18 zeroed command",
              "Cell 10 Thru 18" in " ".join(r["commands"]))

        print("\n3. inspect: per-cell truth vs the lying master")
        r = unwrap(await app.call_tool("inspect_channels", {
            "channels": [CHAN], "settle": 0.6,
        }))
        entry = r["channels"][0]
        check("multicell auto-detected", entry.get("multicell") is True)
        check("cell count discovered = 18", entry.get("cell_count") == 18,
              str(entry.get("cell_count")))
        cells = {c["cell"]: c.get("intensity") for c in entry.get("cells", [])}
        check("cells 1-9 read 100",
              all(cells.get(k) == 100.0 for k in range(1, 10)),
              str({k: cells.get(k) for k in range(1, 10)}))
        check("cells 10-18 read 0",
              all(cells.get(k) == 0.0 for k in range(10, 19)),
              str({k: cells.get(k) for k in range(10, 19)}))
        check("master Intens reads 0 while cells are lit (the trap)",
              entry.get("intensity") in (0, 0.0), str(entry.get("intensity")))
        check("master-readback warning present",
              "does not reflect" in entry.get("note", ""))

        print("\n4. per-cell color")
        unwrap(await app.call_tool("set_channels", {
            "channels": [CHAN], "cells": [1, 2, 3], "color": "green",
        }))
        r = unwrap(await app.call_tool("inspect_channels", {
            "channels": [CHAN], "settle": 0.6, "cells": [1, 3, 5],
        }))
        entry = r["channels"][0]
        cell_hs = {c["cell"]: (c.get("color_hs") or {}).get("hue")
                   for c in entry.get("cells", [])}
        greens = [cell_hs.get(1), cell_hs.get(3)]
        check("cells 1+3 read green (hue ~120)",
              all(h is not None and 100 <= h <= 140 for h in greens),
              str(cell_hs))

        print("\n5. a plain dimmer stays plain")
        r = unwrap(await app.call_tool("inspect_channels", {
            "channels": [1], "settle": 0.6,
        }))
        entry = r["channels"][0]
        check("no fabricated cells on chan 1",
              "multicell" not in entry and "cells" not in entry)

    finally:
        print("\n6. cleanup")
        try:
            await app.call_tool("set_channels", {
                "channels": [CHAN], "cells": list(range(1, 19)), "intensity": 0,
            })
            await app.call_tool("unpatch_fixture", {
                "channels": [CHAN], "release_level": True,
            })
        except Exception as exc:  # noqa: BLE001
            print(f"  cleanup issue (finish by hand if needed): {exc}")
        await app.call_tool("disconnect_console", {})

    failed = [c for c in checks if not c[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(checks) - len(failed)}/{len(checks)})")
    if failed:
        sys.exit(1)


asyncio.run(main())
