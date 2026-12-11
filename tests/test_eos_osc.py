"""Unit tests for `eos_mcp.eos_osc.EosClient`.

All tests run against `FakeEosServer` over a real TCP loopback socket, so
the OSC framing is exercised end-to-end without depending on Nomad.
"""

from __future__ import annotations

import asyncio

import pytest

from eos_mcp.eos_osc import (
    EosClient,
    EosNotConnectedError,
    EosQueryTimeoutError,
)

from ._fake_eos_server import FakeEosServer

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------- resilience


async def test_reconnects_after_board_drops_link(fake_server: FakeEosServer) -> None:
    """The exact failure that bit a live session: the board drops the TCP
    link. The next operation must transparently reconnect, not report a
    phantom success."""
    client = EosClient(fake_server.host, fake_server.port, default_query_timeout=1.0)
    await client.connect()
    try:
        assert await client.ping(timeout=1.0)  # healthy

        # board drops the connection (still listening) — like an OSC restart
        await fake_server.drop_connections()
        for _ in range(50):  # let the receive loop notice the drop
            if not client.connected:
                break
            await asyncio.sleep(0.02)
        assert client.connected is False, "drop should mark the link unhealthy"

        # next op heals it
        token = await client.ping(timeout=1.0)
        assert token
        assert client.connected is True
    finally:
        await client.close()


async def test_send_heals_a_dropped_connection(fake_server: FakeEosServer) -> None:
    received_before = len(fake_server.received)
    client = EosClient(fake_server.host, fake_server.port, default_query_timeout=1.0)
    await client.connect()
    try:
        await fake_server.drop_connections()
        await asyncio.sleep(0.1)
        # a plain send must not silently vanish — it reconnects and delivers
        await client.send("/eos/newcmd", "Chan 1 At 50 #")
        await asyncio.sleep(0.1)
        cmds = [m for m in fake_server.received if m.address == "/eos/newcmd"]
        assert cmds, "command should reach the board after reconnect"
        assert len(fake_server.received) > received_before
    finally:
        await client.close()


async def test_reconnect_resubscribes(fake_server: FakeEosServer) -> None:
    """A reconnect must restore the push subscription, or notifications would
    silently stop after a blip."""
    client = EosClient(fake_server.host, fake_server.port, default_query_timeout=1.0)
    await client.connect()
    try:
        await client.subscribe(True)
        await asyncio.sleep(0.05)
        subs_before = sum(1 for m in fake_server.received if m.address == "/eos/subscribe")
        await fake_server.drop_connections()
        await asyncio.sleep(0.1)
        await client.ping(timeout=1.0)  # triggers reconnect
        await asyncio.sleep(0.05)
        subs_after = sum(1 for m in fake_server.received if m.address == "/eos/subscribe")
        assert subs_after > subs_before, "reconnect should re-send /eos/subscribe"
    finally:
        await client.close()


async def test_reconnect_fails_clearly_when_board_unreachable(
    fake_server: FakeEosServer,
) -> None:
    """If the board is truly gone, operations must raise a clear error — never
    pretend to succeed."""
    client = EosClient(
        fake_server.host, fake_server.port,
        connect_timeout=0.5, default_query_timeout=0.5,
    )
    client.max_reconnect_attempts = 2
    await client.connect()
    await fake_server.stop()  # board fully gone
    await asyncio.sleep(0.1)
    with pytest.raises(EosNotConnectedError):
        await client.send("/eos/newcmd", "Chan 1 At 50 #")
    await client.close()


# --------------------------------------------------------------------- command verify


