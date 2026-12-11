"""Unit tests for effects: the fx parser and the command/classification
helpers in eos_effect."""

from __future__ import annotations

import pytest
from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import build_msg

from eos_mcp.eos_effect import (
    BUILTIN_EFFECTS,
    CREATABLE_TYPES,
    EFFECT_ATTRIBUTES,
    apply_effect_command,
    clear_effect_command,
    copy_effect_command,
    create_effect_command,
    edit_effect_commands,
    effect_label_command,
    effect_param,
)
from eos_mcp.eos_show import parse_fx_messages


def _fx(num: int, label: str, fx_type: str, scale: int) -> OscMessage:
    addr = f"/eos/out/get/fx/{num}/list/0/8"
    args = [0, f"uid-{num}", label, fx_type, "Immediate", "Immediate", "Infinite", scale]
    return build_msg(addr, args)


# --------------------------------------------------------------------- parser


def test_parse_fx_basic() -> None:
    msgs = [
        _fx(917, "Rainbow RGB", "Linear", 100),
        _fx(901, "Circle", "Focus", 25),
    ]
    fx = parse_fx_messages(msgs)
    assert [e.num for e in fx] == [901.0, 917.0]  # sorted
    rainbow = fx[1]
    assert rainbow.label == "Rainbow RGB"
    assert rainbow.fx_type == "Linear"
    assert rainbow.scale == 100


def test_parse_fx_skips_empty_uid() -> None:
    bad = build_msg("/eos/out/get/fx/950/list/0/8", [0, "", "", "", "", "", "", 100])
    assert parse_fx_messages([bad]) == []


def test_parse_fx_dedup() -> None:
    msgs = [_fx(917, "Rainbow RGB", "Linear", 100), _fx(917, "Rainbow RGB", "Linear", 100)]
    assert len(parse_fx_messages(msgs)) == 1


# --------------------------------------------------------------------- helpers


def test_effect_param_classification() -> None:
    assert effect_param(917) == "color"   # Rainbow RGB
    assert effect_param(918) == "color"   # Rainbow CMY
    assert effect_param(901) == "focus"   # Circle
    assert effect_param(909) == "focus"   # Ballyhoo
    assert effect_param(915) == "intensity"  # Ramp
    assert effect_param(950) is None      # unknown/custom


def test_builtin_library_complete() -> None:
    # the verified built-in range
    assert set(BUILTIN_EFFECTS) == set(range(901, 919))
    assert BUILTIN_EFFECTS[917] == ("Rainbow RGB", "color")


def test_apply_effect_command() -> None:
    assert apply_effect_command([21, 22, 23], 917) == "Chan 21 Thru 23 Effect 917 #"
    assert apply_effect_command([5], 901.0) == "Chan 5 Effect 901 #"


def test_clear_effect_command() -> None:
    assert clear_effect_command([21, 22, 23]) == "Chan 21 Thru 23 Effect #"


def test_apply_effect_fractional() -> None:
    assert apply_effect_command([5], 12.5) == "Chan 5 Effect 12.5 #"


# --------------------------------------------------------------------- create/copy


def test_copy_effect_command() -> None:
    # `# #` confirms an overwrite of an existing destination effect (which
    # otherwise stalls at "Please Confirm"); harmless on a fresh number.
    assert copy_effect_command(917, 950) == "Effect 917 Copy_To Effect 950 # #"


def test_create_effect_command_types() -> None:
    assert create_effect_command(950, "absolute") == "Effect 950 Type Absolute #"
    assert create_effect_command(951, "Color") == "Effect 951 Type Color #"
    assert create_effect_command(952, "focus") == "Effect 952 Type Focus #"
    assert create_effect_command(953, "linear") == "Effect 953 Type Linear #"


def test_create_effect_command_rejects_non_keyword_types() -> None:
    # step has no Type *keyword* (it uses the {Step Based} softkey, handled by
    # the create_effect tool) — the command builder refuses it.
    with pytest.raises(ValueError, match="no Type keyword|softkey"):
        create_effect_command(950, "step")
    with pytest.raises(ValueError):
        create_effect_command(950, "bogus")


def test_creatable_types() -> None:
    assert set(CREATABLE_TYPES) == {"absolute", "linear", "focus", "color"}


def test_effect_label_command() -> None:
    assert effect_label_command(950, "My Rainbow") == "Effect 950 Label My Rainbow #"


# --------------------------------------------------------------------- edit


def test_edit_effect_commands_properties() -> None:
    cmds = edit_effect_commands(950, scale=200, rate=50, time=8, duration=10)
    assert cmds == [
        "Effect 950 Scale 200 #",
        "Effect 950 Rate 50 #",
        "Effect 950 Time 8 #",
        "Effect 950 Duration 10 #",
    ]


def test_edit_effect_commands_label_and_attributes() -> None:
    cmds = edit_effect_commands(950, label="Slow Rainbow", attributes=["bounce", "Build"])
    assert "Effect 950 Label Slow Rainbow #" in cmds
    assert "Effect 950 Bounce #" in cmds
    assert "Effect 950 Build #" in cmds


def test_edit_effect_commands_rejects_unknown_attribute() -> None:
    with pytest.raises(ValueError, match="not settable over OSC"):
        edit_effect_commands(950, attributes=["reverse"])  # reverse is UI-only


def test_edit_effect_commands_empty() -> None:
    assert edit_effect_commands(950) == []


def test_effect_attributes_set() -> None:
    assert set(EFFECT_ATTRIBUTES) == {"bounce", "build", "positive", "negative"}
