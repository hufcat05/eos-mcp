# Manual test — magic sheet geometry import (backlog task #3)

Covers BOTH the one-time fixture capture (steps 1–2, done once by a
developer) and the conversational verification (step 3).

**Pre-flight:** Nomad with the bundled test rig, OSC RX+TX on (TCP 9000,
1.0 framing). Restart the eos-mcp stdio server if it predates this change.

## 1. Automated setup

```
.venv\Scripts\python.exe scripts\setup_magic_sheet_fixture.py
```

Creates scratch groups 95 (Fixture_Front, chans 1-2), 96 (Fixture_Back,
3-4), 98 (Fixture_Ring, 21-23), 98.1 (Fixture_Ring_A, 21) and an **empty
magic sheet 95** — sheet creation works over OSC (probed); only drawing
and exporting don't (no OSC form found — the two genuinely manual steps).

## 2. Draw + export (manual — the only hands-on part)

Open the **Magic Sheet display** (Tab 3), select **sheet 95**, and enter
the editor (the arrow tab on the display's right edge opens the object
panel). Draw five items — placement can be rough; the tests assert
relative positions, not exact coordinates:

1. **Rectangle across the top third** of the sheet → set its Target to
   **Group 96** (the "back" band).
2. **Wide rectangle across the middle third** → Target **Group 98**
   (the "ring").
3. **Rectangle across the bottom third** → Target **Group 95**
   (the "front" band).
4. **Small square inside the left end of the middle rectangle** →
   Target **Group 98.1** (a sub-segment of the ring).
5. **A tiny rectangle in the bottom-right corner**, well away from the
   others, → Target **Group 95** again (this is the deliberate
   "legend chip" — the importer must pick the big group-95 rectangle and
   ignore this one).

Then export: **Browser → File → Export → Magic Sheet** → XML, and save
the file as **`tests/fixtures/magic_sheet_nomad_capture.xml`** in the
repo (or anywhere, and tell the developer the path).

## 3. Conversational check (utterance-first)

Uses the round test map (`scripts/setup_venue_config.py` writes it) with
its areas pointed at the scratch groups — the manual-test map
`scripts/setup_magic_sheet_fixture.py` documents. Restart/reconnect the
MCP first.

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 3.1 | "Here's my magic sheet export at <path> — use it to learn my stage layout." | load_area_map (if needed) → import_magic_sheet(xml_path) | It reports which areas got geometry (front/back/ring), that the ring gained a sub-segment, and relays any warnings (e.g. an area with no shape) — in plain words, no XML shown. |
| 3.2 | "Which area is drawn closest to the top of the plan?" | reads the imported bbox/centers | The "back" area (group 96's rectangle) — matching what you drew. |
| 3.3 | "Sweep the light from the back of the plan to the front." | orders areas by imported centers along the plan axis (venue_config frame) | Proposed order: back → ring → front. The tiny corner chip changed nothing (largest-shape heuristic). |

## 4. Cleanup

```
.venv\Scripts\python.exe scripts\setup_magic_sheet_fixture.py --cleanup
```

Removes the sheet and the scratch groups. (The captured XML fixture stays
in the repo — it contains only the fictional test rig.)

## Notes / feedback

- (space for the tester)
