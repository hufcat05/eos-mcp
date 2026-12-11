"""Functional tests for the diagnose_channel tool ("why is this light on?")
end-to-end through the real MCP surface, backed by a small STATEFUL fake
console that models per-cue channel levels and the active-cue push stream.

Covers the orchestration branches the pure trace_origin unit tests can't: the
active-cue cache warming from the console's on-CONNECT state dump (including
the bare completion-percent tick that clobbered the first implementation —
2026-07-09 manual-test failure), the movement-free steady path, the
consent-gated backward walk firing Go_To_Cue + reading levels, the set-here vs
tracking discrimination, cue restore, and the not-lit short-circuit. Mirrors
the live scenario verified in scripts/smoke_diagnose.py."""

from __future__ import annotations

import re

import pytest

from eos_mcp.mcp_server import create_app, get_state, reset_state_for_tests

from ._fake_eos_server import FakeEosServer

pytestmark = pytest.mark.asyncio

_GOTO = re.compile(r"Go_To_Cue (\d+) / ([\d.]+)")
_CHAN = re.compile(r"^Chan (\d+) #$")


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


def _setup_console(
    fake: FakeEosServer, levels: dict[int, dict[int, float]], start_cue: float
) -> dict:
    """Wire the fake to model a cue list on list 99. `levels` maps cue number ->
    {channel: level}. The console tracks a 'current cue' and answers channel
    selects with that cue's level. Emission shapes mirror the REAL console
    (probe_active_cue4/5/6, Nomad 3.3.8):

    - the on-CONNECT dump carries the CONSOLE user's active cue as numeric
      form + a bare completion-percent tick + text (the tick is the shape that
      clobbered the first parser);
    - /eos/subscribe re-emits NOTHING;
    - EVERY user-prefixed command re-emits the cue block for THAT OSC user's
      OWN playback context — 'no active cue' until that user fires a cue
      itself (this is the emission that blanked v1's cache mid-diagnostic and
      made it claim "no cue is running" on a parked console);
    - a cue CHANGE pushes numeric + text."""
    state = {"cue": start_cue}
    user_ctx: dict[str, float | None] = {"cue": None}  # OSC user 2's own context
    list_num = 99

    def _cue_forms(cue: float) -> list:
        return [
            (f"/eos/out/active/cue/{list_num}/{cue:g}", [1.0]),
            ("/eos/out/active/cue/text", [f"{list_num}/{cue:g} Cue{cue:g} # 5.0 100%"]),
        ]

    def _connect_dump() -> list:
        numeric, text = _cue_forms(state["cue"])
        # numeric, then the bare percent tick, then text — verbatim burst order.
        return [numeric, ("/eos/out/active/cue", [1.0]), text]

    fake.on_connect = _connect_dump
    fake.on("/eos/subscribe", lambda _m: [])  # the real console sends nothing

    def newcmd(msg):
        cmd = str(list(msg.params)[0]) if msg.params else ""
        prefixed = msg.address != "/eos/newcmd"
        out: list = []
        if prefixed:
            # the per-user cue-block re-emission (probe_active_cue6)
            uc = user_ctx["cue"]
            if uc is None:
                out += [
                    ("/eos/out/active/cue", [1.0]),
                    ("/eos/out/active/cue/text", [" 0.0 100%"]),
                ]
            else:
                out += _cue_forms(uc)
        goto = _GOTO.search(cmd)
        if goto:
            state["cue"] = float(goto.group(2))
            if prefixed:
                user_ctx["cue"] = state["cue"]
            return out + _cue_forms(state["cue"])
        chan = _CHAN.match(cmd)
        if chan:
            n = int(chan.group(1))
            lvl = levels.get(state["cue"], {}).get(n, 0)
            return out + [("/eos/out/active/chan", [f"{n}  [{lvl:g}] Dimmer @ 1"])]
        return out

    fake.on("/eos/newcmd", newcmd)

    # Cue-list enumeration for Sandbox.list_cues(): count + per-index chunks.
    nums = sorted(levels)
    fake.on(
        f"/eos/get/cue/{list_num}/count",
        lambda _m: [(f"/eos/out/get/cue/{list_num}/count", len(nums))],
    )

    def idx_handler(m):
        i = int(list(m.params)[0])
        num = nums[i]
        uid = f"u{num:g}"
        base = f"/eos/out/get/cue/{list_num}/{num:g}/0"
        return [
            (f"{base}/list/0/31", [0, uid, f"Cue{num:g}", 0, 0, -1, 0] + [0] * 24),
            (f"{base}/fx/list/0/2", [0, uid]),
            (f"{base}/links/list/0/2", [0, uid]),
            (f"{base}/actions/list/0/2", [0, uid]),
        ]

    fake.on(f"/eos/get/cue/{list_num}/index", idx_handler)
    return state


