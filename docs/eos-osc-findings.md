# Eos OSC findings (verified live on Nomad 3.3.8)

Hard-won, console-verified facts about what the Eos OSC interface can and
can't do. Recorded so future work (and other theaters) don't re-discover
them the hard way.

## Fixture-type assignment IS possible over OSC (corrected 2026-06-10)

**This was the project's biggest wrong assumption.** Earlier I concluded
fixture-type assignment was UI-only; it is NOT. Verified live on Eos 3.3.8:

```
/eos/key/patch  ×2                         (open the Patch display)
Chan 60 Type Martin Mac_Aura_Standard #    (assign the personality)
Chan 60 At 301 #                           (set the DMX address)
```

→ chan 60 becomes a real **Martin / Mac Aura Standard @ 301** (derived caps:
color_model=rgb, has_color, has_focus — a true mover, not a dimmer).

Three things the original investigation got wrong, which together hid this:
1. **You must be IN the Patch display.** `Type` errors in Live (the original
   tests were in Live). Open Patch with `/eos/key/patch` ×2.
2. **Multi-word names need underscores, not spaces.** `Type Martin Mac Aura`
   → syntax error (parses "Mac" as the model); `Type Martin Mac_Aura_Standard`
   → works. Same for manufacturers ("ETC Fixtures" → `ETC_Fixtures`).
3. **A name that doesn't match the library fails SILENTLY** (the channel stays
   unpatched) — so always read the patch back to confirm. The original "every
   form left it as a dimmer" was these silent failures (wrong names / wrong
   display), not a hard limitation.

Exposed as the `patch_fixture` / `unpatch_fixture` tools (navigate to Patch,
`Type`/`At`/`Label`, read back to confirm, return to Live). **The MCP can now
build a rig over OSC** — add movers/LEDs, seed a test theater, set up another
venue — not just read one. ASCII import (below) is still useful for bulk /
exact-DCID seeding, but is no longer the *only* way.

### Channel labels: settable over OSC, but ONLY from the Patch display (verified 2026-07-01)

`Chan <n> Label <name> #` sets a **channel label** (the plain name that lets the
skill resolve "the front wash" → chan 4), but like `Type`/`At` it is a **Syntax
Error in Live** — you must be in the Patch display first:

```
/eos/key/patch  ×2                (open the Patch display)
Chan 4 Label Front_Wash #         (accepted; label lands)
```

Read back on the patch base chunk (`/eos/out/get/patch/<ch>/<part>/list/0/21`):
the label is **arg index 2** (`[idx, uid, "Front_Wash", "Generic", ...]`).
Multi-word labels use underscores (spaces get parsed as separate tokens), same
as personality names. Return to Live (`go_live()`) before setting levels /
recording. Useful for giving test channels plain role names (e.g. "Front_Wash")
so the skill can resolve them instead of bare channel numbers.

### Library-name resolution is build-specific — prefer the rig's own export names (verified 2026-06-18)

Rebuilding the bundled `config/test_theater.asc` rig over OSC on a fresh Nomad
3.3.8 install (`scripts/setup_test_rig.py`): dimmers (`Generic`/`Dimmer`) and
movers (`Martin`/`Mac Aura Standard`) resolved from plain library names, but the
two **ETC** fixtures resolved ONLY under the names the *original export* used —
the custom namespace `ETC_Fixtures`, not the live `ETC` library:

| Fixture | Names that FAILED (silent → stayed Generic Dimmer) | Name that RESOLVED |
| --- | --- | --- |
| S4 LED Lustr+ | `ETC` / `Source Four LED Lustr+`, `… Series 2 Lustr+`, `S4 LED Lustr+`, … | `ETC_Fixtures` / `S4_LED_Lustr+_Direct` |
| ColorSource Linear | `ETC` / `ColorSource Linear 1`, `ColorSource Linear`, `CS Linear 1`, … | `ETC_Fixtures` / `ColorSource_Linear_1_Direct` |

Lessons (all re-confirm the read-back rule):
- **Take type names from a prior ASCII export of that rig** (`$$Manuf` / `$$Model`)
  rather than guessing the marketing/library name — the export strings are what
  the command line accepts. A wrong name fails silently, so probe candidates and
  read back (`scripts/probe_fixture_names.py`).
- **`+` in a model name is fine** — `Type ETC_Fixtures S4_LED_Lustr+_Direct #`
  parses correctly; the `+` is NOT treated as a selection operator in the Type
  argument position. No escaping/stripping needed.
- **Range `At` mis-packs over an OVERLAPPING starting state.** Re-typing channels
  that already sit at tight addresses (dimmers @ 401/402/403, footprint 1) into a
  wider personality (ColorSource Linear, footprint 6) leaves them overlapping;
  a subsequent `Chan 21 Thru 23 At 401` — and even per-channel `At` — then
  *silently* drops the conflicting fixtures to address 0 (Eos refuses to move a
  fixture onto an in-use slot, and reports nothing). Fix: **stage every channel
  to a far-apart temp address first, then assign the finals** — order- and
  start-state-independent. `setup_test_rig.py` does this (park at 8001+50·i, then
  set the real addresses); read addresses back to confirm none landed at 0.

## Built-in focus effects: which axes they actually move

A "searchlight" request picked **Ballyhoo (909)** and only pan moved — no
tilt, no matter how it was refined. Measured the Pan vs Tilt value range under
each focus built-in on real MAC Auras (sampling `/eos/out/active/wheel` Pan
and Tilt while the effect runs):

| Effect | Pan span | Tilt span |
|---|---|---|
| 901 Circle | 46.8 | **48.2** (both) |
| 903 Figure 8 | 47.9 | **45.9** (both) |
| 906 Spiral | 27.8 | 14.8 (both) |
| **909 Ballyhoo** | 39.9 | **0.0 (PAN ONLY)** |

So on the Eos built-in library, **Ballyhoo drives pan only** — it is the wrong
choice for a pan+tilt searchlight (use **Circle 901 / Figure 8 903**). Tilt
itself is fine (Circle/Figure 8 prove it). The eos-effects skill previously
mislabeled 909 as a "search-light" effect, steering it wrong; corrected.

Effect parameter editing: `Effect N Parameters <axes> #` SETS the parameter
list — `Parameters Tilt` *replaces* pan with tilt (verified: pan→0, tilt→39.8);
use `Parameters Pan Tilt` to drive both. Reaching for Circle/Figure 8 is
simpler than re-parameterizing Ballyhoo.

## Re-examined assumptions (2026-06-10): almost everything works over OSC

After repeatedly being wrong about "UI-only", a systematic re-test. The
pattern: **anything the UI can do, OSC can usually do** — via command-line
keywords *in the right display* plus softkey/key presses (`/eos/softkey/1-12`
= 1.0/0.0; `/eos/key/<name>` with underscores for spaces). All verified live:

- **Fixture-type assignment** — works (see above): in Patch, `Chan N Type
  <Manuf> <Model> #` (underscore multi-word names).
- **Effects** — create (copy or `Type Absolute/Linear/Focus/Color`; step via
  the `{Step Based}` softkey), edit (`Scale/Rate/Time/Duration/Label`,
  attributes, relative `Parameters`, absolute `Action`s), and step content
  (`Step 1 Thru N # #`, `Step i Chan X #`). A step chase runs.
- **Augment3D XYZ position** — works (was a deferred "UI-drag" stretch goal):
  in Patch, `Chan N Position <X> / <Y> / <Z> #` (slash-separated). Confirmed
  on readback (the `augment3d/position` chunk updates). Unblocks geometric
  spatial resolution.
- **Intensity palettes** — record over OSC (`Record Intensity_Palette N #`);
  the earlier "won't record" was setup/state-specific, not a limitation.
- **Submasters** — `Record Sub N [Label …] #`, `Sub N At <lvl> #`,
  `Delete Sub N # #`. (Tools: record_sub / fire_sub / list_subs.)
- **Macros** — `Macro N #` fires an existing macro. (Tools: fire_macro /
  list_macros.) Recording a macro = keystroke capture, not done here.
- **Arbitrary parameters** — `Chan X <Param> <value> #` for any param the
  fixture has (Zoom, Frost, Gobo_Select, Shutter_Strobe, Edge, Prism, …);
  multi-word names underscore-joined. A param the fixture lacks errors
  harmlessly. (set_channels gained a `params` dict.)
- **Per-step custom on-state values** — reachable via the step-editor
  softkeys (`{On State}` = SK9, plus `{Color Palette}` etc.); fiddlier, not
  yet wrapped in a tool.
- **Magic sheets** — `/eos/get/ms/*` responds (0 sheets on the test show).
  RESOLVED 2026-08-01 on a real console with a real sheet: the GET family
  serves **count/uid/label ONLY** — geometry comes from the sheet's XML
  export. See "Magic sheets over OSC" below.

## Getting a rig with movers/LEDs: custom-fixture ASCII import

`config/test_theater.asc` is a reusable mixed rig (dimmers + RGB LED +
movers with pan/tilt). Import it via Browser → File → Import → USITT ASCII
and choose **Custom fixtures**.

