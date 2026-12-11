"""Unit tests for eos_cmd (cue command builders), parse_cue_messages, and
the Sandbox lifecycle against the fake Eos server."""

from __future__ import annotations

import pytest
from pythonosc.osc_message_builder import build_msg

from eos_mcp import eos_cmd
from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_sandbox import Sandbox
from eos_mcp.eos_show import parse_cue_messages

from ._fake_eos_server import FakeEosServer

# --------------------------------------------------------------------- eos_cmd


def test_record_cue() -> None:
    # `# #`: recording over an existing cue prompts "Please Confirm" and a
    # single `#` silently never commits (verified live); the second `#`
    # confirms, and is harmless on a fresh cue.
    assert eos_cmd.record_cue(99, 1) == "Record Cue 99 / 1 # #"


def test_record_cue_fractional() -> None:
    assert eos_cmd.record_cue(99, 2.5) == "Record Cue 99 / 2.5 # #"


def test_cue_label() -> None:
    assert eos_cmd.cue_label(99, 1, "Sunset") == "Cue 99 / 1 Label Sunset #"


def test_cue_label_sanitized() -> None:
    # whitespace/newlines collapse; a literal '#' in a terminal label is safe
    assert (
        eos_cmd.cue_label(99, 1, "  Look\n#2  ")
        == "Cue 99 / 1 Label Look #2 #"
    )


def test_sanitize_label_rejects_empty() -> None:
    with pytest.raises(ValueError):
        eos_cmd.sanitize_label("   \n ")


def test_cue_time_single() -> None:
    assert eos_cmd.cue_time(99, 1, 5) == "Cue 99 / 1 Time 5 #"


def test_cue_time_split() -> None:
    assert eos_cmd.cue_time(99, 1, 3, 5) == "Cue 99 / 1 Time Up 3 Time Down 5 #"


def test_cue_time_down_only() -> None:
    # verified live: `Time Down 4` sets the down time and leaves up untouched
    assert eos_cmd.cue_time(99, 1, None, 4) == "Cue 99 / 1 Time Down 4 #"


def test_cue_time_requires_a_time() -> None:
    with pytest.raises(ValueError):
        eos_cmd.cue_time(99, 1)


def test_cue_follow() -> None:
    assert eos_cmd.cue_follow(99, 1, 2) == "Cue 99 / 1 Follow 2 #"


def test_cue_hang() -> None:
    assert eos_cmd.cue_hang(99, 1, 2) == "Cue 99 / 1 Hang 2 #"


def test_cue_category_time_and_delay() -> None:
    # all four categories verified live (probe_phase18{,b,c}); None = the bare
    # reset form (returns the category to the cue default)
    assert eos_cmd.cue_category_time(99, 1, "color", 7) == "Cue 99 / 1 Color Time 7 #"
    assert eos_cmd.cue_category_time(99, 1, "color", None) == "Cue 99 / 1 Color Time #"
    assert eos_cmd.cue_category_time(99, 2.5, "focus", 6) == "Cue 99 / 2.5 Focus Time 6 #"
    assert eos_cmd.cue_category_delay(99, 1, "beam", 1) == "Cue 99 / 1 Beam Delay 1 #"
    assert (
        eos_cmd.cue_category_delay(99, 1, "intensity", 2)
        == "Cue 99 / 1 Intensity Delay 2 #"
    )
    assert eos_cmd.cue_category_delay(99, 1, "beam", None) == "Cue 99 / 1 Beam Delay #"


def test_cue_category_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="unknown timing category"):
        eos_cmd.cue_category_time(99, 1, "sparkle", 2)


def test_cue_link_loop_allfade() -> None:
    assert eos_cmd.cue_link(99, 1, 2) == "Cue 99 / 1 Link Cue 99 / 2 #"
    assert eos_cmd.cue_link(99, 1, 2.5) == "Cue 99 / 1 Link Cue 99 / 2.5 #"
    assert eos_cmd.cue_loop(99, 1, 3) == "Cue 99 / 1 Loop 3 #"
    # AllFade is a TOGGLE on the console (verified live) — the builder name
    # says so, and callers must read state before pressing.
    assert eos_cmd.cue_allfade_toggle(99, 1) == "Cue 99 / 1 AllFade #"


