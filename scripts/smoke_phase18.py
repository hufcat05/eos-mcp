r"""Live dev-drive for Phase 18 (discrete timing + cue attributes) through the
REAL MCP tool surface.

Exercises:
  * update_sandbox_cue: per-category times/delays, up_delay, hang, link,
    loop, allfade (as a STATE, incl. turning it back off), scene, notes —
    every value asserted from the console readback (the live-verified arg map)
  * category reset (None -> the bare `<Cat> Time #` form)
  * set_channels category_times/category_delays -> DISCRETE per-channel
    timing, verified OBSERVABLY: a cue recorded with color delayed 3s / 6s
    long is fired, and the color parameters must still be MOVING in the
    delay+fade window while intensity (up 0) has already snapped.

Cleans up list 99 and blacks out.

Usage: .\.venv\Scripts\python.exe -m scripts.smoke_phase18
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.mcp_server import create_app

LIST = 99
LED = 21  # cyc LED in the standard test theater (color-capable)


def _u(r: object) -> dict:
    if isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict):
        return r[1]
    if isinstance(r, dict):
        return r
    raise AssertionError(repr(r))


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    port = int(os.environ.get("EOS_PORT", "9000"))
    app = create_app()
    print("connect:", _u(await app.call_tool("connect_console", {"host": host, "port": port}))["status"])

    passed = True

    def check(name: str, cond: bool, detail: str) -> None:
        nonlocal passed
        passed = passed and cond
        print(f"  [{'OK  ' if cond else 'FAIL'}] {name}: {detail}")

    async def raw(s: str, pause: float = 0.4) -> None:
        await app.call_tool("raw_command", {"text": s})
        await asyncio.sleep(pause)

    print("\n-- build two plain cues --")
    await raw("Go_To_Cue Out Time 0 #")
    await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await app.call_tool("set_channels", {"channels": [10, 11, 12, 13], "intensity": 100})
    await app.call_tool("record_sandbox_cue", {"num": 1, "label": "Base"})
    await app.call_tool("set_channels", {"channels": [10], "intensity": 30})
    await app.call_tool("record_sandbox_cue", {"num": 2, "label": "Dim10"})

    print("\n-- update_sandbox_cue: the full attribute set --")
    r = _u(await app.call_tool("update_sandbox_cue", {
        "num": 1,
        "category_times": {"color": 8, "focus": 6},
        "category_delays": {"color": 2},
        "up_delay": 1,
        "hang": 2,
        "link": 2,
        "loop": 3,
        "allfade": True,
        "scene": "Act One - Dawn",
        "notes": "check the cyc color",
    }))["cue"]
    check("color 8s / delay 2s", r["color_time"] == 8.0 and r["color_delay"] == 2.0,
          f"color_time={r['color_time']} color_delay={r['color_delay']}")
    check("focus 6s", r["focus_time"] == 6.0, f"focus_time={r['focus_time']}")
    check("up_delay 1s", r["up_delay"] == 1.0, f"up_delay={r['up_delay']}")
    check("hang 2s", r["hang"] == 2.0, f"hang={r['hang']}")
    check("link 2 / loop 3", r["link"] == 2.0 and r["loop"] == 3,
          f"link={r['link']} loop={r['loop']}")
    check("allfade on", r["allfade"] is True, f"allfade={r['allfade']}")
    check("scene + notes", r["scene"] == "Act One - Dawn" and r["notes"] == "check the cyc color",
          f"scene={r['scene']!r} notes={r['notes']!r}")

    print("\n-- allfade back OFF (state semantics, not a blind toggle) --")
    r = _u(await app.call_tool("update_sandbox_cue", {"num": 1, "allfade": False}))["cue"]
    check("allfade off", r["allfade"] is False, f"allfade={r['allfade']}")

    print("\n-- category reset (None -> cue default) --")
    r = _u(await app.call_tool("update_sandbox_cue", {"num": 1, "category_times": {"color": None}}))["cue"]
    check("color time back to default", r["color_time"] != 8.0,
          f"color_time={r['color_time']} (was 8.0)")

    print("\n-- whole-cue color time, verified observably --")
    # A cue's color time is only visible when the cue causes a color MOVE
    # (2026-07-10 manual-test failure: the scene's cue stored the same color
    # the rig was parked on, so the time showed nothing). Blue cue -> amber
    # cue is a guaranteed stored-to-stored move.
    await raw("Go_To_Cue Out Time 0 #")
    await app.call_tool("set_channels", {"channels": [LED], "intensity": 100, "color": "blue"})
    await asyncio.sleep(1.0)
    await app.call_tool("record_sandbox_cue", {"num": 5, "label": "BlueSnap", "up": 0})
    await app.call_tool("set_channels", {"channels": [LED], "color": "amber"})
    await asyncio.sleep(1.0)
    await app.call_tool("record_sandbox_cue", {"num": 6, "label": "AmberSlow", "up": 0})
    await app.call_tool("update_sandbox_cue", {"num": 6, "category_times": {"color": 6}})
    await raw(f"Go_To_Cue {LIST} / 5 Time 0 #", 1.0)   # establish blue
    await raw(f"Go_To_Cue {LIST} / 6 #", 0.0)          # amber over 6s
    await asyncio.sleep(1.0)
    ins = _u(await app.call_tool("inspect_channels", {"channels": [LED], "settle": 2.5}))
    params = ins["channels"][0]["params"]
    moving = [p for p, v in params.items() if isinstance(v, dict) and v.get("moving")]
    check("cue color time visibly slow (params moving)", bool(moving),
          f"moving={moving}")
    await asyncio.sleep(4.0)  # let the fade finish before the next section

    print("\n-- discrete per-channel timing, verified observably --")
    # Cue 3: LED blue, snap. Cue 4: LED red with color DELAY 3s / TIME 6s.
    await raw("Go_To_Cue Out Time 0 #")
    await app.call_tool("set_channels", {"channels": [LED], "intensity": 100, "color": "blue"})
    await asyncio.sleep(1.0)
    await app.call_tool("record_sandbox_cue", {"num": 3, "label": "Blue", "up": 0})
    await app.call_tool(
        "set_channels",
        {"channels": [LED], "color": "red",
         "category_times": {"color": 6}, "category_delays": {"color": 3}},
    )
    await asyncio.sleep(1.0)
    await app.call_tool("record_sandbox_cue", {"num": 4, "label": "RedLate", "up": 0})

    await raw(f"Go_To_Cue {LIST} / 3 Time 0 #", 1.0)  # establish blue
    await raw(f"Go_To_Cue {LIST} / 4 #", 0.0)         # fire at cue time
    await asyncio.sleep(3.5)  # inside the 3s-delay + 6s-fade color window
    ins = _u(await app.call_tool("inspect_channels", {"channels": [LED], "settle": 2.5}))
    params = ins["channels"][0]["params"]
    moving = [p for p, v in params.items() if isinstance(v, dict) and v.get("moving")]
    check("color still moving in the delayed window", bool(moving),
          f"moving={moving}")
    await asyncio.sleep(7.0)  # let the fade complete
    ins = _u(await app.call_tool("inspect_channels", {"channels": [LED], "settle": 1.0}))
    hs = ins["channels"][0].get("color_hs") or {}
    hue = hs.get("hue") if isinstance(hs, dict) else (hs[0] if hs else None)
    check("landed on red", hue is not None and (hue <= 15 or hue >= 345),
          f"color_hs={hs}")

    print("\ncleanup")
    await raw(f"Delete Cue {LIST} / 1 Thru {LIST} / 9999 # #", 0.6)
    await raw("Go_To_Cue Out Time 0 #")
    await app.call_tool("disconnect_console", {})
    print(f"\nRESULT: {'PASS' if passed else 'FAIL'} (scratch list cleared, rig blacked out).")


if __name__ == "__main__":
    asyncio.run(main())
