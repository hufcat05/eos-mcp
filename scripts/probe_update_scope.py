r"""Phase 17 probe (rule 5): crack Update scope — Cue Only / Track / Trace.

Prior finding: `Update Cue X #` works, but the `Cue Only` typed keyword was
rejected once ("haven't found a way yet"). Re-attack it, and — since cue levels
aren't OSC-readable — verify the EFFECT through LIVE channel output: build a
tracking sequence, change an earlier cue, Update with a scope, then Go_To a
later cue and read the channel's live level to see whether the change tracked.

    100 at the later cue = change did NOT track forward (Cue Only)
     50 at the later cue = change tracked forward (Track)

    .\.venv\Scripts\python.exe -m scripts.probe_update_scope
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

    last = {"v": ""}

    def on_chan(m: object) -> None:
        p = list(m.params)  # type: ignore[attr-defined]
        if p:
            mt = _LEVEL.search(str(p[0]))
            if mt:
                last["v"] = mt.group(1)

    c.on("/eos/out/active/chan", on_chan)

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
        await cmd(f"Record Cue {LIST} / 2 # #", 0.5)  # tracks
        await cmd(f"Record Cue {LIST} / 3 # #", 0.5)  # tracks
        await cmd("Go_To_Cue Out Time 0 #", 0.3)

    print("\n-- scope keyword acceptance (echo-verified) --")
    await build()
    for kw in ("Cue_Only", "Track", "Trace"):
        try:
            await c.newcmd(f"Update Cue {LIST} / 2 {kw} #", verify=True)
            print(f"  ACCEPTED  Update Cue {LIST}/2 {kw} #")
        except Exception as exc:  # noqa: BLE001
            print(f"  REJECTED  Update Cue {LIST}/2 {kw} #  -> {exc}")
        await asyncio.sleep(0.3)

    print("\n-- scope EFFECT via live level on a downstream cue --")
    for scope in ("Cue_Only", "", "Trace"):
        await build()
        await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.4)
        await cmd("Chan 5 At 50 #")
        upd = f"Update Cue {LIST} / 1 {scope} #" if scope else f"Update Cue {LIST} / 1 #"
        await cmd(upd, 0.5)
        await cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.6)
        lvl = await read_ch5()
        tag = scope or "default"
        print(f"  {tag:9}: changed cue1 ch5->50, cue2 ch5 live = {lvl}  "
              f"(100=did NOT track / 50=tracked)")

    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
