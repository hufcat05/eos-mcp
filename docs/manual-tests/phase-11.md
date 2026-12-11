# Phase 11 — Manual test: Remote access (HTTP + OAuth + Cloudflare Tunnel)

Verifies the MCP is reachable remotely with auth: a static **bearer token**
for Claude Code, and full **OAuth 2.1 + PKCE** for the Claude.ai app, exposed
through a **Cloudflare Tunnel**.

**Time required:** ~25 minutes (most of it Cloudflare/connector setup).
**Prerequisites:** repo installed with the `http` extra
(`pip install -e ".[http]"`). A console connection is NOT needed for the auth
layer; you can run this entirely on Windows + the local server first.

---

## 1. Local auth layer (no tunnel yet)

Generate two secrets:

```pwsh
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Start the server in `both` mode (one terminal):

```pwsh
$env:EOS_MCP_AUTH_MODE="both"
$env:EOS_MCP_BEARER_TOKEN="<secret 1>"
$env:EOS_MCP_APPROVAL_PASSWORD="<secret 2>"
$env:EOS_MCP_PUBLIC_URL="http://127.0.0.1:8000"
.\.venv\Scripts\python.exe -m eos_mcp.transports.http_main
```

In a second terminal, run the smoke (same secrets in env):

```pwsh
$env:EOS_MCP_BEARER_TOKEN="<secret 1>"; $env:EOS_MCP_APPROVAL_PASSWORD="<secret 2>"
$env:EOS_MCP_PUBLIC_URL="http://127.0.0.1:8000"
.\.venv\Scripts\python.exe -m scripts.smoke_phase11
```

- [ ] **1.1** Every line of `smoke_phase11` prints **PASS** (discovery, the
       401-without-token gate, bearer accepted, DCR, the approval-gate
       redirect, wrong-password rejected, correct-password → code, token
       exchange, and the OAuth token authenticating `/mcp`).
- [ ] **1.2** Open `http://127.0.0.1:8000/eos/approve?rid=demo` in a browser —
       you see the **"Approve lighting console access"** password page.
- [ ] **1.3** Stop the server and restart it with `EOS_MCP_AUTH_MODE=bearer`
       but **no** `EOS_MCP_BEARER_TOKEN` — it refuses to start (won't run
       open). Restore the token before continuing.

## 2. Expose it with Cloudflare Tunnel

Follow `docs/cloudflare-tunnel.md`. For a first test the ephemeral URL is
fastest:

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Set `EOS_MCP_PUBLIC_URL` to the printed `https://<random>.trycloudflare.com`
and restart `eos-mcp-http`.

- [ ] **2.1** From anywhere, `https://<host>/.well-known/oauth-authorization-server`
       returns JSON.
- [ ] **2.2** `scripts.smoke_phase11` with `EOS_MCP_PUBLIC_URL=https://<host>`
       still prints all PASS through the tunnel.

## 3. Connect Claude Code (bearer)

```bash
claude mcp add eos-remote --transport http https://<host>/mcp \
  --header "Authorization: Bearer <secret 1>"
```

- [ ] **3.1** A new Claude Code session lists the eos-mcp tools from the
       remote server (`/mcp` shows it connected).
- [ ] **3.2** `connect_console` + `list_channels` work against the theater
       console through the tunnel (run this part where a console/Nomad is
       reachable from the server).

## 4. Connect the Claude.ai app (OAuth)

On phone/iPad or claude.ai: Settings → Connectors → Add custom connector →
URL `https://<host>/mcp`.

- [ ] **4.1** Claude.ai registers and opens **your approval page**; entering
       `<secret 2>` completes the connection (a wrong password is rejected).
- [ ] **4.2** The eos-mcp tools appear in the app and a simple request
       (e.g. "connect to the console and list areas") works.
- [ ] **4.3** Deleting `~/.eos-mcp/oauth_store.json` and reloading forces the
       app to re-approve (tokens were revoked).

---

## Notes / feedback

<!-- Did the local smoke pass? Tunnel reachable? Did both Claude Code and the
Claude.ai app connect and drive the console? Anything confusing in the
approval flow or the docs? -->

-

## Sign-off

Append to `PROGRESS.md` under "Manual test sign-off":

```
- Phase 11 manual test: signed off YYYY-MM-DD
```