def test_record_cue_record_only() -> None:
    # Record_Only verified live for cues (probe_phase19b/c/d): manual data
    # only, same `# #` overwrite-confirm as Record.
    assert eos_cmd.record_cue(99, 1, record_only=True) == "Record_Only Cue 99 / 1 # #"
    assert eos_cmd.record_cue(99, 2.5, record_only=True) == "Record_Only Cue 99 / 2.5 # #"
    assert eos_cmd.record_cue(99, 1, record_only=False) == "Record Cue 99 / 1 # #"


def test_cue_mark_toggle() -> None:
    # Mark is a TOGGLE (verified live: arg 16 '' <-> 'm') — same read-first
    # discipline as AllFade.
    assert eos_cmd.cue_mark_toggle(99, 1) == "Cue 99 / 1 Mark #"
    assert eos_cmd.cue_mark_toggle(99, 2.5) == "Cue 99 / 2.5 Mark #"


def test_sneak_command_all_forms() -> None:
    # All four forms verified live (probe_phase19).
    assert eos_cmd.sneak_command() == "Sneak #"
    assert eos_cmd.sneak_command(time=3) == "Sneak 3 #"
    assert eos_cmd.sneak_command("Chan 5") == "Chan 5 Sneak #"
    assert eos_cmd.sneak_command("Chan 5", 3) == "Chan 5 Sneak 3 #"
    assert eos_cmd.sneak_command("Chan 1 Thru 4", 0) == "Chan 1 Thru 4 Sneak 0 #"
    assert eos_cmd.sneak_command(time=2.5) == "Sneak 2.5 #"


def test_cue_scene_and_notes() -> None:
    # spaces verified live (probe_phase18b): stored verbatim in args 28/27
    assert (
        eos_cmd.cue_scene(99, 1, "Sunrise over the bay")
        == "Cue 99 / 1 Scene Sunrise over the bay #"
    )
    assert eos_cmd.cue_notes(99, 1, "watch the cyc") == "Cue 99 / 1 Notes watch the cyc #"


def test_chan_category_time() -> None:
    # discrete per-channel timing (accepted live; stored per channel on record)
    assert (
        eos_cmd.chan_category_time("Chan 11", "color", 4, 3)
        == "Chan 11 Color Time 4 Delay 3 #"
    )
    assert (
        eos_cmd.chan_category_time("Chan 10 Thru 13", "beam", 2)
        == "Chan 10 Thru 13 Beam Time 2 #"
    )
    assert (
        eos_cmd.chan_category_time("Chan 11", "color", None, 3)
        == "Chan 11 Color Delay 3 #"
    )
    with pytest.raises(ValueError, match="time and/or delay"):
        eos_cmd.chan_category_time("Chan 11", "color")


def test_cue_copy_to() -> None:
    # `# #`: Copy_To onto an existing destination prompts "Please Confirm";
    # a single `#` silently never copies (fatal on the promote path).
    assert eos_cmd.cue_copy_to(99, 1, 1, 80) == "Cue 99 / 1 Copy_To Cue 1 / 80 # #"


def test_cue_delete_one_and_all() -> None:
    # delete needs the double-# confirm in one command
    assert eos_cmd.cue_delete(99, 1) == "Delete Cue 99 / 1 # #"
    # whole-list is a range delete (not Delete Cuelist, which mis-parses)
    assert eos_cmd.cue_delete(99) == "Delete Cue 99 / 1 Thru 99 / 9999 # #"


def test_go_to_cue() -> None:
    assert eos_cmd.go_to_cue(99, 1) == "Go_To_Cue 99 / 1 #"


