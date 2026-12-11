# Phase 7 — Manual test: Direct channel commands (capability-aware)

Verifies `set_channels` drives intensity, color, and focus on the real
rig — color via Eos's native `Hue/Saturation` engine (cross-fixture), with
capability awareness (warns when a fixture can't do a requested param).

**Time required:** ~10 minutes.
**Prerequisites:**
- Phase 6 signed off.
- Mixed rig patched (dimmers, LED on 5, MAC Auras 10-13, strips 21-23).
  Nomad OSC RX 9000 + TX on.

---

## 1. Intensity, color, focus from the smoke script

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase7
```

- [ ] **1.1** No command-line errors.
- [ ] **1.2** On Nomad Live/Augment3D: dimmers 1-4 at 50%; the LED and
       MAC Auras show distinct colors; a mover is panned/tilted.
- [ ] **1.3** Release with `python -m scripts.cleanup_phase7`.

## 2. Color across fixture types (the key check)

Each color is set via the default `Hue/Saturation` method (Eos maps it to
each fixture's own engine — no per-fixture color math on our side).

From Claude Code (restart it first so the server reloads Phase 7 tools):

> Connect 127.0.0.1:9000, load_show, then set_channels for channel 10
> intensity 100 color "red", then channel 11 color "green", channel 12
> color "blue", channel 13 color "amber".

- [ ] **2.1** Each `set_channels` returns a `commands` list with TWO
       entries — an `At` command and a separate `Hue/Saturation` command
       (color is its own command by design).
- [ ] **2.2** On Nomad the four MAC Auras show red / green / blue / amber.
       (Amber ≈ Red 100 / Green ~40 / Blue 0.)
- [ ] **2.3** Set a ColorSource strip (e.g. channel 21) to "cool" — it
       takes the color too (same Hue/Saturation method, different engine).

## 3. Color by color temp and hex

> set_channels channel 5 color "3200k", then channel 5 color "#00ccff".

- [ ] **3.1** "3200k" gives a warm white-ish look; "#00ccff" gives cyan.

## 4. Capability-aware warnings

> set_channels channels [1,2] (dimmers) color "red".

- [ ] **4.1** The result includes a `warnings` entry noting the dimmers
       have no color (Eos ignores the color; the command still sends the
       intensity). This is the capability model catching a mismatch.

## 5. Target by area

> set_channels area "USR" intensity 80 color "lavender".

- [ ] **5.1** Resolves USR to the MAC Auras and sets them lavender at 80%.

## 6. apply_palette and raw_command

> apply_palette kind "fp" num 1 channels [10]   (if you have focus palettes)
> raw_command text "Chan 1 At Full"

- [ ] **6.1** `apply_palette` recalls the palette onto the channel.
- [ ] **6.2** `raw_command` sends the literal command (chan 1 to full).

---

## Notes / feedback

<!-- Any fixture where color/intensity/focus didn't land? Note the model
and the command shown in the tool's `commands` output. -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 7 manual test: signed off YYYY-MM-DD
```
