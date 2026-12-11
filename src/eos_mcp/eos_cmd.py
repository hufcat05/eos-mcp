"""Pure builders for Eos cue command-line strings.

These return the exact `/eos/newcmd` text (ending in ` #`) for cue
operations. No side effects, no OSC — trivially unit-testable. The
sandbox layer (eos_sandbox) sends them. Each is its own command, since
Eos's parser can silently drop trailing clauses when too much is
combined in one line (learned the hard way with color and Record).

Cue numbers may be fractional (1, 1.5). Times are seconds.
"""

from __future__ import annotations


def _n(value: float) -> str:
    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


def sanitize_label(label: str) -> str:
    """Normalize a label for use in a terminal `Label <text> #` clause.

    Collapses all whitespace (incl. newlines) to single spaces and strips.
    A literal `#` inside a terminal Label clause is safe — verified live:
    Eos treats everything up to the FINAL `#` as label text (`Label Look #2 #`
    stores "Look #2"). But a Label clause must be the LAST clause of its
    command: any keyword (or confirm `#`) after the label text is swallowed
    into the label instead of executing (verified live: `Record Sub N Label
    X # #` stored the label "X #" and left the confirm prompt pending).
    Builders here always emit Label as its own terminal command.

    Raises ValueError if the label is empty after normalization.
    """
    clean = " ".join(label.split())
    if not clean:
        raise ValueError("label is empty")
    return clean


def cue_ref(list_num: int, num: float) -> str:
    """`Cue <list> / <num>` selection fragment."""
    return f"Cue {list_num} / {_n(num)}"


def record_cue(list_num: int, num: float, *, record_only: bool = False) -> str:
    """Record the current live state into a cue.

    Carries the `# #` double-Enter: recording over an EXISTING cue raises a
    "Please Confirm" prompt (verified live, Eos 3.3.8), and with a single `#`
    the record silently never commits — while follow-up Label/Time commands
    still mutate the stale cue (false success). The second `#` confirms the
    overwrite; on a fresh cue number it's harmless (verified live).

    `record_only=True` uses `Record_Only` (verified live for cues,
    probe_phase19b/c/d): the cue captures MANUAL (red) data only — levels
    sourced from cue playback or submasters are excluded, while manual data
    from ALL users (including the desk) IS captured. Use it when the look was
    built entirely by hand and background/sub bleed must stay out; plain
    Record captures the stage as-is.
    """
    kw = "Record_Only" if record_only else "Record"
    return f"{kw} {cue_ref(list_num, num)} # #"


def cue_label(list_num: int, num: float, label: str) -> str:
    return f"{cue_ref(list_num, num)} Label {sanitize_label(label)} #"


def cue_time(
    list_num: int, num: float, up: float | None = None, down: float | None = None
) -> str:
    """Set cue fade time: single `up`, split up/down, or down-only
    (`Cue <l>/<n> Time Down <d> #` — verified live: sets the down time and
    leaves up untouched). Raises if neither time is given."""
    if up is None and down is None:
        raise ValueError("provide up and/or down time")
    if up is None:
        return f"{cue_ref(list_num, num)} Time Down {_n(down)} #"
    if down is None:
        return f"{cue_ref(list_num, num)} Time {_n(up)} #"
    return f"{cue_ref(list_num, num)} Time Up {_n(up)} Time Down {_n(down)} #"


def cue_follow(list_num: int, num: float, seconds: float) -> str:
    """Auto-follow: fire the next cue `seconds` after this one starts."""
    return f"{cue_ref(list_num, num)} Follow {_n(seconds)} #"


def cue_hang(list_num: int, num: float, seconds: float) -> str:
    """Auto-follow counted from this cue's COMPLETION (distinct from Follow,
    which counts from its start). Lands in cue GET arg 21 (verified live)."""
    return f"{cue_ref(list_num, num)} Hang {_n(seconds)} #"


# Parameter categories with per-category cue timing. Keys are our API names;
# values are the console keywords. All four verified live (Eos 3.3.8,
# scripts/probe_phase18{,b,c}): Intensity Time/Delay -> cue GET args 3/4 (the
# up time/delay), Focus -> 7/8, Color -> 9/10, Beam -> 11/12; times are ms in
# the GET reply. A BARE `<Cat> Time #` resets that category to the default.
CUE_TIMING_CATEGORIES = {
    "intensity": "Intensity",
    "focus": "Focus",
    "color": "Color",
    "beam": "Beam",
}


