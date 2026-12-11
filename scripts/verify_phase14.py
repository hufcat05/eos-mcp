r"""Phase 14 live verification: dedicated-OSC-user routing through the REAL
MCP tool surface against live Nomad.

Checks:
  1. connect_console reports osc_user=2 and tools' traffic is user-prefixed.
  2. Echo verification catches REINTERPRETATION (raw_command 'Frobnicate 12'
     must raise — Eos silently runs it as 'Chan 12').
  3. set_channels + inspect_channels work under user routing (implicit
     output follows our user's selection).
  4. Sandbox record -> list -> fire cycle works under user routing.
  5. Augment3D position set via Position command, then query_patch reads it
     back — exercising the suffixless direct-get parser fix.
  6. Step-based effect creation (softkey path) still works under user
     routing; edit_effect labels it.

Prints PASS/FAIL per check + final RESULT. Cleans up (sandbox, effect 953,
position back to 0).

Usage: .\.venv\Scripts\python.exe -m scripts.verify_phase14
"""

from __future__ import annotations

import asyncio
import json
import os

from mcp.server.fastmcp.exceptions import ToolError

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}: {name}  {detail}")


def unwrap(res) -> dict:
    structured = res[1] if isinstance(res, tuple) else res
    if isinstance(structured, dict) and "result" in structured:
        return structured["result"]
    if isinstance(structured, dict):
        return structured
    return json.loads(res[0][0].text)


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    reset_state_for_tests()
    app = create_app()
    state = get_state()

    print("=== 1. connect with dedicated user ===")
    r = unwrap(await app.call_tool("connect_console", {"host": host, "port": port}))
    check("connect reports osc_user=2", r.get("osc_user") == 2, f"(got {r.get('osc_user')})")
    client = state.client
    assert client is not None

    print("\n=== 2. reinterpretation is caught ===")
    try:
        await app.call_tool("raw_command", {"text": "Frobnicate 12"})
        check("raw_command('Frobnicate 12') raises", False, "(no error raised!)")
    except ToolError as exc:
        check("raw_command('Frobnicate 12') raises", "reinterpret" in str(exc).lower(),
              f"({str(exc)[:80]}...)")
    # clear whatever selection that left
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})

    print("\n=== 3. set_channels + inspect under user routing ===")
    await app.call_tool("set_channels", {"channels": [10, 11], "intensity": 60})
    await asyncio.sleep(0.4)
    ins = unwrap(await app.call_tool(
        "inspect_channels", {"channels": [10], "settle": 0.8}
    ))
    lvl = ins["channels"][0]["intensity"]
    check("inspect reads back the user-routed set", lvl == 60, f"(intensity={lvl})")

    print("\n=== 4. sandbox record/list/fire under user routing ===")
    await app.call_tool("raw_command", {"text": "Delete Cue 99 / 1 Thru 99 / 9999 # #"})
    await asyncio.sleep(0.4)
    await app.call_tool("set_channels", {"channels": [10], "intensity": 75})
    rec = unwrap(await app.call_tool(
        "record_sandbox_cue", {"label": "P14CHECK", "up": 2}
    ))
    cues = unwrap(await app.call_tool("list_sandbox_cues", {}))
    labels = {c["num"]: c["label"] for c in cues["cues"]}
    check("cue recorded + listed", labels.get(rec["cue"]) == "P14CHECK", f"(cues={labels})")
    fired = unwrap(await app.call_tool("fire_sandbox_cue", {"num": rec["cue"]}))
    check("cue fired", fired.get("fired") is True)

    print("\n=== 5. Augment3D position set + suffixless readback ===")
    # Position must be set in the Patch display (our user's display context).
    await client.press_key("patch", settle=0.2)
    await client.press_key("patch", settle=0.2)
    await client.newcmd("Chan 10 Position 2 / 3 / 8 #", verify=True)
    await asyncio.sleep(0.4)
    await client.press_key("live", settle=0.2)
    qp = unwrap(await app.call_tool("query_patch", {"channel": 10}))
    pos = qp.get("position")
    ok = bool(pos) and abs(pos.get("x", 0) - 2.0) < 0.01 and abs(pos.get("z", 0) - 8.0) < 0.01
    check("query_patch reads back XYZ (parser fix)", ok, f"(position={pos})")
    notes_seen = "notes" in qp
    check("query_patch carries the notes field", notes_seen, f"(notes={qp.get('notes')!r})")

    print("\n=== 6. step effect via softkey under user routing ===")
    ce = unwrap(await app.call_tool(
        "create_effect", {"target": 953, "effect_type": "step", "label": "P14STEP"}
    ))
    fx = ce.get("effect") or {}
    check("step effect created", ce.get("created") is True and "step" in
          str(fx.get("fx_type", "")).lower(), f"(effect={fx})")

    print("\n=== cleanup ===")
    await app.call_tool("clear_sandbox", {"confirm": True})
    await client.press_key("patch", settle=0.2)
    await client.press_key("patch", settle=0.2)
    await client.newcmd("Chan 10 Position 0 / 0 / 0 #")
    await asyncio.sleep(0.3)
    await client.press_key("effect", settle=0.2)
    await client.press_key("effect", settle=0.2)
    await client.newcmd("Delete Effect 953 # #")
    await asyncio.sleep(0.3)
    await client.press_key("live", settle=0.2)
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await app.call_tool("disconnect_console", {})

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")


if __name__ == "__main__":
    asyncio.run(main())
