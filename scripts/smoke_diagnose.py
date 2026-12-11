r"""Live dev-drive for the "why is this light on?" diagnostic through the REAL
MCP tool surface (diagnose_channel), replicating the REAL user sequence.

The 2026-07-09 manual test failed because the previous smoke built + fired the
cues on the SAME connection that ran the diagnostics — the cue-change pushes
warmed the active-cue cache and hid a parser bug in the on-connect state dump
(the bare completion-percent tick clobbered the cache to None). So this smoke
now models the world the way the operator meets it:

  * a separate "board" connection builds the tracked scene and parks 99/2
    (someone else made the console state), and STAYS OPEN;
  * the MCP app then connects FRESH — its only knowledge of the active cue is
    the connect dump — and runs every diagnostic branch:
      - chan 12 (tracking) trace=False -> steady + likely tracking, warned
      - chan 12            trace=True  -> tracking, origin 99/1, restored 99/2
      - chan 10 (moved in cue 2) trace=True -> set_here (NOT tracking)
      - chan 20 (dark)     trace=False -> not_lit
  * then the no-cue honest branch: board goes OUT + holds chan 20 up manually,
    the app RECONNECTS (fresh dump while out) and diagnose(20, trace=True)
    must return no_active_cue — never a phantom tracked origin.

Cleans up list 99, releases chan 20, and blacks out.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_diagnose
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.mcp_server import create_app, get_state

LIST = 99


def _u(r: object) -> dict:
    if isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict):
        return r[1]
    if isinstance(r, dict):
        return r
    raise AssertionError(repr(r))


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))

    # --- the "board": a separate connection that owns the console state.
    board = EosClient(host, port=port, mode="1.0")
    await board.connect()
    await board.subscribe(True)

    async def board_cmd(s: str, pause: float = 0.4) -> None:
        await board.newcmd(s)
        await asyncio.sleep(pause)

    print("-- board connection builds the tracked scene in list", LIST, "--")
    await board.go_live()
    await board_cmd("Go_To_Cue Out Time 0 #")
    await board_cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    # Record and Label separately (inline Label swallows the confirm `#`).
    await board_cmd("Chan 10 Thru 13 At Full #")
    await board_cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await board_cmd(f"Cue {LIST} / 1 Label AllUp #")
    await board_cmd("Chan 10 At 30 #")
    await board_cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await board_cmd(f"Cue {LIST} / 2 Label Move10 #")
    await board_cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.6)  # park on cue 2

    # --- the operator's MCP session connects FRESH to the already-parked
    # console: its ONLY source for the active cue is the connect dump.
    app = create_app()
    print("connect:", _u(await app.call_tool("connect_console", {"host": host, "port": port}))["status"])
    client = get_state().client
    assert client is not None
    await asyncio.sleep(0.5)  # let the connect dump land

    passed = True

    def check(name: str, cond: bool, detail: str) -> None:
        nonlocal passed
        passed = passed and cond
        print(f"  [{'OK  ' if cond else 'FAIL'}] {name}: {detail}")

    async def diagnose(chan: int, trace: bool) -> dict:
        return _u(await app.call_tool(
            "diagnose_channel", {"channel": chan, "trace": trace}
        ))

    print("\n-- fresh session: desk active cue via on-demand dump read --")
    desk = await client.read_console_active_cue()
    check("read_console_active_cue", desk == (LIST, 2.0),
          f"desk = {desk} (expected ({LIST}, 2.0))")

    print("\n-- diagnose chan 12 (tracking) trace=False --")
    r = await diagnose(12, trace=False)
    check("steady/tracking", r.get("status") == "steady" and r.get("likely_cause") == "tracking"
          and r.get("flicker_warning") is True,
          f"status={r.get('status')} likely={r.get('likely_cause')} warn={r.get('flicker_warning')}")
    check("phase 1 knows the active cue", r.get("active_cue") == f"{LIST}/2",
          f"active_cue={r.get('active_cue')}")

    print("\n-- diagnose chan 12 (tracking) trace=True --")
    r = await diagnose(12, trace=True)
    check("tracking->origin 99/1", r.get("tracking") is True and r.get("origin_cue") == f"{LIST}/1",
          f"reason={r.get('reason')} origin={r.get('origin_cue')} restored={r.get('restored_cue')}")
    desk = await client.read_console_active_cue()
    check("restored to 99/2 (desk context)", desk == (LIST, 2.0),
          f"desk reads {desk} after the trace")

    print("\n-- diagnose chan 10 (moved in cue 2) trace=True --")
    r = await diagnose(10, trace=True)
    check("set_here (not tracking)", r.get("reason") == "set_here" and r.get("tracking") is False,
          f"reason={r.get('reason')} tracking={r.get('tracking')} level={r.get('level')}")

    print("\n-- diagnose chan 20 (dark) trace=False --")
    r = await diagnose(20, trace=False)
    check("not_lit", r.get("status") == "not_lit" and r.get("lit") is False,
          f"status={r.get('status')} level={r.get('level')}")

    print("\n-- no-cue honest branch: board goes OUT + holds chan 20 manually --")
    await board_cmd("Go_To_Cue Out Time 0 #", 0.6)
    await board_cmd("Chan 20 At 50 #", 0.5)
    await app.call_tool("disconnect_console", {})
    print("reconnect:", _u(await app.call_tool("connect_console", {"host": host, "port": port}))["status"])
    client = get_state().client
    assert client is not None
    await asyncio.sleep(0.5)
    desk = await client.read_console_active_cue()
    check("dump-while-out reads no cue", desk is None,
          f"desk = {desk} (expected None)")
    r = await diagnose(20, trace=True)
    check("no_active_cue (honest, no phantom origin)",
          r.get("status") == "no_active_cue",
          f"status={r.get('status')} message={str(r.get('message'))[:80]}")

    print("\ncleanup")
    await board_cmd("Chan 20 At 0 #")
    await board_cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.5)
    await board_cmd("Go_To_Cue Out Time 0 #")
    await app.call_tool("disconnect_console", {})
    await board.close()
    print(f"\nRESULT: {'PASS' if passed else 'FAIL'} (scratch list cleared, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
