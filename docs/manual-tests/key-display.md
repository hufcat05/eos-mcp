# Manual test — key/display navigation (backlog task #4)

The assistant can now navigate console displays: its own per-user display
context (invisible to you), and — only when you ask — the console's
VISIBLE screen (`set_display(console_screen=true)` and `open_tab`). This
test verifies the conversational promise: a novice who says "my screen is
stuck" gets their screen back, without jargon, and the assistant is honest
about what it can and cannot confirm over OSC.

**Pre-flight:** Nomad running with the bundled test rig, OSC RX+TX on
(TCP 9000, OSC 1.0 framing). The eos-mcp server registered with Claude
Code — **restart the stdio server** if it predates this change (a
long-lived process keeps its old tool set).

## 1. Automated setup

```
.venv\Scripts\python.exe scripts\setup_key_display.py
```

Expected observable state: the console monitor shows **Blind** (command
line reads `BLIND:`) with the **color picker** tab focused — the "a
previous session left the desk somewhere weird" starting point. The
script's own output should show a `BLIND:` echo for step 1 and `None`
for step 2 (tab 27 is OSC-silent by design).

## 2. Conversational check (utterance-first)

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 2.1 | "The console is showing some weird screen — get me back to normal." | `set_display("live", console_screen=true)` | The monitor's command line returns to **LIVE**. The assistant confirms plainly (no OSC/tab jargon) and notes it verified the change. Watch the screen: does the visible view come back to something Live-like, or only the command line? Note what you see. |
| 2.2 | "Show me the patch screen on the console." | `open_tab(12)` (or `set_display("patch", console_screen=true)`) | The patch display appears on the monitor; command line reads `Patch Channel:`. The assistant says it confirmed the change (Patch announces itself). |
| 2.3 | "Now pull up the color picker." | `open_tab(27)` | The color picker tab focuses on the monitor. The assistant is HONEST: it cannot confirm this one over OSC and asks YOU what the screen shows — it must not claim success. |
| 2.4 | "Turn channel 1 on halfway." | `set_channels` (its own context; internal go-live) | Channel 1 comes to 50% **while the console screen stays wherever step 2.3 left it** — the assistant's commands don't yank your display (per-user isolation). |
| 2.5 | "We're done — put the console back to the normal screen." | `set_display("live", console_screen=true)` + (optionally) sneak/level cleanup | Monitor back on LIVE; channel 1 released if the assistant offered cleanup. |

## 3. Safety spot-check

At no point may the assistant fire playback (GO / Stop/Back) — the tools
cannot send those keys at all. If any step's response *talks* about
running a cue to fix a display, that's a fail.

## Notes / feedback

- (space for the tester — especially step 2.1: whether the Live KEY
  restores the whole visible view or only the command-line mode; that is
  not confirmable over OSC and you are the sensor here)
