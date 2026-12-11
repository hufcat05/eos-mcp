"""Stage spatial model: named areas → channels.

An *area map* is a user-authored YAML/JSON file that names regions of the
stage ("DSL", "DSC", "E3", ...) and lists which channels and groups light
each one. It is the authoritative source for spatial language: when the
designer says "warm wash in E3", the area map says which channels E3 means.

Resolution priority across the project (see `resolve_area`):

    user YAML  >  Augment3D XYZ hit-test (stretch goal)  >  palette-name
    inference

The YAML layer (Phase 4) and the palette-name inference layer (Phase 5)
are both implemented. The Augment3D XYZ hit-test in the middle is a
stretch goal — areas may carry an optional `polygon` / `bbox` in
normalized stage coordinates that the hit-test would use, but they're
stored and unused for now. Channel/group membership and palette labels
drive resolution today.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, Field, field_validator

if TYPE_CHECKING:
    from .eos_show import Show


PLAN_EDGES = ("top", "bottom", "left", "right")
VENUE_FORMS = ("proscenium", "thrust", "round")


class Vantage(BaseModel):
    """A named viewing position for anchoring directional language
    ("from the booth", "from house center"). `looks_toward` names the plan
    edge the viewer faces, so "left"/"right" spoken from this vantage can
    be mapped onto plan axes."""

    name: str
    looks_toward: str = ""  # one of PLAN_EDGES, or "" if only named

    @field_validator("looks_toward")
    @classmethod
    def _edge_valid(cls, v: str) -> str:
        if v and v not in PLAN_EDGES:
            raise ValueError(
                f"looks_toward must be one of {PLAN_EDGES} (or empty), got {v!r}"
            )
        return v


class ContextRule(BaseModel):
    """One named programming context's inclusion rule over area tags.

    Precedence when deciding whether an area participates in BROAD
    (implicit) selections under this context:
      include_all=True  -> everything participates.
      include_tags      -> ONLY areas carrying at least one of these tags
                           (plus untagged areas if include_untagged).
      exclude_tags      -> everything EXCEPT areas carrying one of these.
    Explicitly NAMING an area always wins over any rule — context rules
    guard implicit inclusion only.
    """

    include_all: bool = False
    include_tags: list[str] = Field(default_factory=list)
    exclude_tags: list[str] = Field(default_factory=list)
    include_untagged: bool = True

    def includes(self, tags: list[str]) -> tuple[bool, str]:
        """(included?, plain-language reason)."""
        tset = set(tags)
        if self.include_all:
            return True, "context includes everything"
        if self.include_tags:
            hit = tset & set(self.include_tags)
            if hit:
                return True, f"tagged {sorted(hit)}"
            if not tset and self.include_untagged:
                return True, "untagged (untagged areas participate)"
            return False, (
                f"not tagged any of {self.include_tags}"
                + ("" if tset or self.include_untagged else " and untagged areas are excluded")
            )
        hit = tset & set(self.exclude_tags)
        if hit:
            return False, f"tagged {sorted(hit)} (excluded in this context)"
        return True, "not excluded by this context"


class VenueConfig(BaseModel):
    """The venue's spatial frame — the facts that make directional language
    meaningful. Owner directive: spatial design stays venue-agnostic;
    everything here is per-venue DATA, declared in the map file.

    Without a declared frame, "left to right" / "downstage" presume a
    single audience axis that only a proscenium has — in the round or
    thrust they are undefined. `form` says which world we're in;
    `orientation` is the plain-language anchor (e.g. "top of plan = the
    north wall, as drawn on the venue's magic sheet"); `plan_edges` maps
    each edge of the normalized geometry frame (the same frame area
    bbox/polygon coordinates live in: x 0=left..1=right, y 0=top..1=bottom
    as drawn) to what physically lies that way, which is what lets a sweep
    "toward the north wall" become an axis ordering; `vantages` name the
    viewpoints "left"/"right" may be spoken from.
    """

    form: str = ""  # one of VENUE_FORMS, or "" if undeclared
    orientation: str = ""  # plain-language plan anchor
    plan_edges: dict[str, str] = Field(default_factory=dict)  # edge -> what's there
    vantages: list[Vantage] = Field(default_factory=list)
    # Named programming contexts (venue-chosen names: show / preshow /
    # intermission / ...) scoping which tagged areas participate in BROAD
    # selections. Empty = no scoping, behavior unchanged.
    contexts: dict[str, ContextRule] = Field(default_factory=dict)
    default_context: str = ""

    @field_validator("default_context")
    @classmethod
    def _default_named(cls, v: str, info) -> str:  # type: ignore[no-untyped-def]
        ctxs = info.data.get("contexts") or {}
        if v and ctxs and v not in ctxs:
            raise ValueError(
                f"default_context {v!r} is not a declared context "
                f"(have: {sorted(ctxs)})"
            )
        return v

    @field_validator("form")
    @classmethod
    def _form_valid(cls, v: str) -> str:
        v = v.strip().lower()
        if v and v not in VENUE_FORMS:
            raise ValueError(
                f"form must be one of {VENUE_FORMS} (or empty), got {v!r}"
            )
        return v

    @field_validator("plan_edges")
    @classmethod
    def _edges_valid(cls, v: dict[str, str]) -> dict[str, str]:
        bad = [k for k in v if k not in PLAN_EDGES]
        if bad:
            raise ValueError(f"plan_edges keys must be from {PLAN_EDGES}, got {bad}")
        return v

    def summary(self) -> str:
        """One plain-language line for tools/skills to relay."""
        bits: list[str] = []
        if self.form:
            bits.append(
                {"round": "in the round", "thrust": "thrust",
                 "proscenium": "proscenium"}[self.form]
            )
        if self.orientation:
            bits.append(self.orientation)
        edges = ", ".join(f"{k} of plan = {v}" for k, v in self.plan_edges.items())
        if edges:
            bits.append(edges)
        return "; ".join(bits)


class Area(BaseModel):
    """One named stage region and the channels/groups that light it."""

    name: str
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    channels: list[int] = Field(default_factory=list)
    # group numbers may be fractional (decimal sub-groups, e.g. 97.31)
    groups: list[float] = Field(default_factory=list)
    # Free-vocabulary role tags, VENUE-chosen words ("performance",
    # "house", "architectural", ...). Elicited during onboarding, never
    # demanded of sheet authors. Programming contexts scope broad
    # selections over these; untagged areas participate by default.
    tags: list[str] = Field(default_factory=list)
    # Optional geometry for the deferred Augment3D hit-test (normalized
    # stage coords). Stored, not used, in Phase 4.
    bbox: list[float] | None = None  # [min_x, min_y, max_x, max_y]
    polygon: list[list[float]] | None = None  # [[x, y], ...]
    # Where the geometry came from — the honesty marker for the spatial-
    # knowledge ladder: "magic_sheet" | "augment3d" | "described" | "".
    # Coarse verbal placement ("described") is real but approximate; the
    # skill must present orderings built on it as such, and a later
    # magic-sheet import upgrades it without touching tags/aliases.
    geometry_source: str = ""

    @field_validator("name")
    @classmethod
    def _name_nonempty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("area name must be non-empty")
        return v.strip()

    def matches(self, query: str) -> bool:
        """True if `query` matches this area's name or any alias
        (case-insensitive, whitespace-trimmed)."""
        q = query.strip().lower()
        if self.name.strip().lower() == q:
            return True
        return any(a.strip().lower() == q for a in self.aliases)


class AreaMap(BaseModel):
    """A collection of named areas, loaded from YAML or JSON."""

    version: int = 1
    units: str = ""  # informational, e.g. "feet" / "meters"
    # The venue's spatial frame (form, orientation, plan edges, vantages).
    # Optional — maps without it stay valid; update_area_map preserves it.
    venue_config: VenueConfig | None = None
    areas: list[Area] = Field(default_factory=list)

    # ------------------------------------------------------------------ lookup

    def find(self, query: str) -> Area | None:
        """Find an area by name or alias (case-insensitive)."""
        for area in self.areas:
            if area.matches(query):
                return area
        return None

    def context_rule(self, context: str) -> ContextRule | None:
        vc = self.venue_config
        if vc is None or context not in vc.contexts:
            return None
        return vc.contexts[context]

    def area_in_context(self, area: Area, context: str) -> tuple[bool, str]:
        """Whether `area` participates in BROAD selections under `context`.

        (True, reason) when it participates. Unknown context or no
        declared contexts -> everything participates (no scoping).
        Explicit naming is NOT this method's business — callers must let
        a directly named area through regardless.
        """
        rule = self.context_rule(context)
        if rule is None:
            return True, "no context scoping declared"
        return rule.includes(area.tags)

    def area_names(self) -> list[str]:
        return [a.name for a in self.areas]

    def channels_in(self, query: str, show: Show | None = None) -> list[int]:
        """Return the sorted, de-duplicated set of channels in an area.

        Combines the area's explicit `channels` with the members of any
        referenced `groups`. Group expansion requires a `show` (the loaded
        patch/groups); without it, only explicit channels are returned and
        referenced groups are silently skipped.

        Raises KeyError if the area name/alias is unknown.
        """
        area = self.find(query)
        if area is None:
            raise KeyError(f"unknown area: {query!r}")
        chans: set[int] = set(area.channels)
        if area.groups and show is not None:
            for gnum in area.groups:
                grp = show.group(gnum)
                if grp is not None:
                    chans.update(grp.channels)
        return sorted(chans)

    def areas_for_channel(self, chan: int, show: Show | None = None) -> list[str]:
        """Return the names of all areas that include `chan` (directly or via
        a referenced group)."""
        out: list[str] = []
        for area in self.areas:
            members = set(area.channels)
            if area.groups and show is not None:
                for gnum in area.groups:
                    grp = show.group(gnum)
                    if grp is not None:
                        members.update(grp.channels)
            if chan in members:
                out.append(area.name)
        return out


# --------------------------------------------------------------------- loaders


def load_area_map(path: str | Path) -> AreaMap:
    """Load an area map from a YAML or JSON file (by extension; YAML parser
    handles JSON too, but we pick explicitly for clarity)."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"area map not found: {p}")
    text = p.read_text(encoding="utf-8")
    data = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    if data is None:
        data = {}
    return AreaMap.model_validate(data)


def parse_area_map(text: str, *, fmt: str = "yaml") -> AreaMap:
    """Parse an area map from a string (used by tests and inline tools)."""
    data = json.loads(text) if fmt == "json" else yaml.safe_load(text)
    if data is None:
        data = {}
    return AreaMap.model_validate(data)


# --------------------------------------------------------------------- resolver


# Default priority of palette kinds for name inference. Focus palettes are
# the natural spatial source (they're literally positions), then intensity,
# then color/beam.
DEFAULT_PALETTE_PRIORITY = ("fp", "ip", "cp", "bp")


@dataclass
class ResolveResult:
    """The outcome of resolving an area query to channels."""

    query: str
    channels: list[int] = field(default_factory=list)
    source: str = "none"  # "yaml" | "palette" | "none"
    matched: str = ""  # the area name or palette label that matched
    palette_kind: str = ""  # set when source == "palette"

    @property
    def found(self) -> bool:
        return self.source != "none"


def _tokens(label: str) -> set[str]:
    """Lowercase word tokens of a label, for token-level matching."""
    return {t for t in re.split(r"[\s_\-/]+", label.lower()) if t}


def _palette_matches(query: str, label: str) -> bool:
    """True if `query` plausibly names the area a palette stores.

    Matches when (case-insensitive): the whole label equals the query, OR
    the query is one of the label's word tokens, OR the query (as a token
    set) is a subset of the label's tokens. This catches "DSC" against
    "DSC Wash" and "downstage center" against "Downstage Center Front".
    """
    q = query.strip().lower()
    lab = label.strip().lower()
    if not q or not lab:
        return False
    if q == lab:
        return True
    qtoks = _tokens(query)
    ltoks = _tokens(label)
    if not qtoks:
        return False
    # single-token query must appear as a whole token in the label
    if len(qtoks) == 1:
        return next(iter(qtoks)) in ltoks
    # multi-token query: all query tokens present in label
    return qtoks.issubset(ltoks)


def infer_area_from_palettes(
    query: str,
    show: Show,
    *,
    priority: tuple[str, ...] = DEFAULT_PALETTE_PRIORITY,
) -> ResolveResult:
    """Search the show's palettes for one whose label names `query`,
    returning its channels. Searches palette kinds in `priority` order and
    returns the first match.
    """
    for kind in priority:
        for pal in show.palettes_of(kind):
            if pal.label and _palette_matches(query, pal.label):
                return ResolveResult(
                    query=query,
                    channels=list(pal.channels),
                    source="palette",
                    matched=pal.label,
                    palette_kind=kind,
                )
    return ResolveResult(query=query, source="none")


def resolve_area(
    query: str,
    *,
    area_map: AreaMap | None = None,
    show: Show | None = None,
    palette_priority: tuple[str, ...] = DEFAULT_PALETTE_PRIORITY,
) -> ResolveResult:
    """Resolve an area name/alias to channels using the project's priority
    order: user YAML area map first, then focus-palette name inference.

    (Augment3D XYZ hit-test would slot between these two; it's a stretch
    goal and not implemented.)
    """
    # 1) YAML area map (authoritative)
    if area_map is not None:
        area = area_map.find(query)
        if area is not None:
            return ResolveResult(
                query=query,
                channels=area_map.channels_in(query, show),
                source="yaml",
                matched=area.name,
            )
    # 2) palette-name inference
    if show is not None and show.palettes:
        result = infer_area_from_palettes(query, show, priority=palette_priority)
        if result.found:
            return result
    return ResolveResult(query=query, source="none")


__all__ = [
    "Area",
    "AreaMap",
    "ContextRule",
    "DEFAULT_PALETTE_PRIORITY",
    "PLAN_EDGES",
    "ResolveResult",
    "VENUE_FORMS",
    "Vantage",
    "VenueConfig",
    "infer_area_from_palettes",
    "load_area_map",
    "parse_area_map",
    "resolve_area",
]
