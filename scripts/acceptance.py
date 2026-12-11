r"""End-to-end acceptance + SAFETY harness for a real Eos console (or Nomad).

Exercises the full tool surface and asserts the safety boundary that matters
most on a real board: **AI work never touches the main show until you
promote.** It writes only to the sandbox list (99) and promotes into a
scratch list (98, configurable) — never the real show list (1) — and asserts
list 1's cue count is unchanged throughout.

Rig-agnostic: it discovers color-capable channels from the loaded show rather
than assuming a specific area map, so it runs on any patched rig.

Usage (point at the board; defaults to a local Nomad):
    $env:EOS_HOST="10.0.1.50"   # the console IP (omit for 127.0.0.1)
    .\.venv\Scripts\python.exe -m scripts.acceptance

Override the lists if 98/1 aren't right for your show:
    $env:EOS_SCRATCH_LIST="98"; $env:EOS_SHOW_LIST="1"
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from eos_mcp.eos_sandbox import Sandbox
from eos_mcp.mcp_server import create_app, get_state

_REPO = Path(__file__).resolve().parent.parent
SHOW_LIST = int(os.environ.get("EOS_SHOW_LIST", "1"))      # the real show — must stay untouched
SCRATCH_LIST = int(os.environ.get("EOS_SCRATCH_LIST", "98"))  # promote target (safe)

_failures: list[str] = []


def check(label: str, cond: bool, extra: str = "") -> None:
    tag = "PASS" if cond else "FAIL"
    if not cond:
        _failures.append(label)
    print(f"  [{tag}] {label}{(' (' + extra + ')') if extra else ''}")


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

    print(f"=== eos-mcp acceptance — console {host}:{port}, "
          f"show list {SHOW_LIST} (protected), scratch list {SCRATCH_LIST} ===\n")

    print("connect + load")
    check("connect", _u(await app.call_tool("connect_console", {"host": host, "port": port}))
          ["status"] == "connected")
    # Prefer ASCII for capabilities if a known export exists; else live.
    asc = _REPO / "config" / "test_theater.asc"
    if asc.is_file() and host in ("127.0.0.1", "localhost"):
        load = _u(await app.call_tool("load_show", {"ascii_path": str(asc)}))
    else:
        load = _u(await app.call_tool("load_show", {}))
    check("show loaded with channels", load["channels"] > 0, f"{load['channels']} channels")

    client = get_state().client
    assert client is not None
    show_sb = Sandbox(client, SHOW_LIST)
    scratch_sb = Sandbox(client, SCRATCH_LIST)
    sandbox = Sandbox(client, 99)

    show_before = await show_sb.count()
    scratch_before = await scratch_sb.count()
    print(f"\nbaseline: show list {SHOW_LIST} has {show_before} cues, "
          f"scratch {SCRATCH_LIST} has {scratch_before}")

    # discover color-capable channels (rig-agnostic)
    colored = _u(await app.call_tool("fixtures_with", {"capability": "color"}))["channels"]
    intensity_only = _u(await app.call_tool("list_channels", {}))["channels"]
    some = [c["num"] for c in intensity_only][:4]
    print(f"color-capable channels: {colored[:4]}; sample channels: {some}")

    print("\nclear sandbox, build a small program (sandbox only)")
    await app.call_tool("clear_sandbox", {"confirm": True})
    await asyncio.sleep(0.4)

    scenes = [
        {"label": "Acc Warm", "layers": [{"channels": (colored or some)[:3], "intensity": 80, "color": "amber"}]},
        {"label": "Acc Cool", "layers": [{"channels": (colored or some)[:3], "intensity": 60, "color": "blue"}]},
        {"label": "Acc Wash", "layers": [{"channels": some or colored[:3], "intensity": 50}]},
    ]
    made = []
    for sc in scenes:
        r = _u(await app.call_tool("create_scene_in_sandbox", sc))
        made.append(r["cue"])
        await asyncio.sleep(0.3)
    check("sandbox cues recorded", len(set(made)) == len(scenes), f"cues {made}")
    check("sandbox count matches", await sandbox.count() == len(scenes))

    print("\nfire each for preview")
    for n in made:
        await app.call_tool("fire_sandbox_cue", {"num": n})
        await asyncio.sleep(0.3)

    print("\nSAFETY: the real show must be untouched so far")
    check(f"show list {SHOW_LIST} unchanged", await show_sb.count() == show_before,
          f"{await show_sb.count()} vs {show_before}")
    check(f"scratch list {SCRATCH_LIST} unchanged (no promote yet)",
          await scratch_sb.count() == scratch_before)

    print(f"\npromote 2 cues into scratch list {SCRATCH_LIST} (explicit)")
    mapping = {str(made[0]): [SCRATCH_LIST, 901], str(made[1]): [SCRATCH_LIST, 902]}
    _u(await app.call_tool("promote_sandbox_cues", {"mapping": mapping}))
    await asyncio.sleep(0.5)
    check(f"scratch list {SCRATCH_LIST} gained 2", await scratch_sb.count() == scratch_before + 2,
          f"{await scratch_sb.count()} vs {scratch_before + 2}")
    check(f"show list {SHOW_LIST} STILL unchanged after promote", await show_sb.count() == show_before)

    print("\ncleanup (remove scratch cues, clear sandbox, blackout)")
    await app.call_tool("raw_command", {"text": f"Delete Cue {SCRATCH_LIST} / 901 # #"})
    await app.call_tool("raw_command", {"text": f"Delete Cue {SCRATCH_LIST} / 902 # #"})
    await asyncio.sleep(0.4)
    await app.call_tool("clear_sandbox", {"confirm": True})
    await asyncio.sleep(0.4)
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0 #"})
    await asyncio.sleep(0.4)
    check("sandbox emptied", await sandbox.count() == 0)
    check(f"scratch list {SCRATCH_LIST} restored", await scratch_sb.count() == scratch_before)
    check(f"show list {SHOW_LIST} restored/untouched", await show_sb.count() == show_before)

    await app.call_tool("disconnect_console", {})

    print("\n" + ("=" * 56))
    if _failures:
        print(f"RESULT: FAIL — {len(_failures)} check(s) failed: {_failures}")
        raise SystemExit(1)
    print("RESULT: PASS — full lifecycle worked and the real show was never "
          "touched until an explicit promote.")


if __name__ == "__main__":
    asyncio.run(main())
