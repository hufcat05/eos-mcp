"""Functional tests for the FastMCP application: connect / disconnect /
ping / probe through the real MCP tool surface, backed by the fake Eos
server.
"""

from __future__ import annotations

import pytest

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

from ._fake_eos_server import FakeEosServer

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


async def test_connect_tool_pings_console(fake_server: FakeEosServer) -> None:
    app = create_app()
    result = await app.call_tool(
        "connect_console",
        {"host": fake_server.host, "port": fake_server.port},
    )
    payload = _unwrap(result)
    assert payload["status"] == "connected"
    assert payload["host"] == fake_server.host
    assert payload["port"] == fake_server.port
    assert len(payload["ping_token"]) == 8

    state = get_state()
    assert state.client is not None
    assert state.client.connected is True

    # cleanup
    await app.call_tool("disconnect_console", {})


async def test_connect_fails_when_no_ping_reply(
    fake_server: FakeEosServer,
) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    fake_server.routes.clear()  # no ping echo
    app = create_app()
    # The settings default query_timeout is 3.0s; that's too long for a unit
    # test, so we monkeypatch the singleton's settings.
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.3})
    with pytest.raises(ToolError, match="no ping reply"):
        await app.call_tool(
            "connect_console",
            {"host": fake_server.host, "port": fake_server.port},
        )
    assert state.client is None


async def test_disconnect_when_not_connected() -> None:
    app = create_app()
    result = await app.call_tool("disconnect_console", {})
    assert _unwrap(result)["status"] == "not_connected"


async def test_ping_tool(fake_server: FakeEosServer) -> None:
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        result = await app.call_tool("ping_console", {"timeout": 1.0})
        payload = _unwrap(result)
        assert len(payload["token"]) == 8
    finally:
        await app.call_tool("disconnect_console", {})


async def test_probe_capabilities_tool(fake_server: FakeEosServer) -> None:
    # Make the fake server answer patch + group counts only.
    fake_server.on(
        "/eos/get/patch/count",
        lambda _m: [("/eos/out/get/patch/count", 8)],
    )
    fake_server.on(
        "/eos/get/group/count",
        lambda _m: [("/eos/out/get/group/count", 3)],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.2})

    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        result = await app.call_tool("probe_capabilities", {})
        payload = _unwrap(result)
        assert "patch_count" in payload["supported"]
        assert "group_count" in payload["supported"]
        assert "cuelist_count" in payload["unsupported"]
        assert payload["counts"]["patch_count"] == 8
    finally:
        await app.call_tool("disconnect_console", {})


async def test_tool_list_contains_phase1_tools() -> None:
    app = create_app()
    tools = await app.list_tools()
    names = {t.name for t in tools}
    expected = {
        "connect_console",
        "disconnect_console",
        "ping_console",
        "probe_capabilities",
        "load_show",
        "list_channels",
        "list_groups",
        "query_patch",
    }
    assert expected.issubset(names), f"missing tools: {expected - names}"


# --------------------------------------------------------------------- Phase 2: show tools


async def test_load_show_pulls_patch_and_groups(
    fake_server: FakeEosServer,
) -> None:
    fake_server.on(
        "/eos/get/patch/count",
        lambda _msg: [("/eos/out/get/patch/count", 1)],
    )
    fake_server.on(
        "/eos/get/patch/index",
        lambda _msg: [
            (
                "/eos/out/get/patch/5/1/list/0/4",
                [0, "u5", "Lustr DSC", "ETC", "Lustr", 101, 101, 0, "R26"]
                + [""] * 10
                + [1],
            ),
            (
                "/eos/out/get/patch/5/1/notes/list/1/4",
                [0, "u5", "downstage"],
            ),
            (
                "/eos/out/get/patch/5/1/augment3d/position/list/2/4",
                [0, "u5", 1.0, 2.0, 8.0, 0.0, 0.0, 0.0, 0],
            ),
            (
                "/eos/out/get/patch/5/1/augment3d/beam/list/3/4",
                [0, "u5"],
            ),
        ],
    )
    fake_server.on(
        "/eos/get/group/count",
        lambda _msg: [("/eos/out/get/group/count", 1)],
    )
    fake_server.on(
        "/eos/get/group/index",
        lambda _msg: [
            ("/eos/out/get/group/3/list/0/2", [0, "g3", "Cast"]),
            ("/eos/out/get/group/3/channels/list/1/2", [0, "g3", 1, 5]),
        ],
    )

    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})

    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        load_result = _unwrap(await app.call_tool("load_show", {}))
        assert load_result["channels"] == 1
        assert load_result["groups"] == 1
        # A live load never reads cues — it must say "not read" (None), not a
        # false 0 (which once convinced the skill tracking was impossible
        # while the sandbox list was actively running).
        assert load_result["cues"] is None
        assert "not read" in load_result["cues_note"]

        channels_result = _unwrap(await app.call_tool("list_channels", {}))
        assert channels_result["count"] == 1
        c = channels_result["channels"][0]
        assert c["num"] == 5
        assert c["label"] == "Lustr DSC"
        assert c["position"]["z"] == pytest.approx(8.0)

        groups_result = _unwrap(await app.call_tool("list_groups", {}))
        assert groups_result["count"] == 1
        assert groups_result["groups"][0]["channels"] == [1, 5]
    finally:
        await app.call_tool("disconnect_console", {})


def _patch_routes(fake_server: FakeEosServer, chans: dict[int, tuple[str, str, int]]) -> None:
    """Route a live patch of `chans`: num -> (manufacturer, model, address)."""
    items = sorted(chans.items())
    fake_server.on(
        "/eos/get/patch/count",
        lambda _m: [("/eos/out/get/patch/count", len(items))],
    )

    def idx_handler(msg):
        i = int(list(msg.params)[0])
        num, (manuf, model, addr) = items[i]
        return [
            (
                f"/eos/out/get/patch/{num}/1/list/0/4",
                [i, f"u{num}", "", manuf, model, addr, addr, 0, ""] + [""] * 10 + [1],
            ),
        ]

    fake_server.on("/eos/get/patch/index", idx_handler)
    fake_server.on(
        "/eos/get/group/count", lambda _m: [("/eos/out/get/group/count", 0)]
    )


async def test_load_show_diffs_rig_against_previous_snapshot(
    fake_server: FakeEosServer,
) -> None:
    """Phase 15 offline model: a second load reports what changed in the
    patch since the previous one (added channel here), with no console push."""
    _patch_routes(fake_server, {5: ("ETC", "Lustr", 101)})
    app = create_app()
    await _connect(app, fake_server)
    try:
        first = _unwrap(await app.call_tool("load_show", {}))
        assert first["rig_changes"].get("first_snapshot") is True

        # overnight, someone hangs chan 24
        _patch_routes(
            fake_server,
            {5: ("ETC", "Lustr", 101), 24: ("Martin", "Mac Aura", 301)},
        )
        second = _unwrap(await app.call_tool("load_show", {}))
        rc = second["rig_changes"]
        assert rc["changed"] is True
        assert rc["diff"]["added"] == [24]
        assert any("ADDED" in w and "24" in w for w in second["warnings"])
        # chan 24 is in no area -> integration nudge (the example map is loaded)
        if get_state().area_map is not None:
            assert any("update_area_map" in w for w in second["warnings"])
    finally:
        await app.call_tool("disconnect_console", {})


async def test_staleness_check_reloads_live_show(fake_server: FakeEosServer) -> None:
    """A capability-dependent write probes the patch count first; on mismatch
    with a live-sourced cache it reloads and says so."""
    from eos_mcp.eos_show import Channel, PatchPart, Show

    _patch_routes(
        fake_server,
        {5: ("ETC", "Lustr", 101), 24: ("Martin", "Mac Aura", 301)},
    )
    app = create_app()
    state = get_state()
    await _connect(app, fake_server)
    # the cache believes the rig has ONE channel (loaded before chan 24 existed)
    state.show = Show(
        source="live",
        channels=[Channel(num=5, parts=[PatchPart(chan=5, uid="u5", address=101)])],
    )
    try:
        r = _unwrap(
            await app.call_tool("set_channels", {"channels": [5], "intensity": 50})
        )
        assert any("rig changed" in w for w in r["warnings"])
        assert any("reloaded" in w for w in r["warnings"])
        assert len(state.show.channels) == 2  # fresh load picked up chan 24
    finally:
        await app.call_tool("disconnect_console", {})


