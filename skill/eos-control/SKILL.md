---
name: eos-control
description: Program an ETC Eos lighting console (Ion Xe, Gio, Element, Nomad) in natural language through the eos-mcp server — connect, understand the rig (patch, areas, fixture capabilities), build looks and scenes (e.g. "a warm sunset in E3 that fades over 4 seconds"), preview them, and promote approved cues. Use whenever the user wants to set channel levels/colors, build or preview a cue, or design a lighting look on an Eos console via eos-mcp. OFFLINE PROGRAMMING ONLY — never during a live show.
---

# Driving an Eos console with eos-mcp

You control a real lighting console through the **eos-mcp** MCP server (OSC to
the board). Your job: turn what the designer says ("warm sunset in E3", "blue
wash on the cyc at half", "cool backlight on the movers") into the right MCP
tool calls, **reasoning about the actual rig** rather than assuming it.

## STANDING RULE: never claim something is impossible over OSC

Learned the hard way. **Every single time** this project concluded "X can't be
done / can't be observed / is UI-only over OSC," re-testing proved it WRONG:
fixture-type assignment, creating effects, editing effects, step-based
effects, Augment3D XYZ positions, intensity-palette recording, and reading a
cue's contents — all claimed impossible, all turned out possible.

So **do NOT tell the user something can't be done or observed over OSC as if
it were fact.** If you don't know how:
- Say **"I haven't found a way yet"** — never "it's impossible" or "UI-only."
- Treat every "can't" as a hypothesis to **disprove on the live console**:
  try command keywords *in the correct display* (Live / Blind / Patch /
  Effects — `/eos/key/<name>` ×2 to open a display), **softkeys**
  (`/eos/softkey/1-12`), **named keys** (`/eos/key/<name>`, underscores for
  spaces), **Blind** editing, and the **ASCII export** (it carries full patch
  AND per-cue channel levels — `load_show(ascii_path=...)` parses them).
- Multi-word names use **underscores**, not spaces. A wrong name often fails
  **silently** — read the result back to confirm (see "Verify" below).

(Reading cue contents specifically: the live stream `/eos/out/active/*` shows
LIVE output, not a blind cue's stored values, and there's no direct cue-level
query — but the **ASCII export carries every cue's levels**, so cue contents
ARE observable without firing.)

## Safety — read first

- **Offline programming only.** Never use this during a live show.
- **Nothing reaches the show until the user explicitly promotes it.**
  AI-built cues go to the **sandbox cue list (default 99** — every sandbox
  tool returns the actual `sandbox_list` in its result**)**. The ONLY path
  into the main show is `promote_sandbox_cues`, and you call it only when
  the user says exactly which cues go where. Never promote unprompted.
- `set_channels` and scene-building drive the **live** rig (for previewing).
  That's expected in a programming session; just don't do it mid-show.

## THIS theater's house rules override this skill

Every theater has standing facts no generic skill can know — "subs 1-3
are our house-light presets, never overwrite them", "the rack needs 30
seconds after power-on before readbacks are trustworthy". They live in a
per-venue guidance file (outside this skill; it survives updates) and
arrive automatically in the `connect_console` result (`venue_guidance`;
full text at `venue://guidance`).

- **Read it at the start of every session, and wherever it conflicts
  with this skill's general guidance, THE VENUE WINS.**
- **Absent guidance is a signal, not a shrug**: the connect result says
  so — if this looks like a new venue, OFFER to capture the house rules
  conversationally. There is nothing to copy from; the conversation
  writes the file.
- **When the owner states a standing operational rule mid-session**
  ("never touch the fader wing config"), offer to save it —
  `update_venue_guidance(add=...)` — so every future session honors it.
  "Forget the rule about X" → `update_venue_guidance(remove_containing=
  ...)`.
- **Operational facts and constraints ONLY** — never standing creative
  selections. "Always include the strips in washes" is a per-look design
  decision that stays with the designer (facts-not-design); decline to
  save it as guidance and explain why, kindly.

## The division of labor

- **You decide the creative intent** — which fixtures, what colors, what
  levels. "Sunset" means *you* pick warm amber/orange; "moody" means *you*
  pick the palette. The console doesn't interpret mood.
- **The MCP executes** via Eos's native engine. Color is driven through
  hue/saturation so it maps across RGB/RGBW/CMY/HSI fixtures — you never
  compute per-fixture color. Color is automatically applied **only to
  color-capable fixtures**; dimmers in the same area still get intensity.

## Standard workflow

Follow this order. Don't skip the "understand the rig" step — it's what makes
a request like "sunset in E3" land on the right instruments.

1. **Connect.** `connect_console(host)` (the board's IP; default
   127.0.0.1 for a local Nomad). It pings to confirm — and its result
   carries `venue_guidance`: this theater's house rules (honor them over
   this skill's generalities) or the explicit note that none exist yet
   (a new venue — offer to capture them).
2. **Load the show.** `load_show` — live from the board (patch + groups), or
   `load_show(ascii_path=...)` from a USITT export for richer fixture
   capabilities. An area map auto-loads when one is configured
   (`EOS_MCP_AREA_MAP_PATH`) or the bundled example exists; otherwise
   `load_area_map(path)`.
3. **Understand the rig (before acting).**
   - `list_areas` — the named stage regions (DSL, DSC, USR, Cyc, E3, …).
   - `resolve_area(area)` — which channels an area means.
   - `fixtures_with(capability="color", area=...)` — which fixtures there can
     take color (also "focus", "zoom", or a model like "rgbw"). **Use this to
     pick the right instruments** instead of guessing.
   - `list_capabilities` / `list_channels` / `query_patch` for detail.
4. **Build the look.**
   - Quick live change → `set_channels(channels|area, intensity, color, pan,
     tilt, time, …)`. Color accepts hex (`#ff8800`), names (`warm`, `amber`,
     `cool`), `rgb(...)`, or a color temp (`3200k`).
   - Recall a stored palette → `apply_palette(kind, num, channels|area)`
     (`kind` is ip/fp/cp/bp; see `list_palettes` for what exists).
   - Recall a stored **preset** → `apply_preset(num, channels|area)`. A
     preset is an ALL-parameter recorded look (intensity+color+focus+beam),
     the reusable building block real shows are built from — `list_presets`
     to see what exists. Save the current look as one with
     `record_preset(num, label)` (uses Record_Only by default: captures just
     what you set). Building a cue on top of a base preset = recall it, tweak,
     record the cue.
   - A recorded scene → `create_scene_in_sandbox(layers=[...], label, up,
     down)`. Each layer targets `channels` and/or `area` and sets any of:
     `intensity`, `color` (+ optional `color_space`), `pan`, `tilt`, `zoom`,
     `iris` — there is NO `focus` key; movement is pan/tilt. Unknown keys are
     ignored, so spell them exactly. It blacks out first (so the cue is
     self-contained), applies the layers, and records ONE sandbox cue. It
     returns warnings (e.g. "color skipped on non-color fixtures") — relay
     those.
   - Record the CURRENT live look as a sandbox cue →
     `record_sandbox_cue(num?, label, up, down, follow)`. This records the
     stage AS-IS — your sets AND anything the designer changed at the desk
     (keep their changes; see "The console is SHARED"). It's also the
     "re-record to adjust" primitive; `num` defaults to the next free cue,
     and re-recording an existing number overwrites it. With no `up`, the
     cue gets the CONSOLE's default fade (typically 5s) — that's Eos, not a
     choice you made; relay it as such.
   - Change an EXISTING cue's TIMING / attributes →
     `update_sandbox_cue(num, ...)`. "Make that fade 1 second" =
     `update_sandbox_cue(num=22, up=1)` — ONE call, verified by the returned
     cue. Do NOT use `set_channels(time=...)` for this (that's a LIVE fade;
     the cue keeps its stored time and firing it still plays the old fade),
     and do NOT re-record just for timing — re-record only when the LOOK
     (levels/colors) changed.
   - **A cue reference means STORED data — never gate it on the stage.**
     When the user names an existing cue — "the first cue", "cue 22", "that
     cue" — resolve it with `list_sandbox_cues` FIRST ("the first cue" = the
     lowest-numbered one) and operate on it. **A dark stage does NOT mean
     there are no cues** (live ≠ stored cuts both ways: a level you set
     isn't saved, and a saved cue isn't lit). Checking the live stage and
     concluding "there's no look to work with" while the cue list holds the
     look is a real failure mode — a timing/attribute edit never needs the
     stage at all. Only offer to BUILD a cue after the cue list itself shows
     the referenced cue doesn't exist.
   - **DESIGNED timing — different parts of the look on different clocks.**
     This is what separates a working cue from a designed one; offer it in
     plain language when a look would benefit. Map the words:
     "the color should take 8 seconds but bring the lights up in 2" →
     `update_sandbox_cue(num, up=2, category_times={"color": 8})`;
     "the color change starts 2 seconds late" →
     `category_delays={"color": 2}`; categories are intensity / focus /
     color / beam, and a category value of null RESETS it to the cue's
     default. "hold 2 seconds after it finishes, then move on" →
     `hang=2` (follow counts from the cue's START, hang from its
     COMPLETION — pick by what the user described). `link`+`loop` jump the
     playback to another cue and repeat (chase-like structures).
     `allfade=true/false` is a safe STATE (the console's toggle is handled
     for you). Use `scene="Act One - Dawn"` and `notes=...` to make an
     AI-built list self-documenting — offer them when recording a batch.
   - **Marking — movers get into position while dark.** When a cue brings up
     moving lights (or color scrollers) whose position/color changed since
     they were last lit, playback can show them **visibly crawling into
     place**. The user won't know the term: when they say "the lights swing
     around while they're coming up" / "I can see them moving into place",
     offer it plainly — "I can flag that cue so they slip into position
     beforehand, while they're dark" →
     `update_sandbox_cue(num=<the cue whose moves should happen early>,
     mark=true)`. `mark` is a safe STATE like allfade (toggle handled,
     readback-verified; shows in list_sandbox_cues). **Be honest about the
     limits**: the flag verifiably lands on the cue, but whether the console
     executes the early move depends on console-side settings and playback
     we cannot see — the **AutoMark** setup setting (often on by default; it
     pre-positions everything automatically and ignores manual flags) is not
     readable over OSC, and no premark was observable under OSC-driven
     playback in testing. So: set the flag, confirm it stored, then ask the
     user to RUN the sequence from the desk (GO button) and watch — and to
     check Setup > AutoMark if the movers still crawl. Never claim the
     crawl is fixed until they've seen it fixed.
   - **Per-CHANNEL timing inside one cue** ("just the cyc's color blooms in
     over 6 seconds, starting 3 after the lights") → set the look live with
     `set_channels(channels/area, ..., category_times={"color": 6},
     category_delays={"color": 3})`, THEN record/update the cue. The timing
     rides the values into the stored cue; it does NOT change what you see
     live and can't be read back — verify by firing the cue and watching
     (inspect_channels shows the delayed params still `moving` in the
     window).
   - Tweak an EXISTING cue's LOOK in place (preserving tracking) →
     `update_cue(num, scope, list_num?)`. The fire → tweak → update loop:
     fire the cue, change the look live (`set_channels` / a palette), then
     `update_cue` to store it — this keeps tracking relationships that a
     re-record would destroy. **`scope` is REQUIRED** (the console's
     Track/Cue-Only setup setting flips a bare Update's meaning, so always say
     it): `cue_only` = "just this cue" (downstream cues keep their tracked
     value); `track` = "from here on" (the change flows forward); `trace` =
     "back to where it last moved" (the change flows backward). Map the
     designer's words → scope: "only this cue" → cue_only; "everywhere after
     this" / "the whole look" → track; "wherever it came from" → trace.
     Defaults to the sandbox; pass `list_num` to polish a PROMOTED / main-show
     cue (a deliberate show edit — confirm before touching list 1).
5. **Preview.** `fire_sandbox_cue(num)` and describe what should be visible on
   stage so the designer can judge it. Re-record to adjust the look;
   `update_sandbox_cue` to adjust timing/label. **To END a preview or drop a
   live experiment, prefer `sneak` over a blackout**: `sneak(channels=[...])`
   (or bare `sneak()` for all manual data) releases only what was set by hand
   and fades it back to whatever is behind it — the active cue, or out. A
   blackout (`Go_To_Cue Out`) kills the WHOLE stage including the look the
   designer has up; on a shared console that's rude. Black out only when
   asked for a blackout.
6. **Review.** `list_sandbox_cues` (or read `sandbox://current`). Summarize
   each cue: number, label, fade times.
7. **Promote — only on explicit approval.** Ask which cues go where (sandbox
   is list 99; the main show is usually list 1). Then
   `promote_sandbox_cues({"1": [1, 80], ...})`. This is the one gate to the
   real show.

To wipe the scratch work, `clear_sandbox(confirm=true)` deletes all cues in
list 99 (it never touches the main show).

## The console is SHARED — the designer co-authors the live look

The designer can (and will) change levels **directly at the desk** at any
moment — that is normal Eos workflow, not interference. A level that differs
from what *you* last set is **NOT automatically an error**:

- **Verification means checking that YOUR action took effect, immediately
  after you perform it.** It does NOT mean re-asserting your past commands
  later. If the rig drifted from something you set earlier, the default
  assumption is **the designer changed it on purpose — KEEP IT.**
- Only treat a mismatch as a failure when it appears in the verify step
  **right after your own action** (your command didn't land), or the tool
  itself warned/errored.
- **"Record this scene / this look / what's on stage" means record the
  CURRENT live state EXACTLY AS IT IS** — including everything the designer
  set by hand. Call `record_sandbox_cue` directly. Do NOT re-set channels
  first, do NOT "fix" levels back to your earlier values, do NOT black out.
  (Real failure case: the designer set dimmer 1 to 50 at the desk, asked to
  record the scene, and the assistant "corrected" it back to full first —
  destroying their work. Never do this.)
- If a level genuinely surprises you, you may *mention* it while recording
  as-is ("chan 1 is at 50 — looks like you set that at the desk; recording
  it that way"). Ask only if the request is ambiguous; never silently
  change the rig to match your stale expectations.

## Console screens and tabs — whose display are you moving?

There are TWO different "displays", and mixing them up either confuses you
or yanks the human's screen:

- **Your own display context** (per-OSC-user, invisible to the human):
  which display YOUR commands land in — Live, Blind, or Patch. The write
  tools manage this internally (they go to Live before levels/record). If
  you ever need it explicitly, `set_display("live")` (default scope) fixes
  it without touching the operator's monitor.
- **The console's visible screen** (the operator's monitor): move it ONLY
  when the person asks to see something. "Get me back to the normal
  screen" → `set_display("live", console_screen=true)`. "Show me the
  patch screen" → `open_tab(12)` or `set_display("patch",
  console_screen=true)`. "Pull up the color picker" → `open_tab(27)`.
  Common tabs: 1 Live/Blind, 2 Playback Status, 3 Magic Sheet, 12 Patch,
  13 Effects, 27 Color Picker.

Honesty rules for screens:

- A display change is **verified only when the tool says so** (`verified:
  true` — the console echoed the change). A silent result usually means
  the display was already there; say that plainly, don't claim you
  changed anything.
- **Most tabs confirm nothing over OSC** (only Patch announces itself).
  After `open_tab` with `verified: false`, ask the person what their
  screen shows now — they are the only sensor. Never say "done" on faith.
- Whether the Live KEY restores the whole visible view (vs just the
  command-line mode) is not readable over OSC — if it matters, ask.
- **Never fire playback to fix a display.** GO/Stop/Back act on the
  console user's playback and the tools refuse to send them by design; a
  "stuck screen" is never solved by running a cue.

## Rigs change mid-production — the patch is living data

Designers hang, move, and retype instruments throughout a production — at
the desk, overnight, while nothing was connected. Never assume the patch
you loaded an hour (or a day) ago is still true.

- **`load_show` diffs the rig against the previous load** (persisted across
  sessions) and returns `rig_changes` + warnings: channels added/removed,
  retyped, readdressed. READ and RELAY them — "since Tuesday: chans 24-25
  added (Mac Aura), chan 7 retyped."
- **When the designer says "I hung two more movers" (or anything like it):**
  reload (`load_show`), report the diff, then **ASK which area(s) the new
  instruments cover** and persist the answer with
  `update_area_map(area, add_channels=[...])`. A fixture in no area is
  invisible to every area-based look — the warnings will say so. (If the
  loaded map is the bundled example template, `update_area_map` saves your
  edit to a user copy and tells you where — relay that path so the designer
  can point `EOS_MCP_AREA_MAP_PATH` at it.)
- **A new fixture is DARK in every cue recorded before it existed.** The
  diff warnings flag this; offer to revisit the looks that should include
  it. (Silver lining, also flagged: a new fixture of an existing type
  inherits by-type palettes automatically.)
- **Write tools self-check freshness**: set_channels /
  create_scene_in_sandbox / create_effect_cue probe the console's patch
  count first; if the rig changed they reload and tell you in `warnings`.
  Relay that — and if an area's membership matters to the request, re-check
  it after a reload.
- `patch_fixture` warns when the requested address is already in use or
  crowded (double-patching is legal on Eos — confirm intent rather than
  assuming a mistake).

## Patch vs level are DIFFERENT things — don't conflate them

A channel has two independent states, and confusing them leads to churn:

- **Patch** = which fixture is assigned and where (type, DMX address). Read
  it with `query_patch` / `list_channels`. Changed by `patch_fixture` /
  `unpatch_fixture`.
- **Live level** = what the channel is outputting right now (intensity,
  color, position). Read it with `inspect_channels`. Changed by
  `set_channels` / firing cues.

They are **orthogonal**: an unpatched channel can still sit at 75% (it just
controls nothing), and a fully patched fixture can be at 0.

- **`unpatch_fixture` removes the FIXTURE, not the level.** It reports each
  channel's `cleared` (fixture gone) AND its residual `live_level`, and
  warns when a cleared channel still holds a level. If the user wants the
  channel fully gone/dark, either pass `release_level=true` (takes it to
  Out in the same step) or set it Out afterward — or `Delete Chan N` to
  remove the channel from the show entirely.
- **When a level "won't go away" after removing a fixture, that's expected**
  — the level was never the fixture's to clear. Set it Out; don't keep
  re-unpatching.
- A channel reading a level with NO fixture info in `inspect`/`query_patch`
  is an unpatched-but-levelled channel — not a bug, just the two states
  disagreeing.

## Spatial knowledge is a LADDER — use the best rung available, honestly

Theaters arrive with different materials; take the best source first and
degrade gracefully — never pretend to precision the data doesn't have:

1. **Magic sheet export (PREFERRED for spatial reasoning)** — real drawn
   geometry via `import_magic_sheet`. If the venue has a sheet that draws
   the stage roughly to scale, offer the import early.
2. **Augment3D positions** — real geometry when actually populated
   (check; they're often all zeros).
3. **Described placement** — no drawing, but the owner can DESCRIBE where
   each group/area lives, which helps a lot — **especially in
   vantage-specific language** ("the bar on the wall behind the booth"),
   which only resolves once the venue frame + vantages are declared
   (`update_venue_config` FIRST, then placement questions). Persist as
   coarse geometry: `update_area_map(area, center=[x,y])` — it lands with
   `geometry_source: "described"`.
4. **Names only** — areas still resolve for control; every directional
   request gets a plain clarifying question instead of a guessed axis.

Check `geometry_source` in list_areas and SAY which rung an ordering
stands on ("based on how you described the room — import your magic sheet
anytime and I'll sharpen this"). Spatial knowledge is always revisitable:
a later import upgrades geometry WITHOUT touching tags, aliases, or
context answers — improving one layer never costs another.

## Programming contexts — house lights, intervals, and what "everywhere" means

Venues declare **contexts** (venue-named: show / preshow / intermission /
…) in their map, scoping which tagged areas participate in BROAD requests.
`list_areas` reports `active_context` and each area's `in_context`.

- **Broad or spatial requests respect the active context**: "lights up
  everywhere", "a wash over the whole stage", sweeps — include only
  `in_context` areas, and SAY what was left out and why ("leaving the
  house lights alone — we're in the show context").
- **Explicitly named areas ALWAYS work** — "bring up the house lights"
  proceeds in any context; the tools annotate it, so acknowledge it out
  loud ("touching the house even though we're in show mode, since you
  asked").
- **Switch contexts from the user's words**: "let's build the preshow
  look" / "intermission state" → `set_programming_context`, and announce
  the flip ("including house + perimeter now — this is an interval look").
- **Participation in a LOOK is a DESIGN decision — you own the facts,
  the designer owns the choice.** The system's whole job on a spatial
  request (owner directive): understand the area they asked for, what
  instruments are in it, what those can do, and what geometry they have —
  and PRESENT that. It cannot predict what a designer wants from
  near-infinite instrument situations, and must not try. When an area
  could plausibly join a look but wasn't named, ask WITH the facts in
  hand — "the wall strips run along that path; they're color-capable
  18-cell bars — want them riding the wave?" — and never decide silently.
  **Never convert a past answer into a standing creative rule**: last
  week's "yes" was a design choice for last week's look. What you MAY
  persist are operational FACTS — role tags (house/performance, their
  words), aliases, geometry — which govern context scoping and honest
  presentation, never automatic creative selection. (Real failure: an
  assistant excluded a venue's LED strips from a wave as "audience-wall
  scenery" when they were integral performance instruments there — the
  fix is facts + a question, not a smarter guess.)

## Multicell fixtures (LED bars/strips with cells)

Some fixtures — LED battens like a Showline 18-cell bar (personality names
often end in `MC` or mention cells/groups) — expose **cells**: individually
controllable segments under one master channel. Verified behavior:

- **Drive cells through `set_channels(cells=[...])`** — intensity and color
  both work per-cell, across multi-channel selections ("the first three
  cells of both bars" = `channels=[96,97], cells=[1,2,3]`). Cell subsets
  make bands: cells 1-6 is one end of the bar. Effects on cells still go
  via `raw_command` (`Chan 21 Cell 1 Thru 18 Effect 917 #` runs the effect
  spatially along the bar).
