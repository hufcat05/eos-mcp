"""Unit tests for `eos_mcp.eos_spatial` — area map model, loader, resolver."""

from __future__ import annotations

from pathlib import Path

import pytest

from eos_mcp.eos_show import Channel, Group, PatchPart, Show
from eos_mcp.eos_spatial import Area, AreaMap, load_area_map, parse_area_map

CONFIG = Path(__file__).parent.parent / "config"


def _show() -> Show:
    return Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (1, 2, 3, 4, 5, 10, 11, 12, 20)],
        groups=[
            Group(num=5, label="Movers", channels=[10, 11, 12]),
            Group(num=9, label="Mixed", channels=[1, 5, 10, 20]),
        ],
    )


# --------------------------------------------------------------------- Area model


def test_area_name_trimmed() -> None:
    a = Area(name="  DSL  ")
    assert a.name == "DSL"


def test_area_empty_name_rejected() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        Area(name="   ")


def test_area_matches_name_and_alias() -> None:
    a = Area(name="E3", aliases=["Area 3", "apron-left"])
    assert a.matches("e3")
    assert a.matches("E3")
    assert a.matches(" area 3 ")
    assert a.matches("APRON-LEFT")
    assert not a.matches("E4")


# --------------------------------------------------------------------- find / names


def test_find_by_name_and_alias() -> None:
    amap = AreaMap(
        areas=[
            Area(name="DSL", aliases=["down left"], channels=[1, 2]),
            Area(name="DSC", channels=[5]),
        ]
    )
    assert amap.find("dsl") is not None
    assert amap.find("down left").name == "DSL"
    assert amap.find("nope") is None
    assert amap.area_names() == ["DSL", "DSC"]


# --------------------------------------------------------------------- channels_in


def test_channels_in_explicit_only() -> None:
    amap = AreaMap(areas=[Area(name="DSL", channels=[2, 1, 2])])
    assert amap.channels_in("DSL") == [1, 2]  # sorted + deduped


def test_channels_in_with_group_expansion() -> None:
    amap = AreaMap(areas=[Area(name="USR", groups=[5])])
    assert amap.channels_in("USR", _show()) == [10, 11, 12]


def test_channels_in_explicit_plus_group() -> None:
    amap = AreaMap(areas=[Area(name="E3", channels=[3], groups=[9])])
    # group 9 = {1,5,10,20}, plus explicit 3
    assert amap.channels_in("E3", _show()) == [1, 3, 5, 10, 20]


def test_channels_in_group_skipped_without_show() -> None:
    amap = AreaMap(areas=[Area(name="USR", channels=[99], groups=[5])])
    # no show -> groups skipped, only explicit channel
    assert amap.channels_in("USR") == [99]


def test_channels_in_unknown_area_raises() -> None:
    amap = AreaMap(areas=[Area(name="DSL", channels=[1])])
    with pytest.raises(KeyError, match="unknown area"):
        amap.channels_in("nope")


def test_channels_in_unknown_group_ignored() -> None:
    amap = AreaMap(areas=[Area(name="X", groups=[404])])
    assert amap.channels_in("X", _show()) == []


# --------------------------------------------------------------------- areas_for_channel


def test_areas_for_channel() -> None:
    amap = AreaMap(
        areas=[
            Area(name="DSL", channels=[1, 2]),
            Area(name="E3", channels=[1], groups=[9]),
            Area(name="USR", groups=[5]),
        ]
    )
    show = _show()
    assert sorted(amap.areas_for_channel(1, show)) == ["DSL", "E3"]
    assert amap.areas_for_channel(11, show) == ["USR"]
    assert amap.areas_for_channel(99, show) == []


# --------------------------------------------------------------------- parse / load


def test_parse_area_map_yaml() -> None:
    text = """
version: 1
units: feet
areas:
  - name: DSL
    channels: [1, 2]
  - name: USR
    groups: [5]
"""
    amap = parse_area_map(text)
    assert amap.version == 1
    assert amap.units == "feet"
    assert amap.area_names() == ["DSL", "USR"]


def test_parse_area_map_json() -> None:
    text = '{"areas": [{"name": "DSC", "channels": [5]}]}'
    amap = parse_area_map(text, fmt="json")
    assert amap.find("DSC").channels == [5]


def test_parse_empty_yaml() -> None:
    amap = parse_area_map("")
    assert amap.areas == []


def test_load_example_yaml_validates() -> None:
    """The shipped example must load and resolve cleanly against the rig."""
    amap = load_area_map(CONFIG / "area_map.example.yaml")
    assert "DSL" in amap.area_names()
    assert "DSC" in amap.area_names()
    assert "Cyc" in amap.area_names()
    # USR references group 5 (movers)
    usr = amap.find("USR")
    assert usr is not None
    assert usr.groups == [5]
    # resolves with the show (movers 10-13 in this rig)
    assert amap.channels_in("USR", _show()) == [10, 11, 12]


def test_autoload_resolves_default_path() -> None:
    """config.resolve_area_map_path finds the bundled example."""
    from eos_mcp.config import EosSettings

    s = EosSettings(area_map_path=None)
    path = s.resolve_area_map_path()
    assert path is not None
    assert path.name == "area_map.example.yaml"
    assert path.is_file()


def test_autoload_area_map_loads_state() -> None:
    from eos_mcp.mcp_server import autoload_area_map, get_state, reset_state_for_tests

    reset_state_for_tests()
    autoload_area_map()
    state = get_state()
    assert state.area_map is not None
    assert "USR" in state.area_map.area_names()
    reset_state_for_tests()


def test_load_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_area_map(CONFIG / "does_not_exist.yaml")


def test_geometry_fields_optional_and_stored() -> None:
    a = Area(name="X", bbox=[0.0, 0.0, 1.0, 1.0], polygon=[[0, 0], [1, 0], [1, 1]])
    assert a.bbox == [0.0, 0.0, 1.0, 1.0]
    assert a.polygon[2] == [1.0, 1.0]
