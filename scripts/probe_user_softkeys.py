r"""Do /eos/out/softkey labels follow a background OSC user's display?

The step-effect create path opens the Effects display and waits for the
{Step Based} softkey label at the create-type prompt. Under user-2 routing
that failed. Compare what /eos/out/* (softkey especially) streams when the
create prompt is raised as user 2 vs as user 1 (the console user).

Usage: .\.venv\Scripts\python.exe -m scripts.probe_user_softkeys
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

    seen: list[tuple[str, list]] = []

    def on_any(msg) -> None:
        if msg.address.startswith("/eos/out/softkey") or msg.address.startswith(
            "/eos/out/event"
        ):
            seen.append((msg.address, list(msg.params)))
            print(f"    [{msg.address}] {list(msg.params)}")

    c.on("/eos/out/", on_any)

    async def key(user: int, k: str) -> None:
        addr = f"/eos/user/{user}/key/{k}"
        await c.send(addr, 1.0)
        await asyncio.sleep(0.04)
        await c.send(addr, 0.0)
        await asyncio.sleep(0.3)

    async def trial(user: int, fx: int) -> None:
        print(f"\n=== create-type prompt as user {user} (Effect {fx}) ===")
        await key(user, "effect")
        await key(user, "effect")
        seen.clear()
        await c.send(f"/eos/user/{user}/newcmd", f"Effect {fx} #")
        await asyncio.sleep(1.5)
        print(f"  softkey/event messages seen: {len(seen)}")
        # leave the prompt + display
        await c.send(f"/eos/user/{user}/newcmd", "#")
        await asyncio.sleep(0.3)
        await key(user, "live")

    await trial(2, 954)
    await trial(1, 955)

    # cleanup any accidental creations
    for user, fx in ((2, 954), (1, 955)):
        await key(user, "effect")
        await key(user, "effect")
        await c.send(f"/eos/user/{user}/newcmd", f"Delete Effect {fx} # #")
        await asyncio.sleep(0.3)
        await key(user, "live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
