"""Unit tests for palette parsing (eos_show) and the spatial resolver
chain (eos_spatial.resolve_area + palette inference)."""

from __future__ import annotations

import pytest
from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import build_msg

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import (
    Channel,
    Palette,
    PatchPart,
    Show,
    ShowLoader,
    parse_palette_messages,
)
from eos_mcp.eos_spatial import (
    Area,
    AreaMap,
    _palette_matches,
    infer_area_from_palettes,
    resolve_area,
)

from ._fake_eos_server import FakeEosServer

# Only the loader test is async (pytest-asyncio mode=auto handles it); the
# parser/resolver tests are plain sync tests, so no module-level mark.


# --------------------------------------------------------------------- builders


def fp_base(num: float, *, uid: str = "p1", label: str = "", absolute: bool = True) -> OscMessage:
    return build_msg(
        f"/eos/out/get/fp/{num:g}/list/0/3",
        [0, uid, label, absolute, False],
    )


def fp_channels(num: float, *, uid: str = "p1", channels=()) -> OscMessage:
    return build_msg(
        f"/eos/out/get/fp/{num:g}/channels/list/1/3",
        [0, uid, *channels],
    )


def fp_bytype(num: float, *, uid: str = "p1", channels=()) -> OscMessage:
    return build_msg(
        f"/eos/out/get/fp/{num:g}/byType/list/2/3",
        [0, uid, *channels],
    )


# --------------------------------------------------------------------- palette parser


def test_parse_palette_basic() -> None:
    msgs = [
        fp_base(1, label="DSC Wash"),
        fp_channels(1, channels=[5, 10]),
        fp_bytype(1, channels=[]),
    ]
    pals = parse_palette_messages(msgs)
    assert len(pals) == 1
    p = pals[0]
    assert p.kind == "fp"
    assert p.num == 1.0
    assert p.label == "DSC Wash"
    assert p.absolute is True
    assert p.channels == [5, 10]


def test_parse_palette_unions_channels_and_bytype() -> None:
    msgs = [
        fp_base(2, label="X"),
        fp_channels(2, channels=[1, 2]),
        fp_bytype(2, channels=[2, 3]),
    ]
    p = parse_palette_messages(msgs)[0]
    assert p.channels == [1, 2, 3]


def test_parse_palette_range_strings() -> None:
    msgs = [
        fp_base(3, label="Run"),
        fp_channels(3, channels=["1-4", 10]),
    ]
    p = parse_palette_messages(msgs)[0]
    assert p.channels == [1, 2, 3, 4, 10]


def test_parse_palette_gt_range() -> None:
    msgs = [
        fp_base(4, label="GtRange"),
        fp_channels(4, channels=["5>8"]),
    ]
    p = parse_palette_messages(msgs)[0]
    assert p.channels == [5, 6, 7, 8]


def test_parse_palette_fractional_number() -> None:
    msgs = [fp_base(1.5, label="Half")]
    p = parse_palette_messages(msgs)[0]
    assert p.num == 1.5


def test_parse_palette_missing_uid_dropped() -> None:
    msgs = [build_msg("/eos/out/get/fp/9/list/0/3", [0, "", "Nope", True, False])]
    assert parse_palette_messages(msgs) == []


# --------------------------------------------------------------------- loader


async def test_load_palettes_via_loader(fake_server: FakeEosServer) -> None:
    fake_server.on("/eos/get/fp/count", lambda _m: [("/eos/out/get/fp/count", 1)])
    fake_server.on(
        "/eos/get/fp/index",
        lambda _m: [
            ("/eos/out/get/fp/1/list/0/3", [0, "u", "DSC Wash", True, False]),
            ("/eos/out/get/fp/1/channels/list/1/3", [0, "u", 5, 10]),
            ("/eos/out/get/fp/1/byType/list/2/3", [0, "u"]),
        ],
    )
    # other kinds report 0
    for kind in ("ip", "cp", "bp"):
        fake_server.on(
            f"/eos/get/{kind}/count",
            lambda _m, k=kind: [(f"/eos/out/get/{k}/count", 0)],
        )

    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        pals = await loader.load_palettes()

    assert len(pals) == 1
    assert pals[0].label == "DSC Wash"
    assert pals[0].channels == [5, 10]


# --------------------------------------------------------------------- _palette_matches


@pytest.mark.parametrize(
    "query,label,expected",
    [
        ("DSC", "DSC Wash", True),
        ("dsc", "DSC wash", True),
        ("DSC", "Downstage Center", False),  # no token "dsc"
        ("downstage center", "Downstage Center Front", True),
        ("E3", "E3", True),
        ("E3", "Area E3 Front", True),
        ("E3", "E33", False),  # token must match whole
        ("warm", "DSC Wash", False),
        ("", "DSC", False),
        ("DSC", "", False),
    ],
)
def test_palette_matches(query: str, label: str, expected: bool) -> None:
    assert _palette_matches(query, label) is expected


# --------------------------------------------------------------------- inference


def _show_with_palettes() -> Show:
    return Show(
        channels=[Channel(num=n, parts=[PatchPart(chan=n, uid=str(n))]) for n in (1, 5, 10)],
        palettes=[
            Palette(kind="fp", num=1, label="DSC Wash", channels=[5]),
            Palette(kind="fp", num=2, label="USR Backlight", channels=[10]),
            Palette(kind="ip", num=1, label="DSC", channels=[1, 5]),
        ],
    )


def test_infer_prefers_focus_over_intensity() -> None:
    # "DSC" matches both fp "DSC Wash" and ip "DSC"; fp wins by priority.
    r = infer_area_from_palettes("DSC", _show_with_palettes())
    assert r.found
    assert r.palette_kind == "fp"
    assert r.matched == "DSC Wash"
    assert r.channels == [5]


def test_infer_no_match() -> None:
    r = infer_area_from_palettes("nowhere", _show_with_palettes())
    assert not r.found
    assert r.channels == []


def test_infer_priority_override() -> None:
    r = infer_area_from_palettes(
        "DSC", _show_with_palettes(), priority=("ip", "fp")
    )
    assert r.palette_kind == "ip"
    assert r.channels == [1, 5]


# --------------------------------------------------------------------- resolve_area chain


def test_resolve_prefers_yaml() -> None:
    amap = AreaMap(areas=[Area(name="DSC", channels=[99])])
    show = _show_with_palettes()
    r = resolve_area("DSC", area_map=amap, show=show)
    assert r.source == "yaml"
    assert r.channels == [99]  # YAML wins over palette


def test_resolve_falls_back_to_palette() -> None:
    amap = AreaMap(areas=[Area(name="DSL", channels=[1])])
    show = _show_with_palettes()
    # "USR Backlight" palette matches "USR Backlight" but not "USR" token alone
    r = resolve_area("USR Backlight", area_map=amap, show=show)
    assert r.source == "palette"
    assert r.channels == [10]


def test_resolve_none() -> None:
    amap = AreaMap(areas=[Area(name="DSL", channels=[1])])
    show = _show_with_palettes()
    r = resolve_area("ZZZ", area_map=amap, show=show)
    assert r.source == "none"
    assert not r.found


def test_resolve_no_map_uses_palettes() -> None:
    show = _show_with_palettes()
    r = resolve_area("DSC", show=show)
    assert r.source == "palette"
    assert r.palette_kind == "fp"
