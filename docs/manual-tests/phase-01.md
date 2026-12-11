# Phase 1 — Manual test: Skeleton + OSC connect

This walks you through verifying Phase 1 end-to-end on Windows with ETC Nomad
acting as the offline console. Run each numbered step and tick the box once
you see the expected result. Capture anything surprising under **Notes /
feedback** at the bottom.

**Time required:** ~15 minutes.
**Prerequisites:** ETC Nomad installed on Windows; Python 3.12 venv set up in
`C:\path\to\eos-mcp\.venv` with `pip install -e ".[dev]"` already
done.

---

## 1. Enable OSC TCP on Nomad

> **Port note.** Eos exposes four OSC ports (UDP TX, UDP RX, TCP TX, TCP RX).
> We only use **TCP RX** — that's the port Eos *listens* on for our
> commands. Ignore the UDP fields entirely.
>
> **Why not 3032 (the documented default)?** Eos's own native
> console-control protocol is already bound on TCP 3032 on most installs,
> so OSC TCP can't reuse it. ETC's standard escape hatches:
>
> - **Port 3037 + SLIP framing (OSC 1.1)** — easiest, just check "Use TCP SLIP".
> - **Custom port (e.g. 9000) + OSC 1.0 framing** — what we use here.
>
> Our client defaults to port **9000** with **OSC 1.0** framing.

- [ ] **1.1** Launch ETC Nomad. Open a blank show (`File > New`).
- [ ] **1.2** Open `Settings` → `System Settings` → `Show Control` → `OSC` tab.
- [ ] **1.3** Enable **BOTH OSC RX and OSC TX**. Even on TCP (where replies
       travel on the same socket), Eos gates all `/eos/out/...` messages
       behind the TX toggle — without it, the console accepts your commands
       silently but never answers a ping.
- [ ] **1.4** Set **OSC RX TCP Port** to `9000`. Leave **Use TCP SLIP**
       unchecked (we use OSC 1.0 packet-length-header framing, not SLIP).
       Leave OSC TX TCP Port at its default — TCP replies come back on the
       inbound socket and don't use the TX port.
- [ ] **1.5** Make sure any **OSC Output Filter** is empty (or includes
       `/eos/out/*`). Filters are an allow-list applied per TCP connection
       and a non-empty filter can suppress the ping reply.
- [ ] **1.6** Click `Accept`.

Expected: Nomad's OSC indicator should show as active in the status bar.

## 2. Verify the port is open

In a PowerShell prompt:

```pwsh
Test-NetConnection 127.0.0.1 -Port 9000
```

- [ ] **2.1** `TcpTestSucceeded` is `True`.

If `False`, OSC RX TCP is not enabled correctly in Nomad — recheck step 1,
or pick a different port and update both Nomad's OSC RX TCP Port and the
`port=` argument in step 3.

## 3. Smoke-test the server (no Claude required)

Save the following as `scripts\smoke_phase1.py` (or paste into a Python REPL
launched via `.\.venv\Scripts\python.exe`):

```python
import asyncio
from eos_mcp.eos_osc import EosClient

async def main():
    client = EosClient("127.0.0.1", port=9000, mode="1.0")
    await client.connect()
    print("connected")
    print("ping token:", await client.ping(timeout=2.0))
    await client.close()
    print("closed")

asyncio.run(main())
```

Run from PowerShell:

```pwsh
cd C:\path\to\eos-mcp
.\.venv\Scripts\python.exe -m scripts.smoke_phase1
```

(Or paste the script content directly into an interactive REPL launched with
`.\.venv\Scripts\python.exe`.)

- [ ] **3.1** Output shows `connected`, then `ping token: <8 hex chars>`, then `closed`. No exceptions.

If the ping times out (most common error), the TCP connect succeeded but
Nomad isn't replying. Walk through these in order:
  - **OSC TX is disabled** — by far the most common cause. Re-check step 1.3.
    The TCP connect will succeed even with TX off, but Eos won't emit
    `/eos/out/ping`.
  - **Output filter blocking it** — re-check step 1.5. Filters are
    per-connection allow-lists; non-empty filters can silently drop the
    ping reply.
  - **Wrong framing** — Eos has "Use TCP SLIP" checked but our client is in
    OSC 1.0 mode. Either uncheck SLIP in Eos *or* set `EOS_MODE=1.1` before
    running the smoke script.
  - **Wrong port** — confirm Nomad's OSC RX TCP Port matches the `port=` arg.

## 4. Run the MCP server in Claude Code

Use the `claude mcp` CLI rather than hand-editing `~/.claude.json` — the CLI
puts the entry under the correct `mcpServers` key (top-level paste-edits
end up at the wrong nesting level and Claude silently ignores them).

- [ ] **4.1** Register the server at user scope so it's available in every
       Claude Code session, not just this directory. From PowerShell:

```pwsh
claude mcp add eos-mcp --scope user `
  "C:\path\to\eos-mcp\.venv\Scripts\eos-mcp-stdio.exe"
```

(We point at the installed `eos-mcp-stdio.exe` launcher instead of
`python -m eos_mcp.transports.stdio_main` — same effect, but avoids
Claude's CLI eating the `-m` flag as one of its own options.)

- [ ] **4.2** Verify the registration and health-check:

```pwsh
claude mcp list
claude mcp get eos-mcp
```

Expected: `eos-mcp` appears in the list with `✓ Connected`, and `get`
reports `Scope: User config` and `Status: ✓ Connected`.

- [ ] **4.3** Start a fresh Claude Code session in any directory. Run
       `/mcp` and confirm `eos-mcp` is listed and connected.

To remove it later: `claude mcp remove eos-mcp -s user`.

## 5. Drive the tools from Claude

Ask Claude (with Nomad still running):

> Use the `connect_console` tool with host `127.0.0.1` and port `9000`.

- [ ] **5.1** Tool result includes `status: "connected"` and an 8-character
       `ping_token`.

> Now call `ping_console`.

- [ ] **5.2** Tool result includes a new `token` (8 hex chars).

> Now call `probe_capabilities`.

- [ ] **5.3** Tool result includes a `supported` list (probably most/all of
       `patch_count`, `group_count`, `cuelist_count`, `color_palette_count`,
       `focus_palette_count`, `intensity_palette_count`, `beam_palette_count`,
       `preset_count`, `sub_count`, `magic_sheet_count`) and a `counts` map
       with at least `patch_count: 0` (since the show is empty).
- [ ] **5.4** The capabilities can also be fetched via the resource
       `eos://capabilities`.

> Call `disconnect_console`.

- [ ] **5.5** Tool result is `status: "disconnected"`.

## 6. Failure-mode check (intentional)

- [ ] **6.1** Disable OSC RX in Nomad and try `connect_console` again. The
       tool should error with a message containing "no ping reply".
- [ ] **6.2** Re-enable OSC RX and retry: `connect_console` succeeds again.

---

## Notes / feedback

<!-- Free-form. Anything surprising, slow, or confusing. Include exact Nomad
build number (Help > About) if you hit an OSC quirk. -->

-

## Sign-off

When all boxes above are checked, append a line to `PROGRESS.md` under
"Manual test sign-off":

```
- Phase 1 manual test: signed off YYYY-MM-DD
```
