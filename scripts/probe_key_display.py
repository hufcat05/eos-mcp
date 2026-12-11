r"""Probe: the /eos/key display-navigation surface (task #4, rule 5).

Questions this probe answers LIVE (nothing here is trusted until observed):

  Q1. Display-state READBACK — after pressing live/blind/patch as our OSC
      user, does ANYTHING on /eos/out/* report which display we are in
      (echo text prefix, an event address, softkey labels)? A tool that
      cannot verify its own navigation would violate rule 4.
  Q2. Opening a SPECIFIC TAB — does `Tab <n> #` work as a command line
      (verify=True catches silent reinterpretation)? If not, does
      /eos/key/tab + digit keys + enter compose on the command line?
  Q3. Console-user navigation — `/eos/user/-1/key/<name>`: is its effect
      on the DESK's display observable over OSC (echo on the un-prefixed
      /eos/out/cmd), and does it leave OUR user's context alone?

Display-context ground truth used for verification (both verified in
earlier phases): channel Label is settable ONLY from the Patch display
(errors in Live), and Record errors from Blind on 3.3.8. The probe uses
the label-gate as its "am I in Patch?" discriminator and restores every
label it touches.

HAZARD discipline: never presses go/stop/back (playback keys). The
console is the local disposable Nomad.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_key_display.py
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

    captured: list[tuple[str, list]] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        # keep the noise: we are hunting for ANY display-state signal
        if addr.startswith("/eos/out/"):
            captured.append((addr, list(m.params)))
            print(f"    RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def quiet(label: str, wait: float = 1.0) -> None:
        print(f"\n--- {label} ---")
        captured.clear()
        await asyncio.sleep(wait)

    async def in_patch_display() -> bool:
        """Ground-truth discriminator: Label works only in Patch."""
        try:
            await c.newcmd("Chan 1 Label Probe_KD #", verify=True)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    label-gate: NOT in Patch ({exc})")
            return False
        # restore: blank the label again (still in Patch if we got here)
        await c.newcmd("Chan 1 Label #", verify=True)
        print("    label-gate: IN Patch (label set + restored)")
        return True

    # ---------------------------------------------------------------- Q1
    await quiet("Q1a: press LIVE (our user) — capture everything", 0.2)
    await c.press_key("live")
    await asyncio.sleep(1.5)

    await quiet("Q1b: press BLIND — capture everything", 0.2)
    await c.press_key("blind")
    await asyncio.sleep(1.5)

    await quiet("Q1c: back to LIVE", 0.2)
    await c.press_key("live")
    await asyncio.sleep(1.5)

    await quiet("Q1d: PATCH x2 — capture + label-gate ground truth", 0.2)
    await c.press_key("patch")
    await c.press_key("patch")
    await asyncio.sleep(1.5)
    await in_patch_display()

    await quiet("Q1e: LIVE from Patch", 0.2)
    await c.press_key("live")
    await asyncio.sleep(1.5)
    await in_patch_display()  # expect NOT in Patch

    # ---------------------------------------------------------------- Q2
    await quiet("Q2a: newcmd 'Tab 12 #' (12 = Patch on Eos) with verify", 0.2)
    try:
        await c.newcmd("Tab 12 #", verify=True)
    except Exception as exc:  # noqa: BLE001
        print(f"    !! Tab keyword: {exc}")
    await asyncio.sleep(1.5)
    tab_cmd_worked = await in_patch_display()
    print(f"    => 'Tab 12 #' opened Patch: {tab_cmd_worked}")

    await quiet("Q2b: back to LIVE", 0.2)
    await c.press_key("live")
    await asyncio.sleep(1.0)

    if not tab_cmd_worked:
        await quiet("Q2c: /eos/key/tab + digit keys + enter", 0.2)
        await c.press_key("tab")
        await c.press_key("1")
        await c.press_key("2")
        await c.press_key("enter")
        await asyncio.sleep(1.5)
        composed = await in_patch_display()
        print(f"    => key-composed Tab 12 opened Patch: {composed}")
        await c.press_key("live")
        await asyncio.sleep(1.0)

    # ---------------------------------------------------------------- Q3
    await quiet("Q3a: /eos/user/-1/key/blind — console user's display", 0.2)
    await c.send("/eos/user/-1/key/blind", 1.0)
    await asyncio.sleep(0.03)
    await c.send("/eos/user/-1/key/blind", 0.0)
    await asyncio.sleep(1.5)

    await quiet("Q3b: our user's context untouched? (label-gate: expect NOT Patch; "
                "then confirm OUR record path still LIVE-gated ok)", 0.2)
    await in_patch_display()  # expect NOT in Patch (we are in Live)

    await quiet("Q3c: restore console user to LIVE via /eos/user/-1", 0.2)
    await c.send("/eos/user/-1/key/live", 1.0)
    await asyncio.sleep(0.03)
    await c.send("/eos/user/-1/key/live", 0.0)
    await asyncio.sleep(1.5)

    await c.close()
    print("\ndone — read the RX lines above for any display-state signal")


asyncio.run(main())
