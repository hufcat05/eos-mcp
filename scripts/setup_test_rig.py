r"""Build the bundled test rig in a live Nomad show over OSC — no ASCII import.

This reproduces `config/test_theater.asc` (the "real-export" mixed rig the
area_map.example.yaml is tuned to) by patching real library fixtures over OSC
instead of importing the file through Nomad's UI file-picker. It mirrors the
`patch_fixture` MCP tool: navigate to Patch, `Type`/`At`/`Label`, return to
Live, then READ BACK every channel to confirm the type resolved (a wrong
library name fails SILENTLY on Eos, so read-back is mandatory — rule 4/5).

Prereq: Nomad running, OSC RX TCP 9000 + OSC TX enabled, SLIP unchecked
(OSC 1.0). Run from the repo root:

    .\.venv\Scripts\python.exe -m scripts.setup_test_rig

Library names are version-sensitive. If a row reads back FAIL, the model/manuf
string didn't match THIS Nomad's library — adjust NAME candidates below and
re-run (idempotent), or fall back to importing config/test_theater.asc.

Env overrides: EOS_HOST, EOS_PORT, EOS_MODE.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_patch import (
    patch_address_command,
    patch_label_command,
    patch_type_command,
)
from eos_mcp.eos_show import ShowLoader

# One row per fixture group. address = STARTING address; a Thru range
# auto-offsets each fixture's footprint (so 10-13 @ 201 with a 14-ch Aura
# lands 201/215/229/243, matching the .asc). manuf/model must match the Eos
# library; read-back confirms.
RIG = [
    # channels,           manuf,    model,                     addr, label
    ([1, 2, 3, 4],   "Generic",      "Dimmer",                     1, "Wash"),
    ([5],            "ETC_Fixtures", "S4_LED_Lustr+_Direct",     101, "Lustr DSC"),
    ([10, 11, 12, 13], "Martin",     "Mac Aura Standard",        201, "Mover"),
    ([21, 22, 23],   "ETC_Fixtures", "ColorSource_Linear_1_Direct", 401, "Strip"),
]

GROUPS = [
    ("Chan 1 Thru 4 Record Group 1 Label Conventionals #", 1),
    ("Chan 10 Thru 13 Record Group 5 Label Movers #", 5),
    ("Chan 21 Thru 23 Record Group 6 Label Strips #", 6),
]


async def _patch_nav(client: EosClient, *, into: bool) -> None:
    key = "patch" if into else "live"
    for _ in range(2 if into else 1):
        await client.press_key(key, settle=0.2)


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    print(f"connecting to {host}:{port} (OSC {mode}) ...")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))
    loader = ShowLoader(client)

    try:
        # --- patch each fixture group in the Patch display ---
        # Order matters for idempotency: assign types, then PARK every channel
        # at a far-apart temp address, then set the real addresses. Parking
        # first means a re-run (where multi-cell fixtures already sit at
        # overlapping addresses) can't hit a conflict that silently drops an
        # address to 0 (Eos refuses to move a fixture onto an in-use slot).
        await _patch_nav(client, into=True)
        for channels, manuf, model, _addr, _label in RIG:
            await client.newcmd(patch_type_command(channels, manuf, model))
            await asyncio.sleep(0.3)
        park = 8001
        for channels, *_ in RIG:
            for ch in channels:
                await client.newcmd(patch_address_command([ch], park))
                park += 50
                await asyncio.sleep(0.15)
        for channels, _manuf, _model, addr, label in RIG:
            await client.newcmd(patch_address_command(channels, addr))
            await asyncio.sleep(0.2)
            await client.newcmd(patch_label_command(channels, label))
            await asyncio.sleep(0.2)
        await _patch_nav(client, into=False)

        # --- read back EVERY channel to confirm the type resolved ---
        print("\n--- patch read-back ---")
        all_ok = True
        for channels, manuf, _model, _addr, _label in RIG:
            for ch in channels:
                part = await loader.get_patch(ch, 1)
                got_m = (part.manufacturer if part else "") or ""
                got_md = (part.model if part else "") or ""
                # Readback renders underscores as spaces (ETC_Fixtures ->
                # "ETC Fixtures"), so normalize before comparing.
                req = manuf.lower().replace("_", " ")
                got = got_m.lower().replace("_", " ")
                ok = bool(got) and (req in got or got in req)
                all_ok = all_ok and ok
                flag = "OK  " if ok else "FAIL"
                print(
                    f"  [{flag}] chan {ch:>2}: {got_m} {got_md} "
                    f"@ {part.address if part else '-'}"
                )

        # --- record groups (from Live) ---
        print("\n--- groups ---")
        await client.press_key("live", settle=0.2)
        await client.newcmd("Clear #")
        await asyncio.sleep(0.2)
        for cmd, gnum in GROUPS:
            await client.newcmd(cmd)
            await asyncio.sleep(0.4)
            print(f"  recorded group {gnum}")

        print("\nDONE." if all_ok else "\nDONE WITH FAILURES — adjust names + re-run.")
        if not all_ok:
            print("Any FAIL row = that model/manuf didn't match this Nomad's "
                  "library. Fix NAME candidates in RIG, or import the .asc.")
    finally:
        await client.close()
        print("closed")


if __name__ == "__main__":
    asyncio.run(main())
