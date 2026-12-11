r"""Set up Nomad for capturing the magic-sheet importer's test fixture.

Everything OSC-drivable is automated here (rule 2): scratch groups —
including a decimal sub-group — and the empty magic sheet itself
(creation over OSC verified by probe_magic_sheet_create.py). Only DRAWING
the items and EXPORTING the XML remain manual: no OSC form found for
either (probed — see eos-osc-findings.md).

    .venv\Scripts\python.exe scripts\setup_magic_sheet_fixture.py
    .venv\Scripts\python.exe scripts\setup_magic_sheet_fixture.py --cleanup

After running, draw + export per docs/manual-tests/magic-sheet-import.md,
then save the export as tests/fixtures/magic_sheet_nomad_capture.xml.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000
SHEET = 95

CREATE = [
    # scratch groups on the bundled test rig (chans 1-4 dimmers, 21-23 strips)
    "Chan 1 + 2 Record Group 95 #",
    "Group 95 Label Fixture_Front #",
    "Chan 3 + 4 Record Group 96 #",
    "Group 96 Label Fixture_Back #",
    "Chan 21 Thru 23 Record Group 98 #",
    "Group 98 Label Fixture_Ring #",
    "Chan 21 Record Group 98.1 #",
    "Group 98.1 Label Fixture_Ring_A #",
    # the sheet itself — creatable over OSC (probe-verified)
    f"Magic_Sheet {SHEET} #",
    f"Magic_Sheet {SHEET} Label Importer_Fixture #",
]
CLEANUP = [
    f"Delete Magic_Sheet {SHEET} # #",
    "Delete Group 98.1 # #",
    "Delete Group 98 # #",
    "Delete Group 96 # #",
    "Delete Group 95 # #",
]


async def main() -> None:
    cleanup = "--cleanup" in sys.argv
    c = EosClient(HOST, port=PORT, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.go_live()
    for cmd in (CLEANUP if cleanup else CREATE):
        print("TX:", cmd)
        try:
            await c.newcmd(cmd, verify=True)
        except Exception as exc:  # noqa: BLE001
            print("  !!", exc)
        await asyncio.sleep(0.3)
    await c.close()
    if cleanup:
        print("cleaned up (sheet + groups removed)")
    else:
        print(f"ready: groups 95/96/98/98.1 (Fixture_*) + empty magic "
              f"sheet {SHEET} — now draw the items and export (see the "
              f"manual doc)")


asyncio.run(main())
