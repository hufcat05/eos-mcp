r"""Re-test the BIG assumption: can a fixture TYPE be assigned over OSC? Now
that softkeys are pressable (/eos/softkey/N) and key-by-name works, explore
the Patch {Type} path. Discovery probe — dumps softkeys/state at each step.
Uses a spare channel (60) and cleans it up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_fixture_type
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
    other: list[tuple[str, list]] = []
    c.on("/eos/out/softkey/", lambda m: softkeys.__setitem__(int(m.address.rsplit("/", 1)[-1]), str(list(m.params)[0]) if m.params else ""))
    c.on("/eos/out/cmd", lambda m: other.append((m.address, list(m.params))))

    def show_sk(tag: str) -> None:
        print(f"\n[{tag}] softkeys:")
        for n in sorted(softkeys):
            if softkeys[n]:
                print(f"  SK{n}: {softkeys[n]!r}")

    async def newcmd(s: str, pause: float = 0.5) -> None:
        other.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        for a, p in other:
            if "cmd" in a:
                print(f"  cmd: {p}")

    async def key(name: str, pause: float = 0.3) -> None:
        await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(pause)

    async def softkey(n: int) -> None:
        await c.send(f"/eos/softkey/{n}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{n}", 0.0); await asyncio.sleep(0.4)

    async def read_patch(chan: int) -> None:
        out: list = []
        h = lambda m: out.append((m.address, list(m.params)))  # noqa: E731
        c.on(f"/eos/out/get/patch/{chan}/", h)
        await c.send(f"/eos/get/patch/{chan}/1")
        await asyncio.sleep(0.5)
        c.off(f"/eos/out/get/patch/{chan}/", h)
        print(f"  patch chan {chan}:")
        for a, p in out:
            if "/list/" in a:
                print("   ", p[:6])

    # open Patch display (try a couple of key names)
    print("opening Patch display...")
    for kname in ("patch", "address_patch", "displays"):
        await key(kname)
    softkeys.clear()
    await c.send("/eos/newcmd", "Chan 60 #"); await asyncio.sleep(0.6)
    show_sk("chan 60 selected in current display")

    # look for a Type softkey across both pages
    print("\npress More Softkeys to reveal page 2...")
    await key("more_softkeys")
    show_sk("after More SK")
    await key("more_softkeys")

    # try command-line Type with a fixture name (several forms)
    print("\n--- command-line Type attempts ---")
    for form in (
        "Chan 60 Type Martin Mac_Aura_Standard #",
        "Chan 60 Type \"MAC Aura\" #",
        "Chan 60 Type Mac Aura #",
    ):
        await newcmd(form)
    await read_patch(60)

    # try pressing a {Type} softkey if present, then explore
    type_sk = next((n for n, lbl in softkeys.items() if lbl.lower() in ("type", "fixtures", "fixture")), None)
    print(f"\n{{Type}}-like softkey index: {type_sk}")
    if type_sk:
        softkeys.clear()
        await c.send("/eos/newcmd", "Chan 60 #"); await asyncio.sleep(0.4)
        await softkey(type_sk)
        show_sk("after pressing {Type}")
        await newcmd("Martin #")
        await newcmd("MAC Aura #")
        await read_patch(60)

    # cleanup
    print("\ncleanup: unpatch chan 60")
    await newcmd("Chan 60 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
