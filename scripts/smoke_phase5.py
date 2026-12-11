r"""Phase 5 smoke test: load palettes live + resolve areas via inference.

Connects to Nomad, loads the live show (now including palettes), prints
the palettes, then resolves a few area names with no YAML area map so the
palette-name inference path is exercised.

Usage (Nomad running with the Phase 5 palettes recorded):
    .\.venv\Scripts\python.exe -m scripts.smoke_phase5

Env overrides: EOS_HOST, EOS_PORT, EOS_MODE.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import ShowLoader
from eos_mcp.eos_spatial import resolve_area


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    print(f"connecting to {host}:{port} (OSC {mode}) ...")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    try:
        loader = ShowLoader(client, per_index_timeout=3.0)
        print("loading show (with palettes) ...")
        show = await loader.load_live()
        print(f"channels: {len(show.channels)}  groups: {len(show.groups)}  "
              f"palettes: {len(show.palettes)}")

        print()
        print("palettes:")
        for p in show.palettes:
            print(f"  {p.kind} {p.num:g}  {p.label!r:16}  channels={p.channels}")

        print()
        print("area resolution via palette inference (no YAML map):")
        for area in ("DSC", "USR", "E3", "nowhere"):
            r = resolve_area(area, show=show)
            if r.found:
                print(f"  {area:8} -> {r.channels}  (source={r.source}, "
                      f"palette={r.palette_kind}, matched={r.matched!r})")
            else:
                print(f"  {area:8} -> (unresolved)")
    finally:
        await client.close()
        print("closed")


if __name__ == "__main__":
    asyncio.run(main())
