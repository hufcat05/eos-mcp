r"""Write the generic ROUND test map used by the venue-config manual test.

Pure file setup — no console needed. Creates a small in-the-round area map
(placeholder names, bundled-test-rig channels) WITH a declared venue frame,
at a user-writable path the manual test loads. --cleanup removes it.

    .venv\Scripts\python.exe scripts\setup_venue_config.py
    .venv\Scripts\python.exe scripts\setup_venue_config.py --cleanup
"""

from __future__ import annotations

import sys
from pathlib import Path

TARGET = Path.home() / ".eos-mcp" / "venue_config_test_map.yaml"

ROUND_MAP = """\
version: 1
venue_config:
  form: round
  orientation: "top of plan = the north wall"
  plan_edges:
    top: north wall
    bottom: south wall
    left: west entrance
    right: east entrance
areas:
  - name: Center
    description: center of the room
    channels: [1]
  - name: North Band
    description: band nearest the north wall
    channels: [2]
    bbox: [0.4, 0.1, 0.6, 0.3]
  - name: South Band
    description: band nearest the south wall
    channels: [3]
    bbox: [0.4, 0.7, 0.6, 0.9]
"""


def main() -> None:
    if "--cleanup" in sys.argv:
        if TARGET.exists():
            TARGET.unlink()
            print("removed", TARGET)
        else:
            print("nothing to remove at", TARGET)
        return
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(ROUND_MAP, encoding="utf-8")
    print("wrote", TARGET)


main()
