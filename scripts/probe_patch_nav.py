r"""Find how to open the PATCH display over OSC (prereq for re-testing
fixture-type assignment). Tries several key names + double-taps and reports
which one yields Patch-specific softkeys (Unpatch / Properties / sACN).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_patch_nav
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

PATCH_MARKERS = ("unpatch", "properties", "sacn", "swap", "part")


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    softkeys: dict[int, str] = {}
    c.on("/eos/out/softkey/", lambda m: softkeys.__setitem__(int(m.address.rsplit("/", 1)[-1]), str(list(m.params)[0]) if m.params else ""))

    async def key(name: str, taps: int = 1) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def try_open(name: str, taps: int) -> bool:
        await key("live")  # reset
        softkeys.clear()
        await key(name, taps)
        # select a channel to populate patch softkeys
        await c.send("/eos/newcmd", "Chan 60 #"); await asyncio.sleep(0.5)
        labels = [lbl.lower() for lbl in softkeys.values() if lbl]
        is_patch = any(any(mk in lbl for mk in PATCH_MARKERS) for lbl in labels)
        print(f"  key '{name}' x{taps}: patch={is_patch}  softkeys={sorted(set(v for v in softkeys.values() if v))[:8]}")
        return is_patch

    print("trying to reach the Patch display:\n")
    for name in ("patch", "address_patch", "address", "fixture", "blind"):
        for taps in (1, 2):
            if await try_open(name, taps):
                print(f"\n>>> FOUND: /eos/key/{name} x{taps} opens Patch")
                await key("live")
                await c.close()
                return

    print("\nno tried key opened Patch; may need Browser navigation or a "
          "different key name (check /eos/key OSC names on the console).")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
