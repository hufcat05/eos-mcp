"""Build Eos command-line strings to set channel parameters live.

`set_channels` over OSC works by sending `/eos/newcmd "<command line> #"`.
This module builds those command strings (pure functions, easily tested)
and a thin async applier that sends them via an `EosClient`.

Parameter handling:
  - intensity        -> `At <level>`
  - color (HueSat)   -> `Hue <h> Saturation <s>`  (Eos maps to the
                        fixture's native color engine; works on RGB, CMY,
                        HSI, color-wheel fixtures)
  - pan / tilt       -> `Pan <deg> Tilt <deg>`
  - zoom / iris      -> `Zoom <n>` / `Iris <n>`
  - generic params   -> `<Param> <value>` for anything else by name

A fade time (`Time <sec>`) is appended once at the end so the whole
change honors it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .eos_color import HueSat, parse_color, parse_color_rgb

if TYPE_CHECKING:
    from .eos_osc import EosClient


def format_selection_runs(nums_in: list[int]) -> str:
    """Compact a number list into Eos selection syntax, collapsing runs
    into `lo Thru hi` and joining with `+`.

    e.g. [1,2,3,5,10,11,12] -> "1 Thru 3 + 5 + 10 Thru 12"
    """
    if not nums_in:
        raise ValueError("empty selection")
    nums = sorted(set(nums_in))
    runs: list[tuple[int, int]] = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        runs.append((start, prev))
        start = prev = n
    runs.append((start, prev))

    parts: list[str] = []
    for lo, hi in runs:
        if lo == hi:
            parts.append(str(lo))
        elif hi == lo + 1:
            parts.extend([str(lo), str(hi)])
        else:
            parts.append(f"{lo} Thru {hi}")
    return " + ".join(parts)


def format_channel_selection(channels: list[int]) -> str:
    """`[1,2,3,5]` -> `"Chan 1 Thru 3 + 5"`."""
    if not channels:
        raise ValueError("no channels to select")
    return "Chan " + format_selection_runs(channels)


def format_cell_selection(cells: list[int]) -> str:
    """`[1,2,3]` -> `"Cell 1 Thru 3"` — a multicell fixture's cell
    selection, appended after the channel selection. Verified live
    (2026-08-02): the Cell clause applies across a multi-channel
    selection (`Chan 96 + 97 Cell 1 Thru 3 At 50 #` lands on both bars).
    Cell 1 is the first cell; Cell 0 selects the MASTER (never emitted
    here — set the master by omitting cells)."""
    if not cells:
        raise ValueError("no cells to select")
    if any(c < 1 for c in cells):
        raise ValueError("cell numbers start at 1 (0 addresses the master)")
    return "Cell " + format_selection_runs(cells)


@dataclass
class ChannelSet:
    """A requested set of parameter changes for a channel selection."""

    channels: list[int]
    # Cell selection for multicell fixtures (LED bars/strips): every command
    # targets `Chan <sel> Cell <cells>` instead of the master. Cell params
    # LATCH across cue playback (verified live 2026-08-01) — a cue sequence
    # must explicitly zero the cells the next cue should release.
    cells: list[int] | None = None
    intensity: float | None = None
    color: HueSat | None = None
    # When set, color is emitted as direct Red/Green/Blue (0-100) instead of
    # Hue/Saturation. Used for RGB-parameter fixtures that don't expose Eos's
    # hue/sat color engine.
    color_rgb: tuple[int, int, int] | None = None
    pan: float | None = None
    tilt: float | None = None
    zoom: float | None = None
    iris: float | None = None
    extra: dict[str, float] = field(default_factory=dict)
    time: float | None = None

    def is_empty(self) -> bool:
        return (
            self.intensity is None
            and self.color is None
            and self.color_rgb is None
            and self.pan is None
            and self.tilt is None
            and self.zoom is None
            and self.iris is None
            and not self.extra
        )


def build_set_commands(cs: ChannelSet) -> list[str]:
    """Build the `/eos/newcmd` command line(s) for a ChannelSet.

    Returns a LIST of command strings (each ending in ` #`). Color is
    emitted as its OWN command, separate from intensity/focus/beam —
    verified on a real MAC Aura that combining color with `At` in a single
    command-line silently drops the color, while a separate `Chan X Hue h
    Saturation s` command applies it correctly. Eos maps Hue/Saturation to
    each fixture's native color engine (RGB/CMY/HSI), so it's cross-fixture.

    Raises ValueError if no channels or nothing to set.
    """
    if cs.is_empty():
        raise ValueError("nothing to set (all parameters are None)")
    sel = format_channel_selection(cs.channels)
    if cs.cells:
        # Cell clause rides every command for this set (intensity AND the
        # separate color command) — `Chan .. Cell .. Hue h Saturation s #`
        # verified live 2026-08-02.
        sel = f"{sel} {format_cell_selection(cs.cells)}"
    time_tok = f"Time {_num(cs.time)}" if cs.time is not None else None
    cmds: list[str] = []

    # Command 1: intensity + focus + beam + extras (color excluded).
    main = [sel]
    if cs.intensity is not None:
        main.append(f"At {_num(cs.intensity)}")
    if cs.pan is not None:
        main.append(f"Pan {_num(cs.pan)}")
    if cs.tilt is not None:
        main.append(f"Tilt {_num(cs.tilt)}")
    if cs.zoom is not None:
        main.append(f"Zoom {_num(cs.zoom)}")
    if cs.iris is not None:
        main.append(f"Iris {_num(cs.iris)}")
    for name, value in cs.extra.items():
        # Multi-word parameter names need underscores on the command line
        # (e.g. "Shutter Strobe" -> "Shutter_Strobe", "Gobo Select").
        main.append(f"{'_'.join(name.split())} {_num(value)}")
    if len(main) > 1:
        if time_tok:
            main.append(time_tok)
        cmds.append(" ".join(main) + " #")

    # Command 2: color, on its own.
    color_tokens: list[str] | None = None
    if cs.color_rgb is not None:
        r, g, b = (round(c / 255.0 * 100.0) for c in cs.color_rgb)
        color_tokens = [f"Red {r}", f"Green {g}", f"Blue {b}"]
    elif cs.color is not None:
        h, s = cs.color.rounded()
        color_tokens = [f"Hue {_num(h)}", f"Saturation {_num(s)}"]
    if color_tokens is not None:
        parts = [sel, *color_tokens]
        if time_tok:
            parts.append(time_tok)
        cmds.append(" ".join(parts) + " #")

    return cmds


def build_set_command(cs: ChannelSet) -> str:
    """Backwards-compatible single-string form: joins multiple commands with
    a space. Prefer `build_set_commands` (the list) for actual sending."""
    return " ".join(build_set_commands(cs))


def channel_set_from_spec(
    channels: list[int],
    *,
    cells: list[int] | None = None,
    intensity: float | None = None,
    color: str | None = None,
    color_space: str = "hs",
    pan: float | None = None,
    tilt: float | None = None,
    zoom: float | None = None,
    iris: float | None = None,
    time: float | None = None,
    extra: dict[str, float] | None = None,
) -> ChannelSet:
    """Build a ChannelSet from user-facing args, parsing the color spec.

    `color_space`: "hs" (default) emits Hue/Saturation — Eos's universal
    cross-fixture color engine. "rgb" emits direct Red/Green/Blue, for
    fixtures that expose raw RGB params and not the hue/sat engine.
    """
    hs: HueSat | None = None
    rgb: tuple[int, int, int] | None = None
    if color is not None:
        if color_space == "rgb":
            rgb = parse_color_rgb(color)
        elif color_space == "hs":
            hs = parse_color(color)
        else:
            raise ValueError(f"color_space must be 'hs' or 'rgb', got {color_space!r}")
    return ChannelSet(
        channels=channels,
        cells=cells,
        intensity=intensity,
        color=hs,
        color_rgb=rgb,
        pan=pan,
        tilt=tilt,
        zoom=zoom,
        iris=iris,
        time=time,
        extra=extra or {},
    )


async def apply_channel_set(client: EosClient, cs: ChannelSet) -> list[str]:
    """Send the command(s) for a ChannelSet and return them.

    Switches to Live first (channel sets only affect the live rig from
    Live; in Blind they edit a blind target). Sends each command as a
    separate /eos/newcmd with a brief pause so Eos's parser fully
    processes one before the next (color must land as its own command —
    see build_set_commands)."""
    import asyncio

    await client.go_live()
    cmds = build_set_commands(cs)
    for cmd in cmds:
        # newcmd (not a raw send) so the command rides the dedicated OSC user
        await client.newcmd(cmd)
        await asyncio.sleep(0.05)
    return cmds


def _num(value: float) -> str:
    """Format a number for the command line: drop a trailing .0."""
    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


__all__ = [
    "ChannelSet",
    "apply_channel_set",
    "build_set_command",
    "build_set_commands",
    "channel_set_from_spec",
    "format_channel_selection",
]
