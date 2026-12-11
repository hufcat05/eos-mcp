r"""Live check: the owner's exact failing scenario — record a cue (console
default 5s fade), "change that fade to 1 second" via update_sandbox_cue,
then FIRE it through fire_sandbox_cue and MEASURE that the preview actually
plays the 1-second fade (the old Go_To_Cue path played the console's 5s
Go-To-Cue default regardless of the cue's stored time).

Usage: .\.venv\Scripts\python.exe -m scripts.verify_update_cue
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


def unwrap(res) -> dict:
    structured = res[1] if isinstance(res, tuple) else res
    if isinstance(structured, dict) and "result" in structured:
        return structured["result"]
    return structured


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    reset_state_for_tests()
    app = create_app()
    get_state()
    await app.call_tool("connect_console", {"host": host})
    await app.call_tool("raw_command", {"text": "Delete Cue 99 / 1 Thru 99 / 9999 # #"})
    await asyncio.sleep(0.4)

    print("=== record cue 22 with NO time (console default expected) ===")
    await app.call_tool("set_channels", {"channels": [1, 2, 3, 4], "intensity": 100})
    rec = unwrap(await app.call_tool("record_sandbox_cue", {"num": 22, "label": "Owner22"}))
    cues = unwrap(await app.call_tool("list_sandbox_cues", {}))
    before = next(c for c in cues["cues"] if c["num"] == 22.0)
    print(f"  recorded: {rec} -> times before: up={before['up']} down={before['down']}")

    print("=== 'change that fade to 1 second' ===")
    upd = unwrap(await app.call_tool("update_sandbox_cue", {"num": 22, "up": 1}))
    print(f"  updated cue readback: {upd['cue']}")
    ok = upd["cue"]["up"] == 1.0 and upd["cue"]["label"] == "Owner22"
    print(f"  {'PASS' if ok else 'FAIL'}: cue 22 now fades in 1s, look untouched")

    print("=== nonexistent cue refused before sending ===")
    try:
        await app.call_tool("update_sandbox_cue", {"num": 77, "up": 1})
        print("  FAIL: no error for missing cue")
    except Exception as exc:  # noqa: BLE001
        print(f"  PASS: refused ({str(exc)[:70]}...)")

    print("=== FIRE the cue and measure the actual fade ===")
    client = get_state().client
    last: dict[str, str] = {"v": ""}

    def on_chan(m) -> None:
        p = list(m.params)
        if p:
            mt = _LEVEL.search(str(p[0]))
            if mt:
                last["v"] = mt.group(1)

    client.on("/eos/out/active/chan", on_chan)

    async def read_level() -> str:
        last["v"] = ""
        await client.newcmd("Chan 999 #")
        await asyncio.sleep(0.2)
        await client.newcmd("Chan 1 #")
        await asyncio.sleep(0.35)
        return last["v"] or "?"

    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await asyncio.sleep(0.6)
    fired = unwrap(await app.call_tool("fire_sandbox_cue", {"num": 22}))
    await asyncio.sleep(1.45)  # checkpoint ~2s in (read takes ~0.55s)
    at2 = await read_level()
    ok = at2 in ("100", "FL", "Full")
    print(f"  fired via {fired['command']}; chan 1 level ~2s after fire = {at2}")
    print(f"  {'PASS' if ok else 'FAIL'}: preview played the 1s CUE time"
          f"{'' if ok else ' (still on the slow Go-To-Cue default!)'}")

    print("=== cleanup ===")
    await app.call_tool("clear_sandbox", {"confirm": True})
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await app.call_tool("disconnect_console", {})


if __name__ == "__main__":
    asyncio.run(main())