def test_go_to_cue_with_time() -> None:
    # time=0 for an INSTANT jump (the diagnostic walk-back); avoids the 5s
    # Go-To-Cue Setup default fade.
    assert eos_cmd.go_to_cue(99, 1, time=0) == "Go_To_Cue 99 / 1 Time 0 #"
    assert eos_cmd.go_to_cue(1, 2.5, time=3) == "Go_To_Cue 1 / 2.5 Time 3 #"


def test_update_cue_command_track_trace() -> None:
    assert eos_cmd.update_cue_command(1, 5, "track") == "Update Cue 1 / 5 Track #"
    assert eos_cmd.update_cue_command(1, 5, "trace") == "Update Cue 1 / 5 Trace #"
    assert eos_cmd.update_cue_command(1, 2.5, "track") == "Update Cue 1 / 2.5 Track #"


def test_update_cue_command_cue_only_has_no_string() -> None:
    # cue_only is the `cueonly` KEY, not a typed keyword — no single command.
    with pytest.raises(ValueError, match="cue_only"):
        eos_cmd.update_cue_command(1, 5, "cue_only")


def test_update_cue_command_rejects_unknown_scope() -> None:
    with pytest.raises(ValueError, match="unknown update scope"):
        eos_cmd.update_cue_command(1, 5, "sideways")


def test_update_cue_base_is_partial_no_terminator() -> None:
    base = eos_cmd.update_cue_base(1, 5)
    assert base == "Update Cue 1 / 5 "
    assert not base.rstrip().endswith("#")  # no Enter — the key + Enter follow


# --------------------------------------------------------------------- cue parser


def cue_base(list_num, num, *, uid="u", label="", up_ms=-1, down_ms=-1, idx=0):
    args = [idx, uid, label, up_ms, 0, down_ms, 0] + [0] * 24
    return build_msg(f"/eos/out/get/cue/{list_num}/{num:g}/0/list/0/31", args)


def test_parse_cue_basic() -> None:
    msgs = [cue_base(99, 1, label="Test One", up_ms=3000)]
    cues = parse_cue_messages(msgs)
    assert len(cues) == 1
    c = cues[0]
    assert c.list_num == 99
    assert c.num == 1.0
    assert c.label == "Test One"
    assert c.up_time == 3.0
    assert c.down_time is None  # -1 = default


def test_parse_cue_split_times() -> None:
    cues = parse_cue_messages([cue_base(99, 2, up_ms=5000, down_ms=2000, idx=1)])
    assert cues[0].up_time == 5.0
    assert cues[0].down_time == 2.0


def test_parse_cue_ignores_subchunks() -> None:
    msgs = [
        cue_base(99, 1, label="A", up_ms=1000),
        build_msg("/eos/out/get/cue/99/1/0/fx/list/0/2", [0, "u"]),
        build_msg("/eos/out/get/cue/99/1/0/links/list/0/2", [0, "u"]),
    ]
    cues = parse_cue_messages(msgs)
    assert len(cues) == 1
    assert cues[0].label == "A"


def test_parse_cue_missing_uid_dropped() -> None:
    assert parse_cue_messages([cue_base(99, 1, uid="")]) == []


# The REAL baseline base chunk captured from Nomad 3.3.8 by
# scripts/probe_phase18b (a freshly recorded cue, no attributes set). Replay
# captured traffic, not a crafted model — see the dev-skill rule 5 extension.
_CAPTURED_BASE = [
    -1, "F56A3DF3-9D60-421F-9DCE-97757BDE39EC", "", 5000, 0, -1, -1, 5000, 0,
    5000, 0, 5000, 0, False, "0", 100, "", "", "", 0, -1, -1, False, -1,
    False, "", 0, "", "", False, -1,
]


