# Per-venue setup — the files your theater owns

The repo stays **venue-agnostic**: nothing in it describes a specific
theater. Everything particular to YOUR venue — its area names, stage
geometry, orientation, console address — lives in per-venue files **outside
the repo**, under `~/.eos-mcp/`. Never commit a real venue's map or console
exports; this guide is how each theater builds its own.

(For the full fresh-machine install — clone, venv, MCP registration,
skills — see `docs/install.md`. This doc covers the ONE-TIME per-theater
setup that follows.)

> **The guided path:** you don't have to follow this document by hand.
> The **eos-onboard** skill runs this whole setup as a conversation —
> say **"help me set up my theater"** and answer its questions; it
> builds these files for you and verifies the map by lighting each area
> while you watch. This document remains the reference for what gets
> created and for doing any step manually.

## What you end up with

```
~/.eos-mcp/
  area_map_<venue>.yaml     # your venue's area map (the one file that matters)
  magic_sheet_<...>.xml     # optional: the console's magic-sheet export you
                            # generated geometry from (keep it for re-imports)
```

Every machine that programs at that venue just sets
`EOS_MCP_AREA_MAP_PATH=~/.eos-mcp/area_map_<venue>.yaml` (or calls
`load_area_map` with the path). The map is the single source of truth for
spatial language — "the wash in Area 5", "sweep from the C wall to A".

## Step 1 — connect and load the show

- `connect_console(host)` — the console's IP. If the configured OSC port
  doesn't answer, try **TCP 3032** (a real console answered there; a desk
  quoting "port 8000" means the UDP RX port, which is not our link). If TCP
  connects but nothing replies, OSC TX is probably off — Setup > System >
  Show Control > OSC (show-file loads can silently disable it).
- `load_show` — pulls the patch and the console's groups.

## Step 2 — build areas from the console's OWN groups

Start from `config/area_map.example.yaml` (the schema and a generic worked
layout). The one structural rule:

> **Reference groups, not channel lists.** The console's groups already
> encode the rig's organization, and they survive repatching. Map areas by
> **group NUMBER** — labels get renamed and renumbered; numbers and UIDs
> persist.

Name areas in the venue's own vocabulary (its section names, entrances,
house banks) — that's what operators will say out loud. Add `aliases` for
the alternates people actually use.

## Step 3 (optional) — import geometry from a magic sheet

If the venue has a magic sheet that draws the areas to scale, its XML
export carries real geometry the map can inherit (the OSC interface serves
only sheet count/uid/label — the export is the only geometry source):

1. On the console: Browser > File > Export > Magic Sheet → XML. The file
   is UTF-16 ETC XML.
2. Tell the assistant: *"here's my magic sheet export at `<path>` — use it
   to learn my stage layout"* (the `import_magic_sheet` tool; or run
   `scripts/parse_magic_sheet.py` offline). What it does, so you can
   sanity-check the result:
   - items with `TARGETTYPE=3` are **group targets** (including decimal
     sub-groups like 93.31) — matched to your areas by group number;
   - when several shapes target one group, the **largest** is taken as the
     stage zone (tiny sidebar/legend chips are noise);
   - shapes are normalized to [0,1] sheet coordinates and written into
     each area as `polygon` + `bbox`.
3. Keep the XML under `~/.eos-mcp/` so you can re-import after the sheet
   changes.

Prefer `polygon` over `bbox` for wedge/angled areas — axis-aligned boxes
misrepresent them (it matters in the round).

## Step 4 — declare the venue's frame

Directional language ("left to right", "downstage") presumes a single
audience axis that **only a proscenium has**. In the round or thrust it is
undefined until the map says what the frame is. Declare it in the map's
**`venue_config`** block (first-class fields — `update_area_map` preserves
them across rewrites; comments do NOT survive, so durable venue facts
belong here, never in comments):

