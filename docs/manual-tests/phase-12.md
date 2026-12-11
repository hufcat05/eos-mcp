# Phase 12 — Manual test: Skill + install (dry run before the real board)

Verifies the **eos-control** skill drives the whole workflow through Claude
Code, and that the install steps work — first on Nomad (safe), so the live
theater session in Phase 13 is just "point at the real board."

**Time required:** ~20 minutes.
**Prerequisites:** repo cloned, `pip install -e ".[dev]"`, Nomad running with
OSC RX/TX on port 9000 and a patched mixed rig (the `config/test_theater.asc`
import from phase-05). Do this on the machine you'll use in the theater.

---

## 1. Install the skills

```pwsh
# Windows
pwsh scripts/install_skill.ps1
# macOS/Linux:  ./scripts/install_skill.sh
```

- [ ] **1.1** It reports installing **eos-control** and **eos-syntax** to
       `~/.claude/skills/`.
- [ ] **1.2** `~/.claude/skills/eos-control/SKILL.md` and
       `~/.claude/skills/eos-syntax/SKILL.md` exist.

## 2. Register the MCP (stdio) and start a session

```pwsh
claude mcp add eos-mcp --scope user -- <abs path>\.venv\Scripts\eos-mcp-stdio.exe
```

(macOS: `.../.venv/bin/eos-mcp-stdio`.)

- [ ] **2.1** A new Claude Code session shows `eos-mcp` connected in `/mcp`,
       and the **eos-control** / **eos-syntax** skills are available.

## 3. Skill-driven dry run (talk to it like you would in the theater)

Point at Nomad on `127.0.0.1`. Use natural language and let the skill drive —
don't name tools yourself; the point is to test that the skill picks them.

> Connect to the console at 127.0.0.1 and load the show. What areas and
> fixtures do you see?

- [ ] **3.1** It connects, loads, and lists your real areas + fixtures
       (movers, LEDs, dimmers) — not a guess.

> Which fixtures in E3 can do color?

- [ ] **3.2** It calls `fixtures_with` and answers with the color-capable
       channels (not the dimmers).

> Make a warm sunset in E3 that fades up over 4 seconds, in the sandbox.

- [ ] **3.3** It builds a sandbox cue (warm/amber on E3's color fixtures),
       reports the cue number, and notes if color was skipped on any
       non-color fixture. **Nothing lands in the main show.**

> Fire it so I can see it.

- [ ] **3.4** The look appears on Nomad; the skill describes what should be
       visible.

> Show me the sandbox cues, then promote that one to main list 1, cue 90.

- [ ] **3.5** It lists the sandbox cue(s), and only **after you said to**,
       promotes to 1/90. Main list 1 was empty until this step.

## 4. Safety + cleanup

> clear_sandbox, and delete the test cue 1/90.

- [ ] **4.1** Sandbox emptied; `raw_command "Delete Cue 1 / 90 # #"` removes
       the promoted test cue. The skill never promoted or deleted anything
       without you asking.

## 5. Read the install guide as a new user

- [ ] **5.1** Skim `docs/install.md` — the OSC-enable, IP, register, and
       first-run steps match what you just did and read clearly for a theater
       you've never set up.

---

## Notes / feedback

<!-- Did the skill pick the right tools without being told? Did it respect the
sandbox boundary? Was anything in the workflow or install docs confusing or
wrong? This is the rehearsal for the real board (Phase 13). -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 12 manual test: signed off YYYY-MM-DD
```
