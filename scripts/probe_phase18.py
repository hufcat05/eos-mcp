r"""Phase 18 rule-5 probe: per-category cue timing + cue attributes over OSC.

Verifies, one keyword at a time, what Eos 3.3.8 accepts and where each
attribute lands in the cue GET reply — by mutating ONE attribute, re-reading
the 31-arg base chunk (and the fx/links/actions sub-chunks), and printing the
diff vs the previous read. Nothing is encoded in a tool until it's on this
probe's OK list (and in docs/eos-osc-findings.md).

Under test (UNVERIFIED before this probe):
  * per-category cue timing:  Cue N Color/Focus/Beam/Intensity Time/Delay
  * record-with-attribute:    Record Cue N Color Delay 8 #
  * AllFade flag
  * Scene text + Notes text (and where they're readable)
  * Link / Loop setter syntax (args 19/23 are known readable)
  * per-channel discrete timing acceptance: Chan N Color Time 4 Delay 3 #

Already verified elsewhere (do NOT re-probe): whole-cue Time up/down (args
3/5), Delay-sets-both (4/6), Block (arg 17 'B'), Follow (20) / Hang (21),
Label. See docs/eos-osc-findings.md "Building cue forms over OSC".

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase18
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    async def cmd(s: str, pause: float = 0.45) -> bool:
        """Echo-verified send; returns acceptance instead of crashing."""
        try:
            await c.newcmd(s, verify=True)
            print(f"  ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def cue_chunks(n: float) -> dict[str, list]:
        """All four GET chunks for cue LIST/n, keyed by sub-chunk kind."""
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
            addr = m.address
            kind = "base"
            for k in ("fx", "links", "actions"):
                if f"/{k}/" in addr:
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

    # --- scratch cues ------------------------------------------------------
    print("-- build scratch cues --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Chan 10 Thru 13 At Full #")
    await cmd(f"Record Cue {LIST} / 1 Label P18 # #", 0.5)
    await cmd("Chan 10 At 50 #")
    await cmd(f"Record Cue {LIST} / 2 Label P18b # #", 0.5)

    base = (await cue_chunks(1)).get("base", [])
    print(f"\nbaseline base chunk ({len(base)} args): {base!r}\n")

    # --- per-category cue timing ------------------------------------------
    print("-- per-category cue timing --")
    for line, tag in [
        (f"Cue {LIST} / 1 Color Time 7 #", "Color Time 7"),
        (f"Cue {LIST} / 1 Color Delay 3 #", "Color Delay 3"),
        (f"Cue {LIST} / 1 Focus Time 6 #", "Focus Time 6"),
        (f"Cue {LIST} / 1 Beam Time 5 #", "Beam Time 5"),
        (f"Cue {LIST} / 1 Intensity Time 4 #", "Intensity Time 4"),
    ]:
        if await cmd(line):
            after = (await cue_chunks(1)).get("base", [])
            diff(base, after, tag)
            base = after or base

    print("\n-- record-with-attribute in one line --")
    await cmd("Chan 11 At 75 #")
    if await cmd(f"Record Cue {LIST} / 3 Color Delay 8 # #", 0.6):
        ch3 = await cue_chunks(3)
        print(f"    99/3 base: {ch3.get('base', [])!r}")

    # --- flags + attributes ------------------------------------------------
    print("\n-- AllFade / Scene / Notes / Link / Loop --")
    for line, tag in [
        (f"Cue {LIST} / 1 AllFade #", "AllFade"),
        (f"Cue {LIST} / 1 Scene Sunrise_over_the_bay #", "Scene <text>"),
        (f"Cue {LIST} / 1 Notes Check_the_cyc_color #", "Notes <text>"),
        (f"Cue {LIST} / 1 Link {LIST} / 2 #", "Link 99/2"),
        (f"Cue {LIST} / 1 Loop 3 #", "Loop 3"),
    ]:
        if await cmd(line):
            chunks = await cue_chunks(1)
            after = chunks.get("base", [])
            diff(base, after, tag)
            base = after or base
            if tag.startswith(("Scene", "Notes", "Link")):
                for k in ("fx", "links", "actions"):
                    print(f"      {k}: {chunks.get(k, [])!r}")

    # --- per-channel discrete timing (acceptance + where it shows) ---------
    print("\n-- per-channel discrete timing --")
    await cmd(f"Go_To_Cue {LIST} / 1 Time 0 #", 0.6)
    accepted = await cmd("Chan 11 Color Time 4 Delay 3 #")
    if accepted:
        await cmd(f"Update Cue {LIST} / 1 # #", 0.6)
        after = (await cue_chunks(1)).get("base", [])
        diff(base, after, "chan 11 discrete color time+delay -> update")

    # --- cleanup ------------------------------------------------------------
    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
