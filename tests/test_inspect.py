"""Unit tests for eos_inspect (live-state summariser) and the effect
parameter/action command builders."""

from __future__ import annotations

from eos_mcp.eos_effect import effect_action_command, effect_parameters_command
from eos_mcp.eos_inspect import moving_params, summarize_samples, wheel_label


def test_wheel_label() -> None:
    assert wheel_label("Pan  [40]") == "Pan"
    assert wheel_label("Intens  [85]") == "Intens"
    assert wheel_label("Shutter Strobe  [22]") == "Shutter Strobe"


def test_summarize_detects_movement() -> None:
    samples = [("Pan", 20.0), ("Pan", 40.0), ("Pan", 60.0), ("Tilt", 50.0), ("Tilt", 50.0)]
    s = summarize_samples(samples)
    assert s["Pan"]["moving"] is True
    assert s["Pan"]["span"] == 40.0
    assert s["Pan"]["current"] == 60.0
    assert s["Tilt"]["moving"] is False
    assert s["Tilt"]["span"] == 0.0
    assert moving_params(s) == ["Pan"]


def test_summarize_threshold() -> None:
    # tiny jitter under the threshold is not "moving"
    s = summarize_samples([("Tilt", 50.0), ("Tilt", 50.5)], move_threshold=1.0)
    assert s["Tilt"]["moving"] is False


def test_summarize_current_is_last() -> None:
    s = summarize_samples([("Intens", 0.0), ("Intens", 85.0)])
    assert s["Intens"]["current"] == 85.0


# --------------------------------------------------------------------- effect params/actions


def test_effect_parameters_command_lists_all() -> None:
    assert effect_parameters_command(950, ["Pan", "Tilt"]) == "Effect 950 Parameters Pan Tilt #"
    assert effect_parameters_command(950, ["Tilt"]) == "Effect 950 Parameters Tilt #"


def test_effect_parameters_underscores() -> None:
    assert (
        effect_parameters_command(950, ["Shutter Strobe"])
        == "Effect 950 Parameters Shutter_Strobe #"
    )


def test_effect_action_command() -> None:
    assert (
        effect_action_command(951, 1, {"Red": 100, "Green": 0, "Blue": 0})
        == "Effect 951 Action 1 Red 100 Green 0 Blue 0 #"
    )
