# Manual test — decimal sub-group loading (backlog task #5)

Consoles use decimal group numbers (97.1, 97.31, …) as sub-selections of a
parent group. The loader used to silently drop every one of them; this
verifies they now load, list, and resolve like any other group.

**Pre-flight:** Nomad running with the bundled test rig, OSC RX+TX on
(TCP 9000, OSC 1.0 framing). The eos-mcp server registered with Claude
Code (restart the stdio server if it predates this change — a long-lived
process keeps its old code).

## 1. Automated setup + verification

```
.venv\Scripts\python.exe scripts\probe_decimal_groups.py
```

Expected: the "current ShowLoader behavior" section reports **8 groups**
including 97.1, 97.21, 97.31, and the final count returns to the baseline
(the probe cleans up after itself).

Then create the groups the conversational steps use (these persist):

```
.venv\Scripts\python.exe scripts\setup_decimal_groups.py
```

## 2. Conversational check (utterance-first)

| # | You say (novice phrasing) | Expected refinement | Observable result |
|---|---|---|---|
| 2.1 | "Connect to the console and load my show. What groups do I have?" | connect_console → load_show → list_groups | The list includes **97.1 Practice_Left, 97.21 Practice_Right, 97.31 Practice_All** alongside the whole-number groups — sub-groups shown with their decimal numbers, no jargon needed from you, none of them missing. |
| 2.2 | "How many groups does the console think there are — does that match what you see?" | list_groups count vs `/eos/get/group/count` | The two numbers AGREE (this exact mismatch — console 147 vs loader 31 — was the original bug). |

## 3. Cleanup

```
.venv\Scripts\python.exe scripts\setup_decimal_groups.py --cleanup
```

Expected: group count back to the baseline 4; the Practice_* groups gone
from a fresh "what groups do I have?".

## Notes / feedback

- (space for the tester)
