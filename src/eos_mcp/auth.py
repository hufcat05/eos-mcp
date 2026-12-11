"""Authentication for the HTTP transport.

Two paths (see Phase 11 in the plan), both reachable through one server:

* **Static bearer token** — a shared secret in the `Authorization: Bearer`
  header. Simple and robust; used by Claude Code on another machine.
  Implemented by `StaticTokenVerifier` (a `TokenVerifier`).

* **OAuth 2.1 + PKCE** — the dance the Claude.ai custom connector performs
  (dynamic client registration, authorize, code+PKCE exchange). Implemented
  by `EosOAuthProvider` in `auth_oauth.py`. That provider ALSO recognizes the
  static bearer token, so a single OAuth-enabled server serves both clients
  (FastMCP forbids configuring a verifier and an AS provider at once).

Tokens we issue are opaque random strings looked up in a server-side store —
there's no separate resource server, so signed JWTs would add key management
for no benefit.
"""

from __future__ import annotations

import secrets

from mcp.server.auth.provider import AccessToken, TokenVerifier

# Scope granted to authenticated callers. Single scope — this server has one
# trust level (offline programming); finer scopes aren't meaningful here.
EOS_SCOPE = "eos"


class StaticTokenVerifier(TokenVerifier):
    """Verify a single configured shared-secret bearer token.

    Returns a full-scope `AccessToken` for the matching token, else None.
    Comparison is constant-time to avoid leaking the token via timing.
    """

    def __init__(self, token: str, *, client_id: str = "eos-mcp-bearer") -> None:
        if not token:
            raise ValueError("bearer token must be non-empty")
        self._token = token
        self._client_id = client_id

    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, self._token):
            return None
        return AccessToken(
            token=token,
            client_id=self._client_id,
            scopes=[EOS_SCOPE],
            expires_at=None,
        )


__all__ = ["EOS_SCOPE", "StaticTokenVerifier"]
