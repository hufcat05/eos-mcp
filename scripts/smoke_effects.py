r"""Live smoke for the effect tools through the real MCP: load effects, find
the rainbow, build a rainbow-chase sandbox cue on the strips, fire it, and
confirm the color actually cycles.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_effects
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from eos_mcp.mcp_server import create_app, get_state

_REPO = Path(__file__).resolve().parent.parent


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
    print(f"load_show (live): {load['channels']} channels, {load.get('effects')} effects")
    await app.call_tool("load_area_map", {"path": str(_REPO / "config" / "area_map.example.yaml")})

    fx = _u(await app.call_tool("list_effects", {}))
    rainbow = next((e for e in fx["effects"] if e["label"] == "Rainbow RGB"), None)
    print(f"effects available: {fx['count']}; Rainbow RGB = {rainbow['num'] if rainbow else '??'}")
    print("  color effects:", [e["num"] for e in fx["effects"] if e["drives"] == "color"])

    await app.call_tool("clear_sandbox", {"confirm": True})
    await asyncio.sleep(0.4)

    res = _u(await app.call_tool("create_effect_cue", {
        "effect": rainbow["num"], "area": "Cyc", "intensity": 100,
        "label": "Rainbow Cyc", "up": 2,
    }))
    print(f"\ncreate_effect_cue -> cue {res['cue']} '{res['label']}' on {res['channels']}")
    for w in res["warnings"]:
        print("  warn:", w)
    for c in res["commands"]:
        print("   ", c)

    cues = _u(await app.call_tool("list_sandbox_cues", {}))
    print(f"sandbox now: {[(c['num'], c['label']) for c in cues['cues']]}")

    # fire + confirm the color cycles on a strip
    await app.call_tool("fire_sandbox_cue", {"num": res["cue"]})
    client = get_state().client
    await client.subscribe(True)
    hs: list = []
    client.on("/eos/out/color/hs", lambda m: hs.append(tuple(list(m.params)[:2])))
    await asyncio.sleep(0.3)
    await client.send("/eos/newcmd", "Chan 21 #")
    await asyncio.sleep(2.5)
    distinct = len({(round(h), round(s)) for h, s in hs})
    print(f"\ndistinct hues on a strip while the cue runs: {distinct} -> chase runs: {distinct > 2}")

    await app.call_tool("clear_sandbox", {"confirm": True})
    await client.send("/eos/newcmd", "Chan 21 Thru 23 Effect #")
    await client.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.4)
    await app.call_tool("disconnect_console", {})
    print("\ndone (sandbox cleared, effect removed, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
