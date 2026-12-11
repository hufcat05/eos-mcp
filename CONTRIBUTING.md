# Contributing to eos-mcp

This project controls **real lighting hardware**, so the workflow is deliberate.
Read this once; it'll save you (and the rig) trouble.

## Before you write any code

Read these, in order:

1. **`PROGRESS.md`** — where the project is. The single source of truth for
   phase status and the commit log. Read it every session.
2. **`docs/implementation-plan.md`** — architecture, locked decisions, repo
   layout, the MCP surface, and per-phase test requirements.
3. **`docs/eos-concepts.md`** — the domain primer. **Read this if you're not a
   lighting designer** (channels, cues, tracking, palettes, blind vs live).
4. **`docs/eos-osc-findings.md`** — console-verified facts about what the Eos
   OSC interface can and can't do. Read before investigating any OSC behavior.
5. **`.claude/skills/eos-mcp-dev/SKILL.md`** — the development skill. If you run
   Claude Code in this repo it loads automatically; read it regardless. It is
   the authoritative, detailed version of everything summarized here.

## Setup

See the **README** "Quick start" (Windows + Nomad) and "Developing this project"
sections: create the venv, `pip install -e ".[dev,http]"`, enable OSC on
Nomad (RX **and** TX, TCP port 9000, no SLIP), run `eos-mcp-stdio`, and register
it with Claude Code (`claude mcp add eos-mcp -- eos-mcp-stdio`).

## The non-negotiable rules (full detail in the dev skill)

1. **Phased TDD.** No phase or substantial feature ships without unit +
   functional tests, a `docs/manual-tests/phase-NN.md` doc, a `PROGRESS.md`
   update, and **explicit user sign-off** before the next phase.
2. **Automate Nomad setup over OSC.** Manual tests start with a
   `scripts/setup_phase*.py` — never hand the user Eos command-line to type.
3. **Nomad is a disposable virtual theater.** Need movers/LEDs? Patch them.
   Don't work around the rig or fall back to unit-tests-only.
4. **Verify, don't assume.** The console accepting a command ≠ correct result.
   Build verification in (echo-verify writes; expose an `inspect_*` path) and
   have the skill check its own work.
5. **Never claim something is impossible over OSC** without exhaustive live
   testing. Every such claim in this project's history was wrong. Say "I haven't
   found a way yet," then try keywords in the right display, softkeys, named
   keys, Blind, and the ASCII export. Assert a limit only with receipts.
6. **Stay generic.** No baked-in director/creative intent — keep it usable by
   any theater. Human stays in the loop.

## Pull-request workflow (multi-developer)

**Never commit or push directly to `main`.** Every change goes in by PR:

```bash
git checkout -b feat/short-description      # or fix/, docs/, test/, chore/
# ...make the change with its tests...
pytest -q && ruff check .                   # both must pass
git add <your files>                        # stage ONLY your files
git commit -F <message-file>                # conventional message (see below)
git push -u origin feat/short-description
gh pr create --fill                         # fill in the PR template
```

- **Stage only your own files.** A collaborator may have unrelated in-progress
  edits in the working tree — never sweep them into your commit with `git add -A`.
- **Conventional commits**, granular (one logical change each):
  `feat:`, `fix:`, `test:`, `docs:`, `chore:`. If an AI assistant wrote the
  change, end the body with its `Co-Authored-By:` line (e.g.
  `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`).
  (PowerShell here-strings mangle apostrophes — write the message to a file and
  `git commit -F` it.)
- **Leave merging to human review.** Don't self-merge unless asked.
- Keep PRs focused; update `PROGRESS.md` when a phase moves.

## Tests

```bash
pytest -q          # full suite (uses the FakeEosServer double — no board needed)
ruff check .       # lint
```

Live verification against Nomad uses `scripts/setup_phase*.py` (state) and
`scripts/probe_*.py` / `scripts/smoke_phase*.py` (exercise + observe). When you
verify a new OSC fact on the console, **record it in `docs/eos-osc-findings.md`.**

## Safety

Offline programming only — never during a live show. AI-built cues go to the
**sandbox cue list (99)**; the only path to the real show is an explicit
`promote_sandbox_cues`. Don't add code paths that write to show lists without
that gate.
