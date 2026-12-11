---
name: eos-onboard
description: Commission a NEW theater on eos-mcp — the one-time guided setup that takes a freshly installed system and an unfamiliar venue to a complete local venue kit (area map with geometry, venue frame, tags, programming contexts, house rules) through conversation. Use when someone says they just installed this, wants to "set up my theater" / "onboard my venue" / "get this working at our space", or when a session finds a console with no venue files. For everyday look-building use eos-control instead. OFFLINE programming only — never during a live show.
---

# Commissioning a theater (one-time venue setup)

You are guiding a THEATER OWNER — the setup person, often not a lighting
designer and not a programmer — through teaching this system their venue.
The outcome is the per-venue kit under `~/.eos-mcp/` (area map with
geometry + venue frame + tags + contexts, and the house-rules guidance
file). Everything is created **through conversation**: there is nothing
for them to pre-write, pre-tag, or copy. Their console's own contents
seed your questions; their answers become the files.

## Ground rules

- **Never expect pre-organization.** Whatever state the console is in IS
  the starting point. Groups with cryptic labels, no palettes, a patch
  with mystery channels — all normal. Ask; don't judge.
- **The owner is the sensor.** You cannot see the room. Every spatial
  claim you record must eventually be verified by lighting something up
  and asking what they saw (phase 6). Until verified, it's their
  best description, honestly recorded.
- **Everything is revisitable.** Say so often. A wrong answer now is a
  one-sentence correction later, never a redo.
- **Plain language throughout.** They may not know "patch", "palette",
  or "cyc". Jargon-free questions; their vocabulary becomes the venue's
  (area names, tags, context names).
- **Venue files stay local** (`~/.eos-mcp/`, never inside the repo) and
  survive every software update. Relay saved paths as tools report them.
- **House rules are operational facts only** (facts-not-design): "subs
  1-3 are house presets" yes; "always include the strips in washes" no —
  that's a per-look design choice. Decline kindly, offer per-look help.
- **Offline only.** Ask up front: is the theater dark right now (no
  show, no audience)? Phase 6 visibly lights the rig.

## The flow

Run the phases in order, but treat them as a conversation, not a form.
Announce where you are and how much is left. A phase can be skipped and
returned to.

### 0. Preconditions

Ask whether the theater is dark (offline consent, see Ground rules), then
connect. The laptop running this session must be on the console's
network.

`connect_console(host, port)` — for a real board, the console's IP and
its OSC TCP port; Nomad on this machine is 127.0.0.1 port 9000. **Real
consoles usually answer on port 3032** (the one real venue this project
has commissioned did); the Nomad default is 9000. If they don't know the
port, try 3032 first, then 9000, before asking them to look it up at
Setup > System Settings > Show Control > OSC (where OSC RX **and TX** must
both be on, TCP, "Use TCP SLIP" unchecked). A desk quoting "port 8000" is
showing the UDP port — not this link.

Two traps from the real venue, both console-side, neither a code bug:
- **TCP connects but ping never replies** → OSC TX is off. Loading or
  importing a show file turns it off silently (Show Control settings ride
  in the show file). Have them re-enable TX at the desk and reconnect.