- **Custom**, not Library: Library mode makes Eos *guess* which library
  fixture matches the manufacturer/model strings, and it guesses wrong
  (everything came in as "ColorSource Relay", unpatched). Custom mode
  builds the fixtures exactly from the `$$PersChan` / `$$PersSlot` data.
- The custom personalities must mirror Eos's real export format: each
  needs `$$Dcid` (a UUID), `$$Footprint`, and a `$$PersChan` + `$$PersSlot`
  per parameter. Omitting `$$Dcid`/`$$PersSlot` **hangs the importer**.
- Parameter categories come from `$ParamType` (1=Intensity, 2=Focus,
  3=Color). A `$$PersChan` referencing param 2 (Pan) or 3 (Tilt) gives the
  fixture focus parameters, so focus palettes can capture it.

## Importing/opening a show resets OSC settings

Opening or importing a show carries the show's OSC config, so OSC RX/TX
can turn off and the RX port can revert. After any import, re-check
Setup → System Settings → Show Control → OSC (RX TCP 9000, TX on). The
`test_theater.asc` file includes `$$Setting EnableOSCRx/Tx` to help, but
the port may still need re-setting.

## Recording palettes over OSC

- **Split the command:** `Chan X At 50 #` then `Record Focus_Palette N
  Label NAME #` on separate `/eos/newcmd` calls. A single combined line
  (`Chan X At 50 Record ... #`) does **not** record — Eos needs the level
  set and committed before `Record`.
- **Intensity palettes won't record** over OSC on this show (likely
  disabled in setup); **focus, color, and presets do**.
- **Focus/color palettes only capture channels that have the matching
  parameter.** On a dimmer-only rig, focus palettes record empty (no
  pan/tilt). With real movers patched, they capture the mover channels.
- **By-type breadth:** focus palettes are by-type by default, so a
  palette recorded on movers 11-12 reports all movers of that type
  (10, 11, 12) via the `byType` chunk. The loader unions the absolute
  and by-type channel lists. For precise per-area resolution prefer the
  authoritative YAML area map; palette inference is a convenience fallback.

## Setting color (verified on a real Martin MAC Aura)

