r"""Set up the Phase 18 manual test (discrete timing + cue attributes).

Builds in sandbox list 99, then blacks out:
  * cue 99/1 "Night" — chans 10-13 + 21 @ Full, all BLUE
  * cue 99/2 "Dawn"  — same rig AMBER (chan 10 dims to 30)

Cue 1 -> cue 2 is a guaranteed STORED color move (blue -> amber): a cue's
color time is only visible when the cue causes a color MOVE, and relying on
whatever color the rig happened to hold made the first version of this test
non-deterministic (2026-07-10 failure: cue 1 stored the same blue the strip
was already parked on, so the color time showed nothing).

The owner then drives a fresh skill session with the utterances in
docs/manual-tests/phase-18.md (timing edits + a discrete-timing build).

Usage: .\.venv\Scripts\python.exe -m scripts.setup_phase18
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 99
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

    # VERIFY the rig before building — never assume the patch (the console's
    # show is whatever earlier sessions left; a missing channel here must be
    # a loud failure, not a silently wrong test scene).
    from eos_mcp.eos_show import ShowLoader

    patched = {ch.num: ch for ch in await ShowLoader(c).load_patch()}
    needed = [10, 11, 12, 13, LED]
    missing = [n for n in needed if n not in patched]
    if missing:
        await c.close()
        raise SystemExit(
            f"ABORT: channels {missing} are not patched on this console — "
            f"patch them (patch_fixture / config/test_theater.asc) and re-run. "
            f"Patched channels: {sorted(patched)}"
        )
    led_model = patched[LED].parts[0].model if patched[LED].parts else "?"
    if "dimmer" in led_model.lower():
        print(f"WARNING: chan {LED} is a dimmer ({led_model}) — the color "
              "steps of this test need a color-capable fixture there.")
    print(f"rig OK: {needed} patched (chan {LED} = {led_model})")

    await c.go_live()
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)

    # The two cues MUST hold different stored colors: a cue's color TIME is
    # only visible when the cue causes a color MOVE, and the pre-fire color
    # state is whatever the rig happens to hold (2026-07-10 manual-test
    # failure: cue 1 stored the same blue the strip was already sitting on,
    # so an 8s color time showed nothing). Blue -> amber between cue 1 and
    # cue 2 makes the observable deterministic.
    await cmd(f"Chan 10 Thru 13 + {LED} At Full #")
    await cmd(f"Chan 10 Thru 13 + {LED} Hue 240 Saturation 100 #")  # blue
    # Record and Label are SEPARATE commands: an inline `Record ... Label X # #`
    # swallows the first `#` into the label (stored as "X #" — the documented
    # terminal-clause trap the eos_cmd builders avoid).
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    await cmd(f"Cue {LIST} / 1 Label Night #")
    await cmd(f"Chan 10 Thru 13 + {LED} Hue 30 Saturation 90 #")  # amber
    await cmd("Chan 10 At 30 #")
    await cmd(f"Record Cue {LIST} / 2 # #", 0.5)
    await cmd(f"Cue {LIST} / 2 Label Dawn #")
    await cmd("Go_To_Cue Out Time 0 #", 0.5)

    print(
        "Ready. Sandbox list 99:\n"
        "  cue 1 'Night' - chans 10-13 + 21 at Full, all BLUE\n"
        "  cue 2 'Dawn'  - same rig AMBER (chan 10 dims to 30)\n"
        "Cue 1 -> cue 2 is a guaranteed stored color MOVE (blue -> amber), so\n"
        "a color time/delay on cue 2 is always visible. Rig is dark. Drive the\n"
        "utterances in docs/manual-tests/phase-18.md from a FRESH operator\n"
        "session. Cleanup later: raw_command \"Delete Cue 99 / 1 Thru 99 / "
        "9999 # #\" then \"Go_To_Cue Out Time 0 #\"."
    )
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
