"""Unit tests for eos_console (submaster/macro builders + named-list parser)
and the generic params path in set_channels."""

from __future__ import annotations

from pythonosc.osc_message_builder import build_msg

from eos_mcp.eos_console import (
    macro_fire_command,
    parse_named_list,
    preset_delete_command,
    preset_label_command,
    preset_record_command,
    sub_delete_command,
    sub_fire_command,
    sub_label_command,
    sub_record_command,
)
from eos_mcp.eos_fixture import ChannelSet, build_set_commands


def test_sub_record_command() -> None:
    # `# #`: recording over an existing sub prompts "Please Confirm" and a
    # single `#` silently never commits (verified live). No inline Label —
    # a Label clause swallows the confirm `#` as label text.
    assert sub_record_command(1) == "Record Sub 1 # #"


def test_sub_label_command() -> None:
    assert sub_label_command(2, "Cyc Wash") == "Sub 2 Label Cyc Wash #"


def test_sub_fire_command() -> None:
    assert sub_fire_command(1) == "Sub 1 At Full #"
    assert sub_fire_command(1, 50) == "Sub 1 At 50 #"
    assert sub_fire_command(1, "Out") == "Sub 1 At Out #"
    assert sub_fire_command(1, 33.5) == "Sub 1 At 33.5 #"


def test_sub_delete_command_double_confirm() -> None:
    assert sub_delete_command(3) == "Delete Sub 3 # #"


def test_macro_fire_command() -> None:
    assert macro_fire_command(901) == "Macro 901 #"


def test_preset_record_command() -> None:
    # Record_Only by default + `# #` overwrite confirm (both verified live)
    assert preset_record_command(6) == "Record_Only Preset 6 # #"
    assert preset_record_command(6, record_only=False) == "Record Preset 6 # #"
    assert preset_record_command(2.5) == "Record_Only Preset 2.5 # #"


def test_preset_label_command() -> None:
    assert preset_label_command(6, "Base Wash") == "Preset 6 Label Base Wash #"


def test_preset_delete_command() -> None:
    assert preset_delete_command(6) == "Delete Preset 6 # #"


def test_parse_named_list() -> None:
    msgs = [
        build_msg("/eos/out/get/sub/1/list/0/3", [0, "u1", "Front"]),
        build_msg("/eos/out/get/sub/2/list/0/3", [1, "u2", "Cyc"]),
        build_msg("/eos/out/get/sub/3/list/0/3", [2, "", ""]),  # no uid -> skipped
    ]
    subs = parse_named_list(msgs, "sub")
    assert subs == [{"num": 1.0, "label": "Front"}, {"num": 2.0, "label": "Cyc"}]


def test_parse_named_list_macro_family() -> None:
    msgs = [build_msg("/eos/out/get/macro/5/list/0/3", [0, "m5", "GoToBlack"])]
    assert parse_named_list(msgs, "macro") == [{"num": 5.0, "label": "GoToBlack"}]


# --------------------------------------------------------------------- params


def test_extra_params_underscore_joined() -> None:
    cs = ChannelSet(channels=[10], intensity=100, extra={"Shutter Strobe": 5, "Gobo Select": 2})
    cmd = build_set_commands(cs)[0]
    assert "Shutter_Strobe 5" in cmd
    assert "Gobo_Select 2" in cmd
    assert cmd.startswith("Chan 10 At 100")


def test_extra_param_single_word() -> None:
    cs = ChannelSet(channels=[5], extra={"Frost": 50})
    assert build_set_commands(cs) == ["Chan 5 Frost 50 #"]
