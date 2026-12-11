r"""Set up / inspect the onboarding manual test (task #7).

Simulates a BRAND-NEW theater on this machine by stashing the local
venue kit (non-destructively) so the eos-onboard commissioning skill
starts from nothing — and restores it afterwards.

Stashed (renamed to *.bak alongside): ~/.eos-mcp/venue-guidance.md and
~/.eos-mcp/area_map.yaml (the user-copy map). Named per-venue maps
(area_map_<venue>.yaml) are LEFT ALONE — but if EOS_MCP_AREA_MAP_PATH
points at one, unset it for the test or the map will still load.

    .venv\Scripts\python.exe scripts\setup_onboarding.py            # show state
    .venv\Scripts\python.exe scripts\setup_onboarding.py --stash    # fresh venue
    .venv\Scripts\python.exe scripts\setup_onboarding.py --restore  # put it back
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.config import get_settings  # noqa: E402

KIT = ["venue-guidance.md", "area_map.yaml"]


def main() -> None:
    settings = get_settings()
    root = settings.snapshot_dir
    env_map = os.environ.get("EOS_MCP_AREA_MAP_PATH")

    if "--stash" in sys.argv or "--restore" in sys.argv:
        restore = "--restore" in sys.argv
        for name in KIT:
            path, bak = root / name, root / (name + ".bak")
            src, dst = (bak, path) if restore else (path, bak)
            if not src.is_file():
                print(f"  skip {src.name} (not present)")
                continue
            if dst.exists():
                print(f"  !! {dst} already exists — resolve by hand first")
                sys.exit(1)
            src.rename(dst)
            print(f"  {src.name} -> {dst.name}")
        print("restored" if restore else
              "stashed — the venue now looks brand NEW")
        if not restore and env_map:
            print(f"  NOTE: EOS_MCP_AREA_MAP_PATH={env_map} is still set — "
                  "unset it for the test or that map will load anyway")
        return

    print(f"venue dir: {root}")
    for name in KIT:
        path, bak = root / name, root / (name + ".bak")
        state = "PRESENT" if path.is_file() else "absent"
        state += " (stash exists)" if bak.is_file() else ""
        print(f"  {name}: {state}")
    print(f"  EOS_MCP_AREA_MAP_PATH: {env_map or '(unset)'}")
    others = sorted(p.name for p in root.glob("area_map_*.yaml"))
    if others:
        print(f"  named venue maps (left alone): {', '.join(others)}")


main()
