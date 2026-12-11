---
name: eos-mcp-dev
description: Develop, extend, or debug the eos-mcp codebase itself (the Python MCP server + Claude skills for controlling ETC Eos lighting consoles over OSC). Use whenever you are WORKING ON this repository — adding a tool, fixing a bug, writing tests, investigating Eos OSC behavior, or shipping a phase — as opposed to operating a console (that's the eos-control skill). Encodes the project's architecture, the phased TDD + pull-request workflow, the test-environment automation rules, and the hard-won "never assume" discipline for Eos OSC.
---

# Developing eos-mcp

This skill carries the working knowledge needed to develop **eos-mcp** the way
it has been developed so far. If you cloned this repo and are about to change
code, read this first. It is the difference between continuing the project's
discipline and silently regressing it.

> **There are two kinds of skill in this repo. Don't confuse them.**
> - **Product skills** (`skill/eos-control`, `skill/eos-effects`,
>   `skill/eos-syntax`) — what an END USER installs to *operate a console* in
>   natural language. Ship to `~/.claude/skills/`.
> - **This skill** (`.claude/skills/eos-mcp-dev`) — for *working on the
>   codebase*. Auto-loads when Claude Code runs inside this repo.

## First move, every session: read PROGRESS.md

`PROGRESS.md` at the repo root is the **single source of truth** for where the
project is — phase status, what's signed off, the sub-task commit log, and
outstanding TODOs. Read it before doing anything. The companion
`docs/implementation-plan.md` is the full architecture + phased plan (locked
decisions, repo layout, MCP surface, per-phase test requirements). Treat the
plan's "Locked decisions" as settled — don't re-debate them without a reason.
**If you're not a lighting designer, read `docs/eos-concepts.md` first** — it
explains the domain (channels, cues, **tracking**, palettes, blind vs live,
HTP/LTP, the sandbox model) and maps each concept to the code.

## The project in one paragraph

A Python MCP server (`src/eos_mcp/`) speaks OSC to an ETC Eos console (Ion Xe /
Gio / Element / Nomad) so a Claude skill can turn natural language ("warm
sunset in E3 that fades over 4 seconds") into real cues. **Programming-mode
only — never live show playback.** AI-built cues land in a **sandbox cue list
(99)** and only reach the main show when the user explicitly promotes them.
The owner is a lighting designer developing on Windows + ETC Nomad and
deploying to a Mac in the theater. The product must stay **generic enough for
any theater** — no baked-in creative/director intent.

## The non-negotiable rules

These are standing directives the project owner gave explicitly. Violating them
is how trust gets lost. They are not style preferences.

### 1. Phased TDD delivery — no phase ships without the full gate
Every phase (and every substantial feature) requires, before hand-off:
1. **Unit tests** (pytest) for every public function touched; pure-function
   modules (`eos_cmd`, color/spatial resolvers) tested exhaustively.
2. **Functional tests** end-to-end against the MCP tool surface, using the
   `FakeEosServer` double (`tests/_fake_eos_server.py`) or canned fixtures.
3. **A manual-test doc** at `docs/manual-tests/phase-NN.md` — numbered
   checklist, expected observable result per step, a "Notes / feedback"
   section. **Every step that exercises the product surface MUST lead with a
   novice user's actual utterance** — the plain-language sentence a non-expert
   would type/say ("make the wash in cue 1 a bit dimmer", NOT
   "call update_cue 94/1 scope=cue_only"). The tool-call/jargon is the
   *expected refinement*, shown as what the skill should produce, never what
   the tester supplies. A test the tester can only drive by knowing console
   terminology does not verify the conversational promise — see rule 8.
4. **PROGRESS.md updated** — phase marked, date, commit hashes, sign-off line.
5. **Commit + open a PR** (see rule 7).

End each phase with an explicit hand-off ("all N tests pass; manual test ready
at docs/manual-tests/phase-NN.md — please run and confirm before Phase NN+1")
and **wait for the user's sign-off** before starting the next phase. The gate
exists because this software drives real lighting hardware and must be
verifiable on Nomad / the board at each step.

### 2. Automate the Nomad/board setup over OSC — never hand the user Eos CLI to type
For each phase's manual test, write a `scripts/setup_phase{NN}_*.py` that
connects via `EosClient` and issues `/eos/newcmd` strings (+ `/eos/key/*`
display navigation) to build the patch / groups / palettes / sandbox state the
verification needs. **Run it against Nomad yourself before hand-off.** The
manual doc then starts with "run this script" and contains only *verification*
steps — never console-CLI syntax for the user to type. The only steps left
manual are genuine no-OSC-equivalent UI ops (Augment3D drag-and-drop, magic
sheet drawing, ASCII *export*), surfaced as "what to drag/click", not "what to
type". Pattern to copy: `scripts/setup_phase2_patch.py`. (Hand-typed Eos syntax
in manual tests bit the owner once — that's why this rule exists.)

### 3. The local Nomad is a DISPOSABLE virtual theater
It is not a fixed rig to work around. If a feature needs movers / LEDs /
multi-cell fixtures, **add them** (patch over OSC, or import
`config/test_theater.asc` as Custom fixtures) rather than limiting the test to
whatever's patched or falling back to unit-tests-only. The owner's real venue
and other target theaters have movers and LEDs, so every feature must work
across the full fixture range — test accordingly. Add, remove, repatch,
relabel, delete freely.

### 4. Verify, don't assume — the MCP has eyes, the skill has judgment
The console accepting a command **never** means the result matches intent.
Division of labor: **MCP = senses + correct hands** (`inspect_channels` reports
live per-param values + which params are MOVING and their span; tested build
primitives so the skill never hand-writes fragile Eos strings). **Skill =
judgment** (do → inspect → compare to intent → if mismatch, diagnose and fix →
verify again → only then say "done"). Keep this general: any new tool should
expose verification + a correct primitive so the skill can self-check and
self-correct *any* class of request, not just the example that prompted it.
Echo-verification is built in: `EosClient.newcmd(verify=True)` raises
`EosCommandError` when the console rejects a command (reads `/eos/out/cmd`).
Reads must never treat a timeout/partial as truth (a false "0 cues" once
silently overwrote a recorded cue — see `docs/eos-osc-findings.md`).

### 5. NEVER claim something is impossible over OSC without exhaustive live testing
**This is the most-violated and most-costly rule.** Every single time this
project concluded "X can't be done / can't be observed / is UI-only over OSC,"
re-testing proved it WRONG: fixture-type assignment, creating effects, editing
effects, step-based effects, Augment3D XYZ positions, intensity-palette
recording, reading cue contents. So:
- Say **"I haven't found a way yet"** — never "it's impossible" or "UI-only."
- Treat every "can't" as a hypothesis to **disprove on the live console**: try
  command keywords *in the correct display* (Live / Blind / Patch / Effects —
  `/eos/key/<name>` ×2 to open one), **softkeys** (`/eos/softkey/1-12` with
  1.0/0.0), **named keys** (`/eos/key/<name>`, underscores for spaces),
  **Blind** editing, and the **ASCII export** (carries full patch AND per-cue
  channel levels).
- Multi-word names use **underscores**, not spaces, and a wrong name often
  fails **silently** — always read back to confirm.
- Genuinely unverified things (e.g. exact ASCII tracked-vs-move marking) stay
  labeled "haven't confirmed," not "doesn't exist."

The flip side, for honesty: things that ARE confirmed-limited (verified with
sources) should be stated as such. E.g. there is no OSC query that returns a
cue's stored *intensity* levels — `/eos/get/cue/...` returns cue *properties*;
Blind OSC reflects stored values only for hue/sat, pan/tilt, xyz (intensity
reads live); no bulk level query exists. The non-destructive way to read stored
intensity across cues is the USITT ASCII export. Confirmed via ETC docs + staff
in 2026. (This is the standard: assert a limit only with receipts.)

The same skepticism applies to OUR OWN records (added 2026-07-09, the
active-cue incident): a "verified live" note in the findings doc, a memory, or
a skill is a **hypothesis with a date**, not ground truth. When live behavior
contradicts a recorded finding, re-probe from zero — do not defend the note.
Two probe-design rules that incident bought:
- **A probe must replicate the CONSUMER's exact sequence.** The active-cue
  probe connected-then-subscribed and misattributed the console's on-connect
  dump to the subscribe; the real user path (connect to an already-parked
  console, then speak as the dedicated OSC user) behaved differently at two
  separate layers.
- **Unit tests and the FakeEosServer must replay CAPTURED console traffic
  verbatim, never the developer's mental model.** The crafted test and the
  fake both encoded the same wrong model as the code, so the whole suite was
  green while the real console failed. If you didn't capture it from the
  board, it isn't a fixture.

### 6. Stay generic — no baked-in director intent
The MCP/skill must not plan a director's creative choices (which stage
locations, what colors) — that's theater/production-specific and a human stays
in the loop. **Script-to-cues (auto-drafting cues from a script) is deferred
indefinitely** as a stretch goal for this reason. Prefer rig-agnostic,
human-in-the-loop primitives over baked-in creative assumptions. Apply this as
a scope filter when evaluating any new feature.

### 7. All code changes go in by pull request — never commit to main
From 2026-06-10 onward this repo is shared between developers. **Do not commit
directly to `main` and do not push to `main`.** For any change:
1. Branch off `main`: `git checkout -b <type>/<short-desc>` (e.g.
   `feat/cue-inspect`, `fix/reconnect-race`).
2. Make the change with its tests; keep commits granular and conventional
   (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
3. Push the branch and open a PR with `gh pr create`, describing what changed,
   how it was tested (note live-on-Nomad verification), and any manual-test
   doc.
4. Leave merging to a human review. Don't self-merge unless the user says so.

### 8. Tests speak the user's language — novice utterances are the entry point
The product is conversational for people who don't know lighting terminology, so
**every test that touches the product surface starts from what a novice actually
says, and asserts the skill refines it into the right console op.** This holds
for manual-test docs (rule 1.3), any acceptance intent-corpus, and any
functional test that models a user request. Format each case as: **utterance
(plain language) → expected refinement (jargon/command) → observable result.**
The utterance must be plausible from someone who has *never* heard "track",
"cue only", "block", "mark", or "palette". Two things get measured: did the
skill land the right op, and did it do so **without surfacing jargon in what it
said back** (asking a jargon-free clarifying question is fine and encouraged —
demanding the user know the term is a failure). For the ~10% relational cases
(track/trace/block/mark), also assert the skill **guided** the novice (offered
the consideration, explained it plainly) rather than waiting to be asked.

Commit-message convention for this project: granular, one logical change each,
conventional prefix, and **end the body** with
the assistant's `Co-Authored-By:` line (e.g. `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`). PR
bodies end with the Claude Code generated-with footer. (PowerShell here-strings
mangle apostrophes — write the message to a file and `git commit -F` it.)

## Architecture: capability-aware MCP, Eos-native execution

Two deliberately separated layers — never collapse them:
1. **Knowledge layer (we own it).** The MCP loads each patched fixture's
   **capabilities** — parameter set + color model (intensity / pan-tilt / RGB /
   RGBW / CMY / HSI / wheel / gobo / zoom). This is what lets it *reason about
   the rig*: "the color-capable LEDs in E3." Source: primarily the ASCII export
   (`$Personality`/`$$PersChan`/`$ParamType`), enriched by live OSC, plus a
   manufacturer/model heuristic. We do **not** keep our own fixture-definition
   database.
2. **Execution layer (Eos owns it).** To change a parameter, emit Eos's native
   abstractions — the Color category / Hue+Saturation for color (Eos maps to
   each fixture's own engine), parameter-name commands for the rest. **Never
   reimplement Eos's fixture library or color math.** Read capabilities, call
   native commands; never compute per-instrument color ourselves.

This split (added as Phase 6 ahead of direct control) is the difference between
"a relay" and "a system that understands the rig." It was decided after a
generic keyword-builder `set_channels` assumed `Hue/Saturation` apply to any
fixture — they're a no-op unless driven through the native color engine.

## The hard-won OSC facts live in one place

**`docs/eos-osc-findings.md`** is the console-verified reference (Nomad 3.3.8):
fixture-type assignment over OSC, focus-effect axis table (Ballyhoo is
pan-only!), the re-tested "almost everything works over OSC" list, custom
ASCII import gotchas, color quirks (`/eos/colorhs` is a no-op; `Hue/Saturation`
works but must be its OWN command; combining with `At` drops color), cue
record/read/fire/promote/delete (delete-confirm is a double `#` in ONE
command), "Record requires LIVE not Blind", the cue-count-timeout overwrite
trap, effects create/edit over OSC, follow time = arg 20, blackout via
`Go_To_Cue Out`, color readback via `/eos/out/color/hs`. **Read it before
investigating any OSC behavior, and append to it when you verify something
new.** Don't re-discover these the hard way.

Locked technical decisions (full list in `docs/implementation-plan.md`):
- Python 3.12+, `mcp` (FastMCP) ≥1.27, `python-osc` ≥1.9.
- **OSC over TCP, mode "1.0"** (length-prefix framing, not SLIP). The port is
  per-venue: Nomad dev default **9000** (Eos's native protocol holds 3032 on a
  PC install); the real venue console answered on **3032**. Alt: 3037 +
  SLIP/1.1. Both OSC RX **and TX** must be enabled in Eos (TX gates all
  `/eos/out/...` replies, and a show load can switch TX off).
- Cue mutations via `/eos/newcmd "<command-line> #"` (`#` = Enter).
- Sandbox cue list 99; `promote_sandbox_cues` merges into main via `Copy_To`.
- Spatial resolution order: user YAML > Augment3D XYZ > focus-palette name
  inference.

## Codebase map

- `src/eos_mcp/eos_osc.py` — `EosClient`: async TCP, OSC 1.0 framing, subscribe,
  reply matcher, **auto-reconnect** (`ensure_connected`/`_reconnect`), and
  `newcmd(verify=)` (echo-verified command send), `go_live()`.
- `src/eos_mcp/eos_show.py` — typed pydantic show model + multi-source loader.
- `src/eos_mcp/eos_ascii.py` — USITT `.asc` parser (reimplemented, NOT vendored
  — pylux is GPLv3; this project is MIT). Source of cue levels + capabilities.
- `src/eos_mcp/eos_caps.py` — fixture capability model (`fixtures_with`, etc.).
- `src/eos_mcp/eos_fixture.py` / `eos_color.py` — capability-aware param
  dispatch + color.
- `src/eos_mcp/eos_cmd.py` — pure command-line builders (trivially unit-tested).
- `src/eos_mcp/eos_sandbox.py` — sandbox lifecycle + promote.
- `src/eos_mcp/eos_scene.py` — capability-aware natural-language scene build.
- `src/eos_mcp/eos_effect.py` — effects builders + `BUILTIN_EFFECTS` (901–918).
- `src/eos_mcp/eos_inspect.py` — `summarize_samples` (the skill's "eyes").
- `src/eos_mcp/eos_patch.py` / `eos_console.py` — patch + sub/macro builders.
- `src/eos_mcp/mcp_server.py` — the FastMCP app: all tools/resources/prompts.
- `src/eos_mcp/transports/` — `stdio_main.py`, `http_main.py`; `auth.py` is the
  OAuth 2.1 + PKCE provider (Phase 11, parked).
- `tests/` — pytest + `_fake_eos_server.py` (the OSC double). `scripts/` —
  per-phase setup + probe scripts (run against live Nomad).

## How to add a feature (the loop)

1. Read `PROGRESS.md` + relevant `docs/`. Branch off `main` (rule 7).
2. Design capability-aware + generic (rules 3, 6). If unsure whether Eos can do
   it over OSC, **test on Nomad first** (rule 5) — write a `scripts/probe_*.py`,
   verify, and record the finding in `docs/eos-osc-findings.md`.
3. Implement with verification built in (rule 4) — echo-verify writes, raise on
   failed reads, expose an `inspect_*` path for the result.
4. Tests: unit (exhaustive for pure functions) + functional against
   `FakeEosServer`. Run `pytest` and `ruff`.
5. Setup script + manual-test doc (rules 1, 2). Run the setup against Nomad.
6. Update `PROGRESS.md`. Commit granularly, push the branch, open the PR.
7. Hand off and wait for sign-off before the next phase.

## Dev environment

See the repo `README.md` (developer quick start) for venv + install + Nomad OSC
setup + running the stdio server + registering it with Claude Code. See
`docs/install.md` for live-board (LAN) topologies. The product skills install
via `scripts/install_skill.{sh,ps1}`.