async def test_staleness_check_warns_only_for_ascii_cache(
    fake_server: FakeEosServer,
) -> None:
    """An ASCII-sourced cache is not auto-reloaded (that would discard the
    export's richer capabilities) — mismatch warns instead."""
    from eos_mcp.eos_show import Channel, PatchPart, Show

    fake_server.on(
        "/eos/get/patch/count", lambda _m: [("/eos/out/get/patch/count", 3)]
    )
    app = create_app()
    state = get_state()
    await _connect(app, fake_server)
    state.show = Show(
        source="ascii",
        channels=[Channel(num=5, parts=[PatchPart(chan=5, uid="u5")])],
    )
    try:
        r = _unwrap(
            await app.call_tool("set_channels", {"channels": [5], "intensity": 50})
        )
        assert any("rig changed" in w for w in r["warnings"])
        assert any("ASCII export" in w for w in r["warnings"])
        assert state.show.source == "ascii"  # NOT reloaded
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_area_map_persists_yaml(tmp_path, fake_server: FakeEosServer) -> None:
    import yaml as _yaml

    map_file = tmp_path / "venue_map.yaml"
    map_file.write_text(
        _yaml.safe_dump(
            {"version": 1, "areas": [{"name": "DSC", "channels": [1, 2]}]}
        ),
        encoding="utf-8",
    )
    app = create_app()
    _unwrap(await app.call_tool("load_area_map", {"path": str(map_file)}))
    r = _unwrap(
        await app.call_tool(
            "update_area_map", {"area": "DSC", "add_channels": [24, 25]}
        )
    )
    assert r["channels"] == [1, 2, 24, 25]
    on_disk = _yaml.safe_load(map_file.read_text(encoding="utf-8"))
    dsc = next(a for a in on_disk["areas"] if a["name"] == "DSC")
    assert dsc["channels"] == [1, 2, 24, 25]
    # creating a brand-new area works too
    r2 = _unwrap(
        await app.call_tool(
            "update_area_map", {"area": "Apron", "add_channels": [30]}
        )
    )
    assert r2["created"] is True and r2["channels"] == [30]
    # and the loaded map reflects it immediately
    areas = _unwrap(await app.call_tool("list_areas", {}))
    assert any(a["name"] == "Apron" for a in areas["areas"])
    # a map with no venue_config warns that directional language is unanchored
    assert areas["venue_config"] is None
    assert any("venue_config" in w for w in areas["warnings"])


async def test_update_area_map_preserves_venue_config(tmp_path) -> None:
    """The whole point of venue_config being a FIELD: durable venue facts
    must survive the rewrite that destroys comments."""
    import yaml as _yaml

    vc = {
        "form": "round",
        "orientation": "top of plan = the north wall",
        "plan_edges": {"top": "north wall", "bottom": "south wall"},
        "vantages": [{"name": "booth", "looks_toward": "bottom"}],
    }
    map_file = tmp_path / "venue_map.yaml"
    map_file.write_text(
        _yaml.safe_dump(
            {
                "version": 1,
                "venue_config": vc,
                "areas": [{"name": "Center", "channels": [1, 2]}],
            }
        ),
        encoding="utf-8",
    )
    app = create_app()
    loaded = _unwrap(await app.call_tool("load_area_map", {"path": str(map_file)}))
    assert "in the round" in loaded["venue"]

    _unwrap(
        await app.call_tool(
            "update_area_map", {"area": "Center", "add_channels": [7]}
        )
    )
    on_disk = _yaml.safe_load(map_file.read_text(encoding="utf-8"))
    assert on_disk["venue_config"]["form"] == "round"
    assert on_disk["venue_config"]["plan_edges"]["top"] == "north wall"
    assert on_disk["venue_config"]["vantages"] == vc["vantages"]

    # and list_areas serves the frame back to the skill
    areas = _unwrap(await app.call_tool("list_areas", {}))
    assert areas["venue_config"]["form"] == "round"
    assert "north wall" in areas["venue_summary"]


async def test_update_area_map_never_clobbers_bundled_template(tmp_path) -> None:
    """Editing while the BUNDLED example is loaded must redirect to a user
    copy and leave the template byte-for-byte unchanged (it's repo-tracked
    and comment-rich; a session once stripped its comments)."""
    from eos_mcp.config import EosSettings

    bundled = EosSettings.bundled_area_map_path()
    before = bundled.read_text(encoding="utf-8")  # capture the template exactly

    app = create_app()
    state = get_state()
    # point the user-copy location at the test's temp dir
    state.settings = state.settings.model_copy(
        update={"snapshot_dir": tmp_path / "userdir"}
    )
    _unwrap(await app.call_tool("load_area_map", {"path": str(bundled)}))
    r = _unwrap(
        await app.call_tool("update_area_map", {"area": "E3", "add_channels": [62]})
    )
    # the template is untouched...
    assert bundled.read_text(encoding="utf-8") == before
    # ...the edit landed in the user copy, and the result says so
    user_copy = state.settings.user_area_map_path()
    assert r["path"] == str(user_copy)
    assert user_copy.is_file()
    assert 62 in r["channels"]
    assert any("bundled example template" in w for w in r["warnings"])
    # a SECOND edit now goes straight to the user copy (no re-redirect)
    r2 = _unwrap(
        await app.call_tool("update_area_map", {"area": "E3", "add_channels": [63]})
    )
    assert r2["path"] == str(user_copy)
    assert 63 in r2["channels"]
    assert bundled.read_text(encoding="utf-8") == before  # still untouched


async def test_patch_fixture_warns_on_address_conflict(
    fake_server: FakeEosServer,
) -> None:
    from eos_mcp.eos_show import Channel, PatchPart, Show

    fake_server.on(
        "/eos/get/patch/62/1",
        lambda _m: [
            ("/eos/out/get/patch/62/1/list/0/4",
             [0, "u62", "", "Martin", "Mac Aura Standard", 350, 350, 0, ""] + [""] * 10 + [1]),
        ],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    # chan 40 already lives at address 350
    state.show = Show(
        channels=[Channel(num=40, parts=[PatchPart(chan=40, uid="u40",
                  manufacturer="ETC", model="Strip", address=350)])]
    )
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool(
                "patch_fixture",
                {"channels": [62], "manufacturer": "Martin",
                 "model": "Mac Aura Standard", "address": 350},
            )
        )
        assert any("ALREADY IN USE" in w and "chan 40" in w for w in r["warnings"])
    finally:
        await app.call_tool("disconnect_console", {})


async def test_list_channels_requires_load_show() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="load_show"):
        await app.call_tool("list_channels", {})


async def test_list_channels_filter(fake_server: FakeEosServer) -> None:
    """Filter substring matches against the channel label."""
    from eos_mcp.eos_show import Channel, PatchPart, Show

    app = create_app()
    state = get_state()
    state.show = Show(
        channels=[
            Channel(num=1, label="DSC wash", parts=[PatchPart(chan=1, uid="a", label="DSC wash")]),
            Channel(num=2, label="USR fill", parts=[PatchPart(chan=2, uid="b", label="USR fill")]),
            Channel(num=3, label="DSL spot", parts=[PatchPart(chan=3, uid="c", label="DSL spot")]),
        ]
    )
    r = _unwrap(await app.call_tool("list_channels", {"filter": "ds"}))
    assert r["count"] == 2
    nums = sorted(c["num"] for c in r["channels"])
    assert nums == [1, 3]


async def test_load_show_from_ascii(fake_server: FakeEosServer) -> None:
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "nomad_export.asc"
    app = create_app()
    result = _unwrap(await app.call_tool("load_show", {"ascii_path": str(fixture)}))
    assert result["source"] == "ascii"
    assert result["channels"] == 9
    assert result["groups"] == 3
    assert result["cues"] == 0

    # cached show is now the ASCII one; list_channels works without a console
    channels = _unwrap(await app.call_tool("list_channels", {}))
    assert channels["count"] == 9


