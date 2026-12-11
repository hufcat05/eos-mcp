"""Unit tests for `eos_mcp.eos_ascii` — the USITT ASCII parser.

Two fixture files drive these tests:
  - tests/fixtures/nomad_export.asc       a real Eos 3.3.8 export (no cues)
  - tests/fixtures/sample_with_cues.asc   a hand-built file exercising cues,
                                          ranges, and a real LED personality
"""

from __future__ import annotations

from pathlib import Path

import pytest

from eos_mcp.eos_ascii import (
    _level_to_percent,
    _parse_chanlist,
    _parse_cue_levels,
    _parse_cue_time,
    parse_ascii,
    parse_ascii_file,
)

FIXTURES = Path(__file__).parent / "fixtures"
REAL_EXPORT = FIXTURES / "nomad_export.asc"
CUES_FIXTURE = FIXTURES / "sample_with_cues.asc"
# A real Eos 3.3.8 export of the scripts/setup_phase16b cue forms — the live
# regression anchor for every 16b parser path (moves/times/follow/hang + the
# $$Param block/assert flags). Rebuild with setup_phase16b -> export if it drifts.
PHASE16B_EXPORT = FIXTURES / "phase16b_cues.asc"


# --------------------------------------------------------------------- level tokens


@pytest.mark.parametrize(
    "token,expected",
    [
        ("Hff", 100.0),
        ("HFF", 100.0),
        ("H80", 50.2),  # 128/255
        ("H00", 0.0),
        ("FF", 100.0),
        ("FL", 100.0),
        ("Full", 100.0),
        ("50", 50.0),
        ("0", 0.0),
        ("100", 100.0),
        ("", 0.0),
        ("garbage", 0.0),
    ],
)
def test_level_to_percent(token: str, expected: float) -> None:
    assert _level_to_percent(token) == pytest.approx(expected, abs=0.1)


# --------------------------------------------------------------------- chanlist


def test_parse_chanlist_singles() -> None:
    assert _parse_chanlist(["1", "2", "3", "4"]) == [1, 2, 3, 4]


def test_parse_chanlist_range() -> None:
    assert _parse_chanlist(["1", ">", "5"]) == [1, 2, 3, 4, 5]


def test_parse_chanlist_mixed() -> None:
    assert _parse_chanlist(["1", "5", ">", "8", "20"]) == [1, 5, 6, 7, 8, 20]


def test_parse_chanlist_ignores_junk() -> None:
    assert _parse_chanlist(["1", "x", "3"]) == [1, 3]


# --------------------------------------------------------------------- real export


def test_real_export_channels() -> None:
    show = parse_ascii_file(REAL_EXPORT)
    assert show.source == "ascii"
    nums = [c.num for c in show.channels]
    assert nums == [1, 2, 3, 4, 5, 10, 11, 12, 20]


def test_real_export_labels_and_addresses() -> None:
    show = parse_ascii_file(REAL_EXPORT)
    c5 = show.channel(5)
    assert c5 is not None
    assert c5.label == "Lustr DSC"
    assert c5.parts[0].address == 101
    assert c5.parts[0].manufacturer == "Generic"
    assert c5.parts[0].model == "Dimmer"


def test_real_export_multipart_channel() -> None:
    show = parse_ascii_file(REAL_EXPORT)
    c20 = show.channel(20)
    assert c20 is not None
    assert len(c20.parts) == 2
    assert [p.part for p in c20.parts] == [1, 2]
    assert [p.address for p in c20.parts] == [301, 351]


def test_real_export_groups() -> None:
    show = parse_ascii_file(REAL_EXPORT)
    assert len(show.groups) == 3
    g1 = show.group(1)
    assert g1 is not None
    assert g1.label == "Conventionals"
    assert g1.channels == [1, 2, 3, 4]
    g5 = show.group(5)
    assert g5 is not None
    assert g5.channels == [10, 11, 12]


def test_real_export_has_no_cues() -> None:
    show = parse_ascii_file(REAL_EXPORT)
    assert show.cues == []


# --------------------------------------------------------------------- cues fixture


