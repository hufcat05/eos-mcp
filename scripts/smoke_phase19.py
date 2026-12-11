r"""Live dev-drive for Phase 19 (cue hygiene) through the REAL MCP tool surface.

Exercises:
  * record_sandbox_cue(record_only=True) — a submaster-sourced level must NOT
    land in the cue while the hand-set level does (verified by firing the cue
    in ISOLATION: an empty scratch list, so tracking can't fake the result)
  * sneak tool — targeted sneak returns a manually-overridden channel to the
    ACTIVE CUE's value; bare sneak takes hand-set levels to OUT when nothing
    is behind them (both observable)
  * update_sandbox_cue(mark=...) — state semantics on the console's TOGGLE:
    set, idempotent re-set, clear; every step read back from the console
    (arg 16), and list_sandbox_cues shows the flag

Cleans up sub 31 + list 99 and blacks out.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase19
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.mcp_server import create_app

LIST = 99
SUB = 31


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

    passed = True

    def check(name: str, cond: bool, detail: str) -> None:
        nonlocal passed
        passed = passed and cond
        print(f"  [{'OK  ' if cond else 'FAIL'}] {name}: {detail}")

    async def raw(s: str, pause: float = 0.4, tolerate: bool = False) -> None:
        try:
            await app.call_tool("raw_command", {"text": s})
        except Exception:
            if not tolerate:
                raise
        await asyncio.sleep(pause)

    async def level(chan: int) -> float:
        ins = _u(await app.call_tool("inspect_channels", {"channels": [chan], "settle": 0.5}))
        params = ins["channels"][0]["params"]
        return float((params.get("Intens") or {}).get("current", -1))

    print("\n-- setup: clean slate --")
    await raw("Go_To_Cue Out Time 0 #")
    await raw(f"Delete Sub {SUB} # #", 0.6, tolerate=True)  # absent sub rejects
    await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6, tolerate=True)

    print("\n-- record_only: sub bleed stays OUT of the cue --")
    # chan 13 on stage via a SUB; chan 11 by hand. Record_Only must keep 11,
    # drop 13. The cue is the ONLY cue in the list, so firing it shows its
    # contents (not tracked state).
    await app.call_tool("set_channels", {"channels": [13], "intensity": 60})
    await raw(f"Record Sub {SUB} # #", 0.6)
    await app.call_tool("sneak", {"time": 0})
    await asyncio.sleep(1.0)
    await raw(f"Sub {SUB} At Full #", 1.0)
    check("stage has sub-sourced 13", await level(13) == 60, f"chan13={await level(13):g}")
    await app.call_tool("set_channels", {"channels": [11], "intensity": 50})
    r = _u(await app.call_tool("record_sandbox_cue", {"num": 1, "label": "CleanLook", "record_only": True}))
    check("record_only echoed", r["record_only"] is True, str(r))
    await raw(f"Sub {SUB} At Out #", 1.5)
    await raw("Go_To_Cue Out Time 0 #", 1.0)
    await raw(f"Go_To_Cue {LIST} / 1 Time 0 #", 1.5)
    l11, l13 = await level(11), await level(13)
    check("hand-set level in the cue", l11 == 50, f"chan11={l11:g}")
    check("sub level NOT in the cue", l13 == 0, f"chan13={l13:g}")

    print("\n-- sneak: restore to the active cue's value --")
    # cue 1 holds chan 11 @ 50; override it by hand, sneak it back.
    await app.call_tool("set_channels", {"channels": [11], "intensity": 20})
    await asyncio.sleep(0.5)
    r = _u(await app.call_tool("sneak", {"channels": [11], "time": 0}))
    check("targeted sneak form", r["command"] == "Chan 11 Sneak 0 #", r["command"])
    await asyncio.sleep(1.0)
    check("manual override released to cue value", await level(11) == 50,
          f"chan11={await level(11):g} (cue holds 50)")

    print("\n-- sneak: bare form takes stray manual to out --")
    await raw("Go_To_Cue Out Time 0 #", 1.0)
    await app.call_tool("set_channels", {"channels": [12], "intensity": 40})
    await asyncio.sleep(0.5)
    r = _u(await app.call_tool("sneak", {"time": 0}))
    check("bare sneak form", r["command"] == "Sneak 0 #", r["command"])
    await asyncio.sleep(1.0)
    check("stray manual now out", await level(12) == 0, f"chan12={await level(12):g}")

    print("\n-- mark: state semantics on the console toggle --")
    r = _u(await app.call_tool("update_sandbox_cue", {"num": 1, "mark": True}))
    check("mark set + read back", r["cue"]["mark"] is True, f"mark={r['cue']['mark']}")
    r = _u(await app.call_tool("update_sandbox_cue", {"num": 1, "mark": True}))
    check("mark=True again stays True (no blind toggle)", r["cue"]["mark"] is True,
          f"mark={r['cue']['mark']}")
    lst = _u(await app.call_tool("list_sandbox_cues", {}))
    check("list shows the flag", lst["cues"][0]["mark"] is True, str(lst["cues"][0]))
    r = _u(await app.call_tool("update_sandbox_cue", {"num": 1, "mark": False}))
    check("mark cleared", r["cue"]["mark"] is False, f"mark={r['cue']['mark']}")

    print("\ncleanup")
    await raw(f"Delete Sub {SUB} # #", 0.6, tolerate=True)
    await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await raw("Go_To_Cue Out Time 0 #")
    await app.call_tool("disconnect_console", {})
    print(f"\nRESULT: {'PASS' if passed else 'FAIL'} (sub {SUB} deleted, scratch list cleared, rig dark).")


if __name__ == "__main__":
    asyncio.run(main())
