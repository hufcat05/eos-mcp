"""Key/display navigation (live-test backlog task #4).

Unit tests exercise `EosClient.set_display` / `open_tab` against the fake
server's display emulation, which REPLAYS captured Nomad traffic
(scripts/probe_key_display2-5.py, 2026-08-02) — echo-on-change with a
display prefix, silent idempotent presses, two-press Patch, held-[Tab]
tab focus landing on the console user regardless of sender.

Functional tests drive the MCP tool surface from the novice utterances
that motivated the feature (rule 8):

  "the console is stuck on some weird screen — get me back to normal"
      -> set_display('live', console_screen=True)  -> desk back on Live
  "show me the patch screen on the console"
      -> open_tab(12)                              -> verified via echo
  "pull up the color picker"
      -> open_tab(27)  -> honest: not confirmable over OSC, ask the human
"""

from __future__ import annotations

import pytest

from eos_mcp.eos_osc import EosClient
from eos_mcp.mcp_server import create_app, reset_state_for_tests

from ._fake_eos_server import FakeEosServer

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


@pytest.fixture
def display_server(fake_server: FakeEosServer) -> FakeEosServer:
    fake_server.emulate_displays()
    return fake_server


# ------------------------------------------------------------ EosClient unit


async def test_set_display_change_is_echo_verified(
    display_server: FakeEosServer,
) -> None:
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        echo = await client.set_display("blind")
        assert echo is not None and echo.startswith("BLIND:")
        assert display_server.displays[2] == "blind"


async def test_set_display_idempotent_press_returns_none(
    display_server: FakeEosServer,
) -> None:
    """Captured live: pressing a display key while already there echoes
    NOTHING — the client must report 'no change observed', not failure."""
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        assert await client.set_display("blind") is not None
        assert await client.set_display("blind", timeout=0.3) is None
        assert display_server.displays[2] == "blind"  # still there


async def test_set_display_patch_needs_two_presses(
    display_server: FakeEosServer,
) -> None:
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        echo = await client.set_display("patch")
        assert echo is not None and echo.startswith("Patch Channel:")
        assert display_server.displays[2] == "patch"


async def test_set_display_console_screen_moves_only_the_desk(
    display_server: FakeEosServer,
) -> None:
    """console_screen=True presses the key as /eos/user/-1: the DESK's
    display changes, ours does not (per-user isolation, verified live)."""
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        echo = await client.set_display("blind", console_screen=True)
        assert echo is not None and echo.startswith("BLIND:")
        assert display_server.displays[1] == "blind"  # console user moved
        assert display_server.displays.get(2, "live") == "live"  # ours didn't


async def test_set_display_rejects_unknown_and_playback_keys(
    display_server: FakeEosServer,
) -> None:
    """The display API can never reach GO (acts on the CONSOLE user's
    playback — verified hazard): only the three display keys are legal."""
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        with pytest.raises(ValueError, match="unknown display"):
            await client.set_display("go")
        with pytest.raises(ValueError, match="unknown display"):
            await client.set_display("spreadsheet")
        key_sends = [
            m.address for m in display_server.received if "/key/" in m.address
        ]
        assert key_sends == []  # nothing was pressed


async def test_open_tab_12_confirms_via_console_patch_prefix(
    display_server: FakeEosServer,
) -> None:
    """Tab focus lands on the CONSOLE user's screen even though our user-2
    connection sends the gesture; Patch announces itself on the line."""
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        echo = await client.open_tab(12)
        assert echo is not None and echo.startswith("Patch Channel:")
        assert display_server.focused_tab == 12
        assert display_server.displays[1] == "patch"  # console user
        assert display_server.displays.get(2, "live") == "live"  # not ours


async def test_open_tab_27_is_honest_about_silence(
    display_server: FakeEosServer,
) -> None:
    """Captured live: tab 27 (color picker) emits NOTHING over OSC — the
    gesture is sent but nothing can confirm it; None, never a false claim."""
    async with EosClient(
        display_server.host, display_server.port, user=2
    ) as client:
        assert await client.open_tab(27, timeout=0.3) is None
        assert display_server.focused_tab == 27


async def test_open_tab_rejects_nonpositive() -> None:
    client = EosClient("127.0.0.1", 65000, user=2)  # never connected
    with pytest.raises(ValueError, match="positive tab number"):
        await client.open_tab(0)


# ------------------------------------------------------- MCP tool functional


async def _connected_app(server: FakeEosServer):
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": server.host, "port": server.port}
    )
    return app


async def test_stuck_console_back_to_normal_screen(
    display_server: FakeEosServer,
) -> None:
    """Utterance: 'the console is stuck on some weird screen — get me back
    to normal.' Refinement: set_display('live', console_screen=True).
    Observable: the DESK returns to Live, verified by the change echo."""
    display_server.displays[1] = "blind"  # a session left the desk in Blind
    app = await _connected_app(display_server)
    try:
        result = _unwrap(
            await app.call_tool(
                "set_display", {"display": "live", "console_screen": True}
            )
        )
        assert result["verified"] is True
        assert result["echo"].startswith("LIVE:")
        assert "operator-visible" in result["scope"]
        assert display_server.displays[1] == "live"
    finally:
        await app.call_tool("disconnect_console", {})


async def test_show_me_the_patch_screen(display_server: FakeEosServer) -> None:
    """Utterance: 'show me the patch screen on the console.' Refinement:
    open_tab(12). Observable: desk focuses Patch; verified via its echo."""
    app = await _connected_app(display_server)
    try:
        result = _unwrap(await app.call_tool("open_tab", {"tab": 12}))
        assert result["verified"] is True
        assert display_server.focused_tab == 12
    finally:
        await app.call_tool("disconnect_console", {})


async def test_pull_up_the_color_picker_is_honest(
    display_server: FakeEosServer,
) -> None:
    """Utterance: 'pull up the color picker.' Refinement: open_tab(27).
    The tab emits nothing over OSC — the result must say the human at the
    desk is the only confirmation, never claim success."""
    app = await _connected_app(display_server)
    try:
        result = _unwrap(await app.call_tool("open_tab", {"tab": 27}))
        assert result["verified"] is False
        assert "person at the desk" in result["note"]
        assert display_server.focused_tab == 27
    finally:
        await app.call_tool("disconnect_console", {})


async def test_assistant_recovers_its_own_context(
    display_server: FakeEosServer,
) -> None:
    """The assistant-facing default: set_display('blind') moves OUR user's
    context only — the operator's screen must stay untouched."""
    app = await _connected_app(display_server)
    try:
        result = _unwrap(await app.call_tool("set_display", {"display": "blind"}))
        assert result["verified"] is True
        assert display_server.displays[2] == "blind"
        assert display_server.displays.get(1, "live") == "live"
    finally:
        await app.call_tool("disconnect_console", {})


def _unwrap(result: object) -> dict:
    if isinstance(result, dict):
        return result
    if isinstance(result, tuple) and len(result) == 2:
        _content, structured = result
        if isinstance(structured, dict):
            return structured
    raise AssertionError(f"unexpected call_tool result shape: {result!r}")
