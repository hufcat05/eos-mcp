"""Venue config in the AreaMap schema — task #2 of the live-test backlog.

The venue's spatial frame (form, plan orientation, edges, vantages) is
per-venue DATA carried by the map file. Two requirements drove this:
directional language is undefined outside a proscenium until the map
declares a frame, and YAML comments — where these facts used to live —
do not survive update_area_map rewrites. Structured fields must.
"""

from __future__ import annotations

import pytest
import yaml
from pydantic import ValidationError

from eos_mcp.eos_spatial import (
    AreaMap,
    Vantage,
    VenueConfig,
    load_area_map,
    parse_area_map,
)

ROUND_MAP_YAML = """
version: 1
venue_config:
  form: round
  orientation: "top of plan = the north wall"
  plan_edges:
    top: north wall
    bottom: south wall
    left: west entrance
    right: east entrance
  vantages:
    - name: booth
      looks_toward: bottom
areas:
  - name: Center
    channels: [1, 2]
  - name: North Wedge
    channels: [3]
"""


# ------------------------------------------------------------------ model


def test_parse_round_venue_config():
    amap = parse_area_map(ROUND_MAP_YAML)
    vc = amap.venue_config
    assert vc is not None
    assert vc.form == "round"
    assert vc.plan_edges["top"] == "north wall"
    assert vc.vantages[0].name == "booth"
    assert vc.vantages[0].looks_toward == "bottom"


def test_map_without_venue_config_stays_valid():
    amap = parse_area_map("version: 1\nareas:\n  - name: DSC\n    channels: [1]\n")
    assert amap.venue_config is None
    assert amap.find("DSC") is not None


def test_form_is_validated():
    with pytest.raises(ValidationError):
        VenueConfig(form="arena")
    # case/whitespace normalized, empty allowed
    assert VenueConfig(form=" Round ").form == "round"
    assert VenueConfig().form == ""


def test_plan_edges_keys_validated():
    with pytest.raises(ValidationError):
        VenueConfig(plan_edges={"north": "wall"})  # must be top/bottom/left/right
    ok = VenueConfig(plan_edges={"top": "back wall"})
    assert ok.plan_edges == {"top": "back wall"}


def test_vantage_edge_validated():
    with pytest.raises(ValidationError):
        Vantage(name="booth", looks_toward="upstage")
    assert Vantage(name="booth").looks_toward == ""


def test_summary_is_plain_language():
    vc = parse_area_map(ROUND_MAP_YAML).venue_config
    s = vc.summary()
    assert "in the round" in s
    assert "north wall" in s


# ------------------------------------------------------------------ round-trip


def test_yaml_round_trip_preserves_venue_config(tmp_path):
    amap = parse_area_map(ROUND_MAP_YAML)
    p = tmp_path / "map.yaml"
    p.write_text(
        yaml.safe_dump(
            amap.model_dump(exclude_none=True, exclude_defaults=False),
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    again = load_area_map(p)
    assert again.venue_config == amap.venue_config


def test_round_trip_without_venue_config_adds_nothing(tmp_path):
    amap = AreaMap.model_validate({"areas": [{"name": "DSC"}]})
    dumped = amap.model_dump(exclude_none=True)
    assert "venue_config" not in dumped