async def test_load_show_ascii_missing_file() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="not found"):
        await app.call_tool("load_show", {"ascii_path": "C:/nope/missing.asc"})


async def test_load_show_ascii_with_cues() -> None:
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "sample_with_cues.asc"
    app = create_app()
    result = _unwrap(await app.call_tool("load_show", {"ascii_path": str(fixture)}))
    assert result["cues"] == 3


async def test_diff_ascii_matches_self(fake_server: FakeEosServer) -> None:
    """Loading the real export live-style then diffing the same file should
    report a clean match (the fixture mirrors the live Nomad state)."""
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "nomad_export.asc"
    app = create_app()
    state = get_state()
    # Seed the cached "live" show by parsing the same ASCII (stand-in for a
    # live load â€” same channel/group set).
    from eos_mcp.eos_ascii import parse_ascii_file

    live = parse_ascii_file(fixture)
    live.source = "live"
    state.show = live

    result = _unwrap(await app.call_tool("diff_ascii", {"ascii_path": str(fixture)}))
    assert result["match"] is True
    assert result["channels"]["live_only"] == []
    assert result["channels"]["ascii_only"] == []


async def test_diff_ascii_detects_mismatch() -> None:
    from pathlib import Path

    from eos_mcp.eos_show import Channel, Group, PatchPart, Show

    fixture = Path(__file__).parent / "fixtures" / "nomad_export.asc"
    app = create_app()
    state = get_state()
    # A deliberately different live show: missing chan 20, extra chan 99.
    state.show = Show(
        channels=[
            Channel(num=1, parts=[PatchPart(chan=1, uid="a", address=1)]),
            Channel(num=99, parts=[PatchPart(chan=99, uid="z", address=999)]),
        ],
        groups=[Group(num=1, label="Different", channels=[1])],
        source="live",
    )
    result = _unwrap(await app.call_tool("diff_ascii", {"ascii_path": str(fixture)}))
    assert result["match"] is False
    assert 99 in result["channels"]["live_only"]
    assert 20 in result["channels"]["ascii_only"]


async def test_diff_ascii_requires_loaded_show() -> None:
    from pathlib import Path

    from mcp.server.fastmcp.exceptions import ToolError

    fixture = Path(__file__).parent / "fixtures" / "nomad_export.asc"
    app = create_app()
    with pytest.raises(ToolError, match="load_show"):
        await app.call_tool("diff_ascii", {"ascii_path": str(fixture)})


# --------------------------------------------------------------------- Phase 4: spatial


def _seed_show_for_areas() -> None:
    from eos_mcp.eos_show import Channel, Group, PatchPart, Show

    state = get_state()
    state.show = Show(
        channels=[
            Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))])
            for n in (1, 2, 3, 4, 5, 10, 11, 12, 20)
        ],
        groups=[
            Group(num=5, label="Movers", channels=[10, 11, 12]),
            Group(num=9, label="Mixed", channels=[1, 5, 10, 20]),
        ],
    )


async def test_load_area_map_and_list_areas() -> None:
    from pathlib import Path

    example = Path(__file__).parent.parent / "config" / "area_map.example.yaml"
    app = create_app()
    result = _unwrap(await app.call_tool("load_area_map", {"path": str(example)}))
    assert "DSL" in result["areas"]
    assert result["count"] >= 5

    areas = _unwrap(await app.call_tool("list_areas", {}))
    names = [a["name"] for a in areas["areas"]]
    assert "USR" in names


async def test_resolve_area_with_group_expansion() -> None:
    from pathlib import Path

    example = Path(__file__).parent.parent / "config" / "area_map.example.yaml"
    app = create_app()
    _seed_show_for_areas()
    await app.call_tool("load_area_map", {"path": str(example)})

    # USR references group 5 (movers 10,11,12)
    r = _unwrap(await app.call_tool("resolve_area", {"area": "USR"}))
    assert r["channels"] == [10, 11, 12]
    assert r["source"] == "yaml"

    # alias resolution
    r2 = _unwrap(await app.call_tool("resolve_area", {"area": "up right"}))
    assert r2["area"] == "USR"


async def test_resolve_area_unknown_raises() -> None:
    from pathlib import Path

    from mcp.server.fastmcp.exceptions import ToolError

    example = Path(__file__).parent.parent / "config" / "area_map.example.yaml"
    app = create_app()
    await app.call_tool("load_area_map", {"path": str(example)})
    with pytest.raises(ToolError, match="could not resolve"):
        await app.call_tool("resolve_area", {"area": "ZZZ"})


async def test_list_channels_area_filter() -> None:
    from pathlib import Path

    example = Path(__file__).parent.parent / "config" / "area_map.example.yaml"
    app = create_app()
    _seed_show_for_areas()
    await app.call_tool("load_area_map", {"path": str(example)})

    r = _unwrap(await app.call_tool("list_channels", {"area": "USR"}))
    nums = sorted(c["num"] for c in r["channels"])
    assert nums == [10, 11, 12]


async def test_list_channels_area_without_map_or_palettes_raises() -> None:
    """With a show but no area map and no matching palettes, an area filter
    can't resolve and reports so."""
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    _seed_show_for_areas()  # groups only, no palettes
    with pytest.raises(ToolError, match="could not resolve"):
        await app.call_tool("list_channels", {"area": "USR"})


async def test_resolve_area_no_map_no_show_raises() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="could not resolve"):
        await app.call_tool("resolve_area", {"area": "DSL"})


# --------------------------------------------------------------------- Phase 5: palettes/inference


def _seed_show_with_palettes() -> None:
    from eos_mcp.eos_show import Channel, Palette, PatchPart, Show

    state = get_state()
    state.show = Show(
        channels=[
            Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))])
            for n in (1, 5, 10, 11, 12)
        ],
        palettes=[
            Palette(kind="fp", num=1, label="DSC Wash", channels=[5]),
            Palette(kind="fp", num=2, label="USR Backlight", channels=[10, 11, 12]),
        ],
    )


async def test_list_palettes_tool() -> None:
    app = create_app()
    _seed_show_with_palettes()
    r = _unwrap(await app.call_tool("list_palettes", {"kind": "fp"}))
    assert r["count"] == 2
    labels = {p["label"] for p in r["palettes"]}
    assert labels == {"DSC Wash", "USR Backlight"}


async def test_resolve_area_via_palette_inference() -> None:
    app = create_app()
    _seed_show_with_palettes()
    # no area map loaded -> falls through to palette inference
    r = _unwrap(await app.call_tool("resolve_area", {"area": "USR Backlight"}))
    assert r["source"] == "palette"
    assert r["palette_kind"] == "fp"
    assert r["channels"] == [10, 11, 12]


async def test_resolve_area_yaml_beats_palette() -> None:
    from pathlib import Path

    example = Path(__file__).parent.parent / "config" / "area_map.example.yaml"
    app = create_app()
    _seed_show_with_palettes()
    await app.call_tool("load_area_map", {"path": str(example)})
    # "DSC" is a YAML area (chan 5) AND could match palette "DSC Wash";
    # YAML must win.
    r = _unwrap(await app.call_tool("resolve_area", {"area": "DSC"}))
    assert r["source"] == "yaml"


async def test_list_channels_area_via_palette() -> None:
    app = create_app()
    _seed_show_with_palettes()
    r = _unwrap(await app.call_tool("list_channels", {"area": "USR Backlight"}))
    nums = sorted(c["num"] for c in r["channels"])
    assert nums == [10, 11, 12]


async def test_resolve_area_unresolvable_raises() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    _seed_show_with_palettes()
    with pytest.raises(ToolError, match="could not resolve"):
        await app.call_tool("resolve_area", {"area": "nonexistent"})


# --------------------------------------------------------------------- Phase 6: capabilities


