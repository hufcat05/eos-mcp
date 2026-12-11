"""Observe the ACTUAL live state of channels — the skill's "eyes".

The skill used to act and assume success (apply an effect, trust it worked).
This lets it instead *check what the rig is really doing*: the current value of
every parameter on a channel, and — by sampling over a short window — which
parameters are MOVING (an effect) and by how much. That turns "confidently did
the wrong thing" into "checked, noticed, fixed it", for ANY request: right
level? right color? actually moving? did the effect apply at all?

Data comes from Eos's live streams: `/eos/out/active/wheel/<n>` reports each
parameter as `["<Name>  [<val>]", <category>, <value>]`, and
`/eos/out/color/hs` reports `[hue, sat]`. Pure summarizer here; the OSC
sampling lives in the MCP tool.
"""

from __future__ import annotations

# A parameter whose value spans more than this over the sample window counts
# as "moving" (filters out sensor jitter / rounding).
MOVE_THRESHOLD = 1.0


def wheel_label(raw: str) -> str:
    """Extract the parameter name from a wheel label like 'Pan  [40]'."""
    return raw.split("[", maxsplit=1)[0].strip()


def summarize_samples(
    samples: list[tuple[str, float]], *, move_threshold: float = MOVE_THRESHOLD
) -> dict[str, dict]:
    """Roll a list of (parameter_name, value) samples into a per-parameter
    summary: current value, min/max over the window, span, and whether it's
    moving. The last sample for a parameter is its 'current' value.
    """
    by_param: dict[str, list[float]] = {}
    for name, value in samples:
        if not name:
            continue
        by_param.setdefault(name, []).append(value)

    out: dict[str, dict] = {}
    for name, vals in by_param.items():
        lo, hi = min(vals), max(vals)
        out[name] = {
            "current": round(vals[-1], 2),
            "min": round(lo, 2),
            "max": round(hi, 2),
            "span": round(hi - lo, 2),
            "moving": (hi - lo) > move_threshold,
        }
    return out


def moving_params(summary: dict[str, dict]) -> list[str]:
    return [name for name, s in summary.items() if s["moving"]]


__all__ = ["MOVE_THRESHOLD", "moving_params", "summarize_samples", "wheel_label"]
