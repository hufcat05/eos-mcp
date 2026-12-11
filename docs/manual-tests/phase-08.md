# Phase 8 — Manual test: Sandbox cue lifecycle

Verifies the safety boundary: AI cues are recorded into a **sandbox cue
list (99)**, previewed, and only reach the main show via an explicit
**promote**. Nothing touches the main list until you say so.

**Time required:** ~10 minutes.
**Prerequisites:** Phase 7 signed off. Full rig patched. Nomad OSC up.

---

## 1. Full lifecycle via the smoke script

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase8
```

This records two sandbox cues, lists them, fires one, promotes to a
scratch main-list range (1/90-91), then **cleans everything up**.

- [ ] **1.1** Output shows two cues recorded (1 "Warm Front", 2 "Cool
       Cyc" with up/down times), the fire command, and the promote
       commands.
- [ ] **1.2** No errors. After it finishes, the sandbox list and the
       promote targets are gone (it cleans up after itself).

## 2. Drive the lifecycle from Claude Code

> **Note:** `set_channels` and `record_sandbox_cue` now switch the console
> to **Live** automatically before acting. Recording only works from Live
> (recording from Blind silently captures nothing — see
> `docs/eos-osc-findings.md`), so you no longer have to be in Live first;
> expect the console to jump to the Live display when these tools run.

**Restart Claude Code** so the eos-mcp server loads the Phase 8 tools.
Then ask:

> Connect to 127.0.0.1:9000. Set channels 10-13 to red at full, then
> record_sandbox_cue label "Red Movers" up 3. Then set channels 21-23
> to blue at 80, record_sandbox_cue label "Blue Cyc" up 5. Then
> list_sandbox_cues.

- [ ] **2.1** Each `record_sandbox_cue` returns the cue number used
       (1, then 2) and `sandbox_list: 99`.
- [ ] **2.2** `list_sandbox_cues` shows both cues with labels + times.

> Now fire_sandbox_cue 1, then fire_sandbox_cue 2.

- [ ] **2.3** On Nomad you see the sandbox cues play back (red movers,
       then blue cyc) — live preview from list 99.

## 3. Safety: nothing in the main list yet

> Read the resource sandbox://current. Then tell me how many cues are in
> main list 1 (you can use raw_command-free: just check — the sandbox is
> list 99, main is list 1).

- [ ] **3.1** `sandbox://current` shows the two cues in list 99.
- [ ] **3.2** The main list (1) is still empty — the AI work has not
       touched the show.

## 4. Promote (the only path to the main show)

> promote_sandbox_cues with mapping {"1": [1, 80], "2": [1, 81]}.

- [ ] **4.1** Returns the two Copy_To commands.
- [ ] **4.2** Main list 1 now has cues 80 and 81 (the promoted looks).
       This only happened because you explicitly asked.

## 5. Clear the sandbox

> clear_sandbox confirm true.

- [ ] **5.1** Requires `confirm: true` (without it, it refuses).
- [ ] **5.2** After clearing, `list_sandbox_cues` returns 0 cues; the
       promoted cues in list 1 (80, 81) are untouched.

## 6. Cleanup

Remove the promoted test cues from your main list when done:

> raw_command "Delete Cue 1 / 80 # #"   (the double # confirms)
> raw_command "Delete Cue 1 / 81 # #"

- [ ] **6.1** Main list 1 is empty again.

---

## Notes / feedback

<!-- Did record/fire/promote/clear behave? The delete confirm is a double
'#' in one command (a separate '#' does NOT confirm — a quirk we hit).
Note anything odd. -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 8 manual test: signed off YYYY-MM-DD
```