def _category(category: str) -> str:
    kw = CUE_TIMING_CATEGORIES.get(category.lower())
    if kw is None:
        raise ValueError(
            f"unknown timing category {category!r} — expected one of "
            f"{sorted(CUE_TIMING_CATEGORIES)}"
        )
    return kw


def cue_category_time(
    list_num: int, num: float, category: str, seconds: float | None
) -> str:
    """Per-category cue fade time (`Cue <l>/<n> Color Time 4 #`). `seconds`
    None emits the bare form, which RESETS the category to the cue default
    (verified live)."""
    cat = _category(category)
    if seconds is None:
        return f"{cue_ref(list_num, num)} {cat} Time #"
    return f"{cue_ref(list_num, num)} {cat} Time {_n(seconds)} #"


def cue_category_delay(
    list_num: int, num: float, category: str, seconds: float | None
) -> str:
    """Per-category cue delay (`Cue <l>/<n> Color Delay 3 #` — "color lags by
    3s"). `seconds` None emits the bare reset form. NB `intensity` sets ONLY
    the up delay (arg 4, verified live); a bare whole-cue `Delay d` would set
    both up AND down — use `cue_delay` for that."""
    cat = _category(category)
    if seconds is None:
        return f"{cue_ref(list_num, num)} {cat} Delay #"
    return f"{cue_ref(list_num, num)} {cat} Delay {_n(seconds)} #"


def cue_link(list_num: int, num: float, target_num: float) -> str:
    """Link: after this cue, the pending cue becomes `target_num` (same list —
    the sandbox model is single-list; cross-list linking is unverified).
    Lands in cue GET arg 19 (verified live)."""
    return f"{cue_ref(list_num, num)} Link {cue_ref(list_num, target_num)} #"


def cue_loop(list_num: int, num: float, count: int) -> str:
    """Loop count for a Link-ed cue range (chase bounces). Cue GET arg 23."""
    return f"{cue_ref(list_num, num)} Loop {int(count)} #"


def cue_allfade_toggle(list_num: int, num: float) -> str:
    """AllFade is a TOGGLE on the console (verified live: first press sets cue
    GET arg 22 True, second press clears it) — callers must read the current
    state first and press only when it differs from the target."""
    return f"{cue_ref(list_num, num)} AllFade #"


def cue_mark_toggle(list_num: int, num: float) -> str:
    """Mark is a TOGGLE on the console (verified live: each press flips cue
    GET arg 16 between '' and 'm') — callers must read the current state first
    and press only when it differs from the target, exactly like AllFade.
    The reference form (`Cue x Mark Cue y`) is accepted by the console but its
    target is unreadable over OSC, so it is deliberately not built here."""
    return f"{cue_ref(list_num, num)} Mark #"


def sneak_command(
    selection: str | None = None, time: float | None = None
) -> str:
    """Release MANUAL control back to the background (the active cue's value
    if one is up, else fade out) — the polite preview-restore, verified live
    in all four forms: `Sneak #`, `Sneak <t> #`, `<sel> Sneak #`,
    `<sel> Sneak <t> #`. No selection means ALL manual data sneaks. `time`
    None uses the console's default sneak time. `selection` is a preformatted
    fragment (see eos_fixture.format_channel_selection)."""
    parts = []
    if selection:
        parts.append(selection)
    parts.append("Sneak")
    if time is not None:
        parts.append(_n(time))
    return " ".join(parts) + " #"


def cue_scene(list_num: int, num: float, text: str) -> str:
    """Scene text (cue GET arg 28; spaces verified OK). Terminal clause, same
    swallow rule as Label — always its own command."""
    return f"{cue_ref(list_num, num)} Scene {sanitize_label(text)} #"


def cue_notes(list_num: int, num: float, text: str) -> str:
    """Notes text (cue GET arg 27; spaces verified OK). Terminal clause, same
    swallow rule as Label — always its own command."""
    return f"{cue_ref(list_num, num)} Notes {sanitize_label(text)} #"