Color was the hardest thing to get right. Findings, all confirmed by
reading the live parameter wheels (`/eos/out/active/wheel/*`, which report
real fixtures' values):

- **`/eos/colorhs <h> <s>` is a NO-OP** on Eos 3.3.8 — it changed nothing.
  Don't rely on it despite older docs suggesting it.
- **Command-line `Hue <h> Saturation <s>` works** and is cross-fixture —
  Eos maps it to the fixture's native engine. Setting `Hue 0 Saturation
  100` on the MAC Aura produced Red 100 / Green 0 / Blue 0 / White 0 (true
  red). `Hue 120` → green, `Hue 240` → blue, `Hue 29.6` → amber
  (R100/G41/B0).
- **Color must be its OWN command.** Combining it with intensity in one
  line (`Chan 10 At 100 Hue 0 Saturation 100 #`) silently drops the color
  (the fixture stays at its default RGBW = white). Send `Chan 10 At 100 #`
  and `Chan 10 Hue 0 Saturation 100 #` as two separate `/eos/newcmd`
  calls. (Same class of quirk as the `At … Record` split.)
- **A real fixture exposes many color params at once** — the MAC Aura
  reports Red/Green/Blue/White AND Hue/Saturation AND Color Mix AND Color
  Temperature. Eos's color engine keeps them coherent; drive it through
  Hue/Saturation and let Eos sort out the underlying params.
- **Parameter wheels only stream on selection change / value change**, not
  on re-selecting an already-selected channel. To read a value back, keep
  the channel selected and capture the wheels that stream when the value
  changes — don't re-select and expect a fresh dump.
- Direct `Red/Green/Blue` keywords also work (for RGB-param fixtures);
  `set_channels` offers `color_space="rgb"` for that, but the default
  `hs` (Hue/Saturation) is preferred because it's cross-fixture.

## Cues (record / read / fire / promote / delete)

Verified live in sandbox list 99:

- **Record** the current live state: `Record Cue <list> / <num> #`. Set
  label and time as SEPARATE commands afterward (`Cue 99/1 Label ... #`,
  `Cue 99/1 Time 3 #` or `Time Up 3 Time Down 5 #`) — combining too much
  in one line drops clauses.
- **Read back**: `/eos/get/cue/<list>/count` → int; `/eos/get/cue/<list>/index/<i>`
  → reply `/eos/out/get/cue/<list>/<num>/<part>/list/0/<n>` with args
  `[idx, uid, label, upMs, upDelayMs, downMs, downDelayMs, ...]` plus
  fx/links/actions sub-chunks (4 chunks total). **Times are milliseconds**;
  `-1` means "use default".
- **Fire/preview — Go_To_Cue does NOT use the cue's recorded time
  (measured 2026-06-12, `scripts/probe_fire_timing.py`):** `Go_To_Cue
  <l>/<n> #` fades in the console's *Go-To-Cue* Setup time (default 5s)
  regardless of the cue's stored fade — a 1s cue measured ~5s. The owner
  caught this: "I changed the fade to 1 second and it still took 5."
  Paths that DO honor timing, both measured: **`/eos/cue/<l>/<n>/fire`
  plays the cue at its RECORDED time** (1s and 3s cues both correct — the
  preview primitive; always address the list explicitly, a bare fire
  assumes list 1), and `Go_To_Cue <l>/<n> Time <t> #` uses the explicit
  override. The fire address has no command echo — check the cue exists
  first (a missing cue is a silent no-op).
- **Promote**: `Cue <srcList> / <n> Copy_To Cue <dstList> / <m> #` — copies
  a cue into another list (how sandbox cues reach the main show).
- **Delete — two gotchas (cost real debugging):**
  1. The delete confirm must be a SECOND `#` in the SAME command:
     `Delete Cue 99 / 1 # #`. A separate `/eos/newcmd "#"` does NOT confirm
     (it clears the command line); the cue silently survives.
  2. Whole-list delete is a RANGE: `Delete Cue 99 / 1 Thru 99 / 9999 # #`.
     `Delete Cuelist 99` is mis-parsed as "delete cue 99/99", and
     `Delete Cue 99` deletes cue *number* 99 in the default list — neither
     clears list 99.

## Reading cue contents & tracking over OSC (researched + sourced 2026-06)

What you can and can't observe about a cue's *stored* values without firing it.
Triple-checked against ETC docs + staff statements because the project keeps
being wrong about "can't over OSC" — but here the limit is real and sourced.

- **`/eos/get/cue/<list>/<cue>/<part>` returns cue *properties*, NOT channel
  levels** — label, up/down times + delays, flags, the effect (`fx`) list,
  links, and actions (the 31-arg base chunk + sub-chunks, see "Cues" above).
  There is no channel-level payload in the cue Get family.
- **Blind OSC read is partial.** Per ETC (Matt Pumplin): *"In Blind, the
  implicit outputs for /hs and /pantilt and /xyz match their Blind values.
  However, all the others will be the current live values."* So selecting a
  channel in Blind gives you the cue's stored **hue/sat, pan/tilt, and XYZ** —
  but **intensity/level reads the LIVE output, not the stored cue value.**
- **No bulk level query exists.** Channel level streams for the *selected*
  channel only (`/eos/out/active/chan`); there is no "give me levels for these
  channels" and no "read cue levels without executing." (ETC community: *"I
  would love for there to be a way … but currently that does not exist."*)
- **Consequence:** the only **non-destructive** way to read stored **intensity**
  across cues is the **USITT ASCII export** (Browser → File → Export → USITT
  ASCII; no OSC trigger found for the export itself). Our `eos_ascii` parser
  reads the per-cue `Chan` levels. Firing the cue + `inspect_channels` is the
  destructive alternative. (The PDF export's "Tracked Levels" option prints
  moves+tracked values, but that's a PDF, not the machine-readable ASCII.)
- **Still unverified (do NOT assume):** whether the ASCII `Chan` section *marks*
  tracked-vs-move or just dumps full-state levels per cue. Our only real export
  on hand is patch-only. Resolve empirically with a real export that has tracked
  cues before building tracking detection on it.
- **Live reconstruction of MOVES (no export) — WORKS, but is blind to
  assert/block (verified 2026-07-01).** You CAN rebuild the move-vs-track
  structure without a file: fire each cue at time 0 and read the live output
  (`_read_live_level` per channel); a channel whose level CHANGES vs the previous
  cue "moved", one that holds "tracked". Verified live on a 5-cue sandbox test
  scene: firing 99/1→99/5 correctly recovered which channel moved in each cue,
  matching the build. **The catch: an assert/block does NOT change the output
  level, so a level-diff CANNOT see it** — an asserted channel read the same
  value in every cue, so a live read would wrongly conclude it tracks cleanly.
  Consequence: live fire-and-inspect is fine for intensity move/track, but the
  relational flags (assert/block/null) are readable ONLY from the ASCII export.
  It is also *destructive* (it plays the cues on the live rig — a visible flicker
  — so only do it when the user has explicitly asked to investigate).

### Reading the ACTIVE cue over OSC (RE-verified 2026-07-09; supersedes the 2026-07-02 model)
For the "why is this light on?" diagnostic we need to know which cue is
currently live (the start point of a backward tracking-origin walk, and the cue
to RESTORE afterward). Probes: `scripts/probe_active_cue{,2,3,4,5}.py`.

**The 2026-07-02 model was WRONG in two ways, and its wrongness broke the first
owner manual test** (the diagnostic read "no active cue" on a console parked on
99/2). The original probe registered its handler before connect and then
subscribed — so it misattributed the console's on-CONNECT dump to the subscribe
that followed — and the crafted unit test then enshrined the same wrong model,
so everything stayed green while the real console failed. Corrected facts, from
logging the complete `/eos/out` traffic around every scenario
(probe_active_cue4/5, Nomad 3.3.8):

- **The console sends a full state dump on TCP CONNECT, before any
  subscribe** — user, previous/active/pending cue, softkeys, wheel/switch
  state, show name; the cue block appears TWICE. **`/eos/subscribe 1` re-emits
  NOTHING** (0 messages, both first-subscribe and OFF→ON toggle).
- The active cue is emitted in **three shapes**:
  - `/eos/out/active/cue/<list>/<num>` param `1.0` — a cue IS active.
  - **bare `/eos/out/active/cue <pct>` — a completion-percent tick, NOT "no
    cue"**: the connect dump sends it ~15 ms AFTER the numeric form even while
    parked on a cue, and Go_To_Cue Out also sends it. It carries no cue
    information in either case. A parser that treats bare as "none active"
    caches the right cue and then immediately clobbers it to None — the exact
    2026-07-09 failure.
  - `/eos/out/active/cue/text` = `'<list>/<num> <label> # <time> <pct>%'`
    (e.g. `'99/2 Move10 # 5.0 100%'`), or `' 0.0 100%'` with an **EMPTY
    list/num head when no cue is active**. **The text form is authoritative
    and present in every scenario** (dump, change push, Go_To_Cue Out) — the
    empty head is the only reliable "no cue" signal.
- **A cue CHANGE pushes numeric + text (no bare tick).** Go_To_Cue Out pushes
  bare tick + empty-head text. Pending/previous cues mirror all of this on
  `/eos/out/pending/cue*` / `/eos/out/previous/cue*`.
- No on-demand read form responded (`/eos/get/active/cue`, `/eos/active/cue`,
  `/eos/cue/active`, `/eos/get/cue/active`, `/eos/out/cue/active` all silent).
- **The active/pending/previous cue stream is per-OSC-USER context**
  (probe_active_cue6). A fresh connection's dump — and its subsequent pushes —
  reflect the CONSOLE user (the desk). But **every command sent as a prefixed
  OSC user makes the console re-emit the cue block for THAT user's OWN
  playback context** — `' 0.0 100%'` (no active cue) + that user's pending
  list until the user fires a cue itself — and from then on the connection no
  longer receives the desk's playback moves as active-cue blocks (only the
  global `/eos/out/event/cue/<list>/<num>/fire` events still arrive, with
  `<num>=0` on a Go_To_Cue Out). Since ALL our command traffic is
  user-routed (Phase 14), a long-lived MCP connection's active-cue cache
  answers only "what did MY user last fire?" — never "which cue is the desk
  on?". This second layer is what still blanked the diagnostic after the
  bare-tick parser fix: phase 1's very first channel select re-emitted user
  2's empty context over the freshly-warmed cache.
- **The working on-demand primitive:** open a throwaway listen-only
  connection, parse the authoritative `/text` from its connect dump, close —
  `EosClient.read_console_active_cue()`. Verified live: reads the desk's cue
  while parked, reads None while out, and confirms restoration after a
  diagnostic walk-back.
- **Meta-lesson (2026-07-09):** a probe must replicate the *consumer's exact
  sequence* (here: connect to an already-parked console, then speak as the
  dedicated user), and tests of console behavior must replay *captured
  traffic verbatim* — a crafted test and a fake that encode the developer's
  model just re-verify the assumption, not the console. Both the unit test
  and the FakeEosServer now model the captured emissions, including the
  per-user re-emission.

### Tracking edits over OSC (verified live)
- Moves track forward: recorded cue 1 = chans 10–13 Full; cue 2 = move chan 10
  → 30; chans 11–13 **track** at Full into cue 2. Confirmed live.
- **Block:** `Cue X Block #` sets the block flag (toggles; flag 'B' on readback).
- **Update:** `Update Cue X #` pushes the active manual state into cue X. In
  Track mode the change **tracks forward** (verified: changed cue 1 ch5→50, cue
  2 read 50 live). `Track` and `Trace` are accepted typed keywords (`Update Cue
  X Track #` / `Update Cue X Trace #`).
- **Cue Only — SOLVED (2026-06-18).** NOT a typed keyword (`Update Cue X
  Cue_Only #` → Syntax Error, re-confirmed). It's the **`cueonly` KEY** pressed
  while the command line is open: send `Update Cue X ` (no Enter), press
  `/eos/key/cueonly` (the command line then reads `… Update Cue X CueOnly`),
  then Enter. Verified by BOTH the `/eos/out/cmd` echo AND the effect — changed
  cue 1 ch5→50: cue 1 read 50 (landed) and cue 2 read 100 (did NOT track) =
  exactly Cue Only. The KEY name is **`cueonly`**, not `cue_only` (the latter
  appends nothing — silent no-op). Probes: `scripts/probe_update_scope.py`,
  `scripts/probe_cue_only.py`.
  - **Must use the CONSOLE command line, not a per-user one (fixed 2026-06-19).**
    The `cueonly` key is bound to the **console user** (see the Phase 14
    softkey note), so it appends to the **console** command line. The partial
    `Update Cue X ` must therefore go to `/eos/newcmd` and you must read
    `/eos/out/cmd` — NOT the per-user `/eos/user/<n>/newcmd` + `/eos/out/user/
    <n>/cmd`. Building the partial on the per-user line leaves the key nothing
    to modify, so the command line stays empty and (without a guard) the update
    silently TRACKS. `update_cue` sends the cue_only partial on the console line,
    polls `/eos/out/cmd` until `CueOnly` appears (the key is a TOGGLE — press
    ONCE, never re-press), and aborts before Enter if it never does. track/trace
    stay fully user-isolated (plain keyword commands).

> **Codified rule:** assert an OSC limit only with receipts (docs/staff/live
> test), and keep genuinely-unknown things labeled "haven't confirmed." See
> the standing rule in `.claude/skills/eos-mcp-dev/SKILL.md`.

## Overwrite confirms: Record / Copy_To onto an EXISTING target silently no-op with a single `#`

Found by code review, confirmed live (2026-06-11, `scripts/probe_record_confirm.py`,
`probe_confirm_extras.py`, `probe_confirm_round3.py`). The delete-confirm
rule (double `#` in ONE command) applies to **every** overwrite-prompting
write, not just Delete:

- **`Record Cue <l>/<n> #` onto an existing cue** → echo shows
  `Record Cue 99 / 1  Please Confirm`, the record never commits — and the
  follow-up `Label`/`Time` commands DO land, **mutating the stale cue** (it
  looks updated while containing the old look). `Record Cue <l>/<n> # #`
  commits the overwrite and is harmless on a fresh number. Same for
  **`Record Sub <n>`** and **`Effect <a> Copy_To Effect <b>`**.
- **`Cue <a>/<x> Copy_To Cue <b>/<y> #` onto an occupied destination** →
  `Please Confirm`, nothing copies — fatal on the promote path, which would
  report success while the show kept the old cue. `# #` fixes it.
- `newcmd(verify=True)` does NOT catch this: a confirm prompt is not an
  "Error" echo.
- **A `Label` clause poisons the confirm:** in `Record Sub 90 Label X # #`
  the first `#` becomes literal label TEXT ("X #") and the prompt stays
  pending. Label-entry mode treats everything up to the FINAL `#` as text —
  which also means a literal `#` *inside* a terminal label is safe
  (`Cue 1 Label Look #2 #` stores "Look #2", verified). Rule: **Label is
  always its own terminal command, never combined with Record/confirms.**
  (`Sub <n> Label <text> #` works as a standalone label command.)
- **Down-only cue time works:** `Cue <l>/<n> Time Down 4 #` sets the down
  time and leaves up untouched (echo `Down Time 0:04`, readback confirmed).
- **An unpatched slot replies to `/eos/get/patch/<c>/<p>`** with a bare
  no-args `/eos/out/get/patch/<c>/<p>` message — so total silence on a get
  means the reply was LOST, never "slot empty" (loader now raises).
- ~~Unconfirmed observation~~ **CONFIRMED + FIXED (Phase 14, 2026-06-12):**
  on 3.3.8 the DIRECT patch-get sub-chunks (`notes`, `augment3d/position`,
  `augment3d/beam`) arrive WITHOUT the `/list/<i>/<n>` address suffix, while
  INDEX gets carry it — the parser now accepts both forms (see the OSC users
  section below for the verified readback).

## OSC users: per-user command lines, echoes, and display contexts (verified 2026-06-12)

Phase 14 probes (`scripts/probe_user_isolation.py`, `probe_user_softkeys.py`,
`probe_user_neg1.py`), all live on Nomad 3.3.8:

- **`/eos/user/<n>/newcmd` runs the command on user <n>'s OWN command line**,
  isolated from the console user's. Echo arrives on BOTH
  `/eos/out/user/<n>/cmd` (per-user) and `/eos/out/cmd`. Correlating verify
  on the per-user address makes it immune to operator keystrokes and other
  users' echoes.
- **The OSC user is STICKY per connection**: after one `/eos/user/2/...`
  message, subsequent UN-prefixed `/eos/newcmd`/`/eos/key` traffic also runs
  as user 2. Never mix prefixed and un-prefixed addressing and assume the
  un-prefixed form is "the default user".
- **Display context is per-user**: `/eos/user/2/key/blind` puts USER 2 in
  Blind; the console user's screen stays put. So the MCP's go-Live/Patch
  navigation doesn't move the operator's display.
- **Implicit output follows the OSC user's selection**: selecting a channel
  via user 2 streams `/eos/out/active/chan` etc. — readback works from a
  background user.
- **Record from Blind ERRORS on 3.3.8** (`Record \r - Error: Syntax Error`)
  rather than silently no-oping as observed earlier. Either way: keep
  go_live() before record/set paths (on OUR user).
- **Eos can silently REINTERPRET an unknown keyword as a different valid
  command**: `Frobnicate 12 #` produced NO error and executed as `Chan 12 #`
  (selected channel 12!). An "Error"-substring echo check cannot catch this;
  the echo TEXT not containing the sent keyword is the only tell.
  `EosClient.newcmd(verify=True)` now also raises when the echo's command
  text doesn't start with the sent command's first keyword (underscores
  normalized; `At` echoes as `@`).
- **Softkey labels/presses are bound to the CONSOLE USER's visible display**:
  a background user's create-type prompt streams NO `/eos/out/softkey`
  labels. **`/eos/user/-1` is the documented console-user alias and works** —
  raising the prompt as user -1 makes the `{StepBased}` softkey visible and
  pressable. The step-effect create path uses this deliberately (the one
  operation that briefly drives the operator's screen).
- **Command echoes can arrive LATE** — observed live: an echo landing
  hundreds of ms after its command, inside the NEXT command's verify window.
  Any echo-based verification must therefore CLASSIFY echoes (ours / stale /
  display-state) rather than trust the first one; `newcmd(verify=True)` does
  this since Phase 14 (recent-command matching + suspicion held until the
  genuine echo or a deadline). Classification granularity is the command's
  first keyword.
- The direct patch get (`/eos/get/patch/<c>/<p>`) sub-chunk format fix was
  verified end-to-end: `Chan 10 Position 2 / 3 / 8 #` in Patch, then
  `query_patch` returns position x=2, y=3, z=8.

## Patch and live level are ORTHOGONAL (verified 2026-06-13)

Owner found the skill confused after unpatching a channel that sat at 75%.
Measured live (`scripts/probe_patch_vs_level.py`), for channel 62 across
states:

| state | `/eos/get/patch/62/1` | `/eos/out/active/chan` |
|---|---|---|
| patched (Mac Aura @450) + 75% | full fixture reply | `62 [75] Martin Mac_Aura_Standard @ 450` |
| **unpatched** but still 75% | **bare empty** (no args) | `62 [75]` (level UNCHANGED) |
| after `Chan 62 At Out` | bare empty | `62 [0]` |
| after `Delete Chan 62` | bare empty | `62` (gone from channel list) |

- **Unpatch removes the FIXTURE, not the LEVEL.** A channel keeps its level
  after unpatch (it just controls nothing). To fully clear: unpatch + `At
  Out`, or `Delete Chan N`. `unpatch_fixture` now reads BOTH back and warns
  on a residual level; `release_level=true` Outs them in the same step.
- **An empty/unpatched slot replies with a single BARE
  `/eos/out/get/patch/<c>/<p>` (no args)** — same as a never-patched
  channel. Because `get_patch` waits for 4 chunks, an empty slot makes it
  wait the full per-index timeout, and that lone bare reply is occasionally
  dropped on a busy console → the silence-guard raised inside the unpatch
  readback (the mechanical half of the owner's bug). `get_patch` now retries
  the zero-reply case before raising.
- Read PATCH with `query_patch`/`get_patch`; read LEVEL with
  `inspect_channels`/`active/chan`. They are different questions — a tool or
  skill that conflates them will "fail to remove" a level it was never
  looking at.

## Record (and channel sets) require LIVE — not Blind

Cost real debugging in Phase 8. **`Record Cue` only captures when the
console is in the Live display.** If the user (or a prior tool) left the
console in Blind or a cue-list/spreadsheet view, `Record Cue 99 / 1 #`
returns silently and records **nothing** — `/eos/get/cue/99/count` stays
0, with no error.

Proven with `scripts/probe_record_display.py`: record from Blind → count
0; press Live, record → count 1.

Likewise, a command-line channel set (`Chan X At 100 #`) from Blind edits
the *blind* target, not the live rig, so a subsequent Record sees nothing.

**Fix (in code):** `EosClient.go_live()` presses `/eos/key/live`
(press+release) and is called at the start of every live-control path —
`apply_channel_set` (so `set_channels` lands on the live rig) and
`Sandbox.record_current` (so Record captures it). `go_live()` is
idempotent; pressing Live while already in Live is harmless. Verified live
with `scripts/probe_record_autolive.py`: forcing Blind, then using the
fixed path, records successfully (count → 1).

## Cue count reads can time out — never treat that as "0 cues"

`/eos/get/cue/<list>/count` replies with `0` for a genuinely empty list, so a
**timeout means the read failed, not that the list is empty.** The Sandbox
originally returned 0 on timeout; under OSC load (right after a scene's
blackout + many channel sets) the count reply was sometimes slow, the read
"returned 0", and `next_cue_number` then picked cue 1 and **silently
overwrote** the previously recorded sandbox cue. This bit a real
multi-scene session.

Fix: `Sandbox.count()` retries (3× / 2s) and **raises**
`EosQueryTimeoutError` on persistent failure instead of reporting a false 0.
A real empty list still returns 0 (it's an actual reply). Net effect: cues
append reliably, and a genuine comms failure errors loudly rather than
destroying work.

## Effects: built-in library + apply/record over OSC (works)

For chases/rainbows/movement, the right primitive is an **Effect**, and it's
fully drivable over OSC (verified live, Eos 3.3.8):

- The console ships a **built-in effect library, numbers 901–918**: focus
  moves (901 Circle … 909 Ballyhoo), color (910 Color Smooth, 911 Color Fade,
  912 Color Step, 913 Bump Color, 914 Hue-Sat Fade, **917 Rainbow RGB**, 918
  Rainbow CMY), intensity ramps (915/916). Query them with
  `/eos/get/fx/count` + `/eos/get/fx/index/<i>` → args
  `[idx, uid, label, type, entry, exit, duration, scale]`.
- **Apply:** `<selection> Effect <n> #` starts the effect running on the
  channels. **Record** a cue while it runs and the cue's **fx chunk stores the
  effect number** (`/eos/out/get/cue/<l>/<n>/0/fx/list/0/3` → `[idx, uid,
  917]`); **firing the cue replays the effect** (confirmed: hue cycled).
- **Type field ≠ parameter driven.** The `type` is the shape category
  (Focus/Linear/Color/Step); e.g. "Rainbow RGB" is type *Linear* but drives
  color. We keep a static map (`eos_effect.BUILTIN_EFFECTS`) of 901–918 →
  color/focus/intensity so the tools can warn when an effect is aimed at
  fixtures that can't render it.
- **Seeding NEW effects over OSC DOES work** (re-tested — the earlier "no" was
  a malformed attempt). Two paths, both verified live:
  - **Copy** any effect (built-in or custom) to a new number from Live:
    `Effect <src> Copy_To Effect <dst> #` (count went 18→19; the copy is a
    full editable duplicate). Best "get started" — start from a working
    rainbow/circle.
  - **Create a blank typed effect** in the **Effects display** (open with
    `/eos/key/effect` ×2): `Effect <n> Type <Type> #`. Verified keyword→type:
    `Absolute`→Absolute, `Linear`→Linear, `Focus`→Focus, `Color`→Color.
    `Step`/`Step_Based`/`Relative` all fall back to **Linear** — step-based
    effects need the `{Step Based}` softkey (UI-only), so copy a built-in for
    those.
**Editing effects over OSC also works** (re-tested — "edit is UI-only" was
also wrong). In the Effects display, with the effect selected:
- **Properties (verified):** `Effect <n> Scale <%> #` (size, confirmed
  100→200 on readback), `Rate <%>`, `Time <sec>` (cycle time — keyword is
  `Time`, NOT `Cycle_Time`), `Duration <n>` (confirmed Infinite→Dur 10),
  `Label`. Attributes `Bounce`/`Build`/`Positive`/`Negative` accepted;
  `Reverse`/`Parallel`/`Random` error (different keyword/softkey).
- **Relative content:** `Effect <n> Parameters Pan #`, `Pan Tilt #` add
  parameters.
- **Absolute content:** `Effect <n> Action <i> <param> <value> #` sets an
  action (e.g. `Action 1 Red 100 #`; `Action 1 Color_Palette 1 #` works when
  the palette exists). Build a color chase by stepping actions through colors.
- **Step-based effects ARE creatable over OSC via the SOFTKEY** (re-tested —
  this was also wrong). The `Type Step` *keyword* falls back to Linear, but at
  the create-type prompt (`Effect <n> #` in the Effects display) Eos shows
  softkeys `StepBased / Absolute / Focus / Linear / Color`; pressing the
  StepBased softkey (`/eos/softkey/<i>`, found by matching the label) sets the
  type to StepBased (confirmed on readback). Softkey press format:
  `/eos/softkey/<1-12>` with 1.0/0.0; key-by-name is `/eos/key/<name>` with
  underscores for spaces (per ETC's OSC Dictionary). The `create_effect` tool
  uses this for `effect_type="step"`. Only filling step *content* (per-step
  On/Off states + channels via `{Step}`/`{On State}` softkeys) remains
  fiddly enough to leave to the console UI.
- **Custom color chase verified:** an Absolute effect with actions set over
  OSC (`Effect N Action 1 Red 100 Green 0 Blue 0 #`, Action 2 green, Action 3
  blue) runs as a real color chase when applied — buildable entirely over OSC.

Exposed as `create_effect` (copy/typed) + `edit_effect` (scale/rate/time/
duration/label/attributes + an editor_commands escape hatch for
parameters/actions). ETC's "Common Effects and How to Program Them" page
documents the remaining UI recipes (step effects).

## Cue follow time is arg 20; Go_To_Cue engages the follow chain

Diagnosing a "rainbow chase" that wouldn't sequence (it turned out to be a
dropped connection, but the cue mechanics are worth recording):

- The cue base chunk has **31 args** (`.../cue/<list>/<num>/0/list/0/31`).
  Verified live by recording a cue with a known follow: **arg 20 = follow
  time (ms)**, arg 3 = up duration, arg 5 = down duration, arg 19 = link,
  arg 21 = hang, arg 23 = loop. `-1` means default/none. `parse_cue_messages`
  now reads arg 20 into `Cue.follow`.
- **`Go_To_Cue <list>/<n>` DOES engage follows.** Firing the first cue made it
  active and the next cue (with a follow time) go **pending**, then advance —
  so a chase built as cues with follow times auto-sequences from a single
  Go_To_Cue, *as long as the connection is alive*. The earlier "won't run"
  was the OSC link dropping so the fire never reached the board.

### Building cue forms over OSC + the block flag (arg 17) — verified 2026-06-18

`scripts/setup_phase16b.py` builds the six cue forms 16b's ASCII parser handles,
all over OSC, then reads the base chunk back. Verified live (Eos 3.3.8):

- **Record:** `Record Cue <l>/<n> Label <L> # #` (the `# #` confirms over an
  existing target — see overwrite-confirm note above).
- **Custom times:** `Cue <l>/<n> Time <up> / <down> #` sets arg 3 / arg 5;
  `Cue <l>/<n> Delay <d> #` sets **both** arg 4 (up delay) AND arg 6 (down
  delay) to `<d>` — there's no separate up/down split via a bare `Delay`.
- **Block:** `Cue <l>/<n> Block #` → the base chunk's **arg 17 becomes the
  string `'B'`** (empty `''` when not blocked). This was the one cue-flag arg
  not previously mapped; arg 20 follow / arg 21 hang / arg 19 link / arg 23
  loop were already known.
- **Follow / Hang:** `Cue <l>/<n> Follow <s> #` → arg 20 (ms); `Hang <s> #` →
  arg 21 (ms). Distinct, as the parser expects.
- **Default time:** a plain `Record` with no `Time` leaves arg 3 = `-1` (the
  console default), which exports with the use-default flag the 16b parser maps
  to `None`. (Cue levels / `$$ChanMove`-vs-`Chan` are NOT in the live base
  chunk — they only appear in the ASCII export, so the move/tracked form is
  export-verified, not OSC-verified.)

### Per-category cue timing + cue attributes (Phase 18 — verified 2026-07-09)

Probes `scripts/probe_phase18{,b,c}` mapped every attribute by mutating ONE
attribute at a time and diffing the full 31-arg base chunk (Nomad 3.3.8):

- **Per-category timing keywords work as cue property edits** and land at:
  Intensity Time → arg 3 (== the up time) / Intensity **Delay → arg 4 ONLY**
  (the up delay; a bare whole-cue `Delay d` sets both 4 AND 6); Focus → 7/8;
  Color → 9/10; Beam → 11/12. Times are ms in the GET reply.
- **A bare `<Cat> Time #` (no value) RESETS that category** to the cue
  default (readback returns to the default value).
- **Record-with-attribute works inline**: `Record Cue 99/3 Color Delay 8 # #`
  records AND sets arg 10 = 8000 in one command.
- **AllFade is a TOGGLE** (arg 22 flips True/False on each press) — setters
  must read the current flag and press only when it differs, then verify.
- **Scene text → arg 28, Notes text → arg 27** (`Cue N Scene <text> #` /
  `Notes <text> #`). Spaces are stored verbatim; both are terminal clauses
  (same swallow rule as Label — always their own command).
- **Link**: `Cue 99/1 Link Cue 99/2 #` → arg 19 = the target cue number.
  **Loop**: `Loop 3 #` → arg 23. (Cross-list link representation unverified.)
- **Discrete per-channel timing**: `Chan 11 Color Time 4 Delay 3 #` is
  ACCEPTED on the manual values and stored per channel when the look is
  recorded — it does NOT appear in the cue base chunk (not readable over
  OSC). Verified OBSERVABLY instead (scripts/smoke_phase18): a cue recorded
  with color delay 3 / time 6 fired from a different color shows the color
  wheels still MOVING in the 3–9s window while intensity (up 0) has snapped,
  landing on the target color.

### ASCII cue export: where moves, the full state, and FLAGS actually live (corrected 2026-06-18)

Hard-won from the 16b manual gate — three things the crafted unit tests got
wrong, all caught only by exporting a real rig and reading it back:

1. **`Chan` carries the FULL level state, not just tracked-only channels.** Eos
   writes every channel at its level in `Chan` AND flags the subset that changed
   in `$$ChanMove`, so a moved channel appears in BOTH. The parser must reconcile
   to one level per channel (move authoritative) — appending both duplicates the
   channel and the tracked copy shadows the move. (`_merge_cue_levels`.)
2. **Block / assert / null / release flags live on `$$Param`, NEVER on
   `Chan`/`$$ChanMove`.** Format: `$$Param <chan> <param>@<flag><value>` (param
   1 = intensity). Verified live: a tracked channel blocked in a cue exports
   `$$Param <chan> 1@b<level>`; asserted exports `1@a<level>`. The `Chan` level
   stays unflagged. The USITT banner's `1@b127` examples are *parameter* entries
   (param 1 = intensity), which the original 16b read as channel-level prefixes —
   wrong record. Flags: `b`/`c` = blocked/auto-blocked (keep level), `a`/`n`/
   `r`/`k` = asserted/nulled/released/block+assert ("not a move — level ignored"
   → drop). (`_apply_cue_params`.)
3. **You can only block a TRACKING channel.** `Cue X Block` (whole cue) exports a
   cue-level `$$Block` record, not per-channel flags. A per-channel block needs
   `Chan N Block` on a channel that is *tracking* — blocking one that already has
   a hard move is a silent no-op (rule 4: the command echo-verified fine but
   produced no `b`). `Assert` is a valid channel command; **`Null`/`Release` are
   NOT** (Syntax Error on 3.3.8) — those states arise from other operations, so
   they're banner-documented + unit-tested, not reproducible on demand.

## Connection resilience (our code, but learned the hard way)

A dropped board link (network blip / OSC restart / Eos reload) used to go
unnoticed: `send` kept "succeeding" into a dead socket, so tools reported
cues fired that never happened. `EosClient` now tracks real liveness (the
receive loop flips it on any drop), and every `send`/`query`/`ping` funnels
through `ensure_connected()`, which transparently reconnects with backoff and
re-subscribes. If the board is truly unreachable, operations now **raise**
rather than fake success. `fire_sandbox_cue` additionally pings after sending
so `verified: true` means the link was confirmed live.

## Blacking out the rig: Go_To_Cue Out (not At Out)

For the scene tool we need a clean black slate before applying a look so the
recorded sandbox cue contains only that scene. Verified live (reading
`/eos/out/active/chan` levels):

- **`Go_To_Cue Out Time 0 #` works** — takes every channel to 0 instantly.
  It's playback navigation, so it records nothing on the show; safe to use
  before building a look.
- **`Chan 1 Thru 9999 At Out Time 0 #` does NOT clear** — channels set
  manually stayed at their level. Don't rely on a giant `At Out` range.

## Reading live color back: /eos/out/color/hs

Confirming a color actually landed was fiddly. Findings:

- **`/eos/out/active/wheel/<n>`** streams a parameter's value, but **only on
  a value *change*, not on mere re-selection** of an already-set channel.
  Selecting a channel that already holds its values streams `active/chan`
  (intensity) but no wheels — which is why naive "select and read" returns
  empty color.
- On a color change, Eos streams **only the wheels that changed** (e.g. just
  `Red` and `Green`) **plus `/eos/out/color/hs [hue, sat]`** for the selected
  channel. That `color/hs` message is the cleanest color readback.
- **To read a fixture's color, force a change:** set a contrasting hue, then
  set the target hue and capture `/eos/out/color/hs`. Verified the scene's
  amber (`Hue 29.6`) read back as hue≈29.5 on the LED and ≈27.2 on the MAC
  Aura (its native engine maps slightly), and deep orange (`Hue 12`) as
  ≈11.8. See `scripts/probe_scene_color_readback.py`.
- A static, already-set look (e.g. a fired cue) can't be color-read without
  disturbing it; verify intensity via `active/chan` and trust the
  set-time color confirmation.

## Cue hygiene: Record_Only, Sneak, Mark (Phase 19 — verified live, Nomad 3.3.8)

Probes: `scripts/probe_phase19.py` (keywords, Mark arg map, Sneak forms),
`probe_phase19b.py` (Record_Only manual-only capture, deconfounded from
tracking), `probe_phase19c.py` + `probe_phase19d.py` (cross-user manual +
submaster bleed, settled reads).

- **`Record_Only Cue <l>/<n> # #` is a real keyword for cues** (as for
  presets, 16a) and carries the same `# #` overwrite-confirm. Semantics,
  verified by recording into a FRESH single-cue list and firing it in
  isolation (firing inside a populated list shows TRACKED state and proves
  nothing about the cue's contents — probe_phase19's first attempt made
  exactly that mistake):
  - captures **manual (red) data only**: a level sourced from cue playback
    was NOT captured; a level sourced from a submaster was NOT captured
    (chan reading a stable 0 in the fired Record_Only cue vs 60 in the
    plain-Record cue).
  - captures manual data **from ALL users** — a level set by a user-1
    client (the desk) landed in a Record_Only issued by user 2. So
    Record_Only does not fight the "desk changes are deliberate" rule; what
    it drops is *non-manual* (playback/sub) contributions.
  - plain `Record` captures the full stage including sub contributions
    (verified in the same run).
- **Sneak** — all four forms accepted and observed doing the right thing:
  `Chan <sel> Sneak #` (console default sneak time), `Chan <sel> Sneak <t> #`
  (timed; a 2s sneak read mid-fade at 16.7 on its way 50→0), bare `Sneak #` /
  `Sneak <t> #` (ALL manual data). Restore target is the **background**: the
  active cue's value when one is up (manual 20 over a cue's Full snapped back
  to 100), else out (fades to 0). The polite preview-restore — releases only
  manual control instead of `Go_To_Cue Out` nuking the whole stage.
- **Mark flag: cue GET base arg 16, and the keyword is a TOGGLE.**
  `Cue <l>/<n> Mark #` flips arg 16 `''` ↔ `'m'` (same hazard class as
  AllFade, arg 22: a blind press can invert intent — read, press only on
  mismatch, verify). The flag is readable, so tools can verify it.
- **Reference mark** `Cue <l>/<x> Mark Cue <l>/<y> #` is ACCEPTED in either
  operand order and sets the `'m'` flag on the SUBJECT cue (x); **the
  referenced target cue is not readable anywhere in either cue's GET chunks**
  — no arg changed on y. So a reference mark can be SET over OSC but its
  target cannot be verified on readback; we expose only the flag form.
- **Premark execution — ANSWERED 2026-07-16 by the owner at the desk**
  (Phase 19 manual test, step 4): under a real desk-driven **GO**, the marked
  sequence initially still crawled; after flipping **Setup > Show Settings >
  AutoMark** and re-running, the mover pre-positioned during the dark cue and
  the marked cue just faded up — **the premark executes under desk playback,
  gated by the AutoMark setting**. Remaining ambiguity (initial AutoMark
  state wasn't captured, and it's unreadable over OSC): whether the post-flip
  premark was driven by the stored `m` flag or by AutoMark itself. So the
  skill guidance stands unchanged: confirm the flag stored, tell the user the
  console decides execution, point at Setup > AutoMark if the crawl persists.
  Background (probes `probe_phase19{e,f,g,h,i,j}`, six scenarios on Nomad
  3.3.8): **no premark was ever observed under OSC-driven playback** — flag
  on the dark cue; flag on the intensity-up cue; the reference form; the
  dark cue explicitly OWNING the mover at stored zero; playback via
  `Go_To_Cue`, via the `/eos/cue/<l>/<n>/fire` address (the product's own
  path), and the textbook lit → dark → returns-moved sequence. In every run
  the mover crawled into position WITH its intensity fade, marked or not.
  The flag itself lands and reads back fine over OSC; execution needs the
  desk (and the right AutoMark state) — do not promise premark behavior from
  tools/skills beyond "the flag is stored".
- **HAZARD — `/eos/key/go_0` acts on the CONSOLE user's playback**, not the
  OSC user's (Phase 14: keys bind to the console user). Pressing GO from the
  MCP can fire whatever the desk operator has pending — the co-typing
  disaster in one key. Never drive GO remotely; use `Go_To_Cue`/the fire
  address, which stay in our context.
- **AutoMark**: no way found yet to read the Setup-level AutoMark state over
  OSC (not claiming impossible — haven't found it). Skill guidance tells the
  user to check Setup when marking questions come up.
- **Stability note:** during the Phase 19 work the console's OSC service
  went quiet four separate times (output stream silent → peer closed, or a
  fresh connect getting no ping reply; self-recovered in ~15-20 s every
  time). Seen mid-run under mover-heavy GET + wheel-sampling bursts AND on
  a connect issued right after a previous session closed. Not reproducible
  on demand (probe_phase19g ran the same sequence clean), so the trigger is
  unidentified — pace heavy query bursts, allow ~20 s before reconnecting
  after a close, and rely on the client's auto-reconnect. A no-ping-reply
  connect on an otherwise-fine console is THIS, not a config error: wait
  and retry before touching settings.
- **Side finding:** the whole-list range delete (`Delete Cue <l>/1 Thru
  <l>/9999 # #`) is a **Syntax Error when the list doesn't exist** — cleanup
  code that pre-deletes scratch lists must tolerate the rejection. (Also
  observed: the rejection's error text can echo the PREVIOUS command's error
  — correlate on acceptance, don't parse the text.)
- **Side finding:** `Sub <n> At Out #` releases with a FADE (readings decayed
  30.6 → 13.9 over ~1s) — settle before reading levels after dropping a sub.

## Multicell fixtures: cells are NOT parts (verified live 2026-08-01, real console)

First real multicell fixture encountered: a Showline
`SL_Bar_660_RGBW_8B_18_Grp_MC` (18-cell LED bar). Everything below was
verified on a real console with the owner watching the stage (`<N>` = the
bar's channel):

- **Cell-level control WORKS over `/eos/newcmd`:**
  `Chan <N> Cell 1 Thru 18 At 100 #` took all cells to full, and
  `Chan <N> Cell 1 Thru 18 Effect 917 #` ran a spatial rainbow chase along the
  bar (visually confirmed on stage).
- **The MASTER channel's `Intens` readback LIES at 0.** With every cell at
  full, `inspect_channels` / the live param stream report the master's
  intensity as **0** — do NOT conclude a multicell bar is dark from the
  master intensity. The master's COLOR params do mirror an effect's motion,
  so movement detection still works. (2026-08-02 refinement, reproduced on
  Nomad: the master `Intens` is an INDEPENDENT parameter — `Chan N At 80`
  sets it to a real 80 without touching stored cell levels; it simply does
  not reflect the bar's visible output.)
- **Cells are NOT patch parts.** `/eos/get/patch/<N>/2` returns not-found
  (part_count=1) — the parts API tells you nothing about cells. ~~No
  per-cell level readback found yet~~ — **DISPROVED 2026-08-02** (rule 5
  wins again): see "Per-cell readback FOUND" below.
- **Cells LATCH across cue playback** — cell *params* (not intensities) hold
  their last value rather than resetting when the next cue plays. A cue
  sequence that sweeps a look across bands must **explicitly write zeros to
  the previous step's cells** in each cue, or the earlier band stays lit.
- **`Record_Only` captures manual cell data** — hand-set cell levels count as
  manual (red) data and land in a Record_Only cue like any other manual set.

~~Tooling gap (backlog task #1): `set_channels` / `inspect_channels` are
one-level-per-channel and need cell awareness.~~ Shipped 2026-08-02 —
`set_channels(cells=)` + cell-aware `inspect_channels`.

### Per-cell readback FOUND (verified 2026-08-02, Nomad 3.3.8)

Probed for task #1 with `scripts/probe_multicell{,2,3}.py` against a
Showline SL Bar 660 (the venue's exact personality, which the Nomad
library resolves: `Type Showline SL_Bar_660_RGBW_8B_18_Grp_MC #`; cell 1
lives at master+6, 4 addresses per cell on this profile):

- **Selecting a cell streams THAT CELL's own values** on the implicit
  output: `Chan 96 Cell 3 #` → `/eos/out/active/wheel/*` (Intens, R, G,
  B, W, Hue, Sat) and `/eos/out/color/hs` all report cell 3. Distinct
  per-cell levels and colors read back exactly. `active/chan`'s text
  flips personality to the cell part — `96  [30] Fixture_Internal_Parts
  SL_Bar_660_RGBW_8B_18_Grp_Pixel @ 8615` vs the master's `96  [0]
  Showline SL_Bar_660_RGBW_8B_18_Grp_MC @ 8601` — a clean cell-vs-master
  discriminator. The scratch-select trick (`Chan 9997 #` first) forces a
  full wheel dump; otherwise the stream emits CHANGES only (silence
  between two cells means their values are equal — carry state forward).
- **A nonexistent cell is REJECTED**: `Cell 19`/`Cell 25` on the 18-cell
  bar AND `Cell 1` on any non-multicell channel (dimmer, mover) error
  with `Channel List is Empty` — so cell probing doubles as **multicell
  detection** and walking until rejection discovers the **cell count**.
- **`Cell 0` selects the MASTER**; **`Chan 96.3` is an alias** for
  `Chan 96 Cell 3` (the echo canonicalizes it — NOT a reinterpretation);
  `/eos/get/patch/96.3/1` ignores the decimal and returns the master.
- **The Cell clause spans multi-channel selections**: `Chan 96 + 97 Cell
  1 Thru 3 At 50 #` and `Chan 96 Thru 97 Cell 2 At 70 #` land on every
  bar (verified per-cell on each). **Hue/Saturation works on a cell
  selection** (`Chan 96 Cell 2 Hue 120 Saturation 100 #` → cell 2 green).
- **Fresh-patched cells home at Intens 100** with the master at 0 — a
  just-patched bar reads "cells full, master 0" before anything is set.
- Bonus fix while smoking: `patch_fixture`'s readback compared the
  underscored command-line name against the console's spaced name and
  reported a false `patched: False` for any multi-word model — the
  comparison now normalizes underscores.

## Real-console connection facts (2026-08-01)

- **The working OSC transport to the real console was TCP port 3032** (OSC
  1.0 length-prefix framing) — the same port Eos's native protocol holds.
  Our Nomad default of 9000 is a *configured RX port*, not a universal
  constant: on a venue console you may not get to pick, and 3032 answered.
- **A desk quoting "OSC port 8000" means the UDP RX port.** The Show
  Control settings show UDP ports prominently; they are irrelevant to our
  TCP link. Don't chase 8000 over TCP.
- **Loading a show file can DROP OSC TX** — Show Control settings ride in
  the show file (same class of trap as the import reset above, now
  confirmed on a real console mid-session). Symptom: **TCP connects fine
  but ping gets no reply in either framing** — looks exactly like a framing
  bug in our code, and isn't. Fix at the desk: Setup > System > Show
  Control > OSC, re-enable TX. A dead-quiet console that still accepts TCP
  is THIS (or the transient OSC-service drop noted under Phase 19) before
  it is a code problem.

## Magic sheets over OSC: count/uid/label only — geometry comes from the XML export (verified 2026-08-01)

Probed 2026-08-01 on a real console carrying a real, populated sheet:
`scripts/probe_magic_sheet.py` tried the count/index/direct/object/content
address forms; the console answers **only count, uid, and label**. No item,
target, or geometry data is served over OSC. (Labeled per rule 5: no way
FOUND yet — but the export path below makes further probing moot.)

**Sheet CREATE/LABEL/DELETE work over OSC** (probed 2026-08-02 on Nomad
3.3.8, `probe_magic_sheet_create.py` — rule 5 narrows another "UI-only"):
`Magic_Sheet 95 #` creates the sheet (count 0→1 + a `/eos/out/notify/ms`
push), `Magic_Sheet 95 Label X #` labels it, `Delete Magic_Sheet 95 # #`
deletes (usual double-`#` confirm). **Item placement stays unfound**
(`probe_magic_sheet_items.py`): `Magic_Sheet N Group/Object/Item/
Rectangle ...` all Syntax Error, and the GET family still serves only
count/uid/label afterward — so DRAWING and the XML EXPORT remain the two
genuinely manual steps of a fixture capture; setup scripts automate
everything else.

**The magic sheet XML export carries everything** (Browser export; the file
is UTF-16 ETC XML):

- `ITEM` elements with `TARGETTYPE=3` are **group targets** — including
  decimal sub-groups (91.21, 93.31, …). Map items to areas **by GROUP
  NUMBER, not label** — labels get renumbered/renamed; group numbers and
  UIDs persist.
- Shapes carry `POSX`/`POSY`/`ROT` on the item and `RECT`/`POLY` in
  `ITEMDATA` (Qt convention: y grows downward, positive rotation is
  clockwise).
- Several shapes can target one group (stage zone + legend chip + label
  text). The real stage zone is the **LARGEST shape by area**
  (largest-shape-per-group beats first-shape); legend chips are tiny
  sidebar shapes to exclude.

`scripts/parse_magic_sheet.py` (session artifact, productization = backlog
task #3) converts the export into area-map geometry (normalized polygon +
bbox per area). **Venue exports and finished maps are the theater's data
and stay OUT of the repo** (owner directive 2026-08-01) — they live under
`~/.eos-mcp/`; `docs/venue-setup.md` guides a new theater through
producing its own. Task #3's parser tests need an export captured from a
purpose-built magic sheet on the disposable Nomad rig (rule 3), never a
real venue's.

## Decimal (sub-)group numbers are real console targets (verified 2026-08-01)

On a real console, `group_count` exceeded what our loader returned by over
a hundred entries — every missing one a **decimal group**. Consoles use
them as sub-selections of a parent group (e.g. sections of an LED bar,
quadrants of an acting area), and they are not cosmetic: a command of the
form `Group 93.31 + Group 93.32 At 85 #` (arbitrary example numbers) drove
exactly those cells live, so they're real spatial handles.

**The failure INVERTS rather than truncating** (insight from PR #27, the
same fix found independently by wesbedsworth): a channel that lives only
in decimal groups doesn't just make `list_groups` shorter — it reports as
belonging to **no group at all**, so any grouping/coverage audit
over-reports "orphaned" fixtures and the fault reads as a show-file
problem, not a loader bug. Confidently wrong beats visibly incomplete for
hiding.

RESOLVED (task #5, probe `scripts/probe_decimal_groups.py` on Nomad 3.3.8):
- Decimal groups are **creatable over OSC** (`Chan 1 Record Group 97.1 #`)
  and labelable; delete takes the usual `# #` confirm.
- The **index enumeration serves them normally** — the reply address
  carries the decimal verbatim (`/eos/out/get/group/97.31/list/0/3`), same
  2-chunk shape (base + channels) as integer groups. Direct
  `/eos/get/group/97.31` works too (idx arg = -1 in the direct form).
- The bug was ours: `_GROUP_ADDR` matched integer numbers only, so decimal
  chunks were collected and then silently dropped at parse. Fixed — group
  numbers now parse from the address as float (same rule as cues: the args
  are typed int-or-float, the address is authoritative; same trailing-zero
  caveat, "97.10" ≡ 97.1). Verbatim capture:
  `tests/fixtures/decimal_groups_capture.json`.
- Independently live-verified on a SECOND rig (PR #27's verification run,
  wesbedsworth, real show template on Nomad): loader 147/147 vs console;
  the old count was EXACTLY the integer-numbered subset (closing the
  diagnosis loop — not a partial/timing read); the reply-address form
  confirmed over live OSC; and **two-decimal precision is real** — a group
  `4.11` read back distinct from `4.1`, so any one-decimal rounding would
  silently merge real groups.

## Displays and tabs over OSC (verified 2026-08-02, Nomad 3.3.8)

Probed for the key/display tool (backlog task #4) with
`scripts/probe_key_display{,2,3,4,5}.py`. Round 1 accidentally ran as the
CONSOLE user (EosClient defaults `user=None`; only the MCP server passes
the dedicated user) — a live reminder that probes must construct the
client exactly like the consumer does.

- **Display-state READBACK exists, but only on CHANGE**: when a user's
  command-line display changes, the new prefix echoes on that user's cmd
  address (`/eos/out/user/<n>/cmd`, mirrored on `/eos/out/cmd`):
  `LIVE: `, `BLIND: `, `Patch Channel: ` (Patch opens on the SECOND
  `patch` key press; the first only puts the keyword on the line). An
  **idempotent press echoes NOTHING**, `clear_cmdline` on an empty line
  elicits nothing, and no passive "which display am I in" query has been
  found yet — so "no echo" must be reported as "no change observed",
  never success or failure. `EosClient.set_display()` encodes this
  tri-state.
- **Display context is per-user** (re-confirmed): user 2's live/blind/
  patch keys never move the console user's line, and `/eos/user/-1/key/
  live|blind` moves the DESK's (observable on the un-prefixed
  `/eos/out/cmd`). "No command-line way back to Live" stands — `[Live]`
  is a key, not a keyword.
- **`Tab` is NOT a command-line keyword**: `Tab 12 #` is silently
  REINTERPRETED as `Chan 12 #` (no error; channel 12 selected). Worse,
  this evaded `newcmd(verify=True)`: the reinterpreted echo's first
  keyword (`Chan`) collided with a RECENTLY sent legitimate command, so
  the classifier skipped it as a stale echo. **Verify blind spot on
  record**: reinterpretation into a recently-used first keyword is
  undetectable at the current classification granularity.
- **Opening a tab = the held-[Tab] gesture**: hold `/eos/key/tab` at 1.0,
  tap the digit keys, release at 0.0. **Tab focus lands on the CONSOLE's
  visible screen regardless of which OSC user sends the gesture**
  (verified from user 2 AND user -1; the sender's own command-line
  context does not change) — tabs belong to the physical display, like
  softkeys. Only tabs with a command-line mode announce themselves
  (tab 12 → `Patch Channel: ` on the console user's line); tab 27 (color
  picker) emits NOTHING — the human at the desk is the only sensor.
  Tab-close and decimal tab instances (Tab 1.2): no OSC form found yet.
- **`/eos/out/event/state` follows the LAST-ACTING user's display**
  (1 = Live, 0 = Blind/Patch), re-emitted with the `/eos/out/user [n]`
  context switch whenever a different user acts. Same for the softkey
  stream. Neither is a reliable read of any FIXED user's state — the
  per-user cmd prefix is.
- Round 3's held-tab test initially "passed" for user 2 because the
  label-gate treated verify SILENCE as success — a probe-design trap:
  a gate must demand a positive echo (accepted or rejected) before
  concluding anything.

## Useful diagnostic scripts

- `scripts/probe_record_confirm.py` — proves Record/Copy_To onto an existing
  cue stall at "Please Confirm" with a single `#` (and that `# #` fixes it,
  fresh targets unaffected).
- `scripts/probe_confirm_extras.py` — same for Record Sub; proves the
  down-only `Time Down <n>` syntax; shows the inline-Label-eats-`#` quirk.
- `scripts/probe_confirm_round3.py` — effect Copy_To confirm class; the
  sub record/label split; literal `#` inside a terminal label is safe.
- `scripts/probe_get_unpatched.py` — an unpatched slot replies with a bare
  no-args message (so a silent get = lost reply, not "empty").
- `scripts/probe_multicell.py` … `probe_multicell3.py` — per-cell readback
  via selection implicit-output (disproving "no per-cell readback"), the
  Channel-List-is-Empty rejection as detection/count discovery, cell 0 =
  master, decimal alias, multi-channel Cell clauses, Hue/Sat on cells.
  Verbatim captures in `tests/fixtures/multicell_capture*.json`.
- `scripts/probe_key_display.py` … `probe_key_display5.py` — the display/
  tab surface: per-user display prefixes on the cmd echo (change-only),
  `Tab N #` reinterpreted as `Chan N #`, held-[Tab]+digits opening tabs on
  the console's visible screen regardless of sender, tab-27 OSC silence,
  user -1 desk navigation. (Round 1 ran as the console user by accident —
  kept as a worked example of the replicate-the-consumer rule.)

- `scripts/argdump_palettes.py` — dump raw `/eos/get/fp|ip/*` replies to
  verify field offsets against the live console.
- `scripts/setup_phase5_palettes.py` — record area-named focus/color
  palettes on the movers.
- `scripts/smoke_phase5.py` — load palettes live and resolve areas via
  inference.
- `scripts/probe_record_display.py` — proves Record needs Live (Blind →
  count 0, Live → count 1).
- `scripts/probe_record_autolive.py` — proves the `go_live()` fix: from
  Blind, the fixed record/set paths still record successfully.
- `scripts/probe_clear_live.py` — proves `Go_To_Cue Out` blacks out the rig
  while `At Out` over a big range does not.
- `scripts/probe_scene_color_readback.py` — reads `/eos/out/color/hs` to
  confirm a scene's colors land on the fixtures.
- `scripts/smoke_phase9.py` — drives the real `create_scene_in_sandbox` tool
  end-to-end against live Nomad ("sunset in E3").

## Pitfalls from external research (ETC docs + community, 2026-06-11) — NOT yet locally verified

Sourced from ETC's official docs, KB, and community staff answers during the
2026-06-11 feature-gap research. **Each is a hypothesis to confirm on our own
console before building on it** (rule 5 cuts both ways) — but they're exactly
the kind of trap that costs a day, so they're recorded now with sources.

### Command line & users
- **`/eos/cmd` and `/eos/newcmd` are heavyweight and lossy under load** — ETC
  community experts describe them as modeled on a human typing; replies drop
  even at 250 ms pacing on a busy console. Likely explains our historical
  count-read timeouts under OSC load. Mitigations: pace commands, or use the
  direct `/eos/chan/<n>/...`-style addresses for hot paths (they bypass the
  command line). https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family-show-control-support-midi-smpte-osc-rtc-etc/40956/osc---subscribe-not-working-reliably
- **Default-user OSC shares the operator's command line** — our commands can
  wipe what a human is typing at the desk, and vice versa. Use a dedicated
  OSC user (`/eos/user/<n>/newcmd`, n ≥ 2; user 0 collides with background
  macros). Per-user echo exists: `/eos/out/user/<n>/cmd` — which would also
  fix our verify-echo correlation race. 3.x adds `/eos/user/auto`.
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/40080/osc-input-blocks-resets-command-line
- **Sticky key state:** every `/eos/key/<name>` press (1.0) needs its release
  (0.0); an unreleased modifier makes later, unrelated commands fail
  erratically. https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/54951/potential-bug-osc-fire-macro-erratic
- **`/eos/addr/<n> = <level>` PARKS the address by design** — it is not a
  transient level set. Don't reach for it casually. (Official OSC dictionary.)
- **`/eos/cue/<n>/fire` without a list assumes list 1**, silently no-ops if
  list 1 doesn't exist — always address the list explicitly.
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/61317/osc-inputs---use-arguments-to-fire-cues-within-specific-cue-list
- **`/eos/reset`** resets persistent OSC state (user, switches) and re-sends
  ALL implicit output — useful recover-from-unknown-state tool; expect the
  burst. `/eos/filter/add|remove|clear` tames implicit-output flood (per
  session on TCP; on UDP a filter change affects other listeners).

### GET replies & parsing
- **Index queries reply keyed by TARGET NUMBER, not index** — you can't
  pattern-match the reply address to the request; recover identity from the
  `/list/<index>/<count>` suffix. (Our cue reader copes; keep it that way.)
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family-show-control-support-midi-smpte-osc-rtc-etc/58622/how-do-i-use-eos-get-cue-1-index-without-knowing-which-cue-to-listen-for
- **Cue numbers arrive typed int-or-float** (Q5 → int 5, Q5.2 → float; 5.10
  vs 5.1 is ambiguous as a float) — parse cue numbers from the OSC *address*,
  never the args. https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/52875/force-eos-to-send-cue-number-as-a-string-argument-in-osc
- **EOS-57868 (3.2.5, ETC-confirmed):** multi-packet `/eos/out/get` list
  replies for LONG text (e.g. long macro bodies) are corrupted — treat long
  multi-packet text replies as untrustworthy.
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family-show-control-support-midi-smpte-osc-rtc-etc/55172/osc-list-convention-suspected-bug-report
- **3.1+ Augment3D/position implicit output** uses OSC type `d` (double) and
  `//` double-slash addresses (ETC-confirmed oversights) — OSC libs without
  double support drop the whole message. Relevant to our A3D work AND
  possibly related to the observed `/list`-suffix mismatch on patch
  sub-chunks (see "Unconfirmed observation" above).
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/39858/manual-3-1-osc-changes
- **`/eos/out/notify` can emit range strings ("4-5") where ints are
  expected** (3.3.x report) — parse notify target lists defensively.
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family-show-control-support-midi-smpte-osc-rtc-etc/62424/bug-eos-out-notify-cuelist-list-string-values/195214

### Transport & environment
- **TCP framing mismatch = silent dead socket** (no error, no replies); and
  third-party stacks have reported packet-length (OSC 1.0) mode flakiness on
  some 3.2.x builds where SLIP was fine. If 1.0-framing misbehaves after an
  Eos upgrade, try 3037 + SLIP before debugging our code.
  https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family-show-control-support-midi-smpte-osc-rtc-etc/54970/is-osc-tcp-packet-length-mode-broken
- **Port 3037 (3.1+) is SLIP-only and refreshes ~10 Hz** (vs ~1 Hz standard)
  — official KB. Connecting 1.0-framed to 3037 parses garbage.
  https://support.etcconnect.com/ETC/Consoles/Eos_Family/Software_and_Programming/OSC_Output_Refresh_Rate
- **Eos is TCP server only** (never dials out), and UDP output drops messages
  in practice — relevant if we ever listen for console-initiated events.
- **Nomad offline OSC needs an active network interface** — laptop drops
  Wi-Fi and OSC silently stops. Classic "Nomad ignores my OSC" cause.
  https://support.etcconnect.com/ETC/Consoles/Eos_Family/Software_and_Programming/Can_I_Output_OSC_in_ETCnomad_Offline_Mode%3F
- **Multi-console sessions: only the session Host handles OSC** (ETC-stated).
