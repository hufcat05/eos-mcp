"""Magic sheet XML -> area-map geometry (task #3).

Two layers:

- Pure-geometry tests on `build_geometry` use synthetic `SheetShape`
  lists — that's OUR dataclass, math-only, no console artifact involved,
  so crafting is legitimate here.
- XML-parsing + end-to-end tests replay the CAPTURED Nomad export
  (`tests/fixtures/magic_sheet_nomad_capture.xml`). Per the
  fixtures-are-captured rule they SKIP loudly until that capture lands
  (backlog task: draw + export per docs/manual-tests/magic-sheet-import.md
  step 2). The importer itself is live-validated against a real venue
  export (26 areas, matching the hand-curated original) — that data stays
  out of the repo by owner directive.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from eos_mcp.eos_magic_sheet import (
    SheetShape,
    build_geometry,
    group_to_area_from_map,
    parse_magic_sheet_xml,
)
from eos_mcp.eos_spatial import Area, AreaMap

CAPTURE = Path(__file__).parent / "fixtures" / "magic_sheet_nomad_capture.xml"

needs_capture = pytest.mark.skipif(
    not CAPTURE.is_file(),
    reason=(
        "captured Nomad magic-sheet export not yet present — see "
        "docs/manual-tests/magic-sheet-import.md step 2 (backlog task)"
    ),
)


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


MAPPING = {95.0: "Front", 96.0: "Back", 98.0: "Ring"}


# ------------------------------------------------------------- pure geometry


def test_largest_shape_wins_and_chip_is_ignored():
    shapes = [
        SheetShape(95, _rect(0, 60, 100, 90)),   # the real front band
        SheetShape(95, _rect(95, 95, 97, 97)),   # tiny decoy legend chip
        SheetShape(96, _rect(0, 0, 100, 30)),
    ]
    geo = build_geometry(shapes, MAPPING)
    assert set(geo.areas) == {"Front", "Back"}
    # the front polygon is the big band, not the chip: its bbox spans wide
    bx = geo.areas["Front"]["bbox"]
    assert bx[2] - bx[0] > 0.5
    assert geo.areas["Front"]["n_shapes"] == 2


def test_group_whose_only_shape_is_a_chip_warns_and_skips():
    shapes = [
        SheetShape(95, _rect(0, 60, 100, 90)),
        SheetShape(96, _rect(95, 95, 96, 96)),  # only a chip
    ]
    geo = build_geometry(shapes, MAPPING)
    assert "Back" not in geo.areas
    assert any("legend-chip" in w and "Back" in w for w in geo.warnings)


def test_decimal_subgroup_attaches_to_parent_area():
    shapes = [
        SheetShape(98, _rect(0, 30, 100, 60)),
        SheetShape(98.1, _rect(0, 30, 20, 60)),
    ]
    geo = build_geometry(shapes, MAPPING)
    assert "Ring" in geo.areas
    seg = geo.subsegments["98.1"]
    assert seg["parent_area"] == "Ring"
    # sub-segment sits at the left end of the ring band
    assert seg["center"][0] < 0.3


def test_unreferenced_group_warns():
    shapes = [SheetShape(42, _rect(0, 0, 10, 10))]
    geo = build_geometry(shapes, {})
    assert not geo.areas
    assert any("no area references it" in w for w in geo.warnings)


def test_vertical_ordering_survives_normalization():
    """Top-of-sheet stays 0 — the frame venue_config.plan_edges describes."""
    shapes = [
        SheetShape(96, _rect(0, 0, 100, 30)),    # back: top third
        SheetShape(98, _rect(0, 35, 100, 65)),   # ring: middle
        SheetShape(95, _rect(0, 70, 100, 100)),  # front: bottom
    ]
    geo = build_geometry(shapes, MAPPING)
    ys = {name: g["center"][1] for name, g in geo.areas.items()}
    assert ys["Back"] < ys["Ring"] < ys["Front"]


def test_group_to_area_from_map_uses_group_references():
    amap = AreaMap(
        areas=[
            Area(name="Front", groups=[95]),
            Area(name="Ring", groups=[98, 98.1]),
            Area(name="NoGroups", channels=[1]),
        ]
    )
    mapping = group_to_area_from_map(amap)
    assert mapping == {95.0: "Front", 98.0: "Ring", 98.1: "Ring"}


# ------------------------------------------------- captured-export replay


@needs_capture
def test_captured_export_parses_group_shapes():
    shapes, target_types = parse_magic_sheet_xml(CAPTURE)
    gids = {s.group for s in shapes}
    assert {95.0, 96.0, 98.0, 98.1} <= gids
    assert target_types.get("3", 0) >= 5  # five drawn group targets


@needs_capture
def test_captured_export_builds_expected_geometry():
    shapes, _ = parse_magic_sheet_xml(CAPTURE)
    geo = build_geometry(shapes, MAPPING)
    # three bands got geometry; the decoy chip did not displace the front
    assert set(geo.areas) == {"Front", "Back", "Ring"}
    ys = {name: g["center"][1] for name, g in geo.areas.items()}
    assert ys["Back"] < ys["Ring"] < ys["Front"]
    # the sub-segment attaches to the ring, at its left end
    seg = geo.subsegments["98.1"]
    assert seg["parent_area"] == "Ring"
    assert seg["center"][0] < 0.5
