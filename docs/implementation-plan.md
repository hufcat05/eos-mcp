# Eos MCP + Claude Skill — Implementation Plan

## Context

The user is a lighting designer who wants to control an ETC Ion Xe console (Eos 3.2.x) using natural language from Claude — including spatial commands like "create a sunset wash in E3 that fades over 3 minutes," and full script-to-cue drafting. The system needs to:

- Run as a Python MCP server on a Mac in a theater on the local LAN.
- Be reachable from both Claude Code on the Mac (stdio) and Claude.ai mobile on iPad (Streamable HTTP via Cloudflare Tunnel).
- Speak ETC's OSC API directly (no EosSyncLib dependency — re-implement what's needed in Python).
- Understand the show: patch, channels, groups, palettes, cuelists, and **spatial layout** of instruments.
- Write all AI-generated cues into a **sandbox cue list** (default 99). The user explicitly promotes vetted cues to the main list.
- Be developed on Windows with ETC Nomad first, deployed to Mac later.

Programming-mode only — never used during a live show, but full control (including live playback) is allowed for previewing.

## Architecture decision: capability-aware MCP, Eos-native execution (2026-06-07)

**The MCP knows the rig; Eos drives the rig.** Two layers, deliberately separated:

1. **Knowledge layer (we own it):** The MCP loads each patched fixture's **capabilities** — its parameter set and color model (intensity / pan-tilt / RGB / RGBW / CMY / HSI / color-wheel / gobo / zoom / etc.) — into the show model. This is what lets the MCP *reason about the rig*: "find the color-capable LED fixtures in area E3," "which movers can do focus," etc. Without this, natural-language intents like *"make a sunset in E3"* are impossible, because the system must first **identify** the right instruments and what they can do.

2. **Execution layer (Eos owns it):** To actually change a parameter, the MCP emits **Eos's native abstractions** — command-line **`Hue <h> Saturation <s>`** for color (Eos maps it to each fixture's own RGBW/CMY/HSI engine), and parameter-name commands for the rest. We **never reimplement or modify Eos's fixture library or color math** — ETC maintains those and keeps them current. We read capabilities and call native commands; we do not compute per-instrument color ourselves. **Verified-live specifics (see `docs/eos-osc-findings.md`):** `/eos/colorhs` is a no-op on 3.3.8; `Hue/Saturation` works and is cross-fixture but must be sent as its OWN `/eos/newcmd` (combining it with `At` drops the color). `color_space="rgb"` is an option for RGB-only fixtures.

**The intended flow (founding goal):** Claude skill turns *"make me a sunset in E3"* into: query the MCP for the inventory of E3 → identify the LED/color fixtures there → choose sunset colors/levels → call MCP tools, which translate to concrete OSC that drives those fixtures via Eos's native color engine.

**Capability sources:** primarily the **ASCII export** (`$Personality` / `$ParamType` give the full per-fixture parameter list + categories), enriched by **live OSC discovery** where available, and the manufacturer/model string as a coarse heuristic. We do NOT maintain our own fixture-definition database — Eos's library is the source of truth.

**Consequence for code:** `set_channels` (and later scene tools) must be **capability-aware dispatch**, not a generic keyword builder. The generic builder shipped in the first Phase 6 attempt is being replaced by this. This decision must never be lost — it's the difference between "a relay" and "a system that understands the rig."

## Locked decisions

