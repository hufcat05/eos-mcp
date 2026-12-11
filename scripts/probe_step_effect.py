r"""Definitively test whether a STEP-BASED effect can be made over OSC, using
the softkey path ({Step Based} is a softkey, not a command keyword). Captures
the softkey labels at the create-type prompt, presses the Step Based softkey,
and reads the resulting effect type. Cleans up (effects >= 950).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_step_effect
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def fx_type(c: EosClient, num: int) -> str:
    out: list = []
    h = lambda m: out.append(list(m.params))  # noqa: E731
    c.on(f"/eos/out/get/fx/{num}/", h)
    await c.send(f"/eos/get/fx/{num}")
    await asyncio.sleep(0.4)
    c.off(f"/eos/out/get/fx/{num}/", h)
    for p in out:
        if len(p) >= 4 and p[1]:
            return str(p[3])
    return "(absent)"


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    c = EosClient(host, port=port, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)

    softkeys: dict[int, str] = {}

    def on_sk(m) -> None:
        try:
            n = int(m.address.rsplit("/", 1)[-1])
        except ValueError:
            return
        softkeys[n] = str(list(m.params)[0]) if m.params else ""

    c.on("/eos/out/softkey/", on_sk)
    echoes: list[str] = []
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def key(name: str) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(0.25)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.3)

    # open effects display
    await key("effect"); await key("effect")

    # begin creating effect 950 -> should prompt for type, with softkeys
    softkeys.clear()
    await c.send("/eos/newcmd", "Effect 950 #")
    await asyncio.sleep(0.6)
    print("\nsoftkeys at create-type prompt:")
    for n in sorted(softkeys):
        if softkeys[n]:
            print(f"  SK{n}: {softkeys[n]!r}")

    # find a 'step' softkey and press it
    step_sk = next((n for n, lbl in softkeys.items() if "step" in lbl.lower()), None)
    print(f"\n'Step Based' softkey index: {step_sk}")
    if step_sk is not None:
        await softkey(step_sk)
        print("  echo:", echoes[-1] if echoes else "(none)")
    t = await fx_type(c, 950)
    print(f"  effect 950 type after pressing it: {t}")

    # also try the named key form
    print("\ntrying /eos/key/step_based directly on a fresh effect 951")
    await c.send("/eos/newcmd", "Effect 951 #"); await asyncio.sleep(0.5)
    await key("step_based")
    print("  effect 951 type:", await fx_type(c, 951))

    print("\nRESULT: step-based creatable over OSC:",
          "YES" if t.lower().startswith("step") else "NO (still " + t + ")")

    await key("live")
    await c.send("/eos/newcmd", "Delete Effect 950 Thru 999 # #"); await asyncio.sleep(0.5)
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