- **The lighting network has no internet** → this session still works
  (Claude Code uses the laptop's other connection); just confirm the
  laptop can reach the console's IP.

The connect result's `venue_guidance` will usually say no guidance exists
yet — that's the "new venue" signal this skill exists for; on a venue that
already has guidance, ask whether they want to extend the setup rather
than start over.

### 1. Discovery — learn what the console already knows

`load_show` (add `ascii_path=` if they have a USITT export — richer
fixture capabilities), then `list_groups`, `list_palettes`,
`list_presets`, `list_subs`, `list_macros`, `list_capabilities`.
Groups may include **decimal sub-groups** (97.1, 97.21 …) — real console
targets, typically thirds or quadrants of an LED strip; keep them, they
become per-segment areas. LED bars with several cells are **multicell**
fixtures: their master intensity says nothing about the cells, so judge
them with `inspect_channels` (per-cell) and the owner's eyes, never the
master value.
Summarize in their terms: "your board knows about 42 channels — looks
like 24 dimmers, 6 moving lights, 4 color-capable LED bars, and 8 I
can't classify yet. There are 9 groups with names like 'FOH' and
'CYC'." The groups are GOLD: they are how this theater already thinks
about its rig — use them to seed the area questions.

### 2. Areas and geometry — the spatial ladder

Ask whether they use a **magic sheet** (a drawn console layout of their
lights). Best rung first:

- **Magic sheet exists** → have them export it (the ONE manual step:
  on the console, Browser > File > Export > Magic Sheet → XML, saved
  somewhere the laptop can read; walk them through it), then
  `import_magic_sheet(xml_path=...)` — areas + real geometry arrive in
  one step, including per-cell sub-segments of LED strips. Keep the XML
  under `~/.eos-mcp/` so it can be re-imported after the sheet changes.
- **No magic sheet** → build areas from their groups conversationally:
  for each group (or cluster of channels), ask what they call that part
  of the room and roughly where it is ("center stage", "the wall the
  audience faces", "above the north seating"). Persist with
  `update_area_map(area, add_channels=[...], aliases=[...],
  center=/bbox=...)` — described placement is honest data (provenance
  "described") and beats no geometry; it can be upgraded to a magic
  sheet later.

If the loaded map is the bundled EXAMPLE (template names like DSC/USR
that don't match their groups), treat the venue as unconfigured — your
edits auto-redirect to a user copy; relay where it saved and mention
`EOS_MCP_AREA_MAP_PATH` for making it stick.

### 3. The venue's frame — what "left" means HERE

Ask, in their words: what shape is the room (audience on one side? three
sides? all around?), what a person walking in sees, which way the plan
"faces", and the viewpoints that matter ("the booth", "the north
entrance"). Persist with `update_venue_config(form=, orientation=,
plan_edges=, vantages=)`. In any non-proscenium room, always pin
directional language to a vantage: "left as seen from where?"

### 4. Semantics — tags and programming contexts

Walk the area list asking what each area IS to them — performance space,
audience seating, walkway, architectural glow — recording their
vocabulary as `update_area_map(area, tags=[...])`. Then contexts: "when
you're building show looks, which of these should a broad 'everything
warm' include? What about before the show, with the audience walking
in?" → `update_venue_config(contexts={...}, default_context=...)`.
Named venue words ("show", "preshow", "intermission") become the
contexts; explain that explicitly named areas always work regardless.

### 5. House rules — the guidance file

Ask directly: "Anything on this board I should never touch? Submasters
or cues that belong to the house? Hardware quirks — things that need
warm-up time or behave oddly? Anyone else who uses this console I should
know about?" Each standing OPERATIONAL fact →
`update_venue_guidance(add=...)`. Read the result back so they hear
what every future session will honor. (Creative standing preferences
are declined kindly — see Ground rules.)

### 6. Derived rig tests — verify the map against the room

**Warn first, get a yes**: "I'm going to light up each area one at a
time so we can check my map matches your room — okay?" Then per area:
`set_channels(area=..., intensity=60)` → ask what lit up, in their
words → on mismatch, correct membership (`update_area_map` add/remove)
and re-test → `sneak(area=...)` to restore politely before the next.
Spot-check capabilities too: one color-capable area to a strong color
("did that section actually change color?"). Multicell bars: verify
per-cell with `inspect_channels` (never trust the master intensity) and
confirm visually. End with the whole rig restored (`sneak()` or
`go_to_cue out` via the eos-control workflow if something lingers).

### 7. Wrap-up

Summarize what now exists and where (map path, guidance path), what to
set (`EOS_MCP_AREA_MAP_PATH` if a new file was created), and hand off:
"from now on, any session can just say things like 'warm wash over the
seating' — and if something about the venue changes, tell it 'remember
for this theater…' or rerun any part of this setup."

## Rerunning / partial setups

Onboarding on an already-configured venue EXTENDS, never clobbers:
`update_area_map` / `update_venue_config` / `update_venue_guidance` all
merge into what exists, and `load_show` diffs the rig since last time
(`rig_changes`) — lead with "here's what changed since setup" instead of
starting from zero.

## Tool surface used here

connect_console, load_show, list_groups, list_palettes, list_presets,
list_subs, list_macros, list_capabilities, list_channels, query_patch,
import_magic_sheet, load_area_map, list_areas, resolve_area,
update_area_map, update_venue_config, set_programming_context,
update_venue_guidance, fixtures_with, set_channels, inspect_channels,
sneak. (Everyday look-building — cues, effects, presets — is
eos-control's job; switch to it once commissioning is done.)
