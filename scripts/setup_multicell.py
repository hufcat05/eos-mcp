r"""Set up the multicell manual test (docs/manual-tests/multicell.md).

Patches an 18-cell Showline bar on scratch chan 96 @ 8601 (the venue's
exact personality, resolved from the Nomad library) and stages the
"half stuck on" look the manual test opens with: cells 1-9 at full in
red, cells 10-18 explicitly at 0, master untouched (reads 0 — the trap).

Everything goes through the same client paths the MCP tools use.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\setup_multicell.py
Cleanup (zero cells, unpatch, back to Live):
    .venv\Scripts\python.exe scripts\setup_multicell.py --cleanup
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000
CHAN = 96
ADDR = 8601


async def main(cleanup: bool) -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.subscribe(True)

    if cleanup:
        print("cleanup: cells out, unpatch, Live")
        await c.go_live()
        await c.newcmd(f"Chan {CHAN} Cell 1 Thru 18 At 0 #", verify=True)
        await c.newcmd(f"Chan {CHAN} At Out #", verify=True)
        await c.set_display("patch")
        await c.newcmd(f"Delete Chan {CHAN} # #", verify=True)
        await c.set_display("live")
        await c.close()
        print("done — chan 96 unpatched, console on Live")
        return

    print(f"1. patch the 18-cell bar on chan {CHAN} @ {ADDR}")
    await c.set_display("patch")
    await c.newcmd(
        f"Chan {CHAN} Type Showline SL_Bar_660_RGBW_8B_18_Grp_MC #", verify=True
    )
    await c.newcmd(f"Chan {CHAN} At {ADDR} #", verify=True)
    await c.set_display("live")

    print("2. the 'half stuck on' look: cells 1-9 full red, 10-18 out")
    await c.newcmd(f"Chan {CHAN} Cell 1 Thru 9 At 100 #", verify=True)
    await c.newcmd(f"Chan {CHAN} Cell 1 Thru 9 Hue 0 Saturation 100 #", verify=True)
    await c.newcmd(f"Chan {CHAN} Cell 10 Thru 18 At 0 #", verify=True)

    await c.close()
    print("\nSetup done. Chan 96 is an 18-cell bar: cells 1-9 lit red, "
          "10-18 out, master at 0 (so old tooling would call it dark).\n"
          "Now run the manual test in docs/manual-tests/multicell.md.")


asyncio.run(main(cleanup="--cleanup" in sys.argv))
