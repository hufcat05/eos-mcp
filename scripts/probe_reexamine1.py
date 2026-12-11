r"""Re-test assumptions #3 (intensity palettes record over OSC?) and #4
(magic sheets reachable over OSC?). Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_reexamine1
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def count(c: EosClient, fam: str) -> int:
    try:
        m = await c.query(f"/eos/get/{fam}/count", expect=f"/eos/out/get/{fam}/count", timeout=1.5)
        return int(list(m.params)[0]) if m.params else 0
    except TimeoutError:
        return -1


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.5) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        print(f"  {s}\n    -> {echoes[-1] if echoes else '(none)'}")

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.2)

    print("\n=== #3: intensity palette recording over OSC ===")
    await key("live")
    await cmd("Go_To_Cue Out Time 0 #")
    before = await count(c, "ip")
    print(f"  IP count before: {before}")
    await cmd("Chan 10 Thru 13 At 55 #")
    await cmd("Record Intensity_Palette 901 Label IP_Test #")
    await asyncio.sleep(0.4)
    after = await count(c, "ip")
    print(f"  IP count after record: {after}  -> recorded: {after > before if before >= 0 else 'unknown'}")
    # read it back
    out: list = []
    c.on("/eos/out/get/ip/901", lambda m: out.append((m.address, list(m.params))))
    await c.send("/eos/get/ip/901"); await asyncio.sleep(0.4)
    print("  ip 901 readback:", [p for a, p in out if "/list/" in a][:1])
    await cmd("Delete Intensity_Palette 901 # #")
    await cmd("Go_To_Cue Out Time 0 #")

    print("\n=== #4: magic sheets over OSC ===")
    for fam in ("ms", "msheet", "magicsheet", "ml"):
        n = await count(c, fam)
        print(f"  /eos/get/{fam}/count -> {n}  ({'responds' if n >= 0 else 'no reply'})")
    # direct-select / magic-sheet button OSC exists for firing, but geometry?
    print("  (geometry = shapes/positions on the sheet; checking for any get path)")

    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
