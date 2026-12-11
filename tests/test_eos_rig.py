"""Unit tests for eos_rig: fingerprints, diffs, snapshots, integration
analysis (Phase 15, offline rig-evolution model)."""

from __future__ import annotations

from pathlib import Path

from eos_mcp import eos_rig
from eos_mcp.eos_show import Channel, Cue, CueLevel, Group, Palette, PatchPart, Show
from eos_mcp.eos_spatial import Area, AreaMap


def _chan(num: int, *, manuf: str = "Generic", model: str = "Dimmer",
          address: int = 0, label: str = "", parts: int = 1) -> Channel:
    return Channel(
        num=num,
        label=label,
        parts=[
            PatchPart(chan=num, part=i + 1, uid=f"u{num}-{i}", manufacturer=manuf,
                      model=model, address=address + i, label=label)
            for i in range(parts)
        ],
    )


def _show(*channels: Channel, **kw) -> Show:
    return Show(channels=list(channels), **kw)


# --------------------------------------------------------------------- fingerprint + diff


def test_fingerprint_captures_identity() -> None:
    show = _show(_chan(10, manuf="Martin", model="Mac Aura", address=201, label="Aura 1"))
    fp = eos_rig.rig_fingerprint(show)
    assert fp == {
        "10": {"type": "Martin Mac Aura", "address": 201, "label": "Aura 1", "parts": 1}
    }


def test_diff_added_removed() -> None:
    old = eos_rig.rig_fingerprint(_show(_chan(1), _chan(2)))
    new = eos_rig.rig_fingerprint(_show(_chan(2), _chan(24), _chan(25)))
    diff = eos_rig.diff_fingerprints(old, new)
    assert diff.added == [24, 25]
    assert diff.removed == [1]
    assert not diff.changed
    assert any("ADDED" in s and "24, 25" in s for s in diff.summary())


def test_diff_retype_readdress_relabel() -> None:
    old = eos_rig.rig_fingerprint(_show(_chan(7, manuf="Generic", model="Dimmer", address=7)))
    new = eos_rig.rig_fingerprint(
        _show(_chan(7, manuf="Martin", model="Mac Aura", address=301, label="New"))
    )
    diff = eos_rig.diff_fingerprints(old, new)
    fields = {c.field for c in diff.changed}
    assert fields == {"type", "address", "label"}
    assert not diff.added and not diff.removed


def test_diff_empty_when_identical() -> None:
    fp = eos_rig.rig_fingerprint(_show(_chan(1), _chan(2)))
    assert eos_rig.diff_fingerprints(fp, fp).empty


# --------------------------------------------------------------------- snapshot persistence


def test_snapshot_round_trip(tmp_path: Path) -> None:
    fp = eos_rig.rig_fingerprint(_show(_chan(5, address=101)))
    p = eos_rig.snapshot_path(tmp_path, "127.0.0.1", 9000)
    eos_rig.save_snapshot(p, fp, source="live")
    loaded = eos_rig.load_snapshot(p)
    assert loaded is not None
    loaded_fp, saved_at = loaded
    assert loaded_fp == fp
    assert saved_at  # ISO timestamp present


def test_snapshot_missing_or_corrupt_is_first_load(tmp_path: Path) -> None:
    assert eos_rig.load_snapshot(tmp_path / "nope.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert eos_rig.load_snapshot(bad) is None


def test_snapshot_path_per_endpoint(tmp_path: Path) -> None:
    a = eos_rig.snapshot_path(tmp_path, "10.0.1.50", 9000)
    b = eos_rig.snapshot_path(tmp_path, "127.0.0.1", 9000)
    assert a != b  # different venues never diff against each other


# --------------------------------------------------------------------- unmapped channels


def test_unmapped_channels_direct_and_via_group() -> None:
    show = Show(
        channels=[_chan(1), _chan(2), _chan(24)],
        groups=[Group(num=5, uid="g", channels=[2])],
    )
    amap = AreaMap(areas=[Area(name="DSC", channels=[1], groups=[5])])
    # 1 mapped directly, 2 via group 5; 24 is the freshly hung orphan
    assert eos_rig.unmapped_channels(show, amap) == [24]


def test_unmapped_channels_no_map_means_all() -> None:
    show = _show(_chan(1), _chan(2))
    assert eos_rig.unmapped_channels(show, None) == [1, 2]


# --------------------------------------------------------------------- impact notes


def test_impact_notes_dark_in_existing_cues() -> None:
    show = Show(
        channels=[_chan(1), _chan(24)],
        cues=[
            Cue(num=1, levels=[CueLevel(chan=1, level=100)]),
            Cue(num=2, levels=[CueLevel(chan=1, level=50)]),
        ],
    )
    notes = eos_rig.impact_notes(show, [24])
    assert any("0 of 2" in n and "DARK" in n for n in notes)


def test_impact_notes_by_type_palette_inheritance() -> None:
    show = Show(
        channels=[
            _chan(10, manuf="Martin", model="Mac Aura"),
            _chan(11, manuf="Martin", model="Mac Aura"),
            _chan(24, manuf="Martin", model="Mac Aura"),  # the new one
        ],
        palettes=[Palette(kind="fp", num=1, label="DSC", channels=[10, 11])],
    )
    notes = eos_rig.impact_notes(show, [24])
    assert any("same type" in n and "fp 1 'DSC'" in n for n in notes)


def test_impact_notes_empty_without_additions() -> None:
    assert eos_rig.impact_notes(_show(_chan(1)), []) == []


# --------------------------------------------------------------------- address conflicts


def test_address_conflicts_exact_and_nearby() -> None:
    show = _show(
        _chan(10, manuf="Martin", model="Mac Aura", address=201),
        _chan(21, manuf="ETC", model="Strip", address=205),
        _chan(1, address=1),
    )
    conf = eos_rig.address_conflicts(show, 201, 1)
    assert any("chan 10" in e for e in conf["exact"])
    assert any("chan 21" in n for n in conf["nearby"])
    assert conf["highest_in_use"] == 205


def test_address_conflicts_clear_address() -> None:
    show = _show(_chan(10, address=201))
    conf = eos_rig.address_conflicts(show, 500, 2)
    assert conf["exact"] == [] and conf["nearby"] == []
    assert conf["highest_in_use"] == 201
