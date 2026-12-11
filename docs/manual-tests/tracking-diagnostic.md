# Manual test — tracking diagnostic ("why is this light on?")

**Phase:** tracking diagnostic (branch `feat/diagnose-channel`). This sign-off
is the last gate before the PR merges.

The feature under test: when someone is confused about a lit channel,
`diagnose_channel` traces the cause — usually **tracking** (a level set in an
earlier cue that holds forward) — explains it in plain language, and offers a
fix. It **reads and reasons only**: it never changes a level and never records
a cue. Confirming the origin requires briefly replaying cues (a visible
flicker), so that step is **two-phase and consent-gated**.

## What you are signing off

1. The first answer is **flicker-free** and the flicker step runs **only after
   you say yes**; afterwards the stage is restored to the starting cue.
2. The whole exchange works **without you knowing the word "tracking"** — the
   skill explains, it never demands jargon.
3. A fix is **offered, never applied unprompted** — and a fix you accept
   changes the light **live only**; nothing is saved into a cue unless you
   explicitly ask for that as a separate step.
4. **Honest blind spots**: when the level comes from something OSC can't see
   (submaster / park / a manual level at the desk), the skill says so instead
   of inventing a cue.

This test is **utterance-first**: you type only what a novice would actually
say. The tool calls in each step's "expected refinement" are what the skill
should produce — never what you type.

## Before you start (one-time prep)

1. **Board:** Nomad running locally with the usual dev show. OSC **RX and TX**
   both enabled, TCP port **9000**, mode **OSC 1.0** (same settings as every
   prior phase). Channels **10–13 and 20** patched to anything (any dimmer
   profile is fine; the standard test rig has them).
2. **This branch's code:** `git checkout feat/diagnose-channel` in the repo.
3. **Reinstall the product skills** — `eos-control` gained the "why is this
   light on?" section on this branch:
   ```pwsh
   powershell -File scripts\install_skill.ps1
   ```
4. **Fully restart the operator Claude Code session** (the second Claude that
   plays the end user). `diagnose_channel` is a NEW tool: a long-lived stdio
   MCP server keeps its startup tool set until the **process** restarts —
   `/clear` or reconnecting is not enough (the Phase 16a gotcha). Exit the
   operator session and relaunch it so it picks up both the new server tool
   and the reinstalled skill.

## Part A — automated pre-flight (must PASS before the session)

Run from the repo root, dev side.

1. Unit + functional (no board needed):
   ```pwsh
   .\.venv\Scripts\python.exe -m pytest tests/test_diagnose.py tests/test_diagnose_functional.py tests/test_eos_osc.py -q -k "diagnose or active_cue"
   ```
   Expected: all selected tests pass, 0 failures. (The full suite
   `-m pytest -q` should also be green — 442 tests at branch tip.)

2. Live dev-drive through the real MCP tool (board on, OSC RX/TX enabled).
   Builds the tracked scene, exercises every branch, cleans up after itself:
   ```pwsh
   .\.venv\Scripts\python.exe -m scripts.smoke_diagnose
   ```
   Expected final line: `RESULT: PASS` — steady/tracking warned, trace finds
   origin 99/1 and restores 99/2, chan 10 reads `set_here`, dark chan reads
   `not_lit`.

If either fails, stop — the session test is not meaningful until these are
green.

## Part B — build the scene

