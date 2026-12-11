# Phase 5 — Manual test: Spatial resolver + palette inference

Verifies the second area-resolution layer: when an area isn't in the
YAML map, the resolver infers it from a focus/color palette whose label
matches the area name, returning that palette's channels.

**Time required:** ~15 minutes (most of it one-time rig setup).
**Prerequisites:**
- Phase 4 signed off.
- Nomad on Windows, OSC RX TCP 9000 + TX enabled.
- Python venv set up and project installed editable.

> Palette inference needs fixtures with focus/color parameters (movers,
> LEDs) — a focus palette only captures channels that have pan/tilt. The
> reusable `config/test_theater.asc` rig provides them.

---

## 1. One-time: import the mixed-rig test theater

This gives you movers (pan/tilt) and an LED (color) so palettes capture
real channels. Skip if you already imported it.

- [ ] **1.1** Browser → **File → Import → USITT ASCII**.
- [ ] **1.2** Select **`test_theater.asc`** (it's deployed to your
       Documents folder; the source lives in `config/`).
- [ ] **1.3** Choose **Custom fixtures** when prompted (NOT Library —
       Library mode mis-matches the fixtures).
- [ ] **1.4** Let it import. Then re-check Setup → System Settings →
       Show Control → OSC: confirm **RX TCP Port 9000** and **TX** are
       still on (importing a show can reset OSC).

Expected rig: chans 1-4 dimmers, 5 RGB LED (Lustr DSC), 10-12 movers
(Mover 1-3), 20 multipart dimmer; groups 1/5/9.

## 2. Record area-named palettes on the movers (automated over OSC)

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.setup_phase5_palettes
```

- [ ] **2.1** Runs with no errors. It records focus palettes DSC / USR /
       E3 on the movers and color palettes Warm / Cool.

## 3. Verify palette loading + inference (smoke script)

```pwsh
.\.venv\Scripts\python.exe -m scripts.smoke_phase5
```

- [ ] **3.1** Reports `palettes: 5` (3 focus + 2 color).
- [ ] **3.2** Each palette lists the mover channels it captured, e.g.
       `fp 1 'DSC' channels=[10]`, `fp 2 'USR' channels=[10, 11, 12]`.
- [ ] **3.3** The inference block resolves `DSC`, `USR`, `E3` to channel
       lists with `source=palette`, and `nowhere` is unresolved.

## 4. Drive it from Claude Code (full chain)

**Restart Claude Code first** so the eos-mcp server reloads the Phase 5
code (palette tools). Then ask:

> Connect to the console at 127.0.0.1 port 9000, run `load_show`, then
> `list_palettes`, then `resolve_area` for "USR", then `resolve_area`
> for "DSC". Report the source and channels for each.

- [ ] **4.1** `load_show` reports a non-zero `palettes` count.
- [ ] **4.2** `list_palettes` shows the focus + color palettes with their
       channels.
- [ ] **4.3** `resolve_area("USR")` returns `source: palette`,
       `palette_kind: fp`, and the mover channels.
- [ ] **4.4** `resolve_area("DSC")` resolves (palette or, if you've also
       loaded the area map, YAML — YAML wins when both match).

## 5. YAML-beats-palette precedence (optional)

> Load the area map and confirm the YAML layer takes priority over a
> same-named palette.

- [ ] **5.1** After `load_area_map` with `config/area_map.example.yaml`,
       `resolve_area("DSC")` returns `source: yaml` (the YAML area wins
       over the "DSC" focus palette).

---

## Notes / feedback

<!-- The by-type breadth nuance: focus palettes recorded on a subset of
movers may report all movers of that type (e.g. USR shows 10,11,12).
That's expected Eos by-type behavior; the YAML map is the precise layer.
Note anything else surprising. -->

-

## Sign-off

When all boxes are checked, append to `PROGRESS.md` under "Manual test
sign-off":

```
- Phase 5 manual test: signed off YYYY-MM-DD
```
