r"""Phase 6 smoke test: load the show and print each fixture's derived
capabilities, then answer "which color fixtures are in an area?".

With no argument it loads live over OSC (capabilities via model-name
heuristic). With an .asc path it loads that export (capabilities from the
real fixture parameters - richer).

Usage:
    .\.venv\Scripts\python.exe -m scripts.smoke_phase6                 # live
    .\.venv\Scripts\python.exe -m scripts.smoke_phase6 export.asc      # from export
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from eos_mcp.eos_caps import channel_capabilities
from eos_mcp.eos_show import Show


async def _load_live() -> Show:
    from eos_mcp.eos_osc import EosClient
    from eos_mcp.eos_show import ShowLoader

    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))
    try:
        return await ShowLoader(client, per_index_timeout=3.0).load_live(palettes=False)
    finally:
        await client.close()


def main() -> None:
    if len(sys.argv) >= 2:
        from eos_mcp.eos_ascii import parse_ascii_file

        show = parse_ascii_file(Path(sys.argv[1]))
        src = f"ASCII export {sys.argv[1]} (real params)"
    else:
        show = asyncio.run(_load_live())
        src = "live OSC (model-name heuristic)"

    print(f"\ncapabilities from {src}:\n")
    print(f"{'CH':>4}  {'LABEL':14} {'TYPE':28} CAPABILITIES")
    print("-" * 80)
    for ch in show.channels:
        caps = channel_capabilities(ch)
        p = ch.primary
        type_str = f"{p.manufacturer} {p.model}".strip() if p else ""
        print(f"{ch.num:>4}  {ch.label!r:14} {type_str:28} {caps.summary()}")

    color = [ch.num for ch in show.channels if channel_capabilities(ch).has_color]
    movers = [ch.num for ch in show.channels if channel_capabilities(ch).has_focus]
    print()
    print(f"color-capable channels: {color}")
    print(f"moving (focus) channels: {movers}")


if __name__ == "__main__":
    main()
