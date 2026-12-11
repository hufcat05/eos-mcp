---
name: eos-syntax
description: ETC Eos Family lighting console (Ion Xe, Element, Gio, Nomad) command-line syntax — patching, groups, cues, channels, palettes, color, intensity, parts, labels. Use when the user is programming an Eos console, writing Eos CLI commands, sending OSC `/eos/newcmd` strings, or asking about Eos syntax. Also use when verifying eos-mcp tool calls against real Eos behavior. Distilled from the ETC Eos Family Console Programming Level 1 Essentials Workbook v3.2C.
---

# ETC Eos command-line syntax cheatsheet

> **STANDING RULE:** never state that something "can't be done / can't be
> observed / is UI-only over OSC" as fact — that claim has been wrong every
> time in this project (fixture types, effects create/edit/step, Augment3D
> XYZ, intensity palettes, cue contents). If a table cell or note here says
> something is impossible, treat it as a hypothesis to **re-test** (command
> keywords in the right display, `/eos/softkey/1-12`, `/eos/key/<name>`,
> Blind, ASCII export) before repeating it to the user. Prefer "I haven't
> found a way yet."

For Eos 3.2.x on Ion Xe / Element / Gio / Nomad. Notation: `[Key]` =
console key (or its keyboard equivalent), `{Softkey}` = on-screen
softkey, `Enter` = the Enter key. Over OSC, send the same string to
`/eos/newcmd` and replace `[Enter]` with `#` at the end (Eos's "Enter"
shortcut). Keywords are capitalized inside command strings.

## 1. Display / navigation

| Action | Sequence |
|---|---|
| Go to **Live** display | `[Live]` |
| Go to **Patch** display | Double-tap `[Address/Patch]`, OR `[Displays]` then `{S3 Patch}`, OR hold `[Tab]` + type `[12]` |
| Toggle Patch view (By Channel ↔ By Address) | In Patch, press `[Format]` |
| Toggle CIA (lower info area) | `[Displays]` (collapse/expand), double-tap to open browser |
| Open Group List | `[Group] [Group]` |
| Open a numbered tab | HOLD `[Tab]` + type the number (1 Live/Blind, 2 Playback Status, 3 Magic Sheet, 12 Patch, 13 Effects, 27 Color Picker) |

**`Tab` is a KEY, never a command-line keyword.** Typing `Tab 12 #` on the
command line does NOT open a tab — Eos silently reinterprets it as
`Chan 12 #` (verified over OSC, 2026-08-02: no error, channel 12 gets
selected). Over OSC the gesture is hold `/eos/key/tab` at 1.0, tap the
digit keys, release at 0.0 — and tab focus always lands on the CONSOLE's
visible screen, whichever OSC user sends it.

## 2. Patch — must be in the Patch display

### By channel (default Patch view)

```
[chan]            [At] [address]            [Enter]
[chan]            [At] [univ] [/] [address] [Enter]   ; address in universe N
[c1] [Thru] [c2]  [At] [start]              [Enter]   ; range, sequential
[c1] [Thru] [c2]  [At] [start] {Offset} [3] [Enter]   ; e.g. 3-cell cyclight
[chan] [At] [a1] [Thru] [a2] [Enter]                  ; range of addresses → parts
```

Examples:

- `[1] [At] [1] [Enter]` — channel 1 → DMX address 1.
- `[1] [Thru] [4] [At] [1] [Enter]` — channels 1, 2, 3, 4 → addresses 1, 2, 3, 4 (sequential).
- `[5] [At] [101] [Enter]` — channel 5 → address 101 in universe 1.
- `[5] [At] [2] [/] [101] [Enter]` — channel 5 → universe 2, address 101.

### Removing patch

| Effect | Sequence |
|---|---|
| Remove address only, keep type/label | `[chan] [At] [Enter] [Enter]` |
| Unpatch entirely (clear type, label, etc.) | `[chan] {Unpatch} [Enter] [Enter]` |
| Delete channel from show | `[Delete] [chan] [Enter] [Enter]` |

