r"""Probe cue record / read-back / fire / copy_to on Nomad, in sandbox
list 99, to confirm syntax + the cue query reply format before building
the sandbox layer. Cleans up after itself (deletes list 99 + the test
promote target 1/80).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_cues
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_cmd import (
    cue_copy_to,
    cue_delete,
    cue_label,
    cue_time,
    go_to_cue,
    record_cue,
)
from eos_mcp.eos_osc import EosClient

LIST = 99


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    client = EosClient(host, port=port, mode="1.0")
    await client.connect()
    print("ping", await client.ping(timeout=2.0))

    def dump(m):
        print(f"  {m.address}  {list(m.params)}")

    client.on("/eos/out/get/cue", dump)
    await client.subscribe()
    await asyncio.sleep(0.2)

    async def cmd(line: str, pause: float = 0.5) -> None:
        print(f"  -> {line}")
        await client.send("/eos/newcmd", line)
        await asyncio.sleep(pause)

    # Live look, then record two sandbox cues.
    for v in (1.0, 0.0):
        await client.send("/eos/key/live", v)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)
    await cmd("Chan 1 Thru 4 At 50 #")
    await cmd(record_cue(LIST, 1))
    await cmd(cue_label(LIST, 1, "Test One"))
    await cmd(cue_time(LIST, 1, 3))
    await cmd("Chan 5 + 10 At 80 #")
    await cmd(record_cue(LIST, 2))
    await cmd(cue_time(LIST, 2, 5, 2))

    print("\n=== query cue count + indices for list 99 ===")
    await client.send("/eos/get/cue/99/count")
    await asyncio.sleep(0.6)
    await client.send("/eos/get/cue/99/index", 0)
    await asyncio.sleep(0.6)
    await client.send("/eos/get/cue/99/index", 1)
    await asyncio.sleep(0.6)

    print("\n=== fire (go to) cue 99/1 ===")
    await cmd(go_to_cue(LIST, 1))

    print("\n=== copy 99/1 -> 1/80 (promote test) ===")
    await cmd(cue_copy_to(LIST, 1, 1, 80))
    await client.send("/eos/get/cue/1/count")
    await asyncio.sleep(0.6)

    print("\n=== cleanup: delete list 99 and 1/80 ===")
    await cmd(cue_delete(LIST), 0.4)
    await cmd("#", 0.4)  # confirm
    await cmd(cue_delete(1, 80), 0.4)
    await cmd("#", 0.4)  # confirm
    await client.close()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
