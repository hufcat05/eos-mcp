r"""Set up / inspect the venue-guidance manual test (task #9).

Pure file operations — no console needed. Shows where this machine's
venue guidance resolves and what it currently holds, and can stash /
restore the real file so the manual test can start from the fresh-venue
(absent) state WITHOUT destroying anything:

    .venv\Scripts\python.exe scripts\setup_venue_guidance.py            # show state
    .venv\Scripts\python.exe scripts\setup_venue_guidance.py --stash    # move aside -> .bak
    .venv\Scripts\python.exe scripts\setup_venue_guidance.py --restore  # bring it back
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.config import get_settings  # noqa: E402
from eos_mcp.eos_guidance import read_guidance, rules  # noqa: E402


def main() -> None:
    path = get_settings().resolve_guidance_path()
    bak = path.with_suffix(path.suffix + ".bak")

    if "--stash" in sys.argv:
        if not path.is_file():
            print(f"nothing to stash — {path} does not exist (already fresh)")
            return
        if bak.exists():
            print(f"!! {bak} already exists — restore or remove it first")
            sys.exit(1)
        path.rename(bak)
        print(f"stashed {path} -> {bak}\nThe venue now looks FRESH (no guidance).")
        return

    if "--restore" in sys.argv:
        if not bak.is_file():
            print(f"nothing to restore — {bak} does not exist")
            return
        if path.exists():
            print(f"!! {path} exists (written during the test?) — it would be "
                  f"overwritten by the restore; move it aside first")
            sys.exit(1)
        bak.rename(path)
        print(f"restored {bak} -> {path}")
        return

    print(f"guidance path: {path}")
    text = read_guidance(path)
    if text is None:
        print("state: ABSENT — a fresh venue (connect_console will offer setup)"
              + (f"\n(stashed copy present at {bak})" if bak.is_file() else ""))
    else:
        print(f"state: PRESENT — {len(rules(path))} rule(s)\n")
        print(text)


main()
