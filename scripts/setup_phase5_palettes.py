r"""Phase 5 setup: record area-named FOCUS palettes on the moving lights.

Requires the test_theater rig imported (channels 10-12 = Test Mover with
pan/tilt). Focus palettes store position, so they capture the mover
channels - which is exactly what spatial-area inference reads.

Records:
    FP 1  "DSC"   <- mover 10           (pointed one way)
    FP 2  "USR"   <- movers 11, 12      (pointed another way)
    FP 3  "E3"    <- movers 10, 11      (a third grouping)

Also records two COLOR palettes on the LED + movers to exercise cp:
    CP 1  "Warm"  <- chan 5, 10
    CP 2  "Cool"  <- chan 11, 12

Usage: .\.venv\Scripts\python.exe -m scripts.setup_phase5_palettes
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def _press(client: EosClient, key: str) -> None:
    await client.send(f"/eos/key/{key}", 1.0)
    await asyncio.sleep(0.03)
    await client.send(f"/eos/key/{key}", 0.0)


async def _cmd(client: EosClient, line: str, pause: float = 0.5) -> None:
    print(f"  -> {line}")
    await client.send("/eos/newcmd", line)
    await asyncio.sleep(pause)


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    await _press(client, "live")
    await asyncio.sleep(0.25)
    await _cmd(client, "Clear #")

    # --- Focus palettes (set pan/tilt, then record) ---
    # DSC: mover 10
    await _cmd(client, "Chan 10 Pan 20 Tilt 40 #")
    await _cmd(client, "Record Focus_Palette 1 Label DSC #")
    # USR: movers 11-12
    await _cmd(client, "Chan 11 Thru 12 Pan 70 Tilt 60 #")
    await _cmd(client, "Record Focus_Palette 2 Label USR #")
    # E3: movers 10-11
    await _cmd(client, "Chan 10 Thru 11 Pan 50 Tilt 50 #")
    await _cmd(client, "Record Focus_Palette 3 Label E3 #")

    await _cmd(client, "Clear Sneak #")

    # --- Color palettes (set color, then record) ---
    await _cmd(client, "Chan 5 + 10 Red 90 Green 40 Blue 10 #")
    await _cmd(client, "Record Color_Palette 1 Label Warm #")
    await _cmd(client, "Chan 11 Thru 12 Red 10 Green 40 Blue 90 #")
    await _cmd(client, "Record Color_Palette 2 Label Cool #")

    await _cmd(client, "Clear Sneak #")

    print()
    print("Done. Verify with: python -m scripts.smoke_phase5")
    await client.close()
    print("closed")


if __name__ == "__main__":
    asyncio.run(main())