def _seed_capability_show() -> None:
    """Seed a show from the capabilities ASCII fixture (real params)."""
    from pathlib import Path

    from eos_mcp.eos_ascii import parse_ascii_file
    from eos_mcp.eos_spatial import Area, AreaMap

    fixture = Path(__file__).parent / "fixtures" / "capabilities.asc"
    state = get_state()
    state.show = parse_ascii_file(fixture)
    # area "stage" = the color fixtures + dimmer
    state.area_map = AreaMap(areas=[Area(name="stage", channels=[1, 2, 3, 4, 5])])


async def test_list_capabilities() -> None:
    app = create_app()
    _seed_capability_show()
    r = _unwrap(await app.call_tool("list_capabilities", {}))
    by_num = {c["num"]: c for c in r["capabilities"]}
    assert by_num[1]["color_model"] == "none"      # dimmer
    assert by_num[2]["color_model"] == "rgb"       # RGB LED
    assert by_num[3]["color_model"] == "rgbw"      # RGBW mover
    assert by_num[3]["has_focus"] is True
    assert by_num[4]["color_model"] == "cmy"       # CMY mover
    assert by_num[5]["color_model"] == "hsi"       # HSI LED


async def test_fixtures_with_color() -> None:
    app = create_app()
    _seed_capability_show()
    r = _unwrap(await app.call_tool("fixtures_with", {"capability": "color"}))
    # all but the dimmer (ch 1) have color
    assert sorted(r["channels"]) == [2, 3, 4, 5]


async def test_fixtures_with_focus() -> None:
    app = create_app()
    _seed_capability_show()
    r = _unwrap(await app.call_tool("fixtures_with", {"capability": "focus"}))
    assert sorted(r["channels"]) == [3, 4]  # the two movers


async def test_fixtures_with_color_model() -> None:
    app = create_app()
    _seed_capability_show()
    r = _unwrap(await app.call_tool("fixtures_with", {"capability": "cmy"}))
    assert r["channels"] == [4]


async def test_fixtures_with_in_area() -> None:
    app = create_app()
    _seed_capability_show()
    # area "stage" = chans 1-5; color fixtures there = 2,3,4,5
    r = _unwrap(
        await app.call_tool("fixtures_with", {"capability": "color", "area": "stage"})
    )
    assert sorted(r["channels"]) == [2, 3, 4, 5]


async def test_list_capabilities_requires_show() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="load_show"):
        await app.call_tool("list_capabilities", {})


# --------------------------------------------------------------------- Phase 6: commands


async def _connect(app, fake_server) -> None:
    get_state().settings = get_state().settings.model_copy(
        update={"query_timeout": 0.5}
    )
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )


async def _last_newcmd(fake_server: FakeEosServer) -> str:
    """Wait briefly for the most recent command line to reach the fake
    server (delivery is async over the loopback socket). Matches both the
    plain and user-prefixed newcmd addresses."""
    import asyncio

    for _ in range(50):
        cmds = fake_server.newcmds()
        if cmds:
            return cmds[-1]
        await asyncio.sleep(0.01)
    raise AssertionError("no newcmd was sent")


async def test_connect_uses_dedicated_osc_user(fake_server: FakeEosServer) -> None:
    """connect_console rides the configured dedicated OSC user (default 2):
    command traffic must arrive user-prefixed so the MCP never types on the
    operator's command line."""
    app = create_app()
    await _connect(app, fake_server)
    try:
        await app.call_tool("raw_command", {"text": "Chan 1 At 10"})
        addrs = {m.address for m in fake_server.received}
        assert "/eos/user/2/newcmd" in addrs
        assert "/eos/newcmd" not in addrs
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_intensity_and_color(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "set_channels",
                {"channels": [10, 11, 12], "intensity": 80, "color": "#ff0000", "time": 3},
            )
        )
        assert r["channels"] == [10, 11, 12]
        assert r["color_huesat"] == [0.0, 100.0]
        # color is emitted as its own command, separate from intensity
        assert r["commands"] == [
            "Chan 10 Thru 12 At 80 Time 3 #",
            "Chan 10 Thru 12 Hue 0 Saturation 100 Time 3 #",
        ]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_discrete_category_timing(
    fake_server: FakeEosServer,
) -> None:
    """category_times/delays emit the discrete per-channel timing command
    (verified live: `Chan 11 Color Time 4 Delay 2 #`) AFTER the value sets,
    and the result is honest that it can't be read back over OSC."""
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "set_channels",
                {
                    "channels": [11],
                    "intensity": 80,
                    "category_times": {"color": 4},
                    "category_delays": {"color": 2},
                },
            )
        )
        assert r["commands"][-1] == "Chan 11 Color Time 4 Delay 2 #"
        assert any("not readable over OSC" in n for n in r["notes"])
        assert "Chan 11 Color Time 4 Delay 2 #" in fake_server.newcmds()
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_named_color(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("set_channels", {"channels": [5], "color": "warm"}))
        assert len(r["commands"]) == 1
        cmd = r["commands"][0]
        assert cmd.startswith("Chan 5 Hue ")
        assert "Saturation" in cmd
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_by_area(fake_server: FakeEosServer) -> None:
    from eos_mcp.eos_show import Channel, Palette, PatchPart, Show

    app = create_app()
    state = get_state()
    # seed a show with a focus palette "USR" so area resolution works
    state.show = Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (10, 11, 12)],
        palettes=[Palette(kind="fp", num=2, label="USR", channels=[10, 11, 12])],
    )
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "set_channels", {"area": "USR", "intensity": 60}
            )
        )
        assert r["channels"] == [10, 11, 12]
        assert r["commands"] == ["Chan 10 Thru 12 At 60 #"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_bad_color_lists_names(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="Known color names"):
            await app.call_tool(
                "set_channels", {"channels": [5], "color": "chartreusey"}
            )
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_requires_target(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="channels and/or"):
            await app.call_tool("set_channels", {"intensity": 50})
    finally:
        await app.call_tool("disconnect_console", {})


async def test_apply_palette_tool(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        await app.call_tool(
            "apply_palette", {"kind": "cp", "num": 1, "channels": [5, 10]}
        )
        assert await _last_newcmd(fake_server) == "Chan 5 + 10 Color_Palette 1 #"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_raw_command_adds_enter(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        await app.call_tool("raw_command", {"text": "Chan 1 At Full"})
        assert await _last_newcmd(fake_server) == "Chan 1 At Full #"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_sneak_tool_forms(fake_server: FakeEosServer) -> None:
    """sneak emits the live-verified command forms: targeted / timed / bare
    (all manual data)."""
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("sneak", {"channels": [10], "time": 3}))
        assert r["command"] == "Chan 10 Sneak 3 #"
        assert "Chan 10 Sneak 3 #" in fake_server.newcmds()

        r = _unwrap(await app.call_tool("sneak", {"channels": [1, 2, 3, 4]}))
        assert r["command"] == "Chan 1 Thru 4 Sneak #"

        r = _unwrap(await app.call_tool("sneak", {}))
        assert r["command"] == "Sneak #"
        assert r["channels"] == "all manual"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_record_sandbox_cue_record_only(fake_server: FakeEosServer) -> None:
    """record_only=true reaches the console as Record_Only (manual-only)."""
    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool("record_sandbox_cue", {"record_only": True})
        )
        assert r["record_only"] is True
        assert "Record_Only Cue 99 / 1 # #" in fake_server.newcmds()
    finally:
        await app.call_tool("disconnect_console", {})


async def test_set_channels_requires_connection() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="connect_console"):
        await app.call_tool("set_channels", {"channels": [1], "intensity": 50})