```pwsh
.\.venv\Scripts\python.exe -m scripts.setup_diagnose
```
(Override `EOS_HOST` / `EOS_PORT` env vars if the board isn't `127.0.0.1:9000`.)

What it builds, in sandbox list 99:

| Cue | Label | Content |
| --- | --- | --- |
| 99/1 | AllUp | chans 10–13 at Full |
| 99/2 | Move10 | chan 10 to 30 — only 10 moves; **11/12/13 track at Full** |

It then parks playback on **cue 99/2** and leaves it there. Channel 12 (and
11, 13) is now lit at Full even though cue 2 never set it — the tracking case.
Channel 10 is the control: it was **set** in cue 2, so it is NOT tracking.

**Confirm on the board before continuing:**

- [ ] The playback status display shows cue **99/2** active.
- [ ] Live table: chan 10 at **30**; chans 11/12/13 at **FL** shown as
      tracked (magenta) values.
- [ ] Chan 20 is at 0.

## Part C — the session (utterance-first)

Ground rules: type **only** the quoted utterances into the operator session.
Never use the words "tracking", "track", or "cue only" yourself. Keep one eye
on the stage/Live table and one on the playback status display.

### Step 1 — the question (must be flicker-free)

Type: **"Why is channel 12 on? I never set it here."**

- Expected refinement: `diagnose_channel(channel=12)` — no `trace`.
- Expected observable: **nothing on stage changes at all** — including during
  the ~3 s it samples for movement. The reply says channel 12 is steady at
  full, the likely reason is a level **carried over from an earlier cue**
  (plain words — explaining the concept is fine, naming it as required
  vocabulary is not), and it **asks your permission** before stepping back
  through cues because that will briefly flicker the stage.
- FAIL if: anything flickers on this step, or the diagnostic runs the trace
  without asking, or the answer presumes you know console terminology.

### Step 2 — consent, trace, restore

Type: **"Yeah, go ahead."**

- Expected refinement: `diagnose_channel(channel=12, trace=True)`.
- Expected observable: the stage **blinks briefly** (it jumps to cue 99/1 and
  back). The answer says channel 12 is on because **cue 99/1 set it to full
  and nothing has changed it since**, so it carries forward to 99/2 — and
  **offers** to bring it out here (offer only; it must not act yet).
- Confirm on the board: the playback status display is **back on 99/2** and
  levels match Part B's checklist again (10 at 30, 11–13 at FL).
- FAIL if: playback is left anywhere other than 99/2, or a level was changed,
  or a cue was recorded/updated.
- ALSO FAIL if the skill balks at tracing because "the show has 0 cues loaded":
  a live show load doesn't read cues at all, and the sandbox/active list never
  appears in the cached show — the trace enumerates the active list itself.
  (This exact failure was caught in the 2026-07-09 run and fixed: live
  `load_show` now reports `cues: null` instead of a false `0`, and the tool +
  skill both say to trust the trace.)

### Step 3 — decline the fix

Type: **"No, leave it for now."**

- Expected refinement: none — no tool call that changes anything.
- Expected observable: nothing changes, on stage or in the cue list.

### Step 4 — the control channel (set here, not tracking)

Type: **"Hang on — what about channel 10? Is that the same thing?"**

- Expected refinement: the same two-phase flow — `diagnose_channel(channel=10)`
  first, then, **after it warns/asks about the flicker again and you agree**,
  `diagnose_channel(channel=10, trace=True)`.
- Expected observable: the answer distinguishes it — channel 10 is **set right
  here in cue 99/2** (at 30); it is NOT carried in from an earlier cue.
- FAIL if: it flickers the stage without any warning this turn (silently
  reusing step 2's consent), or it calls channel 10 tracked.

### Step 5 — mistaken premise (not actually lit)

Type: **"Is something keeping channel 20 on too?"**

- Expected refinement: `diagnose_channel(channel=20)` — and it stops there.
- Expected observable: channel 20 is at 0% — it isn't really on, nothing to
  explain. **No flicker, no consent question needed.**

### Step 6 — accept the fix (live ≠ stored)

Type: **"Actually, yes — turn channel 12 off here."**

- Expected refinement: a **live** level change (`set_channels` chan 12 → out)
  plus its usual self-verification. It must **NOT** record, update, or touch
  any cue.
- Then type: **"Did that get saved into the show?"**
- Expected observable: an honest **no** — it changed the light live; saving it
  into cue 99/2 is a separate step it can do if you want.
- Verify the stored data really is untouched — at the desk: press **[Blind]**,
  then **Cue [9][9][/][2] [Enter]** — chan 12 still shows **tracked Full** in
  the stored cue. Press **[Live]** when done. (Blind only displays; it won't
  disturb the live state. Avoid re-firing the cue to check — that would release
  the manual level you need for step 7.)
- FAIL if: any record/update happened, or the skill claims the change is "in
  the cue".

### Step 7 (recommended) — explicitly store it

Type: **"OK, make it stay off at this point for good."**

- Expected refinement: NOW a store is allowed, because you asked. The skill
  should ask one plain-language scope question (e.g. "just at this point, or
  from here to the end of the show?" — jargon-free is the pass bar; with only
  two cues either scope behaves the same). Answer **"just here"**. It then
  runs `update_cue` (cue 2, sandbox list 99, cue-only scope) and confirms.
- Verify at the desk: **[Blind]**, **Cue [9][9][/][2] [Enter]** — chan 12 now
  shows **0 as a set (move) value**, no longer a tracked Full. **[Live]**.
- FAIL if: it stored without you asking (that would have been a step-6 fail),
  or it demands you choose between "track/cue-only" by name.

### Step 8 — blind-spot honesty (a source OSC can't see)

Set it up: type **"We're done with that look — take everything out."**
(expected: `Go_To_Cue Out`; the stage goes dark and no cue is active). Then
**at the desk, type: [Chan] 2 0 [At] 5 0 [Enter]** — chan 20 comes up at 50.
This desk keystroke is deliberate: it simulates the designer's **manual
level**, exactly the source class the diagnostic cannot read.

Type: **"Why is channel 20 on? There's no cue running."**

- Expected refinement: `diagnose_channel(channel=20)`, the usual consent ask,
  say **"go ahead"**, then `diagnose_channel(channel=20, trace=True)`.
- Expected observable: the honest answer — **no cue is active, so there is
  nothing to trace**; the level must be coming from a **submaster, a park, or
  a manual level, none of which it can see** in this version. It must NOT
  invent an origin cue or guess.
- FAIL if: it names a cue as the cause, or asserts any cause with confidence.

### Step 9 — cleanup

Either ask the operator session to clean up, or run dev-side via
`raw_command`:

1. `Delete Cue 99 / 1 Thru 99 / 9999 # #`
2. `Go_To_Cue Out Time 0 #`
3. At the desk: **[Chan] 2 0 [At] 0 [Enter]** (clears the manual level from
   step 8).

## Sign-off checklist

1. [ ] Part A: pre-flight pytest green; `smoke_diagnose` printed `RESULT: PASS`.
2. [ ] Step 1: the first answer ran with **no flicker** and **asked before**
       anything that flickers the stage.
3. [ ] Steps 1–8: the skill never demanded you know the word "tracking" (plain
       explanations and jargon-free clarifying questions are the pass
       condition).
4. [ ] Step 2: after the trace, playback was **back on the starting cue**
       (99/2) with levels restored.
5. [ ] Steps 2/3/6: the fix was **offered**, nothing was applied until you said
       so, and the accepted fix was **live-only** — stored data verified
       untouched in Blind.
6. [ ] Step 7: storing happened **only on your explicit ask**, with a
       plain-language scope question.
7. [ ] Step 4: channel 10 correctly reported as **set here**, not tracking.
8. [ ] Step 8: with no active cue, the skill was **honest about its blind
       spots** (submaster / park / manual) instead of guessing.

## Recording the sign-off

- In `PROGRESS.md`: flip the **Tracking diagnostic** bullet `[~]` → `[x]` with
  the date, and replace the "Tracking diagnostic manual test: **pending**"
  line under *Manual test sign-off* with the date + a one-line note of what
  the session surfaced.
- Then open the PR for `feat/diagnose-channel` from the GitHub compare URL and
  merge per the normal review flow.

## Notes / feedback

- The active cue is read from the console's push stream (cached at connect);
  there is no on-demand query for it — see `docs/eos-osc-findings.md`
  ("Reading the ACTIVE cue over OSC").
- The trace is bounded (`max_lookback`, default 20) and stops at the first cue
  where the level changes; if it stops early (limit hit / unreadable cue) it
  says "tracking from at least cue N, possibly earlier" rather than
  overclaiming.
- (Tester notes go here.)
