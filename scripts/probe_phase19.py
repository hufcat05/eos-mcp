r"""Phase 19 rule-5 probe: Record_Only (cues), Sneak, Mark over OSC.

Verifies, one keyword at a time, what Eos 3.3.8 accepts and what it DOES —
acceptance via the per-user echo (reinterpretation-safe), semantics via live
level readback (_sample_channel) and single-mutation cue-chunk diffs. Nothing
is encoded in a tool until it's on this probe's OK list (and in
docs/eos-osc-findings.md).

Under test (UNVERIFIED before this probe):
  * Record_Only Cue <l>/<n> # #   — keyword acceptance for CUES (verified for
    presets in 16a), and the semantic that matters: manual-only capture (a
    cue-sourced level on stage must NOT bleed into the recorded cue).
  * Sneak: `Chan N Sneak #`, `Chan N Sneak <t> #`, bare `Sneak <t> #` —
    restore manual levels to background (cue value if one is active, else
    out) instead of Go_To_Cue Out nuking the whole stage.
  * Mark: `Cue <l>/<n> Mark #` — where the flag lands in the cue GET reply,
    whether it is a TOGGLE (like AllFade) or idempotent, and the reference
    form `Cue <l>/<n> Mark Cue <l>/<m> #` (ordering semantics unknown).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase19
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError
from eos_mcp.mcp_server import _sample_channel

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    async def cmd(s: str, pause: float = 0.45) -> bool:
        try:
            await c.newcmd(s, verify=True)
            print(f"  ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def level(chan: int) -> float:
        summary, _hs = await _sample_channel(c, chan, settle=0.5)
        intens = summary.get("Intens") or {}
        return float(intens.get("current", -1))

    async def cue_chunks(n: float) -> dict[str, list]:
        got: list = []
        prefix = f"/eos/out/get/cue/{LIST}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{LIST}/{n:g}/0")
            await asyncio.sleep(0.9)
        finally:
            c.off(prefix, got.append)
        out: dict[str, list] = {}
        for m in got:
            kind = "base"
            for k in ("fx", "links", "actions"):
                if f"/{k}/" in m.address:
                    kind = k
            out[kind] = list(m.params)
        return out

    def diff(before: list, after: list, tag: str) -> None:
        if not after:
            print(f"    !! no base chunk read after {tag}")
            return
        changes = []
        for i in range(max(len(before), len(after))):
            b = before[i] if i < len(before) else "<absent>"
            a = after[i] if i < len(after) else "<absent>"
            if b != a:
                changes.append(f"arg{i}: {b!r} -> {a!r}")
        print(f"    diff after {tag}: " + ("; ".join(changes) if changes else "NO CHANGE"))

    # --- scratch state ------------------------------------------------------
    print("-- setup --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Chan 10 At Full #")
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd("Go_To_Cue Out Time 0 #", 0.6)

    # --- Record_Only for cues ----------------------------------------------
    # Stage: chan 10 full from the CUE (playback source), chan 11 at 50 MANUAL.
    # Record_Only must capture ONLY chan 11; a full Record captures both.
    print("\n-- Record_Only: manual-only capture --")
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.8)
    await cmd("Chan 11 At 50 #")
    ro_ok = await cmd(f"Record_Only Cue {LIST} / 2 # #", 0.6)
    await cmd(f"Record Cue {LIST} / 3 # #", 0.6)

    if ro_ok:
        await cmd("Go_To_Cue Out Time 0 #", 0.8)
        await cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.8)
        l10, l11 = await level(10), await level(11)
        print(f"    fired 99/2 (Record_Only): chan10={l10:g} chan11={l11:g}"
              f"  -> {'manual-only CONFIRMED' if l10 == 0 and l11 > 0 else 'UNEXPECTED'}")
        await cmd("Go_To_Cue Out Time 0 #", 0.8)
        await cmd(f"Go_To_Cue {LIST} / 3 Time 0 #", 0.8)
        l10, l11 = await level(10), await level(11)
        print(f"    fired 99/3 (Record):      chan10={l10:g} chan11={l11:g}"
              f"  -> {'full-stage CONFIRMED' if l10 > 0 and l11 > 0 else 'UNEXPECTED'}")

    # --- Sneak ---------------------------------------------------------------
    print("\n-- Sneak: restore manual to background --")
    await cmd("Go_To_Cue Out Time 0 #", 0.6)
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.8)   # background: chan 10 full
    await cmd("Chan 10 At 20 #")
    print(f"    before sneak: chan10={await level(10):g} (manual 20 over cue Full)")
    if await cmd("Chan 10 Sneak 0 #", 0.8):
        print(f"    after `Chan 10 Sneak 0 #`: chan10={await level(10):g} "
              f"(expect 100 = cue background)")
    await cmd("Chan 10 At 20 #")
    if await cmd("Sneak 0 #", 0.8):                     # bare: ALL manual data
        print(f"    after bare `Sneak 0 #`: chan10={await level(10):g} "
              f"(expect 100 = cue background)")
    # timed form acceptance + no-background case (sneak to out)
    await cmd("Go_To_Cue Out Time 0 #", 0.6)
    await cmd("Chan 12 At 50 #")
    if await cmd("Chan 12 Sneak 2 #", 0.2):
        await asyncio.sleep(0.8)
        mid = await level(12)
        await asyncio.sleep(2.0)
        end = await level(12)
        print(f"    `Chan 12 Sneak 2 #` no background: mid-fade={mid:g} "
              f"final={end:g} (expect mid 0<x<50, final 0)")
    # bare default-time form
    await cmd("Chan 12 At 50 #")
    if await cmd("Chan 12 Sneak #", 0.2):
        print("    bare `Chan 12 Sneak #` accepted (console default sneak time)")
        await asyncio.sleep(5.5)
        print(f"    final={await level(12):g} (expect 0)")

    # --- Mark -----------------------------------------------------------------
    print("\n-- Mark: flag location + toggle-vs-idempotent + reference form --")
    base = (await cue_chunks(1)).get("base", [])
    print(f"    baseline 99/1 base ({len(base)} args): {base!r}")
    if await cmd(f"Cue {LIST} / 1 Mark #", 0.6):
        after = (await cue_chunks(1)).get("base", [])
        diff(base, after, "Mark (1st press)")
        base2 = after or base
        await cmd(f"Cue {LIST} / 1 Mark #", 0.6)
        after2 = (await cue_chunks(1)).get("base", [])
        diff(base2, after2, "Mark (2nd press — toggle?)")
    # reference mark: mark cue 3's moves back into cue 1
    pre1 = (await cue_chunks(1)).get("base", [])
    pre3 = (await cue_chunks(3)).get("base", [])
    if await cmd(f"Cue {LIST} / 3 Mark Cue {LIST} / 1 #", 0.6):
        diff(pre3, (await cue_chunks(3)).get("base", []), "ref-mark on 99/3")
        diff(pre1, (await cue_chunks(1)).get("base", []), "ref-mark effect on 99/1")
    # reversed operand order, in case the reference reads the other way
    if await cmd(f"Cue {LIST} / 1 Mark Cue {LIST} / 3 #", 0.6):
        diff(pre1, (await cue_chunks(1)).get("base", []), "reversed ref-mark on 99/1")

    # --- cleanup --------------------------------------------------------------
    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
