"""Multicell cell-aware tooling (live-test backlog task #1).

Unit tests cover the cell-selection builders (exact live-verified command
strings) and the cell sampler against the fake server's multicell
emulation, which replays CAPTURED Nomad traffic (probe_multicell{,2,3},
2026-08-02): per-cell readback via selection implicit-output, the
'Channel List is Empty' rejection that doubles as multicell detection,
change-only wheel emission, and the master-Intens-is-independent trap.

Functional tests drive the MCP tool surface from the novice utterances
that motivated the task (rule 8):

  "why does the light bar look half stuck on?"
      -> inspect_channels auto-samples cells -> per-cell truth + the
         master-readback warning (never 'the bar is dark')
  "light up just the first three cells of the bar"
      -> set_channels(channels=[96], cells=[1,2,3], ...) + latching note
"""

from __future__ import annotations

import pytest

from eos_mcp.eos_fixture import (
    ChannelSet,
    build_set_commands,
    format_cell_selection,
)
from eos_mcp.mcp_server import (
    _sample_cells,
    create_app,
    get_state,
    reset_state_for_tests,
)

from ._fake_eos_server import FakeEosServer


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


@pytest.fixture
def bar_server(fake_server: FakeEosServer) -> FakeEosServer:
    fake_server.emulate_multicell(chan=96, cells=18)
    return fake_server


# ------------------------------------------------------------------- builders


def test_format_cell_selection_collapses_runs() -> None:
    assert format_cell_selection([1, 2, 3]) == "Cell 1 Thru 3"
    assert format_cell_selection([1, 3, 5]) == "Cell 1 + 3 + 5"
    assert format_cell_selection([2]) == "Cell 2"


def test_format_cell_selection_rejects_master_zero() -> None:
    with pytest.raises(ValueError, match="start at 1"):
        format_cell_selection([0, 1])


def test_build_set_commands_with_cells_multi_channel() -> None:
    """The exact multi-channel form verified live (probe_multicell3):
    `Chan 96 + 97 Cell 1 Thru 3 At 50 #` lands on both bars."""
    cs = ChannelSet(channels=[96, 97], cells=[1, 2, 3], intensity=50)
    assert build_set_commands(cs) == ["Chan 96 + 97 Cell 1 Thru 3 At 50 #"]


def test_build_set_commands_cells_color_rides_cell_clause() -> None:
    """Color is its own command AND keeps the cell clause — Hue/Sat on a
    cell selection verified live 2026-08-02."""
    from eos_mcp.eos_color import HueSat

    cs = ChannelSet(
        channels=[96], cells=[2], intensity=80, color=HueSat(120.0, 100.0)
    )
    cmds = build_set_commands(cs)
    assert cmds[0] == "Chan 96 Cell 2 At 80 #"
    assert cmds[1] == "Chan 96 Cell 2 Hue 120 Saturation 100 #"


# -------------------------------------------------------------- cell sampler


async def _client(server: FakeEosServer):
    from eos_mcp.eos_osc import EosClient

    c = EosClient(server.host, server.port, user=2)
    await c.connect()
    return c


@pytest.mark.asyncio
async def test_sample_cells_reads_each_cells_own_values(
    bar_server: FakeEosServer,
) -> None:
    """Distinct per-cell levels read back exactly (the round-1 experiment:
    cells at 10/20/30 report themselves, not the master)."""
    for k, level in ((1, 10), (2, 20), (3, 30)):
        bar_server.bars[96]["cells"][k]["Intens"] = float(level)
    client = await _client(bar_server)
    try:
        samples, count = await _sample_cells(client, 96, cells=[1, 2, 3], settle=0.05)
    finally:
        await client.close()
    assert [(s["cell"], s["intensity"]) for s in samples] == [
        (1, 10.0), (2, 20.0), (3, 30.0)
    ]
    assert count is None  # explicit list: no end-of-bar walk


@pytest.mark.asyncio
async def test_sample_cells_walk_discovers_count_and_stops(
    bar_server: FakeEosServer,
) -> None:
    client = await _client(bar_server)
    try:
        samples, count = await _sample_cells(client, 96, max_cells=24, settle=0.05)
    finally:
        await client.close()
    assert count == 18  # rejection past the end = discovered count
    assert len(samples) == 18


