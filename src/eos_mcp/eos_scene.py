"""Multi-layer scene model -> channel sets, for the natural-language scene
tool (Phase 9).

The division of labor (see the architecture decision in the plan):

* The **caller** (the Claude skill) does the creative reasoning. It turns
  *"make a sunset in E3"* into a concrete `Scene`: which areas/channels, what
  intensity, what color. The skill picks the colors; this module does not.
* This **module** is the deterministic plumbing. It takes resolved channel
  lists plus per-fixture capability info and produces the exact
  `ChannelSet`s to send — crucially, **color is applied only to
  color-capable fixtures**, while intensity/focus apply to every targeted
  channel. That capability-aware split is the whole point: a "warm wash in
  E3" should dim the conventionals AND tint the LEDs/movers, not try (and
  silently fail) to color a dimmer.

Pure functions here; the async apply/record orchestration lives in the MCP
tool, which owns the `EosClient` and `Sandbox`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .eos_fixture import ChannelSet, channel_set_from_spec


@dataclass
class SceneLayer:
    """One layer of a scene: a selection plus the look to put on it.

    `channels` must already be resolved to absolute channel numbers (the MCP
    tool expands any area name first). A layer with color set will, when
    `color_capable` is supplied to `layer_channel_sets`, apply that color
    only to the color-capable members — intensity/focus still apply to all.
    """

    channels: list[int] = field(default_factory=list)
    intensity: float | None = None
    color: str | None = None
    color_space: str = "hs"
    pan: float | None = None
    tilt: float | None = None
    zoom: float | None = None
    iris: float | None = None
    time: float | None = None

    def is_empty(self) -> bool:
        return not self.channels or (
            self.intensity is None
            and self.color is None
            and self.pan is None
            and self.tilt is None
            and self.zoom is None
            and self.iris is None
        )


def layer_channel_sets(
    layer: SceneLayer,
    color_capable: set[int] | None = None,
) -> list[ChannelSet]:
    """Translate one scene layer into the `ChannelSet`s to apply.

    Returns up to two channel sets:
      1. intensity + focus + beam over **all** of the layer's channels, and
      2. color over only the **color-capable** channels (when
         `color_capable` is given; otherwise color goes to all channels).

    The split keeps color off fixtures that can't render it (dimmers) while
    still dimming/moving them. If a layer requests color but none of its
    channels are color-capable, the color set is omitted (and the caller can
    warn). Raises ValueError if the layer selects no channels, and
    ColorParseError if the color string can't be parsed.
    """
    if not layer.channels:
        raise ValueError("scene layer has no channels")

    chans = sorted(set(layer.channels))
    sets: list[ChannelSet] = []

    # 1) Non-color parameters over every targeted channel.
    has_noncolor = any(
        v is not None
        for v in (layer.intensity, layer.pan, layer.tilt, layer.zoom, layer.iris)
    )
    if has_noncolor:
        sets.append(
            channel_set_from_spec(
                chans,
                intensity=layer.intensity,
                pan=layer.pan,
                tilt=layer.tilt,
                zoom=layer.zoom,
                iris=layer.iris,
                time=layer.time,
            )
        )

    # 2) Color over the color-capable subset only.
    if layer.color is not None:
        color_chans = (
            chans
            if color_capable is None
            else [c for c in chans if c in color_capable]
        )
        if color_chans:
            sets.append(
                channel_set_from_spec(
                    color_chans,
                    color=layer.color,
                    color_space=layer.color_space,
                    time=layer.time,
                )
            )

    return sets


def scene_channel_sets(
    layers: list[SceneLayer],
    color_capable: dict[int, bool] | None = None,
) -> list[ChannelSet]:
    """Flatten a whole scene's layers into the ordered `ChannelSet`s to send.

    `color_capable` maps channel number -> whether it can render color; it's
    used to filter color application per layer. Layers are processed in
    order so later layers override earlier ones on overlapping channels
    (last-writer-wins, matching how the console applies sequential commands).
    """
    capable_set: set[int] | None = None
    if color_capable is not None:
        capable_set = {c for c, ok in color_capable.items() if ok}

    out: list[ChannelSet] = []
    for layer in layers:
        if layer.is_empty():
            continue
        out.extend(layer_channel_sets(layer, color_capable=capable_set))
    return out


__all__ = [
    "SceneLayer",
    "layer_channel_sets",
    "scene_channel_sets",
]
