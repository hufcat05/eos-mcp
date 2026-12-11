r"""Set up the Phase 19 manual test (cue hygiene: Record_Only / Sneak / Mark).

Builds, then parks the stage on cue 99/2 with the practice fader UP:
  * cue 99/1 "Preshow" - dimmer 1 @ 50; mover 10 LIT at Full, home position
  * cue 99/2 "Evening" - mover OUT; dimmers 1-3 @ Full; LED 21 @ 60 BLUE
  * cue 99/3 "Spot"    - mover 10 RETURNS at Full, AMBER, Pan 60 / Tilt 40
  * sub 31 "Wash"      - dimmer 4 @ 60, raised to Full (the "designer's
    fader" the Record_Only step must keep OUT of a recorded cue)

The lit -> dark -> returns-moved shape (mover in 1, out in 2, back moved in
3) is the textbook marking case: cue 3 unmarked visibly crawls, and the mark
step's desk-driven GO run answers the open premark question (see
docs/eos-osc-findings.md "Cue hygiene").

Expected state after setup: the script prints `Ready`, the stage shows the
Evening look PLUS the sub's wash on dimmer 4, and sandbox list 99 holds the
three cues. The wash being up is intentional — it is the bleed the test
records around.

Usage: .\.venv\Scripts\python.exe -m scripts.setup_phase19
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 99
SUB = 31
MOVER = 10
LED = 21


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(pause)

    # VERIFY the rig before building — never assume the patch. The mark step
    # NEEDS a mover on chan 10 and the sneak step a color LED on 21.
    from eos_mcp.eos_show import ShowLoader

    patched = {ch.num: ch for ch in await ShowLoader(c).load_patch()}
    needed = [1, 2, 3, 4, MOVER, LED]
    missing = [n for n in needed if n not in patched]
    if missing:
        await c.close()
        raise SystemExit(
            f"ABORT: channels {missing} are not patched on this console — "
            f"patch them (config/test_theater.asc) and re-run. "
            f"Patched channels: {sorted(patched)}"
        )

    def model(n: int) -> str:
        return patched[n].parts[0].model if patched[n].parts else "?"

    mover_model = model(MOVER).lower()
    if "aura" not in mover_model and "mac" not in mover_model:
        print(f"WARNING: chan {MOVER} is {model(MOVER)!r} — the mark step "
              "needs a MOVER there (pan/tilt).")
    print(f"rig OK: {needed} patched (chan {MOVER} = {model(MOVER)}, "
          f"chan {LED} = {model(LED)})")

    await c.go_live()
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd("Sneak 0 #", 0.8)
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd(f"Delete Sub {SUB} # #", 0.6)  # rejects if absent — fine

    # cue 1 "Preshow": the mover LIT at home so the lit -> dark -> returns
    # shape exists (a mover dark from the top may have no mark source).
    await cmd(f"Chan {MOVER} Pan 0 Tilt 0 #")
    await cmd("Chan 1 At 50 #")
    await cmd(f"Chan {MOVER} At Full #")
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd(f"Cue {LIST} / 1 Label Preshow #")

    # cue 2 "Evening": mover OUT; the look the session parks on.
    await cmd(f"Chan {MOVER} At 0 #")
    await cmd("Chan 1 Thru 3 At Full #")
    await cmd(f"Chan {LED} At 60 #")
    await cmd(f"Chan {LED} Hue 240 Saturation 100 #")  # blue
    await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await cmd(f"Cue {LIST} / 2 Label Evening #")

    # cue 3 "Spot": the mover returns at a NEW position/color — unmarked it
    # visibly crawls into place during the fade; that's the mark step's
    # observable.
    await cmd(f"Chan {MOVER} At Full Pan 60 Tilt 40 #")
    await cmd(f"Chan {MOVER} Hue 30 Saturation 90 #")  # amber
    await cmd(f"Record Cue {LIST} / 3 # #", 0.5)
    await cmd(f"Cue {LIST} / 3 Label Spot #")

    # sub 31 "Wash": dimmer 4. Built AFTER the cues so its level can't bleed
    # into them; raised so the Record_Only step has real bleed to dodge.
    await cmd("Go_To_Cue Out Time 0 #", 0.8)
    await cmd("Sneak 0 #", 0.8)
    await cmd("Chan 4 At 60 #")
    await cmd(f"Record Sub {SUB} # #", 0.6)
    await cmd(f"Sub {SUB} Label Wash #")
    await cmd("Sneak 0 #", 0.8)
    await cmd(f"Sub {SUB} At Full #", 0.8)

    # park the stage on cue 2 with the wash up — the session starts here.
    await cmd(f"Go_To_Cue {LIST} / 2 Time 0 #", 0.8)

    print(
        "Ready. Stage: cue 99/2 'Evening' (dimmers 1-3 Full, strip 21 blue "
        "60, mover dark) PLUS sub 31 'Wash' (dimmer 4 at 60) — the wash "
        "being up is INTENTIONAL, it is the bleed the test works around.\n"
        "Sandbox list 99: 1 'Preshow' (mover lit, home), 2 'Evening', "
        "3 'Spot' (mover returns amber at a new position).\n"
        "Drive the utterances in docs/manual-tests/phase-19.md from a FRESH "
        "operator session.\n"
        "Cleanup later: clear_sandbox, raw_command 'Delete Sub 31 # #', "
        "then 'Go_To_Cue Out Time 0 #'."
    )
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
