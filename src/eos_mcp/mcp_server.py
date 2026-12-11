"""FastMCP application factory for eos-mcp.

Phase 1 surface: connect / disconnect / ping / probe_capabilities, plus a
resource that exposes the current capability snapshot. Subsequent phases
register more tools and resources by calling `register_*` helpers in their
own modules and importing them here.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from mcp.server.fastmcp import FastMCP

from .config import EosSettings, get_settings
from .eos_osc import (
    EosClient,
    EosCommandError,
    EosNotConnectedError,
    EosQueryTimeoutError,
)
from .eos_show import Show, ShowLoader
from .eos_spatial import AreaMap
from .version_probe import Capabilities, probe

logger = logging.getLogger(__name__)


@dataclass
class AppState:
    """In-process singleton holding mutable runtime state.

    Tools read and mutate this rather than receiving state through MCP Context,
    because the OSC client is genuinely process-global (one console per server).
    """

    client: EosClient | None = None
    capabilities: Capabilities | None = None
    show: Show | None = None
    area_map: AreaMap | None = None
    # Where the loaded area map came from, so update_area_map can persist
    # edits back to the same file.
    area_map_path: Any = None  # Path | None
    # The active programming context (venue-named: show/preshow/...). None
    # = no scoping. Broad spatial selections respect it; explicit naming
    # always wins. Set via set_programming_context; seeded from the map's
    # default_context on load.
    active_context: str | None = None
    settings: EosSettings = field(default_factory=get_settings)


_state = AppState()


def get_state() -> AppState:
    return _state


def reset_state_for_tests() -> None:
    global _state
    _state = AppState()


# --------------------------------------------------------------------- app


def create_app(
    *,
    instructions: str | None = None,
    host: str | None = None,
    port: int | None = None,
    streamable_http_path: str | None = None,
    token_verifier: Any = None,
    auth_server_provider: Any = None,
    auth: Any = None,
) -> FastMCP:
    """Build the FastMCP application with all currently-registered tools.

    A fresh state slot is preserved across reloads — the only side effect is
    the FastMCP instance itself.

    The auth/transport kwargs are used by the HTTP entry point; the stdio
    entry point omits them (stdio is local and unauthenticated). FastMCP
    forbids passing both `token_verifier` and `auth_server_provider`.
    """

    extra: dict[str, Any] = {}
    if host is not None:
        extra["host"] = host
    if port is not None:
        extra["port"] = port
    if streamable_http_path is not None:
        extra["streamable_http_path"] = streamable_http_path
    if token_verifier is not None:
        extra["token_verifier"] = token_verifier
    if auth_server_provider is not None:
        extra["auth_server_provider"] = auth_server_provider
    if auth is not None:
        extra["auth"] = auth

    app = FastMCP(
        name="eos-mcp",
        instructions=instructions or _DEFAULT_INSTRUCTIONS,
        **extra,
    )

    _register_connection_tools(app)
    _register_probe_tools(app)
    _register_show_tools(app)
    _register_patch_tools(app)
    _register_spatial_tools(app)
    _register_capability_tools(app)
    _register_command_tools(app)
    _register_sandbox_tools(app)
    _register_scene_tools(app)
    _register_effect_tools(app)
    _register_console_tools(app)
    _register_inspect_tools(app)
    _register_capability_resource(app)
    _register_show_resources(app)
    _register_prompts(app)

    return app


def autoload_area_map() -> None:
    """Load a default area map at startup so area queries work without a
    manual load_area_map call. Uses the configured path, else the bundled
    example. Failure is non-fatal (the user can still load_area_map)."""
    state = get_state()
    if state.area_map is not None:
        return
    path = state.settings.resolve_area_map_path()
    if path is None:
        return
    try:
        from .eos_spatial import load_area_map

        state.area_map = load_area_map(path)
        state.area_map_path = path
        logger.info("auto-loaded area map: %s (%d areas)", path, len(state.area_map.areas))
    except Exception:  # noqa: BLE001
        logger.warning("could not auto-load area map %s", path, exc_info=True)


_DEFAULT_INSTRUCTIONS = """\
You control an ETC Eos lighting console (Ion Xe / Element / Nomad) over OSC.
This server is for OFFLINE PROGRAMMING only - never use it during a live show.
AI-generated cues are written to a sandbox cue list and must be explicitly
promoted by the user before they touch the main show list.

