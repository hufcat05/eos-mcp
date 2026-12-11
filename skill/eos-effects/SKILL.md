---
name: eos-effects
description: Reference library of ETC Eos effects (chases, rainbows, color fades, movement like circles/ballyhoo, intensity ramps) and how to program them through eos-mcp. Use when a lighting request implies MOTION or CYCLING over time — "rainbow chase", "color cycle", "shimmer", "twinkle", "circle/ballyhoo on the movers", "pulse", "build a chase" — to choose the right effect and apply it to the right fixtures. Pairs with the eos-control skill.
---

# Eos effects: the library and how to use them

When a request implies **change over time** (a chase, cycle, shimmer, pulse,
movement), the right Eos primitive is an **Effect**, not a pile of cues. Eos
ships a built-in effect library; you apply one to the right fixtures and
record it as a cue. This skill is the knowledge for choosing well; the
eos-mcp tools do the mechanics.

## Workflow (with the eos-mcp tools)

**ALWAYS TRY A BUILT-IN EFFECT FIRST.** Building/editing a custom effect over
OSC works (see below) but is fiddly and time-consuming; the built-in library
(901–918) covers the overwhelming majority of asks — rainbow, color
fade/step, circles/ballyhoo, ramps. Only create a custom effect when nothing
in `list_effects` fits the intent, and say so.

1. `list_effects` — see what's on the console (built-ins 901–918 + any user
   effects). Each entry has a number, label, type, and `drives`
   (color / focus / intensity). **Look here first for a match.**
2. Pick the closest built-in for the intent (table below) AND the right
   fixtures for what it drives — `fixtures_with("color"|"focus"|"intensity",
   area=...)`. A color effect needs color fixtures; focus needs movers
   (pan/tilt); intensity needs dimmers. If the built-in is *close* (e.g. wrong
   speed/size), prefer tweaking it with `edit_effect` over building new.
3. Preview live with `apply_effect(effect, area|channels, intensity)`, or go
   straight to a saved cue with
   `create_effect_cue(effect, label, area|channels, intensity, up, down)` —
   which applies the effect and records ONE sandbox cue (firing it replays
   the effect). Both warn if the effect drives a parameter the fixtures lack.
4. Preview with `fire_sandbox_cue`, review, and **promote only on explicit
   approval** (same safety boundary as all sandbox work).
5. **Only if no built-in fits** — create/edit a custom effect (next section).

## The built-in library (Eos 901–918, verified live)

### Color effects — need COLOR-capable fixtures (LEDs, color movers, strips)

| # | Name | Use it for |
|---|---|---|
| 917 | **Rainbow RGB** | a rainbow chase / cycle on RGB(W) fixtures (the classic strip rainbow) |
| 918 | **Rainbow CMY** | rainbow on CMY (subtractive) movers |
| 910 | Color Smooth | gentle continuous color drift |
| 911 | Color Fade Linear | linear crossfade between colors |
| 912 | Color Step | stepped color chase (distinct color hits) |
| 913 | Bump Color | sharp color bumps/accents |
| 914 | Hue-Sat Fade | hue/sat sweep |

### Focus (movement) effects — need MOVERS (pan/tilt)

**Axes matter.** Some built-ins move BOTH pan & tilt; some move only one. For a
"searchlight / sweep / both-axis movement" use a both-axis effect — **prefer
901 Circle or 903 Figure 8** (verified to move pan AND tilt on real MAC
Auras). Do NOT use **Ballyhoo (909)** for a searchlight — despite the name, on
the Eos built-in library it drives **pan only** (verified: tilt span 0).

