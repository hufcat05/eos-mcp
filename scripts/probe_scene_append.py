r"""Reproduce: does a second create_scene_in_sandbox append a new cue or
overwrite cue 1? Also checks next_cue_number / count directly.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_scene_append
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from eos_mcp.eos_sandbox import Sandbox
from eos_mcp.mcp_server import create_app, get_state

_REPO = Path(__file__).resolve().parent.parent


def _u(result: object) -> dict:
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    raise AssertionError(repr(result))


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    app = create_app()
    await app.call_tool("connect_console", {"host": host, "port": port})
    await app.call_tool(
        "load_show", {"ascii_path": str(_REPO / "config" / "test_theater.asc")}
    )
    await app.call_tool(
        "load_area_map", {"path": str(_REPO / "config" / "area_map.example.yaml")}
    )
    await app.call_tool("clear_sandbox", {"confirm": True})
    await asyncio.sleep(0.5)

    client = get_state().client
    sb = Sandbox(client, 99)
    print("start count:", await sb.count())

    r1 = _u(await app.call_tool("create_scene_in_sandbox", {
        "layers": [{"area": "E3", "intensity": 80, "color": "amber"}],
        "label": "Scene A",
    }))
    print(f"scene A recorded as cue {r1['cue']}")
    await asyncio.sleep(0.5)
    print("  count after A:", await sb.count())
    print("  next_cue_number would be:", await sb.next_cue_number())

    r2 = _u(await app.call_tool("create_scene_in_sandbox", {
        "layers": [{"area": "Cyc", "intensity": 50, "color": "blue"}],
        "label": "Scene B",
    }))
    print(f"scene B recorded as cue {r2['cue']}")
    await asyncio.sleep(0.5)

    cues = _u(await app.call_tool("list_sandbox_cues", {}))
    print(f"\nsandbox cues now: {[(c['num'], c['label']) for c in cues['cues']]}")
    print("EXPECT: [(1.0, 'Scene A'), (2.0, 'Scene B')]")
    print("BUG if: only [(1.0, 'Scene B')] (B overwrote A)")

    await app.call_tool("clear_sandbox", {"confirm": True})
    await client.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.4)
    await app.call_tool("disconnect_console", {})


if __name__ == "__main__":
    asyncio.run(main())
