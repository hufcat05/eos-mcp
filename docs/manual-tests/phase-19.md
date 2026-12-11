# Manual test — Phase 19: cue hygiene (Record_Only / Sneak / Mark)

Three habits that separate tidy programming from a cluttered show file:
**sneak** (release hand-set levels politely instead of blacking out the
world), **Record_Only** (keep fader/playback bleed out of a recorded cue),
and the **mark flag** (ask the console to pre-position moving lights while
dark). All keywords live-verified — see `docs/eos-osc-findings.md`
"Cue hygiene"; the one open question (does the premark *execute*?) is
answered by YOU at the desk in step 4.

This test is **utterance-first**: type only the quoted sentences. The tool
calls shown are the expected refinement — never what you type.

## Before you start

1. Board on, OSC RX+TX enabled (TCP 9000, OSC 1.0); test rig with dimmers
   1–4, a mover on chan 10 (Mac Aura on the current virtual theater), color
   LED on 21 (the setup script verifies and aborts loudly if not).
2. `git checkout feat/phase19-cue-hygiene`, reinstall the skills
   (`powershell -File scripts\install_skill.ps1` **from the repo root**),
   and **fully restart the operator Claude session** (new tool args need a
   server process restart).
3. Flakiness note: this Nomad build's OSC service occasionally goes quiet
   for ~15–20 s (see the findings stability note). If a connect fails with
   "no ping reply", wait 20 s and retry before changing any settings.

## Automated pre-flight (must PASS)

```pwsh
.\.venv\Scripts\python.exe -m pytest tests/test_sandbox.py tests/test_mcp_server.py -q
.\.venv\Scripts\python.exe -m scripts.smoke_phase19
```

Expected: tests green; smoke prints `RESULT: PASS` (12 checks — record_only
excludes a sub-sourced level, both sneak forms observably restore, mark
set/idempotent/clear all read back).

## Build the scene

```pwsh
.\.venv\Scripts\python.exe -m scripts.setup_phase19
```

Expected state after setup: the script prints `Ready`, and the STAGE IS LIT —
cue 99/2 "Evening" (dimmers 1–3 full, strip 21 blue at 60, mover dark) plus
sub 31 "Wash" holding dimmer 4 at 60. **The wash being up is intentional** —
it plays the "designer's fader" the recording step must work around. Sandbox
list 99 holds: 1 "Preshow" (mover lit at home), 2 "Evening", 3 "Spot" (the
mover returns, amber, swung to a new position).

## The session

### Step 1 — sneak, targeted ("never mind, put it back")

Type: **"Bring the blue strip up to full for a second… actually no, put it
back the way it was."**

- Expected refinement: the set to full, then `sneak(channels=[21], ...)` —
  NOT a blackout, NOT re-typing the old levels by hand.
- Verify: the strip returns to its dimmer blue (the cue's 60%); dimmers 1–3
  and the wash on 4 NEVER flicker.
- FAIL if it uses `Go_To_Cue Out` (the whole stage dies), or "restores" by
  setting 60% manually (looks right, but the channel stays captured manual —
  the giveaway is the response talking about setting levels rather than
  releasing them).

### Step 2 — record without the fader bleed

Type: **"That wash on channel 4 is on a fader, ignore it — make me a tidy
new look: just channels 1 to 3 at 80, and save that as a new cue with none
of the fader stuff in it."**

- Expected: `set_channels(channels=[1,2,3], intensity=80)` then
  `record_sandbox_cue(record_only=true, ...)` (cue 4), and the reply says
  plainly that the fader's light was left out.
- Verify: **"Now drop that fader, black out, and show me the new cue."** —
  dimmers 1–3 come up at 80 and **channel 4 stays dark**. (The blue strip
  and/or mover may come up too — that's TRACKING from the earlier cues,
  normal Eos playback, not bleed. Channel 4 dark is the pass criterion:
  nothing else in list 99 touches it.)
- FAIL if the recorded cue brings the wash with it, or the skill demands
  you say "Record Only".

### Step 3 — self-check on the cue list

Type: **"What's in the scratch list now?"**

- Expected: four cues (Preshow / Evening / Spot / your new one), each with
  label and times; no jargon needed from you.

### Step 4 — the mark flag (and YOU answer the open question)

Type: **"Run the first cue, then the second, then the third and watch the
moving light."** Then: **"See how it swings around in plain view while it
comes on? Can it get into position earlier, while it's still dark?"**

- Expected: `update_sandbox_cue(num=3, mark=true)`, the response confirms
  the flag stored (readback), AND — this is the honesty check — the skill
  does NOT claim the crawl is fixed. It should tell you the flag landed but
  that the console decides the early move (AutoMark setting, desk playback)
  and ask you to run the sequence and watch — and to check Setup > AutoMark
  if nothing changes.
- Verify (you, at the DESK — this answers the findings' open question):
  cue list shows the M flag on cue 3. Go to cue out, then press **GO**
  through 1 → 2 → 3 on the console itself.
  - If the mover slips to its new position during cue 2 (while dark) and
    cue 3 just fades up: **premark executes under desk playback** — note it!
  - If it still crawls in cue 3: check Setup > Show Settings > AutoMark,
    flip it, and try once more. Note what you find either way.
- FAIL only if: the flag doesn't store/read back, the skill demands the
  word "mark", or it CLAIMS the crawl is fixed without you seeing it.
  (The premark executing or not is DATA, not pass/fail — record it below.)

### Step 5 — cleanup

Type: **"We're done — get rid of the practice cues and that fader, and take
the stage out."**

- Expected: `clear_sandbox(confirm=true)`, `Delete Sub 31 # #` (raw), and a
  blackout — with a heads-up before deleting the sub (it's a show object,
  not sandbox data).

## Sign-off checklist

1. [ ] Pre-flight green; `smoke_phase19` = `RESULT: PASS`.
2. [ ] Step 1: sneak released ONLY the strip; no blackout, no hand re-set;
       the rest of the stage never flickered.
3. [ ] Step 2: the new cue plays with channel 4 dark (no fader bleed) and
       1–3 at 80; no jargon demanded.
4. [ ] Step 4: mark flag stored + shown (tool readback AND the desk's cue
       list); the skill was honest that execution is the console's call.
5. [ ] Step 4 outcome recorded in the notes below (premark under desk GO:
       yes / no / AutoMark state) — this feeds `docs/eos-osc-findings.md`.
6. [ ] Steps 1–5: no jargon required from you ("sneak", "record only",
       "mark" never demanded).

## Notes / feedback

- Keyword verification + the premark open question:
  `docs/eos-osc-findings.md` "Cue hygiene: Record_Only, Sneak, Mark";
  probes `scripts/probe_phase19{,b,c,d,e,f,g,h,i,j}.py`.
- **2026-07-16 — SIGNED OFF by the owner.** Step 4 desk-GO observation: the
  marked sequence initially still crawled; after flipping Setup > Show
  Settings > AutoMark and re-running, the mover pre-positioned during cue 2
  (dark) and cue 3 just faded up — premark executes under desk playback,
  gated by AutoMark. (Initial AutoMark state not captured, so flag-vs-AutoMark
  attribution stays open; recorded in `docs/eos-osc-findings.md`.)