### Patching a fixture type (multi-parameter device) — WORKS over OSC

The command-line **`Type` keyword DOES assign a fixture profile** (verified
live; an earlier note here wrongly said it was UI-only). Use the eos-mcp
`patch_fixture` tool, or send this directly:

```
[Address/Patch] [Address/Patch]        ; open the Patch display (over OSC: /eos/key/patch ×2)
[c1] [Thru] [c2]  Type  <Manuf> <Model>  [Enter]
[c1] [Thru] [c2]  At  <address>  [Enter]
```

Two rules that make or break it:
- **You must be in the Patch display** — `Type` errors in Live.
- **Multi-word manufacturer/model names use UNDERSCORES, not spaces.** Over
  OSC: `Chan 10 Type Martin Mac_Aura_Standard #` (✓); `... Mac Aura #` (✗,
  syntax error). `[Enter]` becomes `#`.

A name that doesn't match the Eos fixture library **fails silently** (the
channel stays unpatched), so always read the patch back to confirm — the
`patch_fixture` tool does this and reports `ok: false` on a bad name.

The CIA `{Type}` softkey + library grid is the *interactive* alternative
(`{Search}`/`{Manfctr}` to find a name), but the command line above is the
scriptable path.

### Troubleshooting `{Type}` not visible

On Nomad PC (and sometimes on consoles after switching displays), the
`{Type}` softkey hides in three well-documented ways:

1. **CIA collapsed or locked.** The Central Information Area (the
   lower half of the primary monitor that hosts softkeys) can be
   collapsed by the double-arrow handle and held closed by a **padlock
   icon in the bottom-right corner**. Click the padlock to unlock, then
   press `[Displays]` to re-expand the CIA. Most common cause on
   single-monitor Nomad.

2. **Wrong Patch sub-tab.** The Patch display has multiple sub-tabs
   along its top — **Patch, Attributes, Database, Manufacturer,
   Model #, Notes, Fixtures**. `{Type}` only appears on the **Patch**
   sub-tab. Click "Patch" at the top of the Patch display to switch.

3. **Softkey repaint bug (RND 0031757).** Patch softkeys sometimes
   fail to repaint when you change sub-tabs until you reselect the
   channel. Press `[Clear]` then re-enter the channel number to force
   a refresh.

4. **Page 2 of softkeys.** Eos has two softkey rows. If `{Type}` is on
   page 2, press the `[More SK]` (More Softkeys) key to cycle.

If none of those reveal `{Type}`, use the fallback path below.

### Fallback: Fixture Editor / `{Replace With}`

When `{Type}` is genuinely off-page or you need to update many channels'
profiles at once, use the Fixture Editor:

```
in Patch:
  {Fixtures}                           ; opens Fixture Editor sub-tab
  click the row for the channel        ; or use Next/Last to navigate
  {Replace With}
  {Search} <name>                      ; e.g. "Lustr 7"
  < pick the +3D variant >
  [Enter]                              ; commits the replacement
```

This is also the documented place to update fixture profiles that show
a `*` (out-of-date) marker after a library version bump.

### Augment3D requires up-to-date `+3D` profiles

Augment3D only renders fixtures whose profile is a `+3D` library entry
(Lustr, SolaFrame, MAC, Ovation, etc.). Generic dimmers do not appear
in the 3D scene. Augment3D's fixture browser does NOT assign profiles
to Eos channels — it reads them from Patch. If a fixture is invisible
in Augment3D, the profile is wrong, not the placement.