def test_parse_cue_captured_baseline_defaults() -> None:
    msg = build_msg("/eos/out/get/cue/99/1/0/list/0/31", list(_CAPTURED_BASE))
    c = parse_cue_messages([msg])[0]
    assert c.up_time == 5.0 and c.up_delay == 0.0
    assert c.down_time is None and c.down_delay is None  # -1 = default
    assert c.focus_time == 5.0 and c.color_time == 5.0 and c.beam_time == 5.0
    assert c.link is None  # arg19 == 0 means no link
    assert c.follow is None and c.hang is None
    assert c.allfade is False and c.loop is None
    assert c.scene == "" and c.notes == ""
    assert c.mark is False and c.mark_flag == ""


def test_parse_cue_phase18_attrs_from_captured_mutations() -> None:
    """Each slot mutated exactly as the live single-attribute diffs showed
    (probe_phase18{,b,c}): focus 7/8, color 9/10, beam 11/12, intensity
    delay 4, link 19, hang 21, allfade 22, loop 23, notes 27, scene 28."""
    args = list(_CAPTURED_BASE)
    args[4] = 2000                      # Cue 1 Intensity Delay 2
    args[7], args[8] = 6000, 2500       # Focus Time 6 / Focus Delay 2.5
    args[9], args[10] = 7000, 3000      # Color Time 7 / Color Delay 3
    args[11], args[12] = 2000, 1000     # Beam Time 2 / Beam Delay 1
    args[19] = 2                        # Link 99/2
    args[21] = 2000                     # Hang 2
    args[22] = True                     # AllFade
    args[23] = 3                        # Loop 3
    args[27] = "watch the cyc"          # Notes
    args[28] = "Sunrise over the bay"   # Scene
    msg = build_msg("/eos/out/get/cue/99/1/0/list/0/31", args)
    c = parse_cue_messages([msg])[0]
    assert c.up_delay == 2.0
    assert c.focus_time == 6.0 and c.focus_delay == 2.5
    assert c.color_time == 7.0 and c.color_delay == 3.0
    assert c.beam_time == 2.0 and c.beam_delay == 1.0
    assert c.link == 2.0
    assert c.hang == 2.0
    assert c.allfade is True
    assert c.loop == 3
    assert c.notes == "watch the cyc"
    assert c.scene == "Sunrise over the bay"


def test_parse_cue_mark_from_captured_mutation() -> None:
    """arg 16 '' -> 'm' is exactly what the live single-mutation diff showed
    (probe_phase19: `Cue 99/1 Mark #` first press; second press reverted)."""
    args = list(_CAPTURED_BASE)
    args[16] = "m"
    c = parse_cue_messages([build_msg("/eos/out/get/cue/99/1/0/list/0/31", args)])[0]
    assert c.mark is True
    assert c.mark_flag == "m"


# --------------------------------------------------------------------- Sandbox

pytestmark_async = pytest.mark.asyncio


@pytest.mark.asyncio
async def test_sandbox_record_sends_commands(fake_server: FakeEosServer) -> None:
    # empty list so next_cue_number == 1
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        num = await sb.record_current(label="Sunset", up=5)
        assert num == 1.0
    sent = [
        str(list(m.params)[0]) for m in fake_server.received if m.address == "/eos/newcmd"
    ]
    assert "Record Cue 99 / 1 # #" in sent
    assert "Cue 99 / 1 Label Sunset #" in sent
    assert "Cue 99 / 1 Time 5 #" in sent