| # | Name | Axes (verified) | Use it for |
|---|---|---|---|
| 901 | **Circle** | pan + tilt ✅ | searchlight / continuous circular sweep |
| 903 | **Figure 8** | pan + tilt ✅ | searchlight / figure-eight sweep |
| 906 | Spiral | pan + tilt ✅ (tilt smaller) | spiral path |
| 902 | Square | path effect (test axes) | square movement path |
| 905 | Triangle | path effect | triangular path |
| 907 / 908 | Reverse Sqr / Reverse Circle | as their base, reversed | reversed paths |
| 904 | Can Can | linear kick | linear kick movement |
| 909 | Ballyhoo | **pan ONLY** ⚠️ | a pan-only sweep (NOT a pan+tilt searchlight) |

The axis results above were verified on **MAC Auras** — the same built-in can
drive different axes on a different personality, so treat ✅/⚠️ as "expected,"
not "guaranteed." **Always verify a movement effect** with
`inspect_channels(channels, settle=2.5)` — the `moving` list tells you which
axes actually move on THESE fixtures. If an axis
is missing, that effect doesn't drive it: **switch to Circle/Figure 8**
(simplest), or add axes to a copy — `create_effect(copy_from=909, target=950)`
then `edit_effect(950, parameters=["Pan","Tilt"])` (pass BOTH; one alone
replaces the set). Re-inspect to confirm both axes now move.

### Intensity effects — any dimmable fixture

| # | Name | Use it for |
|---|---|---|
| 915 | **Ramp** | a rising intensity ramp / build |
| 916 | Inverted Ramp | a falling ramp |

> Tip: a "shimmer/twinkle/sparkle" is usually an intensity effect (a fast
> ramp/step) on the relevant fixtures; a "pulse" is an intensity ramp; a
> "color chase" is 912 Color Step or 917 Rainbow for a spectrum.

## Matching the request → effect → fixtures

- **"Rainbow chase on the strips/cyc"** → effect **917** on the color
  fixtures in that area (`fixtures_with color area=...`).
- **"Slow color wash that keeps shifting"** → **910 Color Smooth** on color
  fixtures.
- **"Searchlight / sweep / movement on the movers"** → **901 Circle** or
  **903 Figure 8** (both pan+tilt) on the movers (`fixtures_with focus`). NOT
  Ballyhoo (909) — it's pan-only. A focus effect on a fixture that can't move does
  nothing — the tool warns.
- **"Pulse / build the front wash"** → **915 Ramp** on the dimmers.

## Important behaviors (verified)

- **Effects run continuously** ("Infinite") while the channels are live;
  recording a cue while one runs **stores the effect in the cue**, and firing
  the cue replays it. That's how a chase becomes a reusable cue.

## Creating AND editing custom effects over OSC

Most effect work IS doable over OSC (verified live) — you don't need to send
the designer to the UI for the common cases.

**Seed a new effect** with `create_effect` — ALL types are creatable over OSC:
- **Copy a built-in** — `create_effect(target=950, copy_from=917,
  label="My Rainbow")`. Best start: a *working* effect to retune.
- **Create a blank typed effect** — `create_effect(target=950,
  effect_type="absolute"|"linear"|"focus"|"color"|"step")`. (Step-based uses
  the `{Step Based}` softkey internally; the others use the `Type` keyword.)

**Edit it** with `edit_effect` (verified editable over OSC):
- `scale` (size %), `rate` (speed %), `time` (cycle time, sec), `duration`,
  `label`, and `attributes` (bounce / build / positive / negative). e.g.
  `edit_effect(950, scale=200, time=8, attributes=["bounce"])` makes it bigger,
  slower, and bouncing.
- **Build the content** via `editor_commands` (raw effect-editor lines):
  - Relative (focus/color/linear): add parameters —
    `"Effect 950 Parameters Pan #"`, `"Effect 950 Pan Tilt #"`.
  - Absolute: set actions — `"Effect 950 Action 1 Red 100 Green 0 Blue 0 #"`,
    `"Effect 950 Action 2 Red 0 Green 100 Blue 0 #"`, … (or `Action 1
    Color_Palette 1 #` when the palette exists). **Verified**: this builds a
    real running color chase. Build any color sequence by stepping the actions
    through colors.