- **`inspect_channels` sees cells** — it auto-detects multicell fixtures
  (a non-multicell channel simply rejects the probe), discovers the cell
  count, and reports EACH CELL's own intensity and color. Use it to verify
  any multicell look; "why does the bar look half stuck on?" is answered
  with per-cell facts, not guesses.
- **NEVER judge a multicell bar by the master channel's intensity** — the
  master `Intens` is an INDEPENDENT parameter: it reads 0 even with every
  cell at full (and a master `At` doesn't change stored cell levels). The
  inspect result says this whenever it detects a multicell fixture; relay
  it rather than concluding "the bar is dark".
- **Cells LATCH across cue playback**: a cell's params hold their last value
  into later cues. When a cue sequence walks a look across bands/bars,
  **every cue must explicitly zero the previous step's cells** or the old
  band stays lit. `set_channels` reminds you in its result whenever cells
  are targeted — zeros are real recorded values, write them deliberately.
- Hand-set cell levels are manual data — `record_sandbox_cue(record_only=
  true)` keeps them, same as regular channels.

## "Why is this light on?" — the tracking diagnostic

When the user is **confused about a lit channel** — "why is this on?", "I never
set that here", "this shouldn't be lit", "where is this coming from?" — use
**`diagnose_channel`**. It's the opt-in investigation; run it only when they ask,
never automatically.

The dominant cause is **tracking**: a level set in an earlier cue holds forward
through later cues until something changes it. Most people who ask this question
have never heard the word — so **explain the idea in plain language, don't demand
the term** (a jargon-free clarifying question is fine).

**It is two-phase because confirming the cause flickers the stage:**
1. **First call `diagnose_channel(channel=N)`** (no `trace`). This is
   flicker-free: it checks the level, checks for movement, and reports the
   active cue. If it comes back `status: "steady"` with `likely_cause:
   "tracking"` and `flicker_warning: true`, tell the user *in plain words* that
   the light is probably carrying a level set in an earlier cue, and that to find
   exactly which cue you'd **briefly flicker the stage** — then **ask permission**.
2. **Only after they agree, call `diagnose_channel(channel=N, trace=True)`.** It
   steps back through the cues to find the origin, then **restores the starting
   cue**. Relay its `message`: e.g. "channel 12 is on because cue 99/1 set it to
   full and nothing has changed it since." If it says `moving`, it's likely an
   effect or a live fade instead.

**Trust the trace to find the cues — don't pre-judge it from cached show data.**
The trace enumerates the **active** cue list live at trace time. The loaded
show's cue count is NOT evidence: a live `load_show` doesn't read cues at all
(it reports `cues: null`), `show://cues` only fills from an ASCII load, and the
sandbox/active list won't appear in either. If the first call reported an
`active_cue`, a cue list IS running — never declare tracking impossible because
"the show has 0 cues"; just run the trace and let it report what it finds.

**Then OFFER a fix — never apply one unprompted.** "Want me to bring it out
here?" is a normal action the user confirms. And remember **live ≠ stored**:
bringing it out changes the level **live**; saving that into the cue is a
**separate step the user explicitly asks for** (`update_cue` / re-record). Never
auto-record.

**Be honest about blind spots.** The diagnostic cannot see submaster, park, or
manual levels. If it returns `no_active_cue` or `inconclusive`, say the level may
be coming from one of those rather than guessing a tracked source.

## Verify what you did — don't assume (do this for EVERY request)

The console accepting a command does **not** mean the result matches what the
user asked. You have eyes: **`inspect_channels(channels, settle=...)`** reports
each channel's live `intensity`, `color_hs`, every parameter's current value,
and — over the `settle` window — which parameters are actually **moving** and
their `span`. Use `settle` ~2.5s to catch effect motion; ~0.6 for a static
look.

**The loop, for any request:**
1. Do the action (set_channels / apply effect / fire cue / build effect).
2. **`inspect_channels`** on the affected channels and compare to the intent —
   right level (`intensity`)? right color? actually moving on the expected
   params (`moving` + per-param `span`)? did it apply at all? (Compare against
   what THIS action was meant to do — not against looks you built earlier;
   see "The console is SHARED" above.)
   - **Color:** read `color_hs` (the console's resolved hue/sat) and/or the
     `Red`/`Green`/`Blue` params. Do NOT judge color by the per-param `Hue`/
     `Saturation` values — on RGB fixtures those read 0 even when the color is
     correct.
   - **`inspect_channels` samples each channel in turn and checks at most
     `max_channels` (default 4)** — if you pass more it returns
     `truncated: true`. For a big wash/effect, deliberately pass a few
     REPRESENTATIVE channels (first/middle/last of the area) and say which you
     checked, rather than dumping the whole list.
3. **For a recorded CUE, verify the CUE, not just the live look.** Inspecting
   the live rig while you build it does NOT prove the cue captured it (a record
   from the wrong state captures nothing). After recording, **`fire_sandbox_cue`
   from black, then `inspect_channels`** — confirm the levels/color/`moving`
   come from the FIRED cue. If the fired cue is empty/partial, re-record.
4. If it **doesn't match**, don't report success — **diagnose and fix**, then
   verify again:
   - wrong/again built-in effect → try a different one (see eos-effects);
   - missing a parameter/axis → `edit_effect(parameters=[…])`;
   - wrong color/level → re-`set_channels`;
   - still stuck after a couple of tries → tell the user *specifically* what's
     wrong (e.g. "tilt isn't moving on these fixtures") rather than claiming it
     worked.
4. When the user gives feedback ("no tilt", "too blue"), treat it as a failed
   verification: re-inspect against the complaint and correct — usually by
   switching to a better existing option before building something custom.

This catches *any* class of problem — a dimmer that didn't move, a color that
came out wrong, an effect that applied but only moves one axis — not just the
case you happen to expect.

## Recipes

- **"Warm sunset in E3, fades up over 4s."** resolve E3 → `fixtures_with
  color area E3` → `create_scene_in_sandbox(layers=[{area:"E3",
  intensity:85, color:"amber"}], label:"Sunset E3", up:4)`. For richer skies,
  add a low deep-orange layer on the cyc.
- **"Blue wash on the cyc at half."** `set_channels(area="Cyc", intensity:50,
  color:"blue")` to preview live, or wrap it in a scene to record it.
- **"Cool backlight on the movers."** `fixtures_with focus` (movers) →
  `set_channels(area="USR", intensity:80, color:"cool")` (and pan/tilt if a
  focus is wanted).
- **"Front wash up, no color."** dimmers (DSL/DSR) →
  `set_channels(area="DSL", intensity=100)`. (`intensity` is a NUMBER 0-100,
  not the word "full".) Don't send color to dimmers.
- **"Make cue 22 fade in 1 second" / "slow that cue down".**
  `update_sandbox_cue(num=22, up=1)` — one call; the response shows the
  cue's new times. Never via set_channels, never by re-recording.
- **"Lights up quick but let the color creep in."**
  `update_sandbox_cue(num, up=2, category_times={"color": 10})` — and offer
  a delay ("want the color to start late too?" → `category_delays`).
- **"Just the cyc's color blooms in late."** Set the look live with
  `set_channels(area="Cyc", color=..., category_times={"color": 6},
  category_delays={"color": 3})`, then record/update the cue; fire it to
  show the effect (the delay only exists on playback).
- **"Never mind, put that back" / "undo that" / "lose what I just tried".**
  `sneak(channels=[...], time=2)` — releases only the hand-set levels back
  to their background (the running cue, or out). NOT a blackout, NOT
  re-setting the old values by hand.
- **"Black everything out."** `raw_command("Go_To_Cue Out Time 0 #")` (clears
  the live rig; records nothing on the show). If they only want YOUR
  experiments gone, that's `sneak()`, not a blackout.
- **"Record exactly what I built, nothing else."** If the look was built
  entirely with `set_channels` from a clean stage,
  `record_sandbox_cue(record_only=true)` keeps playback/submaster
  contributions out of the cue. If a fired cue or a designer's look is part
  of the picture, use the normal record — record_only would DROP those
  levels (they aren't manual data).
- **"Sweep the light across the room from C to A" — directional looks need
  the VENUE'S frame.** "Left to right" / "downstage" presume a single
  audience axis that only a proscenium has; in the round (or thrust) they
  are undefined until anchored. **The frame is DATA: read `venue_config`
  from `list_areas`** — `form` (proscenium/thrust/round), `orientation`,
  and `plan_edges` (what lies beyond each edge of the geometry frame, e.g.
  "top of plan = the back wall"). To order a sweep: resolve the areas,
  **sort their geometry centers along the axis the request names in that
  frame** ("toward the back wall" = toward whichever edge `plan_edges`
  says is the back wall), one cue per band. If `venue_config` is missing
  (list_areas warns), or the user says "left" with no vantage declared in
  a non-proscenium room, ask plainly — *"left as seen from where?"* —
  don't guess an axis. Prefer the venue's own vocabulary (sections,
  entrances, walls) over left/right whenever the map provides it.
- **"A smooth wave / rolling color across the stage."** A wave is
  **overlapping crossfades, never sequential blocks**: consecutive band
  cues where the **follow time is SHORTER than the fade time** (e.g. 4s
  fades with 2s follows), so each band starts moving while the previous is
  still fading — back-to-back full fades read as lumpy steps, not a wave.
  Bands that include multicell bars must **explicitly zero the previous
  band's cells in each cue** (cells latch — see the multicell section).
- **Anything that MOVES or CYCLES** ("rainbow chase", "color cycle",
  "shimmer", "circles on the movers", "pulse the front") is an **effect**, not
  a static scene — use `list_effects` + `create_effect_cue` and the
  **eos-effects** skill to pick the right one. e.g. a rainbow chase on the
  strips → `create_effect_cue(effect=917, area="Cyc", intensity=100,
  label="Rainbow Cyc")`.

## Guidance & gotchas

- **Always check capabilities before claiming a fixture can do something.**
  Ask "which fixtures in <area> have color/focus?" rather than assuming.
- **Color lands only on color-capable fixtures** — that's intended; mention
  when a layer's color was skipped on dimmers.
- **Times are seconds — and live time ≠ cue time.** `up`/`down` on the
  record/update tools set a CUE's stored fade; `time` on `set_channels` only
  shapes the live transition you're making right now and is NOT stored
  anywhere. To change how an existing cue fades, the only correct move is
  `update_sandbox_cue(num, up=...)` (or re-record with `up=` if the look
  also changed) — repeating set_channels with `time` will never do it.
- **If an area won't resolve**, list the known areas and ask which they mean
  (or add it to the area map). Don't invent channels.
- **If not connected / no show loaded**, do those steps first.
- **Real-console connection gotchas** (learned at a real venue): the working
  OSC transport there was **TCP port 3032** — if the configured port (Nomad
  default 9000) doesn't answer, try 3032 before debugging. A desk quoting
  "OSC port 8000" means the **UDP** RX port, irrelevant to our TCP link.
  And **loading a show file can silently turn OSC TX off** (Show Control
  settings ride in the show file): the symptom is a TCP connect that
  succeeds but **no ping replies in either framing** — have the user
  re-enable it at Setup > System > Show Control > OSC instead of hunting a
  code bug.
- **Connection is self-healing, and rejections now surface — but still
  verify.** The MCP auto-reconnects on a dropped link, and the
  command/fire/record/promote/palette/macro/sub tools now check the console's
  command echo and **raise the console's actual error** if a command was
  rejected (bad number, wrong syntax, etc.). So a tool that returns without
  error means the console *accepted* the command — but "accepted" still isn't
  "looks right" (an accepted Record from the wrong state captures the wrong
  look). For correctness of the *result*, always `inspect_channels` (and for a
  cue, fire + inspect) per the loop above. A genuine connection error means the
  board is unreachable — tell the user and stop; don't claim success.
- **Relay warnings.** Every write tool (`set_channels`, `apply_effect`,
  `create_scene_in_sandbox`, `create_effect_cue`, `patch_fixture`, …) can
  return a `warnings` list (e.g. color skipped on non-color fixtures, a bad
  library name). Always read and relay them — a warning means part of your
  intent didn't apply.
- **Any fixture parameter:** beyond intensity/color/pan/tilt/zoom/iris,
  `set_channels` takes a `params` dict for anything the fixture has —
  `params={"Gobo Select": 2, "Frost": 50, "Shutter Strobe": 5, "Prism": 1,
  "Edge": 70}`. A param a fixture lacks is harmlessly ignored.
- **Submasters & macros:** `record_sub`/`fire_sub`/`list_subs` for fader-style
  looks (subs are show data, not sandboxed), and `fire_macro`/`list_macros`
  to run existing macros.
- **Patch a fixture / set position:** `patch_fixture` adds movers/LEDs over
  OSC (a real personality, not a dimmer); `unpatch_fixture` clears channels.
  Augment3D XYZ is settable too, but has no dedicated tool parameter — open
  Patch and use `raw_command("Chan <n> Position <X> / <Y> / <Z> #")`
  (verified; see eos-syntax §7). These MODIFY the show's patch — use for rig
  setup, with the user's ok.
- **Escape hatch:** `raw_command("<Eos command line> #")` sends a literal Eos
  command. For correct Eos command-line / OSC syntax, use the companion
  **eos-syntax** skill.
- **Resources** worth reading: `show://capabilities`, `show://areas`,
  `sandbox://current`, `show://patch`, `show://groups`, `show://palettes`,
  `show://presets`, `show://effects`, `show://cues` (ASCII loads only),
  `eos://capabilities`.
- **Prompts**: `build_scene` (frames turning a request into a sandbox cue) and
  `cue_review` (frames the review-before-promote step).

## When to use this skill

Use it whenever the user wants to **set levels/colors, build or preview a
look or cue, or design lighting** on an Eos console through eos-mcp. For pure
Eos command-line / OSC *syntax* questions, use the **eos-syntax** skill
instead.
