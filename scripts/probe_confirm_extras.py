r"""Follow-up probe to probe_record_confirm: two open syntax questions
feeding the same fix PR.

1. Does `Record Sub <n>` onto an EXISTING sub also raise "Please Confirm"
   (same class as Record Cue / Copy_To)? And does `# #` fix + stay safe
   when fresh?
   Discriminator: sub label readback via /eos/get/sub.

2. Is a DOWN-ONLY cue time settable as `Cue <l>/<n> Time Down <d> #`?
   (Needed to fix record_sandbox_cue(down=...) being silently dropped
   when `up` is None.)
   Discriminator: down time readback via /eos/get/cue (arg 5, ms).

Uses sandbox list 99 + subs 90/91 only. Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_confirm_extras
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_console import parse_named_list
from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox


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

    async def newcmd(cmd: str, pause: float = 0.6) -> None:
        print(f"  > {cmd}")
        await c.send("/eos/newcmd", cmd)
        await asyncio.sleep(pause)

    async def key(k: str) -> None:
        await c.send(f"/eos/key/{k}", 1.0)
        await asyncio.sleep(0.03)
        await c.send(f"/eos/key/{k}", 0.0)
        await asyncio.sleep(0.2)

    async def read_subs() -> dict[float, str]:
        collected: list = []

        def handler(msg) -> None:
            collected.append(msg)

        c.on("/eos/out/get/sub/", handler)
        try:
            msg = await c.query(
                "/eos/get/sub/count", expect="/eos/out/get/sub/count", timeout=2.0
            )
            n = int(list(msg.params)[0]) if list(msg.params) else 0
            for i in range(n):
                await c.send("/eos/get/sub/index", i)
                await asyncio.sleep(0.3)
        finally:
            c.off("/eos/out/get/sub/", handler)
        return {d["num"]: d["label"] for d in parse_named_list(collected, "sub")}

    sb99 = Sandbox(c, 99)

    async def cue_times(num: float) -> tuple:
        for cu in await sb99.list_cues():
            if cu.num == num:
                return (cu.label, cu.up_time, cu.down_time)
        return ("<missing>", None, None)

    # ---- setup -----------------------------------------------------------
    print("\n=== setup ===")
    await key("live")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
    await newcmd("Delete Sub 90 # #", 0.4)
    await newcmd("Delete Sub 91 # #", 0.4)

    # ---- TEST 1: sub overwrite confirm -----------------------------------
    print("\n=== TEST 1a: fresh Record Sub 90, single '#' (baseline) ===")
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Sub 90 Label SUBORIG #", 1.0)
    print(f"  subs={await read_subs()}")

    print("\n=== TEST 1b: RE-record Sub 90 (exists), single '#' ===")
    await newcmd("Record Sub 90 Label SUBNEW #", 1.2)
    subs = await read_subs()
    print(f"  RESULT: subs={subs}")
    print("  VERDICT: SUBORIG => sub re-record DID NOT land (same bug);"
          " SUBNEW => landed")

    print("\n=== TEST 1c: RE-record Sub 90 with '# #' ===")
    await newcmd("Record Sub 90 Label SUBNEW2 # #", 1.2)
    print(f"  RESULT: subs={await read_subs()}")

    print("\n=== TEST 1d: FRESH Record Sub 91 with '# #' (fix safe?) ===")
    await newcmd("Record Sub 91 Label FRESHSUB # #", 1.2)
    print(f"  RESULT: subs={await read_subs()}")

    # ---- TEST 2: down-only cue time --------------------------------------
    print("\n=== TEST 2: down-only cue time syntax ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Chan 10 At Full #")
    await newcmd("Record Cue 99 / 1 # #", 1.0)
    print(f"  before: {await cue_times(1.0)}")
    await newcmd("Cue 99 / 1 Time Down 4 #", 1.0)
    label, up, down = await cue_times(1.0)
    print(f"  RESULT after 'Time Down 4': up={up} down={down}")
    print("  VERDICT: down=4.0 and up unchanged => down-only syntax works")

    # ---- cleanup ----------------------------------------------------------
    print("\n=== cleanup ===")
    await newcmd("Go_To_Cue Out Time 0 #", 0.4)
    await newcmd("Delete Cue 99 / 1 Thru 99 / 9999 # #", 0.4)
    await newcmd("Delete Sub 90 # #", 0.4)
    await newcmd("Delete Sub 91 # #", 0.4)
    print(f"  subs={await read_subs()}")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
