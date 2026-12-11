"""Unit tests for `eos_mcp.eos_show`: chunk parsers + ShowLoader."""

from __future__ import annotations

from collections.abc import Iterable

import pytest
from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import build_msg

from eos_mcp.eos_osc import EosClient
from eos_mcp.eos_show import (
    Channel,
    Group,
    PatchPart,
    ShowLoader,
    parse_group_messages,
    parse_patch_messages,
    parse_preset_messages,
)

from ._fake_eos_server import FakeEosServer

# --------------------------------------------------------------------- preset parser


def _preset_chunks(num, *, uid="up", label="Base", absolute=False, chans="10-12"):
    """The 4-chunk preset reply shape verified live on Nomad 3.3.8."""
    return [
        build_msg(f"/eos/out/get/preset/{num:g}/list/0/6",
                  [0, uid, label, absolute, False, 0]),
        build_msg(f"/eos/out/get/preset/{num:g}/channels/list/0/3", [0, uid, chans]),
        build_msg(f"/eos/out/get/preset/{num:g}/byType/list/0/2", [0, uid]),
        build_msg(f"/eos/out/get/preset/{num:g}/fx/list/0/2", [0, uid]),
    ]


def test_parse_preset_basic() -> None:
    presets = parse_preset_messages(_preset_chunks(6, label="Base Wash", chans="10-12"))
    assert len(presets) == 1
    p = presets[0]
    assert p.num == 6.0
    assert p.label == "Base Wash"
    assert p.channels == [10, 11, 12]
    assert p.absolute is False


def test_parse_preset_unions_channels_and_bytype() -> None:
    msgs = [
        build_msg("/eos/out/get/preset/3/list/0/6", [0, "u", "P3", False, False, 0]),
        build_msg("/eos/out/get/preset/3/channels/list/0/3", [0, "u", 5, "8-9"]),
        build_msg("/eos/out/get/preset/3/byType/list/0/3", [0, "u", 10]),
        build_msg("/eos/out/get/preset/3/fx/list/0/2", [0, "u"]),
    ]
    p = parse_preset_messages(msgs)[0]
    assert p.channels == [5, 8, 9, 10]


def test_parse_preset_missing_uid_dropped() -> None:
    msgs = [build_msg("/eos/out/get/preset/9/list/0/6", [0, "", "Nope", False, False, 0])]
    assert parse_preset_messages(msgs) == []


