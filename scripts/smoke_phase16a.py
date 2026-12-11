r"""Phase 16a live smoke: presets end-to-end through the REAL MCP tools.

Story: set a look -> record_preset -> list_presets sees it -> black out ->
apply_preset recalls it (level returns) -> overwrite re-record works ->
cleanup.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase16a
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}: {name}  {detail}")


def unwrap(res) -> dict:
    s = res[1] if isinstance(res, tuple) else res
    if isinstance(s, dict) and "result" in s:
        return s["result"]
    return s


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    reset_state_for_tests()
    app = create_app()
    state = get_state()
    await app.call_tool("connect_console", {"host": host})
    client = state.client
    await client.subscribe(True)

    last = {"text": ""}
    client.on("/eos/out/active/chan", lambda m: last.__setitem__(
        "text", str(list(m.params)[0]) if m.params else ""))

    async def level(ch: int) -> str:
        last["text"] = ""
        await client.newcmd("Chan 999 #")
        await asyncio.sleep(0.2)
        await client.newcmd(f"Chan {ch} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(last["text"])
        return m.group(1) if m else "?"

    async def try_delete_preset() -> None:
        # tolerant: "Preset Does Not Exist" is fine on a clean board
        try:
            await app.call_tool("raw_command", {"text": "Delete Preset 90 # #"})
        except Exception:  # noqa: BLE001
            pass

    print("=== setup: load show, clear preset 90, blackout ===")
    await app.call_tool("load_show", {})
    await try_delete_preset()
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await asyncio.sleep(0.3)

    print("\n=== 1. set a look + record_preset 90 ===")
    await app.call_tool("set_channels", {"channels": [10, 11, 12], "intensity": 66})
    await asyncio.sleep(0.3)
    rp = unwrap(await app.call_tool(
        "record_preset", {"num": 90, "label": "SMOKE_BASE"}))
    check("preset recorded", rp["recorded"] is True, f"(label={rp['detail'] and rp['detail'].get('label')})")

    print("=== 2. list_presets sees it ===")
    ls = unwrap(await app.call_tool("list_presets", {}))
    p90 = next((p for p in ls["presets"] if p["num"] == 90.0), None)
    check("list_presets shows 90", p90 is not None and p90["label"] == "SMOKE_BASE",
          f"(found={p90})")

    print("=== 3. blackout, then apply_preset recalls the look ===")
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await asyncio.sleep(0.4)
    check("ch10 dark after blackout", await level(10) in ("0", "?"))
    await app.call_tool("apply_preset", {"num": 90, "channels": [10, 11, 12]})
    await asyncio.sleep(0.4)
    check("ch10 returns to ~66 after recall", await level(10) == "66", f"(got {await level(10)})")

    print("=== 4. overwrite re-record (the # # confirm path) ===")
    await app.call_tool("set_channels", {"channels": [10, 11, 12], "intensity": 33})
    await asyncio.sleep(0.3)
    rp2 = unwrap(await app.call_tool("record_preset", {"num": 90, "label": "SMOKE_BASE2"}))
    check("overwrite re-record succeeds", rp2["recorded"] is True
          and rp2["detail"]["label"] == "SMOKE_BASE2", f"(detail={rp2['detail']})")

    print("\n=== cleanup ===")
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await try_delete_preset()
    await app.call_tool("disconnect_console", {})

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")


if __name__ == "__main__":
    asyncio.run(main())
