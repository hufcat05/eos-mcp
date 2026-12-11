# Install & run (live theater)

How to get eos-mcp driving a real Eos console (Ion Xe / Gio / Element) from
Claude Code. **The supported setup is one laptop**: Claude Code and eos-mcp
run on a laptop that is on the same network as the console. Claude Code
launches the MCP over stdio; the MCP reaches the board over OSC by its IP.
Nothing is exposed, no tunnel, no open ports.

```
 laptop: Claude Code ──stdio──> eos-mcp-stdio ──OSC/TCP──> Eos console
                      (same network as the console)
```

Claude Code itself needs the internet. Most lighting networks don't have it,
so the usual arrangement is a wired connection to the lighting network plus
Wi-Fi for the internet. That works as-is; just don't bridge the two.

Do a **dry run on Nomad first** (point at `127.0.0.1`) to shake out install
issues before touching the real board. A blank Nomad show has no patch — import
`config/test_theater.asc` (Browser → File → Import → USITT ASCII → **Custom
fixtures**) to give it movers/LEDs to drive, then re-enable OSC RX/TX. (On the
real board you use your own rig and the venue files onboarding creates.)

---

## 1. Prerequisites

- Python 3.12+ and git on the laptop.
- Claude Code installed (`claude` CLI) and signed in.
- The console reachable on the network (know its IP — see step 3).

## 2. Get the code & install

```bash
git clone https://github.com/hufcat05/eos-mcp.git
cd eos-mcp
python3 -m venv .venv
source .venv/bin/activate            # macOS/Linux
# .venv\Scripts\Activate.ps1         # Windows PowerShell
pip install -e ".[dev,http]"         # http extra is needed for the test suite
pytest -q                            # sanity: everything passes
```

## 3. Enable OSC on the console & find its IP

On the Eos console (or Nomad): **Setup → System Settings → Show Control →
OSC**:

- **OSC RX**: on, **TCP**, **"Use TCP SLIP" unchecked** (OSC 1.0 framing).
- **OSC TX**: on. Eos gates every `/eos/out/...` reply behind TX, even on TCP.
- **Note the OSC TCP port** shown there. Two values are common:
  - **3032** — what a real venue console typically has (the one real board
    this project has run on answered here). Use it as-is.
  - **9000** — the project's Nomad default. On Nomad, set the RX TCP port to
    9000 (Eos's native console protocol often holds 3032 on a PC install).
  Either works; you just have to tell `connect_console` which one (step 6).
  A desk quoting "OSC port 8000" is showing the **UDP** port — not our link.

The board's IP: **Setup → System → Network** (or `About`). On Nomad it's the
PC's IP; for a local dry run use `127.0.0.1`.

> **Loading or importing a show can silently turn OSC TX off** — Show Control
> settings ride in the show file. If TCP connects but nothing replies, re-check
> RX/TX here before suspecting anything else.

## 4. Install the skills

Four skills ship in `skill/`: **eos-onboard** (one-time theater setup),
**eos-control** (the everyday natural-language workflow), **eos-effects**
(the chases/rainbows/movement reference), and **eos-syntax** (an Eos
command-line reference). Install them into your Claude skills directory:

```bash
./scripts/install_skill.sh           # macOS/Linux
# powershell -File scripts\install_skill.ps1     # Windows
```

This copies them to `~/.claude/skills/<name>/SKILL.md`. Re-run after
updating the repo; restart Claude Code to pick up changes.

## 5. Register the MCP with Claude Code

```bash
claude mcp add eos-mcp --scope user -- /ABS/PATH/eos-mcp/.venv/bin/eos-mcp-stdio
```

Use the **absolute path** to the `eos-mcp-stdio` console script inside the
venv (`.venv\Scripts\eos-mcp-stdio.exe` on Windows). Confirm with
`claude mcp list`.

Optionally set defaults so you never have to say the address or port:

```bash
export EOS_MCP_CONSOLE_HOST=10.101.1.50   # the board's IP (omit for 127.0.0.1)
export EOS_MCP_CONSOLE_PORT=3032          # the OSC TCP port from step 3 (default 9000)
```

(Windows PowerShell: `$env:EOS_MCP_CONSOLE_HOST = "10.101.1.50"`, etc. Put
them in `~/.eos-mcp/.env` to make them permanent — see
`config/server.env.example`.)

## 6. First run

**Setting up a NEW theater?** Start a Claude Code session and say
**"help me set up my theater"**. The **eos-onboard** skill runs the one-time
commissioning conversationally (connect → discovery → areas/geometry → the
room's frame → house rules → verified by lighting each area while you watch)
and creates the venue files under `~/.eos-mcp/`. Tell it the board's IP and
OSC port if you didn't set the defaults above.

The sequence below is the everyday-session smoke check once a venue is set
up. Start a Claude Code session and say:

1. **"Connect to the console at `<board-ip>` port `<port>` and ping it."**
   → `connect_console` returns connected.
2. **"Load the show and tell me what areas and fixtures you see."**
   → `load_show` + `list_areas` + `list_capabilities`. **Confirm it lists
   your real fixtures** (movers, LEDs, dimmers) before going further.
3. **"Which fixtures in `<an area>` can do color?"** → `fixtures_with`.
4. **"Make a warm wash in `<area>` at 70% in the sandbox."**
   → `create_scene_in_sandbox` → records to list 99 only.
5. **"Fire the sandbox cue so I can see it."** → `fire_sandbox_cue`.
6. **"Show me the sandbox cues."** → `list_sandbox_cues`.
7. Only when you're happy: **"Promote it to main list 1 cue 90."**
   → `promote_sandbox_cues`. This is the first thing that touches the show.

To clean up a test: `clear_sandbox confirm true`, and delete any promoted
test cues with `raw_command "Delete Cue 1 / 90 # #"`.

## Safety recap

- AI cues live in sandbox list **99**; only `promote_sandbox_cues` reaches the
  show. Verify list 1 is untouched until you promote.
- Consider testing into an **empty/dark cue list** on the real board first.
- Offline programming only — never during a show.

## Troubleshooting

- **Connect times out / refused:** wrong IP, wrong port (try the other of
  3032 / 9000), or a firewall between the laptop and the board. The laptop
  must be on the console's network.
- **TCP connects but ping never replies:** OSC TX is off (show loads turn it
  off), or SLIP is checked when it shouldn't be. Fix at the desk, step 3.
- **Connected but `load_show` finds nothing:** wrong board IP, or the console
  has no patch.
- **Skill didn't load:** re-run the installer; check
  `~/.claude/skills/eos-control/SKILL.md` exists; restart Claude Code.
- **A new tool is "missing":** a long-lived stdio MCP keeps its startup tool
  set — fully exit and relaunch Claude Code after updating the repo.
- **Colors look wrong / missing:** confirm the fixture is color-capable
  (`fixtures_with`); dimmers can't take color by design.

## Other transports (parked)

A Streamable HTTP + OAuth transport (`eos-mcp-http`) and a Cloudflare Tunnel
guide exist for remote or phone access (`docs/cloudflare-tunnel.md`,
`docs/byod-plan.md`). They are built and smoke-tested but **not the
supported path** — the project assumes Claude Code on a laptop beside the
console.
