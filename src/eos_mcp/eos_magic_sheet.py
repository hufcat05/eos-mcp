"""Magic sheet XML export → area-map geometry.

The console's magic-sheet GET family serves only count/uid/label over OSC
(probed live), and item placement has no command-line form found yet —
but the sheet's XML export carries every drawn item with its target and
shape. When a venue's sheet draws the stage to scale, that geometry can
seed the area map's `polygon`/`bbox` fields.

Mapping is venue-agnostic by construction: sheet items are matched to
areas through the AREA MAP'S OWN group references (an item targeting
group 6 belongs to whichever area lists group 6), never a hardcoded
table. Decimal sub-groups (6.1) whose integer parent maps to an area are
collected as that area's sub-segments.

Format facts (verified against a real console export):
- UTF-16 ETC XML; ITEM elements with TARGETTYPE=3 are group targets.
- Shapes carry POSX/POSY/ROT on the item and RECT/POLY in ITEMDATA
  (Qt convention: y grows downward, positive rotation clockwise).
- Several shapes can target one group (stage zone + legend chip + label
  text): the real stage zone is the LARGEST by area, and a group whose
  best shape is still tiny is a legend/sidebar chip, not geometry.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .eos_spatial import AreaMap

# A group whose BEST shape is smaller than this fraction of the sheet's
# bounding square is a legend/sidebar chip, not a stage zone.
MIN_AREA_FRAC = 0.002

GROUP_TARGET_TYPE = "3"  # observed: TARGETTYPE=3 == console group

Point = tuple[float, float]


@dataclass
class SheetShape:
    """One drawn item targeting a group, as a polygon in sheet coords."""

    group: float
    polygon: list[Point]


@dataclass
class SheetGeometry:
    """The importable result: per-area geometry + sub-segments + honesty."""

    areas: dict[str, dict] = field(default_factory=dict)
    subsegments: dict[str, dict] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    target_types: dict[str, int] = field(default_factory=dict)


def _rot(x: float, y: float, deg: float) -> Point:
    """Qt convention: y grows downward, positive angle rotates clockwise."""
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (x * c - y * s, x * s + y * c)


def _item_polygon(item: ET.Element) -> list[Point] | None:
    data = item.find("ITEMDATA")
    if data is None:
        return None
    rect = data.find("RECT")
    if rect is None:
        return None
    rx, ry = float(rect.get("X", 0)), float(rect.get("Y", 0))
    w, h = float(rect.get("W", 0)), float(rect.get("H", 0))
    poly = data.find("POLY")
    if poly is not None:
        pts = [
            (rx + float(p.get("X", 0)) * w, ry + float(p.get("Y", 0)) * h)
            for p in poly.findall("POINT")
        ]
    else:  # ellipse / plain rect: bounding corners
        pts = [(rx, ry), (rx + w, ry), (rx + w, ry + h), (rx, ry + h)]
    posx = float(item.get("POSX", 0))
    posy = float(item.get("POSY", 0))
    rot = float(item.get("ROT", 0))
    return [
        (posx + xr, posy + yr) for xr, yr in (_rot(x, y, rot) for x, y in pts)
    ]


def _shoelace(pg: list[Point]) -> float:
    n = len(pg)
    return abs(
        sum(
            pg[i][0] * pg[(i + 1) % n][1] - pg[(i + 1) % n][0] * pg[i][1]
            for i in range(n)
        )
    ) / 2


def parse_magic_sheet_xml(path: str | Path) -> tuple[list[SheetShape], dict[str, int]]:
    """Parse an export into group-targeting shapes (sheet coordinates).

    Returns (shapes, target_type_counts). Non-group targets are counted
    but not returned. The file is UTF-16; ElementTree honors the
    declaration.
    """
    tree = ET.parse(Path(path))
    shapes: list[SheetShape] = []
    target_types: dict[str, int] = {}
    for item in tree.getroot().iter("ITEM"):
        data = item.find("ITEMDATA")
        ms = data.find("MAGICSHEET") if data is not None else None
        tgt = ms.find("TARGET") if ms is not None else None
        if tgt is None:
            continue
        ttype = tgt.get("TARGETTYPE", "?")
        target_types[ttype] = target_types.get(ttype, 0) + 1
        if ttype != GROUP_TARGET_TYPE:
            continue
        try:
            gid = float(tgt.get("TARGETID", ""))
        except ValueError:
            continue
        pg = _item_polygon(item)
        if pg:
            shapes.append(SheetShape(group=gid, polygon=pg))
    return shapes, target_types


def build_geometry(
    shapes: list[SheetShape],
    group_to_area: dict[float, str],
    *,
    min_area_frac: float = MIN_AREA_FRAC,
) -> SheetGeometry:
    """Turn raw shapes into normalized per-area geometry.

    Coordinates are normalized to [0,1] over the union of all
    group-targeting shapes (x: 0=sheet left, y: 0=sheet top, as drawn) —
    the same frame `venue_config.plan_edges` describes.
    """
    out = SheetGeometry()
    by_group: dict[float, list[list[Point]]] = {}
    for s in shapes:
        by_group.setdefault(s.group, []).append(s.polygon)
    allpts = [p for polys in by_group.values() for pg in polys for p in pg]
    if not allpts:
        out.warnings.append("no group-targeting shapes found in the sheet")
        return out
    xs = [p[0] for p in allpts]
    ys = [p[1] for p in allpts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx, sy = (x1 - x0) or 1.0, (y1 - y0) or 1.0

    def norm(p: Point) -> list[float]:
        return [round((p[0] - x0) / sx, 4), round((p[1] - y0) / sy, 4)]

    for gid, polys in sorted(by_group.items()):
        area = group_to_area.get(gid)
        if area is not None:
            biggest = max(polys, key=_shoelace)
            primary = [norm(p) for p in biggest]
            if _shoelace([tuple(p) for p in primary]) < min_area_frac:
                out.warnings.append(
                    f"group {gid:g} -> {area}: largest shape is "
                    f"legend-chip-sized — no usable geometry, skipped"
                )
                continue
            bx = [
                min(p[0] for p in primary),
                min(p[1] for p in primary),
                max(p[0] for p in primary),
                max(p[1] for p in primary),
            ]
            cx = sum(p[0] for p in primary) / len(primary)
            cy = sum(p[1] for p in primary) / len(primary)
            out.areas[area] = {
                "polygon": primary,
                "bbox": [round(v, 4) for v in bx],
                "center": [round(cx, 4), round(cy, 4)],
                "n_shapes": len(polys),
            }
            continue
        parent = group_to_area.get(float(int(gid)))
        if gid != int(gid) and parent is not None:
            pg = [norm(p) for p in polys[0]]
            cx = sum(p[0] for p in pg) / len(pg)
            cy = sum(p[1] for p in pg) / len(pg)
            out.subsegments[f"{gid:g}"] = {
                "parent_area": parent,
                "center": [round(cx, 4), round(cy, 4)],
            }
        else:
            out.warnings.append(
                f"group {gid:g} is drawn on the sheet but no area "
                f"references it — skipped"
            )
    return out


def group_to_area_from_map(amap: AreaMap) -> dict[float, str]:
    """The venue-agnostic mapping: each area's own group references."""
    mapping: dict[float, str] = {}
    for area in amap.areas:
        for g in area.groups:
            mapping[float(g)] = area.name
    return mapping


def apply_geometry(amap: AreaMap, geo: SheetGeometry) -> list[str]:
    """Write polygon/bbox into the map's areas (in place). Returns the
    names of the areas that received geometry."""
    hit: list[str] = []
    for area in amap.areas:
        g = geo.areas.get(area.name)
        if g:
            area.polygon = g["polygon"]
            area.bbox = g["bbox"]
            hit.append(area.name)
    return hit


__all__ = [
    "MIN_AREA_FRAC",
    "SheetGeometry",
    "SheetShape",
    "apply_geometry",
    "build_geometry",
    "group_to_area_from_map",
    "parse_magic_sheet_xml",
]
