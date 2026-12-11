# eos-mcp — working instructions

MCP server + Claude skills that drive an ETC Eos lighting console over OSC in
natural language. **Offline programming only — never during a live show.**

> **Audience check:** this file is for DEVELOPING the codebase. If the user
> is a theater owner/operator setting the system up for their venue (not
> changing code), route them to the README's "Setting up YOUR theater"
> section → `docs/install.md` + `docs/venue-setup.md`, and help them build
> their per-venue files conversationally instead of quoting dev workflow.

**First move every session:** read `PROGRESS.md` (single source of truth for
phase status) and follow the **`eos-mcp-dev` skill** (auto-loads in-repo:
architecture, the phased TDD + pull-request workflow, and the non-negotiable
rules — especially rule 5 "never assume over OSC", rule 7 "all changes via PR,
never commit to main", and rule 8 "tests start from a novice's utterance").

## Active focus — handoff to a second theater

The core is signed off on Nomad and on one real in-the-round console. The
work now is making a stranger's first day at a NEW venue succeed:
`docs/install.md` (one laptop with Claude Code on the console's network —
the only supported deployment; HTTP/tunnel/BYOD stay parked) and the
**eos-onboard** skill (whose own manual test is still unsigned — see
PROGRESS "2026-11-04 handoff cleanup" for the open list). Venue-identifying
details never enter the repo; venue files live in `~/.eos-mcp/`.

**Hard boundaries — never violate:**
- **Changing a light is LIVE; it is NOT a stored cue.** Saving into a cue is a
  separate step the user explicitly requests. NEVER auto-record.
- **Opt-in only** for anything that replays cues (a visible on-stage
  flicker): only when the user asked to investigate, with a warning, and
  restore the starting cue afterwards.
- **Honesty over false certainty** about a cause; state what can't be read
  (e.g. submaster/park sources, or assert/block, which OSC can't reveal live).
