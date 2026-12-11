r"""Probe round 5: display-context READBACK mechanics (task #4, rule 5).

Established so far (rounds 2-4): per-user cmd echo carries a display
prefix ('LIVE: ' / 'BLIND: ' / 'Patch Channel: ') — but only ON CHANGE;
an idempotent key press (Live while in Live) appeared to echo nothing.
A verification/readback design needs answers to:

  R1. Does /eos/user/2/key/clear_cmdline elicit an echo with the CURRENT
      prefix (a passive, side-effect-free "which display am I in" read on
      our own empty line)? Test from Live AND from Blind.
  R2. Idempotent press: Blind while already in Blind — echo or silence?
      (Round 4 suggested silence; confirm deliberately.)
  R3. A non-command tab for the console screen: held-tab 27 (color
      picker) — any OSC-observable signal at all? (Expected: none —
      the tool must then be HONEST that focus is unverifiable.)
  R4. After a console-screen tab is focused (tab 12), does /eos/user/-1
      key live bring the console's command line back to 'LIVE: '?
      (The "get the desk back to normal" path; round 4 saw it from
      patch — reconfirm from the tab-27 state.)

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_key_display5.py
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
    print("ping:", await c.ping(timeout=3.0), "| user:", c.user)
    await c.subscribe(True)

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/cmd", "/eos/out/user")):
            print(f"    RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def section(label: str) -> None:
        print(f"\n--- {label} ---")
        await asyncio.sleep(0.2)

    async def user_key(user: str, name: str, val: float) -> None:
        await c.send(f"/eos/user/{user}/key/{name}", val)
        await asyncio.sleep(0.1)

    async def held_tab(user: str, digits: str) -> None:
        await user_key(user, "tab", 1.0)
        for d in digits:
            await user_key(user, d, 1.0)
            await user_key(user, d, 0.0)
        await user_key(user, "tab", 0.0)
        await asyncio.sleep(1.5)

    await section("setup: user2 LIVE (echo only if changing)")
    await c.press_key("live")
    await asyncio.sleep(1.0)

    await section("R1a: user2 clear_cmdline from LIVE — prefix echo?")
    await c.press_key("clear_cmdline")
    await asyncio.sleep(1.5)

    await section("R1b: user2 to BLIND (change echo expected)")
    await c.press_key("blind")
    await asyncio.sleep(1.0)

    await section("R1c: user2 clear_cmdline from BLIND — prefix echo?")
    await c.press_key("clear_cmdline")
    await asyncio.sleep(1.5)

    await section("R2: user2 press BLIND while in BLIND — echo or silence?")
    await c.press_key("blind")
    await asyncio.sleep(1.5)

    await section("R2b: back to LIVE")
    await c.press_key("live")
    await asyncio.sleep(1.0)

    await section("R3: console held-tab 27 (color picker) — any signal?")
    await held_tab("-1", "27")

    await section("R4: console held-tab 12 (patch) then key live — line back to LIVE?")
    await held_tab("-1", "12")
    await user_key("-1", "live", 1.0)
    await user_key("-1", "live", 0.0)
    await asyncio.sleep(1.5)

    await c.close()
    print("\ndone")


asyncio.run(main())
