"""Decimal (sub-)group loading — task #5 of the 2026-08-01 live-test backlog.

Consoles use decimal group numbers (97.1, 97.31, ...) as sub-selections of
a parent group; they are real command-line targets and the GET index
enumeration serves them with the decimal in the reply address (verified
live — scripts/probe_decimal_groups.py). The loader used to drop every one
of them (_GROUP_ADDR matched integers only).

The fixture `tests/fixtures/decimal_groups_capture.json` is the probe's
VERBATIM capture from Nomad (rule 5: fixtures are captured, not crafted):
the bundled test rig's 4 integer groups plus scratch groups 97 / 97.1 /
97.21 / 97.31, via index enumeration AND direct-by-number gets.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pythonosc.osc_message_builder import build_msg

from eos_mcp.eos_ascii import parse_ascii
from eos_mcp.eos_show import Show, ShowLoader, parse_group_messages
from eos_mcp.eos_spatial import Area, AreaMap, resolve_area

from ._fake_eos_server import FakeEosServer

FIXTURE = Path(__file__).parent / "fixtures" / "decimal_groups_capture.json"


def _captured():
    recs = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [build_msg(r["address"], r["params"]) for r in recs]


# ------------------------------------------------------------------ parser


def test_captured_enumeration_parses_all_eight_groups():
    groups = parse_group_messages(_captured())
    by_num = {g.num: g for g in groups}
    assert set(by_num) == {1, 5, 6, 9, 97, 97.1, 97.21, 97.31}


def test_decimal_group_channels_and_labels_from_capture():
    by_num = {g.num: g for g in parse_group_messages(_captured())}
    assert by_num[97].channels == [1, 2]        # '1-2' range string
    assert by_num[97.1].channels == [1]         # bare int arg
    assert by_num[97.21].channels == [2]
    assert by_num[97.31].channels == [1, 2, 3]  # '1-3' range string
    assert by_num[97.31].label == "Probe_Third"
    # integer groups unaffected by the widened parse
    assert by_num[1].label == "Conventionals"
    assert by_num[1].channels == [1, 2, 3, 4]


def test_show_group_lookup_accepts_decimals():
    show = Show(groups=parse_group_messages(_captured()))
    assert show.group(97.31) is not None
    assert show.group(97.31).channels == [1, 2, 3]
    assert show.group(97) is not None           # int lookup still works
    assert show.group(42.5) is None


# ------------------------------------------------------------------ spatial


def test_area_map_can_reference_decimal_groups():
    show = Show(groups=parse_group_messages(_captured()))
    amap = AreaMap(
        areas=[Area(name="Band C", groups=[97.31]),
               Area(name="Front", groups=[1])]
    )
    assert resolve_area("Band C", area_map=amap, show=show).channels == [1, 2, 3]
    assert resolve_area("Front", area_map=amap, show=show).channels == [1, 2, 3, 4]


# ------------------------------------------------------------------ ascii


def test_ascii_group_records_accept_decimal_numbers():
    asc = (
        "Ident 3:0\n"
        "\n"
        "$Group 97.31\n"
        "   Text Probe Third\n"
        "   $$ChanList      1     2     3\n"
        "\n"
        "EndData\n"
    )
    show = parse_ascii(asc)
    g = show.group(97.31)
    assert g is not None
    assert g.channels == [1, 2, 3]


def test_ascii_integer_and_decimal_sibling_groups_stay_distinct():
    """97 and 97.1 are different groups — neither may absorb the other.

    Collision case from PR #27 (the same fix found independently by
    wesbedsworth): the old int() path truncated the decimal, colliding a
    sub-group onto its parent.
    """
    asc = (
        "Ident 3:0\n"
        "\n"
        "$Group 97\n"
        "   Text Parent\n"
        "   $$ChanList      1     2     3     4\n"
        "$Group 97.1\n"
        "   Text Sub A\n"
        "   $$ChanList      1\n"
        "\n"
        "EndData\n"
    )
    show = parse_ascii(asc)
    assert [g.num for g in show.groups] == [97.0, 97.1]
    assert show.group(97).channels == [1, 2, 3, 4]
    assert show.group(97.1).channels == [1]
    assert show.group(97.1).label == "Sub A"


# ------------------------------------------------------------------ loader (functional)


@pytest.mark.asyncio
async def test_show_loader_returns_decimal_groups():
    recs = json.loads(FIXTURE.read_text(encoding="utf-8"))
    count = next(r for r in recs if r["address"] == "/eos/out/get/group/count")
    # the per-index enumeration chunks, in captured order (2 per group)
    chunks = [
        r for r in recs
        if r["address"] != "/eos/out/get/group/count"
    ][: 2 * count["params"][0]]

    async with FakeEosServer() as fake:
        fake.on_ping_echo()
        fake.on(
            "/eos/get/group/count",
            lambda _m: [("/eos/out/get/group/count", count["params"][0])],
        )

        def on_index(msg):
            i = msg.params[0]
            return [
                (r["address"], r["params"]) for r in chunks[2 * i : 2 * i + 2]
            ]

        fake.on("/eos/get/group/index", on_index)

        from eos_mcp.eos_osc import EosClient

        client = EosClient("127.0.0.1", port=fake.port, mode="1.0")
        await client.connect()
        try:
            groups = await ShowLoader(client).load_groups()
        finally:
            await client.close()

    assert {g.num for g in groups} == {1, 5, 6, 9, 97, 97.1, 97.21, 97.31}
    by_num = {g.num: g for g in groups}
    assert by_num[97.21].channels == [2]
    assert by_num[97.31].label == "Probe_Third"
