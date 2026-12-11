r"""Phase 2 setup helper: patches channels and creates groups over OSC.

Usage (Nomad must be running with OSC RX TCP 9000, OSC TX enabled,
OSC 1.0 framing):

    .\.venv\Scripts\python.exe -m scripts.setup_phase2_patch

What it does:

1. Connects to Eos over OSC.
2. Navigates to the Patch display (double-tap of the Address/Patch key
   via OSC key emulation).
3. Sends /eos/newcmd strings to patch:
     - chan 5         -> address 101                (label: Lustr DSC)
     - chans 10..12   -> addresses 201..203         (labels: Mover 1..3)
     - chan 20 part 1 -> address 301                (label: Strip Body)
     - chan 20 part 2 -> address 351                (created with two
                                                     separate command-line
                                                     calls; Eos's parser
                                                     needs them split)
4. Returns to Live and records groups:
     - group 1  Conventionals  chans 1-4
     - group 5  Movers         chans 10-12
     - group 9  Mixed          chans 1, 5, 10, 20

We DO NOT change the fixture type via OSC. ETC's Type selector is a
softkey-driven UI and fixture profile names are version-sensitive. For
Phase 2 testing all we need is patched channels with addresses; the
Augment3D placement (done manually in the Augment3D tab) is what
validates the XYZ round-trip.

Env overrides: EOS_HOST, EOS_PORT, EOS_MODE.
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

# Patch commands. Each entry is sent as one /eos/newcmd call, then we
# pause briefly so Eos's UI can process before the next clears the
# command line. All channels stay as the default generic-dimmer profile
# - fixture-type selection is a softkey UI we don't drive over OSC.
PATCH_COMMANDS: tuple[str, ...] = (
    "Chan 1 Thru 4 At 1",                # conventional dimmers
    "Chan 5 At 101",                     # "Lustr"
    "Chan 10 Thru 12 At 201",            # "movers"
    "Chan 20 At 301",                    # multi-part part 1
    "Chan 20 Part 2",                    # create part 2
    "At 351",                            # part 2 -> address 351
    # Labels (spaces are fine; Eos consumes everything up to # as the label).
    "Chan 5 Label Lustr DSC",
    "Chan 10 Label Mover 1",
    "Chan 11 Label Mover 2",
    "Chan 12 Label Mover 3",
    "Chan 20 Label Strip Body",
)


# Groups - recorded from a channel selection in Live.
GROUP_COMMANDS: tuple[str, ...] = (
    "Chan 1 Thru 4 Record Group 1 Label Conventionals",
    "Chan 10 Thru 12 Record Group 5 Label Movers",
    "Chan 1 + 5 + 10 + 20 Record Group 9 Label Mixed",
)


async def _press(client: EosClient, key: str) -> None:
    """Emulate a single press-release of a console key over OSC."""
    await client.send(f"/eos/key/{key}", 1.0)
    await asyncio.sleep(0.02)
    await client.send(f"/eos/key/{key}", 0.0)


async def goto_patch(client: EosClient) -> None:
    """Navigate to the Patch display via a double-tap of Address/Patch."""
    await _press(client, "address")
    await asyncio.sleep(0.15)
    await _press(client, "address")
    await asyncio.sleep(0.25)


async def goto_live(client: EosClient) -> None:
    """Switch back to the Live display. Groups must be recorded from a
    channel selection in Live (not from Patch).
    """
    await _press(client, "live")
    await asyncio.sleep(0.25)


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    mode = os.environ.get("EOS_MODE", "1.0")

    print(f"connecting to {host}:{port} (OSC {mode}) ...")
    client = EosClient(host, port=port, mode=mode)
    await client.connect()
    print("connected; ping:", await client.ping(timeout=2.0))

    try:
        print("switching to Patch display ...")
        await goto_patch(client)

        for cmd in PATCH_COMMANDS:
            line = f"{cmd} #"
            print(f"  patch  -> /eos/newcmd  {line!r}")
            await client.send("/eos/newcmd", line)
            await asyncio.sleep(0.35)

        print()
        print("switching to Live display for group recording ...")
        await goto_live(client)
        # Clear any leftover selection first so Record uses only our chans.
        await client.send("/eos/newcmd", "Clear #")
        await asyncio.sleep(0.2)

        for cmd in GROUP_COMMANDS:
            line = f"{cmd} #"
            print(f"  group  -> /eos/newcmd  {line!r}")
            await client.send("/eos/newcmd", line)
            await asyncio.sleep(0.5)

        print()
        print("Done. Now manually add Augment3D positions for chans 5, 10-12")
        print("(Browser > Augment3D, drag the fixtures into the 3D view).")
        print("Then run: python -m scripts.smoke_phase2")
    finally:
        await client.close()
        print("closed")


if __name__ == "__main__":
    asyncio.run(main())