async def test_writes_disabled_blocks_set(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    state = get_state()
    state.settings = state.settings.model_copy(update={"allow_writes": False})
    try:
        with pytest.raises(ToolError, match="writes are disabled"):
            await app.call_tool("set_channels", {"channels": [1], "intensity": 50})
    finally:
        state.settings = state.settings.model_copy(update={"allow_writes": True})
        await app.call_tool("disconnect_console", {})


# --------------------------------------------------------------------- Phase 8: sandbox


async def test_record_and_list_sandbox_cue(fake_server: FakeEosServer) -> None:
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "record_sandbox_cue", {"label": "Sunset", "up": 5}
            )
        )
        assert r["sandbox_list"] == 99
        assert r["cue"] == 1.0
        cmds = await _all_newcmds_list(fake_server)
        assert "Record Cue 99 / 1 # #" in cmds
        assert "Cue 99 / 1 Label Sunset #" in cmds
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_sandbox_cue_tool(fake_server: FakeEosServer) -> None:
    """'Make that fade 1 second' edits the cue's TIME without re-recording."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])

    def idx_handler(_m):
        return [
            ("/eos/out/get/cue/99/22/0/list/0/31",
             [0, "u22", "Look", 1000, 0, -1, 0] + [0] * 24),
            ("/eos/out/get/cue/99/22/0/fx/list/0/2", [0, "u22"]),
            ("/eos/out/get/cue/99/22/0/links/list/0/2", [0, "u22"]),
            ("/eos/out/get/cue/99/22/0/actions/list/0/2", [0, "u22"]),
        ]

    fake_server.on("/eos/get/cue/99/index", idx_handler)
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("update_sandbox_cue", {"num": 22, "up": 1}))
        assert r["cue"]["up"] == 1.0
        cmds = await _all_newcmds_list(fake_server)
        assert "Cue 99 / 22 Time 1 #" in cmds
        assert not any(c.startswith("Record") for c in cmds)
    finally:
        await app.call_tool("disconnect_console", {})


async def test_fire_sandbox_cue_tool(fake_server: FakeEosServer) -> None:
    # fire plays at the CUE's recorded time via /eos/cue/<l>/<n>/fire
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])

    def idx_handler(_m):
        return [
            ("/eos/out/get/cue/99/2/0/list/0/31",
             [0, "u2", "Look", 1000, 0, -1, 0] + [0] * 24),
            ("/eos/out/get/cue/99/2/0/fx/list/0/2", [0, "u2"]),
            ("/eos/out/get/cue/99/2/0/links/list/0/2", [0, "u2"]),
            ("/eos/out/get/cue/99/2/0/actions/list/0/2", [0, "u2"]),
        ]

    fake_server.on("/eos/get/cue/99/index", idx_handler)
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("fire_sandbox_cue", {"num": 2}))
        assert r["command"] == "/eos/cue/99/2/fire"
        assert r["fired"] is True
    finally:
        await app.call_tool("disconnect_console", {})


async def test_clear_sandbox_requires_confirm(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="confirm=true"):
            await app.call_tool("clear_sandbox", {})
    finally:
        await app.call_tool("disconnect_console", {})


async def test_promote_sandbox_cues_tool(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "promote_sandbox_cues", {"mapping": {"1": [1, 80], "2": [1, 81]}}
            )
        )
        assert r["promoted"] == 2
        assert "Cue 99 / 1 Copy_To Cue 1 / 80 # #" in r["commands"]
        assert "Cue 99 / 2 Copy_To Cue 1 / 81 # #" in r["commands"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_sandbox_requires_connection() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="connect_console"):
        await app.call_tool("record_sandbox_cue", {"label": "x"})


async def _all_newcmds_list(fake_server: FakeEosServer) -> list[str]:
    import asyncio

    for _ in range(50):
        cmds = fake_server.newcmds()
        if cmds:
            return cmds
        await asyncio.sleep(0.01)
    return []


async def test_query_patch_tool(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/patch/7/1",
        lambda _msg: [
            (
                "/eos/out/get/patch/7/1/list/0/4",
                [0, "u7", "Mover", "Generic", "MAC", 200, 200, 0, ""]
                + [""] * 10
                + [1],
            ),
            (
                "/eos/out/get/patch/7/1/notes/list/1/4",
                [0, "u7", ""],
            ),
        ],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})

    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(await app.call_tool("query_patch", {"channel": 7, "part": 1}))
        assert r["found"] is True
        assert r["chan"] == 7
        assert r["part"] == 1
        assert r["model"] == "MAC"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_patch_fixture_tool(fake_server: FakeEosServer) -> None:
    # readback shows the fixture took
    fake_server.on(
        "/eos/get/patch/62/1",
        lambda _m: [
            ("/eos/out/get/patch/62/1/list/0/4",
             [0, "u62", "", "Martin", "Mac Aura Standard", 350, 350, 0, ""] + [""] * 10 + [1]),
            ("/eos/out/get/patch/62/1/notes/list/1/4", [0, "u62", ""]),
        ],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool(
                "patch_fixture",
                {"channels": [62], "manufacturer": "Martin",
                 "model": "Mac Aura Standard", "address": 350},
            )
        )
        # multi-word model is underscore-joined in the command
        assert "Chan 62 Type Martin Mac_Aura_Standard #" in r["commands"]
        assert "Chan 62 At 350 #" in r["commands"]
        assert r["ok"] is True
        assert r["channels"][0]["model"] == "Mac Aura Standard"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_patch_fixture_bad_name_reports_failure(fake_server: FakeEosServer) -> None:
    # A bad library name fails silently on the console: the readback replies
    # with the bare empty-slot message (verified live: an unpatched slot
    # answers `/eos/out/get/patch/<c>/<p>` with no args). -> ok False +
    # warnings list. (A readback with NO reply at all now raises instead of
    # masquerading as "unpatched".)
    fake_server.on(
        "/eos/get/patch/63/1",
        lambda _m: [("/eos/out/get/patch/63/1", [])],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.3})
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool(
                "patch_fixture",
                {"channels": [63], "manufacturer": "Nope", "model": "Not A Fixture"},
            )
        )
        assert r["ok"] is False
        assert r["warnings"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_query_patch_empty_slot_vs_timeout(fake_server: FakeEosServer) -> None:
    """found:false ONLY when the console replied empty; total silence raises
    (a lost reply must never read as 'unpatched')."""
    from mcp.server.fastmcp.exceptions import ToolError

    from eos_mcp.eos_show import ShowLoader as _SL

    # empty slot: bare address, no args (verified live on 3.3.8)
    fake_server.on(
        "/eos/get/patch/8500/1",
        lambda _m: [("/eos/out/get/patch/8500/1", [])],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    # keep the silent-read test fast
    orig_init = _SL.__init__

    def fast_init(self, client, *, per_index_timeout: float = 0.3) -> None:
        orig_init(self, client, per_index_timeout=per_index_timeout)

    _SL.__init__ = fast_init  # type: ignore[method-assign]
    try:
        await app.call_tool(
            "connect_console", {"host": fake_server.host, "port": fake_server.port}
        )
        r = _unwrap(await app.call_tool("query_patch", {"channel": 8500, "part": 1}))
        assert r["found"] is False
        # no route for chan 77 -> silence -> raises, never found:false
        with pytest.raises(ToolError, match="no reply"):
            await app.call_tool("query_patch", {"channel": 77, "part": 1})
    finally:
        _SL.__init__ = orig_init  # type: ignore[method-assign]
        await app.call_tool("disconnect_console", {})


async def test_patch_fixture_syncs_cached_show(fake_server: FakeEosServer) -> None:
    """Patching over a channel the cached show thinks is a dimmer must update
    the cache, so capability dispatch doesn't withhold color from a real LED."""
    from eos_mcp.eos_caps import channel_capabilities
    from eos_mcp.eos_show import Channel, PatchPart, Show

    fake_server.on(
        "/eos/get/patch/62/1",
        lambda _m: [
            ("/eos/out/get/patch/62/1/list/0/4",
             [0, "u62", "", "Martin", "Mac Aura Standard", 350, 350, 0, ""] + [""] * 10 + [1]),
            ("/eos/out/get/patch/62/1/notes/list/1/4", [0, "u62", ""]),
        ],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    # cached show believes chan 62 is a generic dimmer (no color)
    state.show = Show(
        channels=[Channel(num=62, parts=[PatchPart(chan=62, uid="old", model="")])]
    )
    assert channel_capabilities(state.show.channel(62)).has_color is False
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool(
                "patch_fixture",
                {"channels": [62], "manufacturer": "Martin",
                 "model": "Mac Aura Standard"},
            )
        )
        assert r["ok"] is True
        ch = state.show.channel(62)
        assert ch is not None
        assert ch.primary.model == "Mac Aura Standard"
        assert channel_capabilities(ch).has_color is True
    finally:
        await app.call_tool("disconnect_console", {})


