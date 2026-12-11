r"""Round 3: remaining syntax questions for the confirm-fix PR.

Findings so far (probe_record_confirm + probe_confirm_extras):
  - Record Cue / Copy_To Cue / Record Sub onto an existing target stall at
    "Please Confirm"; trailing `# #` confirms — EXCEPT when a Label is
    inline, where mid-string `#` becomes literal label text ("FRESHSUB #").

Open questions:
  A. Effect Copy_To onto an existing target effect — same confirm class?
     (create_effect uses `Effect <src> Copy_To Effect <dst> #`.)
  B. Sub record/label SPLIT: `Record Sub <n> # #` then `Sub <n> Label <l> #`
     — fresh + overwrite, with a content discriminator (fire the sub, read
     channel levels).
  C. What does a literal `#` inside a cue Label actually do?
     (`Cue 99/1 Label Look #2 #` — is the stored label "Look #2"?)

Uses list 99, sub 90, effect 950. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_confirm_round3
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

    def on_cmd(msg) -> None:
        params = list(msg.params)
        if params:
            print(f"    [echo] {params[0]!r}")

    c.on("/eos/out/cmd", on_cmd)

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

    async def read_effect_label(num: int) -> str:
        try:
            msg = await c.query(
                f"/eos/get/fx/{num}",
                expect=f"/eos/out/get/fx/{num}/list",
                timeout=2.0,
            )
        except TimeoutError:
            return "<no reply>"
        args = list(msg.params)
        return str(args[2]) if len(args) > 2 else "<short reply>"

    sb99 = Sandbox(c, 99)

    async def cue_label_of(num: float) -> str:
        for cu in await sb99.list_cues():
            if cu.num == num:
                return cu.label or ""
        return "<missing>"

    # ---- setup -----------------------------------------------------------
    print("\n=== setup ===")
    await key("live")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
    await newcmd("Delete Sub 90 # #", 0.4)
    await key("effect")
    await key("effect")
    await newcmd("Delete Effect 950 # #", 0.4)
    await key("live")

    # ---- TEST A: effect Copy_To overwrite confirm -------------------------
    print("\n=== TEST A1: fresh Effect 917 Copy_To 950, single '#' ===")
    await newcmd("Effect 917 Copy_To Effect 950 #", 1.0)
    print(f"  effect 950 label: {await read_effect_label(950)!r} (expect Rainbow RGB)")

    print("\n=== TEST A2: Effect 918 Copy_To 950 (EXISTS), single '#' ===")
    await newcmd("Effect 918 Copy_To Effect 950 #", 1.2)
    lbl = await read_effect_label(950)
    print(f"  RESULT: effect 950 label: {lbl!r}")
    print("  VERDICT: 'Rainbow RGB' => copy DID NOT land (same confirm bug);"
          " 'Rainbow CMY' => landed")

    print("\n=== TEST A3: Effect 918 Copy_To 950 (EXISTS), '# #' ===")
    await newcmd("Effect 918 Copy_To Effect 950 # #", 1.2)
    print(f"  RESULT: effect 950 label: {await read_effect_label(950)!r}"
          " ('Rainbow CMY' => fix works)")

    # ---- TEST B: sub record/label split ------------------------------------
    print("\n=== TEST B1: FRESH split: 'Record Sub 90 # #' + 'Sub 90 Label X #' ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Sub 90 # #", 1.0)
    await newcmd("Sub 90 Label SPLITLBL #", 0.8)
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Sub 90 At Full #", 0.8)
    lv10, lv11 = await read_level(10), await read_level(11)
    await newcmd("Sub 90 At 0 #", 0.6)
    print(f"  RESULT: after firing sub 90: ch10={lv10} ch11={lv11}"
          " (ch10=FL => fresh split-record works)")

    print("\n=== TEST B2: OVERWRITE split: new look, 'Record Sub 90 # #' ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 11 At Full #")
    await newcmd("Record Sub 90 # #", 1.2)
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Sub 90 At Full #", 0.8)
    lv10, lv11 = await read_level(10), await read_level(11)
    await newcmd("Sub 90 At 0 #", 0.6)
    print(f"  RESULT: after firing sub 90: ch10={lv10} ch11={lv11}")
    print("  VERDICT: ch11=FL,ch10=0 => overwrite committed ('# #' works for subs"
          " when Label is NOT inline)")

    # ---- TEST C: literal '#' inside a cue label ----------------------------
    print("\n=== TEST C: literal '#' inside a cue Label ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Cue 99 / 1 # #", 1.0)
    await newcmd("Cue 99 / 1 Label Look #2 #", 0.8)
    print(f"  RESULT: cue 99/1 label = {await cue_label_of(1.0)!r}")
    print("  (informs whether '#' in labels is literal text or dangerous)")

    # ---- cleanup -----------------------------------------------------------
    print("\n=== cleanup ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
    await newcmd("Delete Sub 90 # #", 0.4)
    await key("effect")
    await key("effect")
    await newcmd("Delete Effect 950 # #", 0.4)
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
