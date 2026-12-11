"""Runtime settings for eos-mcp."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EosSettings(BaseSettings):
    """Console connection + safety settings.

    Read from environment (prefix EOS_MCP_) or defaults. The transport entry
    points may also accept overrides at runtime.
    """

    model_config = SettingsConfigDict(env_prefix="EOS_MCP_", env_file=".env", extra="ignore")

    console_host: str = Field(default="127.0.0.1")
    # Default to 9000 because Eos's own native console-control protocol is
    # already bound on TCP 3032 on most installs, making 3032 unusable for
    # OSC. ETC's recommended workarounds are 3037 (SLIP/1.1) or a custom
    # user-defined port; we use 9000 with OSC 1.0 framing.
    console_port: int = Field(default=9000)
    osc_mode: str = Field(default="1.0")
    connect_timeout: float = Field(default=5.0)
    query_timeout: float = Field(default=3.0)
    # Dedicated Eos user for ALL of the MCP's command-line traffic
    # (/eos/user/<n>/newcmd + per-user echo /eos/out/user/<n>/cmd). Keeps the
    # MCP off the human operator's command line and display, and makes echo
    # verification race-free. Must NOT be 0 (user 0 is shared with background
    # macros); the desk operator is typically user 1. Set 0/None to disable
    # and ride the connection's default user (legacy behavior).
    osc_user: int | None = Field(default=2)

    sandbox_list: int = Field(default=99)
    allow_writes: bool = Field(default=True)

    area_map_path: Path | None = Field(default=None)
    ascii_path: Path | None = Field(default=None)
    # Venue guidance ("house rules"): a per-theater markdown file the skills
    # PRIORITIZE over their built-in generalities. Lives outside the repo
    # (survives skill updates; venue files stay local). None = the default
    # location under the snapshot/config dir.
    guidance_path: Path | None = Field(default=None)
    # Where rig snapshots persist (one file per console endpoint) so
    # load_show can diff the patch against the previous load — including
    # across sessions ("what changed since Tuesday"). Offline model: changes
    # are detected by snapshot-and-diff, never console push.
    snapshot_dir: Path = Field(default_factory=lambda: Path.home() / ".eos-mcp")

    # --- HTTP transport (remote access via Cloudflare Tunnel) ---
    # cloudflared connects to the server on localhost, so binding 127.0.0.1
    # is both sufficient and safer than 0.0.0.0.
    http_host: str = Field(default="127.0.0.1")
    http_port: int = Field(default=8000)
    http_path: str = Field(default="/mcp")
    # The public HTTPS URL the tunnel exposes (e.g. https://eos.example.com).
    # Used as the OAuth issuer / resource identifier in auth metadata. Falls
    # back to the local URL when unset (fine for bearer-only / local tests).
    public_url: str | None = Field(default=None)

    # auth_mode: "none" (local only), "bearer" (static shared-secret token,
    # for Claude Code), "oauth" (full OAuth 2.1 for the Claude.ai connector),
    # or "both" (OAuth AS that also accepts the static bearer token).
    auth_mode: str = Field(default="bearer")
    # The static shared-secret bearer token (Claude Code). Required for
    # "bearer"/"both". Generate one with: python -c "import secrets;
    # print(secrets.token_urlsafe(32))".
    bearer_token: str | None = Field(default=None)
    # Password that gates the OAuth approval page (so a publicly-tunneled
    # /authorize isn't auto-approved for anyone). Defaults to bearer_token if
    # unset. Required for "oauth"/"both" when bearer_token is also unset.
    approval_password: str | None = Field(default=None)
    # Where the OAuth provider persists registered clients + issued tokens.
    oauth_store_path: Path | None = Field(default=None)

    def resolved_public_url(self) -> str:
        """The externally-visible base URL, trailing slash stripped. Falls
        back to the local bind address when no public URL is configured."""
        if self.public_url:
            return self.public_url.rstrip("/")
        return f"http://{self.http_host}:{self.http_port}"

    def resolve_oauth_store_path(self) -> Path:
        """Where to persist OAuth clients/tokens (defaults under ~/.eos-mcp)."""
        if self.oauth_store_path is not None:
            return self.oauth_store_path
        return Path.home() / ".eos-mcp" / "oauth_store.json"

    @staticmethod
    def bundled_area_map_path() -> Path:
        """The packaged example area map (a read-only TEMPLATE meant to be
        copied, not edited in place — it's repo-tracked and comment-rich)."""
        return (
            Path(__file__).resolve().parent.parent.parent
            / "config"
            / "area_map.example.yaml"
        )

    def is_bundled_area_map(self, path: Path) -> bool:
        """True if `path` is the packaged example template (so writers can
        redirect edits to a user copy instead of clobbering it)."""
        try:
            return path.resolve() == self.bundled_area_map_path().resolve()
        except OSError:
            return False

    def resolve_area_map_path(self) -> Path | None:
        """The area map to auto-load at startup: the explicit setting if
        given, else the bundled example map if it exists. Returns None if
        neither is available."""
        if self.area_map_path is not None:
            return self.area_map_path
        bundled = self.bundled_area_map_path()
        return bundled if bundled.is_file() else None

    def user_area_map_path(self) -> Path:
        """A user-writable area-map location (under the snapshot/config dir),
        where edits redirect when the loaded map is the bundled template."""
        return self.snapshot_dir / "area_map.yaml"

    def resolve_guidance_path(self) -> Path:
        """Where this venue's guidance ("house rules") lives: the explicit
        setting if given, else `venue-guidance.md` next to the other venue
        files under the snapshot/config dir."""
        if self.guidance_path is not None:
            return self.guidance_path
        return self.snapshot_dir / "venue-guidance.md"


_settings: EosSettings | None = None


def get_settings() -> EosSettings:
    global _settings
    if _settings is None:
        _settings = EosSettings()
    return _settings


def reset_settings_for_tests() -> None:
    global _settings
    _settings = None
