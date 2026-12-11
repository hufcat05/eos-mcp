r"""Probe which library fixture NAME this Nomad's Eos build accepts.

Type assignment fails SILENTLY on a wrong manuf/model (rule 5), so we try a
list of candidate (manufacturer, model) pairs on a scratch channel, reading the
patch back after each, and report the first that resolves to a non-dimmer.

    .\.venv\Scripts\python.exe -m scripts.probe_fixture_names
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_patch import patch_type_command
from eos_mcp.eos_show import ShowLoader

# Channel -> ordered candidate (manuf, model) pairs to try.
CANDIDATES = {
    5: [
        ("ETC", "Source Four LED Lustr+"),
        ("ETC", "Source Four LED Series 2 Lustr+"),
        ("ETC", "Source Four LED Lustr Plus"),
        ("ETC", "S4 LED Lustr+"),
        ("ETC", "Source Four LED Series 2 Lustr Direct"),
        ("ETC_Fixtures", "S4_LED_Lustr+_Direct"),
    ],
    21: [
        ("ETC", "ColorSource Linear 1"),
        ("ETC", "ColorSource Linear"),
        ("ETC", "CS Linear 1"),
        ("ETC", "ColorSource Linear 1 Direct"),
        ("ETC_Fixtures", "ColorSource_Linear_1_Direct"),
    ],
}


async def _patch_nav(client: EosClient, *, into: bool) -> None:
    key = "patch" if into else "live"
    for _ in range(2 if into else 1):
        await client.press_key(key, settle=0.2)


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))
    loader = ShowLoader(client)

    winners: dict[int, tuple[str, str]] = {}
    try:
        await _patch_nav(client, into=True)
        for ch, cands in CANDIDATES.items():
            print(f"\n=== channel {ch} ===")
            for manuf, model in cands:
                await client.newcmd(patch_type_command([ch], manuf, model))
                await asyncio.sleep(0.35)
                part = await loader.get_patch(ch, 1)
                got_m = (part.manufacturer if part else "") or ""
                got_md = (part.model if part else "") or ""
                resolved = "etc" in got_m.lower() and "dimmer" not in got_md.lower()
                tag = "<-- RESOLVED" if resolved else ""
                print(f"  try {manuf!r}/{model!r} -> {got_m} {got_md} {tag}")
                if resolved:
                    winners[ch] = (got_m, got_md)
                    break
        await _patch_nav(client, into=False)
    finally:
        await client.close()

    print("\n=== winners ===")
    for ch, (m, md) in winners.items():
        print(f"  chan {ch}: {m} {md}")
    missing = [c for c in CANDIDATES if c not in winners]
    if missing:
        print(f"  NO MATCH for channels: {missing} (none of the candidates hit)")


if __name__ == "__main__":
    asyncio.run(main())
