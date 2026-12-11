r"""Phase 2 smoke test: load patch + groups, print channel count and Augment3D positions.

Run with: .\.venv\Scripts\python.exe -m scripts.smoke_phase2

Defaults match Phase 1 (port 9000, OSC 1.0 framing).
Override via env: EOS_HOST, EOS_PORT, EOS_MODE.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import ShowLoader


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
        print("loading show ...")
        show = await loader.load_live()
        print(f"channels: {len(show.channels)}")
        print(f"groups:   {len(show.groups)}")

        print()
        print("first 10 channels:")
        for c in show.channels[:10]:
            p = c.primary
            if p is None:
                continue
            pos = p.position
            pos_str = f"  XYZ=({pos.x:.2f},{pos.y:.2f},{pos.z:.2f})" if pos else ""
            type_str = f"{p.manufacturer} {p.model}".strip() or "(no personality)"
            print(f"  {c.num:>4}  {c.label!r:30}  {type_str:40}  addr={p.address}{pos_str}")

        print()
        print("first 10 groups:")
        for g in show.groups[:10]:
            preview = ", ".join(str(x) for x in g.channels[:8])
            more = f" ... (+{len(g.channels) - 8})" if len(g.channels) > 8 else ""
            print(f"  {g.num:>4}  {g.label!r:30}  channels=[{preview}{more}]")
    finally:
        await client.close()
        print("closed")


if __name__ == "__main__":
    asyncio.run(main())
