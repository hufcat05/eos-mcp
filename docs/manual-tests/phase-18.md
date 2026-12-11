# Manual test — Phase 18: discrete timing + cue attributes

"Color lags intensity by 2 seconds" is what separates a working cue from a
designed one. This phase adds: per-category cue timing (intensity / focus /
color / beam times and delays), hang, link + loop, allfade (handled safely as
a state — the console keyword is a toggle), scene + notes text, and DISCRETE
per-channel timing that rides `set_channels` values into a recorded cue.

This test is **utterance-first**: type only the quoted sentences. The tool
calls shown are the expected refinement — never what you type.

## Before you start

1. Board on, OSC RX+TX enabled (TCP 9000, OSC 1.0); standard test rig
   (chans 10–13 dimmers, chan 21 a color-capable LED).
2. `git checkout feat/phase18-timing`, then reinstall the skills
   (`powershell -File scripts\install_skill.ps1`) and **fully restart the
   operator Claude session** (new tool args need a server process restart).

## Automated pre-flight (must PASS)

```pwsh
.\.venv\Scripts\python.exe -m pytest tests/test_sandbox.py tests/test_mcp_server.py -q
.\.venv\Scripts\python.exe -m scripts.smoke_phase18
```

Expected: tests green; smoke prints `RESULT: PASS` (13 checks — attributes
land + read back, allfade state semantics, category reset, and BOTH the
whole-cue color time and the discrete color delay observably play back).

## Build the scene

```pwsh
.\.venv\Scripts\python.exe -m scripts.setup_phase18
```

Expected state after setup: the script prints `Ready`, sandbox list 99 holds
cue 1 "Night" and cue 2 "Dawn", and the stage is **deliberately DARK** — the
"chans 10–13 + 21 at Full, all BLUE" / "same rig AMBER (chan 10 dims to 30)"
looks are what's STORED in the cues, visible only when a cue is fired. A dark
rig here is success, not a failed setup (starting from darkness is itself part
of the test — see Step 1's FAIL condition). To spot-check: ask the operator
"what's in the scratch cue list?" (should list Night + Dawn), then "run the
first cue" (stage comes up blue at full). Cue 1 → cue 2 is
a guaranteed STORED color move (blue → amber) — a cue's color time is only
visible when the cue causes a color move, so the timing edits below target
**cue 2** and are always observable.

## The session

### Step 1 — split timing (the headline feature)

Type: **"When we go into the second cue, get the light levels there in 2
seconds but let the color take 8."**

- Expected refinement: the skill resolves "the second cue" from
  `list_sandbox_cues` (cue 2 "Dawn"), then ONE call:
  `update_sandbox_cue(num=2, up=2, category_times={"color": 8})` — the
  response shows both values.
- Verify: ask **"run the first cue, then the second"** — going into cue 2,
  chan 10 dims within ~2 s while everything eases from blue to amber over
  ~8 s.
- FAIL if it inspects the live stage and claims there are no cues (the scene
  is stored; the stage is dark), starts a record-new interview, or
  re-records.

### Step 2 — a delay, in plain words

Type: **"Actually, have the color hold off for 2 seconds before it starts."**

- Expected: `update_sandbox_cue(num=2, category_delays={"color": 2})`.
- Verify: re-run cue 1 → cue 2 — the amber shift now waits ~2 s, then eases
  in.
- FAIL if it demands the word "delay"/"discrete" from you or re-records the
  cue.

### Step 3 — hang (completion-based auto-follow)

Type: **"When the first cue finishes, hold for 2 seconds and then move on by
itself."**

- Expected: `update_sandbox_cue(num=1, hang=2)` — hang, not follow ("when it
  FINISHES" = from completion). Firing cue 1 should auto-advance into cue 2
  (the slow amber shift) ~2 s after cue 1's fade completes.

### Step 4 — self-documenting cues

Type: **"Call that second cue 'Act One - Dawn' and note that we still need
to check the cyc color."**

- Expected: `update_sandbox_cue(num=2, scene="Act One - Dawn",
  notes="check the cyc color")` (scene = the section title; notes = the
  reminder). Response shows both texts as stored.

### Step 5 — put timing back

Type: **"Never mind the color timing on that cue — put it back to normal."**

- Expected: `update_sandbox_cue(num=2, category_times={"color": None},
  category_delays={"color": None})` — reset, not some remembered number.
- Verify: response shows color time back at the default.

### Step 6 — discrete per-channel timing (build + watch)

Type: **"Build me a look where just the cyc light turns red slowly — say 6
seconds — starting 3 seconds after everything else, and save it as the next
cue."**

- Expected: `set_channels(channels=[21], color="red",
  category_times={"color": 6}, category_delays={"color": 3})` then
  `record_sandbox_cue(...)` — and the skill should say the timing only shows
  on PLAYBACK (the live change looks immediate).
- Verify: ask **"show me — run the blue cue, then the new one."** The LED
  holds blue for ~3 s after the cue fires, then eases to red over ~6 s.

### Step 7 — cleanup

Type: **"We're done — clear the scratch cues and black out."**

## Sign-off checklist

1. [ ] Pre-flight green; `smoke_phase18` = `RESULT: PASS`.
2. [ ] Step 1: "the second cue" resolved from the CUE LIST (no stage-is-dark
       detour); one call set both times; going cue 1 → cue 2 visibly split
       intensity (~2 s) vs the blue→amber color shift (~8 s).
3. [ ] Steps 1–6: no jargon required from you ("category", "discrete",
       "hang" never demanded); the skill offered verification by firing.
4. [ ] Step 3: hang auto-advanced ~2 s after completion.
5. [ ] Step 4: scene + notes stored and shown back.
6. [ ] Step 5: reset used the None/reset form (not a guessed number).
7. [ ] Step 6: the discrete delay was OBSERVABLE on playback (blue holds,
       then eases to red).

## Notes / feedback

- Arg map + keyword verification: `docs/eos-osc-findings.md` "Per-category
  cue timing + cue attributes"; probes `scripts/probe_phase18{,b,c}`.
- Per-channel discrete timing is not readable over OSC — playback observation
  (or the ASCII export) is the verification path; the tools say so.
- 2026-07-11 sign-off run: PASSED. One instruction defect found (not a code
  defect): the setup description read as if the rig should be LIT after
  setup — the tester saw a dark stage and reported the setup broken. Live
  scan confirmed the setup was correct (cues stored, stage dark by design);
  the "Build the scene" section now states the expected post-setup state
  explicitly.
