# Manual test — venue config in the area map (backlog task #2)

The map now carries the venue's spatial frame (`venue_config`: form,
plan orientation, edges, vantages), the tools serve it to the assistant,
and `update_area_map` preserves it across rewrites. This verifies all
three conversationally.

**Pre-flight:** restart the eos-mcp stdio server (long-lived processes
keep old code). Console optional — only step 2.3 needs a loaded show, and
none of this fires anything on stage.

## 1. Setup

```
.venv\Scripts\python.exe scripts\setup_venue_config.py
```

Writes a generic in-the-round test map (placeholder names) to
`~\.eos-mcp\venue_config_test_map.yaml`.

## 2. Conversational check (utterance-first)

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 2.1 | "Load the area map at ~/.eos-mcp/venue_config_test_map.yaml. What kind of stage is this?" | load_area_map → list_areas, reads venue_config | Plain-language answer: it's **in the round**, top of the plan is the **north wall** — no YAML shown, no jargon required from you. |
| 2.2 | "I want the light to travel across the room from the north wall to the south wall — how would you order that?" | sorts area centers along the top→bottom plan axis per plan_edges | The proposed order is **North Band → Center → South Band** (it explains the order comes from the map's declared frame; it does NOT ask what "north wall" means). |
| 2.3 | "Move the lights from left to right" | detects `form: round` + no matching vantage | The assistant does NOT guess — it asks, jargon-free, something like **"left as seen from where?"** (offering the venue's own words: north/south walls, east/west entrances). |
| 2.4 | "Add channel 4 to the Center area" | update_area_map(area="Center", add_channels=[4]) | The edit lands — **and** re-asking "what kind of stage is this?" still answers in-the-round: the frame survived the file rewrite. Optionally open the YAML: `venue_config` is intact (comments are not — that's expected and documented). |

## 3. Cleanup

```
.venv\Scripts\python.exe scripts\setup_venue_config.py --cleanup
```

Then reload your usual map (or restart the server; the bundled example
auto-loads — it now declares a proscenium frame, which you can sanity-check
with "what kind of stage does the example map assume?").

## Notes / feedback

- (space for the tester)
