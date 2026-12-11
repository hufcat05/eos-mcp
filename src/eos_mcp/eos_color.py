"""Color parsing and conversion for Eos channel control.

Policy (verified live on a real MAC Aura — see docs/eos-osc-findings.md):
set color via the command-line **`Hue <h> Saturation <s>`** keywords, sent
as their OWN `/eos/newcmd` command (separate from `At`/intensity). Eos
maps Hue/Saturation to whatever the fixture natively supports (RGB, RGBW,
CMY, HSI, color wheel) — one command works across a mixed rig. NOTE: the
`/eos/colorhs` OSC command was tested and is a NO-OP on this firmware;
and combining `Hue/Saturation` with `At` in a single command silently
drops the color, so it must be its own command. This module turns human
color specs into the (hue, saturation) pair those keywords want.

Accepted color specs (case-insensitive):
  - hex:        "#ff8800", "ff8800", "#f80"
  - rgb tuple:  "rgb(255,136,0)" or "255,136,0"
  - named:      "warm", "cool", "amber", "red", "lavender", ... (table below)
  - color temp: "3200k", "5600K"  (approx white point on the warm/cool axis)

Hue is 0-360, saturation 0-100 (Eos colorhs ranges).
"""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class HueSat:
    """A hue (0-360) / saturation (0-100) pair for /eos/colorhs."""

    hue: float
    sat: float

    def rounded(self) -> tuple[float, float]:
        return (round(self.hue, 1), round(self.sat, 1))


class ColorParseError(ValueError):
    """Raised when a color spec can't be understood."""


# Named colors → hex. Gels/theatrical names lean warm/saturated like a
# designer would expect ("amber", "lavender", "straw").
NAMED_COLORS: dict[str, str] = {
    "white": "#ffffff",
    "red": "#ff0000",
    "green": "#00ff00",
    "blue": "#0000ff",
    "cyan": "#00ffff",
    "magenta": "#ff00ff",
    "yellow": "#ffff00",
    "orange": "#ff7f00",
    "amber": "#ff7e00",
    "gold": "#ffcc33",
    "straw": "#ffe066",
    "warm": "#ffb347",  # warm amber
    "warmwhite": "#ffd9a0",
    "cool": "#a0c8ff",
    "coolwhite": "#cfe2ff",
    "lavender": "#b57edc",
    "pink": "#ff69b4",
    "rose": "#ff4d6d",
    "purple": "#8000ff",
    "indigo": "#4b0082",
    "teal": "#008080",
    "lime": "#bfff00",
    "sky": "#87ceeb",
    "deepblue": "#1a1aff",
    "congo": "#3300cc",
    "sunset": "#ff5e3a",
    "fire": "#ff3300",
}


_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_RE = re.compile(
    r"^(?:rgb\()?\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)?$"
)
_CCT_RE = re.compile(r"^(\d{3,5})\s*k$", re.IGNORECASE)


def parse_color(spec: str) -> HueSat:
    """Parse any supported color spec into a `HueSat`."""
    if spec is None:
        raise ColorParseError("color spec is None")
    s = spec.strip().lower()
    if not s:
        raise ColorParseError("empty color spec")

    # Named color
    key = s.replace(" ", "").replace("-", "").replace("_", "")
    if key in NAMED_COLORS:
        return hex_to_huesat(NAMED_COLORS[key])

    # Color temperature
    m = _CCT_RE.match(s)
    if m:
        return cct_to_huesat(int(m.group(1)))

    # Hex
    if _HEX_RE.match(s):
        return hex_to_huesat(s)

    # rgb(...) or "r,g,b"
    m = _RGB_RE.match(s)
    if m:
        r, g, b = (int(m.group(i)) for i in (1, 2, 3))
        if max(r, g, b) > 255:
            raise ColorParseError(f"rgb component out of range: {spec!r}")
        return rgb_to_huesat(r, g, b)

    raise ColorParseError(f"unrecognized color: {spec!r}")


def parse_color_rgb(spec: str) -> tuple[int, int, int]:
    """Parse any supported color spec into 0-255 RGB.

    Mirrors parse_color but returns RGB, for fixtures driven by direct
    Red/Green/Blue parameters rather than Eos's hue/sat color engine.
    """
    s = (spec or "").strip().lower()
    if not s:
        raise ColorParseError("empty color spec")
    key = s.replace(" ", "").replace("-", "").replace("_", "")
    if key in NAMED_COLORS:
        return hex_to_rgb(NAMED_COLORS[key])
    if _CCT_RE.match(s):
        return huesat_to_rgb(cct_to_huesat(int(s[:-1])))
    if _HEX_RE.match(s):
        return hex_to_rgb(s)
    m = _RGB_RE.match(s)
    if m:
        r, g, b = (int(m.group(i)) for i in (1, 2, 3))
        if max(r, g, b) > 255:
            raise ColorParseError(f"rgb component out of range: {spec!r}")
        return r, g, b
    raise ColorParseError(f"unrecognized color: {spec!r}")


def huesat_to_rgb(hs: HueSat, value: float = 1.0) -> tuple[int, int, int]:
    """Convert a HueSat (+ brightness value 0-1) back to 0-255 RGB."""
    r, g, b = colorsys.hsv_to_rgb(hs.hue / 360.0, hs.sat / 100.0, value)
    return round(r * 255), round(g * 255), round(b * 255)


def hex_to_huesat(hex_str: str) -> HueSat:
    r, g, b = hex_to_rgb(hex_str)
    return rgb_to_huesat(r, g, b)


def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ColorParseError(f"bad hex color: {hex_str!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_huesat(r: int, g: int, b: int) -> HueSat:
    """Convert 0-255 RGB to Eos hue (0-360) / saturation (0-100).

    Uses HSV's hue and saturation (value/brightness is intensity, which
    Eos controls separately, so we drop it).
    """
    h, s, _v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return HueSat(hue=h * 360.0, sat=s * 100.0)


def cct_to_huesat(kelvin: int) -> HueSat:
    """Approximate a white color temperature on the warm/cool axis.

    This is a deliberately simple mapping for theatrical use: lower K =
    warm amber, higher K = cool blue, ~5600K ≈ near-white. Saturation
    scales with distance from neutral so 3200K reads visibly warm and
    6500K visibly cool without being fully saturated.
    """
    k = max(1000, min(12000, kelvin))
    neutral = 5600
    if k <= neutral:
        # warm side: hue ~30 (amber), saturation grows as K drops
        frac = (neutral - k) / (neutral - 1000)  # 0 at 5600, 1 at 1000
        return HueSat(hue=30.0, sat=round(min(80.0, frac * 80.0), 1))
    # cool side: hue ~220 (blue), saturation grows as K rises
    frac = (k - neutral) / (12000 - neutral)  # 0 at 5600, 1 at 12000
    return HueSat(hue=220.0, sat=round(min(60.0, frac * 60.0), 1))


def known_color_names() -> list[str]:
    return sorted(NAMED_COLORS)


__all__ = [
    "ColorParseError",
    "HueSat",
    "cct_to_huesat",
    "hex_to_huesat",
    "hex_to_rgb",
    "huesat_to_rgb",
    "known_color_names",
    "parse_color",
    "parse_color_rgb",
    "rgb_to_huesat",
]
