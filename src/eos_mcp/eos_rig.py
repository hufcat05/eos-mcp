"""Rig evolution: the patch is living data (Phase 15, OFFLINE model).

Mid-production a designer adds / moves / retypes instruments — at the desk,
overnight, with the MCP not even running. Nothing pushes us that news (the
event-driven `/eos/subscribe` variant was explicitly rejected): we detect
changes by SNAPSHOT-AND-DIFF. `load_show` persists a fingerprint of the
patch to disk and reports the delta against the previous one — including
across sessions ("what changed since Tuesday") — and capability-dependent
writes run a cheap staleness probe first (see mcp_server).

Pure logic here: fingerprints, diffs, snapshot persistence, unmapped-channel
surfacing, impact notes for new fixtures, and address-conflict checks.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .eos_show import Show
    from .eos_spatial import AreaMap

# str(channel) -> {"type": "Manuf Model", "address": int, "label": str,
#                  "parts": int}  (str keys so it round-trips through JSON)
RigFingerprint = dict[str, dict]

SNAPSHOT_VERSION = 1


class RigChange(BaseModel):
    """One channel whose identity changed between snapshots."""

    chan: int
    field: str  # "type" | "address" | "label"
    old: str
    new: str


class RigDiff(BaseModel):
    """The delta between two rig fingerprints."""

    added: list[int] = Field(default_factory=list)
    removed: list[int] = Field(default_factory=list)
    changed: list[RigChange] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.changed)

    def summary(self) -> list[str]:
        """Human-readable one-liners, ready to surface as warnings."""
        out: list[str] = []
        if self.added:
            out.append(f"channels ADDED to the rig: {_fmt_chans(self.added)}")
        if self.removed:
            out.append(f"channels REMOVED from the rig: {_fmt_chans(self.removed)}")
        for ch in self.changed:
            out.append(f"chan {ch.chan} {ch.field} changed: {ch.old!r} -> {ch.new!r}")
        return out


def _fmt_chans(chans: list[int]) -> str:
    return ", ".join(str(c) for c in sorted(chans))


def rig_fingerprint(show: Show) -> RigFingerprint:
    """A compact identity map of the patch: per channel, its fixture type,
    starting address, label, and part count. Level/cue data deliberately
    excluded — this tracks the RIG, not the look."""
    fp: RigFingerprint = {}
    for chan in show.channels:
        p = chan.primary
        if p is None:
            continue
        fp[str(chan.num)] = {
            "type": f"{p.manufacturer} {p.model}".strip(),
            "address": p.address,
            "label": chan.label or p.label or "",
            "parts": len(chan.parts),
        }
    return fp


def diff_fingerprints(old: RigFingerprint, new: RigFingerprint) -> RigDiff:
    diff = RigDiff()
    old_keys, new_keys = set(old), set(new)
    diff.added = sorted(int(k) for k in new_keys - old_keys)
    diff.removed = sorted(int(k) for k in old_keys - new_keys)
    for k in sorted(old_keys & new_keys, key=int):
        o, n = old[k], new[k]
        for fld in ("type", "address", "label"):
            if o.get(fld) != n.get(fld):
                diff.changed.append(
                    RigChange(
                        chan=int(k), field=fld,
                        old=str(o.get(fld, "")), new=str(n.get(fld, "")),
                    )
                )
    return diff


# --------------------------------------------------------------------- persistence


def snapshot_path(base_dir: Path, host: str, port: int) -> Path:
    """One snapshot file per console endpoint, so different venues don't
    diff against each other."""
    safe_host = host.replace(":", "_").replace("/", "_")
    return base_dir / f"rig_snapshot_{safe_host}_{port}.json"


def load_snapshot(path: Path) -> tuple[RigFingerprint, str] | None:
    """Returns (fingerprint, saved_at ISO timestamp), or None when no
    snapshot exists / it is unreadable (treated as a first load)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    fp = data.get("fingerprint")
    if not isinstance(fp, dict):
        return None
    return fp, str(data.get("saved_at", "unknown"))