async def test_load_presets_via_loader(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/preset/count", lambda _m: [("/eos/out/get/preset/count", 1)]
    )
    fake_server.on(
        "/eos/get/preset/index",
        lambda _m: [
            ("/eos/out/get/preset/6/list/0/6", [0, "u6", "Base Wash", False, False, 0]),
            ("/eos/out/get/preset/6/channels/list/0/3", [0, "u6", "10-12"]),
            ("/eos/out/get/preset/6/byType/list/0/2", [0, "u6"]),
            ("/eos/out/get/preset/6/fx/list/0/2", [0, "u6"]),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        presets = await loader.load_presets()
    assert len(presets) == 1
    assert presets[0].label == "Base Wash"
    assert presets[0].channels == [10, 11, 12]


async def test_load_presets_count_timeout_warns(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        presets = await loader.load_presets()
    assert presets == []
    assert any("presets" in w for w in loader.warnings)

# pytest-asyncio mode=auto handles async tests; non-async parser tests
# remain plain pytest tests, so no module-level asyncio mark.


# --------------------------------------------------------------------- builders

# Each helper returns an `OscMessage` so we can pass them straight to the
# parsers under test. The field ordering matches the layout documented in
# `eos_mcp.eos_show._parse_base_chunk` etc.


def patch_base_msg(
    chan: int,
    part: int = 1,
    *,
    uid: str = "uid-test",
    label: str = "",
    manufacturer: str = "",
    model: str = "",
    address: int = 0,
    intensity_address: int = 0,
    current_level: int = 0,
    gel: str = "",
    text: list[str] | None = None,
    part_count: int = 1,
) -> OscMessage:
    text = text or [""] * 10
    args: list = [
        0,  # list-index echo
        uid,
        label,
        manufacturer,
        model,
        address,
        intensity_address,
        current_level,
        gel,
        *text[:10],
        part_count,
    ]
    return build_msg(f"/eos/out/get/patch/{chan}/{part}/list/0/4", args)


def patch_notes_msg(chan: int, part: int, *, uid: str = "uid-test", notes: str = "") -> OscMessage:
    return build_msg(
        f"/eos/out/get/patch/{chan}/{part}/notes/list/1/4",
        [0, uid, notes],
    )


def patch_position_msg(
    chan: int,
    part: int,
    *,
    uid: str = "uid-test",
    x: float = 0.0,
    y: float = 0.0,
    z: float = 0.0,
    rx: float = 0.0,
    ry: float = 0.0,
    rz: float = 0.0,
    fpe_set: int = 0,
) -> OscMessage:
    return build_msg(
        f"/eos/out/get/patch/{chan}/{part}/augment3d/position/list/2/4",
        [0, uid, x, y, z, rx, ry, rz, fpe_set],
    )


def group_base_msg(num: int, *, uid: str = "g-uid", label: str = "") -> OscMessage:
    return build_msg(f"/eos/out/get/group/{num}/list/0/2", [0, uid, label])


def group_channels_msg(num: int, *, uid: str = "g-uid", channels: Iterable = ()) -> OscMessage:
    return build_msg(
        f"/eos/out/get/group/{num}/channels/list/1/2",
        [0, uid, *channels],
    )


# --------------------------------------------------------------------- patch parser


def test_parse_patch_single_part_with_all_chunks() -> None:
    msgs = [
        patch_base_msg(
            5,
            1,
            uid="abc-123",
            label="Lustr DSC",
            manufacturer="ETC",
            model="Source Four LED Lustr",
            address=101,
            intensity_address=101,
            gel="R26",
            part_count=1,
        ),
        patch_notes_msg(5, 1, uid="abc-123", notes="downstage wash"),
        patch_position_msg(5, 1, uid="abc-123", x=1.5, y=2.0, z=8.0, rz=45.0, fpe_set=1),
    ]
    channels = parse_patch_messages(msgs)
    assert len(channels) == 1
    chan = channels[0]
    assert chan.num == 5
    assert chan.label == "Lustr DSC"
    assert len(chan.parts) == 1
    p = chan.parts[0]
    assert p.uid == "abc-123"
    assert p.manufacturer == "ETC"
    assert p.address == 101
    assert p.gel == "R26"
    assert p.notes == "downstage wash"
    assert p.position is not None
    assert p.position.x == pytest.approx(1.5)
    assert p.position.z == pytest.approx(8.0)
    assert p.position.rz == pytest.approx(45.0)
    assert p.position.fpe_set == 1


def test_parse_patch_missing_uid_is_dropped() -> None:
    """An empty uid in the base chunk means the slot doesn't exist."""
    msgs = [patch_base_msg(99, 1, uid="")]
    assert parse_patch_messages(msgs) == []


def test_parse_patch_tolerates_missing_optional_chunks() -> None:
    """A base chunk with no notes/position is still a valid part."""
    msgs = [patch_base_msg(7, 1, uid="x", label="just-base")]
    channels = parse_patch_messages(msgs)
    assert len(channels) == 1
    p = channels[0].parts[0]
    assert p.notes == ""
    assert p.position is None


def test_parse_patch_multipart_fixture_rolled_into_one_channel() -> None:
    msgs = [
        patch_base_msg(12, 1, uid="m-1", label="Mover Body", part_count=2),
        patch_base_msg(12, 2, uid="m-2", label="Mover Lamp", part_count=2),
    ]
    channels = parse_patch_messages(msgs)
    assert len(channels) == 1
    chan = channels[0]
    assert chan.num == 12
    assert [p.part for p in chan.parts] == [1, 2]


def test_parse_patch_ignores_non_patch_addresses() -> None:
    """A stray /eos/out/get/group message must not be mis-parsed as patch."""
    msgs = [
        patch_base_msg(1, 1, uid="ok", label="real"),
        build_msg("/eos/out/get/group/3/list/0/2", [0, "g", "Cast"]),
    ]
    channels = parse_patch_messages(msgs)
    assert len(channels) == 1
    assert channels[0].num == 1


# --------------------------------------------------------------------- group parser


def test_parse_group_with_single_channels() -> None:
    msgs = [
        group_base_msg(3, uid="g-3", label="Cast"),
        group_channels_msg(3, uid="g-3", channels=[1, 2, 3, 4]),
    ]
    groups = parse_group_messages(msgs)
    assert len(groups) == 1
    g = groups[0]
    assert g.num == 3
    assert g.label == "Cast"
    assert g.channels == [1, 2, 3, 4]


def test_parse_group_with_string_range() -> None:
    msgs = [
        group_base_msg(7),
        group_channels_msg(7, channels=["1-5", 10, "20-22"]),
    ]
    g = parse_group_messages(msgs)[0]
    assert g.channels == [1, 2, 3, 4, 5, 10, 20, 21, 22]


def test_parse_group_handles_numeric_string_channel() -> None:
    msgs = [
        group_base_msg(1),
        group_channels_msg(1, channels=["42"]),
    ]
    g = parse_group_messages(msgs)[0]
    assert g.channels == [42]


def test_parse_group_missing_uid_is_dropped() -> None:
    msgs = [group_base_msg(8, uid="")]
    assert parse_group_messages(msgs) == []


# --------------------------------------------------------------------- ShowLoader


async def test_load_patch_count_zero_returns_empty(
    fake_server: FakeEosServer,
) -> None:
    fake_server.on(
        "/eos/get/patch/count",
        lambda _msg: [("/eos/out/get/patch/count", 0)],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        assert await loader.load_patch() == []


async def test_load_patch_single_index_with_position(
    fake_server: FakeEosServer,
) -> None:
    fake_server.on(
        "/eos/get/patch/count",
        lambda _msg: [("/eos/out/get/patch/count", 1)],
    )

    def patch_index_handler(_msg):
        return [
            (
                "/eos/out/get/patch/5/1/list/0/4",
                [0, "uid-5", "Lustr", "ETC", "Lustr 7", 101, 101, 0, "R26"]
                + [""] * 10
                + [1],
            ),
            (
                "/eos/out/get/patch/5/1/notes/list/1/4",
                [0, "uid-5", "DSC wash"],
            ),
            (
                "/eos/out/get/patch/5/1/augment3d/position/list/2/4",
                [0, "uid-5", 1.0, 2.0, 8.0, 0.0, 0.0, 0.0, 0],
            ),
            (
                "/eos/out/get/patch/5/1/augment3d/beam/list/3/4",
                [0, "uid-5", 30.0, "white", 0],
            ),
        ]

    fake_server.on("/eos/get/patch/index", patch_index_handler)

    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        channels = await loader.load_patch()

    assert len(channels) == 1
    p = channels[0].parts[0]
    assert p.chan == 5 and p.part == 1
    assert p.manufacturer == "ETC"
    assert p.notes == "DSC wash"
    assert p.position is not None
    assert p.position.x == pytest.approx(1.0)
    assert p.position.z == pytest.approx(8.0)


async def test_load_groups(fake_server: FakeEosServer) -> None:
    fake_server.on(
        "/eos/get/group/count",
        lambda _msg: [("/eos/out/get/group/count", 1)],
    )
    fake_server.on(
        "/eos/get/group/index",
        lambda _msg: [
            ("/eos/out/get/group/3/list/0/2", [0, "g-3", "Cast"]),
            (
                "/eos/out/get/group/3/channels/list/1/2",
                [0, "g-3", "1-3", 7],
            ),
        ],
    )

    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        groups = await loader.load_groups()

    assert len(groups) == 1
    assert groups[0].num == 3
    assert groups[0].label == "Cast"
    assert groups[0].channels == [1, 2, 3, 7]


async def test_load_live_returns_combined_show(
    fake_server: FakeEosServer,
) -> None:
    fake_server.on(
        "/eos/get/patch/count",
        lambda _msg: [("/eos/out/get/patch/count", 0)],
    )
    fake_server.on(
        "/eos/get/group/count",
        lambda _msg: [("/eos/out/get/group/count", 0)],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        show = await loader.load_live()
    assert show.channels == []
    assert show.groups == []


async def test_load_patch_raises_on_silent_index(fake_server: FakeEosServer) -> None:
    """count says 1 but the index query gets NO reply: the record would
    silently vanish from the snapshot — must raise, not return partial."""
    from eos_mcp.eos_osc import EosQueryTimeoutError

    fake_server.on(
        "/eos/get/patch/count", lambda _m: [("/eos/out/get/patch/count", 1)]
    )
    # no /eos/get/patch/index route -> silence
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        with pytest.raises(EosQueryTimeoutError, match="no reply"):
            await loader.load_patch()


async def test_count_timeout_raises_not_zero(fake_server: FakeEosServer) -> None:
    """A patch-count timeout must raise (after retries), never read as an
    empty rig."""
    from eos_mcp.eos_osc import EosQueryTimeoutError

    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        with pytest.raises(EosQueryTimeoutError):
            await loader.load_patch()


async def test_load_palettes_count_timeout_warns(fake_server: FakeEosServer) -> None:
    """A palette kind whose count times out is skipped best-effort, but the
    skip must be surfaced in loader.warnings — never silent."""
    for kind in ("ip", "cp", "bp"):
        fake_server.on(
            f"/eos/get/{kind}/count",
            lambda _m, k=kind: [(f"/eos/out/get/{k}/count", 0)],
        )
    # fp count not routed -> times out
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        pals = await loader.load_palettes()
    assert pals == []
    assert any("'fp'" in w for w in loader.warnings)


async def test_load_effects_count_timeout_warns(fake_server: FakeEosServer) -> None:
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        fx = await loader.load_effects()
    assert fx == []
    assert any("effects" in w for w in loader.warnings)


async def test_get_patch_empty_slot_returns_none(fake_server: FakeEosServer) -> None:
    """An unpatched slot replies with a bare no-args message (verified live)
    -> None. Total silence raises instead (see next test)."""
    fake_server.on(
        "/eos/get/patch/8500/1",
        lambda _m: [("/eos/out/get/patch/8500/1", [])],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        assert await loader.get_patch(8500, 1) is None


async def test_get_patch_silence_raises(fake_server: FakeEosServer) -> None:
    from eos_mcp.eos_osc import EosQueryTimeoutError

    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        with pytest.raises(EosQueryTimeoutError, match="no reply"):
            await loader.get_patch(7, 1)


async def test_get_patch_retries_flaky_empty_reply(fake_server: FakeEosServer) -> None:
    """An empty slot's single bare reply is occasionally dropped on a busy
    console; get_patch must retry instead of crashing the unpatch readback."""
    calls = {"n": 0}

    def handler(_m):
        calls["n"] += 1
        if calls["n"] == 1:
            return []  # first attempt: reply dropped
        return [("/eos/out/get/patch/9/1", [])]  # then the bare empty reply

    fake_server.on("/eos/get/patch/9/1", handler)
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.2)
        assert await loader.get_patch(9, 1) is None  # retried, no raise
    assert calls["n"] >= 2


async def test_get_patch_suffixless_live_format(fake_server: FakeEosServer) -> None:
    """A DIRECT patch get on live 3.3.8 replies with sub-chunk addresses
    WITHOUT the /list/<i>/<n> suffix (verified live — notes/XYZ were being
    silently dropped from direct reads). Both formats must parse."""
    fake_server.on(
        "/eos/get/patch/10/1",
        lambda _msg: [
            (
                "/eos/out/get/patch/10/1/list/0/21",
                [-1, "uid-10", "Aura 1", "Martin", "Mac Aura Standard", 201, 201, 0, ""]
                + [""] * 10
                + [1],
            ),
            ("/eos/out/get/patch/10/1/notes", [-1, "uid-10", "FOH truss"]),
            (
                "/eos/out/get/patch/10/1/augment3d/position",
                [-1, "uid-10", 1.5, 2.5, 8.0, 0.0],
            ),
            ("/eos/out/get/patch/10/1/augment3d/beam", [-1, "uid-10", 0.0, "", 4]),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        part = await loader.get_patch(10, 1)
    assert part is not None
    assert part.model == "Mac Aura Standard"
    assert part.notes == "FOH truss"
    assert part.position is not None
    assert part.position.x == pytest.approx(1.5)
    assert part.position.z == pytest.approx(8.0)


async def test_get_patch_single(fake_server: FakeEosServer) -> None:
    """A direct `/eos/get/patch/<n>/<p>` query returns one PatchPart."""
    fake_server.on(
        "/eos/get/patch/9/1",
        lambda _msg: [
            (
                "/eos/out/get/patch/9/1/list/0/4",
                [0, "u-9", "Strip", "Generic", "PAR", 50, 50, 0, ""]
                + [""] * 10
                + [1],
            ),
            (
                "/eos/out/get/patch/9/1/notes/list/1/4",
                [0, "u-9", "USC"],
            ),
        ],
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        loader = ShowLoader(client, per_index_timeout=0.5)
        part = await loader.get_patch(9, 1)
    assert part is not None
    assert part.chan == 9
    assert part.notes == "USC"


# --------------------------------------------------------------------- model helpers


def test_show_lookup_helpers() -> None:
    from eos_mcp.eos_show import Show

    show = Show(
        channels=[
            Channel(num=1, parts=[PatchPart(chan=1, uid="a")]),
            Channel(num=5, parts=[PatchPart(chan=5, uid="b")]),
        ],
        groups=[Group(num=3, uid="g", label="x")],
    )
    assert show.channel(1) is not None
    assert show.channel(99) is None
    assert show.group(3) is not None
    assert show.group(7) is None
