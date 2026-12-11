r"""Live smoke through the real MCP: build a searchlight (Circle 901, a focus
effect that sweeps BOTH pan and tilt) on the USR movers, fire it, and confirm
via inspect_channels that pan AND tilt actually move (Ballyhoo 909 is pan-only
— see docs/eos-osc-findings.md — so Circle is the right "searchlight").

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_searchlight
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from eos_mcp.mcp_server import create_app, get_state

_REPO = Path(__file__).resolve().parent.parent
SEARCHLIGHT = 901  # Circle — drives pan + tilt


def _u(r: object) -> dict:
    if isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict):
        return r[1]
    if isinstance(r, dict):
        return r
    raise AssertionError(repr(r))


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    app = create_app()
    print("connect:", _u(await app.call_tool("connect_console", {"host": host, "port": port}))["status"])
    load = _u(await app.call_tool("load_show", {}))
    print(f"load_show: {load['channels']} channels, {load.get('effects')} effects")
    await app.call_tool("load_area_map", {"path": str(_REPO / "config" / "area_map.example.yaml")})

    movers = _u(await app.call_tool("fixtures_with", {"capability": "focus"}))["channels"]
    print(f"focus (mover) channels: {movers}")

    await app.call_tool("clear_sandbox", {"confirm": True})
    await asyncio.sleep(0.4)

    res = _u(await app.call_tool("create_effect_cue", {
        "effect": SEARCHLIGHT, "area": "USR", "intensity": 80,
        "label": "Searchlight", "up": 1,
    }))
    print(f"\ncreate_effect_cue -> cue {res['cue']} '{res['label']}' on {res['channels']}")
    for w in res["warnings"]:
        print("  warn:", w)

    await app.call_tool("fire_sandbox_cue", {"num": res["cue"]})
    await asyncio.sleep(0.5)

    insp = _u(await app.call_tool("inspect_channels", {"channels": movers[:4], "settle": 3.0}))
    print("\n--- inspect movers while the searchlight runs ---")
    pan_ok = tilt_ok = False
    for ch in insp["channels"]:
        moving = ch["moving"]
        print(f"  chan {ch['channel']}: intensity={ch['intensity']} moving={moving}")
        names = " ".join(moving).lower()
        pan_ok = pan_ok or "pan" in names
        tilt_ok = tilt_ok or "tilt" in names

    print(f"\nsearchlight sweeps pan: {pan_ok}, tilt: {tilt_ok} "
          f"-> {'PASS' if (pan_ok and tilt_ok) else 'FAIL'}")

    # cleanup
    client = get_state().client
    await app.call_tool("clear_sandbox", {"confirm": True})
    sel = "+".join(str(c) for c in movers)
    await client.send("/eos/newcmd", f"Chan {sel} Effect #")
    await client.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.4)
    await app.call_tool("disconnect_console", {})
    print("done (sandbox cleared, effect removed, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