# Canonical tracked scene: chan 12 holds 100 in both cues (tracks), chan 10
# moves 100 -> 30 in cue 2, chan 20 is dark everywhere.
_LEVELS = {
    1.0: {10: 100, 11: 100, 12: 100, 13: 100},
    2.0: {10: 30, 11: 100, 12: 100, 13: 100},
}


async def _connect(fake: FakeEosServer):
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": fake.host, "port": fake.port}
    )
    return app


async def test_steady_channel_reports_tracking_and_warns_before_flicker(
    fake_server: FakeEosServer,
) -> None:
    _setup_console(fake_server, _LEVELS, start_cue=2.0)
    app = await _connect(fake_server)
    try:
        _c, payload = await app.call_tool("diagnose_channel", {"channel": 12})
    finally:
        await app.call_tool("disconnect_console", {})
    assert payload["status"] == "steady"
    assert payload["likely_cause"] == "tracking"
    assert payload["flicker_warning"] is True
    assert payload["active_cue"] == "99/2"
    # the no-flicker phase must NOT have fired any Go_To_Cue
    assert not any("Go_To_Cue" in c for c in fake_server.newcmds())


async def test_trace_finds_tracking_origin_and_restores(
    fake_server: FakeEosServer,
) -> None:
    _setup_console(fake_server, _LEVELS, start_cue=2.0)
    app = await _connect(fake_server)
    try:
        _c, payload = await app.call_tool(
            "diagnose_channel", {"channel": 12, "trace": True}
        )
        restored = get_state().client.active_cue
    finally:
        await app.call_tool("disconnect_console", {})
    assert payload["status"] == "traced"
    assert payload["tracking"] is True
    assert payload["origin_cue"] == "99/1"
    assert payload["reason"] in ("tracking", "origin_at_list_start")
    # the starting cue was restored (last Go_To_Cue was back to 99/2)
    assert restored == (99, 2.0)
    assert payload["restored_cue"] == "99/2"


async def test_trace_channel_set_in_active_cue_is_not_tracking(
    fake_server: FakeEosServer,
) -> None:
    # chan 10 = 30 in cue 2 but 100 in cue 1 -> it MOVED here, not tracking.
    _setup_console(fake_server, _LEVELS, start_cue=2.0)
    app = await _connect(fake_server)
    try:
        _c, payload = await app.call_tool(
            "diagnose_channel", {"channel": 10, "trace": True}
        )
    finally:
        await app.call_tool("disconnect_console", {})
    assert payload["reason"] == "set_here"
    assert payload["tracking"] is False
    assert payload["level"] == 30.0


async def test_dark_channel_short_circuits_not_lit(
    fake_server: FakeEosServer,
) -> None:
    _setup_console(fake_server, _LEVELS, start_cue=2.0)
    app = await _connect(fake_server)
    try:
        _c, payload = await app.call_tool("diagnose_channel", {"channel": 20})
    finally:
        await app.call_tool("disconnect_console", {})
    assert payload["status"] == "not_lit"
    assert payload["lit"] is False
    # not-lit stops before any flicker
    assert not any("Go_To_Cue" in c for c in fake_server.newcmds())


async def test_trace_with_no_active_cue_is_honest(
    fake_server: FakeEosServer,
) -> None:
    """Console is OUT (connect dump = bare tick + empty-head text) but a channel
    is lit by a source OSC can't see (manual/sub/park). The trace must return
    the honest no_active_cue answer — never invent a tracked origin."""
    # On-connect dump exactly as captured while the console was out.
    fake_server.on_connect = lambda: [
        ("/eos/out/active/cue", [1.0]),
        ("/eos/out/active/cue/text", [" 0.0 100%"]),
    ]
    fake_server.on("/eos/subscribe", lambda _m: [])

    def newcmd(msg):
        cmd = str(list(msg.params)[0]) if msg.params else ""
        chan = _CHAN.match(cmd)
        if chan:
            n = int(chan.group(1))
            lvl = 50 if n == 20 else 0  # chan 20 held up manually
            return [("/eos/out/active/chan", [f"{n}  [{lvl:g}] Dimmer @ 1"])]
        return []

    fake_server.on("/eos/newcmd", newcmd)
    app = await _connect(fake_server)
    try:
        _c, payload = await app.call_tool(
            "diagnose_channel", {"channel": 20, "trace": True}
        )
    finally:
        await app.call_tool("disconnect_console", {})
    assert payload["status"] == "no_active_cue"
    assert "submaster" in payload["message"]
    # it must not have replayed any cue looking for a phantom origin
    assert not any("Go_To_Cue" in c for c in fake_server.newcmds())
