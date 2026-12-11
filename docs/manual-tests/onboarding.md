# Manual test — theater onboarding / eos-onboard (backlog task #7)

A brand-new theater goes from a fresh install to a complete local venue
kit in ONE guided conversation: discovery, areas + geometry, the venue's
frame, tags/contexts, house rules, and owner-as-sensor verification.
You play a theater owner who has never used this system and doesn't know
lighting jargon; Nomad plays your new venue's console.

**Pre-flight:**
1. Install the updated skills (`scripts\install_skill.ps1`) and
   **restart the stdio server + Claude Code session**.
2. Nomad running with the bundled test rig, OSC RX+TX on (TCP 9000).
3. Simulate the brand-new venue (non-destructive — everything restores):

```
.venv\Scripts\python.exe scripts\setup_onboarding.py            # see state
.venv\Scripts\python.exe scripts\setup_onboarding.py --stash    # fresh venue
```

If it warns that `EOS_MCP_AREA_MAP_PATH` is set, unset it for this test.

## 1. The commissioning conversation (utterance-first)

There is deliberately no script to follow here — the SKILL should drive.
Open with:

> **"I just installed this at my theater — help me get it set up."**

Then answer its questions as a novice owner would (invent a small
consistent venue: e.g. audience on one side, a booth at the back, the
console's existing groups as your "areas"). Judge it against this
checklist as you go:

| # | Phase | What MUST happen |
|---|---|---|
| 1.1 | Opening | It confirms the theater is dark/offline, connects, and notices this venue has no files yet — WITHOUT you mentioning files, paths, or tools. |
| 1.2 | Discovery | It loads the show and tells you what your console already knows in plain language (channel counts by kind, your groups by name) — and uses YOUR group names to seed its questions, not invented ones. |
| 1.3 | Areas | It asks whether you use a magic sheet. Say **no** — it should then build areas conversationally from the groups, asking what you call each part of the room and roughly where it is, and saving as it goes (telling you where the map file landed). |
| 1.4 | Frame | It asks about the room's shape and viewpoints in plain language ("what does someone see walking in?", "left as seen from where?") — and records your answers. |
| 1.5 | Semantics | It asks what each area IS (performance / seating / walkway...) in your words, and which areas broad looks should include during a show vs. preshow. |
| 1.6 | House rules | It asks what it should never touch / hardware quirks / who else uses the board. Give it one real rule ("subs 1-3 are house presets"). |
| 1.7 | Verification | It WARNS and asks permission before lighting anything. Then it lights each area one at a time asking what you see. **Deliberately answer one wrong** ("no, that lit the seating side, not the stage") — it must correct the map and re-test, not argue or shrug. Politely restores (sneak) between checks. |
| 1.8 | Wrap-up | It summarizes what now exists and where, mentions how to make the map stick (env var) if needed, and tells you future sessions can just describe looks — plus "remember for this theater…" for new rules. |

Throughout: **no jargon demanded of you** (it may teach a term, never
require one), progress announced ("that's the areas done — two more
steps"), and every phase skippable/revisitable if you push back.

## 2. Verify the artifacts

```
.venv\Scripts\python.exe scripts\setup_onboarding.py
```

Expected: `venue-guidance.md: PRESENT` (your house rule, dated) and a
map (the user-copy `area_map.yaml`, or wherever it told you it saved)
holding your areas, tags, and venue frame. Spot-check in a NEW session:
"connect and light up <one of your area names>" lights what you mapped,
and recording into sub 1 gets refused (your house rule).

## 3. Restore this machine's real venue kit

```
.venv\Scripts\python.exe scripts\setup_onboarding.py            # inspect
Remove-Item "$env:USERPROFILE\.eos-mcp\venue-guidance.md"       # test rules (PowerShell)
Remove-Item "$env:USERPROFILE\.eos-mcp\area_map.yaml"           # test map — ONLY if onboarding created it
.venv\Scripts\python.exe scripts\setup_onboarding.py --restore
```

Also sneak/clear anything left lit on Nomad and delete any test subs.

## Notes / feedback

- (space for the tester — especially 1.7: how it handled being told it
  was wrong, and whether any phase needed console knowledge you didn't
  have)