@pytest.mark.asyncio
async def test_sample_cells_on_non_multicell_returns_empty(
    bar_server: FakeEosServer,
) -> None:
    """Cell 1 on a plain channel is rejected ('Channel List is Empty') —
    the walk reports 'not multicell', it never fabricates cells."""
    client = await _client(bar_server)
    try:
        samples, count = await _sample_cells(client, 5, max_cells=24, settle=0.05)
    finally:
        await client.close()
    assert samples == []
    assert count == 0


@pytest.mark.asyncio
async def test_sample_cells_equal_values_carry_forward(
    bar_server: FakeEosServer,
) -> None:
    """The wheel stream emits CHANGES only: two cells at the same level
    produce silence for the second — the sampler must carry state forward,
    not report the second cell as unknown."""
    for k in (1, 2):
        bar_server.bars[96]["cells"][k]["Intens"] = 42.0
    client = await _client(bar_server)
    try:
        samples, _ = await _sample_cells(client, 96, cells=[1, 2], settle=0.05)
    finally:
        await client.close()
    assert [s["intensity"] for s in samples] == [42.0, 42.0]


# ------------------------------------------------------- MCP tool functional


async def _connected_app(server: FakeEosServer):
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": server.host, "port": server.port}
    )
    # rig-staleness probe would fire live patch reads; keep the fake simple
    state = get_state()
    state.settings = state.settings.model_copy(update={"query_timeout": 0.3})
    return app


@pytest.mark.asyncio
async def test_why_does_the_bar_look_half_stuck_on(
    bar_server: FakeEosServer,
) -> None:
    """Utterance: 'why does the light bar look half stuck on?' Refinement:
    inspect_channels([96]) — auto-detects multicell, reports the per-cell
    truth (cells 1-9 lit, 10-18 out) and warns that the master intensity
    is not the bar's output. The old behavior — 'the bar is dark' from the
    master's 0 — is the bug this guards against."""
    for k in range(1, 10):
        bar_server.bars[96]["cells"][k]["Intens"] = 100.0
    for k in range(10, 19):
        bar_server.bars[96]["cells"][k]["Intens"] = 0.0
    app = await _connected_app(bar_server)
    try:
        result = _unwrap(
            await app.call_tool(
                "inspect_channels",
                {"channels": [96], "settle": 0.1, "max_cells": 24},
            )
        )
    finally:
        await app.call_tool("disconnect_console", {})
    entry = result["channels"][0]
    assert entry["multicell"] is True
    assert entry["cell_count"] == 18
    lit = [c["cell"] for c in entry["cells"] if c["intensity"] == 100.0]
    dark = [c["cell"] for c in entry["cells"] if c["intensity"] == 0.0]
    assert lit == list(range(1, 10))
    assert dark == list(range(10, 19))
    assert "does not reflect" in entry["note"]


@pytest.mark.asyncio
async def test_inspect_plain_channel_stays_plain(
    bar_server: FakeEosServer,
) -> None:
    """A dimmer must not grow cell fields — detection is the rejection."""
    app = await _connected_app(bar_server)
    try:
        result = _unwrap(
            await app.call_tool(
                "inspect_channels", {"channels": [5], "settle": 0.1}
            )
        )
    finally:
        await app.call_tool("disconnect_console", {})
    entry = result["channels"][0]
    assert "multicell" not in entry
    assert "cells" not in entry


@pytest.mark.asyncio
async def test_light_up_just_the_first_three_cells(
    bar_server: FakeEosServer,
) -> None:
    """Utterance: 'light up just the first three cells of the bar.'
    Refinement: set_channels(channels=[96], cells=[1,2,3], intensity=80).
    Observable: the verified command lands, the bar's cells change, and
    the result carries the latching guidance."""
    app = await _connected_app(bar_server)
    try:
        result = _unwrap(
            await app.call_tool(
                "set_channels",
                {"channels": [96], "cells": [1, 2, 3], "intensity": 80},
            )
        )
    finally:
        await app.call_tool("disconnect_console", {})
    assert "Chan 96 Cell 1 Thru 3 At 80 #" in result["commands"]
    assert all(
        bar_server.bars[96]["cells"][k]["Intens"] == 80.0 for k in (1, 2, 3)
    )
    assert bar_server.bars[96]["cells"][4]["Intens"] == 100.0  # untouched
    assert any("LATCH" in n for n in result.get("notes", []))


def _unwrap(result: object) -> dict:
    if isinstance(result, dict):
        return result
    if isinstance(result, tuple) and len(result) == 2:
        _content, structured = result
        if isinstance(structured, dict):
            return structured
    raise AssertionError(f"unexpected call_tool result shape: {result!r}")
