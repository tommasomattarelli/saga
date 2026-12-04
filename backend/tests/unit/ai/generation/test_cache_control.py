from dataclasses import replace
from typing import cast

import pytest
from pydantic import BaseModel, ConfigDict

from app.ai.generation.cache_control import apply_cache_control, get_cache_config
from app.ai.generation.generation_contracts import FormatMode, GenerationRequest, OutputLimit
from app.ai.prompts.dm import DMPromptContext, DMPromptState, RecalledFact, render_dm_prompt
from app.ai.response.response_contracts import ResponseContract
from app.models.quest import QuestRecord, QuestRegistry


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


def make_request(
    system_prompt: str, provider: str = "openrouter", model: str = "anthropic/claude-test"
) -> GenerationRequest:
    contract = ResponseContract("test_payload", "v1", Payload)
    return GenerationRequest.create(
        system_prompt,
        [{"role": "user", "content": "Start."}],
        contract=contract,
        provider=provider,
        model=model,
        destination_fingerprint="cache-test",
        role="test",
        logical_result_id="result-test",
        output_limit=OutputLimit(configured_ceiling=60000),
        format_mode=FormatMode.PROMPT_ONLY,
    )


def _low_minimum(monkeypatch: pytest.MonkeyPatch) -> None:
    config = replace(get_cache_config(), min_prefix_tokens=1)
    monkeypatch.setattr("app.ai.generation.cache_control.get_cache_config", lambda: config)


def test_static_prefix_is_marked_and_dynamic_tail_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_minimum(monkeypatch)
    prompt = "<instructions>fixed rules</instructions><scene>dynamic</scene>"

    blocks = apply_cache_control(prompt, make_request(prompt))

    assert blocks[0] == {
        "type": "text",
        "text": "<instructions>fixed rules</instructions>",
        "cache_control": {"type": "ephemeral"},
    }
    assert blocks[1] == {"type": "text", "text": "<scene>dynamic</scene>"}


def test_real_render_keeps_bytes_and_recalled_fact_in_dynamic_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_minimum(monkeypatch)
    state = DMPromptState(
        {},
        {},
        {},
        QuestRegistry(active=[QuestRecord(id="q", name="Q", description="Find the ranger.")]),
    )
    context = DMPromptContext(recalled_memories=(RecalledFact(content="A remembered promise."),))
    prompt = render_dm_prompt(state, context, set())

    blocks = apply_cache_control(prompt, make_request(prompt))

    assert isinstance(blocks, list)
    static = cast(str, blocks[0]["text"])
    dynamic = cast(str, blocks[1]["text"])
    assert static + dynamic == prompt
    assert static.endswith("</instructions>")
    assert blocks[0].get("cache_control") == {"type": "ephemeral"}
    assert prompt.count("<recalled_memories>") == 1
    assert "<recalled_memories>" in dynamic
    assert "<dialogue_state>" not in prompt


def test_long_dynamic_tail_does_not_push_prefix_over_minimum() -> None:
    prompt = "<instructions>short</instructions>" + "x" * 6000

    assert apply_cache_control(prompt, make_request(prompt)) == prompt


def test_no_marker_for_unsupported_provider() -> None:
    prompt = "<instructions>" + "x" * 6000 + "</instructions><scene>y</scene>"
    request = replace(make_request(prompt), provider="openai", model="gpt-test")

    assert apply_cache_control(prompt, request) == prompt


def test_no_marker_for_openrouter_model_without_explicit_support() -> None:
    prompt = "<instructions>" + "x" * 6000 + "</instructions><scene>y</scene>"
    request = replace(make_request(prompt), model="deepseek/deepseek-test")

    assert apply_cache_control(prompt, request) == prompt
