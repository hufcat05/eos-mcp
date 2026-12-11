r"""Can we EDIT an effect's properties over OSC (not just create)? Discovers
the full effect data structure and tests editing scale / rate / cycle-time /
entry-exit by command line, reading back to see what actually changes.
Cleans up (effects >= 950).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_effect_edit
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def dump_fx(c: EosClient, num: int, tag: str) -> list:
    out: list = []
    h = lambda m: out.append((m.address, list(m.params)))  # noqa: E731
    c.on(f"/eos/out/get/fx/{num}", h)
    await c.send(f"/eos/get/fx/{num}")
    await asyncio.sleep(0.5)
    c.off(f"/eos/out/get/fx/{num}", h)
    print(f"\n[{tag}] all /eos/out/get/fx/{num}* chunks:")
    base = None
    for a, p in out:
        print("  ", a, p)
        if a.endswith("/list/0/8") or "/list/0/" in a and base is None:
            base = p
    return base or []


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

    # open effects display + seed effect 950 from Rainbow RGB (scale 100)
    for _ in range(2):
        await c.send("/eos/key/effect", 1.0); await asyncio.sleep(0.05)
        await c.send("/eos/key/effect", 0.0); await asyncio.sleep(0.2)
    await cmd("Effect 917 Copy_To Effect 950 #")

    base = await dump_fx(c, 950, "after copy")
    scale_idx = 7
    print(f"\nbaseline scale (arg {scale_idx}): {base[scale_idx] if len(base) > scale_idx else '?'}")

    # try editing properties via command line; read back each time
    for label, command, idx in [
        ("Scale 200", "Effect 950 Scale 200 #", 7),
        ("Rate 50", "Effect 950 Rate 50 #", None),
        ("Cycle Time 8", "Effect 950 Cycle_Time 8 #", None),
        ("Time 8", "Effect 950 Time 8 #", None),
        ("Duration 10", "Effect 950 Duration 10 #", 6),
    ]:
        await cmd(command)
        echo = echoes[-1] if echoes else "(none)"
        ok = "Error" not in echo and "Syntax" not in echo
        print(f"\n  '{command}'  -> echo: {echo}  [{'accepted' if ok else 'REJECTED'}]")
        b = await dump_fx(c, 950, label)
        if idx is not None and len(b) > idx:
            print(f"    arg {idx} now = {b[idx]}")

    # cleanup
    await c.send("/eos/key/live", 1.0); await asyncio.sleep(0.03)
    await c.send("/eos/key/live", 0.0); await asyncio.sleep(0.2)
    await cmd("Delete Effect 950 Thru 999 # #")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
