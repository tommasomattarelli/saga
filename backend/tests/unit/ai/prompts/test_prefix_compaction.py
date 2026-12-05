from dataclasses import replace
from typing import cast
from uuid import uuid4

import pytest

from app.ai.prompts.dm import DMPromptContext, DMPromptState, RecalledFact, render_dm_prompt
from app.ai.prompts.prefix_style import apply_prefix_style, get_prefix_config, visible_turn_ids
from app.ai.router import ModelConfig
from app.core.dm.dm_generation import build_dm_generation_request
from app.models.quest import QuestRecord, QuestRegistry

_END = "</instructions>"


def _system(dynamic: str = "<scene>live</scene>") -> str:
    return f"<instructions>\nfixed rules\n{_END}\n<character>x</character>\n{dynamic}"


def test_dynamic_blocks_merge_into_player_message(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    messages: list[dict[str, object]] = [{"role": "user", "content": "Look around."}]

    system, wire = apply_prefix_style(_system(), messages)

    assert system == f"<instructions>\nfixed rules\n{_END}"
    assert wire == [
        {
            "role": "user",
            "content": "Look around.\n\n<character>x</character>\n<scene>live</scene>",
        }
    ]
    assert messages == [{"role": "user", "content": "Look around."}]


def test_dynamic_tail_is_rewritten_in_place_between_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    messages: list[dict[str, object]] = [
        {"role": "user", "content": "Attack."},
        {"role": "assistant", "content": None},
        {"role": "tool", "tool_call_id": "call-1", "content": "hp 12"},
    ]

    _, first = apply_prefix_style(_system("<scene>hp 20</scene>"), messages)
    _, second = apply_prefix_style(_system("<scene>hp 12</scene>"), messages)

    assert len(first) == len(second) == 3
    assert first[-1]["role"] == "tool"
    assert second[-1]["role"] == "tool"
    assert "hp 20" in cast(str, first[0]["content"])
    assert "hp 12" in cast(str, second[0]["content"])
    assert "Attack." in cast(str, second[0]["content"])
    assert messages[0]["content"] == "Attack."


def test_prefix_is_byte_identical_across_dynamic_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)

    first, _ = apply_prefix_style(_system("<scene>a</scene>"), [])
    second, _ = apply_prefix_style(_system("<scene>b</scene><quests>q</quests>"), [])

    assert first == second


def test_disabled_style_keeps_request_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_prefix_config(), compaction_style=False)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    messages: list[dict[str, object]] = [{"role": "user", "content": "go"}]

    system, wire = apply_prefix_style(_system(), messages)

    assert system == _system()
    assert wire == messages


def test_missing_marker_degrades_to_current_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    prompt = "no frozen instructions here"

    system, wire = apply_prefix_style(prompt, [])

    assert system == prompt
    assert wire == []


def test_recent_turns_caps_only_post_compaction_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_prefix_config(), recent_turns=2)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    ids = tuple(uuid4() for _ in range(5))

    assert visible_turn_ids(ids, ids[:1], compacted=False) == ids
    assert visible_turn_ids(ids, ids, compacted=True) == ids[-2:]


def test_twelve_uncompacted_turns_are_all_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_prefix_config(), recent_turns=8)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    ids = tuple(uuid4() for _ in range(12))

    assert visible_turn_ids(ids, ids[:8], compacted=False) == ids


def test_recalled_memories_stay_last_block_in_real_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    state = DMPromptState(
        {},
        {},
        {},
        QuestRegistry(active=[QuestRecord(id="q", name="Q", description="Find the ranger.")]),
    )
    context = DMPromptContext(recalled_memories=(RecalledFact(content="A promise."),))
    prompt = render_dm_prompt(state, context, set())

    _, wire = apply_prefix_style(prompt, [{"role": "user", "content": "Look around."}])

    tail = cast(str, wire[-1]["content"])
    assert "<quests>" in tail and "<recalled_memories>" in tail
    assert tail.index("<quests>") < tail.index("<recalled_memories>")
    assert tail.rstrip().endswith("</recalled_memories>")


@pytest.mark.parametrize(
    "fragment",
    [
        "refreshed after each tool result",
        "tool results prevail",
        "Earlier tool calls are not repeated",
    ],
)
def test_scene_block_declares_refresh_and_tool_prevalence(fragment: str) -> None:
    state = DMPromptState({}, {}, {}, QuestRegistry())
    prompt = render_dm_prompt(state, DMPromptContext(), set())
    scene = prompt.split("<scene>", 1)[1].split("</scene>", 1)[0]

    assert fragment in scene


def test_request_preserves_tool_declarations_mode_and_signatures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_prefix_config(), compaction_style=True)
    monkeypatch.setattr("app.ai.prompts.prefix_style.get_prefix_config", lambda: config)
    model_config = ModelConfig(
        provider="openai",
        model="gpt-test",
        max_tokens=1200,
        destination_fingerprint="openai:destination",
    )

    request = build_dm_generation_request(
        _system(),
        [
            {
                "role": "assistant",
                "content": None,
                "text_thought_signature": b"signature",
                "tool_calls": [{"id": "call-1", "function": {"arguments": "{broken"}}],
            }
        ],
        config=model_config,
        allowed_tools={"move_to"},
        campaign_id="campaign-1",
        player_action="Look around.",
        step=2,
        previous_head_turn_id="turn-4",
        session_affinity="campaign-1",
    )

    assert request.system_prompt == f"<instructions>\nfixed rules\n{_END}"
    assert request.tool_declarations
    assert request.format_mode.value == "prompt_only"
    assert request.messages[-2]["text_thought_signature"] == b"signature"