def _one_cue_routes(fake_server: FakeEosServer, *, label: str = "Look",
                    up_ms: int = 5000, down_ms: int = -1) -> None:
    """Route a sandbox list containing exactly cue 1 with the given props."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])

    def idx_handler(_m):
        return [
            ("/eos/out/get/cue/99/1/0/list/0/31",
             [0, "u1", label, up_ms, 0, down_ms, 0] + [0] * 24),
            ("/eos/out/get/cue/99/1/0/fx/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/links/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/actions/list/0/2", [0, "u1"]),
        ]

    fake_server.on("/eos/get/cue/99/index", idx_handler)


@pytest.mark.asyncio
async def test_update_attributes_sends_property_commands(fake_server: FakeEosServer) -> None:
    """update_attributes edits an existing cue WITHOUT a Record command."""
    _one_cue_routes(fake_server, label="Renamed", up_ms=1000)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cue = await sb.update_attributes(1.0, label="Renamed", up=1)
    assert cue.up_time == 1.0
    sent = fake_server.newcmds()
    assert "Cue 99 / 1 Time 1 #" in sent
    assert "Cue 99 / 1 Label Renamed #" in sent
    assert not any(c.startswith("Record") for c in sent)  # never re-records


def _stateful_cue_routes(fake_server: FakeEosServer) -> list:
    """One cue (99/1) whose base-chunk args MUTATE when property commands
    arrive — the arg map is the live-verified one, so the sandbox's readback
    verification is exercised for real. Returns the mutable args list."""
    import re

    args = list(_CAPTURED_BASE)
    args[1] = "u1"

    def newcmd(msg):
        cmd = str(list(msg.params)[0]) if msg.params else ""
        for pat, slot, scale in (
            (r"Color Time (\d+(?:\.\d+)?) #", 9, 1000),
            (r"Color Delay (\d+(?:\.\d+)?) #", 10, 1000),
            (r"Focus Time (\d+(?:\.\d+)?) #", 7, 1000),
            (r"Focus Delay (\d+(?:\.\d+)?) #", 8, 1000),
            (r"Beam Time (\d+(?:\.\d+)?) #", 11, 1000),
            (r"Beam Delay (\d+(?:\.\d+)?) #", 12, 1000),
            (r"Intensity Delay (\d+(?:\.\d+)?) #", 4, 1000),
            (r"Hang (\d+(?:\.\d+)?) #", 21, 1000),
            (r"Loop (\d+) #", 23, 1),
        ):
            m = re.search(pat, cmd)
            if m:
                args[slot] = int(float(m.group(1)) * scale)
                return []
        if (m := re.search(r"Link Cue 99 / (\d+(?:\.\d+)?) #", cmd)):
            args[19] = float(m.group(1))
        elif "AllFade" in cmd:
            args[22] = not args[22]
        elif "Mark" in cmd:
            # live-verified toggle: arg 16 flips '' <-> 'm' (probe_phase19)
            args[16] = "" if args[16] else "m"
        elif (m := re.search(r"Scene (.+) #$", cmd)):
            args[28] = m.group(1)
        elif (m := re.search(r"Notes (.+) #$", cmd)):
            args[27] = m.group(1)
        return []

    fake_server.on("/eos/newcmd", newcmd)
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])
    fake_server.on(
        "/eos/get/cue/99/index",
        lambda _m: [
            ("/eos/out/get/cue/99/1/0/list/0/31", list(args)),
            ("/eos/out/get/cue/99/1/0/fx/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/links/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/actions/list/0/2", [0, "u1"]),
        ],
    )
    return args


@pytest.mark.asyncio
async def test_update_attributes_phase18_attrs(fake_server: FakeEosServer) -> None:
    """Category timing + link/loop/allfade/scene/notes land and read back."""
    _stateful_cue_routes(fake_server)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cue = await sb.update_attributes(
            1.0,
            category_times={"color": 8},
            category_delays={"color": 2},
            up_delay=1,
            hang=2,
            link=2,
            loop=3,
            allfade=True,
            scene="Act One",
            notes="check the cyc",
        )
    assert cue.color_time == 8.0 and cue.color_delay == 2.0
    assert cue.up_delay == 1.0
    assert cue.hang == 2.0
    assert cue.link == 2.0 and cue.loop == 3
    assert cue.allfade is True
    assert cue.scene == "Act One" and cue.notes == "check the cyc"
    sent = fake_server.newcmds()
    assert "Cue 99 / 1 Color Time 8 #" in sent
    assert "Cue 99 / 1 Color Delay 2 #" in sent
    assert "Cue 99 / 1 Intensity Delay 1 #" in sent
    assert "Cue 99 / 1 Hang 2 #" in sent
    assert "Cue 99 / 1 Link Cue 99 / 2 #" in sent
    assert "Cue 99 / 1 Loop 3 #" in sent
    assert "Cue 99 / 1 Scene Act One #" in sent
    assert "Cue 99 / 1 Notes check the cyc #" in sent
    assert sent.count("Cue 99 / 1 AllFade #") == 1
    assert not any(c.startswith("Record") for c in sent)  # never re-records


@pytest.mark.asyncio
async def test_update_attributes_category_reset(fake_server: FakeEosServer) -> None:
    """None resets a category to the cue default (the bare `<Cat> Time #`)."""
    _stateful_cue_routes(fake_server)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        await sb.update_attributes(1.0, category_times={"color": None})
    assert "Cue 99 / 1 Color Time #" in fake_server.newcmds()


@pytest.mark.asyncio
async def test_record_only_sends_record_only(fake_server: FakeEosServer) -> None:
    """record_only=True records via Record_Only (manual data only)."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        num = await sb.record_current(record_only=True)
    assert num == 1.0
    sent = fake_server.newcmds()
    assert "Record_Only Cue 99 / 1 # #" in sent
    assert "Record Cue 99 / 1 # #" not in sent