async def test_unpatch_fixture_reads_back(fake_server: FakeEosServer) -> None:
    from eos_mcp.eos_show import Channel, PatchPart, Show

    # readback: slot now empty (bare reply); no active/chan -> level None
    fake_server.on(
        "/eos/get/patch/40/1",
        lambda _m: [("/eos/out/get/patch/40/1", [])],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    state.show = Show(
        channels=[Channel(num=40, parts=[PatchPart(chan=40, uid="x")])]
    )
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(await app.call_tool("unpatch_fixture", {"channels": [40]}))
        assert r["ok"] is True
        assert r["channels"] == [{"channel": 40, "cleared": True, "live_level": None}]
        assert state.show.channel(40) is None  # cache synced
        assert r["warnings"] == []
    finally:
        await app.call_tool("disconnect_console", {})


async def test_unpatch_fixture_warns_on_residual_level(fake_server: FakeEosServer) -> None:
    """The reported bug: unpatch clears the FIXTURE but leaves the LEVEL.
    The tool must surface the residual level (patch vs level are orthogonal)
    instead of leaving the skill confused."""
    from eos_mcp.eos_show import Channel, PatchPart, Show

    fake_server.on(
        "/eos/get/patch/62/1",
        lambda _m: [("/eos/out/get/patch/62/1", [])],  # fixture gone
    )

    def newcmd_handler(msg):
        cmd = str(list(msg.params)[0]) if msg.params else ""
        # the level read selects the channel -> stream a residual 75%
        if cmd == "Chan 62 #":
            return [("/eos/out/active/chan", ["62  [75] <unpatched>", 0])]
        return None  # default echo

    fake_server.on("/eos/newcmd", newcmd_handler)
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    state.show = Show(channels=[Channel(num=62, parts=[PatchPart(chan=62, uid="x")])])
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(await app.call_tool("unpatch_fixture", {"channels": [62]}))
        assert r["ok"] is True  # fixture DID clear
        assert r["channels"][0]["cleared"] is True
        assert r["channels"][0]["live_level"] == 75.0
        assert any("still holds a live level of 75" in w for w in r["warnings"])
        assert r["released_level"] is False
    finally:
        await app.call_tool("disconnect_console", {})


async def test_unpatch_fixture_release_level(fake_server: FakeEosServer) -> None:
    """release_level=true takes the channel to Out in the same step."""
    from eos_mcp.eos_show import Channel, PatchPart, Show

    fake_server.on(
        "/eos/get/patch/62/1",
        lambda _m: [("/eos/out/get/patch/62/1", [])],
    )
    app = create_app()
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.5})
    state.show = Show(channels=[Channel(num=62, parts=[PatchPart(chan=62, uid="x")])])
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool(
                "unpatch_fixture", {"channels": [62], "release_level": True}
            )
        )
        assert r["released_level"] is True
        cmds = await _all_newcmds_list(fake_server)
        assert "Chan 62 At Out #" in cmds
    finally:
        await app.call_tool("disconnect_console", {})


async def test_patch_fixture_requires_writes(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    state = get_state()
    state.settings = state.settings.model_copy(update={"allow_writes": False})
    try:
        with pytest.raises(ToolError, match="writes are disabled"):
            await app.call_tool(
                "patch_fixture",
                {"channels": [62], "manufacturer": "Martin", "model": "Mac Aura"},
            )
    finally:
        state.settings = state.settings.model_copy(update={"allow_writes": True})
        await app.call_tool("disconnect_console", {})


# --------------------------------------------------------------------- Phase 9: scene


async def test_create_scene_capability_aware(fake_server: FakeEosServer) -> None:
    """A scene layer over a dimmer + a color fixture: intensity lands on
    both, color only on the color-capable one, recorded as one sandbox cue."""
    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    app = create_app()
    _seed_capability_show()  # chans 1(dimmer) 2(rgb) 3(rgbw) 4(cmy) 5(hsi)
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_scene_in_sandbox",
                {
                    "layers": [
                        {"channels": [1, 2], "intensity": 90, "color": "red"}
                    ],
                    "label": "Sunset",
                    "up": 5,
                },
            )
        )
        assert r["sandbox_list"] == 99
        assert r["cue"] == 1.0
        assert r["cleared_first"] is True
        # dimmer (ch 1) can't do color -> a warning, and color command only
        # targets chan 2
        assert any("color skipped" in w for w in r["warnings"])
        cmds = r["commands"]
        assert "Go_To_Cue Out Time 0 #" in cmds  # blackout first
        assert "Chan 1 + 2 At 90 #" in cmds  # intensity on both
        assert "Chan 2 Hue 0 Saturation 100 #" in cmds  # color on ch2 only
        # the up=5 is the cue fade time, applied at Record (not a live set time)
        all_cmds = await _all_newcmds_list(fake_server)
        assert "Record Cue 99 / 1 # #" in all_cmds
        assert "Cue 99 / 1 Label Sunset #" in all_cmds
        assert any(c.startswith("Cue 99 / 1 Time 5") for c in all_cmds)
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_scene_multi_layer_by_area(fake_server: FakeEosServer) -> None:
    """Two layers targeting different areas resolve and apply in order."""
    from eos_mcp.eos_show import Channel, Palette, PatchPart, Show

    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    app = create_app()
    state = get_state()
    state.show = Show(
        channels=[
            Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))])
            for n in (10, 11, 20, 21)
        ],
        palettes=[
            Palette(kind="fp", num=1, label="DSC", channels=[10, 11]),
            Palette(kind="fp", num=2, label="USR", channels=[20, 21]),
        ],
    )
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_scene_in_sandbox",
                {
                    "layers": [
                        {"area": "DSC", "intensity": 100, "color": "warm"},
                        {"area": "USR", "intensity": 60, "color": "cool"},
                    ],
                    "label": "Two-Area",
                    "clear_first": False,
                },
            )
        )
        assert r["cleared_first"] is False
        assert "Go_To_Cue Out Time 0 #" not in r["commands"]
        layers = {layer_entry["area"]: layer_entry["channels"] for layer_entry in r["layers"]}
        assert layers["DSC"] == [10, 11]
        assert layers["USR"] == [20, 21]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_scene_requires_layers(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="at least one"):
            await app.call_tool(
                "create_scene_in_sandbox", {"layers": [], "label": "x"}
            )
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_scene_requires_connection() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="connect_console"):
        await app.call_tool(
            "create_scene_in_sandbox",
            {"layers": [{"channels": [1], "intensity": 50}], "label": "x"},
        )


# --------------------------------------------------------------------- effects


def _seed_show_with_effects() -> None:
    from eos_mcp.eos_show import Channel, Effect, Palette, PatchPart, Show

    state = get_state()
    state.show = Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (21, 22, 23)],
        palettes=[Palette(kind="fp", num=1, label="Cyc", channels=[21, 22, 23])],
        effects=[
            Effect(num=917, label="Rainbow RGB", fx_type="Linear", scale=100),
            Effect(num=901, label="Circle", fx_type="Focus", scale=25),
        ],
    )


async def test_list_effects_tool() -> None:
    app = create_app()
    _seed_show_with_effects()
    r = _unwrap(await app.call_tool("list_effects", {}))
    assert r["count"] == 2
    by_num = {e["num"]: e for e in r["effects"]}
    assert by_num[917]["label"] == "Rainbow RGB"
    assert by_num[917]["drives"] == "color"
    assert by_num[901]["drives"] == "focus"