```yaml
venue_config:
  form: round            # proscenium | thrust | round
  orientation: "top of plan = the north wall, as drawn on the magic sheet"
  plan_edges:            # what lies beyond each edge of the geometry frame
    top: north wall
    bottom: south wall
    left: west entrance
    right: east entrance
  vantages:              # optional: who "left"/"right" is spoken by
    - name: booth
      looks_toward: bottom
```

`list_areas` reports this frame to the assistant, which is what turns
"sweep it from the north wall to the south" into a correct band ordering —
and what makes it *ask* instead of guessing when someone says "left" in a
room with no single left. See `config/area_map.example.yaml` for a
proscenium-shaped example and `config/area_map.schema.json` for the full
field reference.

Two more layers the frame unlocks — both conversational (the assistant
persists them via `update_venue_config` / `update_area_map`; you never
edit YAML):

- **Tags + contexts** — tag areas in your own words (`house`,
  `performance`, `architectural`) and declare programming contexts, so
  "lights up everywhere" during show programming leaves the house lights
  alone, while an intermission look may touch everything. Naming an area
  explicitly always works regardless.
- **Described placement** — no magic sheet? Describing where each area
  lives ("the bar on the wall behind the booth") gives the assistant
  coarse geometry (`geometry_source: described`), enough for approximate
  directional ordering. **A magic sheet drawn to scale remains the best
  spatial source** — and you can import one at ANY later date: it
  upgrades geometry without touching your tags, aliases, or context
  answers. Spatial reasoning is always improvable after the fact.

## Step 5 — save per-theater and point at it

Save as `~/.eos-mcp/area_map_<venue>.yaml`, set `EOS_MCP_AREA_MAP_PATH`,
reconnect, and verify: `list_areas` shows your areas; `resolve_area` on a
couple of them returns the right channels; a targeted `set_channels` on one
area lights the right part of the room.

## Step 6 — capture your house rules (venue guidance)

Your theater has standing facts no generic skill can know: which
submasters are the house-light presets, what must never be overwritten,
hardware quirks ("the rack needs 30 seconds after power-on"), who else
uses the console. These are **venue guidance**, and the skills
**prioritize your rules over their own built-in guidance** whenever the
two conflict.

You don't write the file by hand — tell the assistant, in your own words:

> "Remember for this theater: subs 1 through 3 are our house-light
> presets — never overwrite them."

It saves each rule (`update_venue_guidance`) into
`~/.eos-mcp/venue-guidance.md` (or `EOS_MCP_GUIDANCE_PATH`), one dated
line per rule, and **every future session sees them automatically at
connect**. "Forget the rule about the subs" removes one. On a fresh
setup the assistant notices no guidance exists and offers this step
itself.

Scope note: guidance is for **operational facts and constraints** — not
standing creative choices. "Always include the LED strips in washes" is
a design decision that belongs to each look's designer; the assistant
will (politely) decline to save it as a house rule.

## A generic in-the-round sketch

Placeholder names and coordinates — the *shape* of a round-venue map, not
any real theater's data:

```yaml
version: 1
units: normalized   # geometry is in [0,1] sheet coords
# venue frame (see step 4): in the round; top of plan = north wall
areas:
  - name: Center
    description: center acting area
    groups: [10]
    polygon: [[0.4, 0.4], [0.6, 0.4], [0.6, 0.6], [0.4, 0.6]]
  - name: North Wedge
    description: acting wedge toward the north seating bank
    aliases: [upstage]          # only if the venue itself uses the word
    groups: [11]
    polygon: [[0.4, 0.2], [0.6, 0.2], [0.6, 0.4], [0.4, 0.4]]
  - name: Ring North
    description: LED strip section along the north wall
    groups: [21]                # decimal sub-groups (21.31 …) select thirds
    bbox: [0.3, 0.1, 0.7, 0.15]
```

Directional requests then resolve by sorting area centers along the asked
axis in this frame — which is what makes "sweep it from the north wall to
the south" work in a room with no proscenium.
