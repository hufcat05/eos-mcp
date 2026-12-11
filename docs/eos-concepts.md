# Eos concepts for developers

A primer on the lighting-console domain this project automates — enough to work
on the code without being a lighting designer. For *what the OSC interface can
and can't do*, see [`eos-osc-findings.md`](eos-osc-findings.md). For the system
design, see [`implementation-plan.md`](implementation-plan.md).

The console is an **ETC Eos-family** desk (Ion Xe / Gio / Element / Nomad).
**Nomad** is the same software running on a PC with no physical desk — our
disposable test console.

---

## Channels, addresses, fixtures, parameters

- **Channel** — the logical control number the designer works with ("channel
  10"). NOT the same as a DMX address. The patch maps a channel to one or more
  **DMX addresses**.
- **Fixture / personality / profile** — the *type* of light patched to a
  channel (a generic dimmer, a Martin MAC Aura, an ETC ColorSource). The
  personality defines which **parameters** the channel has. Eos ships a huge
  fixture library; we never reimplement it — we read what a channel is and let
  Eos drive it. (Assigning a personality over OSC: `Chan N Type <Manuf>
  <Model> #` *in the Patch display*, underscores for spaces — see findings.)
- **Parameter** — an attribute you can set on a channel. Grouped into
  **categories**:
  - **Intensity** — the dimmer level (0–100, "Full" = 100, "Out" = 0).
  - **Focus** — pan / tilt (where a moving light points), and XYZ position.
  - **Color** — hue/sat, RGB/RGBW/CMY, color temperature, color wheels.
  - **Beam** — zoom, edge, iris, gobo, prism, frost, strobe, etc.
  A generic dimmer has *only* intensity. A mover/LED has many. **Always check
  capabilities before assuming a fixture can do something** — that's what the
  `eos_caps` model + `fixtures_with()` exist for.
- **Part** — one channel can have multiple parts (e.g. multi-cell fixtures);
  usually part 1.

## Color models — why we drive Hue/Saturation

Different fixtures mix color differently: **RGB**, **RGBW** (adds white),
**CMY** (subtractive, common in arc movers), **HSI**, or a fixed **color
wheel**. Rather than compute per-fixture values, we set color through Eos's
native **Hue/Saturation**, and Eos maps it onto each fixture's own engine. This
is the core architecture decision: *we know the rig, Eos drives the rig.* (On
Eos 3.3.8 `/eos/colorhs` is a no-op and color must be its own command — see
findings.) Dimmers have no color; sending color to them is correctly a no-op.

## Live vs Blind

- **Live** — the editing view that reflects what's actually output to the
  stage right now. Manual changes here drive the rig.
- **Blind** — an editing view for changing recorded data (a cue, a palette)
  *without* affecting the live output. Edits in Blind don't go to stage.

This distinction has a sharp edge for us: **`Record` only captures from Live**,
and a command-line level set from Blind edits the blind target, not the rig
(see findings, "Record requires LIVE"). Our code forces Live (`EosClient.go_live()`)
before any live-control/record path. Also: reading channel values back over
OSC in Blind reflects the *stored* value only for hue/sat, pan/tilt, and xyz —
**intensity always reads the live output**, not the stored cue level.

## Cues, cue lists, and fade times

- **Cue** — a recorded snapshot of the rig (the levels/colors/positions of the
  channels in it) plus timing. Firing a cue ("Go") fades the rig to that look.
- **Cue list** — an ordered series of cues, usually run in sequence during a
  show. A show can have many lists. We reserve **list 99** as the AI
  **sandbox** and never touch the real show lists until the user promotes.
- **Fade times** — each cue has an **up** time (how long intensity fades up), a
  **down** time, optional **delays**, and an optional **follow** (auto-advance
  to the next cue after N seconds — how chases-as-cues self-run). Over OSC these
  come back in **milliseconds**; `-1` means "use default". (Follow is arg 20 of
  the cue chunk — see findings.)
- **Recording** a cue captures the current Live state: `Record Cue <list>/<n> #`.
  Label and time are set as *separate* commands afterward.

## Tracking — the concept that trips up new programmers

Eos is a **tracking console**. This is the single most important mental model.

- When you record a cue, a channel's value **tracks forward** into later cues
  until something explicitly changes it. So if channel 10 is at Full in cue 1
  and you never mention it again, it's *still at Full* in cues 2, 3, 4…  — even
  though you didn't "put it" there. The later cues store it as a **tracked**
  value, not a **move**.
- A **move** is a value a cue explicitly changes (10 goes from Full to 30 in
  cue 5 → that's a move in cue 5). Everything else in the look is tracked.
- **Why it confuses people:** "I recorded a dark cue but that light is still
  on!" — because it tracked in from an earlier cue and was never taken to zero.
  The fix is to explicitly set it Out, or use cue-only/blocking.
- **Block** — pin a cue's values so upstream changes *stop tracking through*
  it (`Cue X Block #`, verified over OSC). An **assert/unblock** is the inverse.
- **Cue Only vs Track** — when you edit a cue, "Track" lets the change ripple
  forward to following cues; "Cue Only" confines it to that one cue.
- **Update** — push a manual change back into the cue that's currently active
  (`Update Cue X #`, verified over OSC).

> **Reading what's *in* a cue (incl. tracked levels) over OSC is limited.**
> There is no OSC query that returns a cue's stored channel *levels*; the only
> non-destructive way to read stored intensities across cues is the **USITT
> ASCII export** (which our `eos_ascii` parser reads). See findings, "Reading
> cue contents & tracking over OSC."

## HTP vs LTP

When two sources (a cue and a submaster, say) both drive a channel:
- **HTP** (Highest-Takes-Precedence) — used for **intensity**; the highest of
  the contributing levels wins.
- **LTP** (Latest-Takes-Precedence) — used for **non-intensity** params
  (color, focus); the most recent instruction wins.
Mostly relevant when reasoning about why a level on stage isn't what a single
cue says.

## Palettes and presets — reusable building blocks

A **palette** stores parameter values for a category so you can reuse and
reference them by number/name instead of hard-coding:
- **Intensity / Focus / Color / Beam palettes** — one category each.
- **Preset** — a multi-category stored look.
Palettes are **referenced**, so updating a palette updates every cue that uses
it. We use focus/color **palette names** as one fallback for resolving stage
areas ("DSC", "USR") to channels. Palettes are often **by-type** (a palette
recorded on one mover applies to all movers of that type). Recording over OSC
needs the level set and committed *before* `Record` — see findings.

## Groups, submasters, macros, effects

- **Group** — a named/numbered set of channels for quick selection ("the cyc",
  "the movers").
- **Submaster (sub)** — a fader-bound look you can bump in live; show data, not
  sandboxed. (`record_sub` / `fire_sub` / `list_subs`.)
- **Macro** — a recorded sequence of keystrokes/commands the console can replay
  (`fire_macro`).
- **Effect** — a dynamic, repeating modulation (chase, rainbow, circle,
  ballyhoo, ramp). Eos ships a **built-in library, 901–918**. Effects are
  applied to a selection and can be **recorded into a cue** (the cue stores the
  effect number; firing replays it). Effect *types*: Step, Linear, Focus,
  Color, Absolute. Creating/editing effects over OSC works — see findings and
  the `eos-effects` product skill. Note built-in **Ballyhoo (909) drives pan
  only**; use Circle (901) / Figure 8 (903) for a pan+tilt "searchlight".

## Spatial layout — areas

Designers think in **stage areas** ("E3", "DSL" = down-stage-left, "USC" =
up-stage-center), not channel numbers. We resolve an area to channels in this
order: a user-authored **YAML area map** (authoritative) → **Augment3D XYZ**
positions → **focus-palette name** inference. **Augment3D** is Eos's 3D stage
model; **magic sheets** are custom graphical layouts (their geometry isn't
exposed over OSC/ASCII — out of scope).

## The sandbox model (project-specific safety)

Everything the AI builds goes into **cue list 99**. The real show lists are
never written until the user runs `promote_sandbox_cues(...)`, which copies
chosen sandbox cues into a target list/number (`Copy_To`). This is the one
gate to the show, and the Phase 13 acceptance test asserts list 1 stays
untouched until that explicit promote. **Programming-mode only — never during a
live show.**

---

### Mapping concepts to the code

| Concept | Where it lives |
|---|---|
| Channels / patch / parts | `eos_show.py`, `query_patch`, `list_channels` |
| Fixture capabilities / color model | `eos_caps.py`, `fixtures_with`, `list_capabilities` |
| Setting params / color | `eos_fixture.py`, `eos_color.py`, `set_channels` |
| Cues / record / fire / promote | `eos_cmd.py`, `eos_sandbox.py`, sandbox tools |
| Natural-language scene build | `eos_scene.py`, `create_scene_in_sandbox` |
| Effects | `eos_effect.py`, `list_effects` / `apply_effect` / `create_effect` / `edit_effect` |
| Areas / spatial | `eos_spatial.py`, area-map tools, `resolve_area` |
| Verifying results ("the eyes") | `eos_inspect.py`, `inspect_channels` |
| Reading the show from a file | `eos_ascii.py` (USITT `.asc`) |
