"""Unit tests for eos_caps: capability derivation from parameters, and the
ASCII parser's $ParamType / $$PersChan extraction."""

from __future__ import annotations

from pathlib import Path

from eos_mcp.eos_ascii import parse_ascii_file
from eos_mcp.eos_caps import (
    capabilities_for,
    channel_capabilities,
    derive_color_model,
)
from eos_mcp.eos_show import Channel, Param, PatchPart

FIXTURE = Path(__file__).parent / "fixtures" / "capabilities.asc"


def _params(*pairs: tuple[str, str]) -> list[Param]:
    return [Param(name=n, category=c) for n, c in pairs]


# --------------------------------------------------------------------- color model


def test_color_model_rgb() -> None:
    p = _params(("Red", "Color"), ("Green", "Color"), ("Blue", "Color"))
    assert derive_color_model(p) == "rgb"


def test_color_model_rgbw() -> None:
    p = _params(
        ("Red", "Color"), ("Green", "Color"), ("Blue", "Color"), ("White", "Color")
    )
    assert derive_color_model(p) == "rgbw"


def test_color_model_cmy() -> None:
    p = _params(("Cyan", "Color"), ("Magenta", "Color"), ("Yellow", "Color"))
    assert derive_color_model(p) == "cmy"


def test_color_model_hsi() -> None:
    p = _params(("Hue", "Color"), ("Saturation", "Color"))
    assert derive_color_model(p) == "hsi"


def test_color_model_wheel() -> None:
    p = _params(("Color Select", "Color"))
    assert derive_color_model(p) == "wheel"


def test_color_model_none() -> None:
    assert derive_color_model(_params(("Intens", "Intensity"))) == "none"


# --------------------------------------------------------------------- capabilities_for


def test_caps_dimmer() -> None:
    caps = capabilities_for(_params(("Intens", "Intensity")))
    assert caps.has_intensity
    assert not caps.has_color
    assert not caps.has_focus
    assert caps.summary() == "intensity"


def test_caps_rgbw_mover() -> None:
    caps = capabilities_for(
        _params(
            ("Intens", "Intensity"),
            ("Pan", "Focus"),
            ("Tilt", "Focus"),
            ("Red", "Color"),
            ("Green", "Color"),
            ("Blue", "Color"),
            ("White", "Color"),
            ("Zoom", "Form"),
            ("Gobo Select", "Image"),
        )
    )
    assert caps.has_intensity
    assert caps.has_focus
    assert caps.color_model == "rgbw"
    assert caps.has_zoom
    assert caps.has_gobo
    assert "color:rgbw" in caps.summary()


def test_caps_params_by_category() -> None:
    caps = capabilities_for(
        _params(("Intens", "Intensity"), ("Red", "Color"), ("Pan", "Focus"))
    )
    assert caps.params_by_category["Color"] == ["Red"]
    assert caps.params_by_category["Focus"] == ["Pan"]


# --------------------------------------------------------------------- from ASCII


def test_ascii_extracts_params() -> None:
    show = parse_ascii_file(FIXTURE)
    rgbw = show.channel(3)  # RGBW Mover
    names = {p.name for p in rgbw.primary.params}
    assert {"Intens", "Pan", "Tilt", "Red", "Green", "Blue", "White"} <= names


def test_ascii_capabilities_per_fixture() -> None:
    show = parse_ascii_file(FIXTURE)
    expected = {
        1: ("none", False, False),     # Dimmer
        2: ("rgb", False, False),      # RGB LED
        3: ("rgbw", True, True),       # RGBW Mover (color, focus, zoom)
        4: ("cmy", True, True),        # CMY Mover
        5: ("hsi", False, False),      # HSI LED
    }
    for num, (model, focus, _has_extra) in expected.items():
        caps = channel_capabilities(show.channel(num))
        assert caps.color_model == model, f"ch{num} color_model"
        assert caps.has_focus == focus, f"ch{num} focus"
    # spot-check extras
    assert channel_capabilities(show.channel(3)).has_zoom
    assert channel_capabilities(show.channel(4)).has_iris
    assert channel_capabilities(show.channel(4)).has_frost


# --------------------------------------------------------------------- heuristic fallback


def test_heuristic_when_no_params() -> None:
    """A channel with no param data falls back to a model-name heuristic."""
    led = Channel(num=1, parts=[PatchPart(chan=1, manufacturer="ETC", model="S4 LED Lustr+")])
    assert channel_capabilities(led).has_color

    mover = Channel(num=2, parts=[PatchPart(chan=2, manufacturer="Martin", model="MAC Aura")])
    mcaps = channel_capabilities(mover)
    assert mcaps.has_focus
    assert mcaps.has_color

    dim = Channel(num=3, parts=[PatchPart(chan=3, manufacturer="Generic", model="Dimmer")])
    assert not channel_capabilities(dim).has_color