def chan_category_time(
    selection: str,
    category: str,
    seconds: float | None = None,
    delay: float | None = None,
) -> str:
    """DISCRETE per-channel timing on the current manual values
    (`Chan 11 Color Time 4 Delay 3 #`, accepted live) — stored per channel
    when the look is recorded/updated into a cue. NOT readable back over OSC
    (the cue header doesn't carry it); verify by firing and watching the
    delayed movement, or via the ASCII export. `selection` is a preformatted
    fragment (see eos_fixture.format_channel_selection)."""
    cat = _category(category)
    parts = [selection, cat]
    if seconds is not None:
        parts.append(f"Time {_n(seconds)}")
    if delay is not None:
        parts.append(f"Delay {_n(delay)}")
    if seconds is None and delay is None:
        raise ValueError("provide a discrete time and/or delay")
    return " ".join(parts) + " #"


def cue_copy_to(
    src_list: int, src_num: float, dst_list: int, dst_num: float
) -> str:
    """Copy a cue to another list/number (the promote primitive).

    Carries the `# #` double-Enter: Copy_To onto an EXISTING destination cue
    raises "Please Confirm" (verified live) and a single `#` silently never
    copies — fatal on the promote path, which would report success while the
    show kept the old cue. The second `#` confirms; harmless on a fresh
    destination (verified live).
    """
    return f"{cue_ref(src_list, src_num)} Copy_To {cue_ref(dst_list, dst_num)} # #"


def cue_delete(list_num: int, num: float | None = None) -> str:
    """Delete a single cue, or every cue in the list when `num` is None.

    Two subtleties, both verified live:
      - Delete prompts "Please Confirm"; the confirm must be a SECOND `#`
        in the SAME command (`... # #`). A separate `/eos/newcmd "#"` just
        clears the command line and does NOT confirm.
      - Whole-list is a range delete `Cue <n>/1 Thru <n>/9999`, NOT
        `Delete Cuelist <n>` (which Eos mis-parses as cue <n>/<n>).
    """
    if num is None:
        return f"Delete Cue {list_num} / 1 Thru {list_num} / 9999 # #"
    return f"Delete {cue_ref(list_num, num)} # #"


def go_to_cue(list_num: int, num: float, *, time: float | None = None) -> str:
    """Jump playback to a cue (preview / fire).

    Pass `time=0` for an INSTANT jump — the console's Go-To-Cue Setup default
    time (5s) otherwise applies a slow fade, which is wrong for a diagnostic
    walk-back (we want to snap to each cue and read the level, not watch it
    crossfade). Verified live: `Go_To_Cue <l>/<n> Time 0 #` snaps instantly.
    """
    if time is None:
        return f"Go_To_Cue {list_num} / {_n(num)} #"
    return f"Go_To_Cue {list_num} / {_n(num)} Time {_n(time)} #"


# Update-in-place scopes. The console's Track/Cue-Only Setup setting decides what
# a BARE `Update` does, so the tool always makes the scope explicit and never
# relies on that default (verified live, Eos 3.3.8).
UPDATE_SCOPES = ("track", "cue_only", "trace")


def update_cue_command(list_num: int, num: float, scope: str) -> str:
    """`Update Cue <l>/<n> <Track|Trace> #` — push the current manual state into
    an EXISTING cue with an explicit tracking scope.

    Only `track` and `trace` have a single-command (typed-keyword) form. NB
    `cue_only` is NOT a keyword — `Update … Cue_Only #` is a Syntax Error; it is
    the `cueonly` KEY pressed mid-command, so it has no single string. Use
    `update_cue_base` + the key press (see the update_cue tool). Verified live,
    Eos 3.3.8.
    """
    if scope == "track":
        return f"Update {cue_ref(list_num, num)} Track #"
    if scope == "trace":
        return f"Update {cue_ref(list_num, num)} Trace #"
    if scope == "cue_only":
        raise ValueError(
            "cue_only has no single-command form — send update_cue_base, press "
            "the `cueonly` key, then Enter"
        )
    raise ValueError(f"unknown update scope {scope!r}; use one of {UPDATE_SCOPES}")


def update_cue_base(list_num: int, num: float) -> str:
    """Partial `Update Cue <l>/<n> ` command line (NO terminator) for the
    cue_only key path: send this, press `/eos/key/cueonly`, then Enter."""
    return f"Update {cue_ref(list_num, num)} "


__all__ = [
    "cue_copy_to",
    "cue_delete",
    "cue_follow",
    "cue_label",
    "cue_mark_toggle",
    "cue_ref",
    "cue_time",
    "go_to_cue",
    "record_cue",
    "sanitize_label",
    "sneak_command",
]
