# Phase 16b manual test — ASCII cue-read fixes

Phase 16b fixes the USITT ASCII parser so imported shows read their cues
correctly. Four gaps, all driven off the export's own self-documenting banner
(`tests/fixtures/nomad_export.asc`, "! Cues" section):

1. **`$$ChanMove` vs `Chan`** — `$$ChanMove` lists intensity *moves* (channels
   that change this cue); `Chan` lists *tracked* levels. Both now parse, and each
   `CueLevel` carries `move` (True for a `$$ChanMove` entry).
2. **Level flag prefixes** — `b`/`c` = blocked / auto-blocked (level kept,
   `blocked=True`); `a`/`n`/`r`/`k` = asserted / nulled / released /
   block+assert which "do not have moves so the level should be ignored" → the
   entry is dropped.
3. **`$$TimeUp` / `$$TimeDown`** — full `fade delay useDefaultFade
   useDefaultDelay`. A use-default flag of `1` (or `M` = manual) means the stored
   literal is ignored in favor of the console default → parsed as `None`
   (`up_time`/`down_time`/`up_delay`/`down_delay`).
4. **`$$Hang` vs `$$Follow`** — distinct fields now: `follow` counts from the
   previous cue's START, `hang` from its COMPLETION (previously conflated).

## Automated pre-flight (must PASS)

Pure-parser coverage — no board needed:

```pwsh
.\.venv\Scripts\python.exe -m pytest tests/test_eos_ascii.py -q
```

Expected: all pass (token matrix for prefixes, `$$TimeUp/Down` use-default
matrix, ChanMove-vs-Chan, Follow-vs-Hang, plus the existing fixture tests).

## The one genuinely-manual step: export a show WITH cues

The ASCII **export** has no OSC trigger, so it's the single hand step. Everything
before it can be driven over OSC.

### Setup — build representative cues (OSC-automated)

Run the setup script — it builds the whole sequence in scratch cue list **95**
over OSC and reads each cue back to confirm the build (rule 2: no Eos CLI to
hand-type). It must print `PASS` before you export:

```pwsh
.\.venv\Scripts\python.exe -m scripts.setup_phase16b
```

It builds, in list 95, every form 16b parses on export:

| Cue | Form | Exercises |
| --- | --- | --- |
| 95/1 → 95/2 | tracked move (chan 2 moves, others track) | `$$ChanMove` vs `Chan` |
| 95/3 | chan 3 blocked + chan 1 asserted (both tracking) | `$$Param … 1@b` / `1@a` |
| 95/4 | up 4 / down 6, delay 1 | `$$TimeUp` / `$$TimeDown` literals |
| 95/5 | console-default time | use-default flag → `None` |
| 95/6 | follow 3s | `$$Follow` (from cue START) |
| 95/7 | hang 2s | `$$Hang` (from cue COMPLETION) |

The cues are left in place for the export; nothing is deleted.

### Export (MANUAL)

In Eos: **Browser → File → Export → United States Institute for Theatre
Technology (USITT) ASCII**. Save it into the repo as
`tests/fixtures/phase16b_cues.asc`.

## Verify the parser reads the real export

The saved export is committed as a regression fixture and asserted automatically:

```pwsh
.\.venv\Scripts\python.exe -m pytest tests/test_eos_ascii.py -k phase16b_real_export -q
```

Expected: PASS. To eyeball it directly:

```pwsh
.\.venv\Scripts\python.exe -c "from eos_mcp.eos_ascii import parse_ascii_file; s=parse_ascii_file('tests/fixtures/phase16b_cues.asc'); [print(c.num,'up',c.up_time,'dn',c.down_time,'dly',c.up_delay,'follow',c.follow,'hang',c.hang,'blocked',[l.chan for l in c.levels if l.blocked],'moves',[l.chan for l in c.levels if l.move]) for c in s.cues if c.list_num==95]"
```

What it confirms (each tied to a real record in the export):

1. [ ] cue 2 — chan 2 is a **move**, chans 1/3/4 **track**, and no channel is
   duplicated (Eos writes the FULL state in `Chan` too, not just tracked-only).
2. [ ] cue 3 — chan 3 `blocked=True`, level preserved (from `$$Param 3 1@b255`).
3. [ ] cue 3 — chan 1 **absent** (asserted: `$$Param 1 1@a255` → "not a move").
4. [ ] cue 4 — `up_time 4`, `down_time 6`, `up_delay 1`.
5. [ ] cue 5 — `up_time is None` (console default).
6. [ ] cue 6 `follow=3 hang=None`; cue 7 `hang=2 follow=None`.

> **Null / Release** have no direct channel command on this Eos build (Syntax
> Error when probed), so those flags are covered by the unit test against the
> USITT banner format, not by a live export.

## Notes / feedback

- The live export is the source of truth: it corrected two things the crafted
  unit tests had wrong — `Chan` carries the full state (moved channels appear in
  it too), and block/assert/null/release flags live on **`$$Param`**, never on
  the `Chan`/`$$ChanMove` lines. See `docs/eos-osc-findings.md`.
- 16b is **parser-only** — no new MCP tool. Parsed cues already surface via the
  `show://cues` resource on an ASCII `load_show(ascii_path=…)`.