**Worked example — a custom 3-color chase (not in the built-in library):**
```
create_effect(target=950, effect_type="absolute", label="RGB Chase")
edit_effect(950, editor_commands=[
  "Effect 950 Action 1 Red 100 Green 0 Blue 0 #",
  "Effect 950 Action 2 Red 0 Green 100 Blue 0 #",
  "Effect 950 Action 3 Red 0 Green 0 Blue 100 #"])
create_effect_cue(effect=950, area="Cyc", intensity=100, label="RGB Chase")
```

**Step-based chases also build over OSC** (via `edit_effect` editor_commands):
```
create_effect(target=951, effect_type="step", label="Strip Chase")
edit_effect(951, editor_commands=[
  "Effect 951 Step 1 Thru 3 # #",     # create 3 steps (double-# confirms)
  "Effect 951 Step 1 Chan 21 #",      # each step turns on one strip...
  "Effect 951 Step 2 Chan 22 #",      # (membership only — the default
  "Effect 951 Step 3 Chan 23 #"])     #  on-state takes the channel to full)
create_effect_cue(effect=951, channels=[21,22,23], intensity=100, label="Strip Chase")
```
Verified: this runs as a real chase. NOTE: assign step channels WITHOUT a
level (`Step 1 Chan 21 #`) — `Step 1 Chan 21 At Full` errors; the on-state
defaults to full. Custom per-step on-state *values* (specific levels/colors)
still want the `{On State}` softkey, i.e. the console UI.

**Genuinely UI-only:** the Reverse/Parallel/Random attributes (use a Reverse
built-in like 908 Reverse Circle instead) and custom per-step on-state values.

`create_effect`/`edit_effect` modify the show's effects list (NOT sandboxed) —
use a high `target` number (950+) and tell the user.

## Common effect recipes (finishing in the console Effect Editor)

Distilled from ETC's guide. These are the **console keystrokes** to hand the
designer once an effect shell exists (`{ }` = on-screen softkey):

- **Intensity chase (step):** `[Effect][N][Enter]` → `{Step Based}` →
  `{Step}[1][Thru][10][Enter][Enter]` → assign channels per step → run with
  `[Group][Effect][N][Enter]`. Variants: `{Attributes}{Build}` (additive),
  `{Attributes}{Bounce}`, `{Attributes}{Reverse}`.
- **Fluid intensity chase (linear):** `{Linear}` → `{Parameters}{Intensity}` →
  `{Size}[100][Enter]`. Center-out/in via `{Offset}{Mirror Out}` / `{Mirror In}`.
- **Sparkle / twinkle / random flicker:** linear intensity + `{Random Group}`,
  `{Random Rate}[50][Thru][300][Enter]`, `{Cycle Time}[0.3][Enter]`.
- **Color wipe:** step-based, set each step's `{On State}` to a color palette,
  `{Build}` + `{Stop and Hold}`.
- **Color chase / rainbow (absolute):** `{Absolute}` → `{Action}[1]:[Color
  Palette][1]`, `{Action}[2]:[Color Palette][2]`, … For a rainbow, make 7
  color palettes and step actions through them — **or just use built-in 917**.
- **Movement (relative focus):** `{Focus}` → `{Parameters}{Pan}{Tilt}` → pick a
  shape — **or use built-ins 901–909**.
- Adjust speed/size after the fact with `{Scale}` and `{Cycle Time}`.

**Docs:** ETC's "Common Effects and How to Program Them on an Eos Family
Console" (support.etcconnect.com) and the **Eos Family Effects Intensive
Workbook** (etcconnect.com/education) are the authoritative references — point
the designer there for deep custom work.

## When NOT to use an effect

A static look (one color/level) is a **scene** — use `create_scene_in_sandbox`
(eos-control skill). Only reach for an effect when the look should **move or
change on its own**.
