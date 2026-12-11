"""Tests for the OAuth 2.1 + PKCE provider (Phase 11b).

Two layers:
  - provider-level unit tests of the DCR / approval / code / token logic, and
  - a full HTTP dance over the ASGI app: register -> authorize -> password
    gate -> code -> token -> authenticated /mcp call.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from mcp.server.auth.provider import AuthorizationParams
from mcp.shared.auth import OAuthClientInformationFull

from eos_mcp.auth_oauth import EosOAuthProvider, build_oauth_auth
from eos_mcp.auth_store import OAuthStore
from eos_mcp.config import EosSettings
from eos_mcp.mcp_server import create_app, reset_state_for_tests

REDIRECT = "https://claude.ai/api/mcp/auth_callback"


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


def _provider(tmp_path, **kw) -> EosOAuthProvider:
    store = OAuthStore(tmp_path / "store.json")
    return EosOAuthProvider(
        public_url="https://eos.example.com",
        store=store,
        approval_secret=kw.get("approval_secret", "letmein"),
        bearer_token=kw.get("bearer_token", "bearer-xyz"),
    )


def _client(client_id="c1") -> OAuthClientInformationFull:
    return OAuthClientInformationFull(
        client_id=client_id,
        redirect_uris=[REDIRECT],
        token_endpoint_auth_method="none",
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        scope="eos",
    )


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return verifier, challenge


# --------------------------------------------------------------------- provider unit


async def test_register_and_get_client(tmp_path) -> None:
    p = _provider(tmp_path)
    c = _client()
    await p.register_client(c)
    got = await p.get_client("c1")
    assert got is not None and got.client_id == "c1"


async def test_authorize_redirects_to_gate_not_client(tmp_path) -> None:
    p = _provider(tmp_path)
    _, challenge = _pkce()
    url = await p.authorize(
        _client(),
        AuthorizationParams(
            state="st",
            scopes=["eos"],
            code_challenge=challenge,
            redirect_uri=REDIRECT,
            redirect_uri_provided_explicitly=True,
            resource=None,
        ),
    )
    # goes to OUR gate, carrying an opaque rid (not straight back to client)
    assert url.startswith("https://eos.example.com/eos/approve?rid=")
    assert REDIRECT not in url


async def test_approval_wrong_secret_denied(tmp_path) -> None:
    p = _provider(tmp_path)
    _, challenge = _pkce()
    url = await p.authorize(
        _client(),
        AuthorizationParams(
            state="st", scopes=["eos"], code_challenge=challenge,
            redirect_uri=REDIRECT, redirect_uri_provided_explicitly=True, resource=None,
        ),
    )
    rid = parse_qs(urlparse(url).query)["rid"][0]
    assert p._complete_approval(rid, "wrong") is None


async def test_full_provider_dance(tmp_path) -> None:
    p = _provider(tmp_path)
    c = _client()
    await p.register_client(c)
    _, challenge = _pkce()
    url = await p.authorize(
        c,
        AuthorizationParams(
            state="st", scopes=["eos"], code_challenge=challenge,
            redirect_uri=REDIRECT, redirect_uri_provided_explicitly=True, resource=None,
        ),
    )
    rid = parse_qs(urlparse(url).query)["rid"][0]
    redirect = p._complete_approval(rid, "letmein")
    assert redirect is not None and redirect.startswith(REDIRECT)
    code = parse_qs(urlparse(redirect).query)["code"][0]

    ac = await p.load_authorization_code(c, code)
    assert ac is not None and ac.code_challenge == challenge
    token = await p.exchange_authorization_code(c, ac)
    assert token.access_token and token.refresh_token

    # code is one-time
    assert await p.load_authorization_code(c, code) is None

    # access token verifies
    at = await p.load_access_token(token.access_token)
    assert at is not None and at.scopes == ["eos"]

    # refresh rotates
    rt = await p.load_refresh_token(c, token.refresh_token)
    assert rt is not None
    token2 = await p.exchange_refresh_token(c, rt, ["eos"])
    assert token2.access_token != token.access_token
    assert await p.load_refresh_token(c, token.refresh_token) is None  # old gone


async def test_bearer_recognized_by_provider(tmp_path) -> None:
    p = _provider(tmp_path)
    at = await p.load_access_token("bearer-xyz")
    assert at is not None and at.client_id == "eos-mcp-bearer"
    assert await p.load_access_token("not-it") is None


async def test_revoke(tmp_path) -> None:
    p = _provider(tmp_path)
    token = p._issue_tokens("c1", ["eos"])
    assert await p.load_access_token(token.access_token) is not None
    at = await p.load_access_token(token.access_token)
    await p.revoke_token(at)
    assert await p.load_access_token(token.access_token) is None


def test_build_oauth_requires_secret() -> None:
    s = EosSettings(auth_mode="oauth", bearer_token=None, approval_password=None)
    with pytest.raises(ValueError, match="APPROVAL_PASSWORD"):
        build_oauth_auth(s)


def test_store_persists_clients(tmp_path) -> None:
    path = tmp_path / "s.json"
    s1 = OAuthStore(path)
    s1.put_client(_client("persisted"))
    s2 = OAuthStore(path)  # reload from disk
    assert s2.get_client("persisted") is not None


# --------------------------------------------------------------------- HTTP dance


def _oauth_app(tmp_path):
    s = EosSettings(
        auth_mode="both",
        bearer_token="bearer-xyz",
        approval_password="letmein",
        # SDK requires the issuer be HTTPS or localhost/127.0.0.1
        public_url="http://localhost",
        http_path="/mcp",
        oauth_store_path=tmp_path / "store.json",
    )
    kw = build_oauth_auth(s)
    app = create_app(
        host="127.0.0.1", port=8000, streamable_http_path="/mcp", **kw
    )
    kw["auth_server_provider"].register_approval_routes(app)
    return app.streamable_http_app()


async def test_http_oauth_end_to_end(tmp_path) -> None:
    asgi = _oauth_app(tmp_path)
    transport = httpx.ASGITransport(app=asgi)
    verifier, challenge = _pkce()
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as c:
        # 1) dynamic client registration
        reg = await c.post(
            "/register",
            json={
                "redirect_uris": [REDIRECT],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "scope": "eos",
            },
        )
        assert reg.status_code in (200, 201), reg.text
        client_id = reg.json()["client_id"]

        # 2) /authorize -> redirect to our approval gate
        authz = await c.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": REDIRECT,
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz",
                "scope": "eos",
            },
        )
        assert authz.status_code == 302
        gate = authz.headers["location"]
        rid = parse_qs(urlparse(gate).query)["rid"][0]

        # 3) wrong password is rejected
        bad = await c.post("/eos/approve", data={"rid": rid, "secret": "nope"})
        assert bad.status_code == 401

        # 4) correct password -> redirect back to client with a code
        ok = await c.post("/eos/approve", data={"rid": rid, "secret": "letmein"})
        assert ok.status_code == 302
        back = ok.headers["location"]
        assert back.startswith(REDIRECT)
        code = parse_qs(urlparse(back).query)["code"][0]

        # 5) exchange the code (+PKCE verifier) for tokens
        tok = await c.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT,
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        assert tok.status_code == 200, tok.text
        access = tok.json()["access_token"]
        assert access

        # 6) the issued token authenticates an MCP call (not 401/403)
        async with asgi.router.lifespan_context(asgi):
            call = await c.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                headers={
                    "Accept": "application/json, text/event-stream",
                    "Authorization": f"Bearer {access}",
                },
            )
        assert call.status_code not in (401, 403)


async def test_http_token_rejects_bad_pkce(tmp_path) -> None:
    asgi = _oauth_app(tmp_path)
    transport = httpx.ASGITransport(app=asgi)
    _, challenge = _pkce()
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as c:
        reg = await c.post(
            "/register",
            json={"redirect_uris": [REDIRECT], "token_endpoint_auth_method": "none",
                  "grant_types": ["authorization_code", "refresh_token"],
                  "response_types": ["code"], "scope": "eos"},
        )
        client_id = reg.json()["client_id"]
        authz = await c.get("/authorize", params={
            "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
            "code_challenge": challenge, "code_challenge_method": "S256",
            "state": "xyz", "scope": "eos"})
        rid = parse_qs(urlparse(authz.headers["location"]).query)["rid"][0]
        ok = await c.post("/eos/approve", data={"rid": rid, "secret": "letmein"})
        code = parse_qs(urlparse(ok.headers["location"]).query)["code"][0]
        # wrong verifier -> PKCE check (in the SDK) must reject
        tok = await c.post("/token", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "client_id": client_id, "code_verifier": "wrong-verifier"})
        assert tok.status_code == 400
