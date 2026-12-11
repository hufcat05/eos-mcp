"""Tests for the HTTP transport auth (Phase 11a: static bearer).

Unit-tests the StaticTokenVerifier and the _build_auth mode dispatch, plus a
functional check that the Streamable HTTP ASGI app rejects unauthenticated
requests and accepts the bearer token.
"""

from __future__ import annotations

import httpx
import pytest

from eos_mcp.auth import EOS_SCOPE, StaticTokenVerifier
from eos_mcp.config import EosSettings
from eos_mcp.mcp_server import create_app, reset_state_for_tests
from eos_mcp.transports.http_main import _build_auth


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


# --------------------------------------------------------------------- verifier


async def test_static_verifier_accepts_correct_token() -> None:
    v = StaticTokenVerifier("s3cret")
    tok = await v.verify_token("s3cret")
    assert tok is not None
    assert tok.scopes == [EOS_SCOPE]
    assert tok.client_id == "eos-mcp-bearer"


async def test_static_verifier_rejects_wrong_token() -> None:
    v = StaticTokenVerifier("s3cret")
    assert await v.verify_token("nope") is None
    assert await v.verify_token("") is None


def test_static_verifier_requires_nonempty_token() -> None:
    with pytest.raises(ValueError):
        StaticTokenVerifier("")


# --------------------------------------------------------------------- _build_auth


def _settings(**kw) -> EosSettings:
    base = {
        "auth_mode": "bearer",
        "bearer_token": "tok-123",
        "public_url": "https://eos.example.com",
        "http_path": "/mcp",
    }
    base.update(kw)
    return EosSettings(**base)


def test_build_auth_bearer() -> None:
    kw = _build_auth(_settings())
    assert isinstance(kw["token_verifier"], StaticTokenVerifier)
    auth = kw["auth"]
    assert str(auth.issuer_url).rstrip("/") == "https://eos.example.com"
    assert str(auth.resource_server_url).rstrip("/") == "https://eos.example.com/mcp"
    assert auth.required_scopes == [EOS_SCOPE]


def test_build_auth_bearer_without_token_raises() -> None:
    with pytest.raises(ValueError, match="BEARER_TOKEN"):
        _build_auth(_settings(bearer_token=None))


def test_build_auth_none_is_empty() -> None:
    assert _build_auth(_settings(auth_mode="none")) == {}


def test_build_auth_unknown_mode_raises() -> None:
    with pytest.raises(ValueError, match="unknown auth_mode"):
        _build_auth(_settings(auth_mode="weird"))


# --------------------------------------------------------------------- ASGI gate


def _bearer_app():
    from mcp.server.auth.settings import AuthSettings

    verifier = StaticTokenVerifier("tok-123")
    app = create_app(
        host="127.0.0.1",
        port=8000,
        streamable_http_path="/mcp",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url="https://eos.example.com",
            resource_server_url="https://eos.example.com/mcp",
            required_scopes=[EOS_SCOPE],
        ),
    )
    return app.streamable_http_app()


async def _post(asgi, headers, *, run_lifespan: bool = False):
    body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    transport = httpx.ASGITransport(app=asgi)

    async def do() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            return await client.post("/mcp", json=body, headers=headers)

    if run_lifespan:
        # The Streamable HTTP session manager starts under the app lifespan;
        # without it, an authenticated request hits an uninitialized manager.
        async with asgi.router.lifespan_context(asgi):
            return await do()
    return await do()


async def test_http_rejects_without_token() -> None:
    asgi = _bearer_app()
    r = await _post(asgi, {"Accept": "application/json, text/event-stream"})
    assert r.status_code == 401


async def test_http_rejects_bad_token() -> None:
    asgi = _bearer_app()
    r = await _post(
        asgi,
        {
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer wrong",
        },
    )
    assert r.status_code == 401


async def test_http_accepts_good_token() -> None:
    asgi = _bearer_app()
    r = await _post(
        asgi,
        {
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer tok-123",
        },
        run_lifespan=True,
    )
    # A valid token passes the auth gate; the request then reaches the MCP
    # layer (which may complain about session/protocol, but NOT 401/403).
    assert r.status_code != 401
    assert r.status_code != 403
