r"""Phase 18 probe, round 2 — close the gaps probe_phase18 left:

  * Beam Time with a NON-default value (round 1 used 5 == the 5s default, so
    "NO CHANGE" proved nothing — distinct values only)
  * Focus Delay / Beam Delay arg slots
  * Scene / Notes text with SPACES (round 1 used underscores)
  * resetting a category time back to default (bare `Color Time #`)

Usage: .\.venv\Scripts\python.exe -m scripts.probe_phase18b
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient, EosCommandError

HOST = os.environ.get("EOS_HOST", "127.0.0.1")
PORT = int(os.environ.get("EOS_PORT", "9000"))
LIST = 99


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0", user=2)
    await c.connect()
    await c.subscribe(True)
    await c.go_live()

    async def cmd(s: str, pause: float = 0.45) -> bool:
        try:
            await c.newcmd(s, verify=True)
            print(f"  ACCEPTED  {s}")
            ok = True
        except EosCommandError as exc:
            print(f"  REJECTED  {s}  ({exc})")
            ok = False
        await asyncio.sleep(pause)
        return ok

    async def base_args(n: float) -> list:
        got: list = []
        prefix = f"/eos/out/get/cue/{LIST}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{LIST}/{n:g}/0")
            await asyncio.sleep(0.9)
        finally:
            c.off(prefix, got.append)
        base = [m for m in got if "/list/" in m.address and len(list(m.params)) > 10]
        return list(base[0].params) if base else []

    def diff(before: list, after: list, tag: str) -> list:
        changes = [
            f"arg{i}: {before[i]!r} -> {after[i]!r}"
            for i in range(min(len(before), len(after)))
            if before[i] != after[i]
        ]
        print(f"    diff after {tag}: " + ("; ".join(changes) if changes else "NO CHANGE"))
        return after or before

    print("-- scratch cue --")
    await cmd("Go_To_Cue Out Time 0 #")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Chan 10 Thru 13 At Full #")
    await cmd(f"Record Cue {LIST} / 1 # #", 0.5)
    base = await base_args(1)
    print(f"baseline: {base!r}\n")

    for line, tag in [
        (f"Cue {LIST} / 1 Beam Time 2 #", "Beam Time 2 (non-default)"),
        (f"Cue {LIST} / 1 Beam Delay 1 #", "Beam Delay 1"),
        (f"Cue {LIST} / 1 Focus Delay 2.5 #", "Focus Delay 2.5"),
        (f"Cue {LIST} / 1 Color Time 7 #", "Color Time 7 (setup for reset)"),
        (f"Cue {LIST} / 1 Color Time #", "bare Color Time (reset to default?)"),
        (f"Cue {LIST} / 1 Scene Sunrise over the bay #", "Scene with SPACES"),
        (f"Cue {LIST} / 1 Notes watch the cyc #", "Notes with SPACES"),
    ]:
        if await cmd(line):
            base = diff(base, await base_args(1), tag)

    print("\ncleanup")
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
