r"""Phase 9 test-environment setup: put Nomad into a known state for the
natural-language scene manual test.

Does everything over OSC so the manual test starts clean:
  - connects, switches to Live,
  - blacks out the rig (Go_To_Cue Out), and
  - clears the sandbox cue list (99).

The mixed rig itself (movers/LED/strips from config/test_theater.asc) must
already be imported once — see docs/manual-tests/phase-05.md. This script
does not re-import it.

Usage: .\.venv\Scripts\python.exe -m scripts.setup_phase9
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=2.0))

    await c.go_live()
    await c.send("/eos/newcmd", "Go_To_Cue Out Time 0 #")
    await asyncio.sleep(0.4)
    print("rig blacked out (Go_To_Cue Out)")

    sb = Sandbox(c, 99)
    await sb.clear()
    await asyncio.sleep(0.4)
    print(f"sandbox list 99 cleared (now {await sb.count()} cues)")

    await c.close()
    print("\nready: run the steps in docs/manual-tests/phase-09.md")


if __name__ == "__main__":
    asyncio.run(main())
