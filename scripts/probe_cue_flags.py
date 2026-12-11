r"""Probe which channel-level cue flags (assert / null / release) this Eos
build ACCEPTS as commands (echo-verified). The resulting `$$Param` flag is
export-only, so this just confirms the command isn't rejected/reinterpreted;
a follow-up export confirms the actual `a`/`n`/`r` flag.

    .\.venv\Scripts\python.exe -m scripts.probe_cue_flags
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

    # recall a tracked cue so a channel selection has something to flag
    await c.newcmd(f"Go_To_Cue {LIST} / 5 Time 0 #")
    await asyncio.sleep(0.4)

    for kw in ("Assert", "Null", "Release"):
        cmd = f"Chan 1 {kw} #"
        try:
            await c.newcmd(cmd, verify=True)
            print(f"  ACCEPTED  {cmd}")
        except Exception as exc:  # noqa: BLE001
            print(f"  REJECTED  {cmd}  -> {type(exc).__name__}: {exc}")
        await asyncio.sleep(0.4)

    await c.newcmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