Workflow:
1. connect_console(host?) - open the OSC TCP link and start receiving.
2. probe_capabilities() - confirm which /eos/get/* query families respond.
3. (later phases) load show, build area map, set channels, create sandbox cues.
4. promote_sandbox_cues(...) - only after the user explicitly approves a preview.
"""


# --------------------------------------------------------------------- tools


def _register_connection_tools(app: FastMCP) -> None:
    state = get_state()

    @app.tool(description="Open the OSC TCP connection to the Eos console.")
    async def connect_console(
        host: str | None = None,
        port: int | None = None,
        mode: str | None = None,
    ) -> dict[str, Any]:
        """Open (or reopen) the OSC link.

        Args:
            host: Console IP or hostname. Defaults to config (`127.0.0.1`).
            port: Console OSC RX TCP port. Defaults to 9000 (avoids Eos's
                native protocol on 3032).
            mode: OSC framing mode. `"1.0"` for packet-length-header (our
                default), `"1.1"` for SLIP (use this if Eos has "Use TCP
                SLIP" checked, typically with port 3037).
        """
        settings = state.settings
        host_resolved = host or settings.console_host
        port_resolved = port or settings.console_port
        mode_resolved = mode or settings.osc_mode

        if state.client is not None:
            await state.client.close()
            state.client = None

        client = EosClient(
            host=host_resolved,
            port=port_resolved,
            mode=mode_resolved,
            connect_timeout=settings.connect_timeout,
            default_query_timeout=settings.query_timeout,
            # Dedicated OSC user (default 2): keeps the MCP's command-line
            # traffic and display context off the human operator's, and makes
            # echo verification race-free. 0/None disables (legacy).
            user=settings.osc_user or None,
        )
        await client.connect()
        state.client = client

        try:
            token = await client.ping(timeout=settings.query_timeout)
        except EosQueryTimeoutError as exc:
            await client.close()
            state.client = None
            raise RuntimeError(
                f"Connected to {host_resolved}:{port_resolved} but no ping "
                f"reply within {settings.query_timeout:.1f}s - check that OSC "
                f"is enabled and the framing mode ({mode_resolved}) matches "
                f"Eos (SLIP=mode 1.1, Packet Length Header=mode 1.0)."
            ) from exc

        return {
            "host": host_resolved,
            "port": port_resolved,
            "mode": mode_resolved,
            "osc_user": client.user,
            "ping_token": token,
            "status": "connected",
            # Every session starts by connecting, so the venue's house
            # rules (or their ABSENCE — the new-venue signal) surface here.
            "venue_guidance": _venue_guidance_status(state.settings),
        }

    @app.tool(description="Close the OSC connection to the Eos console.")
    async def disconnect_console() -> dict[str, Any]:
        if state.client is None:
            return {"status": "not_connected"}
        await state.client.close()
        state.client = None
        state.capabilities = None
        return {"status": "disconnected"}

    @app.tool(description="Round-trip a ping to the console. Returns the echoed token.")
    async def ping_console(timeout: float | None = None) -> dict[str, Any]:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        token = await state.client.ping(timeout=timeout)
        return {"token": token}


def _register_probe_tools(app: FastMCP) -> None:
    state = get_state()

    @app.tool(
        description=(
            "Probe which /eos/get/* query families this console answers. "
            "Returns supported/unsupported flag lists and counts where available."
        ),
    )
    async def probe_capabilities() -> dict[str, Any]:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        caps = await probe(state.client)
        state.capabilities = caps
        return {
            "supported": caps.supported,
            "unsupported": caps.unsupported,
            "counts": caps.counts,
        }


# --------------------------------------------------------------------- resources


def _register_show_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        return state.client

    @app.tool(
        description=(
            "Load the show model. With no args, pulls a fresh live snapshot "
            "(patch + groups) via OSC. With `ascii_path`, parses a USITT "
            "ASCII (.asc) export instead (no console connection needed; also "
            "yields cues). The result is cached on the server."
        ),
    )
    async def load_show(ascii_path: str | None = None) -> dict[str, Any]:
        if ascii_path is not None:
            from pathlib import Path

            from .eos_ascii import parse_ascii_file

            p = Path(ascii_path).expanduser()
            if not p.is_file():
                raise FileNotFoundError(f"ASCII file not found: {p}")
            show = parse_ascii_file(p)
            state.show = show
            rig = _rig_snapshot_report(show)
            return {
                "source": "ascii",
                "path": str(p),
                "channels": len(show.channels),
                "groups": len(show.groups),
                "cues": len(show.cues),
                "loaded_at": show.loaded_at.isoformat(),
                "rig_changes": {k: v for k, v in rig.items() if k != "warnings"},
                "warnings": rig["warnings"],
            }

        client = _require_client()
        loader = ShowLoader(client)
        show = await loader.load_live()
        state.show = show
        rig = _rig_snapshot_report(show)
        return {
            "source": "live",
            "channels": len(show.channels),
            "groups": len(show.groups),
            "palettes": len(show.palettes),
            "presets": len(show.presets),
            "effects": len(show.effects),
            # A live load does NOT read cues (cue contents aren't queryable
            # over OSC; lists are enumerated live only when a tool needs one).
            # Reporting a literal 0 here once convinced the skill "the show
            # has no cues, tracking is impossible" while list 99 was actively
            # running — None means "not read", never "none exist".
            "cues": None,
            "cues_note": (
                "not read by a live load — enumerate a list live when needed "
                "(list_sandbox_cues; diagnose_channel walks the ACTIVE list "
                "itself) or load an ASCII export for stored cue contents"
            ),
            "loaded_at": show.loaded_at.isoformat(),
            "rig_changes": {k: v for k, v in rig.items() if k != "warnings"},
            # families skipped during a best-effort load (e.g. a palette
            # count timeout on older firmware) + rig-change notices —
            # surfaced, never silent.
            "warnings": list(loader.warnings) + rig["warnings"],
        }

    @app.tool(
        description=(
            "Parse a USITT ASCII (.asc) export and diff it against the "
            "currently-cached live show, reporting channel/group mismatches. "
            "Use after a live `load_show` to validate an ASCII export. Does "
            "not change the cached show."
        ),
    )
    async def diff_ascii(ascii_path: str) -> dict[str, Any]:
        from pathlib import Path

        from .eos_ascii import parse_ascii_file

        if state.show is None:
            raise RuntimeError("load_show (live) first, then diff_ascii")
        p = Path(ascii_path).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"ASCII file not found: {p}")
        ascii_show = parse_ascii_file(p)
        return _diff_shows(state.show, ascii_show)

    @app.tool(
        description=(
            "List channels from the cached show. `filter` matches against "
            "channel label substring (case-insensitive). `chan` restricts "
            "to a single channel number. `area` restricts to channels in a "
            "named area from the loaded area map (resolved via explicit "
            "channels + expanded groups)."
        ),
    )
    async def list_channels(
        filter: str | None = None,
        chan: int | None = None,
        area: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        if state.show is None:
            raise RuntimeError("call load_show first")
        channels = state.show.channels
        if area is not None:
            from .eos_spatial import resolve_area as _resolve

            result = _resolve(area, area_map=state.area_map, show=state.show)
            if not result.found:
                known = state.area_map.area_names() if state.area_map else []
                raise RuntimeError(
                    f"could not resolve area {area!r} via YAML or palettes. "
                    f"Known YAML areas: {known}."
                )
            area_chans = set(result.channels)
            channels = [c for c in channels if c.num in area_chans]
        if chan is not None:
            channels = [c for c in channels if c.num == chan]
        if filter:
            needle = filter.lower()
            channels = [c for c in channels if needle in c.label.lower()]
        truncated = len(channels) > limit
        out = [_summarize_channel(c) for c in channels[:limit]]
        return {
            "count": len(channels),
            "truncated": truncated,
            "channels": out,
        }

    @app.tool(description="List groups from the cached show.")
    async def list_groups(limit: int = 200) -> dict[str, Any]:
        if state.show is None:
            raise RuntimeError("call load_show first")
        groups = state.show.groups
        truncated = len(groups) > limit
        out = [
            {
                # whole-number groups read as ints (97), sub-groups as
                # floats (97.31) — matches how the console displays them
                "num": int(g.num) if g.num.is_integer() else g.num,
                "label": g.label,
                "uid": g.uid,
                "channels": g.channels,
            }
            for g in groups[:limit]
        ]
        return {
            "count": len(groups),
            "truncated": truncated,
            "groups": out,
        }

    @app.tool(
        description=(
            "Live OSC query for a single channel/part. Bypasses the cached "
            "show and returns whatever Eos has right now, including Augment3D "
            "position if patched. `found` is false ONLY when the console "
            "replied that the slot is empty; a read that gets no reply raises "
            "instead of being mistaken for 'unpatched'."
        ),
    )
    async def query_patch(channel: int, part: int = 1) -> dict[str, Any]:
        client = _require_client()
        loader = ShowLoader(client)
        patch_part = await loader.get_patch(channel, part)
        if patch_part is None:
            return {"found": False, "channel": channel, "part": part}
        return {"found": True, **patch_part.model_dump()}


def _summarize_channel(channel: object) -> dict[str, Any]:
    from .eos_show import Channel  # local import to keep module top-level lean

    assert isinstance(channel, Channel)
    primary = channel.primary
    return {
        "num": channel.num,
        "label": channel.label,
        "parts": len(channel.parts),
        "type": f"{primary.manufacturer} {primary.model}".strip() if primary else "",
        "address": primary.address if primary else 0,
        "position": primary.position.model_dump() if primary and primary.position else None,
    }


def _diff_shows(live: Show, ascii_show: Show) -> dict[str, Any]:
    """Compare a live show against an ASCII-parsed one. Reports channel and
    group set differences and per-field mismatches on shared channels.
    Labels are compared case-insensitively and whitespace-trimmed.
    """
    live_ch = {c.num: c for c in live.channels}
    asc_ch = {c.num: c for c in ascii_show.channels}
    live_nums = set(live_ch)
    asc_nums = set(asc_ch)

    chan_mismatches: list[dict[str, Any]] = []
    for num in sorted(live_nums & asc_nums):
        lc, ac = live_ch[num], asc_ch[num]
        diffs: dict[str, Any] = {}
        if lc.label.strip().lower() != ac.label.strip().lower():
            diffs["label"] = {"live": lc.label, "ascii": ac.label}
        lp, ap = lc.primary, ac.primary
        if lp and ap and lp.address != ap.address:
            diffs["address"] = {"live": lp.address, "ascii": ap.address}
        if len(lc.parts) != len(ac.parts):
            diffs["parts"] = {"live": len(lc.parts), "ascii": len(ac.parts)}
        if diffs:
            chan_mismatches.append({"chan": num, "diffs": diffs})

    live_g = {g.num: g for g in live.groups}
    asc_g = {g.num: g for g in ascii_show.groups}
    group_mismatches: list[dict[str, Any]] = []
    for num in sorted(set(live_g) & set(asc_g)):
        lg, ag = live_g[num], asc_g[num]
        diffs = {}
        if lg.label.strip().lower() != ag.label.strip().lower():
            diffs["label"] = {"live": lg.label, "ascii": ag.label}
        if sorted(lg.channels) != sorted(ag.channels):
            diffs["channels"] = {"live": lg.channels, "ascii": ag.channels}
        if diffs:
            group_mismatches.append({"group": num, "diffs": diffs})

    match = (
        live_nums == asc_nums
        and not chan_mismatches
        and set(live_g) == set(asc_g)
        and not group_mismatches
    )
    return {
        "match": match,
        "channels": {
            "live_only": sorted(live_nums - asc_nums),
            "ascii_only": sorted(asc_nums - live_nums),
            "mismatches": chan_mismatches,
        },
        "groups": {
            "live_only": sorted(set(live_g) - set(asc_g)),
            "ascii_only": sorted(set(asc_g) - set(live_g)),
            "mismatches": group_mismatches,
        },
    }


def _register_patch_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    async def _patch_nav(client: EosClient, *, into: bool) -> None:
        # Patch ops require the Patch display (Type errors in Live); double-tap
        # the Patch key to open it, and Live to leave. press_key routes through
        # the dedicated OSC user, so this moves OUR display context, not the
        # operator's screen.
        key = "patch" if into else "live"
        taps = 2 if into else 1
        for _ in range(taps):
            await client.press_key(key, settle=0.2)

    @app.tool(
        description=(
            "Patch a fixture TYPE onto channels over OSC — yes, this works "
            "(in the Patch display). Assigns a real personality (params, color "
            "model, focus), not a generic dimmer. `manufacturer` + `model` must "
            "match the Eos fixture library (e.g. 'Martin' + 'Mac Aura "
            "Standard', 'ETC' + 'Source Four LED Series 2 Lustr'); a wrong name "
            "fails silently, so the tool reads the patch back and tells you if "
            "it didn't resolve. Optional starting `address` (a channel range "
            "auto-offsets each fixture's footprint) and `label`. NOTE: this "
            "MODIFIES the show's patch (not sandboxed). This is how to add "
            "movers/LEDs to a rig — including building a test rig — over OSC."
        ),
    )
    async def patch_fixture(
        channels: list[int],
        manufacturer: str,
        model: str,
        address: int | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_patch import (
            patch_address_command,
            patch_label_command,
            patch_type_command,
        )

        client = _require_client()
        if not channels:
            raise ValueError("specify at least one channel")
        try:
            type_cmd = patch_type_command(channels, manufacturer, model)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc

        # Pre-flight (computed BEFORE the patch mutates the cache): does the
        # requested address collide with existing fixtures? Double-patching
        # is legal on Eos and sometimes intentional — warn, never block.
        address_warnings: list[str] = []
        if address is not None and state.show is not None:
            from .eos_rig import address_conflicts

            conf = address_conflicts(state.show, address, len(channels))
            if conf["exact"]:
                address_warnings.append(
                    f"address {address} is ALREADY IN USE by "
                    f"{', '.join(conf['exact'])} — double-patching is legal but "
                    f"confirm it's intended (highest address in use: "
                    f"{conf['highest_in_use']})"
                )
            elif conf["nearby"]:
                address_warnings.append(
                    f"fixtures patched just above address {address} may overlap "
                    f"the new footprint: {', '.join(conf['nearby'])} (highest "
                    f"address in use: {conf['highest_in_use']})"
                )

        await _patch_nav(client, into=True)
        sent: list[str] = []
        for cmd in [type_cmd]:
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.3)
        if address is not None:
            cmd = patch_address_command(channels, address)
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.2)
        if label:
            cmd = patch_label_command(channels, label)
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.2)
        await _patch_nav(client, into=False)

        # Read back to confirm the type resolved (a bad library name is silent).
        loader = ShowLoader(client)
        results = []
        ok = True
        for ch in channels:
            part = await loader.get_patch(ch, 1)
            # Require BOTH manufacturer AND model to match — an OR-match would
            # report success when the type silently resolved to a *different*
            # fixture from the same manufacturer.
            patched = False
            if part is not None and part.manufacturer:
                # The command line REQUIRES underscores in multi-word names,
                # but the console reads back with spaces ('SL_Bar_660...' ->
                # 'SL Bar 660...') — normalize both sides so a caller passing
                # command-line form isn't told the patch failed (found via a
                # false 'patched: False' on the multicell bar, 2026-08-02).
                got_mfr = part.manufacturer.lower().replace("_", " ")
                got_mdl = (part.model or "").lower().replace("_", " ")
                req_mfr = manufacturer.strip().lower().replace("_", " ")
                req_mdl = model.strip().lower().replace("_", " ")
                mfr_ok = req_mfr in got_mfr or got_mfr in req_mfr
                mdl_ok = bool(got_mdl) and (req_mdl in got_mdl or got_mdl in req_mdl)
                patched = mfr_ok and mdl_ok
            ok = ok and patched
            # Keep the cached show in sync: a stale snapshot makes capability
            # dispatch mis-route (e.g. withhold color from a just-patched LED
            # the cache still thinks is a dimmer).
            _update_cached_show_patch(ch, part)
            results.append(
                {
                    "channel": ch,
                    "patched": patched,
                    "manufacturer": part.manufacturer if part else "",
                    "model": part.model if part else "",
                    "address": part.address if part else 0,
                }
            )
        warnings: list[str] = list(address_warnings)
        if not ok:
            warnings.append(
                f"some channels didn't take the type — check the library name "
                f"{manufacturer!r} / {model!r} (must match the Eos library)"
            )
        if state.show is not None:
            warnings.append(
                "cached show updated for these channels from a live readback; "
                "run load_show for full fidelity (multi-part fixtures, "
                "ASCII-derived capabilities)"
            )
            if ok and state.area_map is not None:
                from .eos_rig import unmapped_channels

                unmapped = set(unmapped_channels(state.show, state.area_map))
                missing = [c for c in channels if c in unmapped]
                if missing:
                    warnings.append(
                        f"newly patched channel(s) "
                        f"{', '.join(map(str, missing))} are in NO area — "
                        f"area-based looks will never include them; ask which "
                        f"area(s) they cover and use update_area_map"
                    )
        return {
            "ok": ok,
            "commands": sent,
            "channels": results,
            "warnings": warnings,
        }

    @app.tool(
        description=(
            "Unpatch channels (clear the FIXTURE: type, address, label) over "
            "OSC, in the Patch display. MODIFIES the show's patch. IMPORTANT: "
            "patch and live LEVEL are separate things — unpatching removes the "
            "fixture but does NOT change the channel's level, so a channel "
            "left at e.g. 75% keeps that level (it just controls nothing now). "
            "This reads back BOTH: whether the fixture cleared AND each "
            "channel's residual live level, and warns when a cleared channel "
            "still holds a level. Pass release_level=true to also take those "
            "channels to Out in the same step (fully 'remove' the channel)."
        ),
    )
    async def unpatch_fixture(
        channels: list[int], release_level: bool = False
    ) -> dict[str, Any]:
        import asyncio

        from .eos_fixture import format_channel_selection
        from .eos_patch import unpatch_command

        client = _require_client()
        if not channels:
            raise ValueError("specify at least one channel")
        cmd = unpatch_command(channels)
        await _patch_nav(client, into=True)
        await client.newcmd(cmd)
        await asyncio.sleep(0.3)
        await _patch_nav(client, into=False)

        # Optionally release the now-orphaned live level (a patch op doesn't
        # touch the level otherwise — that orthogonality is what confuses).
        released = False
        if release_level:
            await client.go_live()
            await client.newcmd(f"{format_channel_selection(channels)} At Out #")
            await asyncio.sleep(0.2)
            released = True

        # Read back BOTH dimensions: the fixture (get_patch) and the live
        # level (active/chan). An unpatch that silently failed must not be
        # reported as success; a residual level must be surfaced, not hidden.
        loader = ShowLoader(client)
        results = []
        warnings: list[str] = []
        ok = True
        for ch in channels:
            part = await loader.get_patch(ch, 1)
            cleared = part is None
            ok = ok and cleared
            _update_cached_show_patch(ch, part)
            level = await _read_live_level(client, ch)
            results.append({"channel": ch, "cleared": cleared, "live_level": level})
            if not cleared:
                warnings.append(
                    f"chan {ch} is still patched — the unpatch did not take"
                )
            elif level is not None and level > 0:
                warnings.append(
                    f"chan {ch} fixture removed, but the channel still holds a "
                    f"live level of {level:g}% (it controls nothing now). This "
                    f"is patch vs level — they're separate. "
                    + (
                        "Released to Out."
                        if released
                        else "Re-run with release_level=true, or set it Out, to "
                        "clear it."
                    )
                )
        return {
            "ok": ok,
            "command": cmd,
            "released_level": released,
            "channels": results,
            "warnings": warnings,
        }


def _rig_snapshot_report(show: Show) -> dict[str, Any]:
    """Diff the just-loaded rig against the persisted snapshot (one file per
    console endpoint), persist the new fingerprint, and surface what changed
    plus integration notes for new fixtures. The OFFLINE rig-evolution model:
    instruments get added/moved/retyped at the desk, overnight, with the MCP
    not running — this is where we notice."""
    from . import eos_rig

    state = get_state()
    host = state.client.host if state.client is not None else "offline"
    port = state.client.port if state.client is not None else 0
    path = eos_rig.snapshot_path(state.settings.snapshot_dir, host, port)

    fp = eos_rig.rig_fingerprint(show)
    prev = eos_rig.load_snapshot(path)
    report: dict[str, Any] = {"snapshot_path": str(path)}
    warnings: list[str] = []
    if prev is None:
        report["first_snapshot"] = True
    else:
        old_fp, saved_at = prev
        diff = eos_rig.diff_fingerprints(old_fp, fp)
        report["since"] = saved_at
        report["changed"] = not diff.empty
        if not diff.empty:
            report["diff"] = diff.model_dump()
            warnings.extend(f"rig change since {saved_at}: {line}" for line in diff.summary())
            warnings.extend(eos_rig.impact_notes(show, diff.added))
            if diff.added and state.area_map is not None:
                unmapped_new = [
                    c for c in diff.added
                    if c in set(eos_rig.unmapped_channels(show, state.area_map))
                ]
                if unmapped_new:
                    warnings.append(
                        f"new channel(s) {', '.join(map(str, unmapped_new))} are in "
                        f"NO area — area-based looks will never include them; ask "
                        f"which area(s) they cover and use update_area_map"
                    )
    try:
        eos_rig.save_snapshot(path, fp, source=show.source)
    except OSError:
        warnings.append(f"could not persist the rig snapshot to {path}")
    report["warnings"] = warnings
    return report


async def _rig_staleness_warnings(spot_check: list[int] | None = None) -> list[str]:
    """Cheap pre-write staleness probe (the offline model's answer to 'the
    patch may have changed since load'): compare the console's live patch
    count against the cached show, and spot-check ONE consulted channel's
    type/address. On a live-sourced cache mismatch: reload, re-diff, and say
    so; on an ASCII-sourced mismatch: warn (reloading would discard the
    export's richer capability data). A probe timeout is reported, never
    treated as 'unchanged'."""
    state = get_state()
    if state.show is None or state.client is None:
        return []
    try:
        msg = await state.client.query(
            "/eos/get/patch/count",
            expect="/eos/out/get/patch/count",
            # capped: this is a pre-write sanity probe, not a load
            timeout=min(state.settings.query_timeout, 1.0),
        )
        live_count = int(list(msg.params)[0]) if msg.params else 0
    except TimeoutError:
        return ["could not verify the rig is unchanged (patch count read timed out)"]

    cached_count = sum(len(c.parts) for c in state.show.channels)
    mismatch = live_count != cached_count

    if not mismatch and spot_check:
        # counts can match across a retype/readdress — verify one consulted
        # channel's identity directly (cheap single get).
        chan = spot_check[0]
        cached = state.show.channel(chan)
        if cached is not None and cached.primary is not None:
            # capped like the count probe: a sanity check, not a load
            loader = ShowLoader(
                state.client,
                per_index_timeout=min(state.settings.query_timeout, 1.0),
            )
            try:
                live_part = await loader.get_patch(chan, 1)
            except EosQueryTimeoutError:
                return [f"could not verify chan {chan} is unchanged (patch read timed out)"]
            cp = cached.primary
            if (
                live_part is None
                or live_part.manufacturer != cp.manufacturer
                or live_part.model != cp.model
                or live_part.address != cp.address
            ):
                mismatch = True

    if not mismatch:
        return []

    warnings = [
        f"rig changed since the show was loaded "
        f"({live_count} patch entries on the console vs {cached_count} cached)"
    ]
    if state.show.source == "live":
        loader = ShowLoader(state.client)
        fresh = await loader.load_live()
        state.show = fresh
        report = _rig_snapshot_report(fresh)
        warnings.append("reloaded the show from the console before acting")
        warnings.extend(report.get("warnings", []))
    else:
        warnings.append(
            "the cached show came from an ASCII export — reload_show from a "
            "fresh export (or load_show live) to refresh it; proceeding with "
            "the cached capabilities"
        )
    return warnings


async def _read_live_level(client: EosClient, chan: int) -> float | None:
    """Read one channel's current live INTENSITY (its output level), which is
    ORTHOGONAL to its patch: an unpatched channel can still hold a level, and
    a patched channel can be at 0. Selecting the channel streams
    `/eos/out/active/chan` as e.g. '62  [75] ...'; a re-select of an
    already-selected channel won't re-stream, so we bounce off a scratch
    channel first. Returns the level 0-100, or None if it couldn't be read."""
    import asyncio
    import re

    captured: dict[str, str] = {"text": ""}

    def _on(m: Any) -> None:
        p = list(m.params)
        if p:
            captured["text"] = str(p[0])

    client.on("/eos/out/active/chan", _on)
    try:
        await client.subscribe(True)
        await client.newcmd("Chan 9997 #")
        await asyncio.sleep(0.2)
        captured["text"] = ""
        await client.newcmd(f"Chan {chan} #")
        await asyncio.sleep(0.4)
    finally:
        client.off("/eos/out/active/chan", _on)
    m = re.search(r"\[\s*(\w+)\s*\]", captured["text"])
    if not m:
        return None
    tok = m.group(1).lower()
    if tok in ("fl", "full"):
        return 100.0
    if tok in ("out",):
        return 0.0
    try:
        return float(tok)
    except ValueError:
        return None


_GUIDANCE_CONTENT_CAP = 6000  # chars served inline before truncation


def _venue_guidance_status(settings: EosSettings) -> dict[str, Any]:
    """The venue-guidance file's state, served wherever a session starts.

    Present: the full content rides along (house rules are short; capped
    defensively) so the skill can honor it without another fetch — the
    skills PRIORITIZE these rules over their generalities. Absent: an
    explicit new-venue note, so a fresh setup gets OFFERED conversational
    capture instead of silence (the cold-start answer: nothing to copy —
    the conversation writes the file via update_venue_guidance).
    """
    from .eos_guidance import read_guidance

    path = settings.resolve_guidance_path()
    content = read_guidance(path)
    if content is None:
        return {
            "present": False,
            "path": str(path),
            "note": (
                "no venue guidance file — if this is a new venue setup, "
                "offer to capture the theater's house rules "
                "conversationally (update_venue_guidance); operational "
                "facts only, never standing creative choices"
            ),
        }
    truncated = len(content) > _GUIDANCE_CONTENT_CAP
    return {
        "present": True,
        "path": str(path),
        "content": content[:_GUIDANCE_CONTENT_CAP],
        **({"truncated": "read venue://guidance for the rest"} if truncated else {}),
        "note": (
            "this venue's house rules — they OVERRIDE the skills' "
            "general guidance wherever the two conflict"
        ),
    }


async def _sample_channel(
    client: EosClient, chan: int, settle: float
) -> tuple[dict[str, dict], dict[str, float]]:
    """Sample one channel's live parameter wheels over `settle` seconds.

    Returns ``(summary, color_hs)`` where `summary` is the per-parameter
    movement roll-up from `summarize_samples` and `color_hs` is the console's
    resolved hue/sat. Selecting a scratch channel first forces Eos to re-stream
    the target's current wheel values (a re-select of an already-selected
    channel won't re-stream). The caller must have `subscribe(True)` on so the
    live wheel/color stream flows. Shared by inspect_channels and the
    diagnostic's movement check."""
    import asyncio

    from .eos_inspect import summarize_samples, wheel_label

    samples: list[tuple[str, float]] = []
    color_hs: dict[str, float] = {}

    def on_wheel(m: Any, _s: list = samples) -> None:
        p = list(m.params)
        if len(p) >= 3:
            try:
                _s.append((wheel_label(str(p[0])), float(p[2])))
            except (TypeError, ValueError):
                pass

    def on_hs(m: Any, _hs: dict = color_hs) -> None:
        p = list(m.params)
        if len(p) >= 2:
            try:
                _hs["hue"], _hs["sat"] = round(float(p[0]), 1), round(float(p[1]), 1)
            except (TypeError, ValueError):
                pass

    client.on("/eos/out/active/wheel/", on_wheel)
    client.on("/eos/out/color/hs", on_hs)
    try:
        await client.newcmd("Chan 9997 #")
        await asyncio.sleep(0.25)
        await client.newcmd(f"Chan {chan} #")
        await asyncio.sleep(max(0.6, settle))
    finally:
        client.off("/eos/out/active/wheel/", on_wheel)
        client.off("/eos/out/color/hs", on_hs)
    return summarize_samples(samples), color_hs


_NOT_A_CELL = "channel list is empty"  # Eos's rejection for a nonexistent cell


async def _sample_cells(
    client: EosClient,
    chan: int,
    *,
    cells: list[int] | None = None,
    max_cells: int = 24,
    settle: float = 0.4,
) -> tuple[list[dict[str, Any]], int | None]:
    """Walk a channel's cells, sampling each one's own live values.

    Per-cell readback verified live 2026-08-02 (probe_multicell{,2}):
    selecting a cell (`Chan N Cell k #`) streams THAT CELL's params on the
    implicit-output wheels + /eos/out/color/hs, and a nonexistent cell —
    including cell 1 on any non-multicell channel — is REJECTED with
    'Channel List is Empty', which the echo verify raises on. So the walk
    doubles as detection ([] on the first cell = not multicell) and as
    cell-count discovery (first rejection past the end).

    The wheel stream emits CHANGES only, keyed by wheel slot; wheel state
    is carried across selections (silence between two cells means their
    values are equal) and slots the new selection lacks are blanked
    explicitly by the console. A scratch-select primes a full dump.

    Returns (cell_samples, cell_count). cell_count is None when the walk
    hit max_cells without finding the end (count unknown, >= last walked).
    """
    import asyncio

    from .eos_inspect import wheel_label

    wheels: dict[str, tuple[str, float]] = {}  # wheel slot -> (param, value)
    hs: dict[str, float] = {}

    def on_wheel(m: Any) -> None:
        p = list(m.params)
        slot = m.address.rsplit("/", 1)[-1]
        if len(p) >= 3:
            name = wheel_label(str(p[0]))
            try:
                value = float(p[2])
            except (TypeError, ValueError):
                return
            if name:
                wheels[slot] = (name, value)
            else:
                wheels.pop(slot, None)  # console blanked this slot

    def on_hs(m: Any) -> None:
        p = list(m.params)
        if len(p) >= 2:
            try:
                hs["hue"], hs["sat"] = round(float(p[0]), 1), round(float(p[1]), 1)
            except (TypeError, ValueError):
                pass
        else:
            hs.clear()

    client.on("/eos/out/active/wheel/", on_wheel)
    client.on("/eos/out/color/hs", on_hs)
    out: list[dict[str, Any]] = []
    count: int | None = None
    try:
        await client.newcmd("Chan 9997 #")  # prime a full dump on next select
        await asyncio.sleep(0.25)
        targets = cells if cells is not None else list(range(1, max_cells + 1))
        for k in targets:
            try:
                await client.newcmd(f"Chan {chan} Cell {k} #", verify=True)
            except EosCommandError as exc:
                if _NOT_A_CELL in str(exc).lower():
                    if cells is None:
                        count = k - 1  # walked off the end
                        break
                    out.append({"cell": k, "error": "no such cell"})
                    continue
                raise
            await asyncio.sleep(settle)
            params = {name: round(v, 2) for name, v in wheels.values()}
            out.append(
                {
                    "cell": k,
                    "intensity": params.get("Intens"),
                    "color_hs": dict(hs) or None,
                    "params": params,
                }
            )
    finally:
        client.off("/eos/out/active/wheel/", on_wheel)
        client.off("/eos/out/color/hs", on_hs)
    return out, count


async def _run_diagnose_channel(
    client: EosClient,
    channel: int,
    *,
    trace: bool = False,
    max_lookback: int = 20,
) -> dict[str, Any]:
    """The "why is this light on?" diagnostic (see the diagnose_channel tool).

    Module-level so a live smoke script and functional tests can drive the real
    orchestration against a client without the FastMCP layer. Cheapest checks
    first; the flickering backward trace runs ONLY on trace=True (the caller's
    consent gate). Reads and reasons only — never changes a level or records a
    cue."""
    import asyncio

    from .eos_cmd import go_to_cue
    from .eos_diagnose import LEVEL_TOL, LIT_THRESHOLD, CueLevel, trace_origin
    from .eos_inspect import moving_params
    from .eos_sandbox import Sandbox

    def _fmt_cue(c: tuple[int, float] | None) -> str | None:
        return None if c is None else f"{c[0]}/{c[1]:g}"

    # subscribe gates the live wheel/level streams the checks below read.
    await client.subscribe(True)
    await asyncio.sleep(0.3)

    # The DESK's active cue must be read on demand via a throwaway
    # connection's state dump: our own connection's active-cue stream follows
    # our dedicated OSC user's (empty) playback context the moment we send a
    # command, and stops relaying the desk's moves (verified 2026-07-09,
    # probe_active_cue6 — trusting the connection cache is exactly what made
    # the diagnostic claim "no cue is running" on a console parked on 99/2).
    try:
        active = await client.read_console_active_cue()
    except Exception:  # noqa: BLE001 — degraded fallback, never a hard stop
        active = client.active_cue  # last seen on this connection (may lag)

    # 1. Symptom — is it actually lit? (no flicker)
    level = await _read_live_level(client, channel)
    if level is None:
        return {
            "channel": channel,
            "status": "unreadable",
            "active_cue": _fmt_cue(active),
            "message": (
                f"I couldn't read channel {channel}'s level — try again, or "
                "check the console connection."
            ),
        }
    if level <= LIT_THRESHOLD:
        return {
            "channel": channel,
            "lit": False,
            "level": level,
            "active_cue": _fmt_cue(active),
            "status": "not_lit",
            "message": (
                f"Channel {channel} is at {level:g}% — it isn't really on, so "
                "there's nothing to explain."
            ),
        }

    # 2. Movement — an effect or a live fade? (no flicker)
    summary, _hs = await _sample_channel(client, channel, settle=2.5)
    moving = moving_params(summary)
    if moving:
        return {
            "channel": channel,
            "lit": True,
            "level": level,
            "moving": moving,
            "active_cue": _fmt_cue(active),
            "status": "moving",
            "message": (
                f"Channel {channel} is at {level:g}% and its "
                f"{', '.join(moving)} is changing — most likely an effect or "
                "a live fade. (This first version can't yet name which "
                "effect it is.)"
            ),
        }

    # Steady + lit. The no-flicker phase stops here and hands the flicker
    # decision to the user via the skill (consent gate).
    if not trace:
        return {
            "channel": channel,
            "lit": True,
            "level": level,
            "moving": [],
            "active_cue": _fmt_cue(active),
            "status": "steady",
            "likely_cause": "tracking",
            "flicker_warning": True,
            "message": (
                f"Channel {channel} is steady at {level:g}% and not moving. "
                "The most likely reason is TRACKING — a level set in an "
                "earlier cue that holds forward to here. To find exactly "
                "which cue it came from I'd step back through the cues, "
                "which briefly flickers the stage. If that's OK, run again "
                "with trace=True. (I can't see submaster, park, or manual "
                "levels — if it isn't tracking I'll tell you.)"
            ),
        }

    # 3+4. Consent-gated backward trace (trace=True) — VISIBLE FLICKER.
    if active is None:
        return {
            "channel": channel,
            "lit": True,
            "level": level,
            "status": "no_active_cue",
            "message": (
                "No cue is active, so there's nothing to trace back "
                f"through. Channel {channel}'s {level:g}% is coming from a "
                "submaster, a park, or a manual level — none of which this "
                "version can read yet."
            ),
        }

    list_num, active_num = active
    try:
        cues = await Sandbox(client, list_num=list_num).list_cues()
    except Exception as exc:  # noqa: BLE001 — surface the read failure honestly
        return {
            "channel": channel,
            "lit": True,
            "level": level,
            "active_cue": _fmt_cue(active),
            "status": "trace_failed",
            "message": f"I couldn't read the cues in list {list_num}: {exc}",
        }
    priors = sorted((c.num for c in cues if c.num < active_num), reverse=True)

    readings: list[CueLevel] = []
    truncated = False
    try:
        await client.newcmd(go_to_cue(list_num, active_num, time=0))
        await asyncio.sleep(0.2)
        base = await _read_live_level(client, channel)
        readings.append(CueLevel(active_num, base))
        for walked, num in enumerate(priors):
            if walked >= max_lookback:
                truncated = True
                # We stopped looking, not the value stopped — a None reading
                # makes trace_origin report 'tracking_at_least' honestly.
                readings.append(CueLevel(num, None))
                break
            await client.newcmd(go_to_cue(list_num, num, time=0))
            await asyncio.sleep(0.2)
            lv = await _read_live_level(client, channel)
            readings.append(CueLevel(num, lv))
            if lv is None:
                break  # honest stop on an unreadable cue
            if base is None or abs(lv - base) > LEVEL_TOL:
                break  # the cue where it changed — origin is the one after
    finally:
        # RESTORE the starting cue no matter what happened above, and settle so
        # the console's active-cue push lands (the cache is updated by the push,
        # not the send) — otherwise the restored cue reads stale right after.
        await client.newcmd(go_to_cue(list_num, active_num, time=0))
        await asyncio.sleep(0.3)

    res = trace_origin(readings)
    origin_s = None if res.origin_cue is None else f"{list_num}/{res.origin_cue:g}"
    active_s = f"{list_num}/{active_num:g}"
    messages = {
        "set_here": (
            f"Channel {channel} is set right here in cue {active_s} at "
            f"{level:g}% — it's not tracking in from an earlier cue."
        ),
        "tracking": (
            f"Channel {channel} is on because cue {origin_s} set it to "
            f"{level:g}% and nothing has changed it since — it's tracking "
            f"forward to the current cue ({active_s}). Want me to bring it "
            "out here? I'd change it live; saving that into the cue is a "
            "separate step you'd ask for."
        ),
        "origin_at_list_start": (
            f"Channel {channel} has been at {level:g}% since cue {origin_s} "
            f"(the earliest cue I read) and is tracking forward to "
            f"{active_s}. Want me to bring it out here? That's a live "
            "change; saving it into the cue is a separate step."
        ),
        "tracking_at_least": (
            f"Channel {channel} is tracking from at least cue {origin_s} "
            "(possibly earlier — I "
            + (
                "stopped after the look-back limit"
                if truncated
                else "hit a cue I couldn't read"
            )
            + f") forward to {active_s}. I can bring it out here live if "
            "you'd like."
        ),
        "inconclusive": (
            f"I couldn't read enough cues to be sure why channel {channel} "
            "is lit. It may be tracking, or it may be a submaster, park, or "
            "manual level I can't see."
        ),
    }
    return {
        "channel": channel,
        "lit": True,
        "level": level,
        "active_cue": active_s,
        "status": "traced",
        "reason": res.reason,
        "tracking": res.tracking,
        "origin_cue": origin_s,
        "truncated": truncated,
        "restored_cue": active_s,
        "readings": [{"cue": f"{list_num}/{r.cue:g}", "level": r.level} for r in readings],
        "message": messages.get(res.reason, messages["inconclusive"]),
    }


def _update_cached_show_patch(chan: int, part: Any) -> None:
    """Sync ONE channel of the cached show with a live patch readback, so
    capability dispatch doesn't run on a stale snapshot after patch_fixture /
    unpatch_fixture. `part` is the PatchPart read back (None = unpatched →
    the channel is removed). No-op when no show is cached."""
    state = get_state()
    if state.show is None:
        return
    from .eos_show import Channel

    state.show.channels = [c for c in state.show.channels if c.num != chan]
    if part is not None:
        state.show.channels.append(
            Channel(num=chan, label=part.label, parts=[part])
        )
        state.show.channels.sort(key=lambda c: c.num)


def _register_spatial_tools(app: FastMCP) -> None:
    state = get_state()

    @app.tool(
        description=(
            "Load a stage area map from a YAML or JSON file. The area map "
            "names stage regions (DSL, DSC, E3, ...) and lists the channels "
            "and groups that light each. Cached on the server; used by "
            "`list_channels(area=...)` and `resolve_area`."
        ),
    )
    async def load_area_map(path: str) -> dict[str, Any]:
        from pathlib import Path

        from .eos_spatial import load_area_map as _load

        amap = _load(path)
        state.area_map = amap
        state.area_map_path = Path(path).expanduser()
        out: dict[str, Any] = {
            "path": str(path),
            "areas": amap.area_names(),
            "count": len(amap.areas),
        }
        if amap.venue_config is not None:
            out["venue"] = amap.venue_config.summary()
            if amap.venue_config.default_context:
                state.active_context = amap.venue_config.default_context
                out["active_context"] = state.active_context
                out["note"] = (
                    "the map declares a default programming context — broad "
                    "selections respect it; set_programming_context to switch"
                )
        return out

    def _persist_area_map() -> tuple[Any, list[str]]:
        """Write the loaded area map back to disk and reload it.

        Shared by update_area_map and import_magic_sheet. Structured fields
        (incl. venue_config, polygon/bbox) survive the rewrite; comments do
        not. NEVER overwrites the bundled example template — redirects to a
        user-writable copy and switches the server to it.
        """
        import yaml as _yaml

        from .eos_spatial import load_area_map as _load

        warnings = ["the YAML file was rewritten — comments are not preserved"]
        from pathlib import Path as _Path

        path = _Path(state.area_map_path)
        if state.settings.is_bundled_area_map(path):
            path = state.settings.user_area_map_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            warnings.append(
                f"the loaded map is the bundled example template — your edit "
                f"was saved to a copy at {path} instead (the template is left "
                f"untouched). Set EOS_MCP_AREA_MAP_PATH to this copy, or "
                f"load_area_map it, to keep using your edits across restarts."
            )
        path.write_text(
            _yaml.safe_dump(
                state.area_map.model_dump(exclude_none=True, exclude_defaults=False),
                sort_keys=False,
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        # Point the server at wherever we actually wrote (so the next edit
        # lands in the same place, not back on the template).
        state.area_map_path = path
        # Round-trip sanity: reload from disk so what we hold is exactly what
        # the file now says (a serialization bug surfaces here, loudly).
        state.area_map = _load(path)
        return path, warnings

    @app.tool(
        description=(
            "Add or remove channels in a named stage area and PERSIST the "
            "change to the area-map YAML — the one-step way to integrate a "
            "newly hung instrument ('the two new movers cover DSC'). Creates "
            "the area if it doesn't exist (create_if_missing). Works offline "
            "(writes the file; no console needed). If the loaded map is the "
            "bundled example TEMPLATE, the edit is redirected to a "
            "user-writable copy (the template is never modified) and the "
            "result says where it was saved. NOTE: the YAML is rewritten — "
            "comments are not preserved (structured fields, including "
            "venue_config, ARE preserved — durable venue facts belong in "
            "fields, not comments)."
        ),
    )
    async def update_area_map(
        area: str,
        add_channels: list[int] | None = None,
        remove_channels: list[int] | None = None,
        description: str | None = None,
        create_if_missing: bool = True,
        add_tags: list[str] | None = None,
        remove_tags: list[str] | None = None,
        add_aliases: list[str] | None = None,
        remove_aliases: list[str] | None = None,
        center: list[float] | None = None,
        bbox: list[float] | None = None,
        geometry_source: str | None = None,
    ) -> dict[str, Any]:

        from .eos_spatial import Area

        changes = (
            add_channels or remove_channels or description is not None
            or add_tags or remove_tags or add_aliases or remove_aliases
            or center or bbox or geometry_source is not None
        )
        if not changes:
            raise ValueError(
                "nothing to change (give channels/tags/aliases/description/"
                "geometry arguments)"
            )
        if state.area_map is None:
            raise RuntimeError("no area map loaded — call load_area_map first")
        if state.area_map_path is None:
            raise RuntimeError(
                "the loaded area map has no file path to persist to — load it "
                "with load_area_map(path) first"
            )
        target = state.area_map.find(area)
        created = False
        if target is None:
            if not create_if_missing:
                known = state.area_map.area_names()
                raise RuntimeError(f"area {area!r} not found. Known areas: {known}")
            target = Area(name=area.strip())
            state.area_map.areas.append(target)
            created = True
        if description is not None:
            target.description = description
        chans = set(target.channels)
        chans.update(add_channels or [])
        chans.difference_update(remove_channels or [])
        target.channels = sorted(chans)
        # tags/aliases: order-preserving add, exact remove (case-sensitive
        # tags — they're venue vocabulary, echo them back as given)
        for t in add_tags or []:
            if t not in target.tags:
                target.tags.append(t)
        target.tags = [t for t in target.tags if t not in set(remove_tags or [])]
        for al in add_aliases or []:
            if al not in target.aliases:
                target.aliases.append(al)
        target.aliases = [
            a for a in target.aliases if a not in set(remove_aliases or [])
        ]
        # coarse geometry from conversation (the "described" rung of the
        # spatial-knowledge ladder): a center becomes a small bbox when no
        # explicit bbox is given, and provenance is stamped honestly.
        if bbox is not None:
            target.bbox = bbox
        elif center is not None:
            cx, cy = center
            target.bbox = [
                round(max(0.0, cx - 0.08), 4), round(max(0.0, cy - 0.08), 4),
                round(min(1.0, cx + 0.08), 4), round(min(1.0, cy + 0.08), 4),
            ]
        if geometry_source is not None:
            target.geometry_source = geometry_source
        elif (bbox is not None or center is not None) and not target.geometry_source:
            target.geometry_source = "described"

        path, warnings = _persist_area_map()
        reloaded = state.area_map.find(area) or target
        return {
            "area": target.name,
            "created": created,
            "channels": reloaded.channels,
            "tags": reloaded.tags,
            "aliases": reloaded.aliases,
            "bbox": reloaded.bbox,
            "geometry_source": reloaded.geometry_source,
            "path": str(path),
            "warnings": warnings,
        }

    @app.tool(
        description=(
            "Declare or update the VENUE'S spatial frame and programming "
            "contexts in the loaded area map, and PERSIST it — how "
            "onboarding answers become durable venue data (the owner never "
            "edits a file). Set any subset: venue form (proscenium/thrust/"
            "round), orientation (plain-language plan anchor), plan_edges "
            "(top/bottom/left/right -> what physically lies that way), "
            "vantages (named viewpoints, e.g. booth), and CONTEXTS — "
            "venue-named programming scopes (show/preshow/intermission/...) "
            "with tag rules: {\"show\": {\"exclude_tags\": [\"house\"]}, "
            "\"intermission\": {\"include_all\": true}} plus a "
            "default_context. Contexts scope BROAD selections only; "
            "explicitly named areas always work. Merges with what's "
            "declared (only given fields change); readback in the result."
        ),
    )
    async def update_venue_config(
        form: str | None = None,
        orientation: str | None = None,
        plan_edges: dict[str, str] | None = None,
        vantages: list[dict[str, str]] | None = None,
        contexts: dict[str, dict[str, Any]] | None = None,
        default_context: str | None = None,
    ) -> dict[str, Any]:
        from .eos_spatial import ContextRule, Vantage, VenueConfig

        if state.area_map is None:
            raise RuntimeError("no area map loaded — call load_area_map first")
        if state.area_map_path is None:
            raise RuntimeError(
                "the loaded area map has no file path to persist to — load "
                "it with load_area_map(path) first"
            )
        vc = state.area_map.venue_config or VenueConfig()
        data = vc.model_dump()
        if form is not None:
            data["form"] = form
        if orientation is not None:
            data["orientation"] = orientation
        if plan_edges is not None:
            data["plan_edges"] = {**data["plan_edges"], **plan_edges}
        if vantages is not None:
            data["vantages"] = [Vantage.model_validate(v).model_dump() for v in vantages]
        if contexts is not None:
            merged = dict(data["contexts"])
            for name, rule in contexts.items():
                merged[name] = ContextRule.model_validate(rule).model_dump()
            data["contexts"] = merged
        if default_context is not None:
            data["default_context"] = default_context
        state.area_map.venue_config = VenueConfig.model_validate(data)

        path, warnings = _persist_area_map()
        vc2 = state.area_map.venue_config
        # a freshly declared default takes effect NOW when nothing is
        # active — onboarding answers shouldn't wait for a map reload
        if (
            vc2 is not None
            and vc2.default_context
            and state.active_context is None
        ):
            state.active_context = vc2.default_context
            warnings.append(
                f"programming context '{vc2.default_context}' is now active "
                f"(the declared default; set_programming_context to switch)"
            )
        return {
            "venue_config": vc2.model_dump() if vc2 else None,
            "summary": vc2.summary() if vc2 else "",
            "active_context": state.active_context,
            "path": str(path),
            "warnings": warnings,
        }

    @app.tool(
        description=(
            "Add or remove this THEATER's house rules — venue guidance the "
            "skills PRIORITIZE over their built-in generalities whenever "
            "the two conflict. Use when the theater owner states a standing "
            "operational fact or constraint ('subs 1-3 are our house-light "
            "presets, never overwrite them', 'the rack needs 30s after "
            "power-on before readbacks are trustworthy') — offer to save "
            "it so EVERY future session honors it. `add` appends one rule; "
            "`remove_containing` deletes rules matching the text ('forget "
            "the rule about the subs'). OPERATIONAL facts only — never "
            "standing creative selections (what participates in a look is "
            "a per-look design decision; refuse politely and explain). "
            "The file lives outside the repo next to the other venue files "
            "and survives updates. Pure file operation — works offline."
        ),
    )
    async def update_venue_guidance(
        add: str | None = None,
        remove_containing: str | None = None,
    ) -> dict[str, Any]:
        from .eos_guidance import add_rule, remove_rules, rules

        if not add and not remove_containing:
            raise ValueError("pass add and/or remove_containing")
        path = state.settings.resolve_guidance_path()
        removed = 0
        if remove_containing:
            _, removed = remove_rules(path, remove_containing)
        if add:
            add_rule(path, add)
        return {
            "path": str(path),
            **({"removed": removed} if remove_containing else {}),
            "rules": rules(path),
            "note": (
                "saved — every future session sees these at connect and "
                "prioritizes them over the skills' general guidance"
            ),
        }

    @app.tool(
        description=(
            "Set (or clear) the ACTIVE programming context — the venue-"
            "named scope (show / preshow / intermission / ...) that broad "
            "spatial selections respect. Announce the switch to the user "
            "('including house + perimeter since this is an intermission "
            "look'). Explicitly named areas always work regardless of "
            "context. Pass context=null/'' to clear (no scoping). The "
            "context must be declared in the map's venue_config.contexts."
        ),
    )
    async def set_programming_context(context: str | None = None) -> dict[str, Any]:
        if not context:
            state.active_context = None
            return {"active_context": None, "note": "context cleared — no scoping"}
        if state.area_map is None:
            raise RuntimeError("call load_area_map first")
        vc = state.area_map.venue_config
        declared = sorted(vc.contexts) if vc else []
        if not vc or context not in vc.contexts:
            raise RuntimeError(
                f"context {context!r} is not declared in this venue's map "
                f"(declared: {declared or 'none'}) — declare it with "
                f"update_venue_config first"
            )
        state.active_context = context
        excluded = [
            a.name for a in state.area_map.areas
            if not state.area_map.area_in_context(a, context)[0]
        ]
        return {
            "active_context": context,
            "excluded_from_broad_selections": excluded,
            "note": (
                "explicitly named areas still work; exclusions apply to "
                "broad/spatial selections only"
            ),
        }

    @app.tool(
        description=(
            "Import stage GEOMETRY from a magic sheet XML export into the "
            "loaded area map and PERSIST it — the 'use my magic sheet to "
            "learn my stage layout' step of venue setup. The console can't "
            "serve sheet contents over OSC (only count/uid/label), so the "
            "user exports the sheet as XML from the console (Browser > "
            "Export) and gives you the file path. Items are matched to "
            "areas through the map's OWN group references (an item "
            "targeting group 6 lands on whichever area lists group 6 — "
            "nothing venue-specific here); decimal sub-groups attach to "
            "their parent area as sub-segments; tiny legend-chip shapes "
            "are skipped. Writes polygon/bbox per area (the frame "
            "venue_config.plan_edges describes), preserves venue_config, "
            "and reports per-area results + warnings — RELAY the warnings "
            "(an area with no shape stays geometry-less; a drawn group no "
            "area references is being ignored)."
        ),
    )
    async def import_magic_sheet(xml_path: str) -> dict[str, Any]:
        from pathlib import Path as _Path

        from .eos_magic_sheet import (
            apply_geometry,
            build_geometry,
            group_to_area_from_map,
            parse_magic_sheet_xml,
        )

        if state.area_map is None:
            raise RuntimeError("no area map loaded — call load_area_map first")
        if state.area_map_path is None:
            raise RuntimeError(
                "the loaded area map has no file path to persist to — load "
                "it with load_area_map(path) first"
            )
        xml = _Path(xml_path).expanduser()
        if not xml.is_file():
            raise FileNotFoundError(f"magic sheet export not found: {xml}")

        mapping = group_to_area_from_map(state.area_map)
        if not mapping:
            raise RuntimeError(
                "the loaded area map references no groups — magic-sheet "
                "items are matched by group number, so add group "
                "references to the areas first (update_area_map / the map "
                "file)"
            )
        shapes, target_types = parse_magic_sheet_xml(xml)
        geo = build_geometry(shapes, mapping)
        applied = apply_geometry(state.area_map, geo)
        path, persist_warnings = _persist_area_map()

        no_shape = [
            a.name for a in state.area_map.areas
            if a.name not in geo.areas and a.groups
        ]
        warnings = list(geo.warnings) + persist_warnings
        if no_shape:
            warnings.append(
                f"no shape found on the sheet for: {', '.join(no_shape)} — "
                f"those areas keep no geometry"
            )
        return {
            "areas_with_geometry": applied,
            "subsegments": geo.subsegments,
            "sheet_target_types": target_types,
            "path": str(path),
            "warnings": warnings,
        }

    @app.tool(
        description=(
            "List the areas in the loaded area map with their descriptions "
            "and membership counts. Also reports the venue's declared "
            "spatial frame (venue_config: form round/thrust/proscenium, "
            "plan orientation, edges, vantages) when the map declares one — "
            "read it BEFORE interpreting directional language: 'left to "
            "right' or 'downstage' only mean something relative to this "
            "frame, and in the round they mean nothing without it."
        ),
    )
    async def list_areas() -> dict[str, Any]:
        if state.area_map is None:
            raise RuntimeError("call load_area_map first")
        ctx = state.active_context
        out = []
        for area in state.area_map.areas:
            entry: dict[str, Any] = {
                "name": area.name,
                "description": area.description,
                "aliases": area.aliases,
                "channels": area.channels,
                "groups": area.groups,
                "tags": area.tags,
                "geometry_source": area.geometry_source,
            }
            if ctx is not None:
                included, reason = state.area_map.area_in_context(area, ctx)
                entry["in_context"] = included
                if not included:
                    entry["context_note"] = reason
            out.append(entry)
        result: dict[str, Any] = {
            "count": len(out),
            "areas": out,
            "active_context": ctx,
        }
        if ctx is not None:
            result["context_note"] = (
                "broad/spatial requests should include only in_context "
                "areas; explicitly named areas always work (mention the "
                "context when acting on an excluded one)"
            )
        vc = state.area_map.venue_config
        if vc is not None:
            result["venue_config"] = vc.model_dump()
            result["venue_summary"] = vc.summary()
        else:
            result["venue_config"] = None
            result["warnings"] = [
                "the map declares no venue_config (venue form / plan "
                "orientation) — directional requests ('left to right', "
                "'toward the back') can't be anchored; ask the user or "
                "have the theater owner add venue_config to the map"
            ]
        return result

    @app.tool(
        description=(
            "Resolve an area name to its channel list using the resolution "
            "priority: the YAML area map first, then focus/intensity/color/"
            "beam palette-name inference (a palette whose label matches the "
            "query contributes its channels). Reports which source matched."
        ),
    )
    async def resolve_area(area: str) -> dict[str, Any]:
        from .eos_spatial import resolve_area as _resolve

        result = _resolve(area, area_map=state.area_map, show=state.show)
        if not result.found:
            known = state.area_map.area_names() if state.area_map else []
            raise RuntimeError(
                f"could not resolve area {area!r}. Known YAML areas: {known}. "
                f"No matching palette label found either."
            )
        out = {
            "area": result.matched or area,
            "channels": result.channels,
            "count": len(result.channels),
            "source": result.source,
            "palette_kind": result.palette_kind or None,
        }
        ctx_notes = _context_warnings(area)
        if ctx_notes:
            out["warnings"] = ctx_notes
        return out

    @app.tool(
        description=(
            "List palettes from the cached show. `kind` is one of ip "
            "(intensity), fp (focus), cp (color), bp (beam); omit for all. "
            "Each palette includes its label and the channels it stores."
        ),
    )
    async def list_palettes(kind: str | None = None) -> dict[str, Any]:
        if state.show is None:
            raise RuntimeError("call load_show first")
        pals = state.show.palettes
        if kind is not None:
            pals = [p for p in pals if p.kind == kind]
        return {
            "count": len(pals),
            "palettes": [
                {
                    "kind": p.kind,
                    "num": p.num,
                    "label": p.label,
                    "absolute": p.absolute,
                    "channels": p.channels,
                }
                for p in pals
            ],
        }


def _register_capability_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_show() -> Show:
        if state.show is None:
            raise RuntimeError("call load_show first")
        return state.show

    @app.tool(
        description=(
            "List each channel's derived capabilities (color model, focus, "
            "intensity, zoom/gobo/etc.) from the loaded show. Capabilities "
            "come from the fixture's parameters (best from an ASCII export) "
            "or a model-name heuristic on a live load."
        ),
    )
    async def list_capabilities(area: str | None = None) -> dict[str, Any]:
        from .eos_caps import channel_capabilities

        show = _require_show()
        channels = show.channels
        if area is not None:
            chans = set(_area_channels(area))
            channels = [c for c in channels if c.num in chans]
        out = []
        for c in channels:
            caps = channel_capabilities(c)
            out.append(
                {
                    "num": c.num,
                    "label": c.label,
                    "type": _chan_type(c),
                    "color_model": caps.color_model,
                    "has_color": caps.has_color,
                    "has_focus": caps.has_focus,
                    "has_intensity": caps.has_intensity,
                    "summary": caps.summary(),
                }
            )
        return {"count": len(out), "capabilities": out}

    @app.tool(
        description=(
            "Find channels that have a capability, optionally within a named "
            "area. `capability` is one of: color, focus, intensity, zoom, "
            "gobo, iris, frost, or a specific color model (rgb, rgbw, cmy, "
            "hsi, wheel). This is how to answer 'which LED/color fixtures are "
            "in E3?' before building a look."
        ),
    )
    async def fixtures_with(
        capability: str, area: str | None = None
    ) -> dict[str, Any]:
        from .eos_caps import channel_capabilities

        show = _require_show()
        cap = capability.strip().lower()
        channels = show.channels
        if area is not None:
            chans = set(_area_channels(area))
            channels = [c for c in channels if c.num in chans]

        matched = []
        for c in channels:
            caps = channel_capabilities(c)
            if _cap_matches(cap, caps):
                matched.append({"num": c.num, "label": c.label, "summary": caps.summary()})
        return {
            "capability": cap,
            "area": area,
            "count": len(matched),
            "channels": [m["num"] for m in matched],
            "fixtures": matched,
        }

    def _area_channels(area: str) -> list[int]:
        from .eos_spatial import resolve_area as _resolve

        result = _resolve(area, area_map=state.area_map, show=state.show)
        if not result.found:
            raise RuntimeError(f"could not resolve area {area!r}")
        return result.channels


def _capability_warnings(
    channels: list[int], wants_color: bool, wants_focus: bool
) -> list[str]:
    """Flag channels that lack a requested capability, using the cached
    show's per-fixture capabilities. Empty if the show isn't loaded or all
    channels can do what's asked."""
    state = get_state()
    if state.show is None or not (wants_color or wants_focus):
        return []
    from .eos_caps import channel_capabilities

    warnings: list[str] = []
    for num in channels:
        ch = state.show.channel(num)
        if ch is None:
            continue
        caps = channel_capabilities(ch)
        if wants_color and not caps.has_color:
            warnings.append(f"chan {num} ({ch.label or _chan_type(ch)}) has no color")
        if wants_focus and not caps.has_focus:
            warnings.append(f"chan {num} ({ch.label or _chan_type(ch)}) has no pan/tilt")
    return warnings


def _chan_type(channel: object) -> str:
    from .eos_show import Channel

    assert isinstance(channel, Channel)
    p = channel.primary
    return f"{p.manufacturer} {p.model}".strip() if p else ""


def _cap_matches(cap: str, caps: object) -> bool:
    from .eos_caps import FixtureCapabilities

    assert isinstance(caps, FixtureCapabilities)
    if cap in ("color", "colour"):
        return caps.has_color
    if cap in ("focus", "movement", "moving"):
        return caps.has_focus
    if cap in ("intensity", "intens", "dimmer"):
        return caps.has_intensity
    if cap == "zoom":
        return caps.has_zoom
    if cap == "gobo":
        return caps.has_gobo
    if cap == "iris":
        return caps.has_iris
    if cap == "frost":
        return caps.has_frost
    if cap in ("rgb", "rgbw", "cmy", "hsi", "wheel"):
        return caps.color_model == cap
    return False


def _register_command_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    def _resolve_channels(
        channels: list[int] | None, area: str | None
    ) -> list[int]:
        """Resolve the target channels from an explicit list and/or an area
        name (via the YAML map / palette inference)."""
        out: list[int] = list(channels or [])
        if area is not None:
            from .eos_spatial import resolve_area as _resolve

            result = _resolve(area, area_map=state.area_map, show=state.show)
            if not result.found:
                raise RuntimeError(
                    f"could not resolve area {area!r} via YAML or palettes"
                )
            out.extend(result.channels)
        if not out:
            raise ValueError("specify channels and/or a resolvable area")
        return sorted(set(out))

    @app.tool(
        description=(
            "Set live parameters on channels. Target by explicit `channels` "
            "and/or a named `area` (resolved via the area map / palettes). "
            "Color accepts hex (#ff8800), names (warm, cool, amber, ...), "
            "rgb(...), or a color temp (3200k); it's applied as hue/sat so it "
            "works across RGB/CMY/HSI fixtures. `time` is a fade in seconds. "
            "`cells` targets specific CELLS of multicell fixtures (LED "
            "bars/strips): cells=[1,2,3] drives cells 1-3 of every targeted "
            "channel (verified across multi-channel selections). Cell values "
            "LATCH across cue playback — when building a cue sequence that "
            "moves a look between cells, explicitly set the previous cells "
            "to 0 in the next cue or they stay lit. "
            "This is a live write to the console."
        ),
    )
    async def set_channels(
        channels: list[int] | None = None,
        area: str | None = None,
        cells: list[int] | None = None,
        intensity: float | None = None,
        color: str | None = None,
        color_space: str = "hs",
        pan: float | None = None,
        tilt: float | None = None,
        zoom: float | None = None,
        iris: float | None = None,
        time: float | None = None,
        params: dict[str, float] | None = None,
        category_times: dict[str, float] | None = None,
        category_delays: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """`color_space`: "hs" (default) drives color via Eos's hue/sat
        engine, which works across RGB/CMY/HSI fixtures. Use "rgb" for
        fixtures that only expose raw Red/Green/Blue parameters.

        `params` sets any OTHER parameter by name (the fixture must have it):
        e.g. {"Gobo Select": 2, "Frost": 50, "Shutter Strobe": 5, "Edge":
        70, "Prism": 1}. Names are sent with underscores; a fixture that
        lacks the parameter simply ignores it.

        `category_times` / `category_delays` attach DISCRETE per-channel
        timing (category -> seconds; categories intensity/focus/color/beam)
        to the values being set — e.g. {"color": 4} + {"color": 2} means
        "when this look is stored into a cue and played back, these
        channels' color takes 4s and starts 2s late". Discrete timing rides
        the manual values into the next record/update; it does NOT affect
        the live change you see now, and it can't be read back over OSC —
        verify by firing the stored cue and watching the delayed movement."""
        from .eos_color import ColorParseError
        from .eos_fixture import apply_channel_set, channel_set_from_spec

        client = _require_client()
        # Offline rig-evolution check: the patch may have changed at the desk
        # since the show was loaded — probe before acting on cached data.
        stale_warnings = await _rig_staleness_warnings(spot_check=channels)
        chans = _resolve_channels(channels, area)
        try:
            cs = channel_set_from_spec(
                chans,
                cells=cells,
                intensity=intensity,
                color=color,
                color_space=color_space,
                pan=pan,
                tilt=tilt,
                zoom=zoom,
                iris=iris,
                time=time,
                extra=params,
            )
        except ColorParseError as exc:
            from .eos_color import known_color_names

            raise RuntimeError(
                f"{exc}. Known color names: {known_color_names()}"
            ) from exc

        # Capability check: warn about channels that can't do a requested
        # parameter (e.g. asking a dimmer for color). We still send — Eos
        # ignores params a fixture lacks — but surface it to the caller.
        warnings = (
            stale_warnings
            + _context_warnings(area)
            + _capability_warnings(
                chans, color is not None, pan is not None or tilt is not None
            )
        )

        # apply_channel_set switches to Live (channel sets only affect the
        # live rig from Live) then sends the commands.
        cmds = await apply_channel_set(client, cs)

        # Discrete per-channel timing (Phase 18): one command per category,
        # echo-verified. Sent AFTER the value sets so the timing attaches to
        # the manual values just created.
        notes: list[str] = []
        if category_times or category_delays:
            from .eos_cmd import chan_category_time
            from .eos_fixture import format_channel_selection

            sel = format_channel_selection(chans)
            cats = dict.fromkeys(
                list(category_times or {}) + list(category_delays or {})
            )
            for cat in cats:
                dcmd = chan_category_time(
                    sel,
                    cat,
                    (category_times or {}).get(cat),
                    (category_delays or {}).get(cat),
                )
                await client.newcmd(dcmd, verify=True)
                cmds.append(dcmd)
            notes.append(
                "discrete timing set on the manual values — it plays back "
                "only from a cue (record/update this look to keep it) and "
                "is not readable over OSC; verify by firing the stored cue"
            )
        if cells:
            notes.append(
                "cell values LATCH across cue playback (verified live): if "
                "this look becomes part of a cue sequence that moves between "
                "cells, the NEXT cue must explicitly set these cells to 0 or "
                "they stay lit. A non-multicell channel rejects the Cell "
                "clause ('Channel List is Empty') — verify with "
                "inspect_channels, which samples cells."
            )
        return {
            "channels": chans,
            **({"cells": cells} if cells else {}),
            "commands": cmds,
            "color_huesat": cs.color.rounded() if cs.color else None,
            "color_rgb": cs.color_rgb,
            "warnings": warnings,
            **({"notes": notes} if notes else {}),
        }

    @app.tool(
        description=(
            "Recall a palette onto channels and/or a named area. `kind` is "
            "ip/fp/cp/bp. Live write."
        ),
    )
    async def apply_palette(
        kind: str,
        num: float,
        channels: list[int] | None = None,
        area: str | None = None,
    ) -> dict[str, Any]:
        from .eos_fixture import format_channel_selection

        client = _require_client()
        kind_l = kind.lower()
        keyword = {
            "ip": "Intensity_Palette",
            "fp": "Focus_Palette",
            "cp": "Color_Palette",
            "bp": "Beam_Palette",
        }.get(kind_l)
        if keyword is None:
            raise ValueError(f"unknown palette kind {kind!r}; use ip/fp/cp/bp")
        chans = _resolve_channels(channels, area)
        num_s = f"{num:g}"
        cmd = f"{format_channel_selection(chans)} {keyword} {num_s} #"
        await client.newcmd(cmd, verify=True)  # rejects a bad palette number loudly
        return {"channels": chans, "command": cmd}

    @app.tool(
        description=(
            "Escape hatch: send a raw Eos command-line string via "
            "/eos/newcmd. The trailing Enter (#) is added automatically if "
            "missing. Live write — use deliberately."
        ),
    )
    async def raw_command(text: str) -> dict[str, Any]:
        client = _require_client()
        cmd = text.strip()
        if not cmd.endswith("#"):
            cmd = cmd + " #"
        # verify so a typo'd / rejected raw command surfaces the console error
        # instead of silently doing nothing.
        await client.newcmd(cmd, verify=True)
        return {"command": cmd}

    @app.tool(
        description=(
            "Release MANUAL control and let channels fade back to their "
            "background — the active cue's value if one is up, otherwise "
            "out. THE polite way to end a preview or undo live tweaks: it "
            "touches only what was set by hand, unlike a blackout "
            "(Go_To_Cue Out) which takes the WHOLE stage to black including "
            "the look a designer has up. Prefer this after set_channels "
            "experiments the user doesn't want to keep. Target specific "
            "`channels` and/or an `area`, or pass neither to sneak ALL "
            "manual data. `time` is the restore fade in seconds (console "
            "default when omitted). Verified live in every form. Verify the "
            "result with inspect_channels — sneak restores state, it does "
            "not report it."
        ),
    )
    async def sneak(
        channels: list[int] | None = None,
        area: str | None = None,
        time: float | None = None,
    ) -> dict[str, Any]:
        from .eos_cmd import sneak_command
        from .eos_fixture import format_channel_selection

        client = _require_client()
        selection = None
        chans: list[int] = []
        if channels or area:
            chans = _resolve_channels(channels, area)
            selection = format_channel_selection(chans)
        # Sneak releases manual data — needs the Live display like every
        # other channel-level op.
        await client.go_live()
        cmd = sneak_command(selection, time)
        await client.newcmd(cmd, verify=True)
        return {
            "command": cmd,
            "channels": chans or "all manual",
            "note": (
                "manual levels are fading to their background (active cue "
                "value if a cue is up, else out)"
                + (f" over {time:g}s" if time is not None else
                   " over the console's default sneak time")
            ),
        }


def _register_sandbox_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    def _sandbox(client: EosClient):
        from .eos_sandbox import Sandbox

        return Sandbox(client, list_num=state.settings.sandbox_list)

    @app.tool(
        description=(
            "Record the CURRENT live state into the sandbox cue list (never "
            "the main show). Captures the stage EXACTLY AS IT IS — including "
            "levels the designer set directly at the console. Those manual "
            "changes are deliberate: when asked to 'record this scene', do "
            "NOT re-set channels or 'correct' levels back to earlier values "
            "first — record as-is. `num` defaults to the next free cue. "
            "Optional label, up/down fade times (sec), and follow time. "
            "`record_only=true` captures MANUAL data only (Record_Only, "
            "verified live): levels coming from cue playback or submasters "
            "are EXCLUDED, while hand-set levels from every user (including "
            "the desk) are kept — use it when the look was built entirely "
            "with set_channels from a clean stage and stray sub/playback "
            "bleed must stay out of the cue. Leave it false (the default) "
            "when a fired cue's background is part of the look being "
            "recorded (the fire-then-tweak loop). Returns the cue number "
            "used. Safe: only the sandbox list is touched."
        ),
    )
    async def record_sandbox_cue(
        num: float | None = None,
        label: str | None = None,
        up: float | None = None,
        down: float | None = None,
        follow: float | None = None,
        record_only: bool = False,
    ) -> dict[str, Any]:
        client = _require_client()
        sb = _sandbox(client)
        used = await sb.record_current(
            num, label=label, up=up, down=down, follow=follow,
            record_only=record_only,
        )
        return {
            "sandbox_list": sb.list_num,
            "cue": used,
            "label": label,
            "record_only": record_only,
        }

    @app.tool(
        description=(
            "Change an EXISTING sandbox cue's timing/attributes WITHOUT "
            "re-recording it — THE tool for 'make that fade 1 second', "
            "'rename cue 22', 'auto-follow after 3s', and DESIGNED timing "
            "like 'the color should take 8s but the lights come up in 2' "
            "(category_times={'color': 8}, up=2) or 'the color change lags "
            "2s behind' (category_delays={'color': 2}). Categories: "
            "intensity / focus / color / beam; seconds, or null to RESET "
            "that category to the cue default. Also: hang (follow counted "
            "from cue COMPLETION), up_delay, link (next-cue jump) + loop, "
            "allfade (target state, handled as the console's toggle safely), "
            "mark (target state, same safe toggle handling — the cue-list "
            "flag asking the console to pre-position moving lights while "
            "dark instead of visibly crawling; the FLAG verifiably lands "
            "and reads back, but whether the console executes the early "
            "move depends on its AutoMark setup and desk-side playback, "
            "neither readable over OSC — tell the user to confirm by "
            "running the sequence at the desk), "
            "scene (a section title shown in the cue list) and notes — use "
            "scene/notes to make AI-built lists self-documenting. `up`/`down` "
            "are the cue's fade times in seconds (a `time` on set_channels "
            "is a LIVE fade and never changes a cue's timing; firing the cue "
            "always plays back at the CUE's stored time). The cue's stored "
            "look is untouched; to change LEVELS, re-record or update_cue "
            "instead. This edits STORED data — the live stage is irrelevant "
            "and a DARK stage does not mean the cue list is empty: resolve "
            "'the first cue' etc. with list_sandbox_cues, never by "
            "inspecting the stage. Returns the cue read back from the "
            "console so you can confirm every value took."
        ),
    )
    async def update_sandbox_cue(
        num: float,
        label: str | None = None,
        up: float | None = None,
        down: float | None = None,
        follow: float | None = None,
        hang: float | None = None,
        up_delay: float | None = None,
        category_times: dict[str, float | None] | None = None,
        category_delays: dict[str, float | None] | None = None,
        link: float | None = None,
        loop: int | None = None,
        allfade: bool | None = None,
        mark: bool | None = None,
        scene: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        client = _require_client()
        sb = _sandbox(client)
        cue = await sb.update_attributes(
            num,
            label=label,
            up=up,
            down=down,
            follow=follow,
            hang=hang,
            up_delay=up_delay,
            category_times=category_times,
            category_delays=category_delays,
            link=link,
            loop=loop,
            allfade=allfade,
            mark=mark,
            scene=scene,
            notes=notes,
        )
        return {
            "sandbox_list": sb.list_num,
            "cue": {
                "num": cue.num,
                "label": cue.label,
                "up": cue.up_time,
                "up_delay": cue.up_delay,
                "down": cue.down_time,
                "down_delay": cue.down_delay,
                "focus_time": cue.focus_time,
                "focus_delay": cue.focus_delay,
                "color_time": cue.color_time,
                "color_delay": cue.color_delay,
                "beam_time": cue.beam_time,
                "beam_delay": cue.beam_delay,
                "follow": cue.follow,
                "hang": cue.hang,
                "link": cue.link,
                "loop": cue.loop,
                "allfade": cue.allfade,
                "mark": cue.mark,
                "scene": cue.scene,
                "notes": cue.notes,
            },
        }

    @app.tool(
        description=(
            "Update an EXISTING cue IN PLACE from the current live look, with an "
            "explicit tracking SCOPE — the fire → tweak → update polish loop that "
            "preserves tracking (re-recording a cue destroys its tracking "
            "relationships). First set the look live (e.g. set_channels / a "
            "palette), then call this. `scope` is REQUIRED, no default, because "
            "the console's Track/Cue-Only setup setting flips what a bare Update "
            "means — we always say it explicitly:\n"
            "  - 'track'    — the change flows FORWARD into cues that track this "
            "value (Track keyword).\n"
            "  - 'cue_only' — the change stays in THIS cue only; downstream cues "
            "keep their tracked value (the `cueonly` KEY — not a typed keyword).\n"
            "  - 'trace'    — the change flows BACKWARD to where the value last "
            "moved (Trace keyword).\n"
            "Defaults to the sandbox list; pass list_num to update a promoted / "
            "main-show cue (a deliberate show mutation). Verifies the command "
            "landed; for cue_only it confirms the key actually registered (the "
            "wrong key silently TRACKS), aborting before Enter if it didn't."
        ),
    )
    async def update_cue(
        num: float, scope: str, list_num: int | None = None
    ) -> dict[str, Any]:
        import asyncio

        from .eos_cmd import UPDATE_SCOPES, update_cue_base, update_cue_command
        from .eos_osc import EosCommandError

        if scope not in UPDATE_SCOPES:
            raise ValueError(f"scope must be one of {UPDATE_SCOPES}, got {scope!r}")
        client = _require_client()
        sb = _sandbox(client)
        target = sb.list_num if list_num is None else int(list_num)

        # Update pushes the current LIVE manual state into the cue → needs Live.
        await client.go_live()
        sent: list[str] = []
        if scope in ("track", "trace"):
            cmd = update_cue_command(target, num, scope)
            await client.newcmd(cmd, verify=True)  # raises on reject/reinterpret
            sent.append(cmd)
        else:  # cue_only — the `cueonly` KEY mid-command; no typed-keyword form.
            # The cueonly key is bound to the CONSOLE user (Phase 14 finding:
            # softkeys/keys bind to the console user), so it modifies the CONSOLE
            # command line — build the partial there (/eos/newcmd) and read the
            # console echo (/eos/out/cmd), NOT the per-user line (where the key
            # has nothing to append to, leaving the update to silently TRACK).
            # This briefly touches the operator's command line; there is no
            # per-user path for this key. track/trace above stay user-isolated.
            base = update_cue_base(target, num)
            seen = {"line": ""}

            def _on_cmd(m: Any) -> None:
                p = list(m.params)
                if p:
                    seen["line"] = str(p[0])

            def _norm(s: str) -> str:
                return s.lower().replace(" ", "")

            client.on("/eos/out/cmd", _on_cmd)
            try:
                await client.send("/eos/newcmd", base)  # console partial, no Enter
                for _ in range(12):  # wait for the partial to land
                    await asyncio.sleep(0.1)
                    if "updatecue" in _norm(seen["line"]):
                        break
                # Press ONCE — Cue Only is a TOGGLE, so re-pressing would undo it.
                await client.press_key("cueonly")
                appended = False
                for _ in range(12):  # echo can lag — poll, don't re-press
                    await asyncio.sleep(0.1)
                    if "cueonly" in _norm(seen["line"]):
                        appended = True
                        break
                if not appended:
                    # Pressing Enter now would do a plain TRACK update — abort,
                    # clearing the pending console line so nothing is left over.
                    await client.send("/eos/newcmd", "")
                    raise EosCommandError(
                        f"the `cueonly` key did not append to the command line "
                        f"(last echo: {seen['line'].strip()!r}); aborted before "
                        f"Enter so the update did NOT silently track"
                    )
                await client.press_key("enter")
                await asyncio.sleep(0.3)
            finally:
                client.off("/eos/out/cmd", _on_cmd)
            sent.append(f"{base}<cueonly key> #")

        return {
            "cue_list": target,
            "cue": num,
            "scope": scope,
            "sandbox": list_num is None,
            "commands": sent,
        }

    @app.tool(description="List the cues currently in the sandbox cue list.")
    async def list_sandbox_cues() -> dict[str, Any]:
        client = _require_client()
        sb = _sandbox(client)
        cues = await sb.list_cues()
        return {
            "sandbox_list": sb.list_num,
            "count": len(cues),
            "cues": [
                {
                    "num": c.num,
                    "label": c.label,
                    "up": c.up_time,
                    "down": c.down_time,
                    "follow": c.follow,
                    "mark": c.mark,
                }
                for c in cues
            ],
        }

    @app.tool(
        description=(
            "Fire a sandbox cue so you can preview it live on the rig — it "
            "plays back at the CUE's recorded fade times (verified by "
            "measurement; the old Go_To_Cue path used the console's 5s "
            "Go-To-Cue default instead). Plays from the sandbox list only. "
            "Raises if the cue doesn't exist."
        ),
    )
    async def fire_sandbox_cue(num: float) -> dict[str, Any]:
        client = _require_client()
        sb = _sandbox(client)
        # sb.fire checks the cue exists first (the fire address is a silent
        # no-op on a missing cue), fires at the cue's recorded timing, and
        # pings after — a phantom fire can't be reported as success.
        cmd = await sb.fire(num)
        return {"command": cmd, "fired": True, "sandbox_list": sb.list_num}

    @app.tool(
        description=(
            "Delete ALL cues in the sandbox cue list. Requires confirm=true. "
            "Does not touch the main show."
        ),
    )
    async def clear_sandbox(confirm: bool = False) -> dict[str, Any]:
        if not confirm:
            raise RuntimeError("pass confirm=true to clear the sandbox list")
        client = _require_client()
        sb = _sandbox(client)
        await sb.clear()
        return {"sandbox_list": sb.list_num, "status": "cleared"}

    @app.tool(
        description=(
            "Promote sandbox cues into a target cue list (e.g. the main show "
            "list 1). `mapping` maps sandbox cue number -> [dest_list, "
            "dest_num], e.g. {\"1\": [1, 80], \"2\": [1, 81]}. This is the "
            "ONLY way AI-built cues reach the main show, and it requires you "
            "to say exactly where each goes. Uses Copy_To."
        ),
    )
    async def promote_sandbox_cues(
        mapping: dict[str, list[float]],
    ) -> dict[str, Any]:
        client = _require_client()
        sb = _sandbox(client)
        # normalize {"1": [1, 80]} -> {1.0: (1, 80.0)}
        norm: dict[float, tuple[int, float]] = {}
        for src, dest in mapping.items():
            if len(dest) != 2:
                raise ValueError(f"mapping for {src} must be [dest_list, dest_num]")
            norm[float(src)] = (int(dest[0]), float(dest[1]))
        cmds = await sb.promote(norm)
        return {"promoted": len(cmds), "commands": cmds}


def _context_warnings(*area_queries: str | None) -> list[str]:
    """Annotation (never a refusal) when an EXPLICITLY named area is
    excluded from broad selections under the active context. Explicit
    naming always wins — the caller proceeds; the assistant should mention
    the context ('touching the house lights even though we're in the show
    context, since you asked for them')."""
    state = get_state()
    ctx = state.active_context
    if ctx is None or state.area_map is None:
        return []
    out: list[str] = []
    for q in area_queries:
        if not q:
            continue
        a = state.area_map.find(q)
        if a is None:
            continue
        included, reason = state.area_map.area_in_context(a, ctx)
        if not included:
            out.append(
                f"area '{a.name}' is outside the active '{ctx}' context "
                f"({reason}) — proceeding because it was named explicitly; "
                f"mention this to the user"
            )
    return out


def _resolve_layer_channels(channels: list[int] | None, area: str | None) -> list[int]:
    """Module-level area+channel resolver (mirrors the command-tool closure)
    for use by the scene tool. Expands a named area via the YAML map /
    palette inference and unions explicit channels."""
    state = get_state()
    out: list[int] = list(channels or [])
    if area is not None:
        from .eos_spatial import resolve_area as _resolve

        result = _resolve(area, area_map=state.area_map, show=state.show)
        if not result.found:
            raise RuntimeError(
                f"could not resolve area {area!r} via YAML or palettes"
            )
        out.extend(result.channels)
    if not out:
        raise ValueError("each scene layer needs channels and/or a resolvable area")
    return sorted(set(out))


def _color_capable_map(channels: list[int]) -> dict[int, bool]:
    """Map each channel to whether it can render color, from the cached show's
    derived capabilities. Channels not in the show (or with no show loaded)
    are assumed color-capable so we don't silently drop color."""
    state = get_state()
    if state.show is None:
        return {c: True for c in channels}
    from .eos_caps import channel_capabilities

    out: dict[int, bool] = {}
    for num in channels:
        ch = state.show.channel(num)
        out[num] = channel_capabilities(ch).has_color if ch is not None else True
    return out


def _register_scene_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    @app.tool(
        description=(
            "Build a multi-layer lighting look and record it as ONE sandbox "
            "cue (never the main show). This is the natural-language scene "
            "endpoint: the caller decides the creative intent (e.g. for a "
            "'sunset in E3', pick warm amber/orange for the color fixtures and "
            "levels), and passes it as concrete `layers`. Each layer targets "
            "`channels` and/or a named `area` (resolved via the area map / "
            "palettes) and sets intensity / color / pan / tilt / zoom / iris. "
            "Color is applied ONLY to color-capable fixtures in the layer "
            "(dimmers still get intensity); color accepts hex (#ff8800), "
            "names (warm, amber, ...), rgb(...), or a color temp (3200k) and "
            "is driven through Eos's cross-fixture hue/sat engine. By default "
            "the rig is blacked out first (clear_first) so the cue captures "
            "only this scene. Set up/down fade times (sec) on the cue. "
            "Returns the sandbox cue number and per-layer detail. Preview it "
            "with fire_sandbox_cue; it reaches the show only via "
            "promote_sandbox_cues."
        ),
    )
    async def create_scene_in_sandbox(
        layers: list[dict[str, Any]],
        label: str,
        up: float | None = None,
        down: float | None = None,
        cue_num: float | None = None,
        clear_first: bool = True,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_color import ColorParseError, known_color_names
        from .eos_fixture import build_set_commands
        from .eos_sandbox import Sandbox
        from .eos_scene import SceneLayer, layer_channel_sets

        if not layers:
            raise ValueError("provide at least one scene layer")

        client = _require_client()

        # Offline rig-evolution check BEFORE resolving layers: a reload here
        # means areas/capabilities resolve against the console's current rig.
        explicit = [c for spec in layers for c in (spec.get("channels") or [])]
        warnings: list[str] = list(
            await _rig_staleness_warnings(spot_check=explicit or None)
        )

        # Resolve every layer up front so a bad area/color fails before we
        # touch the console.
        resolved: list[dict[str, Any]] = []
        for i, spec in enumerate(layers):
            chans = _resolve_layer_channels(
                spec.get("channels"), spec.get("area")
            )
            warnings.extend(_context_warnings(spec.get("area")))
            layer = SceneLayer(
                channels=chans,
                intensity=spec.get("intensity"),
                color=spec.get("color"),
                color_space=spec.get("color_space", "hs"),
                pan=spec.get("pan"),
                tilt=spec.get("tilt"),
                zoom=spec.get("zoom"),
                iris=spec.get("iris"),
            )
            capable = _color_capable_map(chans)
            capable_set = {c for c, ok in capable.items() if ok}
            if layer.color is not None:
                lacking = [c for c in chans if c not in capable_set]
                if lacking:
                    warnings.append(
                        f"layer {i} ({spec.get('area') or 'channels'}): "
                        f"color skipped on non-color fixtures {lacking}"
                    )
                if not capable_set:
                    warnings.append(
                        f"layer {i}: no color-capable fixtures; color ignored"
                    )
            try:
                csets = layer_channel_sets(layer, color_capable=capable_set)
            except ColorParseError as exc:
                raise RuntimeError(
                    f"layer {i}: {exc}. Known color names: {known_color_names()}"
                ) from exc
            resolved.append(
                {
                    "index": i,
                    "area": spec.get("area"),
                    "channels": chans,
                    "channel_sets": csets,
                }
            )

        # Apply: live once, optional blackout, then each layer's commands.
        await client.go_live()
        sent: list[str] = []
        if clear_first:
            # Go_To_Cue Out blacks out the rig (verified: At Out does not).
            # It's playback navigation, so it records nothing on the show.
            blackout = "Go_To_Cue Out Time 0 #"
            await client.newcmd(blackout)
            sent.append(blackout)
            await asyncio.sleep(0.3)

        for entry in resolved:
            for cs in entry["channel_sets"]:
                for cmd in build_set_commands(cs):
                    await client.newcmd(cmd)
                    sent.append(cmd)
                    await asyncio.sleep(0.05)

        # Record the built look as one sandbox cue.
        sb = Sandbox(client, list_num=state.settings.sandbox_list)
        used = await sb.record_current(cue_num, label=label, up=up, down=down)

        return {
            "sandbox_list": sb.list_num,
            "cue": used,
            "label": label,
            "cleared_first": clear_first,
            "layers": [
                {"index": e["index"], "area": e["area"], "channels": e["channels"]}
                for e in resolved
            ],
            "commands": sent,
            "warnings": warnings,
        }


def _effect_capability_warnings(channels: list[int], effect_num: float) -> list[str]:
    """Warn if a built-in effect is aimed at fixtures that can't render it
    (e.g. a color effect on dimmers, a focus effect on non-movers)."""
    from .eos_effect import effect_param

    param = effect_param(effect_num)
    if param is None:
        return []
    state = get_state()
    if state.show is None:
        return []
    from .eos_caps import channel_capabilities

    cap_attr = {"color": "has_color", "focus": "has_focus", "intensity": "has_intensity"}[param]
    lacking: list[int] = []
    for num in channels:
        ch = state.show.channel(num)
        if ch is None:
            continue
        if not getattr(channel_capabilities(ch), cap_attr):
            lacking.append(num)
    if lacking:
        return [
            f"effect {int(effect_num)} drives {param}, but {lacking} lack it "
            f"(it won't render there)"
        ]
    return []


def _register_effect_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    @app.tool(
        description=(
            "List the effects available on the console — the built-in library "
            "(901-918: Rainbow RGB/CMY, Color Smooth/Fade/Step, Circle/"
            "Ballyhoo focus moves, Ramps, …) plus any user effects. This is "
            "how to find the right effect for a request like 'rainbow chase on "
            "the strips' before applying it. Requires a loaded show; effects "
            "load with a live load_show."
        ),
    )
    async def list_effects() -> dict[str, Any]:
        from .eos_effect import effect_param

        if state.show is None:
            raise RuntimeError("call load_show first (live load includes effects)")
        out = []
        for e in state.show.effects:
            out.append(
                {
                    "num": e.num,
                    "label": e.label,
                    "type": e.fx_type,
                    "drives": effect_param(e.num),  # color/focus/intensity, or null
                    "scale": e.scale,
                }
            )
        return {"count": len(out), "effects": out}

    @app.tool(
        description=(
            "Apply a running effect to channels and/or a named area, LIVE (for "
            "previewing). `effect` is an effect number from list_effects (e.g. "
            "917 for Rainbow RGB). Warns if the effect drives a parameter the "
            "target fixtures lack (color effect on dimmers, focus effect on "
            "non-movers). Set intensity too so the fixtures are visible. To "
            "save it, use create_effect_cue instead (or set the look then "
            "record_sandbox_cue)."
        ),
    )
    async def apply_effect(
        effect: float,
        channels: list[int] | None = None,
        area: str | None = None,
        intensity: float | None = None,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_effect import apply_effect_command
        from .eos_fixture import format_channel_selection

        client = _require_client()
        chans = _resolve_layer_channels(channels, area)
        warnings = _context_warnings(area) + _effect_capability_warnings(chans, effect)
        await client.go_live()
        cmds: list[str] = []
        if intensity is not None:
            from .eos_fixture import _num

            cmd = f"{format_channel_selection(chans)} At {_num(intensity)} #"
            await client.newcmd(cmd)
            cmds.append(cmd)
            await asyncio.sleep(0.05)
        fx_cmd = apply_effect_command(chans, effect)
        await client.newcmd(fx_cmd)
        cmds.append(fx_cmd)
        return {"channels": chans, "effect": effect, "commands": cmds, "warnings": warnings}

    async def _read_effect(client: EosClient, num: float) -> dict | None:
        """Query a single effect by number and return its parsed fields.
        Formats the number as-is (1.5 stays 1.5 — int() truncation would
        read back the WRONG effect for fractional numbers)."""
        import asyncio

        from .eos_show import parse_fx_messages

        collected: list = []
        num_s = f"{num:g}"
        prefix = f"/eos/out/get/fx/{num_s}/"
        handler = collected.append
        client.on(prefix, handler)
        try:
            await client.send(f"/eos/get/fx/{num_s}")
            await asyncio.sleep(0.4)
        finally:
            client.off(prefix, handler)
        fx = parse_fx_messages(collected)
        return fx[0].model_dump() if fx else None

    def _upsert_cached_effect(effect_dict: dict | None) -> None:
        """Sync the cached show's effects list with a just-created/edited
        effect so list_effects doesn't go stale. No-op without a cached show
        or a successful readback."""
        if effect_dict is None or state.show is None:
            return
        from .eos_show import Effect

        fx = Effect(**effect_dict)
        state.show.effects = [e for e in state.show.effects if e.num != fx.num]
        state.show.effects.append(fx)
        state.show.effects.sort(key=lambda e: e.num)

    @app.tool(
        description=(
            "Create a starter effect on the console so a designer can refine "
            "it — either by COPYING an existing/built-in effect (`copy_from`, "
            "e.g. 917 Rainbow RGB) to a new number, or by creating a new blank "
            "effect of a given `effect_type` (absolute / linear / focus / color "
            "/ step). `target` is the new effect number (use a high number like "
            "950+ to avoid collisions). NOTE: this modifies the show's effects "
            "list (not sandboxed) — it's additive and on the number you pick. "
            "All types including step-based are creatable over OSC. NOTE: the "
            "step type uses a softkey bound to the console's visible display, "
            "so creating a STEP effect briefly drives the console user's "
            "screen (the only operation that does) — avoid it while someone "
            "is mid-keystroke at the desk. After creating, build the content "
            "with edit_effect (parameters/actions) or finish in the console "
            "Effect Editor — see the eos-effects skill."
        ),
    )
    async def create_effect(
        target: float,
        copy_from: float | None = None,
        effect_type: str | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_effect import (
            copy_effect_command,
            create_effect_command,
            effect_label_command,
        )

        client = _require_client()
        if (copy_from is None) == (effect_type is None):
            raise ValueError("specify exactly one of copy_from or effect_type")

        async def _open_effects_display() -> None:
            for _ in range(2):
                await client.press_key("effect", settle=0.15)

        async def _back_to_live() -> None:
            await client.press_key("live", settle=0.15)

        sent: list[str] = []
        is_step = effect_type is not None and effect_type.strip().lower() in (
            "step", "step_based", "step based"
        )
        if copy_from is not None:
            cmd = copy_effect_command(copy_from, target)
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.4)
        elif is_step:
            # Step-based isn't a Type *keyword* (it falls back to Linear); it's
            # the {Step Based} softkey at the create-type prompt. Softkey
            # labels/presses are bound to the CONSOLE USER's visible display
            # (verified live: a background OSC user's prompt streams no
            # softkeys), so this path deliberately and BRIEFLY borrows the
            # console user via ETC's /eos/user/-1 alias — the one operation
            # that touches the operator's display. The readback below
            # confirms whether the type actually took.
            cu = "/eos/user/-1" if client.user else "/eos"

            async def _cu_key(name: str) -> None:
                await client.send(f"{cu}/key/{name}", 1.0)
                await asyncio.sleep(0.04)
                await client.send(f"{cu}/key/{name}", 0.0)
                await asyncio.sleep(0.15)

            await _cu_key("effect")
            await _cu_key("effect")
            found: dict[int, str] = {}

            def _on_sk(m: Any) -> None:
                try:
                    n = int(m.address.rsplit("/", 1)[-1])
                except ValueError:
                    return
                lbl = str(list(m.params)[0]) if m.params else ""
                if lbl:
                    found[n] = lbl

            client.on("/eos/out/softkey/", _on_sk)
            try:
                await client.send(f"{cu}/newcmd", f"Effect {int(target)} #")
                sent.append(f"Effect {int(target)} #")
                await asyncio.sleep(0.5)
                idx = next((n for n, lbl in found.items() if "step" in lbl.lower()), None)
                if idx is not None:
                    await client.send(f"/eos/softkey/{idx}", 1.0)
                    await asyncio.sleep(0.05)
                    await client.send(f"/eos/softkey/{idx}", 0.0)
                    await asyncio.sleep(0.3)
                    sent.append(f"<softkey {idx}: {found[idx]}>")
            finally:
                client.off("/eos/out/softkey/", _on_sk)
            await _cu_key("live")
        else:
            # creating a typed effect must be done in the Effects display
            try:
                cmd = create_effect_command(target, effect_type)
            except ValueError as exc:
                raise RuntimeError(str(exc)) from exc
            await _open_effects_display()
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.4)
            await _back_to_live()
        if label:
            lcmd = effect_label_command(target, label)
            await client.newcmd(lcmd)
            sent.append(lcmd)
            await asyncio.sleep(0.2)

        created = await _read_effect(client, target)
        _upsert_cached_effect(created)
        return {
            "target": target,
            "created": created is not None,
            "effect": created,
            "commands": sent,
            "note": (
                "Finish the effect (steps/parameters/timing) in the console "
                "Effect Editor; apply it with apply_effect or create_effect_cue."
            ),
        }

    @app.tool(
        description=(
            "Edit an existing effect's properties over OSC (effects ARE "
            "editable, in the Effects display): `scale` (size %), `rate` "
            "(speed %), `time` (cycle time sec), `duration`, `label`, and "
            "`attributes` (bounce / build / positive / negative). For deeper "
            "edits — relative-effect parameters or absolute-effect actions — "
            "pass `editor_commands` (raw effect-editor command lines, e.g. "
            "'Effect 951 Parameters Pan #', 'Effect 951 Action 1 Red 100 #'); "
            "see the eos-effects skill. Step-based effect CONTENT also builds "
            "over OSC via editor_commands ('Effect 951 Step 1 Thru 3 # #', "
            "'Effect 951 Step 1 Chan 21 #' — verified live); only custom "
            "per-step on-state VALUES still want the console UI."
        ),
    )
    async def edit_effect(
        effect: float,
        scale: float | None = None,
        rate: float | None = None,
        time: float | None = None,
        duration: float | None = None,
        label: str | None = None,
        attributes: list[str] | None = None,
        parameters: list[str] | None = None,
        actions: list[dict[str, float]] | None = None,
        editor_commands: list[str] | None = None,
    ) -> dict[str, Any]:
        """`parameters`: SET which params a relative effect drives, e.g.
        ["Pan","Tilt"] for a both-axis move (passing one REPLACES the set).
        `actions`: an absolute effect's snapshots in order, e.g.
        [{"Red":100,"Green":0,"Blue":0}, {"Red":0,"Green":100,"Blue":0}] for a
        red->green chase. `editor_commands` is the raw escape hatch."""
        import asyncio

        from .eos_effect import (
            edit_effect_commands,
            effect_action_command,
            effect_parameters_command,
        )

        client = _require_client()
        try:
            cmds = edit_effect_commands(
                effect, scale=scale, rate=rate, time=time,
                duration=duration, label=label, attributes=attributes,
            )
            if parameters:
                cmds.append(effect_parameters_command(effect, parameters))
            for i, vals in enumerate(actions or [], start=1):
                cmds.append(effect_action_command(effect, i, vals))
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
        cmds += list(editor_commands or [])
        if not cmds:
            raise ValueError("nothing to edit (provide a property or editor_commands)")

        # Edits apply in the Effects display.
        for _ in range(2):
            await client.press_key("effect", settle=0.15)
        sent: list[str] = []
        for cmd in cmds:
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.15)
        await client.press_key("live", settle=0.15)

        updated = await _read_effect(client, effect)
        _upsert_cached_effect(updated)
        return {"effect": effect, "commands": sent, "updated": updated}

    @app.tool(
        description=(
            "Build an EFFECT look and record it as one sandbox cue: apply "
            "effect `effect` (from list_effects) to channels and/or an `area` "
            "at `intensity`, then record into the sandbox (list 99). Firing the "
            "cue replays the effect (verified). This is the right way to make a "
            "'rainbow chase on the strips' (effect 917 on the color fixtures) "
            "rather than a pile of cues. Blacks out first by default so the "
            "cue is self-contained. Promote like any sandbox cue."
        ),
    )
    async def create_effect_cue(
        effect: float,
        label: str,
        channels: list[int] | None = None,
        area: str | None = None,
        intensity: float = 100,
        up: float | None = None,
        down: float | None = None,
        cue_num: float | None = None,
        clear_first: bool = True,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_effect import apply_effect_command
        from .eos_fixture import _num, format_channel_selection
        from .eos_sandbox import Sandbox

        client = _require_client()
        stale_warnings = await _rig_staleness_warnings(spot_check=channels)
        chans = _resolve_layer_channels(channels, area)
        warnings = (
            stale_warnings
            + _context_warnings(area)
            + _effect_capability_warnings(chans, effect)
        )

        await client.go_live()
        sent: list[str] = []
        if clear_first:
            await client.newcmd("Go_To_Cue Out Time 0 #")
            sent.append("Go_To_Cue Out Time 0 #")
            await asyncio.sleep(0.3)
        sel = format_channel_selection(chans)
        for cmd in (f"{sel} At {_num(intensity)} #", apply_effect_command(chans, effect)):
            await client.newcmd(cmd)
            sent.append(cmd)
            await asyncio.sleep(0.05)

        sb = Sandbox(client, list_num=state.settings.sandbox_list)
        used = await sb.record_current(cue_num, label=label, up=up, down=down)
        return {
            "sandbox_list": sb.list_num,
            "cue": used,
            "label": label,
            "effect": effect,
            "channels": chans,
            "commands": sent,
            "warnings": warnings,
        }


async def _read_named_list(client: EosClient, fam: str) -> list[dict]:
    """Page a /eos/get/<fam>/* family (sub, macro) into {num, label} dicts."""
    import asyncio

    from .eos_console import parse_named_list

    # Retry the count and RAISE on persistent failure — a false "0" would make
    # the caller think a sub/macro number is free and collide with an existing
    # one (same class as the cue-count overwrite bug).
    n = None
    for attempt in range(3):
        try:
            msg = await client.query(
                f"/eos/get/{fam}/count", expect=f"/eos/out/get/{fam}/count", timeout=2.0
            )
            n = int(list(msg.params)[0]) if msg.params else 0
            break
        except TimeoutError:
            if attempt == 2:
                raise EosQueryTimeoutError(
                    f"could not read {fam} count after 3 attempts"
                ) from None
            await asyncio.sleep(0.2)
    assert n is not None
    collected: list = []
    prefix = f"/eos/out/get/{fam}/"
    for i in range(n):
        out: list = []
        client.on(prefix, out.append)
        try:
            await client.send(f"/eos/get/{fam}/index", i)
            await asyncio.sleep(0.25)
        finally:
            client.off(prefix, out.append)
        collected.extend(out)
    return parse_named_list(collected, fam)


def _register_console_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        if not state.settings.allow_writes:
            raise RuntimeError("writes are disabled (allow_writes=false)")
        return state.client

    @app.tool(
        description=(
            "Record the CURRENT live look into a submaster (a fader-style "
            "recallable look). Set the look first (set_channels), then record. "
            "MODIFIES the show (subs are show data, NOT sandboxed). Optional "
            "label."
        ),
    )
    async def record_sub(num: int, label: str | None = None) -> dict[str, Any]:
        import asyncio

        from .eos_console import sub_label_command, sub_record_command

        client = _require_client()
        await client.go_live()
        # Record and label are SEPARATE commands: an inline Label swallows the
        # overwrite-confirm `#` as label text (verified live). Both verified
        # against the command echo so a rejection raises instead of reporting
        # success.
        cmds = [sub_record_command(num)]
        if label:
            cmds.append(sub_label_command(num, label))
        for cmd in cmds:
            await client.newcmd(cmd, verify=True)
            await asyncio.sleep(0.3)  # let each commit before the next
        return {"sub": num, "commands": cmds, "label": label}

    @app.tool(
        description=(
            "Bump/set a submaster's level live (for previewing). `level` is "
            "0-100 or 'Full'/'Out'."
        ),
    )
    async def fire_sub(num: int, level: float | str = "Full") -> dict[str, Any]:
        from .eos_console import sub_fire_command

        client = _require_client()
        await client.go_live()
        cmd = sub_fire_command(num, level)
        await client.newcmd(cmd, verify=True)
        return {"sub": num, "command": cmd}

    @app.tool(description="List the submasters on the console (number + label).")
    async def list_subs() -> dict[str, Any]:
        client = _require_client()
        subs = await _read_named_list(client, "sub")
        return {"count": len(subs), "subs": subs}

    @app.tool(
        description=(
            "Fire an existing macro by number (runs its recorded keystrokes). "
            "Use list_macros to see what's available."
        ),
    )
    async def fire_macro(num: int) -> dict[str, Any]:
        from .eos_console import macro_fire_command

        client = _require_client()
        cmd = macro_fire_command(num)
        # verify so firing a nonexistent macro surfaces the error, not success
        await client.newcmd(cmd, verify=True)
        return {"macro": num, "command": cmd}

    @app.tool(description="List the macros on the console (number + label).")
    async def list_macros() -> dict[str, Any]:
        client = _require_client()
        macros = await _read_named_list(client, "macro")
        return {"count": len(macros), "macros": macros}

    # ------------------------------------------------------ displays / tabs

    @app.tool(
        description=(
            "Navigate a console DISPLAY: 'live', 'blind', or 'patch'. By "
            "default this moves the ASSISTANT's own per-user display context "
            "(the human operator's screen is untouched — verified live); use "
            "it to recover when commands land in the wrong display. Set "
            "console_screen=true ONLY when the person at the desk asked to "
            "see a display on their monitor — that presses the key as the "
            "console user and visibly changes THEIR screen (e.g. 'get me "
            "back to the normal screen' after the console was left in Blind "
            "or Patch). Playback keys (GO etc.) can never be sent through "
            "this tool. `verified` is true only when the display-change echo "
            "was observed; a display change echoes only when it actually "
            "CHANGES, so verified=false with no error usually means it was "
            "already there."
        ),
    )
    async def set_display(
        display: str, console_screen: bool = False
    ) -> dict[str, Any]:
        client = _require_client()
        echo = await client.set_display(display, console_screen=console_screen)
        scope = "console screen (operator-visible)" if console_screen else (
            "assistant's own display context"
        )
        return {
            "display": display.lower().strip(),
            "scope": scope,
            "verified": echo is not None,
            "echo": echo,
            "note": (
                "display-change echo observed — the display is confirmed"
                if echo is not None
                else "no change echo: the display was most likely already "
                     "there (idempotent presses echo nothing; there is no "
                     "passive display query over OSC)"
            ),
        }

    @app.tool(
        description=(
            "Open/focus a numbered TAB on the console's VISIBLE screen via "
            "the held-[Tab]+digits key gesture (common tabs: 1 Live/Blind, "
            "2 Playback Status, 3 Magic Sheet, 12 Patch, 13 Effects, 27 "
            "Color Picker). This ALWAYS affects the human operator's screen "
            "— tab focus is bound to the console display no matter which OSC "
            "user sends it (verified live) — so use it only when the person "
            "at the desk asks to see something, never speculatively. Most "
            "tabs confirm nothing over OSC: `verified` is true only when the "
            "tab announces itself on the command line (Patch does); "
            "otherwise ask the human what they see now. To change where the "
            "ASSISTANT's commands land instead, use set_display."
        ),
    )
    async def open_tab(tab: int) -> dict[str, Any]:
        client = _require_client()
        echo = await client.open_tab(tab)
        return {
            "tab": tab,
            "scope": "console screen (operator-visible)",
            "verified": echo is not None,
            "echo": echo,
            "note": (
                "the tab announced itself on the console command line"
                if echo is not None
                else "gesture sent; this tab emits nothing over OSC — the "
                     "person at the desk is the only way to confirm what is "
                     "showing"
            ),
        }

    # ------------------------------------------------------------- presets

    async def _read_preset(client: EosClient, num: float) -> dict | None:
        """Query a single preset by number; return its parsed fields."""
        import asyncio

        from .eos_show import parse_preset_messages

        collected: list = []
        num_s = f"{num:g}"
        prefix = f"/eos/out/get/preset/{num_s}/"
        client.on(prefix, collected.append)
        try:
            await client.send(f"/eos/get/preset/{num_s}")
            await asyncio.sleep(0.4)
        finally:
            client.off(prefix, collected.append)
        pre = parse_preset_messages(collected)
        return pre[0].model_dump() if pre else None

    def _upsert_cached_preset(d: dict | None) -> None:
        if d is None or state.show is None:
            return
        from .eos_show import Preset

        p = Preset(**d)
        state.show.presets = [x for x in state.show.presets if x.num != p.num]
        state.show.presets.append(p)
        state.show.presets.sort(key=lambda x: x.num)

    @app.tool(
        description=(
            "List the presets on the console (number, label, channels, "
            "absolute flag). A preset is a recorded look across ALL parameter "
            "categories — the reusable building block real cue lists are built "
            "from (palettes store one category; a preset stores the whole "
            "look). Requires a loaded show; presets load with a live load_show."
        ),
    )
    async def list_presets() -> dict[str, Any]:
        if state.show is None:
            raise RuntimeError("call load_show first (live load includes presets)")
        return {
            "count": len(state.show.presets),
            "presets": [
                {
                    "num": p.num,
                    "label": p.label,
                    "absolute": p.absolute,
                    "channels": p.channels,
                }
                for p in state.show.presets
            ],
        }

    @app.tool(
        description=(
            "Record the CURRENT live look into a preset (ALL parameter "
            "categories) — the reusable building block for cue lists. Set the "
            "look first, then record. By default uses Record_Only (captures "
            "only the manual/red data you set, not sub bleed or tracked "
            "values); pass record_only=false for a full Record. Re-recording "
            "an existing preset overwrites it. Label is set as its own command. "
            "MODIFIES the show (presets are show data, NOT sandboxed). Reads "
            "the preset back to confirm."
        ),
    )
    async def record_preset(
        num: float,
        label: str | None = None,
        record_only: bool = True,
    ) -> dict[str, Any]:
        import asyncio

        from .eos_console import preset_label_command, preset_record_command

        client = _require_client()
        await client.go_live()
        cmds = [preset_record_command(num, record_only=record_only)]
        if label:
            cmds.append(preset_label_command(num, label))
        for cmd in cmds:
            await client.newcmd(cmd, verify=True)
            await asyncio.sleep(0.3)
        readback = await _read_preset(client, num)
        _upsert_cached_preset(readback)
        return {
            "preset": num,
            "commands": cmds,
            "recorded": readback is not None,
            "detail": readback,
        }

    @app.tool(
        description=(
            "Recall a preset onto channels and/or a named area, LIVE (for "
            "previewing or as a building block before recording a cue). "
            "`<selection> Preset <num>` drives the channels to the preset's "
            "stored look. To bake it into a cue, recall it then "
            "record_sandbox_cue."
        ),
    )
    async def apply_preset(
        num: float,
        channels: list[int] | None = None,
        area: str | None = None,
    ) -> dict[str, Any]:
        from .eos_fixture import format_channel_selection

        client = _require_client()
        chans = _resolve_layer_channels(channels, area)
        await client.go_live()
        num_s = f"{num:g}"
        cmd = f"{format_channel_selection(chans)} Preset {num_s} #"
        await client.newcmd(cmd, verify=True)
        return {"channels": chans, "preset": num, "command": cmd}


def _register_inspect_tools(app: FastMCP) -> None:
    state = get_state()

    def _require_client() -> EosClient:
        if state.client is None:
            raise EosNotConnectedError("call connect_console first")
        return state.client

    @app.tool(
        description=(
            "Observe what channels are ACTUALLY doing right now — the way to "
            "VERIFY any action instead of assuming it worked. For each channel "
            "it reports the live value of every parameter (intensity, color "
            "hue/sat, pan, tilt, zoom, gobo, …) and, by sampling over `settle` "
            "seconds, which parameters are MOVING and by how much (their span). "
            "Use it after set_channels / applying an effect / firing a cue to "
            "confirm the result matches the request: right level? right color? "
            "actually moving on the expected axes? If not, the skill can pick a "
            "different effect or fix the look. `settle` ~2.5s catches effect "
            "movement; use ~0.6 for a static look. Samples each channel in "
            "turn, so keep the list small (<= max_channels). MULTICELL "
            "fixtures (LED bars/strips) are auto-detected and sampled "
            "per-cell — NEVER judge a bar by its master intensity: the "
            "master Intens is an independent parameter and reads 0 even "
            "when every cell is at full (verified live). `cells=false` "
            "skips the per-cell walk; `cells=[...]` samples exactly those "
            "cells."
        ),
    )
    async def inspect_channels(
        channels: list[int],
        settle: float = 2.5,
        max_channels: int = 4,
        cells: bool | list[int] | None = None,
        max_cells: int = 24,
    ) -> dict[str, Any]:
        from .eos_inspect import moving_params

        client = _require_client()
        await client.subscribe(True)  # ensure the live wheel/color stream is on
        if not channels:
            raise ValueError("specify at least one channel")
        chans = channels[:max_channels]
        results: list[dict] = []
        for ch in chans:
            # The resolved hue/sat is kept as its own field, NOT mixed into the
            # per-param movement summary (different scale — would false-positive).
            summary, color_hs = await _sample_channel(client, ch, settle)
            intens = summary.get("Intens", {}).get("current")
            entry: dict[str, Any] = {
                "channel": ch,
                "intensity": intens,
                "color_hs": color_hs or None,
                "moving": moving_params(summary),
                "params": summary,
            }
            if cells is not False:
                # The walk doubles as multicell DETECTION: a non-multicell
                # channel rejects `Cell 1` outright and yields no samples.
                want = cells if isinstance(cells, list) else None
                cell_samples, cell_count = await _sample_cells(
                    client, ch, cells=want, max_cells=max_cells
                )
                if cell_samples:
                    entry["multicell"] = True
                    entry["cell_count"] = cell_count
                    entry["cells"] = cell_samples
                    entry["note"] = (
                        "multicell fixture: the master-channel intensity is an "
                        "INDEPENDENT parameter and does not reflect the bar's "
                        "visible output (it reads 0 with every cell at full — "
                        "verified live). Trust the per-cell values above."
                    )
                    if cell_count is None and want is None:
                        entry["cells_truncated"] = (
                            f"walk stopped at max_cells={max_cells}; the bar "
                            "has at least that many cells"
                        )
            results.append(entry)
        return {
            "settle": settle,
            "truncated": len(channels) > max_channels,
            "channels": results,
        }

    @app.tool(
        description=(
            "Diagnose WHY a channel is at its current level — the opt-in "
            "'why is this light on when it shouldn't be?' investigation. "
            "Call ONLY when the user is confused about a lit channel and wants "
            "to understand it; NEVER automatically. It runs cheapest-first and "
            "changes nothing: (1) reads the live level (is it really on?); "
            "(2) checks whether a parameter is MOVING (an effect or live fade); "
            "(3) reports the active cue. If the channel is steady + lit, the "
            "most likely cause is TRACKING — a level set in an earlier cue that "
            "holds forward — but confirming WHICH cue requires stepping back "
            "through cues, which briefly FLICKERS the stage. So this is "
            "TWO-PHASE: with trace=False (default) it does the no-flicker checks "
            "and, if steady, tells you tracking is likely and to ask the user's "
            "permission for the flicker; only call again with trace=True AFTER "
            "the user agrees. trace=True replays cues backward (Go_To_Cue Time "
            "0) to find the origin cue, then RESTORES the starting cue. It only "
            "reads/reasons — it never changes a level and never records a cue "
            "(fixing + saving are separate steps the user explicitly asks for). "
            "It is honest about blind spots: it cannot see submaster, park, or "
            "manual levels, and will say so rather than guess. The trace "
            "enumerates the ACTIVE cue list live by itself — NEVER pre-judge it "
            "with the cached show's cue count (a live load_show doesn't read "
            "cues, and the sandbox/active list isn't in show://cues). If the "
            "no-trace phase reports an active_cue, a cue list IS running and "
            "the trace can proceed."
        ),
    )
    async def diagnose_channel(
        channel: int,
        trace: bool = False,
        max_lookback: int = 20,
    ) -> dict[str, Any]:
        return await _run_diagnose_channel(
            _require_client(), channel, trace=trace, max_lookback=max_lookback
        )


def _register_prompts(app: FastMCP) -> None:
    @app.prompt(
        name="build_scene",
        description=(
            "Guide turning a natural-language look (e.g. 'a warm sunset in "
            "E3 that fades up over 4 seconds') into a sandbox cue."
        ),
    )
    def build_scene(request: str) -> str:
        return (
            f"The designer asked for this look:\n\n  {request}\n\n"
            "Build it as a sandbox cue, following this workflow:\n"
            "1. Make sure a show is loaded (load_show) and you're connected "
            "(connect_console). The capability data is best from an ASCII "
            "export.\n"
            "2. For each stage area in the request, find what's there and "
            "what it can do: resolve_area to get channels, and fixtures_with "
            "capability='color' area='<area>' to see which fixtures can take "
            "color. Reason about the rig from this — do NOT assume.\n"
            "3. Decide the creative intent yourself: pick concrete colors "
            "(e.g. a sunset = warm amber/orange on the color fixtures, maybe "
            "a deep-orange low glow on a cyc) and intensities. The console "
            "executes color via its own engine; you choose the values.\n"
            "4. Call create_scene_in_sandbox with one layer per area/idea, "
            "each giving channels and/or area, intensity, and color. Color is "
            "applied only to color-capable fixtures automatically. Set the "
            "fade with up/down. It records ONE sandbox cue.\n"
            "5. Preview with fire_sandbox_cue and describe what should be "
            "visible. Adjust by recording again if needed.\n"
            "6. Never promote without explicit approval — promotion "
            "(promote_sandbox_cues) is the only thing that touches the show."
        )

    @app.prompt(
        name="cue_review",
        description=(
            "Frame a review of the current sandbox cues before promoting any "
            "of them into the main show."
        ),
    )
    def cue_review() -> str:
        return (
            "Review the sandbox cues before anything reaches the show:\n"
            "1. Call list_sandbox_cues (or read sandbox://current) and present "
            "each cue: number, label, and up/down fade times.\n"
            "2. Offer to fire_sandbox_cue each one so the designer can preview "
            "it live.\n"
            "3. Ask which cues to promote and where each should land "
            "(target list + cue number) — the sandbox is list "
            "99; the main show is normally list 1.\n"
            "4. Only after explicit confirmation, call promote_sandbox_cues "
            "with that mapping. Promotion is the single gate between AI work "
            "and the real show; never cross it unprompted."
        )


def _register_capability_resource(app: FastMCP) -> None:
    state = get_state()

    @app.resource(
        "eos://capabilities",
        name="Eos capabilities",
        description="Snapshot of probed /eos/get/* support flags and counts.",
        mime_type="application/json",
    )
    def capabilities_resource() -> dict[str, Any]:
        caps = state.capabilities
        if caps is None:
            return {"status": "not_probed"}
        return {
            "supported": caps.supported,
            "unsupported": caps.unsupported,
            "counts": caps.counts,
        }


def _register_show_resources(app: FastMCP) -> None:
    state = get_state()

    @app.resource(
        "venue://guidance",
        name="Venue guidance (house rules)",
        description=(
            "This theater's own standing rules — they OVERRIDE the skills' "
            "general guidance wherever the two conflict. Also served inline "
            "in the connect_console result. Empty until the venue writes "
            "rules (update_venue_guidance)."
        ),
        mime_type="application/json",
    )
    def guidance_resource() -> dict[str, Any]:
        return _venue_guidance_status(state.settings)

    @app.resource(
        "show://patch",
        name="Patch (cached)",
        description=(
            "Full cached patch as JSON. Empty until `load_show` runs. "
            "Includes Augment3D XYZ per part where patched."
        ),
        mime_type="application/json",
    )
    def patch_resource() -> dict[str, Any]:
        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "loaded_at": state.show.loaded_at.isoformat(),
            "channels": [c.model_dump() for c in state.show.channels],
        }

    @app.resource(
        "show://groups",
        name="Groups (cached)",
        description="Full cached groups as JSON. Empty until `load_show` runs.",
        mime_type="application/json",
    )
    def groups_resource() -> dict[str, Any]:
        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "loaded_at": state.show.loaded_at.isoformat(),
            "groups": [g.model_dump() for g in state.show.groups],
        }

    @app.resource(
        "show://cues",
        name="Cues (cached)",
        description=(
            "Cached cues as JSON. Populated only when the show was loaded "
            "from an ASCII export (live OSC patch/group load doesn't include "
            "cues until a later phase)."
        ),
        mime_type="application/json",
    )
    def cues_resource() -> dict[str, Any]:
        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "source": state.show.source,
            "loaded_at": state.show.loaded_at.isoformat(),
            "cues": [c.model_dump() for c in state.show.cues],
        }

    @app.resource(
        "sandbox://current",
        name="Sandbox cues (live)",
        description=(
            "The cues currently in the sandbox cue list, read live from the "
            "console. Requires a connection."
        ),
        mime_type="application/json",
    )
    async def sandbox_resource() -> dict[str, Any]:
        if state.client is None:
            return {"status": "not_connected"}
        from .eos_sandbox import Sandbox

        sb = Sandbox(state.client, list_num=state.settings.sandbox_list)
        cues = await sb.list_cues()
        return {
            "sandbox_list": sb.list_num,
            "cues": [
                {
                    "num": c.num,
                    "label": c.label,
                    "up": c.up_time,
                    "down": c.down_time,
                    "follow": c.follow,
                    "mark": c.mark,
                }
                for c in cues
            ],
        }

    @app.resource(
        "show://capabilities",
        name="Fixture capabilities (cached)",
        description=(
            "Per-channel derived capabilities (color model, focus, params by "
            "category). Best fidelity when the show was loaded from an ASCII "
            "export; a live load uses a model-name heuristic."
        ),
        mime_type="application/json",
    )
    def capabilities_show_resource() -> dict[str, Any]:
        from .eos_caps import channel_capabilities

        if state.show is None:
            return {"status": "not_loaded"}
        out = []
        for c in state.show.channels:
            caps = channel_capabilities(c)
            out.append({"num": c.num, "label": c.label, **caps.model_dump()})
        return {"channels": out}

    @app.resource(
        "show://palettes",
        name="Palettes (cached)",
        description=(
            "Cached palettes (ip/fp/cp/bp) as JSON, each with its label and "
            "stored channel list. Populated by a live load_show."
        ),
        mime_type="application/json",
    )
    def palettes_resource() -> dict[str, Any]:
        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "loaded_at": state.show.loaded_at.isoformat(),
            "palettes": [p.model_dump() for p in state.show.palettes],
        }

    @app.resource(
        "show://presets",
        name="Presets (cached)",
        description=(
            "Cached presets (all-parameter recorded looks) as JSON, each with "
            "its label, absolute flag, and stored channel list. Populated by a "
            "live load_show."
        ),
        mime_type="application/json",
    )
    def presets_resource() -> dict[str, Any]:
        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "loaded_at": state.show.loaded_at.isoformat(),
            "presets": [p.model_dump() for p in state.show.presets],
        }

    @app.resource(
        "show://effects",
        name="Effects (cached)",
        description=(
            "The effects available on the console (built-in library 901-918 + "
            "user effects) as JSON, each with its number, label, type, and the "
            "parameter it drives. Populated by a live load_show."
        ),
        mime_type="application/json",
    )
    def effects_resource() -> dict[str, Any]:
        from .eos_effect import effect_param

        if state.show is None:
            return {"status": "not_loaded"}
        return {
            "loaded_at": state.show.loaded_at.isoformat(),
            "effects": [
                {**e.model_dump(), "drives": effect_param(e.num)}
                for e in state.show.effects
            ],
        }

    @app.resource(
        "show://areas",
        name="Area map (cached)",
        description=(
            "The loaded stage area map as JSON, with each area's resolved "
            "channel list (explicit + expanded groups) when a show is loaded."
        ),
        mime_type="application/json",
    )
    def areas_resource() -> dict[str, Any]:
        if state.area_map is None:
            return {"status": "not_loaded"}
        areas_out = []
        for area in state.area_map.areas:
            entry = area.model_dump()
            try:
                entry["resolved_channels"] = state.area_map.channels_in(
                    area.name, state.show
                )
            except KeyError:
                entry["resolved_channels"] = sorted(set(area.channels))
            areas_out.append(entry)
        vc = state.area_map.venue_config
        return {
            "version": state.area_map.version,
            "units": state.area_map.units,
            "venue_config": vc.model_dump() if vc is not None else None,
            "areas": areas_out,
        }


__all__ = [
    "AppState",
    "autoload_area_map",
    "create_app",
    "get_state",
    "reset_state_for_tests",
]
