r"""Re-test fixture-type assignment from INSIDE the Patch display (reached via
/eos/key/patch x2). Tries the command-line Type keyword in Patch context,
hunts both softkey pages for {Type}/{Fixtures}, and the {Replace} path. Spare
channel 60; cleans up.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_fixture_type2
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
    c.on("/eos/out/softkey/", lambda m: softkeys.__setitem__(int(m.address.rsplit("/", 1)[-1]), str(list(m.params)[0]) if m.params else ""))
    c.on("/eos/out/cmd", lambda m: echoes.append(str(list(m.params)[0]) if m.params else ""))

    async def cmd(s: str, pause: float = 0.5) -> None:
        echoes.clear()
        await c.send("/eos/newcmd", s)
        await asyncio.sleep(pause)
        print(f"  -> {echoes[-1] if echoes else '(none)'}")

    async def key(name: str, taps: int = 1, pause: float = 0.25) -> None:
        for _ in range(taps):
            await c.send(f"/eos/key/{name}", 1.0); await asyncio.sleep(0.05)
            await c.send(f"/eos/key/{name}", 0.0); await asyncio.sleep(pause)

    def all_sk() -> list[str]:
        return sorted(set(lbl for lbl in softkeys.values() if lbl))

    async def read_patch(chan: int) -> str:
        out: list = []
        h = lambda m: out.append(list(m.params))  # noqa: E731
        c.on(f"/eos/out/get/patch/{chan}/", h)
        await c.send(f"/eos/get/patch/{chan}/1")
        await asyncio.sleep(0.5)
        c.off(f"/eos/out/get/patch/{chan}/", h)
        for p in out:
            if len(p) >= 5 and p[1]:  # uid present
                return f"manuf={p[3]!r} model={p[4]!r}"
        return "(unpatched/empty)"

    # into Patch
    await key("patch", taps=2)
    softkeys.clear()
    await c.send("/eos/newcmd", "Chan 60 #"); await asyncio.sleep(0.5)
    print("page-1 softkeys:", all_sk())
    await key("more_softkeys")
    await asyncio.sleep(0.3)
    print("after More SK:", all_sk())
    type_sk = next((n for n, lbl in softkeys.items() if lbl.lower() in ("type", "fixtures", "fixture")), None)
    print("{Type}/{Fixtures} softkey index:", type_sk)
    await key("more_softkeys")  # back to page 1

    print(f"\nbaseline patch 60: {await read_patch(60)}")

    print("\n--- command-line Type in PATCH context ---")
    for form in (
        "Chan 60 Type Generic Dimmer #",
        "Chan 60 Type Martin Mac_Aura_Standard #",
        "Chan 60 Type Mac Aura #",
    ):
        print(f"'{form}'")
        await cmd(form)
    print(f"patch 60 now: {await read_patch(60)}")

    # if a {Type}/{Fixtures} softkey exists, press it and explore
    if type_sk:
        print(f"\n--- pressing {{Type}} softkey (SK{type_sk}) ---")
        await c.send("/eos/newcmd", "Chan 60 #"); await asyncio.sleep(0.3)
        await c.send(f"/eos/softkey/{type_sk}", 1.0); await asyncio.sleep(0.05)
        await c.send(f"/eos/softkey/{type_sk}", 0.0); await asyncio.sleep(0.6)
        print("  softkeys after {Type}:", all_sk())
        await cmd("Generic #")
        await cmd("Dimmer #")
        print(f"  patch 60 now: {await read_patch(60)}")

    # try the Database / Manufacturer sub-tab path
    print("\n--- {Fixtures}/Database sub-tab probe ---")
    print("  (sub-tabs Patch/Attributes/Database/Manufacturer/Model#/Notes/Fixtures)")

    print("\ncleanup:")
    await cmd("Chan 60 Unpatch # #")
    await key("live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
