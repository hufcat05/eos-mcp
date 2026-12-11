"""Streamable HTTP transport entry point (remote access).

Exposed publicly via a Cloudflare Tunnel (see docs/cloudflare-tunnel.md) so
the Claude.ai connector and/or Claude Code on another machine can reach the
console. Invoked via the `eos-mcp-http` console script.

Auth is selected by `EOS_MCP_AUTH_MODE`:
  - none   : no auth (LOCAL TESTING ONLY — never expose this publicly)
  - bearer : static shared-secret token (Claude Code)            [Phase 11a]
  - oauth  : OAuth 2.1 + PKCE for the Claude.ai connector         [Phase 11b]
  - both   : OAuth AS that also accepts the static bearer token   [Phase 11b]
"""

from __future__ import annotations

import logging

from ..config import EosSettings, get_settings
from ..mcp_server import autoload_area_map, create_app

logger = logging.getLogger(__name__)


def _build_auth(settings: EosSettings) -> dict:
    """Return the auth kwargs for create_app based on the configured mode.

    Raises ValueError on misconfiguration (e.g. bearer mode without a token)
    so the server refuses to start insecurely rather than silently running
    open to the internet.
    """
    mode = (settings.auth_mode or "none").lower()
    if mode == "none":
        logger.warning(
            "auth_mode=none — the server is UNAUTHENTICATED. Use only for "
            "local testing; never expose this over a tunnel."
        )
        return {}

    from mcp.server.auth.settings import AuthSettings

    base = settings.resolved_public_url()
    resource_url = base + settings.http_path

    if mode == "bearer":
        from ..auth import EOS_SCOPE, StaticTokenVerifier

        if not settings.bearer_token:
            raise ValueError(
                "auth_mode=bearer requires EOS_MCP_BEARER_TOKEN to be set "
                "(generate one: python -c \"import secrets; "
                'print(secrets.token_urlsafe(32))").'
            )
        return {
            "token_verifier": StaticTokenVerifier(settings.bearer_token),
            "auth": AuthSettings(
                issuer_url=base,
                resource_server_url=resource_url,
                required_scopes=[EOS_SCOPE],
            ),
        }

    if mode in ("oauth", "both"):
        from ..auth_oauth import build_oauth_auth

        return build_oauth_auth(settings)

    raise ValueError(f"unknown auth_mode {settings.auth_mode!r}; use none/bearer/oauth/both")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = get_settings()
    auth_kwargs = _build_auth(settings)
    app = create_app(
        host=settings.http_host,
        port=settings.http_port,
        streamable_http_path=settings.http_path,
        **auth_kwargs,
    )
    # The OAuth provider needs its password-gated approval page mounted on the
    # app (the SDK mounts /authorize, /token, etc.; the approval gate is ours).
    provider = auth_kwargs.get("auth_server_provider")
    from ..auth_oauth import EosOAuthProvider

    if isinstance(provider, EosOAuthProvider):
        provider.register_approval_routes(app)
    autoload_area_map()
    logger.info(
        "eos-mcp HTTP on %s:%s%s (auth=%s, public=%s)",
        settings.http_host,
        settings.http_port,
        settings.http_path,
        settings.auth_mode,
        settings.resolved_public_url(),
    )
    app.run("streamable-http")


if __name__ == "__main__":
    main()
