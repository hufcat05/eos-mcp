r"""Dump the console's ACTUAL current state: patch (channel/type/address/label)
and the sandbox list 99 contents. Run before assuming anything about the rig.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_rig_state
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox
from eos_mcp.eos_show import ShowLoader


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)

    loader = ShowLoader(c)
    channels = await loader.load_patch()
    print(f"PATCH ({len(channels)} channels):")
    for ch in channels:
        for part in ch.parts:
            print(
                f"  chan {ch.num:>3}  {part.manufacturer!r:>12} {part.model!r:>20}"
                f"  addr {part.address}  label {part.label!r}"
            )

    sb = Sandbox(c, list_num=99)
    try:
        cues = await sb.list_cues()
        print(f"\nSANDBOX LIST 99 ({len(cues)} cues):")
        for q in cues:
            print(f"  cue {q.num:g}  label {q.label!r}  up {q.up_time}  scene {q.scene!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"\nSANDBOX LIST 99: read failed: {exc}")

    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
