"""Submasters and macros over OSC (both verified live).

Submasters: `Record Sub <n> # #` records the current live look into a
submaster; `Sub <n> Label <l> #` labels it (a SEPARATE command — see below);
`Sub <n> At <level> #` bumps/sets it; `Delete Sub <n> # #` removes it.
Macros: `Macro <n> #` fires an existing macro.

Record carries the `# #` double-Enter because recording over an EXISTING sub
raises "Please Confirm" (verified live, Eos 3.3.8) and a single `#` silently
never commits. The label must NOT be inline with Record: in a `Record Sub N
Label X # #`, the first `#` becomes literal label text ("X #") and the
confirm is left pending (verified live) — so record and label are two
commands.

These are direct show writes (NOT sandboxed) — a recorded sub/edited macro is
part of the show. Pure command builders here; reading + the async tools live
in the MCP layer.
"""

from __future__ import annotations

from collections.abc import Iterable

from pythonosc.osc_message import OscMessage

from .eos_cmd import sanitize_label


def sub_record_command(num: int) -> str:
    """Record the live look into a sub. `# #` confirms an overwrite of an
    existing sub (harmless when fresh — verified live). Label separately
    with `sub_label_command` (an inline Label swallows the confirm `#`)."""
    return f"Record Sub {int(num)} # #"


def sub_label_command(num: int, label: str) -> str:
    """`Sub <n> Label <text> #` — label a sub (verified live). Its own
    command, never combined with Record (see module docstring)."""
    return f"Sub {int(num)} Label {sanitize_label(label)} #"


def sub_fire_command(num: int, level: float | str = "Full") -> str:
    """Bump/set a submaster. `level` is 0-100 or 'Full'/'Out'."""
    if isinstance(level, str):
        lvl = level
    else:
        lvl = str(int(level)) if float(level).is_integer() else f"{level:g}"
    return f"Sub {int(num)} At {lvl} #"


def sub_delete_command(num: int) -> str:
    return f"Delete Sub {int(num)} # #"


def macro_fire_command(num: int) -> str:
    return f"Macro {int(num)} #"


def _pnum(num: float) -> str:
    return str(int(num)) if float(num).is_integer() else f"{num:g}"


def preset_record_command(num: float, *, record_only: bool = True) -> str:
    """Record the current live look into a preset (ALL parameter categories).

    `Record_Only` captures only manual (red) data — exactly what the AI set,
    no sub bleed / tracked junk — which is usually what you want; pass
    record_only=False for a full `Record`. Carries the `# #` double-Enter:
    recording over an EXISTING preset prompts "Please Confirm" (verified
    live) and a single `#` silently never commits. Label separately
    (an inline Label swallows the confirm `#`)."""
    kw = "Record_Only" if record_only else "Record"
    return f"{kw} Preset {_pnum(num)} # #"


def preset_label_command(num: float, label: str) -> str:
    """`Preset <n> Label <text> #` — its own command, never combined with
    Record (the inline Label eats the confirm)."""
    return f"Preset {_pnum(num)} Label {sanitize_label(label)} #"


def preset_delete_command(num: float) -> str:
    return f"Delete Preset {_pnum(num)} # #"


def parse_named_list(messages: Iterable[OscMessage], fam: str) -> list[dict]:
    """Parse `/eos/out/get/<fam>/<num>/list/...` base chunks into
    {num, label} dicts. Works for sub and macro (args [idx, uid, label, ...])."""
    import re

    pat = re.compile(rf"^/eos/out/get/{fam}/([\d.]+)/list/(\d+)/(\d+)$")
    seen: set[float] = set()
    out: list[dict] = []
    for msg in messages:
        m = pat.match(msg.address)
        if m is None:
            continue
        try:
            num = float(m.group(1))
        except ValueError:
            continue
        if num in seen:
            continue
        args = list(msg.params)
        if len(args) < 2 or not args[1]:  # need a uid
            continue
        seen.add(num)
        out.append({"num": num, "label": str(args[2]) if len(args) > 2 else ""})
    out.sort(key=lambda d: d["num"])
    return out


__all__ = [
    "macro_fire_command",
    "parse_named_list",
    "preset_delete_command",
    "preset_label_command",
    "preset_record_command",
    "sub_delete_command",
    "sub_fire_command",
    "sub_label_command",
    "sub_record_command",
]
