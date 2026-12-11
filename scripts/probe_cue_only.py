r"""Phase 17 probe (rule 5): crack Cue Only — it's a KEY/softkey, not a typed
keyword (`Update Cue X Cue_Only #` → Syntax Error). Build the command line,
press the `cue_only` key, read `/eos/out/cmd` to confirm it appended, Enter.

Disambiguate a real Cue-Only from a failed update by reading BOTH cues:
  cue 1 == 50 AND cue 2 == 100  -> Cue Only WORKED (change landed, didn't track)
  cue 1 != 50                   -> the update failed (no change stored)
  cue 1 == 50 AND cue 2 == 50   -> tracked forward (not cue only)

    .\.venv\Scripts\python.exe -m scripts.probe_cue_only
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

LIST = 94
_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=int(os.environ.get("EOS_PORT", "9000")), mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.go_live()
    await c.subscribe(True)

    last = {"v": "", "cmd": ""}

    def on_chan(m: object) -> None:
        p = list(m.params)  # type: ignore[attr-defined]
        if p:
            mt = _LEVEL.search(str(p[0]))
            if mt:
                last["v"] = mt.group(1)

    def on_cmd(m: object) -> None:
        p = list(m.params)  # type: ignore[attr-defined]
        if p:
            last["cmd"] = str(p[0])

    c.on("/eos/out/active/chan", on_chan)
    c.on("/eos/out/cmd", on_cmd)

    async def cmd(s: str, p: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(p)

    async def read_ch5() -> str:
        last["v"] = ""
        await c.newcmd("Chan 999 #")
        await asyncio.sleep(0.2)
        await c.newcmd("Chan 5 #")
        await asyncio.sleep(0.4)
        return last["v"] or "?"

    async def build() -> None:
        await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
        await cmd("Go_To_Cue Out Time 0 #", 0.4)
        await cmd("Chan 5 At Full #")
        await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
        await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
        await cmd(f"Record Cue {LIST} / 3 # #", 0.5)
        await cmd("Go_To_Cue Out Time 0 #", 0.3)

    for keyname in ("cue_only", "cueonly"):
        await build()
        await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.4)
        await cmd("Chan 5 At 50 #")
        # partial command line (no Enter), press the key, read it back, Enter
        await c.send("/eos/newcmd", f"Update Cue {LIST} / 1 ")
        await asyncio.sleep(0.3)
        await c.press_key(keyname, settle=0.25)
        await asyncio.sleep(0.2)
        cmdline = last["cmd"]
        await c.press_key("enter", settle=0.3)
        await asyncio.sleep(0.4)
        await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.5)
        c1 = await read_ch5()
        await cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.5)
        c2 = await read_ch5()
        landed = c1 not in ("100", "FL", "?")
        cueonly = landed and c2 in ("100", "FL")
        verdict = (
            "CUE ONLY WORKS" if cueonly
            else "update FAILED (no change)" if not landed
            else "tracked (NOT cue only)"
        )
        print(f"  key '{keyname}': cmd='{cmdline}'  cue1={c1} cue2={c2} -> {verdict}")

    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