@pytest.mark.asyncio
async def test_update_attributes_mark_is_a_state(fake_server: FakeEosServer) -> None:
    """mark=True presses the toggle ONCE and verifies on readback; asking for
    the state the cue already has presses NOTHING (a blind toggle would
    invert intent — same discipline as allfade)."""
    _stateful_cue_routes(fake_server)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cue = await sb.update_attributes(1.0, mark=True)
        assert cue.mark is True and cue.mark_flag == "m"
        assert fake_server.newcmds().count("Cue 99 / 1 Mark #") == 1
        # already marked -> no press
        cue = await sb.update_attributes(1.0, mark=True)
        assert cue.mark is True
        assert fake_server.newcmds().count("Cue 99 / 1 Mark #") == 1
        # back off -> exactly one more press
        cue = await sb.update_attributes(1.0, mark=False)
        assert cue.mark is False
        assert fake_server.newcmds().count("Cue 99 / 1 Mark #") == 2


@pytest.mark.asyncio
async def test_update_attributes_allfade_is_state_not_toggle(
    fake_server: FakeEosServer,
) -> None:
    """AllFade is a console TOGGLE — asking for the state it's already in must
    NOT press the key (a blind toggle would invert the user's intent)."""
    args = _stateful_cue_routes(fake_server)
    args[22] = True  # already on
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cue = await sb.update_attributes(1.0, allfade=True)
    assert cue.allfade is True
    assert "Cue 99 / 1 AllFade #" not in fake_server.newcmds()


@pytest.mark.asyncio
async def test_update_attributes_rejects_missing_cue(fake_server: FakeEosServer) -> None:
    """A property command aimed at a nonexistent cue could CREATE one — the
    update must refuse before sending anything."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        with pytest.raises(ValueError, match="not found"):
            await sb.update_attributes(7.0, up=1)
    assert not any("Cue 99 / 7" in c for c in fake_server.newcmds())


@pytest.mark.asyncio
async def test_update_attributes_requires_a_change(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        with pytest.raises(ValueError, match="nothing to update"):
            await sb.update_attributes(1.0)


@pytest.mark.asyncio
async def test_sandbox_record_down_only_time(fake_server: FakeEosServer) -> None:
    """A down-only fade ("fades out over 4s") must send a Time command —
    the old `if up is not None` guard silently dropped it."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        await sb.record_current(label="FadeOut", down=4)
    sent = [
        str(list(m.params)[0]) for m in fake_server.received if m.address == "/eos/newcmd"
    ]
    assert "Cue 99 / 1 Time Down 4 #" in sent


