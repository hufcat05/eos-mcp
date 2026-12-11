"""Unit tests for eos_diagnose.trace_origin — the pure tracking-origin logic
behind the "why is this light on?" diagnostic. Exhaustive over every `reason`
branch, plus a real Nomad-captured tracking scene."""

from __future__ import annotations

from eos_mcp.eos_diagnose import CueLevel, trace_origin


def _r(*pairs: tuple[float, float | None]) -> list[CueLevel]:
    """Readings ordered from the ACTIVE cue backward."""
    return [CueLevel(cue, level) for cue, level in pairs]


def test_no_readings() -> None:
    res = trace_origin([])
    assert res.reason == "no_cues"
    assert res.lit is False
    assert res.origin_cue is None


def test_not_lit() -> None:
    # Active-cue level is ~0: the channel isn't actually on; nothing to trace.
    res = trace_origin(_r((5, 0.0)))
    assert res.reason == "not_lit"
    assert res.lit is False
    assert res.tracking is False


def test_not_lit_below_threshold() -> None:
    res = trace_origin(_r((5, 0.4), (4, 100.0)))
    assert res.reason == "not_lit"
    assert res.lit is False


def test_set_here_no_prior_cue() -> None:
    # Only the active cue exists (or is the first): the value is set right here.
    res = trace_origin(_r((1, 80.0)))
    assert res.reason == "set_here"
    assert res.lit is True
    assert res.tracking is False
    assert res.origin_cue == 1


def test_set_here_prior_differs() -> None:
    # Active cue 3 = 80; cue 2 = 20 -> it MOVED to 80 in cue 3, not tracking.
    res = trace_origin(_r((3, 80.0), (2, 20.0), (1, 20.0)))
    assert res.reason == "set_here"
    assert res.tracking is False
    assert res.origin_cue == 3


def test_tracking_from_move_cue() -> None:
    # cue 4 active = 100; cues 3,2 track at 100; cue 1 = 50 (the value moved in 2).
    res = trace_origin(_r((4, 100.0), (3, 100.0), (2, 100.0), (1, 50.0)))
    assert res.reason == "tracking"
    assert res.tracking is True
    assert res.origin_cue == 2
    assert res.level == 100.0


def test_origin_at_list_start() -> None:
    # Held at 100 all the way back to the first cue read -> origin is that cue.
    res = trace_origin(_r((3, 100.0), (2, 100.0), (1, 100.0)))
    assert res.reason == "origin_at_list_start"
    assert res.tracking is True
    assert res.origin_cue == 1


def test_tolerance_treats_near_values_as_equal() -> None:
    # 100.0 vs 100.3 is within LEVEL_TOL -> still the same tracked value.
    res = trace_origin(_r((3, 100.0), (2, 100.3), (1, 40.0)))
    assert res.reason == "tracking"
    assert res.origin_cue == 2


def test_tolerance_distinguishes_real_change() -> None:
    # 100 vs 90 is a real move -> not tracking past cue 3.
    res = trace_origin(_r((3, 100.0), (2, 90.0)))
    assert res.reason == "set_here"
    assert res.origin_cue == 3


def test_inconclusive_active_unreadable() -> None:
    res = trace_origin(_r((5, None), (4, 100.0)))
    assert res.reason == "inconclusive"
    assert res.inconclusive is True
    assert res.origin_cue is None


def test_inconclusive_prior_unreadable_cannot_tell_track_from_move() -> None:
    # Active is lit, but the immediately-prior cue is unreadable: we can't say
    # whether it's set here or tracking. Report inconclusive, never guess.
    res = trace_origin(_r((5, 100.0), (4, None), (3, 100.0)))
    assert res.reason == "inconclusive"
    assert res.tracking is False
    assert res.origin_cue is None


def test_tracking_at_least_when_earlier_cue_unreadable() -> None:
    # Confirmed tracking back to cue 4 (100 == 100), but cue 3 was unreadable,
    # so the true origin might be earlier -> tracking_at_least.
    res = trace_origin(_r((5, 100.0), (4, 100.0), (3, None), (2, 100.0)))
    assert res.reason == "tracking_at_least"
    assert res.tracking is True
    assert res.inconclusive is True
    assert res.origin_cue == 4


def test_real_nomad_tracked_scene() -> None:
    # Captured live (scripts/probe_active_cue): chan 12 @ Full in cue 99/1,
    # chan 10 moved to 30 in 99/2 so 11/12/13 TRACK at 100. Active = 99/2.
    # Walking back, chan 12 reads 100 at 99/2 and 100 at 99/1 -> origin 99/1.
    res = trace_origin(_r((2, 100.0), (1, 100.0)))
    assert res.reason == "origin_at_list_start"
    assert res.tracking is True
    assert res.origin_cue == 1
    assert res.level == 100.0