def save_snapshot(path: Path, fingerprint: RigFingerprint, *, source: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "version": SNAPSHOT_VERSION,
                "saved_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
                "source": source,
                "fingerprint": fingerprint,
            },
            indent=1,
        ),
        encoding="utf-8",
    )


# --------------------------------------------------------------------- integration analysis


def unmapped_channels(show: Show, area_map: AreaMap | None) -> list[int]:
    """Channels that belong to NO area — area-based looks ('sunset in E3')
    will never include them. The canonical symptom of a freshly hung
    instrument that hasn't been integrated."""
    if area_map is None:
        return [c.num for c in show.channels]
    mapped: set[int] = set()
    for area in area_map.areas:
        mapped.update(area.channels)
        for gnum in area.groups:
            grp = show.group(gnum)
            if grp is not None:
                mapped.update(grp.channels)
    return sorted(c.num for c in show.channels if c.num not in mapped)


def impact_notes(show: Show, added: list[int]) -> list[str]:
    """What a NEW fixture means for existing work:
    - it is dark in every cue recorded before it existed (checkable when the
      show carries cue levels, i.e. an ASCII load);
    - a new fixture of an EXISTING type inherits by-type palettes
      automatically (verified Eos behavior) — worth saying out loud."""
    notes: list[str] = []
    if not added:
        return notes
    if show.cues:
        total = len(show.cues)
        for chan in added:
            appearing = sum(
                1 for cue in show.cues if any(lv.chan == chan for lv in cue.levels)
            )
            if appearing == 0:
                notes.append(
                    f"chan {chan} appears in 0 of {total} existing cues — it is "
                    f"DARK in every look recorded before it; revisit cues that "
                    f"should include it"
                )
    else:
        notes.append(
            f"new channel(s) {_fmt_chans(added)} are dark in every cue recorded "
            f"before them (cue contents aren't readable from a live load — an "
            f"ASCII export would say exactly which cues)"
        )
    # by-type palette inheritance
    types: dict[int, str] = {}
    for c in show.channels:
        if c.primary is not None:
            types[c.num] = f"{c.primary.manufacturer} {c.primary.model}".strip()
    for chan in added:
        new_type = types.get(chan, "")
        if not new_type:
            continue
        same_type = [n for n, t in types.items() if t == new_type and n != chan]
        if not same_type:
            continue
        inheriting = [
            f"{p.kind} {p.num:g} '{p.label}'"
            for p in show.palettes
            if any(n in p.channels for n in same_type)
        ]
        if inheriting:
            notes.append(
                f"chan {chan} is the same type as {_fmt_chans(same_type)} "
                f"({new_type}) — by-type palettes recorded on those will drive "
                f"it automatically: {', '.join(inheriting[:4])}"
            )
    return notes


def address_conflicts(
    show: Show, address: int, n_channels: int
) -> dict:
    """Sanity data for patching at `address`: which existing parts sit AT the
    requested address (a hard conflict) or within a margin after it (likely
    inside the new fixtures' footprint — footprints aren't knowable live, so
    this is a warning, not a verdict), plus the highest address in use as a
    'patch comfortably above this' hint. Double-patching an address is LEGAL
    on Eos and sometimes intentional — callers warn, never block."""
    margin = max(8, n_channels * 8)  # coarse: assume ~8 addresses per fixture
    exact: list[str] = []
    nearby: list[str] = []
    highest = 0
    for chan in show.channels:
        for part in chan.parts:
            if part.address <= 0:
                continue
            highest = max(highest, part.address)
            if part.address == address:
                exact.append(f"chan {chan.num} ({part.manufacturer} {part.model})".strip())
            elif address < part.address < address + margin:
                nearby.append(
                    f"chan {chan.num} @ {part.address} ({part.manufacturer} {part.model})".strip()
                )
    return {
        "exact": exact,
        "nearby": nearby,
        "highest_in_use": highest,
    }


__all__ = [
    "RigChange",
    "RigDiff",
    "RigFingerprint",
    "address_conflicts",
    "diff_fingerprints",
    "impact_notes",
    "load_snapshot",
    "rig_fingerprint",
    "save_snapshot",
    "snapshot_path",
    "unmapped_channels",
]