Source: ETC Support article ["Eos Fixture Profiles must be up-to-date
for Augment3d"](https://support.etcconnect.com/ETC/Consoles/Augment3d/Eos_Fixture_Profiles_must_be_up-to-date_for_Augment3d_Functionality).

### Compound channel (manual parts)

Patch base, then add parts. Each part can be a different fixture type:

```
[c1] [Thru] [c2] [At] [base_addr] [Enter]            ; part 1 (dimmer)
[Part] [2] [Enter] {Type} ... < pick part-2 fixture >
[At] [univ] [/] [part2_start] [Enter]
[Part] [3] [Enter] {Type} ... < pick part-3 fixture >
[At] [univ] [/] [part3_start] [Enter]
```

### Labeling a channel (in Patch)

```
[chan] [Label] <type the label> [Enter]
```

Example: `[5] [Label] Lustr DSC [Enter]`.

## 3. Channels in Live

```
[chan] [At] [level] [Enter]              ; level is 0..100; use [05] for 5%
[chan] [Full] [Enter]                    ; same as At 100
[chan] [Out]                             ; self-terminating, no Enter needed
[c1] [Thru] [c2] [-] [skip] [At] [80] [Enter]   ; minus to subtract from selection
[c1] [+] [c2] [At] [50] [Enter]                 ; plus to add
[chan] [At] [50] [Enter] [+%]            ; +10% (default step)
[chan] [At] [+] [3] [Enter]              ; add 30
[chan] [At] [/] [50] [Enter]             ; multiply by 50%
[c1] [Thru] [c2] [At] [10] [Thru] [Full] [Enter] ; "fan" across the range
```

### Multicell fixtures: the `Cell` keyword (verified over OSC, 2026-08-01)

Multicell fixtures (e.g. an 18-cell LED bar) take a cell selection after
the channel:

```
Chan 96 Cell 1 Thru 18 At 100 #          ; all cells to full
Chan 96 Cell 1 Thru 6 At 50 #            ; one end of the bar
Chan 96 Cell 1 Thru 18 Effect 917 #      ; effect runs spatially along the cells
```

Gotchas (all verified live): the **master channel's `Intens` is an
independent parameter** — it reads 0 even with every cell at full, and a
master `At` doesn't change stored cell levels — never judge a bar by the
master; cells are **not** patch parts (`/eos/get/patch/<c>/2` is
not-found); and cell params **latch across cue playback**, so cue
sequences must explicitly write zeros to cells the next cue should release.

Per-cell READBACK (found 2026-08-02): selecting a cell (`Chan 96 Cell 3
#`) streams that cell's own params on the implicit output
(`/eos/out/active/wheel/*` + `/eos/out/color/hs`), and `active/chan`'s
personality text flips to the internal cell part
(`Fixture_Internal_Parts ..._Pixel @ <cell addr>`). More cell facts:
`Chan 96.3` is an alias for `Chan 96 Cell 3`; `Cell 0` selects the
MASTER; a nonexistent cell — including `Cell 1` on any non-multicell
channel — errors with `Channel List is Empty` (which makes cell probing
double as multicell detection); the Cell clause spans multi-channel
selections (`Chan 96 + 97 Cell 1 Thru 3 At 50`); fresh-patched cells
home at Intens **100** (with the master at 0).

## 4. Groups

Groups are pure channel selections — no level data.

### Recording from Live

```
[c1] [Thru] [c2] [Record] [Group] [N] [Enter]
[c1] [+] [c2] [+] [c3] [Record] [Group] [N] [Enter]
[c1] [Thru] [c2] {Offset} {Even} [Record] [Group] [N] [Enter]  ; only even channels
```

### Recording with a label in one go

```
[c1] [+] [c2] [+] [c3] [Record] [Group] [N] [Label] <text> [Enter]
```

### Group List (Blind) — create / edit

Open with `[Group] [Group]`. Then:

```
[Group] [N] [Enter] , [chans] [Enter] , [Label] <text> [Enter]   ; create new
[Group] [N] [Enter] [+] [chan] [Enter]                           ; add channel
[Group] [N] [Enter] [-] [chan] [Enter]                           ; remove channel
[Group] [N] [Enter] [chan] {Insert Before} [other] [Enter]       ; reorder
[Clear] {Reorder} [Enter]                                        ; restore numeric order
```

### Using groups

```
[Group] [N] [Full] [Enter]                                       ; bring group to full
[Group] [N] [At] [20] [Thru] [Full] [Enter]                      ; fan in selection order
[Group] [N] [Enter]   then [Next] / [Last] / [Select Last]       ; step through members
```

### Decimal (sub-)group numbers

Groups can have decimal numbers (9.1, 93.31, …) and consoles use them as
sub-selections of a parent group — e.g. sections of an LED bar, or
quadrants of an acting area. They are full command-line targets (verified
live; arbitrary example numbers):

```
Group 93.31 + Group 93.32 At 85 #        ; two sub-groups of group 93 to 85
```

A console's group count includes them — enumerate group lists expecting
non-integer numbers.

### Deleting groups

```
[Delete] [Group] [N] [Enter] [Enter]
[Delete] [Group] [n1] [Thru] [n2] [Enter] [Enter]
```

## 5. Cues

```
[chans+levels...] [Record] [Cue] [N] [Enter]                     ; record current look
[Record] [Cue] [list] [/] [N] [Enter]                            ; specific cue list
[Record] [Cue] [N] [Time] [5] [Enter]                            ; record with up-time
[Cue] [N] [Time] [Up] [3] [Time] [Down] [5] [Enter]              ; split times
[Cue] [N] [Label] <text> [Enter]
[Cue] [N] [Follow] [2] [Enter]                                   ; auto-fire after 2s
[Cue] [N] [Copy_To] [list] [/] [M] [Enter]                       ; copy cue
[Delete] [Cue] [N] [Enter] [Enter]
```

The `[Copy_To]` key is the standard primitive for promoting sandbox cues
into a different list.

## 6. Non-intensity (IFCB) parameters

After selecting channels:

| Param family | Press | Then |
|---|---|---|
| **I**ntensity | (handled above) | |
| **F**ocus (pan/tilt) | `[Focus]` | `{Pan} [N] [Enter]`, `{Tilt} [N] [Enter]`, or roll the encoders |
| **C**olor | `[Color]` | encoders, or `{Red} [N] [Enter]` / `{Hue} {Saturation}` / `{Color Picker}` |
| **B**eam | `[Beam]` | encoders for zoom, frost, gobo, etc. |

**OSC color — verified behavior on Eos 3.3.8 (important):**
- `/eos/colorhs <hue> <saturation>` is a **NO-OP** — it does nothing. Do not
  use it, despite older docs.
- Use the command line instead: `Chan X Hue <h> Saturation <s> #`. Eos maps
  hue/sat to each fixture's native engine (RGB/RGBW/CMY/HSI), so it's
  cross-fixture.
- **Color must be its OWN `/eos/newcmd`** — combining it with intensity in one
  line (`Chan X At 100 Hue h Saturation s #`) silently drops the color. Send
  `Chan X At 100 #` and `Chan X Hue h Saturation s #` separately.
- Read color back from `/eos/out/color/hs` (streams on a value change, not on
  selection). See `docs/eos-osc-findings.md`.

## 7. Augment3D

Augment3D positions live in the **Augment3D** tab (Browser → Visualization → Augment3D, or `[Tab]` + `[38]`). XYZ can be set by dragging fixtures in the 3D view or typing in the Properties panel — **and ALSO from the command line** (verified live on 3.3.8; an earlier version of this section wrongly said it was UI-only):

```
in the Patch display (/eos/key/patch ×2 over OSC):
  Chan <n> Position <X> / <Y> / <Z> #     ; slash-separated, e.g. Chan 10 Position 2 / 3 / 8 #
```

Confirmed on readback (the `augment3d/position` chunk updates). Over eos-mcp there is no dedicated tool parameter yet — send it via `raw_command` after opening Patch.

**Prerequisite:** fixtures only appear in the Augment3D scene if their patch profile is a `+3D` library entry. Generic dimmers don't render — see the `{Type}` / Fixture Editor section above for how to reassign a profile.

XYZ is *read back* via OSC `/eos/get/patch/<chan>/<part>` (the `augment3d/position` chunk, args 2–4 = X, Y, Z).

## 8. Sneak / Out / Update

```
[Sneak] [Enter]                          ; release ALL manual control over the default time
[Sneak] [3] [Enter]                      ; ... over 3 seconds
[chans] [Sneak] [Enter]                  ; release just those channels to their background
[chans] [Sneak] [0] [Enter]              ; ... instantly
[chans] [Out]                            ; intensity to 0
[Update] [Enter]                         ; store live changes into the current cue
[Shift] & [Update]                       ; quick-save the show file
```

All four Sneak forms verified over OSC (`Sneak 3 #`, `Chan 5 Sneak 3 #`, ...).
The background is the active cue's value when one is up, else out. Related
cue-hygiene keywords (verified, Eos 3.3.8): `Record_Only Cue 99 / 1 # #`
records MANUAL data only (playback/sub contributions excluded; manual from
every user kept); `Cue 99 / 1 Mark #` is a TOGGLE (cue GET arg 16 '' ↔ 'm')
— read the state before pressing.

## 9. OSC vs console

For every console-CLI command, the equivalent over OSC is:

```
address: /eos/newcmd
arg 0  : string of the command-line keywords with `#` instead of `[Enter]`
         e.g.   Record Cue 99 / 1 Time 5 #
                Group 1 Label Conventionals #
                Cue 99 / 1 Copy_To 1 / 80 #
```

Internal whitespace doesn't matter to Eos's parser. Always end with `#`.

**Ports (real-console facts, 2026-08-01):** a real venue console answered
OSC on **TCP 3032** (OSC 1.0 framing); a desk quoting "OSC port 8000" means
the **UDP RX** port, not the TCP one. If TCP connects but nothing replies,
OSC TX is probably off — show-file loads can disable it (Show Control
settings ride in the show file); re-enable at Setup > System > Show
Control > OSC.

## 10. Common quick-reference

| Goal | Console-CLI | OSC `/eos/newcmd` string |
|---|---|---|
| Patch chan 5 to addr 101 | (in Patch) `[5] [At] [101] [Enter]` | open Patch (`/eos/key/patch` ×2) then `Chan 5 At 101 #`; set type with `Chan 5 Type <Manuf> <Model> #` — use the `patch_fixture` tool |
| Channel 5 to 75% | `[5] [At] [75] [Enter]` | `Chan 5 At 75 #` |
| Group 1 channels 1-4 | `[1] [Thru] [4] [Record] [Group] [1] [Enter]` | `Chan 1 Thru 4 Record Group 1 #` |
| Label group 1 | `[Group] [1] [Label] Conventionals [Enter]` | `Group 1 Label Conventionals #` |
| Record cue 5 with 3s fade | `[Record] [Cue] [5] [Time] [3] [Enter]` | `Record Cue 5 Time 3 #` |
| Fire cue 5 | `[Cue] [5] [Go]` | `Cue 5 Go #` |
| Copy cue 99/1 to 1/80 | `[Cue] [9] [9] [/] [1] [Copy_To] [1] [/] [8] [0] [Enter]` | `Cue 99 / 1 Copy_To 1 / 80 #` |

## When to use this skill

Invoke this skill whenever:

- The user is in the Eos console (or Nomad) and asks you to dictate the keys to press.
- You're constructing an OSC `/eos/newcmd` string for the eos-mcp server.
- A manual test for eos-mcp tells the user to type commands into the console — you must give correct syntax.
- The user reports a syntax error and you need to figure out which keyword or operator is wrong.

Always cross-check the syntax against the workbook the next time the
user signs into the latest Eos software — ETC sometimes adds softkeys
between versions but the core grammar above has been stable since
Eos 2.x.

## Source

Distilled from ETC's **Eos Family Console Programming Level 1: Essentials Workbook V3.2C** (2023-10), pages 8–16 (Patch, Channels in Live, Groups) and surrounding sections. Free PDF at https://www.etcconnect.com/Education/Workbooks/.
