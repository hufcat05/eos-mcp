r"""Phase 15 live smoke: rig evolution end-to-end against Nomad.

Story: load the rig -> hang a new mover (patch_fixture, with an address
collision on purpose) -> reload and watch the DIFF + impact notes ->
integrate it into an area (update_area_map on a temp copy of the map) ->
change the rig behind the cache's back and watch a write tool's staleness
probe catch it.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase15
"""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}: {name}  {detail}")


def unwrap(res) -> dict:
    structured = res[1] if isinstance(res, tuple) else res
    if isinstance(structured, dict) and "result" in structured:
        return structured["result"]
    return structured


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    reset_state_for_tests()
    app = create_app()
    state = get_state()

    await app.call_tool("connect_console", {"host": host})
    client = state.client

    # make sure the smoke's scratch channel is clear, and start from a fresh
    # snapshot so the diff story is deterministic
    await app.call_tool("unpatch_fixture", {"channels": [62]})
    from eos_mcp import eos_rig

    snap = eos_rig.snapshot_path(state.settings.snapshot_dir, client.host, client.port)
    snap.unlink(missing_ok=True)

    # the by-type inheritance note needs a palette on the existing movers —
    # record one (split set/record commands, per findings) and clean up later
    await client.go_live()
    await client.newcmd("Chan 10 Thru 12 At 50 #")
    await asyncio.sleep(0.4)
    await client.newcmd("Record Focus_Palette 7 Label SMOKE7 # #")
    await asyncio.sleep(0.5)
    await client.newcmd("Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.3)

    print("=== 1. first load -> first snapshot ===")
    r1 = unwrap(await app.call_tool("load_show", {}))
    check("first load records a snapshot", r1["rig_changes"].get("first_snapshot") is True,
          f"(channels={r1['channels']})")

    print("=== 2. hang a new mover, colliding with an existing address ===")
    # use a temp COPY of the bundled area map so the repo file is untouched
    tmp_map = Path(tempfile.gettempdir()) / "eos_smoke_area_map.yaml"
    shutil.copyfile(
        Path(__file__).resolve().parent.parent / "config" / "area_map.example.yaml",
        tmp_map,
    )
    await app.call_tool("load_area_map", {"path": str(tmp_map)})
    rp = unwrap(await app.call_tool(
        "patch_fixture",
        {"channels": [62], "manufacturer": "Martin",
         "model": "Mac Aura Standard", "address": 401},  # 401 = existing strip
    ))
    check("patch succeeded", rp["ok"] is True)
    check("address collision warned", any("ALREADY IN USE" in w for w in rp["warnings"]),
          f"(warnings={[w[:60] for w in rp['warnings']]})")
    check("unmapped-channel nudge", any("update_area_map" in w for w in rp["warnings"]))

    print("=== 3. reload -> diff + impact notes ===")
    r2 = unwrap(await app.call_tool("load_show", {}))
    rc = r2["rig_changes"]
    check("diff says chan 62 added", rc.get("changed") is True
          and 62 in rc.get("diff", {}).get("added", []), f"(diff={rc.get('diff')})")
    check("impact: by-type palette inheritance", any("same type" in w for w in r2["warnings"]),
          f"(warnings={[w[:70] for w in r2['warnings']]})")

    print("=== 4. integrate it: update_area_map persists ===")
    ru = unwrap(await app.call_tool(
        "update_area_map", {"area": "E3", "add_channels": [62]}
    ))
    check("area updated + persisted", 62 in ru["channels"], f"(E3={ru['channels']})")
    res = unwrap(await app.call_tool("resolve_area", {"area": "E3"}))
    check("E3 now resolves the new mover", 62 in res["channels"])

    print("=== 5. staleness: rig changes behind the cache's back ===")
    # unpatch chan 62 'at the desk' WITHOUT going through the tools that sync
    # the cache (raw newcmd in the Patch display)
    await client.press_key("patch", settle=0.2)
    await client.press_key("patch", settle=0.2)
    await client.newcmd("Chan 62 Unpatch # #")
    await asyncio.sleep(0.5)
    await client.press_key("live", settle=0.2)
    rs = unwrap(await app.call_tool(
        "set_channels", {"channels": [10], "intensity": 40}
    ))
    check("write tool caught the stale cache",
          any("rig changed" in w for w in rs["warnings"])
          and any("reloaded" in w for w in rs["warnings"]),
          f"(warnings={[w[:70] for w in rs['warnings']]})")
    check("cache is fresh again (62 gone)", state.show.channel(62) is None)

    print("=== cleanup ===")
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await client.newcmd("Delete Focus_Palette 7 # #")
    await asyncio.sleep(0.3)
    tmp_map.unlink(missing_ok=True)
    snap.unlink(missing_ok=True)
    await app.call_tool("disconnect_console", {})

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")


if __name__ == "__main__":
    asyncio.run(main())
