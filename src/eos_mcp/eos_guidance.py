"""Venue guidance — a theater's own "house rules" file (task #9).

Theaters vary beyond anything generic skills can encode. This module
manages a small per-venue markdown file (outside the repo, next to the
other venue files under ~/.eos-mcp) holding OPERATIONAL facts and
constraints the theater owner wants every session to honor — e.g. "subs
1-3 are the house-lights presets, never overwrite them". The skills are
instructed to PRIORITIZE these rules over their built-in generalities
whenever the two conflict.

Scope guard (the owner's facts-not-design ruling): guidance carries
operational facts/constraints only — never standing creative selections
("always include the strips in washes" is a per-look design choice that
stays with the designer). The file header states this for anyone editing
by hand; the skill enforces it conversationally.

Pure file operations here — no OSC, no console. Rules are one dated
bullet per line so conversational removal ("forget the rule about the
subs") can match and delete individual lines.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

HEADER = """\
# Venue guidance — this theater's house rules

<!-- Written conversationally (update_venue_guidance) or by hand.
     The eos skills PRIORITIZE these rules over their built-in
     generalities whenever the two conflict.
     OPERATIONAL facts and constraints only — never standing creative
     choices (what participates in a look stays a per-look decision
     with the designer).
     One rule per line, as a dated bullet. -->
"""


def read_guidance(path: Path) -> str | None:
    """The file's full text, or None when no guidance exists yet."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def rules(path: Path) -> list[str]:
    """Just the rule bullets (without the leading '- ')."""
    text = read_guidance(path)
    if text is None:
        return []
    return [
        line[2:].strip()
        for line in text.splitlines()
        if line.startswith("- ")
    ]


def add_rule(path: Path, text: str, *, today: date | None = None) -> str:
    """Append one rule as a dated bullet, creating the file (with its
    self-describing header) on first use. Returns the new full text."""
    text = " ".join(text.split())  # collapse whitespace/newlines: one line
    if not text:
        raise ValueError("empty rule")
    existing = read_guidance(path)
    if existing is None:
        existing = HEADER
        path.parent.mkdir(parents=True, exist_ok=True)
    if not existing.endswith("\n"):
        existing += "\n"
    stamp = (today or date.today()).isoformat()
    new = f"{existing}- ({stamp}) {text}\n"
    path.write_text(new, encoding="utf-8")
    return new


def remove_rules(path: Path, containing: str) -> tuple[str | None, int]:
    """Remove every rule bullet whose text contains `containing`
    (case-insensitive). Non-bullet lines (header, comments) are never
    touched. Returns (new_text_or_None_if_no_file, removed_count)."""
    needle = containing.strip().lower()
    if not needle:
        raise ValueError("empty match text")
    text = read_guidance(path)
    if text is None:
        return None, 0
    kept: list[str] = []
    removed = 0
    for line in text.splitlines():
        if line.startswith("- ") and needle in line.lower():
            removed += 1
            continue
        kept.append(line)
    new = "\n".join(kept) + ("\n" if text.endswith("\n") else "")
    if removed:
        path.write_text(new, encoding="utf-8")
    return new, removed


__all__ = ["HEADER", "add_rule", "read_guidance", "remove_rules", "rules"]
