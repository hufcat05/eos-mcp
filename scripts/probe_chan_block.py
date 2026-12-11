r"""Probe: apply a CHANNEL-level block (so it exports with a `b` level prefix,
unlike `Cue X Block` which writes a cue-level `$$Block`). The per-channel block
isn't in the cue base chunk over OSC, so we can only echo-verify the commands
are ACCEPTED here; the `b` prefix itself is confirmed on the ASCII re-export.

    .\.venv\Scripts\python.exe -m scripts.probe_chan_block
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 95


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=int(os.environ.get("EOS_PORT", "9000")), mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.go_live()

    seq = [
        f"Go_To_Cue {LIST} / 3 Time 0 #",
        "Chan 2 Block #",
        f"Update Cue {LIST} / 3 #",
    ]
    for s in seq:
        try:
            await c.newcmd(s, verify=True)
            print(f"  OK   {s}")
        except Exception as exc:  # noqa: BLE001 — report any rejection
            print(f"  FAIL {s}  -> {type(exc).__name__}: {exc}")
        await asyncio.sleep(0.4)

    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.close()
    print("done — re-export to confirm chan 2 in cue 95/3 carries a 'b' prefix.")


if __name__ == "__main__":
    asyncio.run(main())
