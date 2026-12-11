r"""Live smoke for update_cue through the real MCP tool surface: build a
tracking sequence, tweak an earlier cue, call update_cue with each scope, and
confirm the EFFECT via the downstream cue's live level.

    cue 2 ch5 == 100 -> change did NOT track forward (cue_only)
    cue 2 ch5 ==  50 -> change tracked forward (track / trace)

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase17
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.mcp_server import create_app, get_state

LIST = 94
_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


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
    client = get_state().client
    assert client is not None
    await client.subscribe(True)

    last = {"v": ""}

    def on_chan(m: object) -> None:
        p = list(m.params)  # type: ignore[attr-defined]
        if p:
            mt = _LEVEL.search(str(p[0]))
            if mt:
                last["v"] = mt.group(1)

    client.on("/eos/out/active/chan", on_chan)

    async def raw(s: str, pause: float = 0.4) -> None:
        await app.call_tool("raw_command", {"text": s})
        await asyncio.sleep(pause)

    async def read_ch5() -> str:
        last["v"] = ""
        await raw("Chan 999 #", 0.2)
        await raw("Chan 5 #", 0.4)
        return last["v"] or "?"

    async def build() -> None:
        await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
        await raw("Go_To_Cue Out Time 0 #")
        await raw("Chan 5 At Full #")
        await raw(f"Record Cue {LIST} / 1 # #", 0.5)
        await raw(f"Record Cue {LIST} / 2 # #", 0.5)
        await raw(f"Record Cue {LIST} / 3 # #", 0.5)
        await raw("Go_To_Cue Out Time 0 #", 0.3)

    print("\n-- update_cue scope effects (via downstream live level) --")
    for scope in ("cue_only", "track", "trace"):
        await build()
        await raw(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.4)
        await raw("Chan 5 At 50 #")  # the live tweak
        r = _u(await app.call_tool(
            "update_cue", {"num": 1, "scope": scope, "list_num": LIST}
        ))
        await raw(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.6)
        lvl = await read_ch5()
        expect = "100 (cue-only)" if scope == "cue_only" else "50 (tracked)"
        ok = (scope == "cue_only" and lvl in ("100", "FL")) or (
            scope != "cue_only" and lvl in ("50", "50.2")
        )
        print(f"  [{'OK  ' if ok else 'FAIL'}] {scope:9}: cue2 ch5={lvl}  "
              f"expect {expect}  | sent {r['commands']}")

    await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.5)
    await raw("Go_To_Cue Out Time 0 #")
    await app.call_tool("disconnect_console", {})
    print("\ndone (scratch list cleared, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
