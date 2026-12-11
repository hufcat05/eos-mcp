"""Unit tests for eos_scene: the capability-aware scene -> ChannelSet
translation that powers create_scene_in_sandbox."""

from __future__ import annotations

import pytest

from eos_mcp.eos_color import ColorParseError
from eos_mcp.eos_fixture import build_set_commands
from eos_mcp.eos_scene import SceneLayer, layer_channel_sets, scene_channel_sets

# --------------------------------------------------------------------- single layer


def test_layer_intensity_only() -> None:
    sets = layer_channel_sets(SceneLayer(channels=[1, 2, 3], intensity=80))
    assert len(sets) == 1
    assert build_set_commands(sets[0]) == ["Chan 1 Thru 3 At 80 #"]


def test_layer_color_only_all_capable() -> None:
    layer = SceneLayer(channels=[10, 11], color="red")
    sets = layer_channel_sets(layer, color_capable={10, 11})
    assert len(sets) == 1
    assert build_set_commands(sets[0]) == ["Chan 10 + 11 Hue 0 Saturation 100 #"]


def test_layer_intensity_and_color_split_into_two_sets() -> None:
    layer = SceneLayer(channels=[10, 11], intensity=100, color="blue")
    sets = layer_channel_sets(layer, color_capable={10, 11})
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds == [
        "Chan 10 + 11 At 100 #",
        "Chan 10 + 11 Hue 240 Saturation 100 #",
    ]


def test_layer_color_filtered_to_capable_subset() -> None:
    # chans 1 (dimmer) + 10,11 (color movers); color only on the movers,
    # intensity on all three.
    layer = SceneLayer(channels=[1, 10, 11], intensity=90, color="amber")
    sets = layer_channel_sets(layer, color_capable={10, 11})
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds[0] == "Chan 1 + 10 + 11 At 90 #"
    assert cmds[1].startswith("Chan 10 + 11 Hue")
    assert "Saturation" in cmds[1]


def test_layer_color_but_no_capable_channels_drops_color() -> None:
    # a dimmer-only layer asked for color -> intensity set only, no color cmd
    layer = SceneLayer(channels=[1, 2], intensity=50, color="red")
    sets = layer_channel_sets(layer, color_capable=set())
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds == ["Chan 1 + 2 At 50 #"]


def test_layer_color_none_means_no_filtering() -> None:
    # when capability info is absent, color applies to all channels
    layer = SceneLayer(channels=[5, 6], color="green")
    sets = layer_channel_sets(layer, color_capable=None)
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds == ["Chan 5 + 6 Hue 120 Saturation 100 #"]


def test_layer_focus_params() -> None:
    layer = SceneLayer(channels=[10], intensity=100, pan=45, tilt=-30)
    sets = layer_channel_sets(layer, color_capable={10})
    assert build_set_commands(sets[0]) == ["Chan 10 At 100 Pan 45 Tilt -30 #"]


def test_layer_no_channels_raises() -> None:
    with pytest.raises(ValueError):
        layer_channel_sets(SceneLayer(channels=[], intensity=50))


def test_layer_bad_color_raises() -> None:
    with pytest.raises(ColorParseError):
        layer_channel_sets(
            SceneLayer(channels=[1], color="notacolor"), color_capable={1}
        )


# --------------------------------------------------------------------- multi-layer scene


def test_scene_two_layers_order_preserved() -> None:
    layers = [
        SceneLayer(channels=[1, 2], intensity=100, color="warm"),  # DSC wash
        SceneLayer(channels=[10], intensity=60, color="cool"),  # USR fill
    ]
    cap = {1: True, 2: True, 10: True}
    sets = scene_channel_sets(layers, color_capable=cap)
    cmds = [c for s in sets for c in build_set_commands(s)]
    # layer 0 intensity, layer 0 color, layer 1 intensity, layer 1 color
    assert cmds[0] == "Chan 1 + 2 At 100 #"
    assert cmds[1].startswith("Chan 1 + 2 Hue")
    assert cmds[2] == "Chan 10 At 60 #"
    assert cmds[3].startswith("Chan 10 Hue")


def test_scene_skips_empty_layers() -> None:
    layers = [
        SceneLayer(channels=[1], intensity=50),
        SceneLayer(channels=[2]),  # empty (no params) -> skipped
    ]
    sets = scene_channel_sets(layers, color_capable={1: True, 2: True})
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds == ["Chan 1 At 50 #"]


def test_scene_capability_filter_mixed_rig() -> None:
    # one layer over a mixed area: dimmers (1,2) + color mover (10)
    layers = [SceneLayer(channels=[1, 2, 10], intensity=80, color="red")]
    cap = {1: False, 2: False, 10: True}
    sets = scene_channel_sets(layers, color_capable=cap)
    cmds = [c for s in sets for c in build_set_commands(s)]
    assert cmds[0] == "Chan 1 + 2 + 10 At 80 #"
    assert cmds[1] == "Chan 10 Hue 0 Saturation 100 #"


def test_scene_empty_list() -> None:
    assert scene_channel_sets([]) == []
