r"""Probe the /eos/get/ms (magic sheet) OSC namespace on the live console.

Hypothesis to disprove: "magic sheet contents can't be read over OSC."
We know /eos/get/ms/count answers (probe_capabilities). Try every plausible
child address and print EVERY reply so we can see what the console offers.

Usage:  .venv\Scripts\python.exe scripts\probe_magic_sheet.py <console-ip> [port]
        (from repo root; or set EOS_MCP_CONSOLE_HOST / EOS_MCP_CONSOLE_PORT)
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("EOS_MCP_CONSOLE_HOST", "127.0.0.1")
PORT = int(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("EOS_MCP_CONSOLE_PORT", "3032"))


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.subscribe(True)

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        # show anything get-related or ms-related; skip ping/wheel noise
        if "/get/" in addr or "/ms" in addr:
            print(f"  RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def q(addr: str, *args, pause: float = 1.5) -> None:
        print(f"TX {addr} {list(args) if args else ''}")
        await c.send(addr, *args)
        await asyncio.sleep(pause)

    # count first (known-good), then index enumeration like other families
    await q("/eos/get/ms/count")
    await q("/eos/get/ms/index", 0)
    await q("/eos/get/ms/index/0")

    # direct-by-number forms seen in other families
    await q("/eos/get/ms/1")
    await q("/eos/get/ms/1/0")
    await q("/eos/get/ms/1/index", 0)
    await q("/eos/get/ms/1/index/0")

    # object/content guesses
    await q("/eos/get/ms/1/object/count")
    await q("/eos/get/ms/1/objects")
    await q("/eos/get/ms/1/content")

    print("done")
    await c.close()


asyncio.run(main())