def test_cues_fixture_personalities() -> None:
    show = parse_ascii_file(CUES_FIXTURE)
    c5 = show.channel(5)
    assert c5 is not None
    assert c5.parts[0].manufacturer == "ETC"
    assert c5.parts[0].model == "Source Four LED Lustr 7"
    assert c5.label == "Cyc Center"


def test_cues_fixture_range_group() -> None:
    show = parse_ascii_file(CUES_FIXTURE)
    g2 = show.group(2)
    assert g2 is not None
    assert g2.channels == [1, 2, 3, 4, 5]


def test_cues_fixture_cue_count_and_numbers() -> None:
    show = parse_ascii_file(CUES_FIXTURE)
    assert [c.num for c in show.cues] == [1.0, 2.0, 2.5]
    assert all(c.list_num == 1 for c in show.cues)


def test_cues_fixture_times_and_follow() -> None:
    show = parse_ascii_file(CUES_FIXTURE)
    cue1, cue2, cue25 = show.cues
    assert cue1.label == "Opening"
    assert cue1.up_time == 3.0
    assert cue1.down_time == 3.0
    assert cue1.follow is None
    assert cue2.follow == 4.0
    assert cue25.up_time == 2.0
    assert cue25.down_time is None


def test_cues_fixture_levels() -> None:
    show = parse_ascii_file(CUES_FIXTURE)
    cue1 = show.cues[0]
    levels = {lvl.chan: lvl.level for lvl in cue1.levels}
    assert levels[1] == pytest.approx(100.0)
    assert levels[5] == pytest.approx(50.2, abs=0.1)  # H80
    cue25 = show.cues[2]
    dec_levels = {lvl.chan: lvl.level for lvl in cue25.levels}
    assert dec_levels[1] == pytest.approx(50.0)  # decimal
    assert dec_levels[5] == pytest.approx(25.0)


# --------------------------------------------------------------------- parse_ascii (text)


def test_parse_ascii_minimal_inline() -> None:
    text = """\
Ident 3:0
Manufacturer ETC
Console Eos

$Personality 7
   $$Manuf Generic
   $$Model Dimmer

$Patch 3 7 15 0 1
   Text Test Chan

$Group 4
   Text Solo
   $$ChanList 3
"""
    show = parse_ascii(text)
    assert len(show.channels) == 1
    c = show.channel(3)
    assert c is not None
    assert c.label == "Test Chan"
    assert c.parts[0].address == 15
    assert c.parts[0].model == "Dimmer"
    assert show.group(4) is not None
    assert show.group(4).channels == [3]


def test_parse_ascii_empty() -> None:
    show = parse_ascii("")
    assert show.channels == []
    assert show.groups == []
    assert show.cues == []


def test_parse_ascii_comments_and_blanks_ignored() -> None:
    text = """\
! a comment
!!!!!! banner

$Patch 1 0 1 0 1

! trailing comment
"""
    show = parse_ascii(text)
    assert len(show.channels) == 1
    assert show.channel(1) is not None


# ----------------------------------------------------------- cue times (Phase 16b)


@pytest.mark.parametrize(
    "tokens,expected",
    [
        # fade, delay, useDefaultFade, useDefaultDelay
        (["$$TimeUp", "4", "1", "0", "0"], (4.0, 1.0)),  # both literal
        (["$$TimeUp", "5", "2", "1", "0"], (None, 2.0)),  # fade uses default
        (["$$TimeUp", "5", "5", "0", "1"], (5.0, None)),  # delay uses default
        (["$$TimeUp", "5", "2", "1", "1"], (None, None)),  # both default
        (["$$TimeUp", "3", "0", "M", "0"], (None, 0.0)),  # manual fade -> None
        (["$$TimeDown", "7"], (7.0, None)),  # legacy bare: literal fade, no delay
        (["$$TimeUp"], (None, None)),  # empty
    ],
)
def test_parse_cue_time(tokens: list[str], expected: tuple) -> None:
    assert _parse_cue_time(tokens) == expected


