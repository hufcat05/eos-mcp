r"""Set up scratch decimal groups on Nomad for the manual test (task #5).

Creates one integer group and three decimal sub-groups on the bundled test
rig's dimmers, labeled so the tester can recognize them, and LEAVES them on
the console (unlike probe_decimal_groups.py, which cleans up after itself).

    .venv\Scripts\python.exe scripts\setup_decimal_groups.py            # create
    .venv\Scripts\python.exe scripts\setup_decimal_groups.py --cleanup  # delete
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000

CREATE = [
    "Chan 1 + 2 Record Group 97 #",
    "Group 97 Label Practice_Pair #",
    "Chan 1 Record Group 97.1 #",
    "Group 97.1 Label Practice_Left #",
    "Chan 2 Record Group 97.21 #",
    "Group 97.21 Label Practice_Right #",
    "Chan 1 + 2 + 3 Record Group 97.31 #",
    "Group 97.31 Label Practice_All #",
]
CLEANUP = [
    "Delete Group 97.31 # #",
    "Delete Group 97.21 # #",
    "Delete Group 97.1 # #",
    "Delete Group 97 # #",
]


async def main() -> None:
    cleanup = "--cleanup" in sys.argv
    c = EosClient(HOST, port=PORT, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.go_live()
    for cmd in (CLEANUP if cleanup else CREATE):
        print("TX:", cmd)
        await c.newcmd(cmd, verify=True)
        await asyncio.sleep(0.3)
    await c.close()
    print("cleaned up" if cleanup else
          "created groups 97 / 97.1 / 97.21 / 97.31 (Practice_*)")


asyncio.run(main())