async def test_newcmd_verify_raises_on_console_rejection(fake_server: FakeEosServer) -> None:
    from eos_mcp.eos_osc import EosCommandError

    fake_server.on(
        "/eos/newcmd",
        lambda _m: [("/eos/out/cmd", ["LIVE: Macro 9999 Error : Macro Does Not Exist", 1])],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(EosCommandError, match="rejected"):
            await client.newcmd("Macro 9999 #", verify=True, timeout=1.0)


async def test_newcmd_verify_ok_on_success_echo(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/newcmd",
        lambda _m: [("/eos/out/cmd", ["LIVE: Chan 1 @ 50 #", 0])],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        # must NOT raise on a clean echo
        await client.newcmd("Chan 1 At 50 #", verify=True, timeout=1.0)


async def test_newcmd_verify_no_echo_does_not_raise(fake_server: FakeEosServer) -> None:
    # no /eos/newcmd echo configured -> can't confirm -> don't claim failure
    async with EosClient(fake_server.host, fake_server.port) as client:
        await client.newcmd("Chan 1 At 50 #", verify=True, timeout=0.3)


async def test_newcmd_verify_raises_on_reinterpretation(fake_server: FakeEosServer) -> None:
    """Eos can silently REINTERPRET an unknown keyword as a different valid
    command (verified live: 'Frobnicate 12 #' ran as 'Chan 12 #', NO error).
    The echo not containing our command is the only tell. (Slow-ish test by
    design: the unmatched echo only becomes a verdict after the deadline +
    one grace extension, so a merely-late genuine echo can't false-raise.)"""
    from eos_mcp.eos_osc import EosCommandError

    fake_server.on(
        "/eos/newcmd",
        lambda _m: [("/eos/out/cmd", ["LIVE: Cue  80 : Chan 12 #", 0])],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(EosCommandError, match="reinterpreted"):
            await client.newcmd("Frobnicate 12 #", verify=True, timeout=0.4)


async def test_verify_skips_stale_echo_of_previous_command(fake_server: FakeEosServer) -> None:
    """A LATE echo from an earlier command (observed live) must not be
    attributed to the current verify — neither as its success nor failure."""
    fake_server.on(
        "/eos/newcmd",
        lambda _m: [
            # stale echo of the earlier unverified command arrives first...
            ("/eos/out/cmd", ["LIVE: Chan 5 @ 10 #", 0]),
            # ...then the genuine echo of the verified command
            ("/eos/out/cmd", ["LIVE: Cue  99 / 1 : Record Cue 99 / 1 #", 0]),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        await client.newcmd("Chan 5 At 10 #")  # unverified; lands in recent
        # must NOT raise: the stale 'Chan 5' echo is classified and skipped
        await client.newcmd("Record Cue 99 / 1 # #", verify=True, timeout=1.0)


async def test_verify_survives_late_reinterpretation_echo_of_previous(
    fake_server: FakeEosServer,
) -> None:
    """THE live-observed race: a previous command's REINTERPRETATION echo
    ('Chan 12 #' from 'Frobnicate 12 #') lands inside the NEXT command's
    verify window. It matches neither current nor recent — it must be held
    as suspicious, then CLEARED by the genuine echo, not raised."""
    fake_server.on(
        "/eos/newcmd",
        lambda _m: [
            ("/eos/out/cmd", ["LIVE: Cue  80 : Chan 12 #", 0]),
            ("/eos/out/cmd", ["LIVE: Cue  80 : Go To Cue Out Time 0:00 #", 0]),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        # must NOT raise: the unmatched echo is superseded by our genuine one
        await client.newcmd("Go_To_Cue Out Time 0 #", verify=True, timeout=1.0)


async def test_verify_ignores_display_state_echoes(fake_server: FakeEosServer) -> None:
    """Key presses / cleared lines echo with EMPTY command text — they are
    never conclusive and never suspicious."""
    fake_server.on(
        "/eos/newcmd",
        lambda _m: [
            ("/eos/out/cmd", ["BLIND: Cue  99 / 1 : ", 0]),  # display-state only
            ("/eos/out/cmd", ["LIVE: Chan 7 @ 50 #", 0]),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        await client.newcmd("Chan 7 At 50 #", verify=True, timeout=1.0)


async def test_newcmd_verify_raises_on_pending_confirm(fake_server: FakeEosServer) -> None:
    """A 'Please Confirm' echo means the command did NOT commit."""
    from eos_mcp.eos_osc import EosCommandError

    fake_server.on(
        "/eos/newcmd",
        lambda _m: [("/eos/out/cmd", ["LIVE: Cue  99 / 1 : Record Cue 99 / 1  Please Confirm", 0])],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(EosCommandError, match="confirm"):
            await client.newcmd("Record Cue 99 / 1 #", verify=True, timeout=1.0)


async def test_echo_matches_command_real_formats() -> None:
    """Echo-match heuristic against REAL console echo rewrites (captured
    live): underscores->spaces, At->@, selection-context prefixes, label
    text containing a colon, and the reinterpretation case."""
    from eos_mcp.eos_osc import _echo_matches_command

    ok = _echo_matches_command
    assert ok("LIVE: Cue  80 : Chan 10 @ 50 #", "Chan 10 At 50 #")
    # an echo that did NOT rewrite underscores (e.g. a test double) also matches
    assert ok("LIVE: Go_To_Cue 99 / 2 #", "Go_To_Cue 99 / 2 #")
    assert ok("LIVE: Cue  80 : Go To Cue Out Time 0:00 #", "Go_To_Cue Out Time 0 #")
    assert ok("LIVE: Delete Cue 99 / 1 Thru 99 / 9999 #", "Delete Cue 99 / 1 Thru 99 / 9999 # #")
    assert ok("LIVE: Cue  99 / 1 : Record Cue 99 / 1 #", "Record Cue 99 / 1 # #")
    assert ok("LIVE: Sub 90 @ 0 #", "Sub 90 At 0 #")
    # a label containing ': ' must not false-positive the mismatch check
    assert ok("LIVE: Cue  99 / 1 : Cue 99 / 1 Label Act 1: Sunset #",
              "Cue 99 / 1 Label Act 1: Sunset #")
    # raw command starting with At (echoed as @)
    assert ok("LIVE: Chan 5 : @ Full #", "At Full #")
    # numeric/unjudgeable first tokens are not checked
    assert ok("LIVE: Chan 50 #", "50 #")
    # the live-verified reinterpretation: Frobnicate ran as Chan
    assert not ok("LIVE: Cue  80 : Chan 12 #", "Frobnicate 12 #")


async def test_active_cue_cache_parses_real_console_sequences() -> None:
    """The active-cue cache must survive the REAL emission sequences captured
    from Nomad 3.3.8 (scripts/probe_active_cue4/5, 2026-07-09). The original
    crafted test encoded a wrong model (bare address = "no cue") and passed
    while the live console broke: the on-connect dump sends a bare
    completion-percent tick right AFTER the numeric form, which clobbered the
    cache to None while parked on a cue. These sequences are replayed verbatim
    from the probe logs — do not 'simplify' them back to the imagined model."""
    from pythonosc.osc_message_builder import OscMessageBuilder

    def msg(address: str, *args: object):
        b = OscMessageBuilder(address=address)
        for a in args:
            b.add_arg(a)
        return b.build()

    c = EosClient()  # no connection needed — exercise the handler directly
    assert c.active_cue is None

    # --- on-CONNECT dump while parked on 99/2 (the 2026-07-09 regression):
    # numeric form, then a bare percent tick ~15ms later, then text.
    c._note_active_cue(msg("/eos/out/active/cue/99/2", 1.0))
    c._note_active_cue(msg("/eos/out/active/cue", 1.0))  # tick, NOT "no cue"
    c._note_active_cue(msg("/eos/out/active/cue/text", "99/2 Move10 # 5.0 100%"))
    assert c.active_cue == (99, 2.0), "bare percent tick must not clobber"

    # --- live cue-change push (numeric + text, no bare).
    c._note_active_cue(msg("/eos/out/active/cue/99/1", 1.0))
    c._note_active_cue(msg("/eos/out/active/cue/text", "99/1 AllUp # 5.0 100%"))
    assert c.active_cue == (99, 1.0)

    # --- Go_To_Cue Out: bare tick + text with an EMPTY list/num head — the
    # text (not the bare form) is what signals "no cue active".
    c._note_active_cue(msg("/eos/out/active/cue", 1.0))
    assert c.active_cue == (99, 1.0), "bare alone must not clear"
    c._note_active_cue(msg("/eos/out/active/cue/text", " 0.0 100%"))
    assert c.active_cue is None

    # --- connect dump while the console is OUT: bare + empty-head text only.
    c._note_active_cue(msg("/eos/out/active/cue", 1.0))
    c._note_active_cue(msg("/eos/out/active/cue/text", " 0.0 100%"))
    assert c.active_cue is None

    # --- text alone can also SET (it is authoritative both ways).
    c._note_active_cue(msg("/eos/out/active/cue/text", "99/2 Move10 # 5.0 100%"))
    assert c.active_cue == (99, 2.0)

    # --- fractional cue numbers via the address form.
    c._note_active_cue(msg("/eos/out/active/cue/1/2.5", 1.0))
    assert c.active_cue == (1, 2.5)

    # --- malformed text params never clobber a good value.
    c._note_active_cue(msg("/eos/out/active/cue/text"))
    c._note_active_cue(msg("/eos/out/active/cue/text", "garbage/x y"))
    assert c.active_cue == (1, 2.5)


# --------------------------------------------------------------------- user isolation


async def test_user_routing_addresses(fake_server: FakeEosServer) -> None:
    """With a dedicated user, command + key traffic is user-prefixed
    (verified live: per-user command line, echo, and display context)."""
    async with EosClient(fake_server.host, fake_server.port, user=2) as client:
        assert client.newcmd_address == "/eos/user/2/newcmd"
        assert client.cmd_echo_address == "/eos/out/user/2/cmd"
        assert client.key_address("live") == "/eos/user/2/key/live"
        await client.newcmd("Chan 1 At 50 #")
        await client.press_key("live")
    addrs = [m.address for m in fake_server.received]
    assert "/eos/user/2/newcmd" in addrs
    assert "/eos/user/2/key/live" in addrs
    assert "/eos/newcmd" not in addrs


async def test_user_verify_listens_on_per_user_echo(fake_server: FakeEosServer) -> None:
    """verify must catch a rejection echoed on the per-user address (the fake
    mirrors route-provided /eos/out/cmd echoes to the user address, like the
    real console echoes on both)."""
    from eos_mcp.eos_osc import EosCommandError

    fake_server.on(
        "/eos/newcmd",
        lambda _m: [("/eos/out/cmd", ["LIVE: Macro 9999 Error : Macro Does Not Exist", 1])],
    )
    async with EosClient(fake_server.host, fake_server.port, user=2) as client:
        with pytest.raises(EosCommandError, match="rejected"):
            await client.newcmd("Macro 9999 #", verify=True, timeout=1.0)


async def test_concurrent_connect_single_socket(fake_server: FakeEosServer) -> None:
    """Two racing connect() calls must not open two sockets (the old code
    could race past the connected check and leak a live client)."""
    client = EosClient(fake_server.host, fake_server.port)
    try:
        await asyncio.gather(client.connect(), client.connect())
        assert client.connected is True
        await asyncio.sleep(0.1)
        assert len(fake_server._writers) == 1
    finally:
        await client.close()


# --------------------------------------------------------------------- lifecycle


async def test_connect_starts_dispatcher_and_reports_connected(
    fake_server: FakeEosServer,
) -> None:
    client = EosClient(fake_server.host, fake_server.port)
    assert client.connected is False

    await client.connect()
    try:
        assert client.connected is True
        assert client._dispatcher_task is not None
        assert not client._dispatcher_task.done()
    finally:
        await client.close()
    assert client.connected is False


async def test_connect_is_idempotent(fake_server: FakeEosServer) -> None:
    client = EosClient(fake_server.host, fake_server.port)
    await client.connect()
    try:
        first_task = client._dispatcher_task
        await client.connect()
        assert client._dispatcher_task is first_task
    finally:
        await client.close()


async def test_close_is_safe_when_not_connected() -> None:
    client = EosClient("127.0.0.1", 1)
    await client.close()  # must not raise


async def test_context_manager(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        assert client.connected is True
    assert client.connected is False


# --------------------------------------------------------------------- send / receive


async def test_send_arrives_at_server(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        await client.send("/eos/key/go", 1.0)
        # Receive loop runs on server; allow a turn for delivery.
        for _ in range(50):
            await asyncio.sleep(0.01)
            if fake_server.received:
                break
        assert fake_server.received, "server never received message"
        assert fake_server.received[0].address == "/eos/key/go"
        assert list(fake_server.received[0].params) == pytest.approx([1.0])


async def test_send_raises_when_not_connected() -> None:
    client = EosClient("127.0.0.1", 1)
    with pytest.raises(EosNotConnectedError):
        await client.send("/eos/ping")


# --------------------------------------------------------------------- ping


async def test_ping_round_trip(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        token = await client.ping(timeout=2.0)
        assert isinstance(token, str)
        assert len(token) == 8  # 4 bytes hex
    assert fake_server.received[0].address == "/eos/ping"


async def test_ping_timeout_raises(fake_server: FakeEosServer) -> None:
    # Disable the default echo route so the ping never gets answered.
    fake_server.routes.clear()
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(EosQueryTimeoutError):
            await client.ping(timeout=0.2)


async def test_ping_token_mismatch_raises(fake_server: FakeEosServer) -> None:
    fake_server.on("/eos/ping", lambda msg: [("/eos/out/ping", "wrong-token")])
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(RuntimeError, match="token mismatch"):
            await client.ping(timeout=1.0)


# --------------------------------------------------------------------- query / FIFO


async def test_query_returns_reply(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/patch/count",
        lambda _msg: [("/eos/out/get/patch/count", 42)],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        msg = await client.query(
            "/eos/get/patch/count", expect="/eos/out/get/patch/count"
        )
        assert msg.address == "/eos/out/get/patch/count"
        assert list(msg.params) == [42]


async def test_query_fifo_two_waiters_same_address(
    fake_server: FakeEosServer,
) -> None:
    """Two concurrent queries on the same reply address should each receive
    one reply, in order."""
    counter = {"n": 0}

    def handler(_msg):
        counter["n"] += 1
        return [("/eos/out/get/group/count", counter["n"])]

    fake_server.on("/eos/get/group/count", handler)

    async with EosClient(fake_server.host, fake_server.port) as client:
        a, b = await asyncio.gather(
            client.query("/eos/get/group/count", expect="/eos/out/get/group/count"),
            client.query("/eos/get/group/count", expect="/eos/out/get/group/count"),
        )
        values = sorted([list(a.params)[0], list(b.params)[0]])
        assert values == [1, 2]


async def test_query_timeout_clears_waiter(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        with pytest.raises(EosQueryTimeoutError):
            await client.query(
                "/eos/get/nonexistent",
                expect="/eos/out/get/nonexistent",
                timeout=0.15,
            )
        # waiter must have been removed
        assert "/eos/out/get/nonexistent" not in client._waiters or not client._waiters["/eos/out/get/nonexistent"]


async def test_query_raises_when_not_connected() -> None:
    client = EosClient("127.0.0.1", 1)
    with pytest.raises(EosNotConnectedError):
        await client.query("/eos/ping", expect="/eos/out/ping", timeout=0.1)


# --------------------------------------------------------------------- subscribe / on()


async def test_on_pattern_subscriber_receives_push(
    fake_server: FakeEosServer,
) -> None:
    received: list[str] = []

    async with EosClient(fake_server.host, fake_server.port) as client:
        client.on(
            "/eos/out/notify/", lambda msg: received.append(msg.address)
        )
        await client.subscribe()
        await asyncio.sleep(0.05)
        await fake_server.push("/eos/out/notify/patch", "")
        for _ in range(50):
            await asyncio.sleep(0.01)
            if received:
                break
    assert received == ["/eos/out/notify/patch"]


async def test_on_prefix_matches_only_correct_pattern(
    fake_server: FakeEosServer,
) -> None:
    hits: list[str] = []
    async with EosClient(fake_server.host, fake_server.port) as client:
        client.on("/eos/out/notify/", lambda m: hits.append(m.address))
        await fake_server.push("/eos/out/notify/cue", "")
        await fake_server.push("/eos/out/get/patch/count", 0)
        for _ in range(50):
            await asyncio.sleep(0.01)
            if hits:
                break
        await asyncio.sleep(0.05)
    assert hits == ["/eos/out/notify/cue"]


# --------------------------------------------------------------------- close + waiter cleanup


async def test_close_fails_pending_waiters(fake_server: FakeEosServer) -> None:
    client = EosClient(fake_server.host, fake_server.port)
    await client.connect()
    # register a waiter, then close before any reply arrives
    waiter = asyncio.create_task(
        client.query("/eos/get/never", expect="/eos/out/get/never", timeout=5.0)
    )
    await asyncio.sleep(0.05)
    await client.close()
    with pytest.raises(EosNotConnectedError):
        await waiter