def test_cue_use_default_time_not_taken_as_literal() -> None:
    """A stored fade flagged use-default must NOT be reported as the real time."""
    text = """\
$CueList 1

$Cue 1
   $$TimeUp 5 2 1 0
   $$TimeDown 5 5 0 1
   Chan 1@FF
"""
    cue = parse_ascii(text).cues[0]
    assert cue.up_time is None  # use-default fade
    assert cue.up_delay == 2.0  # literal delay
    assert cue.down_time == 5.0  # literal fade
    assert cue.down_delay is None  # use-default delay


# ----------------------------------------------------------- follow vs hang (16b)


def test_follow_and_hang_are_distinct() -> None:
    text = """\
$CueList 1

$Cue 1
   $$Follow 3
   Chan 1@FF

$Cue 2
   $$Hang 2
   Chan 1@FF
"""
    cue1, cue2 = parse_ascii(text).cues
    assert cue1.follow == 3.0
    assert cue1.hang is None
    assert cue2.hang == 2.0
    assert cue2.follow is None


# ----------------------------------------------------------- ChanMove vs Chan (16b)


def test_chanmove_is_a_move_chan_is_tracked() -> None:
    text = """\
$CueList 1

$Cue 1
   $$ChanMove 1@Hff 2@50
   Chan 3@H80 4@25
"""
    cue = parse_ascii(text).cues[0]
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    assert by_chan[1].move is True and by_chan[1].level == pytest.approx(100.0)
    assert by_chan[2].move is True and by_chan[2].level == pytest.approx(50.0)
    assert by_chan[3].move is False and by_chan[3].level == pytest.approx(50.2, abs=0.1)
    assert by_chan[4].move is False and by_chan[4].level == pytest.approx(25.0)
    # nothing is flagged blocked here
    assert all(not lvl.blocked for lvl in cue.levels)


def test_chanmove_and_chan_overlap_reconcile_to_one_level() -> None:
    """Real Eos writes the FULL state in `Chan` (including moved channels) and
    flags the moved subset in `$$ChanMove`, so a moved channel appears in BOTH.
    It must reconcile to ONE level per channel with move=True — not a duplicate
    whose tracked copy shadows the move. (Crafted-disjoint tests missed this;
    confirmed against a live Nomad 3.3.8 export.)"""
    text = """\
$CueList 1

$Cue 2
   $$ChanMove 2@H80
   Chan 1@Hff 2@H80 3@Hff 4@Hff
"""
    cue = parse_ascii(text).cues[0]
    # exactly one CueLevel per channel — ch2 not duplicated
    assert len(cue.levels) == 4
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    assert by_chan[2].move is True and by_chan[2].level == pytest.approx(50.2, abs=0.2)
    assert by_chan[1].move is False and by_chan[3].move is False and by_chan[4].move is False
    assert [lvl.chan for lvl in cue.levels if lvl.move] == [2]


def test_param_record_carries_block_assert_null_release_flags() -> None:
    """Real Eos records block/assert/null/release on `$$Param`, NOT on the
    Chan/$$ChanMove line: `$$Param <chan> <param>@<flag><value>`. Param 1 =
    intensity. b/c (blocked/auto-blocked) keep the level + set blocked; a/n/r/k
    (asserted/nulled/released/block+assert) "do not have moves so the level
    should be ignored" → the channel is dropped. The `b` case is confirmed live
    on Nomad 3.3.8 (`$$Param 3 1@b255`); the others follow the export's own
    banner legend."""
    text = """\
$CueList 1

$Cue 1
   $$ChanMove 1@Hff 2@Hff 3@Hff 4@Hff 5@Hff
   Chan 1@Hff 2@Hff 3@Hff 4@Hff 5@Hff
   $$Param  1 1@b255
   $$Param  2 1@c255
   $$Param  3 1@a0
   $$Param  4 1@n0
   $$Param  5 1@r0
"""
    cue = parse_ascii(text).cues[0]
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    # blocked / auto-blocked: kept, level preserved, blocked flagged
    assert by_chan[1].blocked is True and by_chan[1].level == pytest.approx(100.0)
    assert by_chan[2].blocked is True
    # asserted / nulled / released: dropped (level ignored — not a move)
    assert 3 not in by_chan and 4 not in by_chan and 5 not in by_chan


