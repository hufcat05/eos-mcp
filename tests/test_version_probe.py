"""Unit tests for `eos_mcp.version_probe.probe`."""

from __future__ import annotations

import pytest

from eos_mcp.eos_osc import EosClient
from eos_mcp.version_probe import PROBE_QUERIES, probe

from ._fake_eos_server import FakeEosServer

pytestmark = pytest.mark.asyncio


async def test_probe_marks_all_supported_when_server_answers_all(
    fake_server: FakeEosServer,
) -> None:
    for _flag, send_addr, expect_addr in PROBE_QUERIES:
        fake_server.on(send_addr, lambda _msg, a=expect_addr, c=7: [(a, c)])

    async with EosClient(fake_server.host, fake_server.port) as client:
        caps = await probe(client, per_query_timeout=0.5)

    assert set(caps.supported) == {flag for flag, _, _ in PROBE_QUERIES}
    assert caps.unsupported == []
    assert all(caps.counts[k] == 7 for k in caps.counts)


async def test_probe_marks_unsupported_when_no_reply(
    fake_server: FakeEosServer,
) -> None:
    # Clear default ping route too - we only test the get/* queries here.
    fake_server.routes.clear()
    async with EosClient(fake_server.host, fake_server.port) as client:
        caps = await probe(client, per_query_timeout=0.1)

    assert caps.supported == []
    assert set(caps.unsupported) == {flag for flag, _, _ in PROBE_QUERIES}


async def test_probe_mixed_support(fake_server: FakeEosServer) -> None:
    # Only answer patch/count and group/count
    fake_server.on(
        "/eos/get/patch/count", lambda _msg: [("/eos/out/get/patch/count", 10)]
    )
    fake_server.on(
        "/eos/get/group/count", lambda _msg: [("/eos/out/get/group/count", 4)]
    )
    async with EosClient(fake_server.host, fake_server.port) as client:
        caps = await probe(client, per_query_timeout=0.2)

    assert "patch_count" in caps.supported
    assert "group_count" in caps.supported
    assert "cuelist_count" in caps.unsupported
    assert caps.counts["patch_count"] == 10
    assert caps.counts["group_count"] == 4
