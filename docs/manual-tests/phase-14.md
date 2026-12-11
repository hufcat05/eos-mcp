# Phase 14 manual test — dedicated OSC user (operator isolation)

Phase 14 moves ALL of the MCP's command-line and key traffic onto a dedicated
Eos user (default **user 2**, `EOS_MCP_OSC_USER`), with verification
correlated on that user's private echo. The point is that the MCP and a human
at the desk can work at the same time without clobbering each other — which
is exactly the part a script can't prove alone. Hence this manual test.

## Setup

No setup script needed — any show with a patched rig works (the bundled
`config/test_theater.asc` is fine). Nomad running, OSC RX TCP 9000 + TX on.

Automated pre-flight (run both; both must say PASS before the manual steps):

```pwsh
.\.venv\Scripts\python.exe -m scripts.probe_user_isolation
.\.venv\Scripts\python.exe -m scripts.verify_phase14
```

`verify_phase14` exercises the real MCP tools under user routing: connect
(reports `osc_user: 2`), reinterpretation detection, set+inspect, the sandbox
record/list/fire cycle, the Augment3D position readback (parser fix), and
step-effect creation. Expected: `RESULT: PASS (8/8 checks passed)`.

## Manual steps (human at the desk + MCP working simultaneously)

1. [ ] In the Nomad UI, **type a partial command and leave it unfinished** —
   e.g. click into the command line and type `Chan 21 At` (NO Enter).
2. [ ] In a Claude session (or by re-running `verify_phase14` in another
   terminal), have the MCP do real work: set channels, record a sandbox cue,
   fire it.
   **Expected:** your partial `Chan 21 At` is still sitting on the command
   line, untouched. (Before Phase 14, the MCP's traffic wiped it.)
3. [ ] Finish your command (`5 0 Enter`). **Expected:** chan 21 goes to 50 —
   your keystrokes and the MCP's commands never mixed.
4. [ ] Open the **Patch display** in the UI and stay there. Have the MCP
   record another sandbox cue. **Expected:** the cue records correctly
   (count grows) and your screen STAYS in Patch — the MCP's go-Live happens
   on its own user's display context, not yours.
5. [ ] The one documented exception: ask the MCP to create a **step-based
   effect** (`create_effect(target=953, effect_type="step")`). **Expected:**
   your visible display briefly jumps to the Effects editor and back — this
   path borrows the console user's display because the {Step Based} softkey
   only exists there (verified; the tool description warns about it). All
   other operations must not move your screen.
6. [ ] Cleanup: `clear_sandbox confirm=true`, delete the test effect
   (`raw_command "Delete Effect 953 # #"` from the Effects display or via
   the console UI).

## Notes / feedback

- The dedicated user is visible in the top corner of the command line as
  `[2]`-style user tags in multi-user displays; `connect_console` reports it
  as `osc_user`.
- Set `EOS_MCP_OSC_USER=0` to disable user routing (legacy single-line
  behavior) if a console setup ever requires it.
