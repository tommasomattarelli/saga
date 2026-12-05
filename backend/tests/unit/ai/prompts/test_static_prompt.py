from dataclasses import replace

import pytest

from app.ai.prompts.dm import (
    DMPromptContext,
    DMPromptState,
    build_dm_system_prompt,
    render_dm_prompt,
)
from app.ai.prompts.prefix_style import apply_prefix_style, get_prefix_config
from app.ai.tools.dm_tools import all_tool_names
from app.models.quest import QuestRegistry


def _campaign():
    from unittest.mock import MagicMock

    campaign = MagicMock()
    campaign.world_state = {}
    campaign.character_data = {}
    campaign.quests = {}
    campaign.difficulty = None
    campaign.persona_preset = None
    campaign.persona_xml = None
    campaign.global_summary = None
    campaign.language = "en"
    return campaign


def test_campaign_prompt_always_declares_every_tool() -> None:
    prompt = build_dm_system_prompt(_campaign())

    assert "invoke_npc" in prompt
    assert "add_item" in prompt


def test_closing_rule_sits_in_dynamic_tail(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    state = DMPromptState({}, {}, {}, QuestRegistry())
    context = DMPromptContext()

    normal = render_dm_prompt(state, context, set(all_tool_names()), closing=False)
    closing = render_dm_prompt(state, context, set(all_tool_names()), closing=True)
    normal_system, normal_wire = apply_prefix_style(normal, [{"role": "user", "content": "go"}])
    closing_system, closing_wire = apply_prefix_style(closing, [{"role": "user", "content": "go"}])

    assert normal_system == closing_system
    assert "CLOSING STEP" not in str(normal_wire[0]["content"])
    assert "CLOSING STEP" in str(closing_wire[0]["content"])
