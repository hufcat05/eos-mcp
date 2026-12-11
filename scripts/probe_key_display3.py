r"""Probe round 3: opening a SPECIFIC TAB over OSC (task #4, rule 5).

Round 2 (as consumer user 2) established: `Tab 12 #` is silently
REINTERPRETED as `Chan 12 #` (and evades newcmd verify because 'Chan'
collides with recent legitimate commands), and tab-press + digits +
enter composes `Chan 12 #` on the command line — the tab KEY press
itself produced no visible effect. Remaining hypotheses before "haven't
found a way yet":

  H1. Tab is a HELD MODIFIER: /eos/key/tab 1.0 (hold), digit presses,
      then tab 0.0 (release) — the physical [Tab]+number gesture.
  H2. An address form: /eos/user/2/tab/12 or /eos/key/tab with a numeric
      argument (undocumented; cheap to try, silent failure expected).
  H3. Console user (-1) held-tab — observable if Tab 12 (Patch) focuses
      the patch display and flips their cmd prefix to 'Patch Channel:'.

Ground truth for "did the Patch tab open for user 2": the label-gate
(channel Label only works from the Patch display). Tab 12 = Patch on
Eos's fixed tab numbering.

Also captured: the effects display's cmd-echo prefix for user 2
(press 'effect' x2) — completes the display-readback map (Live/Blind/
Patch/Effects) for the upcoming tool.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_key_display3.py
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

    async def in_patch_display() -> bool:
        try:
            await c.newcmd("Chan 1 Label Probe_KD #", verify=True)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    label-gate: NOT in Patch ({exc})")
            return False
        await c.newcmd("Chan 1 Label #", verify=True)
        print("    label-gate: IN Patch (label set + restored)")
        return True

    async def tap(name: str) -> None:
        addr = c.key_address(name)
        await c.send(addr, 1.0)
        await asyncio.sleep(0.03)
        await c.send(addr, 0.0)
        await asyncio.sleep(0.12)

    # ---------------------------------------------------------------- H1
    await section("H1: user2 HOLD tab, press 1 then 2, release tab")
    tab_addr = c.key_address("tab")
    await c.send(tab_addr, 1.0)          # hold
    await asyncio.sleep(0.15)
    await tap("1")
    await tap("2")
    await c.send(tab_addr, 0.0)          # release
    await asyncio.sleep(1.5)
    h1 = await in_patch_display()
    print(f"    => held-tab 12 opened Patch for user 2: {h1}")
    await c.press_key("live")
    await asyncio.sleep(1.0)

    # ---------------------------------------------------------------- H2
    if not h1:
        await section("H2a: /eos/user/2/tab/12 (undocumented address form)")
        await c.send("/eos/user/2/tab/12")
        await asyncio.sleep(1.5)
        h2a = await in_patch_display()
        print(f"    => /eos/user/2/tab/12 opened Patch: {h2a}")
        await c.press_key("live")
        await asyncio.sleep(1.0)

        await section("H2b: /eos/key/tab with numeric arg 12.0")
        await c.send(c.key_address("tab"), 12.0)
        await asyncio.sleep(0.05)
        await c.send(c.key_address("tab"), 0.0)
        await asyncio.sleep(1.5)
        h2b = await in_patch_display()
        print(f"    => key/tab arg 12 opened Patch: {h2b}")
        await c.press_key("live")
        await asyncio.sleep(1.0)

    # ---------------------------------------------------------------- H3
    await section("H3: console user (-1) HOLD tab + 1 2 — watch "
                  "/eos/out/user/1/cmd for a 'Patch Channel:' prefix")
    for name, val in (("tab", 1.0), ("1", 1.0), ("1", 0.0),
                      ("2", 1.0), ("2", 0.0), ("tab", 0.0)):
        await c.send(f"/eos/user/-1/key/{name}", val)
        await asyncio.sleep(0.1)
    await asyncio.sleep(1.5)

    await section("H3 cleanup: console user back to LIVE (key live)")
    await c.send("/eos/user/-1/key/live", 1.0)
    await asyncio.sleep(0.03)
    await c.send("/eos/user/-1/key/live", 0.0)
    await asyncio.sleep(1.5)

    # ------------------------------------------------------- effects echo
    await section("Effects display prefix for user 2: press 'effect' x2")
    await c.press_key("effect")
    await c.press_key("effect")
    await asyncio.sleep(1.5)

    await section("back to LIVE")
    await c.press_key("live")
    await asyncio.sleep(1.0)

    await c.close()
    print("\ndone")


asyncio.run(main())
