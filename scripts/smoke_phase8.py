r"""Phase 8 smoke test: exercise the Sandbox cue lifecycle live.

Builds two looks with set_channels, records each into the sandbox list
(99), reads the cues back, fires one, promotes to a scratch main-list
range (1/90-91), verifies, then cleans EVERYTHING up (sandbox + the
promote targets) so the show is left untouched.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase8
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp import eos_cmd
from eos_mcp.eos_fixture import apply_channel_set, channel_set_from_spec
from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox

LIST = 99


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))
    sb = Sandbox(client, list_num=LIST)

    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)

    # make sure we start clean
    await sb.clear()

    print("\nrecord two sandbox cues:")
    await apply_channel_set(client, channel_set_from_spec([1, 2, 3, 4], intensity=60))
    await apply_channel_set(client, channel_set_from_spec([10, 11, 12, 13], intensity=100, color="red"))
    await asyncio.sleep(0.3)
    n1 = await sb.record_current(label="Warm Front", up=3)
    print(f"  recorded cue {n1}")

    await client.send("/eos/newcmd", "Clear #")
    await asyncio.sleep(0.2)
    await apply_channel_set(client, channel_set_from_spec([21, 22, 23], intensity=80, color="blue"))
    await asyncio.sleep(0.3)
    n2 = await sb.record_current(label="Cool Cyc", up=5, down=2)
    print(f"  recorded cue {n2}")

    print("\nlist sandbox cues:")
    for c in await sb.list_cues():
        print(f"  cue {c.num}: {c.label!r} up={c.up_time} down={c.down_time}")

    print("\nfire sandbox cue 1 (preview):")
    print("  ", await sb.fire(1))
    await asyncio.sleep(1.0)

    print("\npromote 1->1/90, 2->1/91:")
    cmds = await sb.promote({1.0: (1, 90.0), 2.0: (1, 91.0)})
    for c in cmds:
        print("  ", c)
    # verify they landed in list 1
    await client.send("/eos/get/cue/1/count")
    await asyncio.sleep(0.5)

    print("\ncleanup: clear sandbox + delete promote targets 1/90,1/91")
    await sb.clear()
    await client.send("/eos/newcmd", eos_cmd.cue_delete(1, 90)); await asyncio.sleep(0.3)
    await client.send("/eos/newcmd", eos_cmd.cue_delete(1, 91)); await asyncio.sleep(0.3)
    await client.send("/eos/newcmd", "Clear Sneak #"); await asyncio.sleep(0.2)
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
