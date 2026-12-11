"""Effects: apply Eos effects to channels and record them as cues.

Eos ships a built-in effect library (numbers 901–918) — verified live — and
applying one is just a command line: `<selection> Effect <n> #`. Recording a
cue while the effect runs stores it; firing the cue replays it. So a "rainbow
chase on the strips" is effect **917 (Rainbow RGB)** applied to the color
fixtures, not a hand-built pile of cues.

This module is pure string-building + the static knowledge of what each
built-in effect *drives* (color / focus / intensity), which the effect type
field alone doesn't tell you (e.g. "Rainbow RGB" reports type "Linear" but is
a color effect). That lets the tools warn when an effect is aimed at fixtures
that can't render it (a focus effect on a fixture with no pan/tilt).
"""

from __future__ import annotations

from .eos_fixture import format_channel_selection

# Built-in effect library (Eos 3.3.8), verified live. Maps effect number ->
# (label, parameter the effect drives). `param` is the capability a target
# fixture needs: "color", "focus" (pan/tilt), or "intensity".
BUILTIN_EFFECTS: dict[int, tuple[str, str]] = {
    901: ("Circle", "focus"),
    902: ("Square", "focus"),
    903: ("Figure 8", "focus"),
    904: ("Can Can", "focus"),
    905: ("Triangle", "focus"),
    906: ("Spiral", "focus"),
    907: ("Reverse Sqr", "focus"),
    908: ("Reverse Circle", "focus"),
    909: ("Ballyhoo", "focus"),
    910: ("Color Smooth", "color"),
    911: ("Color Fade Linear", "color"),
    912: ("Color Step", "color"),
    913: ("Bump Color", "color"),
    914: ("Hue-Sat Fade", "color"),
    915: ("Ramp", "intensity"),
    916: ("Inverted Ramp", "intensity"),
    917: ("Rainbow RGB", "color"),
    918: ("Rainbow CMY", "color"),
}


def effect_param(num: float) -> str | None:
    """The capability a built-in effect needs ("color"/"focus"/"intensity"),
    or None for unknown/custom effects (we can't assume what they drive)."""
    entry = BUILTIN_EFFECTS.get(int(num)) if float(num).is_integer() else None
    return entry[1] if entry else None


def _fxnum(num: float) -> str:
    return str(int(num)) if float(num).is_integer() else f"{num:g}"


# Effect types creatable over OSC via `Effect <n> Type <kw> #` (verified live).
# Maps our lowercase name -> the Eos keyword. Step-based is NOT creatable this
# way (the keyword defaults to Linear; step effects need the {Step Based}
# softkey, i.e. the console UI) — use copy_effect_command instead, or build it
# in the UI.
CREATABLE_TYPES: dict[str, str] = {
    "absolute": "Absolute",
    "linear": "Linear",
    "focus": "Focus",
    "color": "Color",
}


def apply_effect_command(channels: list[int], effect_num: float) -> str:
    """`<selection> Effect <n> #` — applies a running effect to the channels."""
    return f"{format_channel_selection(channels)} Effect {_fxnum(effect_num)} #"


def copy_effect_command(src: float, dst: float) -> str:
    """`Effect <src> Copy_To Effect <dst> # #` — duplicate an existing/built-in
    effect to a new number (an editable starting point). Works from Live.
    The `# #` confirms an overwrite of an EXISTING destination effect, which
    otherwise stalls at "Please Confirm" and silently never copies (verified
    live); harmless on a fresh destination."""
    return f"Effect {_fxnum(src)} Copy_To Effect {_fxnum(dst)} # #"


def create_effect_command(num: float, effect_type: str) -> str:
    """`Effect <n> Type <Type> #` — create a new blank effect of a creatable
    type. Must be issued in the Effects display. Raises on an uncreatable type
    (e.g. step — copy a built-in or use the UI for those)."""
    key = effect_type.strip().lower()
    kw = CREATABLE_TYPES.get(key)
    if kw is None:
        raise ValueError(
            f"effect type {effect_type!r} has no Type keyword; "
            f"keyword-creatable: {sorted(CREATABLE_TYPES)}. Step-based uses the "
            f"{{Step Based}} softkey path (handled by the create_effect tool)."
        )
    return f"Effect {_fxnum(num)} Type {kw} #"


