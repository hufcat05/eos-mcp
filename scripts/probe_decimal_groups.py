r"""Probe: how does Eos serve DECIMAL group numbers over /eos/get/group?

Background (live finding 2026-08-01, real console — see
docs/eos-osc-findings.md "Decimal (sub-)group numbers"): consoles use
decimal group numbers as sub-selections of a parent group, they are real
command-line targets, and a console's group_count includes them — but our
loader returned only the integer ones. Hypothesis: the index enumeration
serves them fine and our parser drops them (_GROUP_ADDR matches integers
only).

The scratch groups below (97, 97.1, 97.21, 97.31) are arbitrary numbers on
the bundled test rig's dimmers — one integer control plus one- and
two-digit fractional forms. Nothing here is venue-specific.

Rule-5 discipline: this probe REPLICATES the consumer's exact sequence
(ShowLoader.load_groups: count, then /eos/get/group/index <i> collecting
2 chunks per index) and captures every /eos/out/get/group/* reply
VERBATIM so unit fixtures replay real traffic, not a mental model.

Run against a local Nomad (default 127.0.0.1:9000):
    .venv\Scripts\python.exe scripts\probe_decimal_groups.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eos_mcp.eos_osc import EosClient  # noqa: E402
from eos_mcp.eos_show import ShowLoader  # noqa: E402

HOST = "127.0.0.1"
PORT = 9000
CAPTURE = Path(__file__).with_name("decimal_groups_capture.json")

# scratch groups far from anything real; one integer control + fractional forms
PROBE_GROUPS = [
    ("Record Group 97 #", "97"),          # integer control
    ("Record Group 97.1 #", "97.1"),      # quadrant style
    ("Record Group 97.21 #", "97.21"),    # half style
    ("Record Group 97.31 #", "97.31"),    # third style
]
SELECTS = ["Chan 1 + 2 ", "Chan 1 ", "Chan 2 ", "Chan 1 + 2 + 3 "]


async def main() -> None:
    c = EosClient(HOST, port=PORT, mode="1.0")
    await c.connect()
    print("ping:", await c.ping(timeout=3.0))
    await c.subscribe(True)
    await c.go_live()

    captured: list[dict] = []

    def catcher(m) -> None:
        addr = getattr(m, "address", "?")
        if addr.startswith("/eos/out/get/group"):
            rec = {"address": addr, "params": list(m.params)}
            captured.append(rec)
            print(f"  RX {addr}  {list(m.params)}")

    c.on("/eos/out/", catcher)

    async def count() -> None:
        print("TX /eos/get/group/count")
        await c.send("/eos/get/group/count")
        await asyncio.sleep(1.0)

    print("\n=== baseline count ===")
    await count()

    print("\n=== create probe groups (integer control + 3 decimal forms) ===")
    for (record, num), select in zip(PROBE_GROUPS, SELECTS, strict=True):
        cmd = select + record
        print("TX newcmd:", cmd)
        try:
            await c.newcmd(cmd, verify=True)
        except Exception as exc:  # noqa: BLE001 — a probe reports, never hides
            print(f"  !! {num}: {exc}")
        await asyncio.sleep(0.4)
    label = "Group 97.31 Label Probe_Third #"
    print("TX newcmd:", label)
    await c.newcmd(label, verify=True)
    await asyncio.sleep(0.4)

    print("\n=== count after create ===")
    await count()

    print("\n=== consumer sequence: index enumeration (loader replica) ===")
    captured.clear()
    await c.send("/eos/get/group/count")
    await asyncio.sleep(1.0)
    n = None
    for rec in captured:
        if rec["address"] == "/eos/out/get/group/count":
            n = int(rec["params"][0])
    print("count =", n)
    if n:
        for i in range(n):
            await c.send("/eos/get/group/index", i)
            await asyncio.sleep(0.35)

    print("\n=== direct gets by number ===")
    for form in ("/eos/get/group/97.21", "/eos/get/group/97.31"):
        print("TX", form)
        await c.send(form)
        await asyncio.sleep(1.0)

    CAPTURE.write_text(json.dumps(captured, indent=1), encoding="utf-8")
    print("verbatim capture ->", CAPTURE)

    print("\n=== current ShowLoader behavior on this state ===")
    loader = ShowLoader(c)
    groups = await loader.load_groups()
    print(f"loader returned {len(groups)} groups: {[g.num for g in groups]}")

    print("\n=== cleanup (delete probe groups; confirm is double # in ONE cmd) ===")
    for _, num in reversed(PROBE_GROUPS):
        cmd = f"Delete Group {num} # #"
        print("TX newcmd:", cmd)
        try:
            await c.newcmd(cmd, verify=True)
        except Exception as exc:  # noqa: BLE001
            print(f"  !! delete {num}: {exc}")
        await asyncio.sleep(0.4)
    await count()

    await c.close()
    print("done")


asyncio.run(main())
