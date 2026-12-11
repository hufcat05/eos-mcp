r"""Set up the key/display manual test (docs/manual-tests/key-display.md).

Puts the CONSOLE's visible screen into the "a previous session left the
desk somewhere weird" state the manual test starts from:

  1. the console user's display goes to BLIND
  2. the Color Picker tab (27) is focused on the visible screen

Both are done through the same client methods the MCP tools use
(set_display / open_tab), so running this script is itself a live check
of the new surface. Nothing here touches levels, cues, or the show file.

Expected observable state after running: the console monitor shows Blind
with the color picker focused, and the command line reads BLIND.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\setup_key_display.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.subscribe(True)

    print("1. console screen -> BLIND (operator-visible, that's the point)")
    echo = await c.set_display("blind", console_screen=True)
    print(f"   echo: {echo!r}"
          + ("" if echo else "  (silent — the desk was already in Blind)"))

    print("2. focus the Color Picker tab (27) on the console screen")
    echo = await c.open_tab(27)
    print(f"   echo: {echo!r}  (tab 27 emits nothing over OSC — expected; "
          "confirm on the monitor)")

    await c.close()
    print("\nSetup done. Expected on the console monitor: BLIND on the "
          "command line, color picker focused.\n"
          "Now run the manual test in docs/manual-tests/key-display.md.")


asyncio.run(main())
