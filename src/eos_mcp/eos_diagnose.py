"""Pure logic for the "why is this light on?" diagnostic.

The diagnostic answers a novice's confusion — *"why is this channel lit here
when I never set it?"* The dominant real cause is **tracking**: a level set in
an earlier cue holds forward through every later cue until something changes it.
Novices don't know the concept, so naming the origin cue both fixes their
problem and teaches it.

This module is the deterministic core: given the channel's live level walking
BACKWARD from the active cue, decide where the value originated. It computes
nothing over OSC — the MCP tool owns the `EosClient`, fires cues, reads levels
(a visible flicker, so ONLY on explicit user request), and formats the plain-
language explanation. Keeping the decision pure makes it exhaustively unit-
testable against canned snapshots, including a real Nomad-captured scene.

Hard boundary this module encodes: it only ever *reads* and *reasons*. It never
implies a change is stored — the caller changes levels live and records only
when the user explicitly asks.
"""

from __future__ import annotations

from dataclasses import dataclass

# A live level at or below this counts as "not really lit" (filters the dark
# floor / sensor noise); the intensity stream reports 0-100.
LIT_THRESHOLD = 0.5
# Two live levels within this are treated as the same value (Eos reports whole
# percents, but _read_live_level returns floats and "FL" -> 100.0).
LEVEL_TOL = 0.5


@dataclass(frozen=True)
class CueLevel:
    """One backward-walk reading: the channel's live level when cue `cue` is
    live. `level` is 0-100, or None if it could not be read (timeout/partial —
    NEVER treat a failed read as 0, per the project's false-data rule)."""

    cue: float
    level: float | None


@dataclass(frozen=True)
class TraceResult:
    """The outcome of tracing where a lit channel's value came from.

    `reason` is a stable machine tag the caller turns into plain language:
      - ``not_lit`` — the channel isn't meaningfully on; nothing to explain.
      - ``set_here`` — the value is set (moved) in the active cue itself; not
        tracking.
      - ``tracking`` — it tracks forward from `origin_cue` (a move there, held
        since).
      - ``origin_at_list_start`` — it has held this level since the first cue
        read; `origin_cue` is that cue.
      - ``tracking_at_least`` — it tracks back to at least `origin_cue`, but an
        earlier cue was unreadable, so the true origin may be earlier.
      - ``inconclusive`` — couldn't read enough to decide (e.g. the active or
        prior cue was unreadable).
      - ``no_cues`` — no cue readings were supplied.
    """

    lit: bool
    level: float | None
    origin_cue: float | None
    tracking: bool
    inconclusive: bool
    reason: str


def trace_origin(
    readings: list[CueLevel],
    *,
    lit_threshold: float = LIT_THRESHOLD,
    tol: float = LEVEL_TOL,
) -> TraceResult:
    """Locate the cue a lit channel's current value originated from.

    `readings` are ordered from the ACTIVE cue backward: ``readings[0]`` is the
    active cue (the value we're explaining), ``readings[1]`` the cue before it,
    and so on. Levels are live output (0-100), or None where a read failed.

    The origin is the earliest cue, contiguous back from the active cue, whose
    level still matches the active-cue level. If the immediately-prior cue holds
    a different level (or there is none), the value is *set here* — not tracking.
    An unreadable cue stops the walk honestly: we report what we confirmed and
    flag it inconclusive rather than guessing past the gap.
    """
    if not readings:
        return TraceResult(False, None, None, False, False, "no_cues")

    active = readings[0]
    level = active.level
    if level is None:
        return TraceResult(False, None, None, False, True, "inconclusive")
    if level <= lit_threshold:
        return TraceResult(False, level, None, False, False, "not_lit")

    origin = active.cue
    inconclusive = False
    reached_start = True  # stays True only if we walk off the end still matching
    for prior in readings[1:]:
        if prior.level is None:
            inconclusive = True
            reached_start = False
            break
        if abs(prior.level - level) <= tol:
            origin = prior.cue
        else:
            reached_start = False
            break

    tracking = origin != active.cue
    if not tracking:
        # The value differs in the prior cue, there is no prior cue, or the
        # prior cue was unreadable. Only the last case is genuinely uncertain.
        if inconclusive:
            return TraceResult(True, level, None, False, True, "inconclusive")
        return TraceResult(True, level, origin, False, False, "set_here")

    if inconclusive:
        reason = "tracking_at_least"
    elif reached_start:
        reason = "origin_at_list_start"
    else:
        reason = "tracking"
    return TraceResult(True, level, origin, True, inconclusive, reason)


__all__ = [
    "LEVEL_TOL",
    "LIT_THRESHOLD",
    "CueLevel",
    "TraceResult",
    "trace_origin",
]
