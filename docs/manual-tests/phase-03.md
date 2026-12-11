# Phase 3 — Manual test: USITT ASCII parser

Verifies that the MCP server can parse an Eos USITT ASCII (.asc) export
and that the parsed result matches a live OSC load of the same show.

**Time required:** ~10 minutes.
**Prerequisites:**

- Phase 2 signed off.
- Nomad on Windows with the Phase 2 patch still loaded (9 channels:
  1–4, 5, 10–12, 20; groups 1/5/9). If you've cleared it, re-run
  `python -m scripts.setup_phase2_patch` first.
- OSC RX TCP 9000 + OSC TX enabled (per phase-01).
- The Python venv set up and project installed editable.

> The format was reverse-engineered from a real export of your Nomad
> (`tests/fixtures/nomad_export.asc`), so the parser already matches
> your exact Eos 3.3.x output. This test confirms it end-to-end and
> on a fresh export.

---

## 1. Export the current show as USITT ASCII

Export is a Browser UI operation with no OSC equivalent (like profile
assignment), so this step is manual.

- [ ] **1.1** In Nomad: `[Displays]` → open the **Browser**.
- [ ] **1.2** Navigate: **File → Export → USITT ASCII**.
- [ ] **1.3** Choose a save location and filename you'll remember, e.g.
       `Desktop\phase3.asc`. Confirm. (If Nomad prompts for which data
       to include, accept the defaults.)
- [ ] **1.4** Note the full path to the saved file — you'll pass it to
       the tools below. On Windows the Desktop is usually
       `C:\Users\you\OneDrive\Desktop\phase3.asc` (OneDrive-redirected)
       or `C:\Users\you\Desktop\phase3.asc`.

## 2. Parse the export from the smoke script

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase3 "C:\Users\you\OneDrive\Desktop\phase3.asc"
```

(Substitute your actual export path.)

- [ ] **2.1** Output reports `channels: 9`, `groups: 3`, `cues: 0`
       (no cues recorded in this show).
- [ ] **2.2** The channel table lists chans 1–4, 5, 10–12, 20 with the
       right labels (5 = Lustr DSC, 10–12 = Mover 1/2/3, 20 = Strip
       Body) and addresses (101, 201–203, 301).
- [ ] **2.3** Channel 20 shows **2 parts** (addresses 301 and 351).
- [ ] **2.4** The group table lists groups 1, 5, 9 with the channel
       lists you set.

## 3. Diff the export against a live load (the key test)

This is the heart of Phase 3: confirm the ASCII parse matches what the
console actually reports over OSC. Drive it from Claude Code.

Ask Claude:

> Connect to the console at 127.0.0.1 port 9000, do a live `load_show`,
> then run `diff_ascii` with my export at
> `C:\Users\you\OneDrive\Desktop\phase3.asc`. Tell me if it matches.

- [ ] **3.1** `load_show` (live) returns `source: live`, `channels: 9`,
       `groups: 3`.
- [ ] **3.2** `diff_ascii` returns `match: true` with empty
       `live_only`, `ascii_only`, and `mismatches` lists for both
       channels and groups.

If `match` is false, the report tells you exactly which channels/groups
differ and on which field (label / address / parts / members). Share
that output with Claude and we'll reconcile the parser.

## 4. Load directly from ASCII (no console)

Confirm the ASCII path works as a standalone source. Still in Claude
Code, ask:

> Call `load_show` with `ascii_path` set to
> `C:\Users\you\OneDrive\Desktop\phase3.asc`, then `list_channels`
> and `list_groups`.

- [ ] **4.1** `load_show` returns `source: ascii`, `channels: 9`,
       `groups: 3`, `cues: 0`, and the export path.
- [ ] **4.2** `list_channels` and `list_groups` return the same data as
       the live load — but with no console connection required.

## 5. Cue parsing (using the bundled sample)

The exported show has no cues, so we verify cue parsing against the
bundled hand-built fixture. Ask Claude:

> Call `load_show` with `ascii_path` set to
> `C:\path\to\eos-mcp\tests\fixtures\sample_with_cues.asc`,
> then read the `show://cues` resource.

- [ ] **5.1** `load_show` returns `cues: 3`.
- [ ] **5.2** `show://cues` lists cues 1, 2, 2.5 with labels (Opening,
       Build, Half), up/down times, a follow time of 4 on cue 2, and
       per-channel levels.

---

## Notes / feedback

<!-- Anything surprising: export format quirks, fields the parser
missed, encoding issues, cue edge cases. If diff_ascii reported a
mismatch, paste it here. -->

-

## Sign-off

When all boxes are checked, append to `PROGRESS.md` under "Manual test
sign-off":

```
- Phase 3 manual test: signed off YYYY-MM-DD
```
