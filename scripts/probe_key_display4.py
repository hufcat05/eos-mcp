r"""Probe round 4: WHO does a held-tab tab-open affect? (task #4, rule 5)

Round 3 proved held-tab + digits opens tab 12 (Patch) for user 2 (label
gate passed) — but the 'Patch Channel: ' echo arrived on USER 1's line,
suggesting tab FOCUS may be shared-screen (single physical display)
even when the gesture is sent as user 2. And the user -1 held-tab test
showed nothing — possibly because the tab was already focused.

This round runs each experiment from a KNOWN state (both users pressed
to Live first) and tests BOTH users' command-line context after each
gesture:

  E1. both-live baseline, then user2 held-tab 12:
        - user 2 label-gate (expect Patch)
        - user 1 label-gate via /eos/user/1/newcmd (does the CONSOLE
          user's context flip too? that's the operator-impact question)
  E2. restore both to Live; then user -1 held-tab 12 from clean state:
        - watch /eos/out/user/1/cmd for 'Patch Channel: '
        - user 2 label-gate (expect NOT Patch — isolation)
  E3. restore both to Live; confirm both prefixes read 'LIVE'.

Labels touched are immediately restored. No playback keys.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_key_display4.py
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

    echoes: list[tuple[str, str]] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith(("/eos/out/cmd", "/eos/out/user")):
            params = list(m.params)
            echoes.append((addr, str(params[0]) if params else ""))
            print(f"    RX {addr}  {params}")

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

    async def both_live(label: str) -> None:
        await section(f"{label}: both users to LIVE")
        await c.press_key("live")                    # user 2 (client-routed)
        await user_key("-1", "live", 1.0)
        await user_key("-1", "live", 0.0)
        await asyncio.sleep(1.2)

    async def label_gate_user2() -> bool:
        try:
            await c.newcmd("Chan 1 Label Probe_KD #", verify=True)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"    user2 label-gate: NOT Patch ({exc})")
            return False
        await c.newcmd("Chan 1 Label #", verify=True)
        print("    user2 label-gate: IN Patch (set + restored)")
        return True

    async def label_gate_user1() -> None:
        """Console user's context, via their own command line. We read the
        result off /eos/out/user/1/cmd (error text or accepted echo)."""
        echoes.clear()
        await c.send("/eos/user/1/newcmd", "Chan 1 Label Probe_K1 #")
        await asyncio.sleep(1.2)
        texts = [t for (a, t) in echoes if a == "/eos/out/user/1/cmd"]
        verdict = "no echo"
        for t in texts:
            if "Error" in t:
                verdict = f"REJECTED ({t.strip()!r}) -> user 1 NOT in Patch"
            elif "Label" in t:
                verdict = f"accepted ({t.strip()!r}) -> user 1 IN Patch"
        print(f"    user1 label-gate: {verdict}")
        if "IN Patch" in verdict:
            await c.send("/eos/user/1/newcmd", "Chan 1 Label #")
            await asyncio.sleep(0.8)

    # ---------------------------------------------------------------- E1
    await both_live("E1 setup")
    await section("E1: user2 held-tab 12")
    await held_tab("2", "12")
    await label_gate_user2()
    await label_gate_user1()

    # ---------------------------------------------------------------- E2
    await both_live("E2 setup")
    await section("E2: user -1 held-tab 12 from clean state")
    echoes.clear()
    await held_tab("-1", "12")
    u1 = [t for (a, t) in echoes if a in ("/eos/out/user/1/cmd", "/eos/out/cmd")]
    print(f"    console-line echoes during gesture: {u1!r}")
    await label_gate_user2()  # expect NOT Patch (isolation)
    await label_gate_user1()  # expect IN Patch if -1 held-tab worked

    # ---------------------------------------------------------------- E3
    await both_live("E3 cleanup")
    await section("E3: final prefixes (send a bare clear to elicit echoes)")
    echoes.clear()
    await asyncio.sleep(0.5)
    print("    (see LIVE echoes above from the both-live presses)")

    await c.close()
    print("\ndone")


asyncio.run(main())
