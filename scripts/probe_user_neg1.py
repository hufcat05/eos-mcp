r"""Does /eos/user/-1 (ETC's documented 'console user' alias) raise the
create-type prompt on the VISIBLE display, so its softkeys stream?

Decides the step-effect creation strategy under user isolation: softkey
output is bound to the console user's display (probe_user_softkeys), so a
background user can't drive the {Step Based} softkey. If -1 works, the step
path can deliberately (and briefly) borrow the console user's display.

Usage: .\.venv\Scripts\python.exe -m scripts.probe_user_neg1
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient


async def main() -> None:
    c = EosClient(os.environ.get("EOS_HOST", "127.0.0.1"), port=9000, mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.subscribe(True)
    seen: list[tuple[str, list]] = []
    c.on("/eos/out/softkey/", lambda m: seen.append((m.address, list(m.params))))

    async def key(u: int, k: str) -> None:
        a = f"/eos/user/{u}/key/{k}"
        await c.send(a, 1.0)
        await asyncio.sleep(0.04)
        await c.send(a, 0.0)
        await asyncio.sleep(0.3)

    print("=== create-type prompt as user -1 (console user) ===")
    await key(-1, "effect")
    await key(-1, "effect")
    seen.clear()
    await c.send("/eos/user/-1/newcmd", "Effect 956 #")
    await asyncio.sleep(1.5)
    labels = {a.rsplit("/", 1)[-1]: p[0] for a, p in seen if p}
    print("softkeys:", labels)
    print("STEP PROMPT VISIBLE:", any("step" in str(v).lower() for v in labels.values()))
    await c.send("/eos/user/-1/newcmd", "#")
    await asyncio.sleep(0.3)
    await key(-1, "effect")
    await key(-1, "effect")
    await c.send("/eos/user/-1/newcmd", "Delete Effect 956 # #")
    await asyncio.sleep(0.3)
    await key(-1, "live")
    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
