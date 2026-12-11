r"""Phase 11 smoke: exercise a RUNNING eos-mcp-http server end to end —
discovery, the bearer path, and the full OAuth 2.1 + PKCE dance (including the
password-gated approval page).

Start the server first, in another terminal:

    $env:EOS_MCP_AUTH_MODE="both"
    $env:EOS_MCP_BEARER_TOKEN="bt-demo-123"
    $env:EOS_MCP_APPROVAL_PASSWORD="open-sesame"
    $env:EOS_MCP_PUBLIC_URL="http://127.0.0.1:8000"
    python -m eos_mcp.transports.http_main

Then run this (matching env, or pass via the same vars):

    .\.venv\Scripts\python.exe -m scripts.smoke_phase11

It does NOT need the console/Nomad — it only tests the HTTP/auth layer.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from urllib.parse import parse_qs, urlparse

import httpx

BASE = os.environ.get("EOS_MCP_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")
PATH = os.environ.get("EOS_MCP_HTTP_PATH", "/mcp")
BEARER = os.environ.get("EOS_MCP_BEARER_TOKEN", "bt-demo-123")
PASSWORD = os.environ.get("EOS_MCP_APPROVAL_PASSWORD", BEARER)
REDIRECT = "https://claude.ai/api/mcp/auth_callback"
ACCEPT = "application/json, text/event-stream"


def _pkce() -> tuple[str, str]:
    v = secrets.token_urlsafe(48)
    ch = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=")
    return v, ch


def ok(label: str, cond: bool, extra: str = "") -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{((' (' + extra + ')') if extra else '')}")


def main() -> None:
    print(f"target: {BASE}{PATH}\n")
    with httpx.Client(base_url=BASE, follow_redirects=False, timeout=10) as c:
        # discovery
        md = c.get("/.well-known/oauth-authorization-server")
        ok("AS metadata 200", md.status_code == 200)
        meta = md.json()
        ok("PKCE S256 advertised", "S256" in meta.get("code_challenge_methods_supported", []))

        # auth gate
        r = c.post(PATH, headers={"Accept": ACCEPT}, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        ok("no token -> 401", r.status_code == 401, f"got {r.status_code}")
        r = c.post(PATH, headers={"Accept": ACCEPT, "Authorization": f"Bearer {BEARER}"},
                   json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        ok("bearer accepted (not 401/403)", r.status_code not in (401, 403), f"got {r.status_code}")

        # OAuth dance
        verifier, challenge = _pkce()
        reg = c.post("/register", json={
            "redirect_uris": [REDIRECT], "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"], "scope": "eos"})
        ok("DCR register", reg.status_code in (200, 201), f"got {reg.status_code}")
        client_id = reg.json()["client_id"]

        authz = c.get("/authorize", params={
            "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
            "code_challenge": challenge, "code_challenge_method": "S256",
            "state": "xyz", "scope": "eos"})
        ok("/authorize -> approval gate (302)", authz.status_code == 302, f"got {authz.status_code}")
        rid = parse_qs(urlparse(authz.headers.get("location", "")).query).get("rid", [""])[0]

        bad = c.post("/eos/approve", data={"rid": rid, "secret": "wrong-password"})
        ok("wrong password rejected (401)", bad.status_code == 401, f"got {bad.status_code}")

        good = c.post("/eos/approve", data={"rid": rid, "secret": PASSWORD})
        ok("correct password -> redirect to client (302)", good.status_code == 302, f"got {good.status_code}")
        back = good.headers.get("location", "")
        code = parse_qs(urlparse(back).query).get("code", [""])[0]
        ok("auth code issued", bool(code))

        tok = c.post("/token", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "client_id": client_id, "code_verifier": verifier})
        ok("token exchange 200", tok.status_code == 200, f"got {tok.status_code}")
        access = tok.json().get("access_token", "")
        ok("access token received", bool(access))

        call = c.post(PATH, headers={"Accept": ACCEPT, "Authorization": f"Bearer {access}"},
                      json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        ok("OAuth token authenticates /mcp (not 401/403)", call.status_code not in (401, 403),
           f"got {call.status_code}")

    print("\nIf every line says PASS, the HTTP/auth layer is good. Next: put a "
          "Cloudflare Tunnel in front (docs/cloudflare-tunnel.md) and connect a client.")


if __name__ == "__main__":
    main()
