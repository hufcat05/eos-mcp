# Phase 4 — Manual test: YAML area-map schema + loader

Verifies that the MCP can load a user-authored area map (named stage
regions → channels/groups) and resolve spatial language like "USR" or
"E3" to channel lists.

**Time required:** ~5 minutes.
**This is a pure-software phase — no Nomad / console required.** The
area map is designer-authored data; verification is all file I/O and
tool calls. (You can optionally also do a live cross-check with the
console connected, but it isn't needed.)

**Prerequisites:**
- Phase 3 signed off.
- Python venv set up and project installed editable.

---

## 1. Review the example area map

- [ ] **1.1** Open `config/area_map.example.yaml`. It defines six areas
       (DSL, DSC, DSR, USR, E3, Cyc) keyed to the Phase 2 test rig,
       mixing explicit `channels` and group references (`groups: [5]`).
- [ ] **1.2** Note the schema at `config/area_map.schema.json` — your
       editor can validate your own maps against it. Areas need a
       `name`; everything else (description, aliases, channels, groups,
       bbox, polygon) is optional.

## 2. Smoke-test the resolver (no console)

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase4
```

- [ ] **2.1** Prints a table of the six areas with their aliases and
       resolved channel lists.
- [ ] **2.2** `USR` resolves to `[10, 11, 12]` (it references group 5,
       the movers — group expansion works).
- [ ] **2.3** `E3` resolves to `[1, 5, 10, 20]` (explicit channel 1
       unioned with group 9's members).
- [ ] **2.4** The reverse lookup shows channel 1 belongs to `['DSL',
       'E3']`, channel 20 to `['E3', 'Cyc']`, etc.

## 3. Drive it from Claude Code

Start a Claude Code session and ask:

> Load the show from
> `C:\path\to\eos-mcp\tests\fixtures\nomad_export.asc`,
> then load the area map from
> `C:\path\to\eos-mcp\config\area_map.example.yaml`.
> Then call `list_areas`, `resolve_area` for "USR" and for the alias
> "up right", and `list_channels` with area "E3".

- [ ] **3.1** `load_area_map` returns the six area names.
- [ ] **3.2** `list_areas` lists each area with its description and
       aliases.
- [ ] **3.3** `resolve_area("USR")` returns channels `[10, 11, 12]`.
- [ ] **3.4** `resolve_area("up right")` resolves the **alias** to the
       USR area and the same channels (case-insensitive alias match).
- [ ] **3.5** `list_channels(area="E3")` returns channels 1, 5, 10, 20
       with their patch details.
- [ ] **3.6** Ask Claude to read the `show://areas` resource — it
       returns each area with a `resolved_channels` list.

## 4. Author your own area (optional but recommended)

- [ ] **4.1** Copy `config/area_map.example.yaml` to
       `config/area_map.local.yaml` (the `.local.` infix is gitignored).
- [ ] **4.2** Add an area for a real region of your stage, referencing
       channels or groups that exist in your show.
- [ ] **4.3** `load_area_map` with your file and `resolve_area` your new
       area — confirm it returns the channels you expect.

## 5. Error handling

Ask Claude:

> Call `resolve_area` for an area called "ZZZ".

- [ ] **5.1** Returns an error naming the unknown area and listing the
       known area names (no crash).

---

## Notes / feedback

<!-- Does the area-map shape fit how you think about your stage? Missing
fields? Want polygon/coordinate support sooner (it's stubbed for the
Augment3D stretch goal)? -->

-

## Sign-off

When all boxes are checked, append to `PROGRESS.md` under "Manual test
sign-off":

```
- Phase 4 manual test: signed off YYYY-MM-DD
```
