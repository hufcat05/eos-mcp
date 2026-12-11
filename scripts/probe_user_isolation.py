r"""Phase 14 probe: /eos/user/<n> command isolation on Eos 3.3.8.

Questions (each answered empirically, none assumed):
  1. Does `/eos/user/2/newcmd` execute commands at all?
  2. Where does the echo land — `/eos/out/cmd`, `/eos/out/user/<n>/cmd`,
     or both? (Per-user echo is the fix for the verify-correlation race.)
  3. Does a REJECTED command's "Error" echo arrive on the per-user address?
  4. Does the overwrite "Please Confirm" prompt + `# #` confirm behave the
     same through a user-prefixed newcmd?
  5. Are per-user KEY presses valid (`/eos/user/2/key/...`)? Do they error?
  6. Does Record via user 2 capture when the VISIBLE display is Blind?
     (The "Record requires LIVE" rule — is it global-display or per-user?)
  7. Does implicit output (active/chan level readback) follow user 2's
     selection? inspect_channels depends on this.
  8. Does the default-user command line stay clean while user 2 works?
     (Type a partial command as the default user, run user-2 traffic,
     check the partial survives.)

Uses chans 10/11 + sandbox list 99. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_user_isolation
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    echoes: list[tuple[str, str]] = []

    def on_any_cmd(msg) -> None:
        params = list(msg.params)
        if params:
            echoes.append((msg.address, str(params[0])))
            print(f"    [echo] {msg.address}  {params[0]!r}")

    c.on("/eos/out/cmd", on_any_cmd)
    c.on("/eos/out/user/", on_any_cmd)

    last_chan: dict[str, str] = {"text": ""}

    def on_chan(msg) -> None:
        params = list(msg.params)
        if params:
            last_chan["text"] = str(params[0])
            print(f"    [active/chan] {params[0]!r}")

    c.on("/eos/out/active/chan", on_chan)

    async def send(addr: str, *args, pause: float = 0.7) -> None:
        print(f"  > {addr} {args}")
        await c.send(addr, *args)
        await asyncio.sleep(pause)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.3)

    def reset_echoes(tag: str) -> None:
        print(f"\n=== {tag} ===")
        echoes.clear()

    async def read_level(chan: int, via_user: int | None = None) -> str:
        """Select a scratch chan then the target; report the level seen."""
        last_chan["text"] = ""
        prefix = f"/eos/user/{via_user}/newcmd" if via_user else "/eos/newcmd"
        await c.send(prefix, "Chan 999 #")
        await asyncio.sleep(0.25)
        await c.send(prefix, f"Chan {chan} #")
        await asyncio.sleep(0.45)
        m = _LEVEL.search(last_chan["text"])
        return m.group(1) if m else f"?({last_chan['text']!r})"

    sb99 = Sandbox(c, 99)

    # ---- setup ------------------------------------------------------------
    reset_echoes("setup: Live, blackout, clear list 99")
    await key("live")
    await send("/eos/newcmd", "Go_To_Cue Out Time 0 #", pause=0.4)
    await send("/eos/newcmd", "Delete Cue 99 / 1 Thru 99 / 9999 # #", pause=0.4)

    # ---- Q1+Q2: does user-2 newcmd execute, and where does it echo? --------
    reset_echoes("Q1+Q2: /eos/user/2/newcmd 'Chan 10 At 50 #' — executes? echo address?")
    await send("/eos/user/2/newcmd", "Chan 10 At 50 #")
    lv = await read_level(10)
    print(f"  RESULT: chan 10 level = {lv} (50 => user-2 newcmd EXECUTES)")
    user_echo = [e for e in echoes if "/user/" in e[0]]
    plain_echo = [e for e in echoes if e[0] == "/eos/out/cmd"]
    print(f"  echo summary: per-user={len(user_echo)} plain={len(plain_echo)}")

    # ---- Q7: does implicit output follow user 2's selection? ---------------
    reset_echoes("Q7: select chan 10 via user 2 — does /eos/out/active/chan stream?")
    last_chan["text"] = ""
    lv = await read_level(10, via_user=2)
    print(f"  RESULT: read via user-2 selection -> {lv!r}"
          " (a level => implicit output follows user 2)")

    # ---- Q3: rejected command's error echo --------------------------------
    reset_echoes("Q3: bogus command via user 2 — Error echo address?")
    await send("/eos/user/2/newcmd", "Frobnicate 12 #", pause=1.0)
    err_user = [e for e in echoes if "/user/" in e[0] and "error" in e[1].lower()]
    err_plain = [e for e in echoes if e[0] == "/eos/out/cmd" and "error" in e[1].lower()]
    print(f"  RESULT: error on per-user={bool(err_user)} on plain={bool(err_plain)}")

    # ---- Q4: confirm prompt + ## through user 2 ----------------------------
    reset_echoes("Q4: record/re-record cue 99/1 via user 2 (confirm semantics)")
    await send("/eos/user/2/newcmd", "Record Cue 99 / 1 # #", pause=1.0)
    n1 = await sb99.count()
    await send("/eos/user/2/newcmd", "Chan 11 At Full #")
    await send("/eos/user/2/newcmd", "Record Cue 99 / 1 # #", pause=1.2)
    print(f"  RESULT: count after fresh+overwrite record = {n1} then "
          f"{await sb99.count()} (expect 1, 1)")
    confirm_echo = [e for e in echoes if "confirm" in e[1].lower()]
    print(f"  confirm prompts seen: {[(a, t) for a, t in confirm_echo]}")

    # ---- Q5: per-user key presses ------------------------------------------
    reset_echoes("Q5: /eos/user/2/key/blind — valid?")
    await c.send("/eos/user/2/key/blind", 1.0)
    await asyncio.sleep(0.05)
    await c.send("/eos/user/2/key/blind", 0.0)
    await asyncio.sleep(0.8)
    print("  (observe echoes above; display change is checked next)")

    # ---- Q6: Record via user 2 while VISIBLE display is Blind --------------
    reset_echoes("Q6: visible display Blind; record via user 2 — captures?")
    await key("blind")  # default-user/global Blind
    await send("/eos/user/2/newcmd", "Go_To_Cue Out Time 0 #", pause=0.4)
    await send("/eos/user/2/newcmd", "Chan 10 At Full #")
    await send("/eos/user/2/newcmd", "Record Cue 99 / 2 # #", pause=1.2)
    cnt = await sb99.count()
    print(f"  RESULT: cue count = {cnt} (2 => user-2 Record works from global Blind;"
          " 1 => still display-dependent, keep go_live)")
    await key("live")

    # ---- Q8: operator command line survives user-2 traffic -----------------
    reset_echoes("Q8: partial default-user command survives user-2 traffic?")
    await send("/eos/newcmd", "Chan 21 At", pause=0.5)  # PARTIAL, no Enter
    await send("/eos/user/2/newcmd", "Chan 11 At 25 #")
    await send("/eos/user/2/newcmd", "Chan 11 At 75 #")
    # now finish the operator's partial command
    await send("/eos/newcmd", "50 #", pause=0.7)
    lv21 = await read_level(21)
    print(f"  RESULT: chan 21 = {lv21} (50 => operator line UNDISTURBED by user-2"
          " traffic; anything else => clobbered)")

    # ---- cleanup ------------------------------------------------------------
    reset_echoes("cleanup")
    await key("live")
    await send("/eos/newcmd", "Go_To_Cue Out Time 0 #", pause=0.4)
    await send("/eos/newcmd", "Delete Cue 99 / 1 Thru 99 / 9999 # #", pause=0.4)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