async def test_apply_effect_tool(fake_server: FakeEosServer) -> None:
    app = create_app()
    _seed_show_with_effects()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "apply_effect",
                {"effect": 917, "channels": [21, 22, 23], "intensity": 100},
            )
        )
        assert r["effect"] == 917
        assert "Chan 21 Thru 23 Effect 917 #" in r["commands"]
        assert "Chan 21 Thru 23 At 100 #" in r["commands"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_effect_cue_tool(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    app = create_app()
    _seed_show_with_effects()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_effect_cue",
                {"effect": 917, "area": "Cyc", "label": "Rainbow", "up": 2},
            )
        )
        assert r["cue"] == 1.0
        assert r["channels"] == [21, 22, 23]
        assert "Go_To_Cue Out Time 0 #" in r["commands"]
        assert "Chan 21 Thru 23 Effect 917 #" in r["commands"]
        all_cmds = await _all_newcmds_list(fake_server)
        assert "Record Cue 99 / 1 # #" in all_cmds
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_effect_cue_warns_on_wrong_fixtures(fake_server: FakeEosServer) -> None:
    """A focus effect on non-movers (no pan/tilt) should warn."""
    from eos_mcp.eos_show import Channel, Effect, PatchPart, Show

    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    app = create_app()
    state = get_state()
    # plain dimmers — no focus capability
    state.show = Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (1, 2)],
        effects=[Effect(num=901, label="Circle", fx_type="Focus", scale=25)],
    )
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_effect_cue",
                {"effect": 901, "channels": [1, 2], "label": "Circle"},
            )
        )
        assert any("focus" in w for w in r["warnings"])
    finally:
        await app.call_tool("disconnect_console", {})


async def test_list_effects_requires_show() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="load_show"):
        await app.call_tool("list_effects", {})


async def test_create_effect_copy(fake_server: FakeEosServer) -> None:
    # verification query for the new effect 951
    fake_server.on(
        "/eos/get/fx/951",
        lambda _m: [
            ("/eos/out/get/fx/951/list/0/8",
             [0, "uid951", "My Rainbow", "Linear", "Immediate", "Immediate", "Infinite", 100])
        ],
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_effect", {"target": 951, "copy_from": 917, "label": "My Rainbow"}
            )
        )
        assert "Effect 917 Copy_To Effect 951 # #" in r["commands"]
        assert "Effect 951 Label My Rainbow #" in r["commands"]
        assert r["created"] is True
        assert r["effect"]["label"] == "My Rainbow"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_effect_typed(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/fx/952",
        lambda _m: [
            ("/eos/out/get/fx/952/list/0/8",
             [0, "uid952", "", "Absolute", "Immediate", "Immediate", "Infinite", 25])
        ],
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_effect", {"target": 952, "effect_type": "absolute"}
            )
        )
        assert "Effect 952 Type Absolute #" in r["commands"]
        assert r["effect"]["fx_type"] == "Absolute"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_effect_step_via_softkey(fake_server: FakeEosServer) -> None:
    """Step-based isn't a Type keyword — it's the {Step Based} softkey at the
    create prompt. The tool captures the softkey label and presses it."""
    def newcmd_handler(msg):
        txt = str(list(msg.params)[0]) if msg.params else ""
        if txt == "Effect 950 #":  # the create prompt -> Eos shows type softkeys
            return [("/eos/out/softkey/1", "StepBased")]
        return None

    fake_server.on("/eos/newcmd", newcmd_handler)
    fake_server.on(
        "/eos/get/fx/950",
        lambda _m: [
            ("/eos/out/get/fx/950/list/0/8",
             [0, "u950", "My Step", "StepBased", "Immediate", "Immediate", "Infinite", 100])
        ],
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "create_effect", {"target": 950, "effect_type": "step", "label": "My Step"}
            )
        )
        assert "Effect 950 #" in r["commands"]
        assert any("softkey" in c for c in r["commands"])
        assert r["effect"]["fx_type"] == "StepBased"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_edit_effect_tool(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/fx/950",
        lambda _m: [
            ("/eos/out/get/fx/950/list/0/8",
             [0, "uid950", "Slow Rainbow", "Linear", "Immediate", "Immediate", "Dur 10", 200])
        ],
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "edit_effect",
                {"effect": 950, "scale": 200, "duration": 10, "label": "Slow Rainbow",
                 "attributes": ["bounce"]},
            )
        )
        assert "Effect 950 Scale 200 #" in r["commands"]
        assert "Effect 950 Duration 10 #" in r["commands"]
        assert "Effect 950 Bounce #" in r["commands"]
        assert r["updated"]["scale"] == 200
    finally:
        await app.call_tool("disconnect_console", {})


async def test_edit_effect_parameters_and_actions(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/fx/950",
        lambda _m: [
            ("/eos/out/get/fx/950/list/0/8",
             [0, "u950", "X", "Linear", "Immediate", "Immediate", "Infinite", 100])
        ],
    )
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "edit_effect",
                {"effect": 950, "parameters": ["Pan", "Tilt"],
                 "actions": [{"Red": 100, "Green": 0, "Blue": 0},
                             {"Red": 0, "Green": 100, "Blue": 0}]},
            )
        )
        assert "Effect 950 Parameters Pan Tilt #" in r["commands"]
        assert "Effect 950 Action 1 Red 100 Green 0 Blue 0 #" in r["commands"]
        assert "Effect 950 Action 2 Red 0 Green 100 Blue 0 #" in r["commands"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_inspect_channels_detects_movement(fake_server: FakeEosServer) -> None:
    """The skill's eyes: inspect_channels reports live values + which params
    move. Fake the wheel stream on channel selection."""
    def newcmd(msg):
        txt = str(list(msg.params)[0]) if msg.params else ""
        if txt == "Chan 10 #":
            return [
                ("/eos/out/active/wheel/1", ["Intens  [80]", 1, 80.0]),
                ("/eos/out/active/wheel/2", ["Pan  [20]", 2, 20.0]),
                ("/eos/out/active/wheel/2", ["Pan  [60]", 2, 60.0]),  # pan moves
                ("/eos/out/active/wheel/3", ["Tilt  [50]", 2, 50.0]),  # tilt static
                ("/eos/out/color/hs", [30.0, 100.0]),
            ]
        return None

    fake_server.on("/eos/newcmd", newcmd)
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("inspect_channels", {"channels": [10], "settle": 0.6}))
        ch = r["channels"][0]
        assert ch["intensity"] == 80.0
        assert "Pan" in ch["moving"]
        assert "Tilt" not in ch["moving"]
        assert ch["params"]["Pan"]["span"] == 40.0
        assert ch["color_hs"] == {"hue": 30.0, "sat": 100.0}
    finally:
        await app.call_tool("disconnect_console", {})


async def test_inspect_channels_requires_connection() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="connect_console"):
        await app.call_tool("inspect_channels", {"channels": [10]})


async def test_edit_effect_passes_editor_commands(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "edit_effect",
                {"effect": 951, "editor_commands": ["Effect 951 Action 1 Red 100 #"]},
            )
        )
        assert "Effect 951 Action 1 Red 100 #" in r["commands"]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_edit_effect_nothing_to_do(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="nothing to edit"):
            await app.call_tool("edit_effect", {"effect": 950})
    finally:
        await app.call_tool("disconnect_console", {})


async def test_create_effect_needs_one_source(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await _connect(app, fake_server)
    try:
        with pytest.raises(ToolError, match="exactly one"):
            await app.call_tool("create_effect", {"target": 952})
        with pytest.raises(ToolError, match="exactly one"):
            await app.call_tool(
                "create_effect", {"target": 952, "copy_from": 917, "effect_type": "color"}
            )
    finally:
        await app.call_tool("disconnect_console", {})


# --------------------------------------------------------------------- subs/macros/params


async def test_set_channels_extra_params(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "set_channels",
                {"channels": [10], "intensity": 100,
                 "params": {"Shutter Strobe": 5, "Frost": 50}},
            )
        )
        cmd = r["commands"][0]
        assert "Shutter_Strobe 5" in cmd
        assert "Frost 50" in cmd
    finally:
        await app.call_tool("disconnect_console", {})


async def test_record_and_fire_sub(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("record_sub", {"num": 1, "label": "Front"}))
        # record and label are SEPARATE commands: the record carries the `# #`
        # overwrite confirm, and an inline Label would swallow the confirm `#`
        # as label text (verified live).
        assert r["commands"] == ["Record Sub 1 # #", "Sub 1 Label Front #"]
        f = _unwrap(await app.call_tool("fire_sub", {"num": 1, "level": 50}))
        assert f["command"] == "Sub 1 At 50 #"
        cmds = await _all_newcmds_list(fake_server)
        assert "Record Sub 1 # #" in cmds
        assert "Sub 1 Label Front #" in cmds
    finally:
        await app.call_tool("disconnect_console", {})


