r"""Phase 3 smoke test: parse a USITT ASCII (.asc) export and print a summary.

Usage:
    .\.venv\Scripts\python.exe -m scripts.smoke_phase3 <path-to-export.asc>

If no path is given, falls back to the bundled real export at
tests/fixtures/nomad_export.asc.
"""

from __future__ import annotations

import sys
from pathlib import Path

from eos_mcp.eos_ascii import parse_ascii_file


def main() -> None:
    if len(sys.argv) >= 2:
        path = Path(sys.argv[1])
    else:
        path = Path(__file__).parent.parent / "tests" / "fixtures" / "nomad_export.asc"
        print(f"(no path given; using bundled fixture {path})")

    if not path.is_file():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        raise SystemExit(1)

    show = parse_ascii_file(path)
    print(f"parsed {path}")
    print(f"channels: {len(show.channels)}")
    print(f"groups:   {len(show.groups)}")
    print(f"cues:     {len(show.cues)}")

    print()
    print("channels:")
    for c in show.channels:
        p = c.primary
        if p is None:
            continue
        type_str = f"{p.manufacturer} {p.model}".strip() or "(no personality)"
        parts = f" [{len(c.parts)} parts]" if len(c.parts) > 1 else ""
        print(f"  {c.num:>4}  {c.label!r:20}  {type_str:35}  addr={p.address}{parts}")

    print()
    print("groups:")
    for g in show.groups:
        preview = ", ".join(str(x) for x in g.channels[:10])
        print(f"  {g.num:>4}  {g.label!r:20}  channels=[{preview}]")

    if show.cues:
        print()
        print("cues:")
        for cue in show.cues:
            levels = " ".join(f"{lvl.chan}@{lvl.level:g}" for lvl in cue.levels)
            print(
                f"  {cue.list_num}/{cue.num:g}  {cue.label!r:14}  "
                f"up={cue.up_time} down={cue.down_time} follow={cue.follow}  {levels}"
            )


if __name__ == "__main__":
    main()
