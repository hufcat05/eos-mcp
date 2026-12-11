"""OAuth 2.1 + PKCE authorization server for the Claude.ai connector.

The MCP SDK mounts the standard endpoints (`/authorize`, `/token`,
`/register`, `/.well-known/...`) and verifies PKCE; this module supplies the
provider logic + storage and ONE extra thing the spec leaves to us:
**approval**. A publicly-tunneled `/authorize` must not hand out tokens to
anyone who finds the URL, so `authorize()` redirects the browser to our own
password-gated approval page; only after the correct password do we redirect
back to the client with the authorization code.

Single shared secret by design (single-user server): the same secret can be
the Claude Code bearer token AND the approval password (configurable
separately if you prefer). Tokens we issue are opaque and stored server-side
(see auth_store) — no JWT/key management, since the AS and resource server
are the same process.
"""

from __future__ import annotations

import html
import logging
import secrets
import time

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.server.auth.settings import (
    AuthSettings,
    ClientRegistrationOptions,
    RevocationOptions,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse

from .auth import EOS_SCOPE
from .auth_store import OAuthStore
from .config import EosSettings

logger = logging.getLogger(__name__)

ACCESS_TTL = 3600  # 1 hour
REFRESH_TTL = 60 * 60 * 24 * 30  # 30 days
CODE_TTL = 120  # authorization code lifetime
APPROVAL_TTL = 300  # pending-approval lifetime
APPROVE_PATH = "/eos/approve"


class EosOAuthProvider(
    OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]
):
    """Self-contained OAuth 2.1 AS with a password-gated approval page."""

    def __init__(
        self,
        *,
        public_url: str,
        store: OAuthStore,
        approval_secret: str,
        bearer_token: str | None = None,
    ) -> None:
        self.public_url = public_url.rstrip("/")
        self.store = store
        self._approval_secret = approval_secret
        self._bearer_token = bearer_token
        # transient, in-memory only:
        self._pending: dict[str, dict] = {}   # approval_id -> request context
        self._codes: dict[str, AuthorizationCode] = {}  # code -> AuthorizationCode

    # ------------------------------------------------------------------ clients (DCR)

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self.store.get_client(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        self.store.put_client(client_info)
        logger.info("registered OAuth client %s", client_info.client_id)

    # ------------------------------------------------------------------ authorize

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Don't auto-approve: stash the request and send the browser to our
        password gate. The gate (POST handler) completes the redirect back to
        the client once the password checks out."""
        approval_id = secrets.token_urlsafe(24)
        self._pending[approval_id] = {
            "client_id": client.client_id,
            "redirect_uri": str(params.redirect_uri),
            "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
            "code_challenge": params.code_challenge,
            "scopes": params.scopes or [EOS_SCOPE],
            "state": params.state,
            "resource": params.resource,
            "expires": time.time() + APPROVAL_TTL,
        }
        return f"{self.public_url}{APPROVE_PATH}?rid={approval_id}"

    def _complete_approval(self, approval_id: str, secret: str) -> str | None:
        """Validate the gate password and, on success, mint an auth code and
        return the redirect URL back to the client. None => invalid/expired
        approval; the caller renders the form again."""
        pending = self._pending.get(approval_id)
        if pending is None or pending["expires"] < time.time():
            self._pending.pop(approval_id, None)
            return None
        if not secrets.compare_digest(secret, self._approval_secret):
            return None
        self._pending.pop(approval_id, None)

        code = secrets.token_urlsafe(24)
        self._codes[code] = AuthorizationCode(
            code=code,
            scopes=pending["scopes"],
            expires_at=time.time() + CODE_TTL,
            client_id=pending["client_id"],
            code_challenge=pending["code_challenge"],
            redirect_uri=pending["redirect_uri"],
            redirect_uri_provided_explicitly=pending["redirect_uri_provided_explicitly"],
            resource=pending["resource"],
            subject="eos-user",
        )
        return construct_redirect_uri(
            pending["redirect_uri"], code=code, state=pending["state"]
        )

    # ------------------------------------------------------------------ code exchange

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        ac = self._codes.get(authorization_code)
        if ac is None or ac.client_id != client.client_id:
            return None
        if ac.expires_at < time.time():
            self._codes.pop(authorization_code, None)
            return None
        return ac

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        # one-time use
        self._codes.pop(authorization_code.code, None)
        return self._issue_tokens(client.client_id, authorization_code.scopes)

    # ------------------------------------------------------------------ refresh

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        rec = self.store.get_refresh(refresh_token)
        if rec is None or rec["client_id"] != client.client_id:
            return None
        if rec["expires_at"] is not None and rec["expires_at"] < time.time():
            self.store.delete_refresh(refresh_token)
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=rec["client_id"],
            scopes=rec["scopes"],
            expires_at=rec["expires_at"],
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        # rotate the refresh token
        self.store.delete_refresh(refresh_token.token)
        granted = scopes or refresh_token.scopes
        return self._issue_tokens(client.client_id, granted)

    # ------------------------------------------------------------------ verify / revoke

    async def load_access_token(self, token: str) -> AccessToken | None:
        # The static bearer (Claude Code) is recognized through the same
        # provider, since FastMCP allows only one auth object.
        if self._bearer_token and secrets.compare_digest(token, self._bearer_token):
            return AccessToken(
                token=token,
                client_id="eos-mcp-bearer",
                scopes=[EOS_SCOPE],
                expires_at=None,
            )
        rec = self.store.get_access(token)
        if rec is None:
            return None
        if rec["expires_at"] is not None and rec["expires_at"] < time.time():
            self.store.delete_access(token)
            return None
        return AccessToken(
            token=token,
            client_id=rec["client_id"],
            scopes=rec["scopes"],
            expires_at=rec["expires_at"],
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        if not self.store.delete_access(token.token):
            self.store.delete_refresh(token.token)

    # ------------------------------------------------------------------ helpers

    def _issue_tokens(self, client_id: str, scopes: list[str]) -> OAuthToken:
        scopes = scopes or [EOS_SCOPE]
        access = secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32)
        now = int(time.time())  # AccessToken/RefreshToken expires_at are int
        self.store.put_access(
            access,
            {"client_id": client_id, "scopes": scopes, "expires_at": now + ACCESS_TTL},
        )
        self.store.put_refresh(
            refresh,
            {"client_id": client_id, "scopes": scopes, "expires_at": now + REFRESH_TTL},
        )
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=ACCESS_TTL,
            scope=" ".join(scopes),
            refresh_token=refresh,
        )

    # ------------------------------------------------------------------ approval page

    def register_approval_routes(self, app) -> None:
        """Mount the password-gated approval page on the FastMCP app."""

        async def approve(request: Request):
            if request.method == "GET":
                rid = request.query_params.get("rid", "")
                return self._approval_page(rid)
            form = await request.form()
            rid = str(form.get("rid", ""))
            secret = str(form.get("secret", ""))
            redirect = self._complete_approval(rid, secret)
            if redirect is None:
                return self._approval_page(
                    rid, error="Incorrect password, or the request expired.", status=401
                )
            return RedirectResponse(url=redirect, status_code=302)

        app.custom_route(APPROVE_PATH, methods=["GET", "POST"])(approve)

    def _approval_page(
        self, rid: str, *, error: str | None = None, status: int = 200
    ) -> HTMLResponse:
        err_html = (
            f'<p style="color:#c00">{html.escape(error)}</p>' if error else ""
        )
        body = f"""<!doctype html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>eos-mcp — approve connection</title>
<style>
 body{{font-family:system-ui,sans-serif;max-width:24rem;margin:4rem auto;padding:0 1rem}}
 input,button{{font-size:1rem;padding:.6rem;width:100%;box-sizing:border-box;margin:.3rem 0}}
 button{{background:#1a73e8;color:#fff;border:0;border-radius:.4rem;cursor:pointer}}
</style></head><body>
<h2>Approve lighting console access</h2>
<p>A client is asking to connect to your eos-mcp server. Enter the access
password to approve.</p>
{err_html}
<form method="post" action="{APPROVE_PATH}">
 <input type="hidden" name="rid" value="{html.escape(rid)}">
 <input type="password" name="secret" placeholder="Access password" autofocus>
 <button type="submit">Approve</button>
</form>
</body></html>"""
        return HTMLResponse(body, status_code=status)


def build_oauth_auth(settings: EosSettings) -> dict:
    """Build the OAuth provider + AuthSettings kwargs for create_app.

    The approval secret defaults to the bearer token; at least one must be set
    so the public approval page is actually protected.
    """
    approval_secret = settings.approval_password or settings.bearer_token
    if not approval_secret:
        raise ValueError(
            "auth_mode=oauth/both requires EOS_MCP_APPROVAL_PASSWORD (or "
            "EOS_MCP_BEARER_TOKEN) so the approval page is protected."
        )
    base = settings.resolved_public_url()
    store = OAuthStore(settings.resolve_oauth_store_path())
    provider = EosOAuthProvider(
        public_url=base,
        store=store,
        approval_secret=approval_secret,
        bearer_token=settings.bearer_token,
    )
    auth = AuthSettings(
        issuer_url=base,
        resource_server_url=base + settings.http_path,
        required_scopes=[EOS_SCOPE],
        client_registration_options=ClientRegistrationOptions(
            enabled=True,
            valid_scopes=[EOS_SCOPE],
            default_scopes=[EOS_SCOPE],
        ),
        revocation_options=RevocationOptions(enabled=True),
    )
    return {"auth_server_provider": provider, "auth": auth}


__all__ = ["EosOAuthProvider", "build_oauth_auth"]
