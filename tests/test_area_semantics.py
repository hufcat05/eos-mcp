"""Area tags + programming contexts — the semantic layer (task #11).

Born from the clean-room wave experiment: unlabeled semantics produce
confident wrong guesses (a context-free agent excluded a venue's LED
strips as "scenery"). Tags say what areas are FOR; contexts say WHEN they
participate in broad selections; explicit naming always wins; nothing is
silent.
"""

from __future__ import annotations

import pytest
import yaml
from pydantic import ValidationError

from eos_mcp.eos_spatial import (
    Area,
    AreaMap,
    ContextRule,
    VenueConfig,
    parse_area_map,
)

ROUND_MAP = {
    "version": 1,
    "venue_config": {
        "form": "round",
        "plan_edges": {"top": "north wall"},
        "contexts": {
            "show": {"exclude_tags": ["house", "architectural"]},
            "intermission": {"include_all": True},
            "curated": {"include_tags": ["performance"], "include_untagged": False},
        },
        "default_context": "show",
    },
    "areas": [
        {"name": "Center", "channels": [1]},
        {"name": "Ring", "channels": [2], "tags": ["performance"]},
        {"name": "House", "channels": [3], "tags": ["house"]},
        {"name": "Lobby Glow", "channels": [4], "tags": ["architectural"]},
    ],
}


def _map() -> AreaMap:
    return AreaMap.model_validate(ROUND_MAP)


# ------------------------------------------------------------------ model


def test_context_rules_decide_participation():
    amap = _map()
    cases = [
        # (area, context, included?)
        ("Center", "show", True),        # untagged participates
        ("Ring", "show", True),          # performance not excluded
        ("House", "show", False),        # excluded by tag
        ("Lobby Glow", "show", False),
        ("House", "intermission", True),  # include_all
        ("Ring", "curated", True),        # include_tags hit
        ("Center", "curated", False),     # untagged excluded when opted out
        ("House", "curated", False),
    ]
    for name, ctx, expect in cases:
        area = amap.find(name)
        included, reason = amap.area_in_context(area, ctx)
        assert included is expect, f"{name} in {ctx}: {reason}"
        assert reason  # every decision carries a plain-language reason


def test_unknown_or_absent_context_means_no_scoping():
    amap = _map()
    house = amap.find("House")
    assert amap.area_in_context(house, "nonexistent")[0] is True
    bare = AreaMap(areas=[Area(name="X", tags=["house"])])
    assert bare.area_in_context(bare.find("X"), "show")[0] is True


def test_default_context_must_be_declared():
    with pytest.raises(ValidationError):
        VenueConfig(contexts={"show": ContextRule()}, default_context="gala")
    ok = VenueConfig(contexts={"show": ContextRule()}, default_context="show")
    assert ok.default_context == "show"


def test_tags_and_geometry_source_round_trip(tmp_path):
    amap = _map()
    amap.find("Ring").geometry_source = "described"
    p = tmp_path / "m.yaml"
    p.write_text(
        yaml.safe_dump(amap.model_dump(exclude_none=True), sort_keys=False),
        encoding="utf-8",
    )
    again = parse_area_map(p.read_text(encoding="utf-8"))
    assert again.find("Ring").tags == ["performance"]
    assert again.find("Ring").geometry_source == "described"
    assert again.venue_config.contexts["show"].exclude_tags == [
        "house", "architectural"
    ]


# ------------------------------------------------------------------ server


def _unwrap(res):
    if isinstance(res, tuple):
        return res[1]
    return res


@pytest.fixture()
def app_with_map(tmp_path):
    from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

    reset_state_for_tests()
    p = tmp_path / "map.yaml"
    p.write_text(yaml.safe_dump(ROUND_MAP, sort_keys=False), encoding="utf-8")
    app = create_app()
    return app, get_state(), p


async def test_default_context_activates_on_load(app_with_map):
    app, state, p = app_with_map
    r = _unwrap(await app.call_tool("load_area_map", {"path": str(p)}))
    assert r["active_context"] == "show"
    areas = _unwrap(await app.call_tool("list_areas", {}))
    by_name = {a["name"]: a for a in areas["areas"]}
    assert by_name["House"]["in_context"] is False
    assert "context_note" in by_name["House"]
    assert by_name["Ring"]["in_context"] is True


async def test_set_context_switch_and_clear(app_with_map):
    app, state, p = app_with_map
    _unwrap(await app.call_tool("load_area_map", {"path": str(p)}))
    r = _unwrap(
        await app.call_tool("set_programming_context", {"context": "intermission"})
    )
    assert r["excluded_from_broad_selections"] == []
    with pytest.raises(Exception, match="not declared"):
        await app.call_tool("set_programming_context", {"context": "gala"})
    r2 = _unwrap(await app.call_tool("set_programming_context", {"context": ""}))
    assert r2["active_context"] is None


async def test_resolve_area_annotates_out_of_context(app_with_map):
    app, state, p = app_with_map
    _unwrap(await app.call_tool("load_area_map", {"path": str(p)}))
    r = _unwrap(await app.call_tool("resolve_area", {"area": "House"}))
    # explicit naming WORKS — channels come back — but carries the note
    assert r["channels"] == [3]
    assert any("outside the active 'show' context" in w for w in r["warnings"])
    r2 = _unwrap(await app.call_tool("resolve_area", {"area": "Ring"}))
    assert "warnings" not in r2


async def test_update_area_map_sets_tags_aliases_and_coarse_geometry(app_with_map):
    app, state, p = app_with_map
    _unwrap(await app.call_tool("load_area_map", {"path": str(p)}))
    r = _unwrap(
        await app.call_tool(
            "update_area_map",
            {
                "area": "Center",
                "add_tags": ["performance"],
                "add_aliases": ["middle"],
                "center": [0.5, 0.5],
            },
        )
    )
    assert r["tags"] == ["performance"]
    assert r["aliases"] == ["middle"]
    assert r["bbox"] == [0.42, 0.42, 0.58, 0.58]
    assert r["geometry_source"] == "described"
    # persisted: reload from disk shows the same
    on_disk = yaml.safe_load(p.read_text(encoding="utf-8"))
    center = next(a for a in on_disk["areas"] if a["name"] == "Center")
    assert center["tags"] == ["performance"]
    assert center["geometry_source"] == "described"
    # remove works too
    r2 = _unwrap(
        await app.call_tool(
            "update_area_map", {"area": "Center", "remove_tags": ["performance"]}
        )
    )
    assert r2["tags"] == []


async def test_update_venue_config_merges_and_persists(app_with_map):
    app, state, p = app_with_map
    _unwrap(await app.call_tool("load_area_map", {"path": str(p)}))
    r = _unwrap(
        await app.call_tool(
            "update_venue_config",
            {
                "orientation": "top of plan = the north wall",
                "contexts": {"preshow": {"include_all": True}},
            },
        )
    )
    assert "north wall" in r["summary"]
    on_disk = yaml.safe_load(p.read_text(encoding="utf-8"))
    vc = on_disk["venue_config"]
    assert vc["orientation"] == "top of plan = the north wall"
    # merge: new context added, existing ones intact
    assert set(vc["contexts"]) == {"show", "intermission", "curated", "preshow"}
    assert vc["form"] == "round"  # untouched field survived
