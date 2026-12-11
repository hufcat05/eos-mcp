# Phase 9 — Manual test: Natural-language scene tool

This is the payoff phase: *"make a sunset in E3"* becomes a real sandbox cue.
The tool (`create_scene_in_sandbox`) resolves each area, figures out which
fixtures there can take color, applies your chosen colors/levels (color only
to the color-capable fixtures, intensity to all), blacks out first so the cue
is self-contained, and records ONE sandbox cue. Nothing reaches the show
until you promote.

**Time required:** ~12 minutes.
**Prerequisites:** Phase 8 signed off. The mixed rig from
`config/test_theater.asc` imported (see phase-05). Nomad OSC up (RX 9000 / TX).

---

## 1. Setup + smoke

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.setup_phase9
.\.venv\Scripts\python.exe -m scripts.smoke_phase9
```

The setup script blacks out the rig and clears sandbox list 99. The smoke
then builds a "Sunset E3" scene through the real MCP tool and reads the rig
back.

- [ ] **1.1** Setup prints `sandbox list 99 cleared (now 0 cues)`.
- [ ] **1.2** Smoke prints `color-capable in E3: [5, 10]` and a
       `create_scene_in_sandbox ->` block whose commands are: a
       `Go_To_Cue Out Time 0 #` blackout, intensity on E3 (`Chan 5 + 10 At
       85 #`) and Cyc (`Chan 21 Thru 23 At 40 #`), and color as separate
       commands (`... Hue 29.6 Saturation 100 #`, `... Hue 12 ...`).
- [ ] **1.3** It reports `sandbox now has 1 cue(s): [(1.0, 'Sunset E3')]`
       and the live intensity readback shows `chan 5: intens=85`,
       `chan 10: intens=85`, `chan 21: intens=40`.
- [ ] **1.4** (Optional, color proof) Run
       `.\.venv\Scripts\python.exe -m scripts.probe_scene_color_readback` —
       it should report `hue` near 29.6 for chans 5/10 (amber) and near 12
       for chan 21 (deep orange), read from `/eos/out/color/hs`.

## 2. Drive it from Claude Code

**Restart Claude Code** so the server loads the Phase 9 tool, then ask in
natural language:

> Connect to 127.0.0.1:9000 and load the show from
> config/test_theater.asc. Then make a warm sunset in E3 that fades up over
> 4 seconds — put it in the sandbox.

- [ ] **2.1** Claude resolves E3, checks which fixtures there have color
       (`fixtures_with color area E3` → 5, 10), then calls
       `create_scene_in_sandbox` with a warm/amber look.
- [ ] **2.2** The result reports the sandbox cue number and the per-layer
       channels. It did NOT touch the main show.

> Fire the sandbox cue so I can see it.

- [ ] **2.3** On Nomad, E3's fixtures (chan 5 LED + chan 10 mover) come up
       warm/amber at the chosen level. (Watch the Live channel display or a
       magic sheet.)

## 3. Capability awareness (color only where it fits)

> Make a deep blue wash across DSL and DSR at 70 percent in the sandbox,
> labeled "Blue Front".

DSL/DSR are the conventional dimmers (chans 1–4), which have no color.

- [ ] **3.1** The tool's `warnings` note that color was skipped on the
       non-color dimmers, but intensity still applied (they come up at 70%).
- [ ] **3.2** No error — the dimmers dim; color is simply not sent to them.

## 4. Review + promote (the only path to the show)

> Show me the sandbox cues, then promote the sunset to main list 1 cue 90.

- [ ] **4.1** Claude lists the sandbox cues (use the `cue_review` workflow).
- [ ] **4.2** After your go-ahead, it promotes only what you named into
       list 1 / 90. The other sandbox cues stay in 99.

## 5. Cleanup

> clear_sandbox confirm true. Then delete cue 1 / 90 with a raw command.

- [ ] **5.1** Sandbox is empty; the promoted test cue is removed
       (`raw_command "Delete Cue 1 / 90 # #"`).

---

## Notes / feedback

<!-- Did the natural-language scene land correctly? Was color applied only to
color-capable fixtures? Anything off about area resolution, fades, or the
blackout-first behavior? -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 9 manual test: signed off YYYY-MM-DD
```
