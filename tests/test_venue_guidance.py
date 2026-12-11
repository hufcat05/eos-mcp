"""Venue guidance — per-theater house rules (live-test backlog task #9).

The mechanism: a per-venue markdown file (outside the repo) whose rules
the skills PRIORITIZE over their generalities; served inline at
connect_console (present OR the explicit new-venue absence note — the
cold-start answer), readable via venue://guidance, written
conversationally via update_venue_guidance.

Functional tests follow the owner utterances (rule 8):

  "remember for this theater: subs 1-3 are our house-light presets,
   never overwrite them"          -> update_venue_guidance(add=...)
  (a later session connects)     -> the rule rides the connect result
  "forget the rule about the subs" -> update_venue_guidance(
                                        remove_containing="subs")
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from eos_mcp.eos_guidance import add_rule, read_guidance, remove_rules, rules
from eos_mcp.mcp_server import create_app, reset_state_for_tests

from ._fake_eos_server import FakeEosServer


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_state_for_tests()


# ------------------------------------------------------------------ module


def test_add_rule_creates_file_with_header(tmp_path: Path) -> None:
    p = tmp_path / "venue-guidance.md"
    text = add_rule(p, "Subs 1-3 are house presets", today=date(2026, 8, 2))
    assert p.is_file()
    assert text.startswith("# Venue guidance")
    assert "OPERATIONAL facts" in text  # the facts-not-design header guard
    assert "- (2026-08-02) Subs 1-3 are house presets" in text


def test_add_rule_appends_and_collapses_newlines(tmp_path: Path) -> None:
    p = tmp_path / "g.md"
    add_rule(p, "first rule")
    add_rule(p, "second\n  rule   spread over lines")
    assert rules(p) != []
    assert any("second rule spread over lines" in r for r in rules(p))
    assert len(rules(p)) == 2


def test_remove_rules_matches_case_insensitively(tmp_path: Path) -> None:
    p = tmp_path / "g.md"
    add_rule(p, "Subs 1-3 are house presets — never overwrite")
    add_rule(p, "Rack needs 30s warm-up")
    new, removed = remove_rules(p, "SUBS")
    assert removed == 1
    assert new is not None and "Rack needs 30s" in new
    assert len(rules(p)) == 1
    # header/comments are never touched
    assert new.startswith("# Venue guidance")


def test_remove_rules_no_file_is_honest(tmp_path: Path) -> None:
    new, removed = remove_rules(tmp_path / "missing.md", "anything")
    assert new is None
    assert removed == 0


def test_read_guidance_absent_returns_none(tmp_path: Path) -> None:
    assert read_guidance(tmp_path / "missing.md") is None


# ------------------------------------------------------- MCP tool functional


async def _connect(server: FakeEosServer):
    app = create_app()
    await app.call_tool(
        "connect_console", {"host": server.host, "port": server.port}
    )
    return app


@pytest.mark.asyncio
async def test_fresh_venue_connect_surfaces_the_absence(
    fake_server: FakeEosServer,
) -> None:
    """The cold-start answer: a fresh venue has nothing to copy — connect
    says so explicitly and tells the assistant to OFFER conversational
    setup, instead of staying silent."""
    app = await _connect(fake_server)
    try:
        result = _unwrap(
            await app.call_tool(
                "connect_console",
                {"host": fake_server.host, "port": fake_server.port},
            )
        )
    finally:
        await app.call_tool("disconnect_console", {})
    vg = result["venue_guidance"]
    assert vg["present"] is False
    assert "offer" in vg["note"]
    assert "update_venue_guidance" in vg["note"]


@pytest.mark.asyncio
async def test_remember_for_this_theater_then_next_session_sees_it(
    fake_server: FakeEosServer,
) -> None:
    """Utterance: 'remember for this theater: subs 1-3 are our house-light
    presets, never overwrite them.' Refinement: update_venue_guidance(add).
    Observable: a NEW session's connect result carries the rule with the
    override-the-generalities note."""
    app = await _connect(fake_server)
    r = _unwrap(
        await app.call_tool(
            "update_venue_guidance",
            {"add": "Subs 1-3 are the house-light presets — never overwrite"},
        )
    )
    assert any("house-light presets" in rule for rule in r["rules"])
    await app.call_tool("disconnect_console", {})

    reset_state_for_tests()  # a fresh session on the same machine
    app2 = await _connect(fake_server)
    try:
        result = _unwrap(
            await app2.call_tool(
                "connect_console",
                {"host": fake_server.host, "port": fake_server.port},
            )
        )
    finally:
        await app2.call_tool("disconnect_console", {})
    vg = result["venue_guidance"]
    assert vg["present"] is True
    assert "house-light presets" in vg["content"]
    assert "OVERRIDE" in vg["note"]


@pytest.mark.asyncio
async def test_forget_the_rule_about_the_subs(
    fake_server: FakeEosServer,
) -> None:
    """Utterance: 'forget the rule about the subs.' Refinement:
    update_venue_guidance(remove_containing='subs'). Other rules stay."""
    app = await _connect(fake_server)
    try:
        await app.call_tool(
            "update_venue_guidance",
            {"add": "Subs 1-3 are house presets — never overwrite"},
        )
        await app.call_tool(
            "update_venue_guidance",
            {"add": "Dimmer rack needs 30s after power-on"},
        )
        r = _unwrap(
            await app.call_tool(
                "update_venue_guidance", {"remove_containing": "subs"}
            )
        )
    finally:
        await app.call_tool("disconnect_console", {})
    assert r["removed"] == 1
    assert len(r["rules"]) == 1
    assert "Dimmer rack" in r["rules"][0]
    assert not any("Subs 1-3" in rule for rule in r["rules"])


@pytest.mark.asyncio
async def test_update_venue_guidance_requires_an_action() -> None:
    app = create_app()
    with pytest.raises(Exception, match="add and/or remove_containing"):
        await app.call_tool("update_venue_guidance", {})


def _unwrap(result: object) -> dict:
    if isinstance(result, dict):
        return result
    if isinstance(result, tuple) and len(result) == 2:
        _content, structured = result
        if isinstance(structured, dict):
            return structured
    raise AssertionError(f"unexpected call_tool result shape: {result!r}")
