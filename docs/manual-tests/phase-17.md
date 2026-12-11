# Phase 17 manual test — update_cue (in-place update with scope)

Phase 17 adds `update_cue(num, scope, list_num=<sandbox>)` — the fire → tweak →
update polish loop that preserves tracking. `scope` is REQUIRED:

- **track** — the change flows FORWARD into cues that track this value.
- **cue_only** — the change stays in THIS cue; downstream cues keep their
  tracked value. (This is the `cueonly` KEY, not a typed keyword — the tool
  presses it and confirms it registered, aborting before Enter if it didn't.)
- **trace** — the change flows BACKWARD to where the value last moved.

## Automated pre-flight (must PASS)

Unit + functional (no board):

```pwsh
.\.venv\Scripts\python.exe -m pytest tests/test_sandbox.py tests/test_mcp_server.py -q -k "update_cue"
```

Live, through the MCP tool (Nomad on `127.0.0.1:9000`, OSC RX/TX on) — builds a
tracking sequence, calls update_cue for each scope, and confirms the downstream
cue's live level:

```pwsh
.\.venv\Scripts\python.exe -m scripts.smoke_phase17
```

Expected: three `[OK ]` rows — `cue_only` leaves the downstream cue at 100 (did
not track), `track`/`trace` carry it to 50 (tracked forward).

## Skill-driven session (the real workflow)

1. **Build the sequence:**
   ```pwsh
   .\.venv\Scripts\python.exe -m scripts.setup_phase17
   ```
   Cues `94/1..3` — chan 5 @ Full, cues 2 & 3 track.

2. In a skill session, drive each scope and watch the downstream cue:

   | Do | Then | Expect on cue 94/2 |
   | --- | --- | --- |
   | set chan 5 to 50 live; `update_cue 94/1 scope=cue_only` | fire cue 94/2 | chan 5 ≈ **100** (did NOT track) |
   | (rebuild) set chan 5 to 50; `update_cue 94/1 scope=track` | fire cue 94/2 | chan 5 ≈ **50** (tracked) |
   | (rebuild) set chan 5 to 50; `update_cue 94/1 scope=trace` | fire cue 94/2 | chan 5 ≈ **50** (forward-tracks) |

   ("Rebuild" = re-run `setup_phase17`.) Use `inspect_channels [5]` to read the
   level, or watch the rig / Live display.

## Verification checklist

1. [ ] Pre-flight pytest passes; `smoke_phase17` prints three `[OK ]`.
2. [ ] **cue_only**: after updating cue 1, cue 2 still shows chan 5 at its old
   tracked level (~100) — the change did NOT track forward.
3. [ ] **track**: after updating cue 1, cue 2 shows chan 5 at the new level
   (~50) — the change tracked forward.
4. [ ] The tool **refuses** an unknown scope and **never silently tracks** when
   asked for cue_only (it aborts before Enter if the `cueonly` key doesn't
   register — see the abort unit test).

## Notes / feedback

- `update_cue` defaults to the sandbox list; pass `list_num` to polish a
  promoted / main-show cue (a deliberate show mutation — scope still required).
- Why scope is required: the console's Track/Cue-Only **setup setting** flips
  what a bare `Update` does, so the tool always states the scope and never
  guesses. Cracked live — see `docs/eos-osc-findings.md` ("Cue Only — SOLVED").
- Cleanup: `raw_command "Delete Cue 94 / 1 Thru 94 / 9999 # #"` and
  `raw_command "Go_To_Cue Out Time 0 #"`.
