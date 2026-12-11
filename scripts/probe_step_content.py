r"""Verify whether step-based effect CONTENT (steps, on/off states, channels)
can be edited over OSC. Creates a step effect, captures the softkeys it
exposes, and tries both command-line keywords and softkey presses to add a
step and set its state. Dumps the effect's full data to find step readback.
Cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_step_content
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    softkeys: dict[int, str] = {}
    echoes: list[str] = []

    def on_sk(m) -> None:
        try:
            n = int(m.address.rsplit("/", 1)[-1])
        except ValueError:
            return
        lbl = str(list(m.params)[0]) if m.params else ""
        softkeys[n] = lbl

    c.on("/eos/out/softkey/", on_sk)
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.45) -> str:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        e = echoes[-1] if echoes else ""
        ok = "Error" not in e and "Syntax" not in e
        print(f"  {'OK ' if ok else 'NO '}| {s:48s} -> {e}")
        return e

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.3)

    async def dump(num: int, tag: str) -> None:
        out: list = []
        h = lambda m: out.append((m.address, list(m.params)))  # noqa: E731
        c.on(f"/eos/out/get/fx/{num}", h)
        await c.send(f"/eos/get/fx/{num}")
        await asyncio.sleep(0.5)
        c.off(f"/eos/out/get/fx/{num}", h)
        print(f"\n[{tag}] fx {num} chunks:")
        for a, p in out:
            print("   ", a, p)

    # create a step effect via softkey
    await key("effect"); await key("effect")
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #"); await asyncio.sleep(0.5)
    step_sk = next((n for n, lbl in softkeys.items() if "step" in lbl.lower()), None)
    if step_sk:
        await softkey(step_sk)
    print("created step effect 950 via softkey", step_sk)

    # NOW the effect is selected — capture its editor softkeys
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #"); await asyncio.sleep(0.5)
    print("\nsoftkeys with step effect 950 selected:")
    for n in sorted(softkeys):
        if softkeys[n]:
            print(f"  SK{n}: {softkeys[n]!r}")

    print("\n--- try adding steps (command-line keyword) ---")
    await cmd("Effect 950 Step 1 Thru 5 #")
    await cmd("Step 1 Thru 5 #")
    await cmd("Effect 950 Step 1 Thru 5 Enter #")

    print("\n--- try the {Step} softkey path ---")
    step_kw_sk = next((n for n, lbl in softkeys.items() if lbl.lower() in ("step", "steps")), None)
    print("  {Step} softkey index:", step_kw_sk)
    if step_kw_sk:
        await softkey(step_kw_sk)
        await cmd("1 Thru 5 #")
        await cmd("1 Thru 5 #")  # double-enter

    await dump(950, "after step attempts")

    print("\n--- try assigning channels + on-state to a step ---")
    await cmd("Effect 950 Step 1 Chan 21 Thru 23 #")
    onstate_sk = next((n for n, lbl in softkeys.items() if "on" in lbl.lower() and "state" in lbl.lower()), None)
    print("  {On State} softkey index:", onstate_sk)
    await cmd("Effect 950 Step 1 At Full #")

    await dump(950, "after channel/state attempts")

    await key("live")
    await c.send("/eos/newcmd", "Delete Effect 950 Thru 999 # #"); await asyncio.sleep(0.5)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
