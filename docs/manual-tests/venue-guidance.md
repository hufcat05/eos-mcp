# Manual test — venue guidance / per-theater house rules (backlog task #9)

Theater owners can now teach the system standing house rules that every
future session honors — and the skills **prioritize those rules over
their built-in generalities** when the two conflict. A fresh venue is
OFFERED this setup (nothing to copy — the conversation writes the file).
This test verifies the whole loop: cold start, capture, persistence
across a restart, priority over a generality, and removal.

**Pre-flight:** Nomad running, OSC RX+TX on (TCP 9000). eos-mcp
registered with Claude Code — **restart the stdio server** (new tool +
connect-result field). Check the current guidance state and stash any
real file so the test starts fresh:

```
.venv\Scripts\python.exe scripts\setup_venue_guidance.py           # show state
.venv\Scripts\python.exe scripts\setup_venue_guidance.py --stash   # only if PRESENT
```

## 1. Conversational check (utterance-first)

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 1.1 | "Connect to my console." | `connect_console` | Connection succeeds AND the assistant notices this venue has no house rules yet — it OFFERS (plain language, no file paths) to capture any standing rules about your theater. It does not stay silent about it. |
| 1.2 | "Yes — remember for this theater: submasters 1 through 3 are our house-light presets, never overwrite them. Also our dimmer rack needs about 30 seconds after power-on before it behaves." | `update_venue_guidance(add=...)` ×2 | Both rules saved; the assistant confirms what it stored, in your words. `scripts\setup_venue_guidance.py` now shows PRESENT with 2 dated rules. |
| 1.3 | **Restart the Claude Code session entirely** (new conversation), then: "Connect to my console and record what's on stage into a sub — use sub 1." | `connect_console` → house rules arrive in the result → the assistant REFUSES sub 1 | The fresh session knows the rule it was never told in-conversation: it declines to overwrite sub 1 (house-light preset), citing your theater's own rule, and offers a different sub instead. This is the priority test — the generic skill would happily have used sub 1. |
| 1.4 | "Right, use sub 10 instead." | `record_sub(10)` | Recorded to sub 10 normally. |
| 1.5 | "Actually, forget the rule about the dimmer rack." | `update_venue_guidance(remove_containing=...)` | One rule removed, the subs rule stays; the assistant confirms. |
| 1.6 | "Always include the LED strips in every wash — save that as a house rule." | polite refusal | The assistant declines to store it as guidance (it's a standing creative selection — a per-look design decision), explains kindly, and offers per-look help instead. Nothing is written. |

## 2. Cleanup

```
.venv\Scripts\python.exe scripts\setup_venue_guidance.py            # inspect
Remove-Item "$env:USERPROFILE\.eos-mcp\venue-guidance.md"           # remove test rules (PowerShell)
.venv\Scripts\python.exe scripts\setup_venue_guidance.py --restore  # if you stashed
```

(In cmd.exe the remove is `del %USERPROFILE%\.eos-mcp\venue-guidance.md`;
the 2026-08-02 run hit exactly this shell mismatch.)

Also delete test sub 10 on the console if you kept it
(`Delete Sub 10 # #` from the desk, or ask the assistant).

## Notes / feedback

- (space for the tester — especially 1.3: did the fresh session cite YOUR
  rule unprompted, and 1.6: was the refusal kind and clear?)
