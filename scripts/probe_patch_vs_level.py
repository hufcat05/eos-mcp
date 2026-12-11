r"""Patch state vs live level are ORTHOGONAL — what does the console actually
report when they disagree?

Scenario that confused the skill (owner, 2026-06-12): unpatch a channel that
is sitting at a live level. Unpatch removes the FIXTURE (type/address); the
LEVEL is untouched — and the skill couldn't reconcile "I removed it" with
"it's still at 75%". The first run of this probe also showed the unpatch
READBACK (/eos/get/patch) *timing out* on such a channel, which the Phase 14
silence-guard turns into a raise — a second, mechanical half of the bug.

This version reads RAW OSC defensively (never mutates before observing, never
crashes on a timeout) to pin down, for channel 62, the exact reply in three
states: patched+levelled, unpatched+levelled, and after the level is cleared.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_patch_vs_level
"""

from __future__ import annotations

import asyncio
import os
import re

from eos_mcp.eos_osc import EosClient

_LEVEL = re.compile(r"\[\s*(\w+)\s*\]")
CH = 62


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=9000, mode="1.0", user=2)
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    raw_chan: dict[str, str] = {"text": ""}
    c.on("/eos/out/active/chan", lambda m: raw_chan.__setitem__(
        "text", str(list(m.params)[0]) if m.params else ""))

    async def get_patch_raw(chan: int) -> str:
        got: list = []
        prefix = f"/eos/out/get/patch/{chan}/"
        # also catch the bare (suffixless) empty-slot reply
        bare = f"/eos/out/get/patch/{chan}/1"
        c.on(prefix, got.append)
        c.on(bare, got.append)
        try:
            await c.send(f"/eos/get/patch/{chan}/1")
            await asyncio.sleep(1.2)
        finally:
            c.off(prefix, got.append)
            c.off(bare, got.append)
        if not got:
            return "NO REPLY (timeout)"
        return " | ".join(
            f"{m.address.split('/patch/'+str(chan)+'/1')[-1] or '<base>'}"
            f"={[str(a)[:18] for a in list(m.params)[:6]]}"
            for m in got
        )

    async def level_raw(chan: int) -> str:
        raw_chan["text"] = ""
        await c.send("/eos/user/2/newcmd", "Chan 999 #")
        await asyncio.sleep(0.2)
        await c.send("/eos/user/2/newcmd", f"Chan {chan} #")
        await asyncio.sleep(0.4)
        m = _LEVEL.search(raw_chan["text"])
        return f"{m.group(1) if m else '?'}  (raw {raw_chan['text']!r})"

    async def snap(tag: str) -> None:
        print(f"\n--- {tag} ---")
        print(f"  /eos/get/patch/{CH}/1 -> {await get_patch_raw(CH)}")
        print(f"  active/chan level    -> {await level_raw(CH)}")

    async def key(k: str) -> None:
        await c.send(f"/eos/user/2/key/{k}", 1.0)
        await asyncio.sleep(0.04)
        await c.send(f"/eos/user/2/key/{k}", 0.0)
        await asyncio.sleep(0.3)

    async def nc(cmd: str) -> None:
        await c.send("/eos/user/2/newcmd", cmd)
        await asyncio.sleep(0.5)

    # observe CURRENT state first (may be the user's leftover 62 @ 75%)
    await snap("AS FOUND (current board state for 62)")

    # never-existed channel, for contrast
    print(f"\n--- contrast: /eos/get/patch/8500/1 (never existed) -> "
          f"{await get_patch_raw(8500)}")

    print("\n=== build the confusing state cleanly ===")
    await key("live")
    await nc("Go_To_Cue Out Time 0 #")
    await key("patch")
    await key("patch")
    await nc(f"Chan {CH} Type Martin Mac_Aura_Standard #")
    await nc(f"Chan {CH} At 450 #")
    await key("live")
    await nc(f"Chan {CH} At 75 #")
    await snap("A. patched (Mac Aura @450) + levelled 75%")

    print("\n=== unpatch in the Patch display (fixture gone, level left) ===")
    await key("patch")
    await key("patch")
    await nc(f"Chan {CH} Unpatch # #")
    await key("live")
    await snap("B. UNPATCHED but still at 75% (the confusing state)")

    print("\n=== clear the level: Chan 62 At Out ===")
    await nc(f"Chan {CH} At Out #")
    await snap("C. after At Out (level cleared, still unpatched)")

    print("\n=== Delete Chan 62 entirely (removes it from the channel list) ===")
    await key("patch")
    await key("patch")
    await nc(f"Delete Chan {CH} # #")
    await key("live")
    await snap("D. after Delete Chan (gone from the channel list)")

    print("\ncleanup: blackout")
    await nc("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
