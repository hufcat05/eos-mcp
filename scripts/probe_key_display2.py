r"""Probe round 2: /eos/key display surface AS THE CONSUMER (OSC user 2).

Round 1 (probe_key_display.py) accidentally ran as the CONSOLE user
(EosClient defaults user=None; the MCP server passes user=2 from
settings). Its findings therefore describe the console user's own
navigation: display prefix in the cmd echo ('LIVE: ' / 'BLIND: ' /
'Patch Channel: '), softkeys following the display, /eos/out/event/state
toggling 1 (Live) / 0 (Blind, Patch), and `Tab 12 #` being SILENTLY
REINTERPRETED as `Chan 12 #`.

This round replicates the real consumer sequence — EosClient(user=2),
exactly how mcp_server connects — and answers:

  Q1. As user 2, does OUR display prefix arrive on /eos/out/user/2/cmd
      while the console user's (un-prefixed /eos/out/cmd + user/1) stays
      put? Does /eos/out/event/state follow OUR display or the console's?
  Q2. Does newcmd 'Tab 12 #' verify=True RAISE on the reinterpretation
      (round 1 output was truncated)? Then: /eos/user/2/key/tab + digit
      keys + enter — does that open a tab for user 2, and is the patch
      label-gate satisfied?
  Q3. /eos/user/-1/key/blind: console user's display moves (echo on
      un-prefixed /eos/out/cmd shows BLIND prefix?) while user 2 stays in
      Live?

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_key_display2.py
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
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)  # the consumer's user
    await c.connect()
    print("ping:", await c.ping(timeout=3.0), "| user:", c.user)
    await c.subscribe(True)

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/cmd", "/eos/out/user",
                            "/eos/out/event", "/eos/out/softkey")):
            print(f"    RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def section(label: str) -> None:
        print(f"\n--- {label} ---")
        await asyncio.sleep(0.2)

    async def in_patch_display() -> bool:
        try:
            await c.newcmd("Chan 1 Label Probe_KD #", verify=True)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    label-gate: NOT in Patch ({exc})")
            return False
        await c.newcmd("Chan 1 Label #", verify=True)
        print("    label-gate: IN Patch (label set + restored)")
        return True

    await section("Q1a: user2 press BLIND — whose echoes move?")
    await c.press_key("blind")
    await asyncio.sleep(1.5)

    await section("Q1b: user2 press LIVE")
    await c.press_key("live")
    await asyncio.sleep(1.5)

    await section("Q1c: user2 PATCH x2 + label-gate")
    await c.press_key("patch")
    await c.press_key("patch")
    await asyncio.sleep(1.5)
    await in_patch_display()

    await section("Q1d: user2 back to LIVE")
    await c.press_key("live")
    await asyncio.sleep(1.5)

    await section("Q2a: newcmd 'Tab 12 #' verify=True — expect a RAISE "
                  "(round 1 saw silent reinterpretation as Chan 12)")
    try:
        await c.newcmd("Tab 12 #", verify=True)
        print("    !! NO RAISE — verify let the reinterpretation through")
    except Exception as exc:  # noqa: BLE001
        print(f"    verify raised as hoped: {exc}")
    await asyncio.sleep(1.0)

    await section("Q2b: user2 key-composed tab: /key/tab + '1' '2' + enter")
    await c.press_key("tab")
    await c.press_key("1")
    await c.press_key("2")
    await c.press_key("enter")
    await asyncio.sleep(1.5)
    composed = await in_patch_display()
    print(f"    => key-composed Tab 12 opened Patch for user 2: {composed}")

    await section("Q2c: user2 back to LIVE")
    await c.press_key("live")
    await asyncio.sleep(1.0)

    await section("Q3a: /eos/user/-1/key/blind — console display; watch "
                  "un-prefixed /eos/out/cmd + /eos/out/user/1/cmd")
    await c.send("/eos/user/-1/key/blind", 1.0)
    await asyncio.sleep(0.03)
    await c.send("/eos/user/-1/key/blind", 0.0)
    await asyncio.sleep(1.5)

    await section("Q3b: is user 2 still in Live? (label-gate: expect NOT Patch; "
                  "record-from-Blind would error if we were in Blind)")
    await in_patch_display()

    await section("Q3c: restore console user to LIVE")
    await c.send("/eos/user/-1/key/live", 1.0)
    await asyncio.sleep(0.03)
    await c.send("/eos/user/-1/key/live", 0.0)
    await asyncio.sleep(1.5)

    await c.close()
    print("\ndone")


asyncio.run(main())
