"""Patch fixtures over OSC.

The project long assumed fixture-type assignment was UI-only (which drove the
custom-fixture ASCII-import workaround). It isn't — verified live on Eos
3.3.8: in the **Patch display**, the command line `Chan <sel> Type
<Manufacturer> <Model> #` assigns a real fixture personality (params, color
model, focus — not a generic dimmer). Two gotchas that hid this before:

* You must be IN the Patch display (`/eos/key/patch` ×2); `Type` errors in Live.
* Multi-word manufacturer/model names must use **underscores**, not spaces
  ("Mac Aura" fails; "Mac_Aura_Standard" works). A name that doesn't match the
  library fails silently (the channel stays unpatched), so callers must read
  the patch back to confirm.

Pure command builders here; the async navigation + readback live in the MCP
tool.
"""

from __future__ import annotations

from .eos_cmd import sanitize_label
from .eos_fixture import format_channel_selection


def _libname(name: str) -> str:
    """Join a manufacturer/model name with underscores (Eos command-line needs
    multi-word library names underscore-joined)."""
    return "_".join(name.split())


def patch_type_command(channels: list[int], manufacturer: str, model: str) -> str:
    """`Chan <sel> Type <Manufacturer> <Model> #` — assign a fixture type.
    Must be issued in the Patch display."""
    if not manufacturer.strip() or not model.strip():
        raise ValueError("manufacturer and model are required")
    sel = format_channel_selection(channels)
    return f"{sel} Type {_libname(manufacturer)} {_libname(model)} #"


def patch_address_command(channels: list[int], address: int) -> str:
    """`Chan <sel> At <address> #` — set the (starting) DMX address. For a
    channel range Eos auto-offsets each fixture's footprint."""
    return f"{format_channel_selection(channels)} At {int(address)} #"


def patch_label_command(channels: list[int], label: str) -> str:
    return f"{format_channel_selection(channels)} Label {sanitize_label(label)} #"


def unpatch_command(channels: list[int]) -> str:
    """`Chan <sel> Unpatch # #` — clear the patch (type, address, label)."""
    return f"{format_channel_selection(channels)} Unpatch # #"


__all__ = [
    "patch_address_command",
    "patch_label_command",
    "patch_type_command",
    "unpatch_command",
]
