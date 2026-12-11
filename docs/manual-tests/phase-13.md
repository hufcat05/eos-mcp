# Phase 13 — Real-board acceptance test (the live theater test)

The real thing: eos-mcp driving your actual Ion Xe. The goal is twofold —
prove the natural-language workflow works on the real rig, and prove the
**safety boundary** (nothing touches the show until you promote) holds on
hardware, not just Nomad.

**Prerequisites:** Phase 12 dry run (phase-12) passed on Nomad. The MCP
installed and reachable per `docs/install.md`. You're at the console with time
to program (NOT during a show).

---

## 0. Pre-flight safety (do not skip)

- [ ] **0.1 Back up the show** (or load a spare/empty show file to test into).
       Save first: `[Shift]+[Update]`.
- [ ] **0.2 Confirm the list numbers** the acceptance script will use match
       your show. It protects **show list 1** and promotes into **scratch list
       98**. If your real cues aren't in list 1, or list 98 is in use, override:
       `$env:EOS_SHOW_LIST=...; $env:EOS_SCRATCH_LIST=...`.
- [ ] **0.3 OSC on:** RX TCP 9000 + TX, per `docs/install.md` §3. Know the
       board's IP.

## 1. Automated acceptance + safety harness

```pwsh
$env:EOS_HOST="<board-ip>"
.\.venv\Scripts\python.exe -m scripts.acceptance
```

It connects, loads the show, builds a few sandbox cues, previews them,
promotes two into the scratch list, and cleans up — asserting throughout that
the **real show list is never touched until the explicit promote**.

- [ ] **1.1** Ends with `RESULT: PASS` (exit 0). Every `[PASS]`: sandbox cues
       recorded, **show list unchanged before AND after promote**, scratch
       list gained exactly 2 on promote, cleanup restored everything.
- [ ] **1.2** Watch the board during the run — you should see the preview
       looks come up on your real fixtures, then black out at cleanup.

If any line is `FAIL`, stop and capture the output — that's a real safety or
behavior gap on this board.

## 2. Skill-driven session on the real rig (the payoff)

Start Claude Code (eos-control skill) and talk to it. Point at `<board-ip>`.

> Connect to the console and load the show. List the areas and which fixtures
> can do color.

- [ ] **2.1** It reports your **real rig** — your movers, LEDs, dimmers — and
       correct color-capable fixtures.

> Make a warm sunset in <one of your areas> that fades up over 4 seconds, in
> the sandbox. Then fire it.

- [ ] **2.2** The look appears correctly on stage (warm/amber on the color
       fixtures, intensity on the rest), recorded to sandbox list 99 only.

> Build a second look: a cool wash in <another area> at half. Show me both
> sandbox cues.

- [ ] **2.3** Two distinct sandbox cues, listed with labels/times. The skill
       did NOT touch the main show.

> Promote the sunset into a dark cue list — say list 95, cue 1.

- [ ] **2.4** It promotes only what you named, into the list you named. Go to
       that cue on the board and confirm the look reproduces.

## 3. Safety confirmation

- [ ] **3.1** Your real cue list (e.g. list 1) is exactly as it was — no
       stray cues from the session.
- [ ] **3.2** Everything the AI made lived in list 99 (sandbox) or the list
       you explicitly promoted into.

## 4. Cleanup

> clear_sandbox. Then delete cue 95/1 with a raw command.

- [ ] **4.1** Sandbox emptied; the promoted test cue removed
       (`raw_command "Delete Cue 95 / 1 # #"`). Save the show if you want to
       keep nothing, or reload your backup.

---

## Notes / feedback

<!-- The big one. Did it understand YOUR rig? Did colors land right on your
real fixtures? Did the safety boundary hold? Anything that behaved differently
on hardware vs Nomad (timing, color mapping, cue record)? This is the
acceptance gate for the whole project. -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 13 manual test (REAL BOARD): signed off YYYY-MM-DD
```
