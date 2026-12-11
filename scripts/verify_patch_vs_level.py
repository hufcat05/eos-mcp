r"""Live verification of the patch-vs-level fix through the REAL tools.

The owner's scenario: patch chan 62, set it to 75%, then "remove the
fixture". The unpatch must (a) clear the fixture, (b) NOT crash on the
flaky bare readback, (c) REPORT the residual 75% level with a warning, and
(d) optionally release it with release_level=true.

Usage: .\.venv\Scripts\python.exe -m scripts.verify_patch_vs_level
"""

from __future__ import annotations

import asyncio
import os

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}: {name}  {detail}")


def unwrap(res) -> dict:
    s = res[1] if isinstance(res, tuple) else res
    if isinstance(s, dict) and "result" in s:
        return s["result"]
    return s


async def main() -> None:
    host = os.environ.get("EOS_HOST", "127.0.0.1")
    reset_state_for_tests()
    app = create_app()
    get_state()
    await app.call_tool("connect_console", {"host": host})

    # clean start (also proves unpatch on an already-unpatched/levelled chan
    # doesn't crash — the original failure)
    print("=== 0. unpatch a possibly-leftover 62 (must not crash) ===")
    try:
        r0 = unwrap(await app.call_tool("unpatch_fixture", {"channels": [62]}))
        check("unpatch never crashes on the readback", True, f"(ok={r0['ok']})")
    except Exception as exc:  # noqa: BLE001
        check("unpatch never crashes on the readback", False, f"({str(exc)[:80]})")
    await app.call_tool("raw_command", {"text": "Chan 62 At Out"})

    print("\n=== 1. patch 62 + set 75% ===")
    await app.call_tool("patch_fixture", {
        "channels": [62], "manufacturer": "Martin",
        "model": "Mac Aura Standard", "address": 450})
    await app.call_tool("set_channels", {"channels": [62], "intensity": 75})
    await asyncio.sleep(0.4)

    print("=== 2. unpatch (fixture gone, level should be REPORTED at 75%) ===")
    r = unwrap(await app.call_tool("unpatch_fixture", {"channels": [62]}))
    ch = r["channels"][0]
    check("fixture cleared", ch["cleared"] is True)
    check("residual level reported = 75", ch["live_level"] == 75.0, f"(got {ch['live_level']})")
    check("warned about patch-vs-level", any("still holds a live level" in w for w in r["warnings"]),
          f"({[w[:60] for w in r['warnings']]})")

    print("=== 3. re-patch + 75%, then unpatch with release_level=true ===")
    await app.call_tool("patch_fixture", {
        "channels": [62], "manufacturer": "Martin",
        "model": "Mac Aura Standard", "address": 450})
    await app.call_tool("set_channels", {"channels": [62], "intensity": 75})
    await asyncio.sleep(0.4)
    r2 = unwrap(await app.call_tool(
        "unpatch_fixture", {"channels": [62], "release_level": True}
    ))
    ch2 = r2["channels"][0]
    check("released_level flag set", r2["released_level"] is True)
    check("level cleared to 0 after release", ch2["live_level"] in (0.0, None),
          f"(got {ch2['live_level']})")

    print("\n=== cleanup ===")
    await app.call_tool("raw_command", {"text": "Chan 62 At Out"})
    await app.call_tool("raw_command", {"text": "Go_To_Cue Out Time 0"})
    await app.call_tool("disconnect_console", {})

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed)")


if __name__ == "__main__":
    asyncio.run(main())
