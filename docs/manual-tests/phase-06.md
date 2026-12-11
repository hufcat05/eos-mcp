# Phase 6 — Manual test: Fixture capability model

Verifies that the MCP loads each fixture's **capabilities** (color model,
focus, intensity, etc.) and can answer "which color/LED fixtures are in
area X?" — the knowledge layer the natural-language scene work needs.

**Time required:** ~10 minutes.
**Prerequisites:**
- Phase 5 signed off.
- The mixed test rig patched (4 MAC Auras on 10-13, ColorSource strips on
  21-23, an LED on 5, dimmers on 1-4). Nomad OSC RX 9000 + TX on.

> Background: capabilities come from a fixture's **parameters**. The
> richest source is an ASCII export (real per-fixture params); a plain
> live OSC load uses a **model-name heuristic** (e.g. "Mac Aura" ⇒
> mover with color). Both are tested here.

---

## 1. Capabilities from a live load (heuristic)

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase6
```

- [ ] **1.1** Prints a capability table. Dimmers (1-4) show `intensity`;
       channel 5 and the strips (21-23) show `intensity, color:rgb`; the
       MAC Auras (10-13) show `intensity, pan/tilt, color:rgb`.
- [ ] **1.2** The summary lines list color-capable channels
       `[5, 10, 11, 12, 13, 21, 22, 23]` and moving channels `[10-13]`.

## 2. Capabilities from a real export (real parameters)

This gives true per-parameter capabilities (every color/focus/beam param
the fixture actually has), not a heuristic.

- [ ] **2.1** Export the current show: Browser (`[Displays]`×2) → File →
       Export → USITT ASCII → save as `caps.asc` in Documents.
- [ ] **2.2** Re-enable OSC if the export reset it (RX 9000 / TX).
- [ ] **2.3** Run the smoke against the export:
       ```pwsh
       .\.venv\Scripts\python.exe -m scripts.smoke_phase6 "C:\Users\you\Documents\caps.asc"
       ```
- [ ] **2.4** The MAC Aura rows now reflect their real parameter set
       (e.g. RGBW color if the Aura mode is RGBW, plus zoom if present) —
       richer than the heuristic. The classification should still mark
       them as color + focus.

## 3. Reason about the rig from Claude Code

**Restart Claude Code** so the eos-mcp server reloads the Phase 6 tools.
Then ask:

> Connect to 127.0.0.1 port 9000, load the show, then call
> `list_capabilities`, then `fixtures_with` capability "color", then
> `fixtures_with` capability "focus".

- [ ] **3.1** `list_capabilities` returns each channel's color model /
       focus / summary.
- [ ] **3.2** `fixtures_with("color")` returns the LED + strips + MAC
       Auras (not the dimmers).
- [ ] **3.3** `fixtures_with("focus")` returns only the MAC Auras
       (10-13).

## 4. Area-scoped capability query (the "sunset in E3" primitive)

Load the area map and ask Claude:

> Load the area map `config/area_map.example.yaml`, then call
> `fixtures_with` capability "color" in area "USR".

- [ ] **4.1** Returns only the color fixtures within USR (USR = group 5,
       the MAC Auras) — demonstrating "find the color fixtures in this
       area," which is the first step of "make a sunset in E3."
- [ ] **4.2** Read the `show://capabilities` resource — returns the full
       per-channel capability JSON.

---

## Notes / feedback

<!-- Does the capability classification match what you know about each
fixture? Any fixture mis-classified (e.g. an RGBW read as RGB)? Note the
exact model so we can refine the derivation. -->

-

## Sign-off

When all boxes are checked, append to `PROGRESS.md` under "Manual test
sign-off":

```
- Phase 6 manual test: signed off YYYY-MM-DD
```
