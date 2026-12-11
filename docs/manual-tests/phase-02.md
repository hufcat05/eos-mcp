# Phase 2 — Manual test: Patch + groups read

Verifies that the MCP server can pull the console's patch and groups via
OSC and that Augment3D XYZ positions round-trip when present.

**Time required:** ~10 minutes (most of the Nomad setup is automated).
**Prerequisites:**

- Phase 1 signed off.
- Nomad on Windows running with OSC RX TCP 9000, OSC TX enabled,
  OSC 1.0 framing (per phase-01 doc).
- A blank show open in Nomad: `File > New`.
- The Python venv at `eos-mcp\.venv\` is set up and the project is
  installed editable (`pip install -e ".[dev,script]"`).
- The `eos-syntax` Claude skill installed so Claude can help you with
  console keystrokes if anything misbehaves:
  ```pwsh
  .\scripts\install_skill.ps1
  ```

---

## 1. Auto-set-up the patch and groups via OSC

The patching and group recording for this phase are driven entirely by
an OSC script — no command-line typing required.

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.setup_phase2_patch
```

The script will:

- Switch Nomad to the **Patch** display (via OSC key emulation).
- Patch:
  - chans **1–4** → DMX addresses 1–4 (default dimmer profile).
  - chan **5** → address 101, label `Lustr DSC`.
  - chans **10–12** → addresses 201–203, labels `Mover 1`, `Mover 2`, `Mover 3`.
  - chan **20** → address 301, label `Strip Body`, plus part 2 at address 351.
- Switch back to **Live**.
- Record three groups: 1 `Conventionals` (chans 1–4), 5 `Movers`
  (chans 10–12), 9 `Mixed` (chans 1, 5, 10, 20).

- [ ] **1.1** Script runs to completion with no Python tracebacks.
- [ ] **1.2** In Nomad's Patch display, channels 1–4, 5, 10–12, 20 all
       appear with the addresses listed above. (Channel 20 may show as a
       single part if Nomad lost the selection between OSC calls —
       that's a known cosmetic quirk and not a failure; the loader's
       multi-part code path is exercised by unit tests separately.)
- [ ] **1.3** `[Live]` shows 9 channels (1–4, 5, 10, 11, 12, 20) with
       their labels.
- [ ] **1.4** `[Group] [Group]` opens the Group List and shows the three
       groups with the right channel membership.

> Why no fixture-type selection? The `{Type}` softkey flow is UI-driven
> and fixture-profile names vary by Eos library version, so we keep all
> channels on the default dimmer profile. Augment3D placement (step 2)
> works on dimmers just as well as on Lustrs.

## 2. Augment3D positions — STRETCH GOAL, not required for Phase 2

**Skip this step.** Augment3D XYZ has been moved to a stretch goal (see
the plan file's "Stretch goals" section). Two reasons:

1. Fixtures only render in Augment3D if their profile is a `+3D` library
   entry, and profile assignment is a CIA-only UI operation with no OSC
   path — so it can't be automated.
2. The Augment3D editor's placement UX is slow and fiddly, and the
   payoff (geometric area resolution) isn't needed until much later.
   Spatial reasoning in v1 uses YAML area maps + focus-palette name
   inference instead (Phases 4–5).

The XYZ-parsing code path is fully covered by unit tests against canned
`/eos/out/get/patch/<chan>/<part>/augment3d/position/list/2/...`
messages — see `test_parse_patch_single_part_with_all_chunks`. So the
loader is ready for XYZ whenever a show actually has it; we just don't
gate Phase 2 on the painful manual setup.

For Phase 2, every channel reports `position: null`, which itself
verifies the loader's missing-position path.

## 3. Verify the loader from the smoke script

```pwsh
.\.venv\Scripts\python.exe -m scripts.smoke_phase2
```

- [ ] **3.1** `channels: 9`, `groups: 3`.
- [ ] **3.2** Channels table lists chans 1–4, 5, 10–12, 20 with their
       labels (5 = Lustr DSC, 10–12 = Mover 1/2/3, 20 = Strip Body;
       1–4 unlabeled).
- [ ] **3.3** All channels show **no `XYZ=`** suffix (Augment3D skipped
       per step 2 — this verifies the loader's no-position path).
- [ ] **3.4** Groups table lists 1 / Conventionals, 5 / Movers,
       9 / Mixed with `channels=[1, 2, 3, 4]`, `channels=[10, 11, 12]`,
       `channels=[1, 5, 10, 20]`.

If the loader hangs or returns 0 channels:
- Re-run `python -m scripts.smoke_phase1` first to confirm the OSC link
  is still healthy. If ping times out, redo step 1.3/1.5 from phase-01
  (OSC TX enabled, no output filter blocking).
- Check Eos's OSC Output Filter — replies for patch queries land on
  `/eos/out/get/patch/*`; a restrictive filter would silently drop them.

## 4. Verify the same flow from Claude Code

Start a fresh Claude Code session (any directory). Ask Claude:

> Use the `connect_console` tool with host `127.0.0.1` and port `9000`,
> then `load_show`, then `list_channels` with no filter, then
> `list_groups`, then `query_patch` for channel 5 part 1, and finally
> `query_patch` for channel 999 part 1. Report each tool's result.

- [ ] **4.1** `connect_console` returns `status: connected` with a
       ping_token.
- [ ] **4.2** `load_show` returns `channels: 9` (or 10), `groups: 3`,
       plus a `loaded_at` ISO timestamp.
- [ ] **4.3** `list_channels` returns each channel with `num`, `label`,
       `type` (`"Generic Dimmer"`), `address`, and `position: null`.
- [ ] **4.4** `list_groups` returns the three groups with correct
       channel lists.
- [ ] **4.5** `query_patch(channel=5, part=1)` returns `found: true`,
       `label: "Lustr DSC"`, `address: 101`, `position: null`.
- [ ] **4.6** `query_patch(channel=999, part=1)` returns
       `found: false`.

## 5. Resource fetch

Still in Claude Code:

> Read the `show://patch` and `show://groups` resources and tell me the
> channel and group counts in each.

- [ ] **5.1** `show://patch` returns JSON with `channels: [...]` of
       length 9 (or 10) and a `loaded_at` timestamp.
- [ ] **5.2** `show://groups` returns JSON with `groups: [...]` of
       length 3.

---

## Notes / feedback

<!-- Anything surprising about timing, field values, missing data, or
how the channels look in Claude's response. -->

-

## Sign-off

When all boxes above are checked, append to `PROGRESS.md` under
"Manual test sign-off":

```
- Phase 2 manual test: signed off YYYY-MM-DD
```