def effect_label_command(num: float, label: str) -> str:
    from .eos_cmd import sanitize_label

    return f"Effect {_fxnum(num)} Label {sanitize_label(label)} #"


# Effect attributes settable over OSC via `Effect <n> <Attr> #` (verified).
# Reverse/Parallel/Random use other keywords/softkeys (UI) — not here.
EFFECT_ATTRIBUTES: dict[str, str] = {
    "bounce": "Bounce",
    "build": "Build",
    "positive": "Positive",
    "negative": "Negative",
}

# Scalar property -> Eos keyword, for `Effect <n> <Keyword> <value> #`
# (all verified accepted over OSC; scale + duration confirmed via readback).
_EFFECT_PROPS = {
    "scale": "Scale",        # effect size, percent
    "rate": "Rate",          # speed multiplier, percent
    "time": "Time",          # cycle time, seconds (NOT "Cycle_Time")
    "duration": "Duration",  # how long it runs (cycles/time)
}


def _val(v: float) -> str:
    return str(int(v)) if isinstance(v, (int, float)) and float(v).is_integer() else f"{v:g}"


def effect_parameters_command(num: float, parameters: list[str]) -> str:
    """`Effect <n> Parameters <P1> <P2> … #` — SET the parameters a relative
    effect drives (LIST all you want; `Parameters Tilt` alone REPLACES the set
    with just Tilt, so pass e.g. ['Pan','Tilt'] for both). Multi-word names
    underscore-joined."""
    if not parameters:
        raise ValueError("provide at least one parameter")
    joined = " ".join("_".join(p.split()) for p in parameters)
    return f"Effect {_fxnum(num)} Parameters {joined} #"


def effect_action_command(num: float, index: int, values: dict[str, float]) -> str:
    """`Effect <n> Action <i> <Param> <val> … #` — set an absolute effect's
    action (a color/parameter snapshot). e.g. {'Red':100,'Green':0,'Blue':0}."""
    if not values:
        raise ValueError("action needs at least one param value")
    parts = " ".join(f"{'_'.join(k.split())} {_val(v)}" for k, v in values.items())
    return f"Effect {_fxnum(num)} Action {int(index)} {parts} #"


def edit_effect_commands(
    num: float,
    *,
    scale: float | None = None,
    rate: float | None = None,
    time: float | None = None,
    duration: float | None = None,
    label: str | None = None,
    attributes: list[str] | None = None,
) -> list[str]:
    """Build the command line(s) to edit an effect's properties. Each must be
    issued with the effect selected in the Effects display. Raises on an
    unknown attribute."""
    n = _fxnum(num)
    cmds: list[str] = []
    for key, value in (("scale", scale), ("rate", rate), ("time", time), ("duration", duration)):
        if value is not None:
            cmds.append(f"Effect {n} {_EFFECT_PROPS[key]} {_val(value)} #")
    if label is not None:
        cmds.append(effect_label_command(num, label))
    for attr in attributes or []:
        kw = EFFECT_ATTRIBUTES.get(attr.strip().lower())
        if kw is None:
            raise ValueError(
                f"attribute {attr!r} not settable over OSC; "
                f"available: {sorted(EFFECT_ATTRIBUTES)}"
            )
        cmds.append(f"Effect {n} {kw} #")
    return cmds


def clear_effect_command(channels: list[int]) -> str:
    """`<selection> Effect Enter` — removes any running effect from the
    selection (Effect with no number clears)."""
    return f"{format_channel_selection(channels)} Effect #"


__all__ = [
    "BUILTIN_EFFECTS",
    "CREATABLE_TYPES",
    "EFFECT_ATTRIBUTES",
    "apply_effect_command",
    "clear_effect_command",
    "copy_effect_command",
    "create_effect_command",
    "edit_effect_commands",
    "effect_action_command",
    "effect_label_command",
    "effect_param",
    "effect_parameters_command",
]
