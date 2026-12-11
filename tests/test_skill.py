"""Guard rails for the shipped Claude skills.

Validates frontmatter and — importantly — that every MCP tool the
eos-control workflow skill tells Claude to call actually exists in the
server's tool surface. This catches a skill that references a renamed or
removed tool before it confuses a live session.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from eos_mcp.mcp_server import create_app

SKILL_ROOT = Path(__file__).resolve().parent.parent / "skill"

# Tools the eos-control SKILL.md instructs Claude to call. Keep in sync with
# the skill; the test asserts each exists in the live tool surface.
WORKFLOW_TOOLS = {
    "connect_console",
    "load_show",
    "load_area_map",
    "update_area_map",
    "list_areas",
    "resolve_area",
    "fixtures_with",
    "list_capabilities",
    "list_channels",
    "query_patch",
    "set_channels",
    "apply_palette",
    "list_palettes",
    "list_presets",
    "record_preset",
    "apply_preset",
    "create_scene_in_sandbox",
    "record_sandbox_cue",
    "update_sandbox_cue",
    "fire_sandbox_cue",
    "list_sandbox_cues",
    "promote_sandbox_cues",
    "clear_sandbox",
    "raw_command",
    "list_effects",
    "apply_effect",
    "edit_effect",
    "create_effect_cue",
    "inspect_channels",
    "patch_fixture",
    "unpatch_fixture",
    "record_sub",
    "fire_sub",
    "list_subs",
    "fire_macro",
    "list_macros",
}

# Tools the eos-effects SKILL.md instructs Claude to call.
EFFECT_TOOLS = {
    "list_effects",
    "apply_effect",
    "create_effect_cue",
    "create_effect",
    "edit_effect",
    "fixtures_with",
}

# Tools the eos-onboard commissioning skill instructs Claude to call.
ONBOARD_TOOLS = {
    "connect_console",
    "load_show",
    "list_groups",
    "list_palettes",
    "list_presets",
    "list_subs",
    "list_macros",
    "list_capabilities",
    "list_channels",
    "query_patch",
    "import_magic_sheet",
    "load_area_map",
    "list_areas",
    "resolve_area",
    "update_area_map",
    "update_venue_config",
    "set_programming_context",
    "update_venue_guidance",
    "fixtures_with",
    "set_channels",
    "inspect_channels",
    "sneak",
}


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path} missing frontmatter"
    end = text.index("\n---", 4)
    return yaml.safe_load(text[4:end])


@pytest.mark.parametrize(
    "name", ["eos-control", "eos-syntax", "eos-effects", "eos-onboard"]
)
def test_skill_has_valid_frontmatter(name: str) -> None:
    path = SKILL_ROOT / name / "SKILL.md"
    assert path.is_file(), f"missing {path}"
    fm = _frontmatter(path)
    assert fm.get("name") == name
    assert fm.get("description"), "description is required"
    assert len(fm["description"]) <= 1024


async def test_workflow_tools_exist() -> None:
    app = create_app()
    names = {t.name for t in await app.list_tools()}
    missing = WORKFLOW_TOOLS - names
    assert not missing, f"eos-control skill references missing tools: {missing}"


def test_workflow_tools_referenced_in_skill() -> None:
    """Every tool we claim the skill relies on is actually named in it (so the
    WORKFLOW_TOOLS guard stays honest)."""
    text = (SKILL_ROOT / "eos-control" / "SKILL.md").read_text(encoding="utf-8")
    not_mentioned = {t for t in WORKFLOW_TOOLS if t not in text}
    assert not not_mentioned, f"tools not mentioned in skill: {not_mentioned}"


async def test_effect_tools_exist() -> None:
    app = create_app()
    names = {t.name for t in await app.list_tools()}
    assert names >= EFFECT_TOOLS, f"missing effect tools: {EFFECT_TOOLS - names}"


def test_effect_tools_referenced_in_skill() -> None:
    text = (SKILL_ROOT / "eos-effects" / "SKILL.md").read_text(encoding="utf-8")
    not_mentioned = {t for t in EFFECT_TOOLS if t not in text}
    assert not not_mentioned, f"tools not mentioned in eos-effects skill: {not_mentioned}"


async def test_onboard_tools_exist() -> None:
    app = create_app()
    names = {t.name for t in await app.list_tools()}
    missing = ONBOARD_TOOLS - names
    assert not missing, f"eos-onboard skill references missing tools: {missing}"


def test_onboard_tools_referenced_in_skill() -> None:
    text = (SKILL_ROOT / "eos-onboard" / "SKILL.md").read_text(encoding="utf-8")
    not_mentioned = {t for t in ONBOARD_TOOLS if t not in text}
    assert not not_mentioned, f"tools not mentioned in eos-onboard skill: {not_mentioned}"
