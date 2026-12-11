r"""CLI wrapper: magic sheet XML export -> area-map geometry.

The logic lives in `eos_mcp.eos_magic_sheet` (also exposed as the
`import_magic_sheet` MCP tool — the conversational path). This wrapper
stays for offline/scripted use.

Usage:
    python scripts/parse_magic_sheet.py <sheet.xml> <area_map.yaml> [out.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_magic_sheet import (  # noqa: E402
    apply_geometry,
    build_geometry,
    group_to_area_from_map,
    parse_magic_sheet_xml,
)
from eos_mcp.eos_spatial import load_area_map  # noqa: E402


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    xml_path = Path(sys.argv[1])
    map_path = Path(sys.argv[2])
    out_json = (
        Path(sys.argv[3]) if len(sys.argv) > 3
        else map_path.with_suffix(".ms_geometry.json")
    )

    amap = load_area_map(map_path)
    shapes, target_types = parse_magic_sheet_xml(xml_path)
    print("target types seen:", target_types)
    geo = build_geometry(shapes, group_to_area_from_map(amap))
    for w in geo.warnings:
        print("  !", w)
    for name, g in geo.areas.items():
        print(f"  {name:<14} center={g['center']} bbox={g['bbox']} "
              f"shapes={g['n_shapes']}")
    for gid, seg in geo.subsegments.items():
        print(f"  subseg {gid} (of {seg['parent_area']}): center={seg['center']}")

    applied = apply_geometry(amap, geo)
    out_json.write_text(
        json.dumps(
            {"areas": geo.areas, "_subsegments": geo.subsegments}, indent=1
        ),
        encoding="utf-8",
    )
    print("geometry json ->", out_json)
    map_path.write_text(
        yaml.safe_dump(
            amap.model_dump(exclude_none=True, exclude_defaults=False),
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    print(f"wrote geometry for {len(applied)} areas -> {map_path}")


main()