@pytest.mark.asyncio
async def test_sandbox_list_cues(fake_server: FakeEosServer) -> None:
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])

    def idx_handler(_m):
        return [
            ("/eos/out/get/cue/99/1/0/list/0/31",
             [0, "u1", "Opening", 3000, 0, -1, 0] + [0] * 24),
            ("/eos/out/get/cue/99/1/0/fx/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/links/list/0/2", [0, "u1"]),
            ("/eos/out/get/cue/99/1/0/actions/list/0/2", [0, "u1"]),
        ]

    fake_server.on("/eos/get/cue/99/index", idx_handler)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cues = await sb.list_cues()
    assert len(cues) == 1
    assert cues[0].label == "Opening"
    assert cues[0].up_time == 3.0


@pytest.mark.asyncio
async def test_count_raises_on_failed_read_not_false_zero(
    fake_server: FakeEosServer,
) -> None:
    """A failed count read must RAISE, not return 0. Returning a false 0 makes
    next_cue_number pick cue 1 and overwrite an existing sandbox cue."""
    from eos_mcp.eos_osc import EosQueryTimeoutError

    # no count handler registered -> the query times out
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        with pytest.raises(EosQueryTimeoutError):
            await sb.count(attempts=2, timeout=0.2)


@pytest.mark.asyncio
async def test_record_does_not_overwrite_on_count_failure(
    fake_server: FakeEosServer,
) -> None:
    """When the count read fails, record_current must not silently fall back
    to cue 1 (which would overwrite); it should surface the failure."""
    from eos_mcp.eos_osc import EosQueryTimeoutError

    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        with pytest.raises(EosQueryTimeoutError):
            # num=None -> needs next_cue_number -> count (which fails)
            await sb.record_current(label="X")


@pytest.mark.asyncio
async def test_count_returns_real_zero(fake_server: FakeEosServer) -> None:
    """A genuine empty list replies with 0 and must return 0 (not raise)."""
    fake_server.on(
        "/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)]
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        assert await sb.count() == 0


@pytest.mark.asyncio
async def test_sandbox_fire_and_clear(fake_server: FakeEosServer) -> None:
    # fire uses the /eos/cue/<l>/<n>/fire address (plays at the CUE's
    # recorded time — Go_To_Cue would use the console's 5s default instead)
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 1)])

    def idx_handler(_m):
        return [
            ("/eos/out/get/cue/99/2/0/list/0/31",
             [0, "u2", "Look", 1000, 0, -1, 0] + [0] * 24),
            ("/eos/out/get/cue/99/2/0/fx/list/0/2", [0, "u2"]),
            ("/eos/out/get/cue/99/2/0/links/list/0/2", [0, "u2"]),
            ("/eos/out/get/cue/99/2/0/actions/list/0/2", [0, "u2"]),
        ]

    fake_server.on("/eos/get/cue/99/index", idx_handler)
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        assert await sb.fire(2) == "/eos/cue/99/2/fire"
        await sb.clear()
    addrs = [m.address for m in fake_server.received]
    assert "/eos/cue/99/2/fire" in addrs
    sent = fake_server.newcmds()
    assert "Delete Cue 99 / 1 Thru 99 / 9999 # #" in sent


@pytest.mark.asyncio
async def test_sandbox_fire_missing_cue_raises(fake_server: FakeEosServer) -> None:
    """The fire address is a silent no-op on a missing cue — fire() must
    check existence and raise instead of reporting a phantom fire."""
    fake_server.on("/eos/get/cue/99/count", lambda _m: [("/eos/out/get/cue/99/count", 0)])
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        with pytest.raises(ValueError, match="not found"):
            await sb.fire(7)
    assert not any("/fire" in m.address for m in fake_server.received)


@pytest.mark.asyncio
async def test_sandbox_promote(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        sb = Sandbox(client, list_num=99)
        cmds = await sb.promote({1.0: (1, 80.0), 2.0: (1, 81.0)})
    assert cmds == [
        "Cue 99 / 1 Copy_To Cue 1 / 80 # #",
        "Cue 99 / 2 Copy_To Cue 1 / 81 # #",
    ]