def test_param_ignores_non_intensity_and_unflagged() -> None:
    """A non-intensity param (e.g. 2=Pan) or an unflagged intensity level in
    `$$Param` must not disturb the cue's intensity levels."""
    text = """\
$CueList 1

$Cue 1
   Chan 1@Hff 2@Hff
   $$Param  1 2@b128
   $$Param  2 1@255
"""
    cue = parse_ascii(text).cues[0]
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    assert by_chan[1].blocked is False  # the block was on Pan, not intensity
    assert by_chan[2].blocked is False  # unflagged intensity — no change


# ------------------------------------------ Chan/$$ChanMove carry plain levels (16b)
# Block/assert/null/release flags are tested above against `$$Param` — the record
# Eos actually writes them to. The Chan/$$ChanMove lines carry ONLY chan@level.


@pytest.mark.parametrize(
    "tok,present,level",
    [
        ("1@Hff", True, 100.0),  # hex full
        ("1@H80", True, 50.2),  # hex mid
        ("1@50", True, 50.0),  # decimal percent
        ("1@", False, None),  # empty level -> skipped
        ("junk", False, None),  # no '@' -> skipped
        ("x@50", False, None),  # non-int channel -> skipped
    ],
)
def test_parse_cue_levels_token_matrix(
    tok: str, present: bool, level: float | None
) -> None:
    out = _parse_cue_levels([tok], move=True)
    if not present:
        assert out == []
        return
    assert len(out) == 1
    assert out[0].chan == 1
    assert out[0].move is True
    assert out[0].level == pytest.approx(level, abs=0.2)
    assert out[0].blocked is False  # flags never come from these lines


def test_parse_cue_levels_move_defaults_false() -> None:
    out = _parse_cue_levels(["1@50"])
    assert out[0].move is False


def test_existing_chan_levels_are_tracked_not_moves() -> None:
    """Regression: a plain Chan line yields tracked, unblocked levels."""
    show = parse_ascii_file(CUES_FIXTURE)
    for cue in show.cues:
        for lvl in cue.levels:
            assert lvl.move is False
            assert lvl.blocked is False


# --------------------------------------- live regression: a real 16b export


def test_phase16b_real_export_every_form() -> None:
    """End-to-end against a REAL Eos 3.3.8 export (scripts/setup_phase16b),
    asserting every 16b parser path on genuine console output — the cases the
    crafted unit tests missed (full-state `Chan` overlap; flags on `$$Param`)."""
    show = parse_ascii_file(PHASE16B_EXPORT)
    cues = {c.num: c for c in show.cues if c.list_num == 95}
    assert set(cues) >= {1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0}

    def by_chan(c: float) -> dict:
        return {lvl.chan: lvl for lvl in cues[c].levels}

    # 1) move/tracked: ch2 moves in cue 2, the rest track — and NO channel is
    #    duplicated (the dedup bug: Eos writes the full state in `Chan` too).
    c2 = by_chan(2.0)
    assert c2[2].move is True and c2[1].move is False and c2[3].move is False
    for c in cues.values():
        assert len(c.levels) == len({lvl.chan for lvl in c.levels})

    # 2) block (from $$Param `b`): ch3 blocked, level preserved.
    c3 = by_chan(3.0)
    assert c3[3].blocked is True and c3[3].level == pytest.approx(100.0, abs=0.5)

    # 3) assert (from $$Param `a`): ch1 dropped (not a move).
    assert 1 not in c3

    # 4) custom times + delay.
    assert cues[4.0].up_time == pytest.approx(4.0)
    assert cues[4.0].down_time == pytest.approx(6.0)
    assert cues[4.0].up_delay == pytest.approx(1.0)

    # 5) console-default time -> None (use-default flag).
    assert cues[5.0].up_time is None

    # 6) follow vs hang are distinct.
    assert cues[6.0].follow == pytest.approx(3.0) and cues[6.0].hang is None
    assert cues[7.0].hang == pytest.approx(2.0) and cues[7.0].follow is None
