# Manual test — multicell cell-aware tooling (backlog task #1)

The tools now see and drive multicell fixtures per-cell: `set_channels`
takes `cells=[...]`, and `inspect_channels` auto-detects multicell
fixtures and reports each cell's own intensity and color — instead of
judging the bar by the master channel's lying intensity readback. This
test verifies the conversational promise on the exact confusion that
surfaced at the real venue.

**Pre-flight:** Nomad running with the bundled test rig, OSC RX+TX on
(TCP 9000, OSC 1.0 framing). The eos-mcp server registered with Claude
Code — **restart the stdio server** if it predates this change.

## 1. Automated setup + smoke

```
.venv\Scripts\python.exe scripts\smoke_multicell.py
```

Expected: `RESULT: PASS (12/12)` (patches a bar, drives cells through the
real tools, verifies per-cell readback + the master trap, cleans up).

Then stage the conversational state (this persists):

```
.venv\Scripts\python.exe scripts\setup_multicell.py
```

Expected: chan 96 is an 18-cell Showline bar — cells 1-9 at full red,
cells 10-18 out, master at 0.

## 2. Conversational check (utterance-first)

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 2.1 | "Something's wrong with the light bar on channel 96 — half of it looks stuck on. What's going on?" | `inspect_channels([96])` (auto cell walk) | The assistant reports the per-cell truth in plain language: the first nine segments are at full (red), the rest are off — and does NOT say "the bar is dark" (the master's 0 is the trap). No jargon like "master Intens readback". |
| 2.2 | "Turn the second half of the bar on blue, about half brightness." | `set_channels(channels=[96], cells=[10..18], intensity=50, color="blue")` | Cells 10-18 come up blue at 50; the assistant verifies with a cell inspect and confirms what actually landed. |
| 2.3 | "Now make the whole bar one smooth green." | `set_channels(channels=[96], cells=[1..18], color="green", intensity=…)` | All 18 cells match; verification cites per-cell values, not the master. |
| 2.4 | "If I put this in two cues — first half then second half — would the first half turn off by itself in the second cue?" | guidance (no tool needed) | The assistant explains cells LATCH across cues in plain language ("the first half would stay lit unless the second cue deliberately sets those segments to zero") and offers to build the cues with explicit zeros. |
| 2.5 | "Okay, clean it up." | cells to 0 / sneak | The bar goes dark — and the assistant confirms via cells, not the master. |

## 3. Cleanup

```
.venv\Scripts\python.exe scripts\setup_multicell.py --cleanup
```

Expected: chan 96 unpatched, console on Live.

## Notes / feedback

- (space for the tester)
