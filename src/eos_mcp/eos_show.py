"""Typed show model + live OSC loader for ETC Eos.

Phase 2 scope: patch (with Augment3D XYZ where present) and groups. Loaded
once into a `Show` snapshot the MCP tools consume via cached resources.
Later phases (ASCII import, YAML area map) merge into this same shape.

Reply field layouts come from `douglasfinlay/node-eos-console` cross-checked
with `ETCLabs/EosSyncLib`'s OSC reference PDFs. See docstring on each
parser for the per-arg layout it expects.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field
from pythonosc.osc_message import OscMessage

from .eos_osc import EosQueryTimeoutError

if TYPE_CHECKING:
    from .eos_osc import EosClient

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------- models


class Augment3DPosition(BaseModel):
    """Stage-space XYZ position from Augment3D for a patched fixture part."""

    x: float
    y: float
    z: float
    rx: float = 0.0
    ry: float = 0.0
    rz: float = 0.0
    fpe_set: int = 0


class Param(BaseModel):
    """A single controllable parameter of a fixture.

    `category` is the Eos parameter category (Intensity / Focus / Color /
    Image / Form / Shutter / Control), used to reason about capabilities.
    """

    name: str
    category: str = ""


class PatchPart(BaseModel):
    """One patch entry (a single part of a possibly multi-part channel)."""

    chan: int
    part: int = 1
    uid: str = ""
    label: str = ""
    manufacturer: str = ""
    model: str = ""
    address: int = 0
    intensity_address: int = 0
    current_level: float = 0.0
    gel: str = ""
    text: list[str] = Field(default_factory=list)
    part_count: int = 1
    notes: str = ""
    position: Augment3DPosition | None = None
    params: list[Param] = Field(default_factory=list)


class Channel(BaseModel):
    """A logical channel, aggregating one or more parts."""

    num: int
    label: str = ""
    parts: list[PatchPart] = Field(default_factory=list)

    @property
    def primary(self) -> PatchPart | None:
        return self.parts[0] if self.parts else None


class Group(BaseModel):
    """A console group. `num` may be fractional — consoles use decimal
    sub-groups (e.g. 97.31) as sub-selections of a parent group, and they
    are real command-line targets. (Same trailing-zero caveat as cues:
    the address string "97.10" parses equal to 97.1.)"""

    num: float
    uid: str = ""
    label: str = ""
    channels: list[int] = Field(default_factory=list)


class Palette(BaseModel):
    """A palette (intensity/focus/color/beam) and the channels it stores.

    `kind` is one of "ip", "fp", "cp", "bp". `num` may be fractional.
    `channels` is the union of the palette's absolute and by-type channel
    lists — i.e. every channel the palette touches, which is what spatial
    inference cares about.
    """

    kind: str
    num: float
    uid: str = ""
    label: str = ""
    absolute: bool = False
    locked: bool = False
    channels: list[int] = Field(default_factory=list)


class Preset(BaseModel):
    """A preset — a recorded look across ALL parameter categories (unlike a
    palette, which is one category). The reusable building block real cue
    lists are built from; editing the preset ripples into every referencing
    cue. `num` may be fractional. `channels` is the union of the preset's
    absolute and by-type channel lists (every channel it touches)."""

    num: float
    uid: str = ""
    label: str = ""
    absolute: bool = False
    locked: bool = False
    channels: list[int] = Field(default_factory=list)


class Effect(BaseModel):
    """An Eos effect (chase/rainbow/circle/ramp/…) from the effects list.

    Eos ships a built-in library (numbers 901–918: Rainbow RGB/CMY, Color
    Smooth/Fade/Step, Circle/Ballyhoo focus effects, Ramps, …) plus any the
    user has created. `fx_type` is the effect's shape category as Eos reports
    it (Focus / Linear / Color / Step / Absolute / Relative); it does NOT by
    itself say which parameter the effect drives (e.g. "Rainbow RGB" is type
    Linear but is a color effect), so the eos-effects skill carries that
    knowledge. `scale` is the effect's size/rate.
    """

    num: float
    uid: str = ""
    label: str = ""
    fx_type: str = ""
    scale: int = 100


class CueLevel(BaseModel):
    """A single channel's intensity level in a cue (0–100).

    `move` is True when the level came from a `$$ChanMove` record (the channel's
    intensity actually changes in this cue) and False for a tracked `Chan`
    level. `blocked` is True for a blocked / auto-blocked level (`b` / `c`
    prefix in the export). Asserted / nulled / released entries are not moves and
    are dropped during parsing, so they never appear here.
    """

    chan: int
    level: float
    move: bool = False
    blocked: bool = False


class Cue(BaseModel):
    """A cue parsed from an ASCII export.

    Numbers can be fractional (e.g. 1.5). Times/delays are in seconds; None
    means the cue uses the console's default (or a manual `M` fade) rather than
    a stored literal. `follow` counts an auto-follow from the previous cue's
    START; `hang` counts it from the previous cue's COMPLETION — they are
    distinct in Eos and must not be conflated.
    """

    list_num: int = 1
    num: float
    label: str = ""
    up_time: float | None = None
    down_time: float | None = None
    up_delay: float | None = None
    down_delay: float | None = None
    follow: float | None = None
    hang: float | None = None
    # Per-category timing + cue attributes (Phase 18; cue GET arg map verified
    # live on Eos 3.3.8 — scripts/probe_phase18{,b,c}): focus 7/8, color 9/10,
    # beam 11/12, link 19, allfade 22, loop 23, notes 27, scene 28.
    # Mark flag (Phase 19, probe_phase19): arg 16, '' <-> 'm' (a toggle on the
    # console). `mark_flag` keeps the raw string — other letters may exist
    # (e.g. broken/reference variants we haven't captured); `mark` is derived.
    focus_time: float | None = None
    focus_delay: float | None = None
    color_time: float | None = None
    color_delay: float | None = None
    beam_time: float | None = None
    beam_delay: float | None = None
    link: float | None = None
    loop: int | None = None
    allfade: bool = False
    mark: bool = False
    mark_flag: str = ""
    scene: str = ""
    notes: str = ""
    levels: list[CueLevel] = Field(default_factory=list)


class Show(BaseModel):
    """A snapshot of console state — from live OSC or an ASCII import."""

    channels: list[Channel] = Field(default_factory=list)
    groups: list[Group] = Field(default_factory=list)
    cues: list[Cue] = Field(default_factory=list)
    palettes: list[Palette] = Field(default_factory=list)
    presets: list[Preset] = Field(default_factory=list)
    effects: list[Effect] = Field(default_factory=list)
    source: str = "live"  # "live" | "ascii"
    loaded_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))

    def channel(self, num: int) -> Channel | None:
        return next((c for c in self.channels if c.num == num), None)

    def group(self, num: float) -> Group | None:
        return next((g for g in self.groups if g.num == num), None)

    def palettes_of(self, kind: str) -> list[Palette]:
        return [p for p in self.palettes if p.kind == kind]

    def preset(self, num: float) -> Preset | None:
        return next((p for p in self.presets if p.num == num), None)

    def effect(self, num: float) -> Effect | None:
        return next((e for e in self.effects if e.num == num), None)


# --------------------------------------------------------------------- parsers


# Patch replies come in TWO address shapes (both seen live on 3.3.8):
#   index get  -> /eos/out/get/patch/<chan>/<part>[/<kind>]/list/<idx>/<total>
#   direct get -> /eos/out/get/patch/<chan>/<part>[/<kind>]      (NO suffix)
# The direct form (used by get_patch/query_patch) previously never matched
# the /list-only regex, silently dropping notes + Augment3D position from
# direct reads. Split the parse: prefix first, then strip an optional /list
# suffix to recover the kind.
_PATCH_PREFIX = re.compile(r"^/eos/out/get/patch/(\d+)/(\d+)(?:/(.+))?$")
_LIST_SUFFIX = re.compile(r"^(?:(.+)/)?list/\d+/\d+$")


def _patch_chunk_kind(rest: str | None) -> str | None:
    """The sub-chunk kind ('notes', 'augment3d/position', ...) for the part
    of a patch reply address after `<chan>/<part>`, tolerating both the
    /list-suffixed and bare live formats. None = the bare empty-slot reply
    (no kind, no args)."""
    if not rest:
        return None
    m = _LIST_SUFFIX.match(rest)
    if m:
        return m.group(1)  # None when rest is a pure "list/i/n" (base chunk)
    return rest

# /eos/out/get/group/<num>[/<kind>]/list/<idx>/<total>
# num may be fractional (decimal sub-groups, e.g. 97.31 — verified live:
# the index enumeration serves them with the decimal in the address).
_GROUP_ADDR = re.compile(
    r"^/eos/out/get/group/([\d.]+)(?:/(.+))?/list/(\d+)/(\d+)$"
)

# /eos/out/get/<ptype>/<num>[/<sub>]/list/<idx>/<total>
# ptype in {ip,fp,cp,bp}; num may be fractional (e.g. 1.5).
_PALETTE_ADDR = re.compile(
    r"^/eos/out/get/(ip|fp|cp|bp)/([\d.]+)(?:/(channels|byType))?/list/(\d+)/(\d+)$"
)

# /eos/out/get/cue/<list>/<num>/<part>[/<sub>]/list/<idx>/<total>
_CUE_ADDR = re.compile(
    r"^/eos/out/get/cue/(\d+)/([\d.]+)/(\d+)(?:/(\w+))?/list/(\d+)/(\d+)$"
)

# /eos/out/get/preset/<num>[/<sub>]/list/<idx>/<total>
# sub in {channels, byType, fx} (verified live, Eos 3.3.8). num may be
# fractional. Base chunk: [idx, uid, label, absolute(bool), locked(bool), ...].
_PRESET_ADDR = re.compile(
    r"^/eos/out/get/preset/([\d.]+)(?:/(channels|byType|fx))?/list/(\d+)/(\d+)$"
)

# /eos/out/get/fx/<num>/list/<idx>/<total>
_FX_ADDR = re.compile(r"^/eos/out/get/fx/([\d.]+)/list/(\d+)/(\d+)$")


def parse_fx_messages(messages: Iterable[OscMessage]) -> list[Effect]:
    """Parse `/eos/out/get/fx/<num>/list/...` base chunks into `Effect`s.

    Base chunk (verified live, Eos 3.3.8): args
    [idx, uid, label, type, entry_mode, exit_mode, duration, scale].
    """
    out: list[Effect] = []
    seen: set[float] = set()
    for msg in messages:
        m = _FX_ADDR.match(msg.address)
        if m is None:
            continue
        try:
            num = float(m.group(1))
        except ValueError:
            continue
        if num in seen:
            continue
        args = list(msg.params)
        uid = _get_str(args, 1, "")
        if not uid:
            continue
        seen.add(num)
        out.append(
            Effect(
                num=num,
                uid=uid,
                label=_get_str(args, 2, ""),
                fx_type=_get_str(args, 3, ""),
                scale=_get_int(args, 7, 100),
            )
        )
    out.sort(key=lambda e: e.num)
    return out


def parse_patch_messages(messages: Iterable[OscMessage]) -> list[Channel]:
    """Group raw `/eos/out/get/patch/...` chunks by (chan, part), parse each
    sub-chunk into the matching field of a `PatchPart`, and roll multi-part
    fixtures up into `Channel` records.

    Chunk taxonomy (per Eos 3.2, expected count = 4):
      list/0           -> base info (uid, label, manuf, model, address,
                          intensity_address, current_level, gel,
                          text1..text10, part_count)
      .../notes/list/1 -> notes (arg 2 = string)
      .../augment3d/position/list/2 -> XYZ + rotation
      .../augment3d/beam/list/3     -> beam params (not parsed in v1)

    Missing chunks are tolerated: a part with only the base chunk is still
    returned, just without notes/position.
    """
    by_key: dict[tuple[int, int], dict[str, OscMessage]] = {}
    for msg in messages:
        m = _PATCH_PREFIX.match(msg.address)
        if m is None:
            continue
        chan = int(m.group(1))
        part = int(m.group(2))
        kind = _patch_chunk_kind(m.group(3)) or "base"
        by_key.setdefault((chan, part), {})[kind] = msg

    parts: list[PatchPart] = []
    for (chan, part), bucket in by_key.items():
        base = bucket.get("base")
        if base is None:
            continue  # no identity, skip
        patch_part = _parse_base_chunk(chan, part, base)
        if patch_part is None:
            continue
        if (notes := bucket.get("notes")) is not None:
            patch_part.notes = _parse_notes_chunk(notes)
        if (pos := bucket.get("augment3d/position")) is not None:
            patch_part.position = _parse_position_chunk(pos)
        parts.append(patch_part)

    return _group_parts_into_channels(parts)


def parse_group_messages(messages: Iterable[OscMessage]) -> list[Group]:
    """Group raw `/eos/out/get/group/...` chunks by num and parse.

    Chunk taxonomy (expected count = 2):
      list/0            -> base (uid, label)
      .../channels/list/1 -> channel list (mixed int32 and string range args)

    Group numbers may be fractional (decimal sub-groups) — parsed from the
    ADDRESS as float, per the same rule as cues (args are typed
    int-or-float; the address is authoritative).
    """
    by_num: dict[float, dict[str, OscMessage]] = {}
    for msg in messages:
        m = _GROUP_ADDR.match(msg.address)
        if m is None:
            continue
        try:
            num = float(m.group(1))
        except ValueError:
            continue
        kind = m.group(2) or "base"
        by_num.setdefault(num, {})[kind] = msg

    groups: list[Group] = []
    for num, bucket in by_num.items():
        base = bucket.get("base")
        if base is None:
            continue
        group = _parse_group_base_chunk(num, base)
        if group is None:
            continue
        if (chunk := bucket.get("channels")) is not None:
            group.channels = _parse_group_channels_chunk(chunk)
        groups.append(group)
    return groups


def parse_cue_messages(messages: Iterable[OscMessage]) -> list[Cue]:
    """Parse `/eos/out/get/cue/...` base chunks into `Cue` records.

    Base chunk (verified live, Eos 3.3.8): `.../cue/<list>/<num>/<part>/list/0/<n>`
    with args [idx, uid, label, upMs, upDelayMs, downMs, downDelayMs, ...].
    Times are milliseconds; -1 means "use default" (reported as None).
    Only the base chunk is parsed; fx/links/actions sub-chunks are ignored.
    Level data is not included here (a live cue level read is a separate
    query); ASCII import is the source for cue levels.
    """
    by_key: dict[tuple[int, float, int], OscMessage] = {}
    for msg in messages:
        m = _CUE_ADDR.match(msg.address)
        if m is None:
            continue
        sub = m.group(4)
        if sub is not None:
            continue  # only the base chunk
        list_num = int(m.group(1))
        num = float(m.group(2))
        part = int(m.group(3))
        # keep part 0 (the cue itself); skip extra parts for the summary
        if part != 0:
            continue
        by_key[(list_num, num, part)] = msg

    cues: list[Cue] = []
    for (list_num, num, _part), msg in by_key.items():
        args = list(msg.params)
        uid = _get_str(args, 1, "")
        if not uid:
            continue
        # Arg map verified live by single-attribute mutation + chunk diff
        # (scripts/probe_phase18{,b,c}, Eos 3.3.8). Times are ms; -1 (or a
        # 0/absent link / -1 loop) means default/none.
        link_raw = _get_float(args, 19, 0.0)
        loop_raw = _get_int(args, 23, -1)
        # Mark flag (Phase 19, probe_phase19): arg 16 flips '' <-> 'm' on the
        # console's Mark toggle. Raw string kept — uncaptured variants stay
        # visible instead of being coerced away.
        mark_flag = _get_str(args, 16, "")
        cues.append(
            Cue(
                list_num=list_num,
                num=num,
                label=_get_str(args, 2, ""),
                up_time=_ms_to_s(_get_int(args, 3, -1)),
                up_delay=_ms_to_s(_get_int(args, 4, -1)),
                down_time=_ms_to_s(_get_int(args, 5, -1)),
                down_delay=_ms_to_s(_get_int(args, 6, -1)),
                focus_time=_ms_to_s(_get_int(args, 7, -1)),
                focus_delay=_ms_to_s(_get_int(args, 8, -1)),
                color_time=_ms_to_s(_get_int(args, 9, -1)),
                color_delay=_ms_to_s(_get_int(args, 10, -1)),
                beam_time=_ms_to_s(_get_int(args, 11, -1)),
                beam_delay=_ms_to_s(_get_int(args, 12, -1)),
                link=link_raw if link_raw else None,
                # arg 20 is the follow time (verified live, Eos 3.3.8) — the
                # auto-advance that makes a chase sequence. Surfacing it lets
                # the system confirm a chase was built correctly.
                follow=_ms_to_s(_get_int(args, 20, -1)),
                hang=_ms_to_s(_get_int(args, 21, -1)),
                allfade=_get_bool(args, 22, False),
                mark=bool(mark_flag),
                mark_flag=mark_flag,
                loop=loop_raw if loop_raw >= 0 else None,
                notes=_get_str(args, 27, ""),
                scene=_get_str(args, 28, ""),
            )
        )
    cues.sort(key=lambda c: (c.list_num, c.num))
    return cues


def _ms_to_s(ms: int) -> float | None:
    return None if ms < 0 else round(ms / 1000.0, 3)


def parse_palette_messages(messages: Iterable[OscMessage]) -> list[Palette]:
    """Group raw `/eos/out/get/<ptype>/...` chunks by (kind, num) and parse.

    Chunk taxonomy (per Eos 3.x, expected count = 3):
      list/0              -> [idx, uid, label, absolute(bool), locked(bool)]
      .../channels/list/1 -> absolute channel list (idx, uid, channels...)
      .../byType/list/2   -> by-type channel list (idx, uid, channels...)

    The palette's `channels` is the union of the two channel lists — every
    channel the palette touches, which is what spatial inference needs.
    """
    by_key: dict[tuple[str, str], dict[str, OscMessage]] = {}
    for msg in messages:
        m = _PALETTE_ADDR.match(msg.address)
        if m is None:
            continue
        kind = m.group(1)
        num_s = m.group(2)
        sub = m.group(3) or "base"
        by_key.setdefault((kind, num_s), {})[sub] = msg

    palettes: list[Palette] = []
    for (kind, num_s), bucket in by_key.items():
        base = bucket.get("base")
        if base is None:
            continue
        pal = _parse_palette_base(kind, num_s, base)
        if pal is None:
            continue
        chans: set[int] = set()
        if (ch := bucket.get("channels")) is not None:
            chans.update(_parse_group_channels_chunk(ch))
        if (bt := bucket.get("byType")) is not None:
            chans.update(_parse_group_channels_chunk(bt))
        pal.channels = sorted(chans)
        palettes.append(pal)
    palettes.sort(key=lambda p: (p.kind, p.num))
    return palettes


def parse_preset_messages(messages: Iterable[OscMessage]) -> list[Preset]:
    """Group raw `/eos/out/get/preset/...` chunks by num and parse.

    Chunk taxonomy (verified live, Eos 3.3.8; expected count = 4):
      list/0              -> [idx, uid, label, absolute(bool), locked(bool), ...]
      .../channels/list   -> absolute channel list (idx, uid, channels...)
      .../byType/list      -> by-type channel list
      .../fx/list          -> effects (ignored for channel membership)

    `channels` is the union of the absolute + by-type lists (every channel
    the preset touches)."""
    by_num: dict[str, dict[str, OscMessage]] = {}
    for msg in messages:
        m = _PRESET_ADDR.match(msg.address)
        if m is None:
            continue
        num_s = m.group(1)
        sub = m.group(2) or "base"
        by_num.setdefault(num_s, {})[sub] = msg

    presets: list[Preset] = []
    for num_s, bucket in by_num.items():
        base = bucket.get("base")
        if base is None:
            continue
        args = list(base.params)
        uid = _get_str(args, 1, "")
        if not uid:
            continue
        try:
            num = float(num_s)
        except ValueError:
            continue
        chans: set[int] = set()
        if (ch := bucket.get("channels")) is not None:
            chans.update(_parse_group_channels_chunk(ch))
        if (bt := bucket.get("byType")) is not None:
            chans.update(_parse_group_channels_chunk(bt))
        presets.append(
            Preset(
                num=num,
                uid=uid,
                label=_get_str(args, 2, ""),
                absolute=_get_bool(args, 3, False),
                locked=_get_bool(args, 4, False),
                channels=sorted(chans),
            )
        )
    presets.sort(key=lambda p: p.num)
    return presets


# --------------------------------------------------------------------- chunk parsers


def _parse_base_chunk(chan: int, part: int, msg: OscMessage) -> PatchPart | None:
    """Args (per node-eos-console patch-request.ts):
      0  int32   list index echo
      1  string  uid
      2  string  label
      3  string  manufacturer
      4  string  model
      5  int32   address
      6  int32   intensity address
      7  int32   current level
      8  string  gel
      9..18 string text1..text10
      19 int32   part count
    A missing uid (empty string) means the entry doesn't exist; skip.
    """
    args = list(msg.params)
    uid = _get_str(args, 1, "")
    if not uid:
        return None
    return PatchPart(
        chan=chan,
        part=part,
        uid=uid,
        label=_get_str(args, 2, ""),
        manufacturer=_get_str(args, 3, ""),
        model=_get_str(args, 4, ""),
        address=_get_int(args, 5, 0),
        intensity_address=_get_int(args, 6, 0),
        current_level=_get_float(args, 7, 0.0),
        gel=_get_str(args, 8, ""),
        text=[_get_str(args, 9 + i, "") for i in range(10)],
        part_count=_get_int(args, 19, 1),
    )


def _parse_notes_chunk(msg: OscMessage) -> str:
    args = list(msg.params)
    return _get_str(args, 2, "")


def _parse_position_chunk(msg: OscMessage) -> Augment3DPosition | None:
    """Args 2..4 = X,Y,Z; 5..7 = RX,RY,RZ; 8 = FPE set.

    Eos has historically used float32 (`f`) not float64 (`d`) for OSC args;
    we accept whatever python-osc decodes the OSC tag into.
    """
    args = list(msg.params)
    if len(args) < 5:
        return None
    try:
        return Augment3DPosition(
            x=float(args[2]),
            y=float(args[3]),
            z=float(args[4]),
            rx=float(args[5]) if len(args) > 5 else 0.0,
            ry=float(args[6]) if len(args) > 6 else 0.0,
            rz=float(args[7]) if len(args) > 7 else 0.0,
            fpe_set=int(args[8]) if len(args) > 8 else 0,
        )
    except (TypeError, ValueError):
        return None


def _parse_group_base_chunk(num: float, msg: OscMessage) -> Group | None:
    args = list(msg.params)
    uid = _get_str(args, 1, "")
    if not uid:
        return None
    return Group(num=num, uid=uid, label=_get_str(args, 2, ""))


def _parse_palette_base(kind: str, num_s: str, msg: OscMessage) -> Palette | None:
    """Args: 0 idx echo, 1 uid, 2 label, 3 absolute(bool), 4 locked(bool)."""
    args = list(msg.params)
    uid = _get_str(args, 1, "")
    if not uid:
        return None
    try:
        num = float(num_s)
    except ValueError:
        return None
    return Palette(
        kind=kind,
        num=num,
        uid=uid,
        label=_get_str(args, 2, ""),
        absolute=_get_bool(args, 3, False),
        locked=_get_bool(args, 4, False),
    )


# Eos emits contiguous channel runs as a range string; the delimiter is
# "-" on most firmware but ">" on some, so accept both.
_RANGE_RE = re.compile(r"^\s*(\d+)\s*[->]\s*(\d+)\s*$")


def _parse_group_channels_chunk(msg: OscMessage) -> list[int]:
    """Args 2..N: each arg is either an int (single channel) or a string
    range `"low-high"` / `"low>high"` (inclusive).
    """
    out: list[int] = []
    args = list(msg.params)
    for arg in args[2:]:
        if isinstance(arg, int):
            out.append(arg)
        elif isinstance(arg, str):
            m = _RANGE_RE.match(arg)
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                out.extend(range(lo, hi + 1))
            elif arg.strip().isdigit():
                out.append(int(arg.strip()))
    return out


# --------------------------------------------------------------------- helpers


def _get_str(args: list, idx: int, default: str) -> str:
    if idx >= len(args):
        return default
    val = args[idx]
    return val if isinstance(val, str) else (str(val) if val is not None else default)


def _get_int(args: list, idx: int, default: int) -> int:
    if idx >= len(args):
        return default
    try:
        return int(args[idx])
    except (TypeError, ValueError):
        return default


def _get_float(args: list, idx: int, default: float) -> float:
    if idx >= len(args):
        return default
    try:
        return float(args[idx])
    except (TypeError, ValueError):
        return default


def _get_bool(args: list, idx: int, default: bool) -> bool:
    """Eos sends OSC booleans as the type-tagged T/F atoms, which python-osc
    decodes to Python True/False. Some firmware uses int 0/1. Handle both.
    """
    if idx >= len(args):
        return default
    val = args[idx]
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        return val.strip().lower() in ("t", "true", "1")
    return default


def _group_parts_into_channels(parts: list[PatchPart]) -> list[Channel]:
    by_chan: dict[int, list[PatchPart]] = {}
    for p in parts:
        by_chan.setdefault(p.chan, []).append(p)
    channels: list[Channel] = []
    for chan_num, chan_parts in sorted(by_chan.items()):
        chan_parts.sort(key=lambda p: p.part)
        primary = chan_parts[0]
        channels.append(
            Channel(num=chan_num, label=primary.label, parts=chan_parts)
        )
    return channels


# --------------------------------------------------------------------- loader


# Expected chunks per record type from Eos 3.2 (used to know when each
# index's reply set is complete, instead of relying solely on a timer).
PATCH_CHUNKS_PER_INDEX = 4
GROUP_CHUNKS_PER_INDEX = 2
PALETTE_CHUNKS_PER_INDEX = 3
PRESET_CHUNKS_PER_INDEX = 4  # base, channels, byType, fx (verified live)
CUE_CHUNKS_PER_INDEX = 4  # list, fx, links, actions
FX_CHUNKS_PER_INDEX = 1  # effects have a single base chunk

PALETTE_KINDS = ("ip", "fp", "cp", "bp")


class ShowLoader:
    """Pulls a full `Show` snapshot from a live `EosClient`.

    The current implementation issues each `/eos/get/.../index/<i>` query
    sequentially. Eos answers with multiple `/eos/out/get/...` chunks per
    index; a temporary subscriber accumulates everything matching the
    record prefix until either the expected total chunk count is reached
    or `per_query_timeout` elapses. Sequential rather than burst is fine
    for Phase 2 (a few hundred channels) and avoids reply-interleaving
    headaches; we can optimize with pipelining later if needed.
    """

    def __init__(self, client: EosClient, *, per_index_timeout: float = 2.0) -> None:
        self.client = client
        self.per_index_timeout = per_index_timeout
        # Populated during a load: families that were skipped (best-effort
        # reads on older firmware) so the caller can surface them instead of
        # the skip being silent. Reset at the start of each load_live.
        self.warnings: list[str] = []

    async def load_live(
        self, *, palettes: bool = True, presets: bool = True, effects: bool = True
    ) -> Show:
        self.warnings = []
        channels = await self.load_patch()
        groups = await self.load_groups()
        pals: list[Palette] = []
        if palettes:
            pals = await self.load_palettes()
        pre: list[Preset] = []
        if presets:
            pre = await self.load_presets()
        fx: list[Effect] = []
        if effects:
            fx = await self.load_effects()
        return Show(
            channels=channels, groups=groups, palettes=pals, presets=pre, effects=fx
        )

    # ------------------------------------------------------------------ patch

    async def load_patch(self) -> list[Channel]:
        count = await self._get_count(
            "/eos/get/patch/count", "/eos/out/get/patch/count"
        )
        if count == 0:
            return []
        messages: list[OscMessage] = []
        for i in range(count):
            chunks = await self._collect_chunks(
                "/eos/get/patch/index",
                i,
                prefix="/eos/out/get/patch/",
                expected=PATCH_CHUNKS_PER_INDEX,
                exclude_address="/eos/out/get/patch/count",
            )
            messages.extend(chunks)
        return parse_patch_messages(messages)

    async def get_patch(
        self, chan: int, part: int = 1, *, attempts: int = 3
    ) -> PatchPart | None:
        """Query a single channel/part directly.

        Returns None ONLY when Eos replied and reported the slot empty —
        verified live: an unpatched slot replies with a bare
        `/eos/out/get/patch/<chan>/<part>` carrying no args. A read that
        gets NO reply at all raises EosQueryTimeoutError — a timeout must
        never be reported as "slot empty" (same false-data class as the
        cue-count overwrite bug). The prefix must NOT carry a trailing
        slash, or the bare empty-slot reply wouldn't be collected.

        An EMPTY slot returns just ONE bare chunk, so `_collect_chunks`
        waits its full timeout before returning (it never reaches the
        expected 4) — and that single bare reply is occasionally dropped on
        a busy console, which the silence-guard would surface as a raise.
        Retry the zero-reply case a few times so a flaky empty-slot read
        doesn't crash callers (e.g. the unpatch readback). A reply with
        real chunks short-circuits immediately.
        """
        last_exc: Exception | None = None
        for _ in range(max(1, attempts)):
            try:
                chunks = await self._collect_chunks(
                    f"/eos/get/patch/{chan}/{part}",
                    None,
                    prefix=f"/eos/out/get/patch/{chan}/{part}",
                    expected=PATCH_CHUNKS_PER_INDEX,
                )
            except EosQueryTimeoutError as exc:  # zero chunks — retry
                last_exc = exc
                continue
            channels = parse_patch_messages(chunks)
            for c in channels:
                for p in c.parts:
                    if p.chan == chan and p.part == part:
                        return p
            return None
        raise last_exc  # type: ignore[misc]

    # ------------------------------------------------------------------ groups

    async def load_groups(self) -> list[Group]:
        count = await self._get_count(
            "/eos/get/group/count", "/eos/out/get/group/count"
        )
        if count == 0:
            return []
        messages: list[OscMessage] = []
        for i in range(count):
            chunks = await self._collect_chunks(
                "/eos/get/group/index",
                i,
                prefix="/eos/out/get/group/",
                expected=GROUP_CHUNKS_PER_INDEX,
                exclude_address="/eos/out/get/group/count",
            )
            messages.extend(chunks)
        return parse_group_messages(messages)

    # ------------------------------------------------------------------ palettes

    async def load_palettes(self, kinds: tuple[str, ...] = PALETTE_KINDS) -> list[Palette]:
        """Load palettes for each requested kind. Best-effort: a kind whose
        count query times out after retries (older firmware) is skipped, but
        the skip is recorded in `self.warnings` — never silent, since missing
        palettes degrade area inference without explanation otherwise.
        """
        out: list[Palette] = []
        for kind in kinds:
            try:
                # Single attempt: this is a best-effort family (skipped with a
                # warning on timeout), so retrying would only slow the load.
                count = await self._get_count(
                    f"/eos/get/{kind}/count", f"/eos/out/get/{kind}/count",
                    attempts=1,
                )
            except TimeoutError:
                self.warnings.append(
                    f"palette family {kind!r}: count query timed out; "
                    f"palettes of this kind were NOT loaded"
                )
                continue
            if count == 0:
                continue
            messages: list[OscMessage] = []
            for i in range(count):
                chunks = await self._collect_chunks(
                    f"/eos/get/{kind}/index",
                    i,
                    prefix=f"/eos/out/get/{kind}/",
                    expected=PALETTE_CHUNKS_PER_INDEX,
                    exclude_address=f"/eos/out/get/{kind}/count",
                )
                messages.extend(chunks)
            out.extend(parse_palette_messages(messages))
        return out

    # ------------------------------------------------------------------ presets

    async def load_presets(self) -> list[Preset]:
        """Load presets (all-parameter recorded looks). Best-effort: a count
        timeout yields an empty list, recorded in `self.warnings`."""
        try:
            count = await self._get_count(
                "/eos/get/preset/count", "/eos/out/get/preset/count", attempts=1
            )
        except TimeoutError:
            self.warnings.append(
                "presets: count query timed out; presets were NOT loaded"
            )
            return []
        if count == 0:
            return []
        messages: list[OscMessage] = []
        for i in range(count):
            chunks = await self._collect_chunks(
                "/eos/get/preset/index",
                i,
                prefix="/eos/out/get/preset/",
                expected=PRESET_CHUNKS_PER_INDEX,
                exclude_address="/eos/out/get/preset/count",
            )
            messages.extend(chunks)
        return parse_preset_messages(messages)

    # ------------------------------------------------------------------ effects

    async def load_effects(self) -> list[Effect]:
        """Load the effects list (built-in library + user effects). Best-effort:
        a count timeout after retries (older firmware) yields an empty list,
        recorded in `self.warnings` — never silent."""
        try:
            count = await self._get_count(
                "/eos/get/fx/count", "/eos/out/get/fx/count", attempts=1
            )
        except TimeoutError:
            self.warnings.append(
                "effects: count query timed out; effects were NOT loaded"
            )
            return []
        if count == 0:
            return []
        messages: list[OscMessage] = []
        for i in range(count):
            chunks = await self._collect_chunks(
                "/eos/get/fx/index",
                i,
                prefix="/eos/out/get/fx/",
                expected=FX_CHUNKS_PER_INDEX,
                exclude_address="/eos/out/get/fx/count",
            )
            messages.extend(chunks)
        return parse_fx_messages(messages)

    # ------------------------------------------------------------------ internals

    async def _get_count(
        self, send_addr: str, expect_addr: str, *, attempts: int = 3
    ) -> int:
        """Read a family count. Retries, and RAISES on persistent timeout —
        a genuinely empty family replies 0, so a timeout means the read
        failed, not that there are 0 items (returning a false 0 silently
        drops the whole family from the show snapshot)."""
        last_exc: Exception | None = None
        for _ in range(max(1, attempts)):
            try:
                msg = await self.client.query(
                    send_addr, expect=expect_addr, timeout=self.per_index_timeout
                )
            except TimeoutError as exc:
                last_exc = exc
                continue
            params = list(msg.params)
            return int(params[0]) if params else 0
        raise EosQueryTimeoutError(
            f"no reply to {send_addr} after {attempts} attempts"
        ) from last_exc

    async def _collect_chunks(
        self,
        send_addr: str,
        index: int | None,
        *,
        prefix: str,
        expected: int,
        exclude_address: str | None = None,
    ) -> list[OscMessage]:
        """Send `send_addr [index]` and collect all inbound messages whose
        address starts with `prefix` until `expected` chunks accumulate or
        `per_index_timeout` elapses. Messages whose address equals
        `exclude_address` (e.g. the count reply for a sibling query) are
        ignored.

        A PARTIAL set (base chunk seen, optional sub-chunks missing) is
        tolerated and returned. But TOTAL silence raises
        EosQueryTimeoutError: the console answers every get (an empty slot
        replies with an empty-uid/bare-address message — verified live), so
        zero chunks means the reply was lost and the record would silently
        vanish from the snapshot.
        """
        loop = asyncio.get_running_loop()
        done = loop.create_future()
        collected: list[OscMessage] = []

        def handler(msg: OscMessage) -> None:
            if exclude_address is not None and msg.address == exclude_address:
                return
            collected.append(msg)
            if len(collected) >= expected and not done.done():
                done.set_result(None)

        self.client.on(prefix, handler)
        try:
            if index is None:
                await self.client.send(send_addr)
            else:
                await self.client.send(send_addr, index)
            try:
                await asyncio.wait_for(done, timeout=self.per_index_timeout)
            except TimeoutError:
                logger.debug(
                    "collect_chunks %s[%s]: got %d/%d, returning partial",
                    send_addr,
                    index,
                    len(collected),
                    expected,
                )
        finally:
            self.client.off(prefix, handler)
        if not collected:
            raise EosQueryTimeoutError(
                f"no reply to {send_addr}"
                + (f" index {index}" if index is not None else "")
                + f" within {self.per_index_timeout:.1f}s (refusing to treat "
                f"silence as an empty record)"
            )
        return collected


__all__ = [
    "Augment3DPosition",
    "Channel",
    "Cue",
    "CueLevel",
    "Effect",
    "Group",
    "PALETTE_KINDS",
    "PATCH_CHUNKS_PER_INDEX",
    "GROUP_CHUNKS_PER_INDEX",
    "PALETTE_CHUNKS_PER_INDEX",
    "PRESET_CHUNKS_PER_INDEX",
    "FX_CHUNKS_PER_INDEX",
    "Palette",
    "Param",
    "PatchPart",
    "Preset",
    "Show",
    "ShowLoader",
    "parse_cue_messages",
    "parse_fx_messages",
    "parse_group_messages",
    "parse_palette_messages",
    "parse_preset_messages",
    "parse_patch_messages",
]
