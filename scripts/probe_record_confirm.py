r"""Probe: does Record/Copy_To onto an EXISTING cue stall at a confirm
prompt when the command ends in a single `#`?

Hypothesis (from code review): `Record Cue <l>/<n> #` and
`Cue <a>/<x> Copy_To Cue <b>/<y> #` end in ONE `#`, but Eos prompts
"Please Confirm" when the target cue already exists — so the write never
commits, while the follow-up Label/Time commands DO land on the stale cue
(false success). Delete already carries the verified `# #` double-confirm.

Discriminators (no trust in echoes alone):
  - Record: look A = chan 10 @ FL only; look B = chan 11 @ FL only.
    Fire the cue from black and read both channels via /eos/out/active/chan.
  - Copy_To: source cue labeled SRCLABEL, dest cue labeled DESTORIG.
    Read the dest cue's label back; Copy_To replaces it iff the copy landed.
  - Echo log: every /eos/out/cmd is printed for diagnosis.

Also verifies the FIX is safe: a trailing `# #` on a FRESH record/copy
(no prompt pending) must still work and not leave junk on the command line.

Uses sandbox list 99 + scratch list 98 only. Cleans both up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_record_confirm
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

    # ---- echo log -------------------------------------------------------
    def on_cmd(msg) -> None:
        params = list(msg.params)
        if params:
            print(f"    [echo] {params[0]!r}")

    c.on("/eos/out/cmd", on_cmd)

    # ---- helpers --------------------------------------------------------
    last_chan: dict[str, str] = {"text": ""}

    def on_chan(msg) -> None:
        params = list(msg.params)
        if params:
            last_chan["text"] = str(params[0])

    c.on("/eos/out/active/chan", on_chan)

    async def newcmd(cmd: str, pause: float = 0.6) -> None:
        print(f"  > {cmd}")
        await c.send("/eos/newcmd", cmd)
        await asyncio.sleep(pause)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    async def read_level(chan: int) -> str:
        last_chan["text"] = ""
        await c.send("/eos/newcmd", "Chan 999 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(last_chan["text"])
        return m.group(1) if m else f"?({last_chan['text']!r})"

    sb99 = Sandbox(c, 99)
    sb98 = Sandbox(c, 98)

    async def labels(sb: Sandbox) -> dict[float, str]:
        try:
            return {cu.num: (cu.label or "") for cu in await sb.list_cues()}
        except Exception as exc:  # noqa: BLE001 - diagnostic probe
            return {-1.0: f"<read failed: {exc}>"}

    async def cleanup() -> None:
        await key("live")
        await newcmd("Go_To_Cue Out Time 0 #", 0.4)
        await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
        await newcmd("Delete Cue 98 / 1 Thru 98 / 9999 # #", 0.4)

    async def fire_and_read(list_num: int, num: int) -> tuple[str, str]:
        await newcmd("Go_To_Cue Out Time 0 #", 0.4)
        await newcmd(f"Go_To_Cue {list_num} / {num} Time 0 #", 0.6)
        return await read_level(10), await read_level(11)

    # ---- start clean ----------------------------------------------------
    print("\n=== setup: clean lists 98 + 99 ===")
    await cleanup()
    print("count 99:", await sb99.count(), "| count 98:", await sb98.count())

    # ---- TEST 1: fresh Record, single '#' (baseline) --------------------
    print("\n=== TEST 1: fresh Record cue 99/1, single '#' (baseline) ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Cue 99 / 1 #", 1.0)
    await newcmd("Cue 99 / 1 Label LOOKA #")
    n1 = await sb99.count()
    print(f"  RESULT: count={n1} (expect 1), labels={await labels(sb99)}")

    # ---- TEST 2: RE-record same cue, single '#' -------------------------
    print("\n=== TEST 2: RE-record cue 99/1 (exists), single '#' ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 11 At Full #")
    await newcmd("Record Cue 99 / 1 #", 1.2)
    print("  -- now the follow-up label command (the false-success path):")
    await newcmd("Cue 99 / 1 Label LOOKB #")
    lv10, lv11 = await fire_and_read(99, 1)
    print(f"  RESULT: fired 99/1 -> ch10={lv10} ch11={lv11}")
    print(f"          labels={await labels(sb99)}")
    print("  VERDICT: ch10=FL,ch11=0 => re-record DID NOT land (BUG CONFIRMED)")
    print("           ch10=0,ch11=FL => re-record landed (hypothesis wrong)")

    # ---- TEST 3: RE-record same cue with '# #' --------------------------
    print("\n=== TEST 3: RE-record cue 99/1 with '# #' (the candidate fix) ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 11 At Full #")
    await newcmd("Record Cue 99 / 1 # #", 1.2)
    await newcmd("Cue 99 / 1 Label LOOKB2 #")
    lv10, lv11 = await fire_and_read(99, 1)
    print(f"  RESULT: fired 99/1 -> ch10={lv10} ch11={lv11}")
    print(f"          labels={await labels(sb99)}")
    print("  VERDICT: ch10=0,ch11=FL => '# #' commits the overwrite (fix works)")

    # ---- TEST 4: fresh Record with '# #' (fix must be safe when fresh) --
    print("\n=== TEST 4: FRESH Record cue 99/2 with '# #' (no prompt pending) ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Cue 99 / 2 # #", 1.0)
    await newcmd("Cue 99 / 2 Label FRESH2 #")
    n4 = await sb99.count()
    print(f"  RESULT: count={n4} (expect 2), labels={await labels(sb99)}")

    # ---- TEST 5: Copy_To onto an EXISTING dest, single '#' --------------
    print("\n=== TEST 5: Copy_To onto existing dest 98/1, single '#' ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 21 At 50 #")
    await newcmd("Record Cue 98 / 1 #", 1.0)
    await newcmd("Cue 98 / 1 Label DESTORIG #")
    await newcmd("Cue 99 / 1 Label SRCLABEL #")
    print(f"  before: dest labels={await labels(sb98)}")
    await newcmd("Cue 99 / 1 Copy_To Cue 98 / 1 #", 1.2)
    after5 = await labels(sb98)
    print(f"  RESULT: dest labels={after5}")
    print("  VERDICT: DESTORIG => copy DID NOT land (BUG CONFIRMED);"
          " SRCLABEL => landed")

    # ---- TEST 6: Copy_To onto existing dest with '# #' ------------------
    print("\n=== TEST 6: Copy_To onto existing dest 98/1 with '# #' ===")
    await newcmd("Cue 99 / 1 Copy_To Cue 98 / 1 # #", 1.2)
    after6 = await labels(sb98)
    print(f"  RESULT: dest labels={after6}  (SRCLABEL => fix works)")

    # ---- TEST 7: fresh Copy_To with '# #' (fix safe when fresh) ---------
    print("\n=== TEST 7: FRESH Copy_To to 98/2 with '# #' ===")
    await newcmd("Cue 99 / 2 Copy_To Cue 98 / 2 # #", 1.2)
    after7 = await labels(sb98)
    print(f"  RESULT: dest labels={after7}  (expect 98/2 present, label FRESH2)")

    # ---- cleanup ---------------------------------------------------------
    print("\n=== cleanup ===")
    await cleanup()
    print("count 99:", await sb99.count(), "| count 98:", await sb98.count())
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
