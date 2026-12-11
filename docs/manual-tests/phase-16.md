# Phase 16a manual test — presets

Presets are all-parameter recorded looks (intensity+color+focus+beam) — the
reusable building block real cue lists are built from (a palette stores one
category; a preset stores the whole look). This phase adds list / record /
apply over OSC, all verified live.

## Setup

Nomad with the test rig, OSC RX/TX on. No setup script needed — the smoke
creates and deletes preset 90 itself.

Automated pre-flight (must PASS):

```pwsh
.\.venv\Scripts\python.exe -m scripts.smoke_phase16a
```

Expected: `RESULT: PASS (5/5 checks passed)` — record, list, blackout +
recall (level returns to 66), and overwrite re-record (the `# #` confirm).

## Manual steps (skill-driven, in a user Claude session)

1. [ ] *"Connect, load the show, and list the presets."* → `list_presets`
   shows whatever's on the console (may be empty).
2. [ ] *"Set channels 10-12 to a warm 60% and save it as preset 10 called
   Base Wash."* → `set_channels` then `record_preset(10, "Base Wash")`
   (Record_Only by default — captures just what you set).
3. [ ] *"Black everything out, then recall preset 10 on 10-12."* →
   `apply_preset(10, channels=[10,11,12])` brings the look back.
4. [ ] *"Build a cue on top of preset 10 — recall it, bump the cyc, record
   it as cue 30."* → recall → set_channels → record_sandbox_cue. (Presets as
   building blocks: edit the preset later and every cue using it updates.)
5. [ ] *"Re-save preset 10 with the current look."* → overwrites cleanly (the
   `# #` confirm), no churn.
6. [ ] Cleanup: `raw_command "Delete Preset 10 # #"`, clear the sandbox.

## Notes / feedback

- `record_preset` defaults to Record_Only (manual data only). Pass
  `record_only=false` for a full Record (captures everything on stage).
- Presets load with a live `load_show` and surface as `show://presets`.
- ASCII cue-read fixes ($$ChanMove / block prefixes / tracking) ship as
  Phase 16b — separate PR.
