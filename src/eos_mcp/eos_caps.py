"""Derive fixture capabilities from parameter lists.

This is the "knowledge layer" (see the Architecture decision in the plan):
the MCP loads each fixture's parameters and works out what it can do —
intensity, focus (pan/tilt), and its color model (RGB / RGBW / CMY / HSI /
color-wheel) — so it can reason about the rig ("which fixtures in E3 have
color?"). Execution still goes through Eos's native engine; this module
only classifies, it does not drive anything.

Pure functions over `eos_show.Param` lists, so they're trivially testable.
"""

from __future__ import annotations

from collections import defaultdict

from pydantic import BaseModel, Field

from .eos_show import Channel, Param, PatchPart

# Eos parameter category numbers -> names (from the ASCII $ParamType records).
CATEGORY_NAMES: dict[int, str] = {
    1: "Intensity",
    2: "Focus",
    3: "Color",
    4: "Image",
    5: "Form",
    6: "Shutter",
    7: "Control",
}


class FixtureCapabilities(BaseModel):
    """What a fixture can do, derived from its parameters."""

    has_intensity: bool = False
    has_focus: bool = False  # both pan and tilt present
    has_pan: bool = False
    has_tilt: bool = False
    color_model: str = "none"  # none | rgb | rgbw | cmy | hsi | wheel
    has_color: bool = False
    has_zoom: bool = False
    has_iris: bool = False
    has_gobo: bool = False
    has_frost: bool = False
    param_names: list[str] = Field(default_factory=list)
    params_by_category: dict[str, list[str]] = Field(default_factory=dict)

    def summary(self) -> str:
        bits = []
        if self.has_intensity:
            bits.append("intensity")
        if self.has_focus:
            bits.append("pan/tilt")
        elif self.has_pan or self.has_tilt:
            bits.append("pan" if self.has_pan else "tilt")
        if self.has_color:
            bits.append(f"color:{self.color_model}")
        for flag, name in (
            (self.has_zoom, "zoom"),
            (self.has_iris, "iris"),
            (self.has_gobo, "gobo"),
            (self.has_frost, "frost"),
        ):
            if flag:
                bits.append(name)
        return ", ".join(bits) if bits else "intensity-only"


def _names(params: list[Param]) -> set[str]:
    return {p.name.strip().lower() for p in params if p.name}


def derive_color_model(params: list[Param]) -> str:
    """Classify a fixture's color model from its parameter names.

    Returns one of: rgbw, rgb, cmy, hsi, wheel, none.
    """
    names = _names(params)
    has_rgb = {"red", "green", "blue"} <= names
    if has_rgb:
        # RGBW / RGBA / RGBL all read as an additive engine; flag white if present
        if any(n in names for n in ("white", "amber", "lime", "cyan", "indigo", "uv")):
            return "rgbw"
        return "rgb"
    if {"cyan", "magenta", "yellow"} <= names:
        return "cmy"
    if {"hue", "saturation"} <= names:
        return "hsi"
    # color-mixing absent but a color wheel / scroller present
    if any(("color" in n or "scroll" in n or "gel" in n) for n in names):
        return "wheel"
    return "none"


def capabilities_for(params: list[Param]) -> FixtureCapabilities:
    """Build a FixtureCapabilities from a parameter list."""
    names = _names(params)
    by_cat: dict[str, list[str]] = defaultdict(list)
    for p in params:
        if p.name:
            by_cat[p.category or "Uncategorized"].append(p.name)

    color_model = derive_color_model(params)
    has_pan = "pan" in names
    has_tilt = "tilt" in names

    def _any(*subs: str) -> bool:
        return any(any(s in n for s in subs) for n in names)

    return FixtureCapabilities(
        has_intensity=("intens" in names or "intensity" in names or _any("intens")),
        has_pan=has_pan,
        has_tilt=has_tilt,
        has_focus=has_pan and has_tilt,
        color_model=color_model,
        has_color=color_model != "none",
        has_zoom=_any("zoom"),
        has_iris=_any("iris"),
        has_gobo=_any("gobo"),
        has_frost=_any("frost", "diffus"),
        param_names=sorted({p.name for p in params if p.name}),
        params_by_category={k: sorted(v) for k, v in by_cat.items()},
    )


def channel_capabilities(channel: Channel) -> FixtureCapabilities:
    """Capabilities of a channel, from its primary part's parameters.

    Falls back to a manufacturer/model heuristic when no parameter data is
    available (e.g. a live load without an ASCII export)."""
    primary = channel.primary
    if primary is None:
        return FixtureCapabilities()
    if primary.params:
        return capabilities_for(primary.params)
    return _heuristic_from_model(primary)


def _heuristic_from_model(part: PatchPart) -> FixtureCapabilities:
    """Coarse capability guess from the model name when no params are known.

    Better than nothing for a live load; the ASCII export gives the real
    parameter list and should be preferred.
    """
    model = f"{part.manufacturer} {part.model}".lower()
    caps = FixtureCapabilities(has_intensity=True)
    if any(k in model for k in ("led", "lustr", "colorsource", "color source", "rgb", "lustr+")):
        caps.has_color = True
        caps.color_model = "rgb"
    if any(k in model for k in ("mac", "aura", "mover", "spot", "wash", "beam", "moving")):
        caps.has_focus = True
        caps.has_pan = True
        caps.has_tilt = True
        if not caps.has_color:
            caps.has_color = True
            caps.color_model = "rgb"
    if "dimmer" in model and not caps.has_color:
        caps.color_model = "none"
        caps.has_color = False
    return caps


__all__ = [
    "CATEGORY_NAMES",
    "FixtureCapabilities",
    "capabilities_for",
    "channel_capabilities",
    "derive_color_model",
]
