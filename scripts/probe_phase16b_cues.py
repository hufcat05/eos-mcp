r"""Probe: build the six Phase-16b cue forms in scratch list 95 over OSC and
dump each cue's FULL base-chunk arg vector, so we can confirm the build syntax
produces the intended forms (rule 5) before encoding it in setup_phase16b.py.

Verifies over OSC what the live cue GET exposes: up/down time, up/down delay,
follow — and locates where HANG and the BLOCK flag land (unknown arg indices)
by building with distinct values and dumping every arg.

    .\.venv\Scripts\python.exe -m scripts.probe_phase16b_cues
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.eos_osc import EosClient

LIST = 95

# Known cue base-chunk arg layout (from probe_cue1_times.py).
FIELDS = {
    2: "label", 3: "up_ms", 4: "up_delay_ms", 5: "down_ms", 6: "down_delay_ms",
    20: "follow_ms",
}


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    c = EosClient(host, port=int(os.environ.get("EOS_PORT", "9000")), mode="1.0")
    await c.connect()
    print("ping", await c.ping(timeout=2.0))
    await c.go_live()

    async def cmd(s: str, pause: float = 0.4) -> None:
        await c.newcmd(s)
        await asyncio.sleep(pause)

    # clean slate
    await cmd(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await cmd("Go_To_Cue Out Time 0 #", 0.4)

    # 1+2  tracked move: base full, then move ONE channel (others track)
    await cmd("Chan 1 Thru 4 At Full #")
    await cmd(f"Record Cue {LIST} / 1 Label Base # #", 0.6)
    await cmd("Chan 2 At 50 #")
    await cmd(f"Record Cue {LIST} / 2 Label Move # #", 0.6)
    # 3  blocked
    await cmd("Chan 1 Thru 4 At Full #")
    await cmd(f"Record Cue {LIST} / 3 Label Blocked # #", 0.6)
    await cmd(f"Cue {LIST} / 3 Block #")
    # 4  custom up/down + delay
    await cmd(f"Record Cue {LIST} / 4 Label Times # #", 0.6)
    await cmd(f"Cue {LIST} / 4 Time 4 / 6 #")
    await cmd(f"Cue {LIST} / 4 Delay 1 #")
    # 5  default time (record, leave time alone)
    await cmd(f"Record Cue {LIST} / 5 Label Default # #", 0.6)
    # 6  follow
    await cmd(f"Record Cue {LIST} / 6 Label Follow # #", 0.6)
    await cmd(f"Cue {LIST} / 6 Follow 3 #")
    # 7  hang
    await cmd(f"Record Cue {LIST} / 7 Label Hang # #", 0.6)
    await cmd(f"Cue {LIST} / 7 Hang 2 #")

    # dump each cue's full arg vector
    for n in range(1, 8):
        got: list = []
        prefix = f"/eos/out/get/cue/{LIST}/"
        c.on(prefix, got.append)
        try:
            await c.send(f"/eos/get/cue/{LIST}/{n}/0")
            await asyncio.sleep(1.0)
        finally:
            c.off(prefix, got.append)
        print(f"\n=== cue {LIST}/{n} ===")
        base = [m for m in got if "/list/" in m.address and len(list(m.params)) > 10]
        if not base:
            print("  (no base chunk)")
            continue
        args = list(base[0].params)
        print(f"  nargs={len(args)}")
        for i, name in FIELDS.items():
            if i < len(args):
                print(f"    arg{i:>2} {name:<13}= {args[i]!r}")
        # full vector to locate hang(2000)/block flag
        print("   full:", [f"{i}:{a!r}" for i, a in enumerate(args)])

    await c.close()


if __name__ == "__main__":
    asyncio.run(main())
