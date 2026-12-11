# Remote access via Cloudflare Tunnel (PARKED)

> **Not the supported path.** The project assumes Claude Code on a laptop on
> the console's network (`docs/install.md`). This transport is built and
> smoke-tested locally but its tunnel/connector manual test never ran; keep
> it for a future remote-access phase (`docs/byod-plan.md`).

The HTTP transport (`eos-mcp-http`) lets you reach the console from outside
the theater LAN — from Claude Code on a laptop, or from the Claude.ai app on
your phone/iPad. Because **Claude.ai's cloud (not your device) makes the
connection**, the server needs a public HTTPS URL. A Cloudflare Tunnel gives
you one without opening any router ports.

```
 Claude.ai cloud / Claude Code ──HTTPS──> Cloudflare ──tunnel──> cloudflared
                                                                      │ localhost:8000
                                                                 eos-mcp-http ──OSC──> Eos
```

This guide targets the **Mac in the theater** (the deployment box). You can
rehearse the whole thing on Windows + Nomad first — only the hostnames differ.

---

## 0. Pick an auth mode

`EOS_MCP_AUTH_MODE` decides who can connect:

| mode | who | secret(s) |
|---|---|---|
| `bearer` | Claude Code (laptop) | `EOS_MCP_BEARER_TOKEN` |
| `oauth` | Claude.ai app | `EOS_MCP_APPROVAL_PASSWORD` |
| `both` | both of the above | bearer token + approval password |
| `none` | nobody safe — **local testing only** | — |

Generate strong secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

> **Never run `none` over the tunnel.** The server refuses to start in
> `bearer`/`oauth`/`both` without the required secret, on purpose.

## 1. Configure the server

Create `~/.eos-mcp/.env` (or set env vars) — see `config/server.env.example`:

```ini
EOS_MCP_AUTH_MODE=both
EOS_MCP_BEARER_TOKEN=<paste a generated token>
EOS_MCP_APPROVAL_PASSWORD=<paste another generated secret>
EOS_MCP_HTTP_HOST=127.0.0.1
EOS_MCP_HTTP_PORT=8000
EOS_MCP_PUBLIC_URL=https://eos.example.com   # your tunnel hostname (step 3)
```

`PUBLIC_URL` must be the **exact** public HTTPS URL the tunnel serves; it's
baked into the OAuth metadata, so a mismatch breaks the Claude.ai handshake.

Start it:

```bash
eos-mcp-http
# or: python -m eos_mcp.transports.http_main
```

Smoke it locally before tunneling (from the Mac):

```bash
curl -s http://127.0.0.1:8000/.well-known/oauth-authorization-server | head
curl -i -X POST http://127.0.0.1:8000/mcp                      # -> 401 (no token)
curl -i -H "Authorization: Bearer $EOS_MCP_BEARER_TOKEN" \
        -H "Accept: application/json, text/event-stream" \
        -X POST http://127.0.0.1:8000/mcp                      # -> not 401
```

## 2. Install cloudflared

```bash
brew install cloudflared        # macOS
```

(Windows rehearsal: `winget install --id Cloudflare.cloudflared`.)

## 3. Create the tunnel

**Quick test (ephemeral URL, no account/domain):**

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

It prints a random `https://<random>.trycloudflare.com` URL. Set
`EOS_MCP_PUBLIC_URL` to it and restart `eos-mcp-http`. Good for a first
end-to-end test; the URL changes every run, so it's not for permanent use.

**Permanent (named tunnel + your domain):**

```bash
cloudflared tunnel login                       # authorize a domain in your CF account
cloudflared tunnel create eos-mcp              # creates a tunnel + credentials file
cloudflared tunnel route dns eos-mcp eos.example.com
```

Create `~/.cloudflared/config.yml`:

```yaml
tunnel: eos-mcp
credentials-file: /Users/<you>/.cloudflared/<tunnel-id>.json
ingress:
  - hostname: eos.example.com
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Run it (and install as a service so it survives reboots):

```bash
cloudflared tunnel run eos-mcp
# persistent: sudo cloudflared service install
```

Set `EOS_MCP_PUBLIC_URL=https://eos.example.com` and restart `eos-mcp-http`.

## 4. Connect a client

**Claude Code (laptop) — bearer:** add a remote MCP server pointing at
`https://eos.example.com/mcp` with header
`Authorization: Bearer <EOS_MCP_BEARER_TOKEN>`:

```bash
claude mcp add eos-remote --transport http https://eos.example.com/mcp \
  --header "Authorization: Bearer <EOS_MCP_BEARER_TOKEN>"
```

**Claude.ai app (phone/iPad) — OAuth:** Settings → Connectors → Add custom
connector → URL `https://eos.example.com/mcp`. Claude.ai registers itself
(DCR) and opens your server's **approval page** — enter the
`EOS_MCP_APPROVAL_PASSWORD`. After approval the tools appear.

## 5. Hardening (recommended)

- Put **Cloudflare Access** in front of the hostname for a second factor
  (email OTP / SSO) on top of the app's own auth.
- Keep `EOS_MCP_HTTP_HOST=127.0.0.1` so the server is only reachable through
  the tunnel, never directly on the LAN.
- Rotate `EOS_MCP_BEARER_TOKEN` / `EOS_MCP_APPROVAL_PASSWORD` if leaked;
  delete `~/.eos-mcp/oauth_store.json` to revoke all issued OAuth tokens.
- This server is **offline-programming only** — never run it during a live
  show, regardless of who can reach it.

## Troubleshooting

- **Claude.ai says the connector failed / "invalid issuer":** `PUBLIC_URL`
  doesn't match the tunnel hostname exactly (scheme, host, no trailing slash).
- **401 on every call:** wrong/missing token, or you pointed the client at
  the host root instead of `…/mcp`.
- **Approval page never appears:** the OAuth metadata didn't load — check
  `https://<host>/.well-known/oauth-authorization-server` returns JSON.
- **Tunnel up but 502:** `eos-mcp-http` isn't running, or `ingress.service`
  port doesn't match `EOS_MCP_HTTP_PORT`.
