r"""Probe: can magic-sheet ITEMS (shapes) be placed over OSC?

probe_magic_sheet_create.py proved sheet CREATION works over OSC
(`Magic_Sheet 90 #`, count 0->1, notify push). This probes item placement
into that sheet, then deletes the probe sheet (double-# confirm).

Run: .venv\Scripts\python.exe scripts\probe_magic_sheet_items.py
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
    c = EosClient(HOST, port=PORT, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.subscribe(True)

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if "/ms" in addr:
            print(f"  RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def try_cmd(cmd: str) -> None:
        print(f"TX newcmd: {cmd}")
        try:
            await c.newcmd(cmd, verify=True)
            print("   accepted")
        except Exception as exc:  # noqa: BLE001
            print(f"   rejected: {exc}")
        await asyncio.sleep(0.4)

    await c.go_live()
    await try_cmd("Magic_Sheet 90 #")  # ensure the probe sheet exists

    print("\n=== item-placement guesses (all hypotheses) ===")
    for cmd in (
        "Magic_Sheet 90 Group 1 #",
        "Magic_Sheet 90 Object Group 1 #",
        "Magic_Sheet 90 Item 1 Group 1 #",
        "Magic_Sheet 90 Rectangle Group 1 #",
    ):
        await try_cmd(cmd)

    print("\n=== does the GET now serve more than count/uid/label? ===")
    for addr in ("/eos/get/ms/count", "/eos/get/ms/index/0",
                 "/eos/get/ms/90", "/eos/get/ms/90/object/count"):
        print(f"TX {addr}")
        await c.send(addr)
        await asyncio.sleep(0.8)

    print("\n=== cleanup: delete the probe sheet ===")
    await try_cmd("Delete Magic_Sheet 90 # #")
    await c.send("/eos/get/ms/count")
    await asyncio.sleep(0.8)

    await c.close()
    print("done")


asyncio.run(main())
