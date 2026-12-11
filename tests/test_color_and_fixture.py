"""Unit tests for eos_color (parsing/conversion) and eos_fixture
(command-line construction)."""

from __future__ import annotations

import pytest

from eos_mcp.eos_color import (
    ColorParseError,
    cct_to_huesat,
    hex_to_rgb,
    parse_color,
    rgb_to_huesat,
)
from eos_mcp.eos_fixture import (
    ChannelSet,
    build_set_command,
    build_set_commands,
    channel_set_from_spec,
    format_channel_selection,
)

# --------------------------------------------------------------------- color parsing


def test_hex_to_rgb_long_and_short() -> None:
    assert hex_to_rgb("#ff8800") == (255, 136, 0)
    assert hex_to_rgb("ff8800") == (255, 136, 0)
    assert hex_to_rgb("#f80") == (255, 136, 0)


def test_parse_hex_color() -> None:
    hs = parse_color("#ff0000")
    assert hs.hue == pytest.approx(0.0)
    assert hs.sat == pytest.approx(100.0)


def test_parse_named_colors() -> None:
    assert parse_color("red").rounded() == (0.0, 100.0)
    assert parse_color("green").hue == pytest.approx(120.0)
    assert parse_color("blue").hue == pytest.approx(240.0)
    # warm is amber-ish (hue in the orange range, partial saturation)
    warm = parse_color("warm")
    assert 20 <= warm.hue <= 50
    assert warm.sat > 0


def test_parse_named_case_and_spacing() -> None:
    assert parse_color("Warm White").rounded() == parse_color("warmwhite").rounded()
    assert parse_color("COOL").rounded() == parse_color("cool").rounded()


def test_parse_rgb_forms() -> None:
    a = parse_color("rgb(255,136,0)")
    b = parse_color("255,136,0")
    assert a.rounded() == b.rounded()


def test_parse_rgb_out_of_range() -> None:
    with pytest.raises(ColorParseError):
        parse_color("300,0,0")


def test_parse_cct_warm_vs_cool() -> None:
    warm = cct_to_huesat(3200)
    cool = cct_to_huesat(6500)
    assert warm.hue == pytest.approx(30.0)
    assert cool.hue == pytest.approx(220.0)
    assert warm.sat > 0
    # 5600 is near neutral
    assert cct_to_huesat(5600).sat == pytest.approx(0.0, abs=0.1)


def test_parse_cct_via_parse_color() -> None:
    assert parse_color("3200k").rounded() == cct_to_huesat(3200).rounded()
    assert parse_color("5600K").rounded() == cct_to_huesat(5600).rounded()


def test_parse_empty_and_garbage() -> None:
    with pytest.raises(ColorParseError):
        parse_color("")
    with pytest.raises(ColorParseError):
        parse_color("notacolor")


def test_rgb_to_huesat_grey_is_unsaturated() -> None:
    assert rgb_to_huesat(128, 128, 128).sat == pytest.approx(0.0)


# --------------------------------------------------------------------- selection syntax


def test_format_selection_single() -> None:
    assert format_channel_selection([5]) == "Chan 5"


def test_format_selection_run() -> None:
    assert format_channel_selection([1, 2, 3]) == "Chan 1 Thru 3"


def test_format_selection_pair_uses_plus() -> None:
    # a run of exactly 2 is written as "lo + hi" not "lo Thru hi"
    assert format_channel_selection([10, 11]) == "Chan 10 + 11"


def test_format_selection_mixed() -> None:
    assert (
        format_channel_selection([1, 2, 3, 5, 10, 11, 12])
        == "Chan 1 Thru 3 + 5 + 10 Thru 12"
    )


def test_format_selection_dedup_and_sort() -> None:
    assert format_channel_selection([12, 10, 11, 10]) == "Chan 10 Thru 12"


def test_format_selection_empty_raises() -> None:
    with pytest.raises(ValueError):
        format_channel_selection([])


# --------------------------------------------------------------------- command building


def test_build_intensity_only() -> None:
    # intensity-only is a single command, no separate color command
    assert build_set_commands(ChannelSet(channels=[5], intensity=80)) == ["Chan 5 At 80 #"]


def test_build_color_is_separate_command() -> None:
    """Color must be its own command (verified necessary on real fixtures)."""
    cs = channel_set_from_spec([5], intensity=80, color="#ff0000")
    cmds = build_set_commands(cs)
    assert cmds == ["Chan 5 At 80 #", "Chan 5 Hue 0 Saturation 100 #"]


def test_build_color_only() -> None:
    cs = channel_set_from_spec([5], color="blue")
    assert build_set_commands(cs) == ["Chan 5 Hue 240 Saturation 100 #"]


def test_build_rgb_space_separate() -> None:
    cs = channel_set_from_spec([5], intensity=100, color="#ff0000", color_space="rgb")
    cmds = build_set_commands(cs)
    assert cmds == ["Chan 5 At 100 #", "Chan 5 Red 100 Green 0 Blue 0 #"]


def test_build_with_time_on_each() -> None:
    cs = channel_set_from_spec([1, 2, 3], intensity=50, color="red", time=3)
    cmds = build_set_commands(cs)
    assert cmds == [
        "Chan 1 Thru 3 At 50 Time 3 #",
        "Chan 1 Thru 3 Hue 0 Saturation 100 Time 3 #",
    ]


def test_build_pan_tilt_with_intensity_one_command() -> None:
    cs = ChannelSet(channels=[10], intensity=100, pan=45, tilt=-30.5)
    cmds = build_set_commands(cs)
    assert cmds == ["Chan 10 At 100 Pan 45 Tilt -30.5 #"]


def test_build_full_color_separate() -> None:
    cs = channel_set_from_spec(
        [10, 11, 12], intensity=100, color="blue", pan=0, tilt=90, time=5
    )
    cmds = build_set_commands(cs)
    assert len(cmds) == 2
    assert cmds[0] == "Chan 10 Thru 12 At 100 Pan 0 Tilt 90 Time 5 #"
    assert cmds[1] == "Chan 10 Thru 12 Hue 240 Saturation 100 Time 5 #"


def test_build_empty_raises() -> None:
    with pytest.raises(ValueError):
        build_set_commands(ChannelSet(channels=[5]))


def test_build_set_command_joins_for_compat() -> None:
    cs = channel_set_from_spec([5], intensity=80, color="#ff0000")
    assert build_set_command(cs) == "Chan 5 At 80 # Chan 5 Hue 0 Saturation 100 #"


def test_num_formatting_drops_trailing_zero() -> None:
    assert build_set_commands(ChannelSet(channels=[5], intensity=80.0)) == ["Chan 5 At 80 #"]
    assert build_set_commands(ChannelSet(channels=[5], intensity=33.5)) == ["Chan 5 At 33.5 #"]
