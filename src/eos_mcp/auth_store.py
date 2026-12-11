"""Persistence for the OAuth provider: registered clients + issued tokens.

A tiny JSON-file store (single-user, low volume — no database needed).
Registered clients, access tokens, and refresh tokens are persisted so a
server restart doesn't force the Claude.ai connector to re-authorize.
Transient artifacts (pending approvals, one-time auth codes) live only in
memory on the provider.

Thread-safety: the server is single-process async; writes are synchronous
file replaces. Good enough for one user.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from mcp.shared.auth import OAuthClientInformationFull

logger = logging.getLogger(__name__)


class OAuthStore:
    """JSON-file-backed store for clients and tokens."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._clients: dict[str, OAuthClientInformationFull] = {}
        self._access: dict[str, dict[str, Any]] = {}
        self._refresh: dict[str, dict[str, Any]] = {}
        self._load()

    # ------------------------------------------------------------------ load/save

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("could not read OAuth store %s; starting empty", self.path)
            return
        for cid, raw in data.get("clients", {}).items():
            try:
                self._clients[cid] = OAuthClientInformationFull.model_validate(raw)
            except ValueError:
                logger.warning("skipping malformed stored client %s", cid)
        self._access = dict(data.get("access", {}))
        self._refresh = dict(data.get("refresh", {}))

    def _save(self) -> None:
        data = {
            "clients": {
                cid: c.model_dump(mode="json") for cid, c in self._clients.items()
            },
            "access": self._access,
            "refresh": self._refresh,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    # ------------------------------------------------------------------ clients

    def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self._clients.get(client_id)

    def put_client(self, client: OAuthClientInformationFull) -> None:
        self._clients[client.client_id] = client
        self._save()

    # ------------------------------------------------------------------ access tokens

    def put_access(self, token: str, record: dict[str, Any]) -> None:
        self._access[token] = record
        self._save()

    def get_access(self, token: str) -> dict[str, Any] | None:
        return self._access.get(token)

    def delete_access(self, token: str) -> bool:
        existed = self._access.pop(token, None) is not None
        if existed:
            self._save()
        return existed

    # ------------------------------------------------------------------ refresh tokens

    def put_refresh(self, token: str, record: dict[str, Any]) -> None:
        self._refresh[token] = record
        self._save()

    def get_refresh(self, token: str) -> dict[str, Any] | None:
        return self._refresh.get(token)

    def delete_refresh(self, token: str) -> bool:
        existed = self._refresh.pop(token, None) is not None
        if existed:
            self._save()
        return existed


__all__ = ["OAuthStore"]
