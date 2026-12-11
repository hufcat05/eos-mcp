"""Parser for ETC Eos USITT ASCII (.asc) show exports.

This is an independent reimplementation (NOT a port of pylux, which is
GPLv3 — this project is MIT). The format and field offsets were verified
against a real Eos 3.3.8 export; the file even documents its own record
layout in `!` comment banners. `jackdpage/pylux`'s `lib/usitt.py` was
consulted only as a behavioral reference.

Format essentials (confirmed against a real export):

- Whitespace-separated tokens; runs of spaces collapse.
- Lines starting with `!` are comments; blank lines separate records.
- Keywords are matched case-insensitively.
- `$Record` opens a multi-line block; `$$Sub` lines and bare keywords
  (`Text`, `Chan`) attach to the currently-open block until the next
  `$Record`, blank line, or section.
- Personalities are defined in `$Personality <id>` blocks with `$$Manuf`
  and `$$Model`; `$Patch` lines reference the personality by id.

Record forms we parse:

    $Personality <id>
       $$Manuf <name>
       $$Model <name>

    $Patch <chan> <persId> <address> <addrMode> <part>
       $$Pers <short name>
       Text <label>
       $$Data Augment3dFlags <n>

    $Group <num>
       Text <label>
       $$ChanList <ch> <ch> ...      (ranges as "lo > hi")

    $CueList <n>                      (sets the active list for $Cue/Cue)
    $Cue <num>   |  Cue <num> <list>
       $$Text <label> | Text <label>
       $$TimeUp <fade> <delay> <useDefaultFade> <useDefaultDelay>
       $$TimeDown <...>
       $$Follow <seconds>            (auto-follow from the PREVIOUS cue START)
       $$Hang <seconds>              (auto-follow from PREVIOUS cue COMPLETION)
       $$ChanMove <ch>@<level> ...   (intensity MOVES — channels that change)
       Chan <ch>@<level> ...         (TRACKED levels)

Levels are decimal percent (`50`) or hex (`H80` / `Hff`); `Hff` = full. A level
may carry a lowercase flag prefix: `b`/`c` = blocked/auto-blocked (the level is
kept and flagged), `a`/`n`/`r`/`k` = asserted/nulled/released/block+assert (NOT
moves — the level is ignored and the entry dropped). For `$$TimeUp`/`$$TimeDown`
a use-default flag of `1` (or `M` = manual) means the stored fade/delay literal
is ignored in favor of the console default (we record None for it).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from .eos_show import Channel, Cue, CueLevel, Group, Param, PatchPart, Show

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------- helpers


def _strip_comment(line: str) -> str:
    return line.rstrip("\n\r")


def _level_to_percent(token: str) -> float:
    """Convert an ASCII level token to a 0–100 percentage.

    Forms: `Hff` / `H80` (hex 0–255), `FF`/`FL`/`F` (full), `0`–`100`
    (decimal percent). Hex values are scaled from 0–255 to 0–100.
    """
    t = token.strip()
    if not t:
        return 0.0
    upper = t.upper()
    if upper in ("FF", "FL", "F", "FULL", "H", "HFF"):
        return 100.0
    if upper.startswith("H"):
        try:
            raw = int(upper[1:], 16)
        except ValueError:
            return 0.0
        return round(raw / 255.0 * 100.0, 2)
    try:
        return float(t)
    except ValueError:
        return 0.0


def _parse_chanlist(tokens: list[str]) -> list[int]:
    """Parse a `$$ChanList` payload. Supports single channels and `lo > hi`
    inclusive ranges (Eos writes contiguous runs with `>`).
    """
    out: list[int] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == ">" and out and i + 1 < len(tokens):
            # range: previous value is lo, next is hi
            lo = out[-1]
            try:
                hi = int(tokens[i + 1])
            except ValueError:
                i += 1
                continue
            out.extend(range(lo + 1, hi + 1))
            i += 2
            continue
        try:
            out.append(int(tok))
        except ValueError:
            pass
        i += 1
    return out


# --------------------------------------------------------------------- parser state


@dataclass
class _Personality:
    pid: int
    manuf: str = ""
    model: str = ""
    param_ids: list[int] = field(default_factory=list)  # from $$PersChan


@dataclass
class _ParserState:
    personalities: dict[int, _Personality] = field(default_factory=dict)
    # $ParamType id -> (category_name, param_name)
    param_types: dict[int, tuple[str, str]] = field(default_factory=dict)
    parts: list[PatchPart] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    cues: list[Cue] = field(default_factory=list)

    # currently-open block
    cur_pers: _Personality | None = None
    cur_part: PatchPart | None = None
    cur_group: Group | None = None
    cur_cue: Cue | None = None
    cur_list: int = 1


# --------------------------------------------------------------------- main parse


def parse_ascii(text: str) -> Show:
    """Parse the full text of an Eos USITT ASCII export into a `Show`."""
    state = _ParserState()

    for raw in text.splitlines():
        line = _strip_comment(raw)
        stripped = line.strip()
        if not stripped or stripped.startswith("!"):
            # blank or comment — blank closes the current sub-record blocks
            # but personalities/patch/group accumulate across blanks via the
            # dispatch below, so we don't reset here (Eos separates each
            # record with a blank line, and the next $Record reopens state).
            continue

        tokens = stripped.split()
        keyword = tokens[0]
        kw = keyword.lower()

        # ---- block openers -------------------------------------------------
        if kw == "$paramtype":
            # $ParamType <id> <category#> <name...>
            pid = _safe_int(tokens, 1)
            cat_num = _safe_int(tokens, 2)
            name = _rest(tokens, 3)
            state.param_types[pid] = (_category_name(cat_num), name)
            _close_open_blocks(state)
            continue

        if kw == "$personality":
            _flush_personality(state)
            pid = _safe_int(tokens, 1)
            state.cur_pers = _Personality(pid=pid)
            _clear_blocks_except_pers(state)
            continue

        if kw == "$patch":
            _close_open_blocks(state)
            part = _parse_patch_line(tokens, state)
            state.parts.append(part)
            state.cur_part = part
            continue

        if kw == "$group":
            _close_open_blocks(state)
            num = _safe_float(tokens, 1)  # decimal sub-groups are real
            grp = Group(num=num)
            state.cur_group = grp
            state.groups.append(grp)
            continue

        if kw == "$cuelist":
            _close_open_blocks(state)
            state.cur_list = _safe_int(tokens, 1, default=1)
            continue

        if kw in ("$cue", "cue"):
            _close_open_blocks(state)
            cue = _parse_cue_line(tokens, kw, state)
            state.cur_cue = cue
            state.cues.append(cue)
            continue

        # ---- sub-records attaching to the current block --------------------
        _dispatch_subrecord(kw, tokens, stripped, state)

    _flush_personality(state)
    _resolve_personalities(state)

    channels = _group_parts(state.parts)
    return Show(
        channels=channels,
        groups=state.groups,
        cues=state.cues,
        source="ascii",
    )


def parse_ascii_file(path: str | Path) -> Show:
    p = Path(path)
    # Eos exports are latin-1/utf-8 mixed; the $$UText records carry the
    # unicode, the plain Text lines are ascii-safe. Read tolerantly.
    text = p.read_text(encoding="utf-8", errors="replace")
    return parse_ascii(text)


# --------------------------------------------------------------------- dispatch


def _dispatch_subrecord(
    kw: str, tokens: list[str], stripped: str, state: _ParserState
) -> None:
    # Personality sub-records
    if state.cur_pers is not None:
        if kw == "$$manuf":
            # Eos ASCII encodes spaces in library names as underscores;
            # normalize so they match the live-OSC names ("ETC Fixtures").
            state.cur_pers.manuf = _rest(tokens, 1).replace("_", " ")
            return
        if kw == "$$model":
            state.cur_pers.model = _rest(tokens, 1).replace("_", " ")
            return
        if kw == "$$perschan":
            # $$PersChan <paramNum> <size> <dmxOffset> <lsbOffset> <home> ...
            param_id = _safe_int(tokens, 1, default=-1)
            if param_id >= 0:
                state.cur_pers.param_ids.append(param_id)
            return

    # Patch sub-records
    if state.cur_part is not None:
        if kw == "text":
            state.cur_part.label = _rest(tokens, 1)
            return
        if kw == "$$pers":
            # personality short name; only use if we don't already have a
            # model from the $Personality table.
            if not state.cur_part.model:
                state.cur_part.model = _rest(tokens, 1)
            return

    # Group sub-records
    if state.cur_group is not None:
        if kw == "text":
            state.cur_group.label = _rest(tokens, 1)
            return
        if kw == "$$chanlist":
            state.cur_group.channels = _parse_chanlist(tokens[1:])
            return

    # Cue sub-records
    if state.cur_cue is not None:
        if kw in ("$$text", "text"):
            state.cur_cue.label = _rest(tokens, 1)
            return
        if kw == "$$timeup":
            state.cur_cue.up_time, state.cur_cue.up_delay = _parse_cue_time(tokens)
            return
        if kw == "$$timedown":
            state.cur_cue.down_time, state.cur_cue.down_delay = _parse_cue_time(tokens)
            return
        if kw in ("$$follow", "followon"):
            # auto-follow counted from the previous cue's START
            state.cur_cue.follow = _safe_float(tokens, 1)
            return
        if kw == "$$hang":
            # auto-follow counted from the previous cue's COMPLETION — distinct
            # from Follow, so it gets its own field (never conflated).
            state.cur_cue.hang = _safe_float(tokens, 1)
            return
        if kw in ("up",):
            state.cur_cue.up_time = _safe_float(tokens, 1)
            return
        if kw in ("down",):
            state.cur_cue.down_time = _safe_float(tokens, 1)
            return
        if kw == "chan":
            # tracked levels (Eos writes the FULL level state here, including
            # channels that also move this cue — reconcile, don't duplicate)
            _merge_cue_levels(state.cur_cue, _parse_cue_levels(tokens[1:], move=False))
            return
        if kw == "$$chanmove":
            # intensity moves (channels whose level actually changes this cue)
            _merge_cue_levels(state.cur_cue, _parse_cue_levels(tokens[1:], move=True))
            return
        if kw == "$$param":
            # per-parameter detail — this is where Eos actually records the
            # block / assert / null / release FLAGS (verified live: a blocked
            # channel exports `$$Param <chan> 1@b<level>`, NOT a flag on the
            # Chan/$$ChanMove line). Format: `$$Param <chan> <param>@<flag><val>`.
            _apply_cue_params(state.cur_cue, tokens[1:])
            return


# --------------------------------------------------------------------- record parsers


def _parse_patch_line(tokens: list[str], state: _ParserState) -> PatchPart:
    """`$Patch <chan> <persId> <address> <addrMode> <part>`."""
    chan = _safe_int(tokens, 1)
    pers_id = _safe_int(tokens, 2)
    address = _safe_int(tokens, 3)
    part = _safe_int(tokens, 5, default=1) or 1
    p = PatchPart(chan=chan, part=part, address=address, intensity_address=address)
    # stash the personality id on the part via a private attr for later
    # resolution; PatchPart is pydantic so use model_extra-free approach:
    _PENDING_PERS[id(p)] = pers_id
    return p


def _parse_cue_line(tokens: list[str], kw: str, state: _ParserState) -> Cue:
    """`$Cue <num>` or legacy `Cue <num> [<list>]`."""
    num = _safe_float(tokens, 1, default=0.0) or 0.0
    list_num = state.cur_list
    if kw == "cue" and len(tokens) >= 3:
        # legacy `Cue <num> <list>` form
        maybe_list = _safe_int(tokens, 2, default=state.cur_list)
        if maybe_list:
            list_num = maybe_list
    return Cue(list_num=list_num, num=num)


# Single-letter flags Eos writes (lowercase) before a cue level/reference.
# Per the USITT banner: asserted / nulled / released / blocked-and-asserted
# parameters "do not have moves so the level should be ignored" — we drop them.
_NOT_A_MOVE_FLAGS = frozenset("anrk")  # a=assert n=null r=release k=block+assert
_BLOCKED_FLAGS = frozenset("bc")  # b=blocked c=auto-blocked — keep the level


def _merge_cue_levels(cue: Cue, new: list[CueLevel]) -> None:
    """Merge parsed levels into a cue by channel.

    Eos exports the FULL level state in the `Chan` record (every channel at its
    level, INCLUDING ones that change this cue) and separately flags the subset
    that changed in `$$ChanMove`. So a moved channel appears in BOTH records —
    blindly appending both yields a duplicate `CueLevel` whose tracked copy
    shadows the move when consumers key by channel. Reconcile to ONE level per
    channel: `move` is authoritative (True if the channel appears in
    `$$ChanMove`), and a move's level wins (the records agree in practice).
    """
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    for nl in new:
        existing = by_chan.get(nl.chan)
        if existing is None:
            cue.levels.append(nl)
            by_chan[nl.chan] = nl
            continue
        existing.move = existing.move or nl.move
        existing.blocked = existing.blocked or nl.blocked
        if nl.move:
            existing.level = nl.level


def _parse_cue_levels(tokens: list[str], move: bool = False) -> list[CueLevel]:
    """Parse a `Chan` (tracked) or `$$ChanMove` (move) cue payload.

    Each token is `<chan>@<level>` (e.g. `3@Hff`, `2@H80`, `1@50`). These lines
    carry ONLY plain intensity levels — the block / assert / null / release
    FLAGS live on the `$$Param` record (see `_apply_cue_params`), never here
    (verified live on Eos 3.3.8: a blocked channel exports `$$Param <chan>
    1@b<level>`, with the Chan/$$ChanMove level left unflagged). `move` tags
    where the level came from ($$ChanMove vs Chan).
    """
    out: list[CueLevel] = []
    for tok in tokens:
        if "@" not in tok:
            continue
        chan_s, _, lvl_s = tok.partition("@")
        try:
            chan = int(chan_s)
        except ValueError:
            continue
        if not lvl_s:
            continue
        out.append(CueLevel(chan=chan, level=_level_to_percent(lvl_s), move=move))
    return out


def _apply_cue_params(cue: Cue, tokens: list[str]) -> None:
    """Apply per-parameter flags from a `$$Param <chan> <param>@<flag><value>`
    record to the cue's intensity levels.

    Eos records block / assert / null / release on `$$Param`, NOT on the
    `Chan` / `$$ChanMove` lines (verified live, Eos 3.3.8: a blocked channel
    exports `$$Param <chan> 1@b<level>`). Intensity is param 1. A `b`/`c` flag
    blocks the channel — keep its level, set `blocked`. `a`/`n`/`r`/`k`
    (asserted / nulled / released / block+assert) "do not have moves so the
    level should be ignored" per the USITT banner — drop that channel's level.
    Non-intensity params are ignored here (the cue model tracks intensity only).
    """
    if not tokens:
        return
    try:
        chan = int(tokens[0])
    except ValueError:
        return
    by_chan = {lvl.chan: lvl for lvl in cue.levels}
    for tok in tokens[1:]:
        param_s, _, val = tok.partition("@")
        if "@" not in tok or param_s.strip() != "1" or not val:
            continue  # intensity (param 1) only
        flag = val[0]
        existing = by_chan.get(chan)
        if existing is None:
            continue
        if flag in _BLOCKED_FLAGS:  # b / c — keep the level, mark blocked
            existing.blocked = True
        elif flag in _NOT_A_MOVE_FLAGS:  # a / n / r / k — ignore the level
            cue.levels.remove(existing)
            del by_chan[chan]


def _parse_cue_time(tokens: list[str]) -> tuple[float | None, float | None]:
    """Parse a `$$TimeUp` / `$$TimeDown` payload into (fade, delay) seconds.

    Format: ``<fade> <delay> <useDefaultFade> <useDefaultDelay>`` where the
    use-default flags are ``1`` (true → use the console default), ``0`` (false →
    use the stored literal) or ``M`` (manual). When a value uses the default or
    is manual we return ``None`` for it (None = "console default" in the Cue
    model) so a stale/zero stored literal is never mistaken for the real time.
    A legacy bare ``$$TimeUp <fade>`` (no flags) keeps the literal fade.
    """
    fade = _safe_float(tokens, 1)
    delay = _safe_float(tokens, 2)
    use_default_fade = tokens[3] if len(tokens) > 3 else "0"
    use_default_delay = tokens[4] if len(tokens) > 4 else "0"
    if use_default_fade != "0":
        fade = None
    if use_default_delay != "0":
        delay = None
    return fade, delay


# --------------------------------------------------------------------- block management


# Maps id(PatchPart) -> personality id pending resolution. Cleared per parse
# via _resolve_personalities. Keyed on object id because PatchPart is a frozen-
# ish pydantic model and we don't want to add a transient field to the schema.
_PENDING_PERS: dict[int, int] = {}


def _close_open_blocks(state: _ParserState) -> None:
    _flush_personality(state)
    state.cur_part = None
    state.cur_group = None
    state.cur_cue = None


def _clear_blocks_except_pers(state: _ParserState) -> None:
    state.cur_part = None
    state.cur_group = None
    state.cur_cue = None


def _flush_personality(state: _ParserState) -> None:
    if state.cur_pers is not None:
        state.personalities[state.cur_pers.pid] = state.cur_pers
        state.cur_pers = None


def _resolve_personalities(state: _ParserState) -> None:
    """Fill manufacturer/model + parameter list on each part from its
    personality id (params resolved via the $ParamType table)."""
    for part in state.parts:
        pers_id = _PENDING_PERS.pop(id(part), None)
        if pers_id is None:
            continue
        pers = state.personalities.get(pers_id)
        if pers is None:
            continue
        part.manufacturer = pers.manuf
        if pers.model:
            part.model = pers.model
        params: list[Param] = []
        for param_id in pers.param_ids:
            cat_name, pname = state.param_types.get(param_id, ("", ""))
            if pname:
                params.append(Param(name=pname, category=cat_name))
        part.params = params
    # drop any stragglers for parts that were created but not kept
    _PENDING_PERS.clear()


def _category_name(cat_num: int) -> str:
    from .eos_caps import CATEGORY_NAMES

    return CATEGORY_NAMES.get(cat_num, "")


def _group_parts(parts: list[PatchPart]) -> list[Channel]:
    by_chan: dict[int, list[PatchPart]] = {}
    for p in parts:
        by_chan.setdefault(p.chan, []).append(p)
    channels: list[Channel] = []
    for chan_num, chan_parts in sorted(by_chan.items()):
        chan_parts.sort(key=lambda p: p.part)
        primary = chan_parts[0]
        channels.append(Channel(num=chan_num, label=primary.label, parts=chan_parts))
    return channels


# --------------------------------------------------------------------- token helpers


def _safe_int(tokens: list[str], idx: int, default: int = 0) -> int:
    if idx >= len(tokens):
        return default
    try:
        return int(tokens[idx])
    except ValueError:
        return default


def _safe_float(tokens: list[str], idx: int, default: float | None = None) -> float | None:
    if idx >= len(tokens):
        return default
    try:
        return float(tokens[idx])
    except ValueError:
        return default


def _rest(tokens: list[str], start: int) -> str:
    return " ".join(tokens[start:]) if start < len(tokens) else ""


__all__ = ["parse_ascii", "parse_ascii_file"]
