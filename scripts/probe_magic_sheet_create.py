r"""Probe: can a magic SHEET (or its items) be CREATED over OSC?

Rule 5: "magic sheet drawing is UI-only" is a hypothesis until probed.
Known (probe_magic_sheet.py): /eos/get/ms serves count/uid/label only.
Unknown: whether command-line/key forms can create a sheet or place items.
If a sheet were creatable+drawable over OSC, the task-#3 fixture capture
could be fully automated (rule 2); if not, drawing stays a documented
manual step.

Tries, with count readback after each attempt:
  - Magic_Sheet keyword forms in Live and in the browser context
  - /eos/key/magic_sheet display open (x2) then blind-style creation
  - direct /eos/ms/... address guesses

Run: .venv\Scripts\python.exe scripts\probe_magic_sheet_create.py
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

    count = {"n": None}

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr == "/eos/out/get/ms/count":
            count["n"] = m.params[0]
        if "/ms" in addr or "Error" in str(list(m.params)):
            print(f"  RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def ms_count(label: str) -> None:
        await c.send("/eos/get/ms/count")
        await asyncio.sleep(0.8)
        print(f"  [{label}] ms count = {count['n']}")

    async def try_cmd(cmd: str) -> None:
        print(f"TX newcmd: {cmd}")
        try:
            await c.newcmd(cmd, verify=True)
            print("   accepted")
        except Exception as exc:  # noqa: BLE001 — probes report everything
            print(f"   rejected: {exc}")
        await asyncio.sleep(0.5)

    await ms_count("baseline")

    print("\n=== keyword forms in Live ===")
    await c.go_live()
    for cmd in ("Magic_Sheet 90 #", "Magic_Sheet 90 Label Probe #",
                "Create Magic_Sheet 90 #"):
        await try_cmd(cmd)
    await ms_count("after Live keyword forms")

    print("\n=== magic sheet display open, then keyword forms ===")
    for key in ("magic_sheet", "magicsheet", "ms"):
        print(f"TX key: {key} x2")
        try:
            await c.press_key(key)
            await c.press_key(key)
        except Exception as exc:  # noqa: BLE001
            print(f"   key error: {exc}")
        await asyncio.sleep(0.5)
    for cmd in ("Magic_Sheet 90 #", "90 #"):
        await try_cmd(cmd)
    await ms_count("after display-context forms")

    print("\n=== direct address guesses ===")
    for addr in ("/eos/ms/90/create", "/eos/set/ms/90", "/eos/ms/90"):
        print(f"TX {addr}")
        await c.send(addr)
        await asyncio.sleep(0.8)
    await ms_count("after direct addresses")

    await c.go_live()
    await c.close()
    print("\ndone — if every count stayed the same, creation over OSC "
          "remains 'no way found yet' (drawing stays a manual step)")


asyncio.run(main())
