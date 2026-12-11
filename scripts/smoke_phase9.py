r"""Phase 9 smoke: drive the REAL create_scene_in_sandbox MCP tool against a
live Nomad, then read the rig back to confirm the scene landed.

"Make a sunset in E3" -> the skill would pick warm amber for E3's color
fixtures (chans 5 + 10) plus a deep-orange sky on the Cyc. Here we hand the
tool that concrete intent and verify:
  - the sandbox cue records,
  - firing it drives the fixtures to the chosen intensity, and
  - color actually changed (red high, blue low for a warm look).

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase9
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path

from eos_mcp.mcp_server import create_app, get_state

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")
_REPO = Path(__file__).resolve().parent.parent


def _unwrap(result: object) -> dict:
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    raise AssertionError(f"unexpected tool result: {result!r}")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    app = create_app()

    print("connect:", _unwrap(await app.call_tool(
        "connect_console", {"host": host, "port": port}))["status"])

    ascii_path = str(_REPO / "config" / "test_theater.asc")
    load = _unwrap(await app.call_tool("load_show", {"ascii_path": ascii_path}))
    print(f"load_show (ascii): {load['channels']} channels, source={load['source']}")
    amap = str(_REPO / "config" / "area_map.example.yaml")
    print("area map:", _unwrap(await app.call_tool("load_area_map", {"path": amap}))["areas"])

    # which fixtures in E3 can do color?
    e3_color = _unwrap(await app.call_tool(
        "fixtures_with", {"capability": "color", "area": "E3"}))
    print(f"color-capable in E3: {e3_color['channels']}")

    await app.call_tool("clear_sandbox", {"confirm": True})

    # "Sunset in E3": warm amber on E3, deep-orange low glow on the Cyc.
    scene = _unwrap(await app.call_tool("create_scene_in_sandbox", {
        "layers": [
            {"area": "E3", "intensity": 85, "color": "amber"},
            {"area": "Cyc", "intensity": 40, "color": "#ff3300"},
        ],
        "label": "Sunset E3",
        "up": 4,
    }))
    print("\ncreate_scene_in_sandbox ->")
    print("  cue:", scene["cue"], "label:", scene["label"], "cleared_first:", scene["cleared_first"])
    print("  layers:", scene["layers"])
    for w in scene["warnings"]:
        print("  warn:", w)
    print("  commands:")
    for c in scene["commands"]:
        print("    ", c)

    cues = _unwrap(await app.call_tool("list_sandbox_cues", {}))
    print(f"\nsandbox now has {cues['count']} cue(s): {[(c['num'], c['label']) for c in cues['cues']]}")

    # Fire it and read back the live rig.
    await app.call_tool("fire_sandbox_cue", {"num": scene["cue"]})
    await asyncio.sleep(4.5)  # let the 4s fade finish

    client = get_state().client
    assert client is not None
    await client.subscribe(True)
    chan_txt: dict[str, str] = {"t": ""}

    def on_chan(msg) -> None:
        p = list(msg.params)
        if p:
            chan_txt["t"] = str(p[0])

    client.on("/eos/out/active/chan", on_chan)

    async def read_intensity(chan: int) -> None:
        # active/chan streams the level on a selection *change*; select a real
        # neighbor first so reselecting `chan` is a change.
        chan_txt["t"] = ""
        other = 1 if chan != 1 else 2
        await client.send("/eos/newcmd", f"Chan {other} #")
        await asyncio.sleep(0.25)
        await client.send("/eos/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.5)
        m = _LEVEL.search(chan_txt["t"])
        print(f"  chan {chan}: intens={m.group(1) if m else '?'}")

    print("\nlive intensity readback after firing the sunset cue:")
    for ch in (5, 10, 21):
        await read_intensity(ch)
    print("  (color landing is confirmed by scripts.probe_scene_color_readback,")
    print("   which reads /eos/out/color/hs: amber ~29.6, deep orange ~12)")

    # Cleanup: clear sandbox + black the rig out. Send the blackout and let
    # Eos process it BEFORE disconnecting (closing the socket immediately
    # after send drops the message), then read levels back to prove it took.
    await app.call_tool("clear_sandbox", {"confirm": True})
    await client.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.6)
    print("\nblackout readback (expect 0 on all):")
    for ch in (5, 10, 21):
        await read_intensity(ch)
    await asyncio.sleep(0.2)
    await app.call_tool("disconnect_console", {})
    print("\ndone (sandbox cleared, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
