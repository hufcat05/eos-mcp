r"""Live verification of the confirm/false-success fixes, through the REAL
code paths (Sandbox / eos_console builders), not raw commands.

Checks, against live Nomad:
  1. Re-record an existing sandbox cue via Sandbox.record_current -> the new
     look commits (fired-cue content check), label updates with it.
  2. Down-only fade (record_current(down=4)) -> down time lands on the cue.
  3. Promote onto an OCCUPIED destination via Sandbox.promote -> overwrites.
  4. record_sub path (split record/label commands) -> re-record commits.

Prints PASS/FAIL per check and a final RESULT. Uses list 99 + scratch list
98 + sub 90; cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.verify_confirm_fix
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_console import sub_label_command, sub_record_command
from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}: {name}  {detail}")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    last_chan: dict[str, str] = {"text": ""}

    def on_chan(msg) -> None:
        params = list(msg.params)
        if params:
            last_chan["text"] = str(params[0])

    c.on("/eos/out/active/chan", on_chan)

    async def newcmd(cmd: str, pause: float = 0.5) -> None:
        await c.send("/eos/newcmd", cmd)
        await asyncio.sleep(pause)

    async def read_level(chan: int) -> str:
        last_chan["text"] = ""
        await c.send("/eos/newcmd", "Chan 999 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(last_chan["text"])
        return m.group(1) if m else "?"

    sb99 = Sandbox(c, 99)
    sb98 = Sandbox(c, 98)

    async def cleanup() -> None:
        await c.go_live()
        await newcmd("Go_To_Cue Out Time 0 #", 0.4)
        await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
        await newcmd("Delete Cue 98 / 1 Thru 98 / 9999 # #", 0.4)
        await newcmd("Delete Sub 90 # #", 0.4)

    print("\n=== setup ===")
    await cleanup()

    # ---- 1. re-record commits ---------------------------------------------
    print("\n=== 1. re-record an existing cue via Sandbox.record_current ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await sb99.record_current(1, label="LOOKA")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 11 At Full #")
    await sb99.record_current(1, label="LOOKB")  # overwrite, same number
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Go_To_Cue 99 / 1 Time 0 #", 0.6)
    lv10, lv11 = await read_level(10), await read_level(11)
    cues = {cu.num: cu for cu in await sb99.list_cues()}
    check(
        "re-record commits the new look",
        lv10 in ("0", "?") and lv11 == "100",
        f"(ch10={lv10} ch11={lv11})",
    )
    check("label updated with it", cues[1.0].label == "LOOKB", f"(label={cues[1.0].label!r})")

    # ---- 2. down-only time -------------------------------------------------
    print("\n=== 2. down-only fade time ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At 50 #")
    num = await sb99.record_current(label="DOWNONLY", down=4)
    cues = {cu.num: cu for cu in await sb99.list_cues()}
    check(
        "down-only time recorded",
        cues[num].down_time == 4.0,
        f"(cue {num} down={cues[num].down_time})",
    )

    # ---- 3. promote onto an occupied destination ---------------------------
    print("\n=== 3. promote overwrites an occupied destination ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 21 At 50 #")
    await sb98.record_current(1, label="DESTORIG")
    await sb99.promote({1.0: (98, 1.0)})  # 99/1 (LOOKB) -> 98/1
    await asyncio.sleep(0.5)
    dest = {cu.num: cu for cu in await sb98.list_cues()}
    check(
        "promote replaced the dest cue",
        dest[1.0].label == "LOOKB",
        f"(dest label={dest[1.0].label!r})",
    )

    # ---- 4. sub re-record (split record/label) ------------------------------
    print("\n=== 4. sub re-record via split commands ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await c.newcmd(sub_record_command(90), verify=True)
    await asyncio.sleep(0.4)
    await c.newcmd(sub_label_command(90, "SUBA"), verify=True)
    await asyncio.sleep(0.4)
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 11 At Full #")
    await c.newcmd(sub_record_command(90), verify=True)  # overwrite
    await asyncio.sleep(0.4)
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Sub 90 At Full #", 0.8)
    lv10, lv11 = await read_level(10), await read_level(11)
    await newcmd("Sub 90 At 0 #", 0.5)
    check(
        "sub re-record commits the new look",
        lv10 in ("0", "?") and lv11 == "100",
        f"(ch10={lv10} ch11={lv11})",
    )

    print("\n=== cleanup ===")
    await cleanup()
    await c.close()

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")


if __name__ == "__main__":
    asyncio.run(main())
