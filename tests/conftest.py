"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio

from ._fake_eos_server import FakeEosServer


@pytest.fixture(autouse=True)
def _fast_fail_eos_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make EosClient fail fast in tests — the single biggest source of suite
    runtime.

    Tests that point a client at an unreachable / no-reply port otherwise pay
    the full reconnect storm. On Windows each refused loopback connect takes
    ~2s (ProactorEventLoop doesn't fail-fast on connection-refused), and the
    client retries ``max_reconnect_attempts`` (4) times with backoff ≈ 10s per
    such test. Cap the connect budget (0.2s) and default attempts to 1 here; a
    test that needs more sets ``max_reconnect_attempts`` after construction (as
    the unreachable-host test does). Production defaults (5.0s / 4) are
    untouched — this only rebinds the constructor during tests.
    """
    from eos_mcp.eos_osc import EosClient

    orig_init = EosClient.__init__

    def fast_init(self: EosClient, *args: object, **kwargs: object) -> None:
        kwargs.setdefault("connect_timeout", 0.2)
        orig_init(self, *args, **kwargs)  # type: ignore[arg-type]
        self.max_reconnect_attempts = 1

    monkeypatch.setattr(EosClient, "__init__", fast_init)


@pytest.fixture(autouse=True)
def _snapshot_dir_tmp(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point rig-snapshot persistence at a per-test temp dir. load_show
    writes/diffs snapshots (Phase 15); tests must never touch the real
    ~/.eos-mcp or diff against another test's leftovers."""
    from eos_mcp.config import reset_settings_for_tests

    monkeypatch.setenv("EOS_MCP_SNAPSHOT_DIR", str(tmp_path / "snapshots"))
    reset_settings_for_tests()
    yield
    reset_settings_for_tests()


@pytest_asyncio.fixture
async def fake_server() -> AsyncIterator[FakeEosServer]:
    """A FakeEosServer with the standard ping echo route enabled."""
    server = FakeEosServer()
    server.on_ping_echo()
    await server.start()
    try:
        yield server
    finally:
        await server.stop()


@pytest.fixture
def reset_mcp_state() -> None:
    """Reset module-level mcp_server state between tests that share it."""
    from eos_mcp.mcp_server import reset_state_for_tests

    reset_state_for_tests()