- **Language:** Python 3.12+. MCP SDK `mcp` ≥1.27 with FastMCP.
- **OSC:** TCP, OSC 1.0 packet-length-prefix framing. Development default port **9000** (on a Nomad PC install Eos's native console protocol holds 3032); a real venue console typically answers on **3032** — the port is per-venue configuration, passed to `connect_console`. `python-osc` `AsyncSimpleTCPClient(mode="1.0")`. Subscribe with `/eos/subscribe 1`. `mode="1.1"` (SLIP) on port 3037 is the alternative if Eos has "Use TCP SLIP" checked.
- **Cue mutations:** `/eos/newcmd "<command-line text> Enter"` builder, not low-level setters. Color via command-line `Hue <h> Saturation <s>` as its own command (cross-fixture; `/eos/colorhs` is a no-op on 3.3.8 — see findings). Augment3D XYZ from `/eos/get/patch/<chan>/<part>`.
- **Show data sources (all three, complementary):** Live OSC `/eos/get/*`, USITT `.asc` parser (pylux-derived; magic sheets are not present in ASCII export), and user-authored YAML area map. Resolution order for spatial: **YAML > Augment3D XYZ > focus-palette name inference**. Magic sheet shape geometry is *not* available via OSC or ASCII; it comes from the console's magic-sheet **XML export** (`import_magic_sheet`, 2026-08-01).
- **Cue strategy:** sandbox list (default 99). Explicit `promote_sandbox_cues` tool merges into main with `Copy_To`.
- **Deployment (owner decision 2026-11-04):** Claude Code + eos-mcp on one laptop on the console's network, stdio transport. The Streamable HTTP + OAuth 2.1/PKCE transport (built for Claude.ai/phone via Cloudflare Tunnel; Claude.ai's cloud makes the inbound call, so pure-LAN can't serve it) stays **parked**.
- **Skill packaging:** project-local under `skill/SKILL.md` plus install instructions for `~/.claude/skills/` and Claude.ai connector.

## Repo layout

Repo root: `eos-mcp/`

```
eos-mcp/
├── pyproject.toml                # pins mcp>=1.27, python-osc, pdfplumber, pydantic, anyio, pyyaml
├── README.md
├── .python-version               # 3.12
├── src/eos_mcp/
│   ├── eos_osc.py                # AsyncTCPClient wrapper, subscribe, request/reply matcher, reconnect
│   ├── eos_show.py               # typed pydantic show model + multi-source loader
│   ├── eos_ascii.py              # USITT .asc parser, pylux-derived (vendored)
│   ├── eos_spatial.py            # AreaMap: YAML, Augment3D XYZ fallback, palette-name inference
│   ├── eos_cmd.py                # pure command-line builder for Record/Cue/Label/Time/Follow/Copy_To
│   ├── eos_sandbox.py            # sandbox list lifecycle + promote-to-main
│   ├── eos_color.py              # HSI/RGB/CMY helpers + /eos/colorhs policy
│   ├── eos_fixture.py            # personality-aware param dispatch
│   ├── script_parse.py           # text/MD/PDF -> Scene[]
│   ├── cue_planner.py            # Scene[] + AreaMap + Show -> draft cue plan
│   ├── mcp_server.py             # FastMCP app: tools/resources/prompts
│   ├── transports/
│   │   ├── stdio_main.py         # entry: eos-mcp-stdio
│   │   └── http_main.py          # entry: eos-mcp-http (Streamable HTTP + OAuth)
│   ├── auth.py                   # OAuth 2.1 + PKCE provider for HTTP transport
│   ├── config.py                 # pydantic-settings
│   └── version_probe.py          # runtime detection of unavailable /eos/get/*
├── skill/
│   ├── SKILL.md                  # skill instructions + workflow guidance
│   └── examples/                 # sample area maps, sample scripts
├── config/
│   ├── area_map.schema.json
│   ├── area_map.example.yaml
│   └── server.example.yaml
├── docs/
│   ├── cloudflare-tunnel.md
│   ├── nomad-setup.md
│   └── eos-osc-cheatsheet.md
└── tests/
    ├── fixtures/                 # canned .asc files, OSC reply captures
    └── test_*.py
```

## Key modules

- **`eos_osc.py`** — `EosClient(host, port=9000, mode="1.0")`. Methods `connect()`, `send()`, `query(addr, *args, expect)` (Future-backed reply matcher keyed by `/eos/out/get/...` echo pattern), `subscribe()`, `on(pattern, handler)`. Background dispatcher, auto-reconnect with backoff.
- **`eos_show.py`** — pydantic models `Channel`, `Part`, `Group`, `Palette`, `CueList`, `Cue`, `Sub`, `Macro`, `Preset`. `ShowLoader.load_live(client)`, `load_ascii(path)`, `merge(area_map)`. Live loader pages `/eos/get/patch/count` → per-index `/eos/get/patch/<i>`.
- **`eos_ascii.py`** — **reimplement** a first-token-dispatch state-machine parser (do NOT vendor pylux — it's GPLv3 and our project is MIT). Use `jackdpage/pylux`'s `lib/usitt.py` as a *behavioral reference only*. Expose `parse(path) -> Show` mapping into the existing `eos_show` models. Handles both legacy USITT records (`Cue`/`Up`/`Down`/`Chan @`-pairs) and Eos `$`/`$$` extension blocks (`$Patch`, `$Group`, `$$ChanList`, `$CueList`, `$$ChanText`, palettes).
- **`eos_spatial.py`** — `AreaMap` (pydantic) with named regions (polygon or bbox in normalized stage coords) + per-area channel lists. Strict resolution order: YAML > Augment3D XYZ → polygon hit-test > focus-palette name regex.
- **`eos_cmd.py`** — pure functions returning command-line strings, always `Enter`-terminated (`#`). Trivially unit-testable.
- **`eos_sandbox.py`** — `Sandbox(client, list_num)` with `next_cue()`, `record()`, `list_cues()`, `fire()`, `clear()`, `promote(mapping, mode="copy_to")`.
- **`eos_color.py`** — chooses in order: `/eos/colorhs`, color palette (if exists by name), raw per-fixture RGB/CMY.
- **`eos_fixture.py`** — given `Channel` + desired params, emit `/eos/chan/<n>/param/<name>` or command-line fallback.
- **`script_parse.py`** — `pdfplumber` for PDF, regex for MD/text. Returns `Scene(id, label, beats=[Beat(text, time_hint, area_hints, mood)])`.
- **`cue_planner.py`** — deterministic Scene[]→CuePlan transform (no LLM in this module; LLM calls it with structured args).
- **`mcp_server.py`** — `FastMCP("eos-mcp")`. Holds `EosClient`, `ShowLoader`, `AreaMap`, `Sandbox` singletons.
- **`transports/stdio_main.py`** — `app.run(transport="stdio")`.
- **`transports/http_main.py`** — `app.run(transport="streamable-http", host, port)` with `auth=BearerAuthProvider(...)`.
- **`auth.py`** — OAuth 2.1 + PKCE provider, JWT signed with persisted RSA key in `~/.eos-mcp/keys/`.

## MCP surface

### Tools

| Tool | R/W | Purpose |
|---|---|---|
| `connect_console(host?, port?)` | R | Open OSC TCP, subscribe, return Eos version banner. |
| `load_show(ascii_path?, area_map_path?, refresh_live=true)` | R | Build merged show model. |
| `list_channels(filter?, area?)` | R | Channel summaries (num, name, personality, area). |
| `list_groups()` | R | Groups + members. |
| `query_patch(channel, part=1)` | R | Live patch incl. Augment3D XYZ. |
| `list_palettes(kind)` | R | Intensity/focus/color/beam palettes. |
| `list_cuelists()` | R | All cue lists. |
| `read_cuelist(list_num)` | R | Full cue list rows. |
| `build_area_map_interactive(mode, payload?)` | R + write-file | Stateful walkthrough → YAML area map (writes only on `finalize`). |
| `set_channels(channels, intensity?, color?, pan?, tilt?, gobo?, zoom?, frost?, time?)` | W live | Live param set. |
| `apply_palette(channels, kind, num)` | W live | Recall a palette. |
| `create_scene_in_sandbox(scene, time_up, time_down, label, cue_num?)` | W sandbox | Build + record one cue. |
| `update_sandbox_cue(cue_num, patch)` | W sandbox | Re-record after edits. |
| `list_sandbox_cues()` | R | Current sandbox. |
| `fire_sandbox_cue(cue_num)` | W live | `Cue 99/<n> Go#` for preview. |
| `clear_sandbox(confirm=true)` | W sandbox | Wipe sandbox. |
| `promote_sandbox_cues(mapping, strategy="copy_to", clear_after=false)` | W main | Copy_To into main list. |
| `parse_script_to_cues(path_or_text, defaults?)` | R + W sandbox | Script → draft sandbox cues. |
| `raw_command(text)` | W live | Escape hatch via `/eos/newcmd`. |
| `probe_capabilities()` | R | Capability flags. |

### Resources

- `show://patch`, `show://groups`, `show://palettes/{kind}`, `show://areas`, `show://cuelist/{n}`
- `sandbox://current` — cue plan as text + JSON
- `script://parsed/{token}` — last parsed Scene[]
- `eos://capabilities` — version probe results

### Prompts

- `area_map_walkthrough` — drives `build_area_map_interactive` turn by turn.
- `script_to_lightplot` — frames script ingest.
- `cue_review` — formats sandbox diffs before promote.
- `safety_preamble` — injected each session: programming mode only.

## Quality gate: per-phase test requirements

**No phase ships until all of the following exist and pass:**

1. **Unit tests** (pytest) for every public function in modules touched. Mocked OSC where appropriate; pure-function modules (`eos_cmd`, `eos_color`, `eos_spatial` resolver) tested exhaustively.
2. **Functional tests** that exercise the phase's MCP tool surface end-to-end against either canned OSC replay fixtures (`tests/fixtures/`) or live Nomad on loopback.
3. **Test-environment automation** — see next section. Every Nomad-side setup step that can be driven over OSC (or via files Claude can write) MUST be automated as a `scripts/setup_phase{NN}_*.py` (or .ps1) helper. Manual steps are reserved for things that genuinely have no programmatic equivalent.
4. **Manual test document** at `docs/manual-tests/phase-NN.md` — numbered, checkbox-style verification steps the user runs after the setup script, with expected observable result for each step and a "Notes / feedback" section.
5. **PROGRESS.md updated** in the repo root, marking the phase complete with date and commit hash.
6. **Commit + push** to GitHub.

Each phase ends with a hand-off block: "All unit tests pass (N tests, M assertions). All functional tests pass. Setup script ready at `scripts/setup_phase{NN}_*.py`. Manual verification doc ready at `docs/manual-tests/phase-NN.md` — please run and confirm before Phase NN+1." We do not start the next phase until the user confirms.

## The Nomad is a disposable virtual test theater

**The local ETC Nomad is a virtual theater I can reshape at will.** It is NOT a fixed rig to work around — if a feature needs specific instruments (moving lights for focus/color palettes, LED fixtures for color mixing, multi-cell fixtures, etc.), I **add those instruments** to the test show rather than limiting the test to whatever is currently patched. I can add, remove, repatch, relabel, and delete freely. A dimmer-only show is not a constraint; it's just the current state, and I can change it.

Implications:
- When a feature can't be exercised by the current patch, the right move is to **build the rig the feature needs** (patch movers, LEDs, etc.), not to defer the feature or fall back to unit-tests-only.
- The user's real venue rig **has moving lights and LED fixtures**, and this project is intended to be **shared with other theaters**, so every feature must work for the full range of fixture types — not just conventionals. Test accordingly.
- Fixture-type assignment was previously found to be UI-only (`{Type}` softkey, no plain command-line keyword). Before accepting that as a hard limit again, **re-investigate** driving the picker over OSC (softkey presses `/eos/softkey/*`, search field input, `/eos/key/*` navigation) or seeding the rig from an importable show file. Don't re-conclude "impossible" without re-testing.

## Constantly second-guess the live ETC app

**Never trust an assumption about Eos/Nomad behavior — verify it live.** ETC's behavior varies by version (the user is on 3.3.8, not 3.2.x), by setup settings, by fixture type, and by display state. Standing directive for all Eos work:

- After any change that touches the console, **re-query the live state over OSC to confirm it actually took** (e.g. after recording a palette, query its count and channels; after patching, query the patch). Don't assume a sent command worked.
- When something doesn't behave as the docs/workbook say, **argdump the raw OSC** (`scripts/argdump_*.py`) rather than guessing the format. Field offsets and command syntax must be confirmed against the real console, not inferred.
- Re-examine prior "this can't be done" conclusions periodically — they may have been wrong, version-specific, or setup-specific.
- Treat the workbook/online-help as a starting hypothesis, then confirm on the live app.

## Test-environment automation principle

For every phase, I (Claude) take responsibility for putting Nomad (or the real board) into the state the manual test needs, to the extent OSC allows. The pattern:

1. **Identify the required state**: what patch / groups / palettes / cues / show data does the manual test need to start from?
2. **Write a `scripts/setup_phase{NN}_*.py`** that connects via the existing `EosClient`, navigates to the right display (via `/eos/key/*` emulation), and sends `/eos/newcmd` strings to build the required state.
3. **Run the script myself** against the user's Nomad before handing off the phase, so I know it works.
4. **Cite which steps remain manual** in the phase doc and why (e.g. Augment3D drag-and-drop has no OSC equivalent; ASCII export requires a Browser click; the user must place fixtures in a magic sheet).
5. **The manual test doc starts with "Run this script, then verify"** — no command-line typing on the console for setup. Only verification steps remain manual.

Phases that need OSC-driven Nomad setup (flagged below): 2, 3 (canned `.asc` fixture also vendored), 5, 6, 7, 8, 9, 12. Phases that don't: 0, 1, 4, 10, 11.

When OSC cannot do something the test needs (UI-only operations: Augment3D placement, fixture-profile picking via softkeys, magic-sheet drawing), the setup script does as much as possible and the manual doc surfaces the remaining drag-and-drop steps with clear "what to drag where" instructions. Never ask the user to type Eos command-line syntax in a manual test — that's what the script is for.

## GitHub & status tracking

- **Repo:** private, name `eos-mcp`, under the user's default GitHub account.
- **Created at start of Phase 1** via `gh repo create <user>/eos-mcp --private --source . --remote origin --push` after the initial scaffolding commit.
- **Commit cadence:** after every meaningful sub-task — new module, passing test suite, doc added, etc. Conventional-style messages (`feat:`, `test:`, `docs:`, `fix:`, `chore:`). Push to `origin/main` at each commit during dev, or batch within a sub-task.
- **PROGRESS.md** lives at repo root. Format:

```markdown
# Eos MCP — Progress

Last updated: YYYY-MM-DD

## Phase status
- [x] Phase 1: Skeleton + OSC connect — completed 2026-06-XX (commit abc1234)
- [ ] Phase 2: Patch + groups read — IN PROGRESS
- [ ] Phase 3: ASCII parser
...

## Sub-task log
- 2026-06-XX abc1234 feat(osc): EosClient connect + ping
- 2026-06-XX def5678 test(osc): unit tests for reply matcher
...

## Outstanding issues / TODOs
- ...

## Manual test sign-off
- Phase 1 manual test: signed off 2026-06-XX
- Phase 2 manual test: pending
```

This file is the single source of truth for "where are we" across sessions.

## Phased build plan

Each phase is independently testable on Windows + Nomad. Stop after any phase with a usable product. **Every phase must pass the quality gate above before the next begins.**

**Phase 0 — Bootstrap.** Create `eos-mcp/`, `pyproject.toml`, `.gitignore`, `README.md`, initial `PROGRESS.md`, `git init`, initial commit, then `gh repo create <user>/eos-mcp --private --source . --remote origin --push`. **Verify:** repo visible on GitHub, `git remote -v` shows `origin`, `gh repo view` works.

1. **Skeleton + OSC connect.** ✅ **Signed off 2026-06-05.** `EosClient`, `connect_console`, `probe_capabilities`, stdio entry. Unit tests for `EosClient` reply matcher with mocked TCP. Functional test against Nomad loopback. Manual doc: walk through Nomad OSC enablement + Claude Code stdio connect. **Verify:** Nomad on `127.0.0.1:9000`, OSC 1.0 framing (NOT 3032, which Eos's native protocol holds); `connect_console` returns version banner. *Setup automation:* N/A (one-time Nomad OSC configuration; user does it once and keeps it).
2. **Patch + groups read.** ✅ **Signed off 2026-06-05.** `eos_show.load_live`, `show://patch`, `show://groups`, `list_channels`, `list_groups`, `query_patch`. **Verify:** Nomad patch + groups round-trip (9 channels, 3 groups, labels and channel-lists correct). *Setup automation:* `scripts/setup_phase2_patch.py` issues `/eos/newcmd` patch commands for chans 1–4, 5, 10–12, 20 + records groups 1/5/9. **Augment3D XYZ moved to stretch goal** (see below) — its profile-assignment + 3D-placement UX is too painful to gate a phase on; the XYZ *parser* is covered by unit tests so the code path is verified.
3. **ASCII parser.** ✅ **Signed off 2026-06-06.** Reimplemented (NOT vendored — pylux is GPLv3) a first-token state-machine parser; `load_show(ascii_path=...)` + `diff_ascii` tool + `show://cues`. **Verified:** parser output matches both the user's real Eos 3.3.8 export AND the live OSC load exactly (`diff_ascii` → match:true). Parser correctly reads real fixture personalities when present; the user's current show is all generic-dimmer profiles (labels only), which the parser faithfully reports. Fixtures: `tests/fixtures/nomad_export.asc` (real), `sample_with_cues.asc` (hand-built, exercises cues/ranges/LED personality).
4. **YAML area-map.** Schema, loader, `show://areas`. **Verify:** hand-written `area_map.example.yaml`; `list_channels area="DSL"` works. *Setup automation:* none needed — YAML files are authored in-repo; the verification is pure I/O.
5. **Spatial resolver (YAML + palette inference).** ✅ **Code complete + live-verified 2026-06-06.** Palette-name inference + YAML area lookup; **Augment3D XYZ hit-test deferred to the stretch goal** (the resolver keeps a clean seam for it). **Verified live:** focus/color palettes "DSC"/"USR"/"E3" recorded over OSC on real movers are read back with their channels, and `resolve_area` returns them by name (YAML wins when both match). *Setup automation:* `scripts/setup_phase5_palettes.py` records named focus+color palettes on the movers via `/eos/newcmd`. **Key learning (see `docs/eos-osc-findings.md`):** the dimmer-only test rig couldn't exercise focus palettes (no pan/tilt), so a reusable mixed rig `config/test_theater.asc` (dimmers + RGB LED + movers) is imported once as CUSTOM fixtures. Fixture-type assignment is impossible over OSC; custom-fixture ASCII import is the only programmatic way to seed non-dimmer fixtures, and importing resets OSC settings (re-enable RX 9000/TX after).
6. **Fixture capability model (NEW — added 2026-06-07, see Architecture decision above).** Load each patched fixture's **parameter set + color model** so the MCP can reason about the rig ("which fixtures in E3 have color?"). `eos_caps` module: a `FixtureCapabilities` model (params by category: intensity/focus/color/beam, color-space type, has-pan/tilt, gobo/zoom, etc.). Source primarily from the **ASCII export** (`$Personality $$PersChan` + `$ParamType` — extend the existing `eos_ascii` parser to capture these), enriched by live OSC discovery where feasible, plus a manufacturer/model heuristic. New MCP surface: `list_capabilities`, `fixtures_with(capability)` (e.g. color-capable), `show://capabilities`. **Verify:** load the real mixed rig (MAC Auras, ColorSource Linear, S4 LED Lustr, dimmers) and confirm the MCP reports the correct params/color model per fixture, and can list "color-capable fixtures in E3". *Setup automation:* uses the imported `test_theater.asc` real rig + a fresh ASCII export for capability data.
7. **Direct channel commands (capability-aware).** Revised from the paused first attempt. `eos_color`, `eos_fixture` (now **capability-aware dispatch**, not a generic keyword builder), `set_channels`, `apply_palette`, `raw_command`. Color is driven through **Eos's native color engine** (Color category / `colorhs`) so Eos maps to each fixture's RGBW/CMY/HSI — we never compute per-fixture color. `set_channels` consults the capability model to skip params a fixture lacks and to choose the right color path. **Verify:** on the real rig, one color request lands correctly on a MAC Aura (RGBW), a ColorSource Linear, and an LED profile — confirmed visually + by readback. **Note:** the paused attempt verified intensity, pan/tilt, and RGB-direct live; the open problem to solve here is making Eos's native color command actually drive the fixture (the command-line `Hue/Saturation` keywords are a no-op; the dedicated color command needs the selection retained — resolve this with the capability-aware path). *Setup automation:* `scripts/setup_phase7_*` on the imported real rig.
8. **Sandbox lifecycle.** `eos_cmd`, `eos_sandbox`, all sandbox tools, `sandbox://current`. **Verify:** record→fire→promote round-trip; nothing touches main list 1–79 until promote is called. *Setup automation:* `scripts/setup_phase8_sandbox.py` clears sandbox list 99 via OSC before each test run.
9. **Natural-language scene tool.** `create_scene_in_sandbox`, prompts, `cue_review`. This is where "make a sunset in E3" comes together: resolve area → capability-filter to color fixtures → choose colors/levels → record sandbox cue. **Verify:** "warm sunset DSC, cool fill USR, 5s fade" produces a correct sandbox cue. *Setup automation:* reuses sandbox-clear + palettes scripts.
10. **Script-to-cues. → MOVED TO STRETCH GOAL (deferred indefinitely, 2026-06-08).** See stretch goals below. The user's call: script→cue planning is inherently theater- and director-dependent (the system can't know a director's intended locations/colors), and baking it into the core would muddy a product that must stay **generic enough for any theater**. The Phase 9 scene engine already lets a human-in-the-loop drive cue creation generically; automated script ingestion is a future, optional add-on.
11. **Streamable HTTP + OAuth + Cloudflare Tunnel.** `http_main.py`, `auth.py`, `docs/cloudflare-tunnel.md`. **Verify:** local PKCE dance with `curl`, then `cloudflared`, then Claude.ai mobile custom connector lists tools.
12. **Skill polish + install docs.** `skill/SKILL.md` with workflow (load → capabilities → areas → sandbox → review → promote) and install steps for Mac + connector. **Verify:** fresh install, skill auto-loads, end-to-end conversation.
13. **Real-board acceptance test.** Patch read, area map round-trip, 10-cue program, promote into a dark list. **Verify:** zero unintended writes outside sandbox until `promote_sandbox_cues`. *Setup automation:* acceptance script exercises every phase's tool surface with safety assertions.

## Stretch goals (deferred, not gating any phase)

- **Script-to-cues (was Phase 10, deferred indefinitely 2026-06-08).** Scan a script (text/MD/PDF) → draft sandbox cues (`script_parse` via pdfplumber, `cue_planner`, `parse_script_to_cues`, `script://parsed/{token}`). Deferred by the user because it's inherently theater/director-specific — the MCP/skill can't plan a director's intended locations or colors — and the core product must stay generic for any theater. Revisit only when the user wants to explore it; build it as an optional layer on top of the generic Phase 9 scene engine, never as a core dependency.
- **Augment3D XYZ spatial reasoning.** Read per-fixture XYZ via `/eos/get/patch/<chan>/<part>` (`augment3d/position` chunk) and use it for geometric area resolution (e.g. "what's near E3"). Deferred because: (a) assigning a `+3D` fixture profile is a CIA-only UI operation with no OSC path, (b) placement in the Augment3D editor is slow/fiddly, and (c) the user finds the Augment3D UX not worth the payoff right now. The `Augment3DPosition` model and the `augment3d/position` parser already exist and are unit-tested, so re-enabling this is mostly wiring the resolver's hit-test branch + a manual-setup doc. Revisit after Phase 12, or whenever the user has a show patched with real `+3D` fixtures and positions.
- **Magic sheet shape geometry.** Still unavailable via OSC or ASCII as of Eos 3.2 (see research). Would require parsing the proprietary `.esf`/magic-sheet XML. Only if a strong need emerges.

## Risks & open questions

- `/eos/get/patch` paging on large rigs may be slow over TCP — prefetch + cache with `/eos/out/notify/patch` invalidation.
- OSC reply correlation has no request ID; matcher uses `(address, index)` tuples + timeout + retry. Edge cases for parts > 1.
- pylux's ASCII dialect targets older shows; need an Eos 3.2 fixture to validate.
- Cloudflare Tunnel + Claude.ai dynamic client registration: confirm connector's `/.well-known/oauth-authorization-server` expectations during Phase 10.
- "Programming only" is a policy in the safety prompt, not a hardware lock — acceptable per user, documented in SKILL.md.
- Spatial reasoning in v1 relies on **YAML area maps + focus-palette name inference only**. Augment3D XYZ and magic-sheet geometry are both stretch goals (see above).

## Verification strategy (Nomad on Windows)

1. Install ETC Nomad on Windows; open a blank show.
2. Settings → System Settings → Show Control → OSC: enable **OSC RX** on **TCP port 9000** with **OSC 1.0 framing** (leave "Use TCP SLIP" unchecked). Port 3032 is unusable because Eos's native console protocol already binds it on most installs.
3. Bind MCP to `127.0.0.1`. Confirm with `Test-NetConnection 127.0.0.1 -Port 9000`.
4. Build a fake patch: channels 1–10 ETC Lustr (RGB), 11–20 generic CMY mover, 21–30 conventional dimmer. Add Augment3D positions for half the rig only to exercise fallback.
5. Create groups (`Cast`, `DSL`, `DSR`, `USC`), focus palettes named to match YAML, color palettes "Warm", "Cool".
6. Reserve cue lists: main = list 1, sandbox = list 99, promotion target = list 1 cue 80+.
7. Capture OSC traffic with a python-osc echo client to build `tests/fixtures/` replay data; unit tests run against replay, integration tests against live Nomad.

Acceptance gate: in Phase 12, run the full acceptance script and assert no writes land in list 1 cues 1–79 unless `promote_sandbox_cues` was explicitly called.

## Critical files

- `PROGRESS.md` — status tracking, updated every commit
- `src\eos_mcp\eos_osc.py`
- `src\eos_mcp\eos_show.py`
- `src\eos_mcp\eos_sandbox.py`
- `src\eos_mcp\eos_spatial.py`
- `src\eos_mcp\mcp_server.py`
- `src\eos_mcp\transports\http_main.py`
- `skill\SKILL.md`
- `docs\cloudflare-tunnel.md`
- `docs\manual-tests\phase-*.md` — per-phase manual test scripts
