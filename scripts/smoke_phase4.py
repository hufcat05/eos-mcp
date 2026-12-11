r"""Phase 4 smoke test: load an area map and resolve areas against a show.

Pure software — no console connection. Loads the example area map and a
show (the bundled ASCII export by default), then resolves each area to
its channel list.

Usage:
    .\.venv\Scripts\python.exe -m scripts.smoke_phase4
    .\.venv\Scripts\python.exe -m scripts.smoke_phase4 <area_map.yaml> <show.asc>
"""

from __future__ import annotations

import sys
from pathlib import Path

from eos_mcp.eos_ascii import parse_ascii_file
from eos_mcp.eos_spatial import load_area_map

ROOT = Path(__file__).parent.parent


def main() -> None:
    default_map = ROOT / "config" / "area_map.example.yaml"
    default_show = ROOT / "tests" / "fixtures" / "nomad_export.asc"
    map_path = Path(sys.argv[1]) if len(sys.argv) >= 2 else default_map
    show_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else default_show

    amap = load_area_map(map_path)
    show = parse_ascii_file(show_path)

    print(f"area map: {map_path}  ({len(amap.areas)} areas)")
    print(f"show:     {show_path}  ({len(show.channels)} channels, {len(show.groups)} groups)")
    print()
    print(f"{'AREA':10} {'ALIASES':30} CHANNELS")
    print("-" * 70)
    for area in amap.areas:
        chans = amap.channels_in(area.name, show)
        aliases = ", ".join(area.aliases)
        chan_str = ", ".join(str(c) for c in chans)
        print(f"{area.name:10} {aliases:30} [{chan_str}]")

    print()
    print("reverse lookup (areas_for_channel):")
    for chan in (1, 5, 10, 20):
        areas = amap.areas_for_channel(chan, show)
        print(f"  chan {chan:>3} -> {areas}")


if __name__ == "__main__":
    main()
