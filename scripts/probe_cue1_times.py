r"""Dump cue 1's FULL stored timing from the live console — all five
category times (intensity up/down, focus, color, beam), not just the up
time our model reads. Checks sandbox list 99 and main list 1.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_cue1_times
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

# Cue base-chunk arg layout (node-eos-console; arg 20 follow verified live)
FIELDS = {
    2: "label",
    3: "up_ms",
    4: "up_delay_ms",
    5: "down_ms",
    6: "down_delay_ms",
    7: "focus_ms",
    8: "focus_delay_ms",
    9: "color_ms",
    10: "color_delay_ms",
    11: "beam_ms",
    12: "beam_delay_ms",
    20: "follow_ms",
}


async def main() -> None:
    c = EosClient(os.environ.get("EOS_HOST", "127.0.0.1"), port=9000, mode="1.0", user=2)
    await c.connect()
    print("ping", await c.ping(timeout=2.0))

    async def dump_cue(lst: int, num: int) -> None:
        got: list = []
        prefix = f"/eos/out/get/cue/{lst}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{lst}/{num}/0")
            await asyncio.sleep(1.2)
        finally:
            c.off(prefix, got.append)
        print(f"\n=== cue {lst}/{num} ===")
        if not got:
            print("  (no reply)")
            return
        for m in got:
            args = list(m.params)
            if "/list/" in m.address and len(args) > 10:
                print(f"  {m.address}")
                for i, name in FIELDS.items():
                    if i < len(args):
                        print(f"    arg{i:>2} {name:<14} = {args[i]!r}")
            else:
                print(f"  {m.address}  args={args[:6]}")

    await dump_cue(99, 1)
    await dump_cue(1, 1)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
