r"""Phase 16b setup: build the six representative cue forms over OSC so the
ONLY manual step left for the tester is the USITT ASCII export (which has no
OSC trigger). Builds into scratch cue list 95 and reads each cue back to
confirm the build before hand-off (rule 4).

Forms (exercise every 16b parser path on export):
  95/1  Base    — chans 1-4 @ Full                 (tracked source)
  95/2  Move    — chan 2 -> 50, others track       ($$ChanMove vs Chan)
  95/3  Blocked — Block flag                        (level-flag 'b' prefix)
  95/4  Times   — up 4 / down 6, delay 1            ($$TimeUp/$$TimeDown literals)
  95/5  Default — recorded at console default time  (use-default flag -> None)
  95/6  Follow  — follow 3s                          ($$Follow, from cue START)
  95/7  Hang    — hang 2s                            ($$Hang, from cue COMPLETION)

Cue base-chunk arg positions used for read-back (verified live, Eos 3.3.8):
  3 up_ms, 4 up_delay_ms, 5 down_ms, 6 down_delay_ms, 20 follow_ms, 21 hang_ms.
(A channel-level block does not surface in the base chunk — it's confirmed via
the `b` level prefix on the ASCII export.)

    .\.venv\Scripts\python.exe -m scripts.setup_phase16b

Env overrides: EOS_HOST, EOS_PORT. The cues are LEFT in place for export;
the rig is blacked out at the end but nothing is deleted.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 95


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=int(os.environ.get("EOS_PORT", "9000")), mode="1.0")
    await c.connect()
    print("connected; ping:", await c.ping(timeout=2.0))
    await c.go_live()

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(pause)

    print(f"building cue forms in scratch list {LIST} ...")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #", 0.4)

    await cmd("Chan 1 Thru 4 At Full #")
    await cmd(f"Record Cue {LIST} / 1 Label Base # #", 0.6)
    await cmd("Chan 2 At 50 #")
    await cmd(f"Record Cue {LIST} / 2 Label Move # #", 0.6)

    await cmd("Chan 1 Thru 4 At Full #")
    await cmd(f"Record Cue {LIST} / 3 Label Blocked # #", 0.6)

    await cmd(f"Record Cue {LIST} / 4 Label Times # #", 0.6)
    await cmd(f"Cue {LIST} / 4 Time 4 / 6 #")
    await cmd(f"Cue {LIST} / 4 Delay 1 #")

    await cmd(f"Record Cue {LIST} / 5 Label Default # #", 0.6)

    await cmd(f"Record Cue {LIST} / 6 Label Follow # #", 0.6)
    await cmd(f"Cue {LIST} / 6 Follow 3 #")

    await cmd(f"Record Cue {LIST} / 7 Label Hang # #", 0.6)
    await cmd(f"Cue {LIST} / 7 Hang 2 #")

    # CHANNEL-level block on a TRACKED channel (3) of cue 3. Block the channel
    # that is TRACKING — NOT the moving ch2: a channel that already has a hard
    # move has nothing to block, so it never exports a `b`. Documented path:
    # recall the cue live, select the channel, Block, Update. Surfaces only as a
    # `b` level prefix on the ASCII export (no OSC readback for per-chan block).
    # In cue 3: BLOCK tracked ch3 AND ASSERT tracked ch1, in one recall+Update.
    # Exports `$$Param 3 1@b255` (block) + `$$Param 1 1@a<lvl>` (assert). Cue 3's
    # TIME is not a checked form, so the Update changing it is harmless — unlike
    # cue 5, whose default-time check an assert's Update would clobber.
    # Null / Release have NO direct channel command on this build (probed:
    # Syntax Error), so they stay banner-documented + unit-tested, not built.
    await cmd(f"Go_To_Cue {LIST} / 3 Time 0 #")
    await cmd("Chan 3 Block #")
    await cmd("Chan 1 Assert #")
    await cmd(f"Update Cue {LIST} / 3 #", 0.6)

    # --- read back each cue's base chunk and check the build ---
    async def cue_args(n: int) -> list:
        got: list = []
        prefix = f"/eos/out/get/cue/{LIST}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{LIST}/{n}/0")
            await asyncio.sleep(0.9)
        finally:
            c.off(prefix, got.append)
        base = [m for m in got if "/list/" in m.address and len(list(m.params)) > 10]
        return list(base[0].params) if base else []

    def g(args: list, i: int):
        return args[i] if i < len(args) else None

    print("\n--- read-back ---")
    checks: list[tuple[str, bool]] = []
    a = {n: await cue_args(n) for n in range(1, 8)}
    checks.append(("95/1 + 95/2 recorded (tracked move; levels export-only)",
                   bool(a[1]) and bool(a[2])))
    # a CHANNEL-level block isn't in the cue base chunk over OSC (only the
    # export carries the `b` level prefix) — just confirm the cue exists; the
    # prefix is verified on re-export.
    checks.append(("95/3 recorded (chan-3 tracked block -> 'b' prefix, export-verified)",
                   bool(a[3])))
    checks.append(("95/4 times up=4000 down=6000 delay=1000",
                   g(a[4], 3) == 4000 and g(a[4], 5) == 6000
                   and g(a[4], 4) == 1000 and g(a[4], 6) == 1000))
    checks.append(("95/5 default time (arg3 == -1)", g(a[5], 3) == -1))
    checks.append(("95/6 follow == 3000ms (arg20)", g(a[6], 20) == 3000))
    checks.append(("95/7 hang == 2000ms (arg21)", g(a[7], 21) == 2000))

    all_ok = True
    for label, ok in checks:
        all_ok = all_ok and ok
        print(f"  [{'OK  ' if ok else 'FAIL'}] {label}")

    await cmd("Go_To_Cue Out Time 0 #", 0.3)
    await c.close()

    print("\n" + ("=" * 60))
    if all_ok:
        print(f"PASS — all forms built in list {LIST}. NEXT (manual): export the show")
        print("  Browser -> File -> Export -> USITT ASCII")
        print("  save as tests/fixtures/phase16b_cues.asc, then run the verify")
        print("  one-liner in docs/manual-tests/phase-16b.md.")
    else:
        print("FAIL — one or more forms did not build; do NOT export yet.")
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