async def test_list_subs(fake_server: FakeEosServer) -> None:
    fake_server.on("/eos/get/sub/count", lambda _m: [("/eos/out/get/sub/count", 2)])

    def idx(msg):
        i = int(list(msg.params)[0])
        labels = {0: ("u1", "Front"), 1: ("u2", "Cyc")}
        uid, lbl = labels[i]
        return [(f"/eos/out/get/sub/{i + 1}/list/0/3", [i, uid, lbl])]

    fake_server.on("/eos/get/sub/index", idx)
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("list_subs", {}))
        assert r["count"] == 2
        assert {s["label"] for s in r["subs"]} == {"Front", "Cyc"}
    finally:
        await app.call_tool("disconnect_console", {})


async def test_fire_macro(fake_server: FakeEosServer) -> None:
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(await app.call_tool("fire_macro", {"num": 901}))
        assert r["command"] == "Macro 901 #"
    finally:
        await app.call_tool("disconnect_console", {})


# --------------------------------------------------------------------- presets


def _preset_index_route(fake_server: FakeEosServer, num: int, label: str, chans: str) -> None:
    fake_server.on(
        f"/eos/get/preset/{num}",
        lambda _m: [
            (f"/eos/out/get/preset/{num}/list/0/6", [0, f"u{num}", label, False, False, 0]),
            (f"/eos/out/get/preset/{num}/channels/list/0/3", [0, f"u{num}", chans]),
            (f"/eos/out/get/preset/{num}/byType/list/0/2", [0, f"u{num}"]),
            (f"/eos/out/get/preset/{num}/fx/list/0/2", [0, f"u{num}"]),
        ],
    )


async def test_record_preset_tool(fake_server: FakeEosServer) -> None:
    """record_preset uses Record_Only + the # # overwrite confirm, labels
    separately, and reads the preset back to confirm."""
    from eos_mcp.eos_show import Show

    _preset_index_route(fake_server, 6, "Base Wash", "10-12")
    app = create_app()
    get_state().show = Show()  # a show is loaded; presets upsert into it
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool(
                "record_preset", {"num": 6, "label": "Base Wash"}
            )
        )
        assert r["recorded"] is True
        assert r["detail"]["label"] == "Base Wash"
        assert r["commands"] == ["Record_Only Preset 6 # #", "Preset 6 Label Base Wash #"]
        # cached show updated so list_presets reflects it
        ls = _unwrap(await app.call_tool("list_presets", {}))
        assert any(p["num"] == 6.0 and p["label"] == "Base Wash" for p in ls["presets"])
    finally:
        await app.call_tool("disconnect_console", {})


async def test_record_preset_full_record(fake_server: FakeEosServer) -> None:
    _preset_index_route(fake_server, 7, "Full", "1")
    app = create_app()
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool("record_preset", {"num": 7, "record_only": False})
        )
        assert r["commands"][0] == "Record Preset 7 # #"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_apply_preset_tool(fake_server: FakeEosServer) -> None:
    from eos_mcp.eos_show import Channel, PatchPart, Show

    app = create_app()
    state = get_state()
    state.show = Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (10, 11)]
    )
    await _connect(app, fake_server)
    try:
        r = _unwrap(
            await app.call_tool("apply_preset", {"num": 6, "channels": [10, 11]})
        )
        assert r["command"] == "Chan 10 + 11 Preset 6 #"
        assert r["preset"] == 6
    finally:
        await app.call_tool("disconnect_console", {})


async def test_list_presets_requires_show() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    with pytest.raises(ToolError, match="load_show"):
        await app.call_tool("list_presets", {})


async def test_scene_prompts_registered() -> None:
    app = create_app()
    prompts = await app.list_prompts()
    names = {p.name for p in prompts}
    assert {"build_scene", "cue_review"}.issubset(names)


async def test_build_scene_prompt_renders_request() -> None:
    app = create_app()
    result = await app.get_prompt("build_scene", {"request": "sunset in E3"})
    text = " ".join(
        m.content.text for m in result.messages if hasattr(m.content, "text")
    )
    assert "sunset in E3" in text
    assert "create_scene_in_sandbox" in text


async def test_cue_review_prompt_mentions_promote_gate() -> None:
    app = create_app()
    result = await app.get_prompt("cue_review", {})
    text = " ".join(
        m.content.text for m in result.messages if hasattr(m.content, "text")
    )
    assert "promote_sandbox_cues" in text


# --------------------------------------------------------------------- helpers


def _unwrap(result: object) -> dict:
    """call_tool may return either a dict (structured output) or a sequence
    of ContentBlock. Normalize to a dict for assertions.
    """
    if isinstance(result, dict):
        return result
    if isinstance(result, tuple) and len(result) == 2:
        # Recent FastMCP versions return (content_blocks, structured_payload).
        _content, structured = result
        if isinstance(structured, dict):
            return structured
    if isinstance(result, list) and result:
        first = result[0]
        text = getattr(first, "text", None)
        if text:
            import json
            return json.loads(text)
    raise AssertionError(f"unexpected call_tool result type: {type(result)!r}: {result!r}")


# ----------------------------------------------------- update_cue (Phase 17)


async def test_update_cue_track_and_trace_use_keywords(fake_server: FakeEosServer) -> None:
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(
            await app.call_tool("update_cue", {"num": 5, "scope": "track", "list_num": 1})
        )
        assert r["scope"] == "track" and r["cue_list"] == 1 and r["sandbox"] is False
        assert "Update Cue 1 / 5 Track #" in fake_server.newcmds()
        _unwrap(
            await app.call_tool("update_cue", {"num": 5, "scope": "trace", "list_num": 1})
        )
        assert "Update Cue 1 / 5 Trace #" in fake_server.newcmds()
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_cue_defaults_to_sandbox_list(fake_server: FakeEosServer) -> None:
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        r = _unwrap(await app.call_tool("update_cue", {"num": 2, "scope": "track"}))
        assert r["sandbox"] is True and r["cue_list"] == 99
        assert "Update Cue 99 / 2 Track #" in fake_server.newcmds()
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_cue_cue_only_uses_the_cueonly_key(fake_server: FakeEosServer) -> None:
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    client = get_state().client
    assert client is not None
    keyaddr = client.key_address("cueonly")
    # the cueonly key is console-bound, so the tool reads /eos/out/cmd — simulate
    # the console appending "CueOnly" to the command line on the key press
    fake_server.on(keyaddr, lambda _m: [("/eos/out/cmd", ["LIVE: Update Cue 1 / 5 CueOnly", 0])])
    try:
        r = _unwrap(
            await app.call_tool(
                "update_cue", {"num": 5, "scope": "cue_only", "list_num": 1}
            )
        )
        assert r["scope"] == "cue_only"
        # partial command (no terminator), then the cueonly key, then Enter
        assert "Update Cue 1 / 5 " in fake_server.newcmds()
        addrs = [m.address for m in fake_server.received]
        assert keyaddr in addrs
        assert client.key_address("enter") in addrs
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_cue_cue_only_aborts_if_key_did_not_register(
    fake_server: FakeEosServer,
) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    client = get_state().client
    assert client is not None
    # No route for the cueonly key -> the echo never shows "CueOnly" -> abort,
    # and crucially Enter is NEVER pressed (no silent track-update committed).
    try:
        with pytest.raises(ToolError, match="cueonly"):
            await app.call_tool(
                "update_cue", {"num": 5, "scope": "cue_only", "list_num": 1}
            )
        assert client.key_address("enter") not in [m.address for m in fake_server.received]
    finally:
        await app.call_tool("disconnect_console", {})


async def test_update_cue_rejects_unknown_scope(fake_server: FakeEosServer) -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake_server.host, "port": fake_server.port}
    )
    try:
        with pytest.raises(ToolError, match="scope"):
            await app.call_tool("update_cue", {"num": 5, "scope": "sideways"})
    finally:
        await app.call_tool("disconnect_console", {})

