# Phase 15 manual test — rig evolution (the patch is living data)

Phase 15 makes the system notice when the rig changes (offline model:
snapshot-and-diff, no console push), surface what that means for previous
work, and integrate new fixtures in one conversational step.

## Setup

Nomad with the test rig (`config/test_theater.asc`), OSC RX/TX on. No setup
script needed — the smoke creates and cleans up everything it uses
(scratch channel 62, focus palette 7, a temp copy of the area map).

Automated pre-flight (must PASS before the manual steps):

```pwsh
.\.venv\Scripts\python.exe -m scripts.smoke_phase15
```

Expected: `RESULT: PASS (10/10 checks passed)` — first snapshot, address-
collision warning, unmapped-channel nudge, added-channel diff, by-type
palette inheritance note, update_area_map persistence, area resolution of
the new fixture, and the staleness catch-and-reload.

## Manual steps (skill-driven, in a user Claude session)

1. [ ] *"Connect and load the show."* → note whether it reports rig changes
   since your last session (it diffs against the persisted snapshot).
2. [ ] *"I just hung a new mover — patch a Mac Aura on channel 62 at
   address 425."* → expect: patched + readback confirmed, and a warning
   that **chan 62 is in no area**, with Claude **asking which area it
   covers** (not silently moving on).
3. [ ] Answer *"it covers E3."* → expect ONE `update_area_map` call; the
   YAML is updated (warning notes comments aren't preserved).
4. [ ] *"Make a cool wash in E3."* → expect the new mover INCLUDED in the
   look (resolve E3 → 62 among the channels).
5. [ ] At the desk (or via another session), unpatch channel 62. Then ask
   the same Claude: *"make that E3 wash warmer."* → expect a warning that
   the **rig changed since load** and that it **reloaded** before acting —
   not an attempt to drive the now-missing channel.
6. [ ] Cleanup: unpatch 62 if still present; `clear_sandbox confirm=true`;
   remove channel 62 from E3 (`update_area_map(area="E3",
   remove_channels=[62])`) if you used your real map rather than a copy.

## Notes / feedback

- Snapshots persist per console endpoint in `~/.eos-mcp/`
  (`EOS_MCP_SNAPSHOT_DIR`); delete a snapshot file to reset the diff
  baseline.
- The staleness probe runs before set_channels / create_scene_in_sandbox /
  create_effect_cue; an ASCII-sourced cache warns instead of auto-reloading
  (a reload would discard the export's richer capabilities).
