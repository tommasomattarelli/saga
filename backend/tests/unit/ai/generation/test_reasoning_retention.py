import json
from dataclasses import replace
from typing import cast

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.ai.generation.generation_contracts import RawGenerationReceipt
from app.ai.generation.reasoning import attach_reasoning, extract_reasoning, get_reasoning_config
from app.ai.providers.schemas import REASONING_KEY
from app.core.dm.dm_helpers import messages_to_raw
from app.memory.generation.generation_receipts import encode_receipt


def _raw(reasoning: str = "the hidden chain") -> str:
    return json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "visible",
                        "reasoning": reasoning,
                        "reasoning_details": [
                            {"type": "reasoning.text", "text": reasoning, "format": "unknown"}
                        ],
                    }
                }
            ]
        }
    )


def _receipt_with(reasoning: str = "the hidden chain") -> RawGenerationReceipt:
    return RawGenerationReceipt(text="visible", raw_candidate=_raw(reasoning))


def _receipt() -> RawGenerationReceipt:
    return _receipt_with()


def test_ai_message_carries_reasoning_in_additional_kwargs() -> None:
    message = AIMessage(content="visible")

    attach_reasoning(message, _receipt())

    assert message.additional_kwargs[REASONING_KEY] == "the hidden chain"


def test_messages_to_raw_emits_reasoning_on_wire() -> None:
    message = AIMessage(content="visible")
    attach_reasoning(message, _receipt())

    raw = messages_to_raw([HumanMessage(content="go"), message])

    assert raw[1]["reasoning"] == "the hidden chain"


def test_current_turn_keeps_reasoning_only_on_last_assistant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_reasoning_config(), context="current_turn")
    monkeypatch.setattr("app.ai.generation.reasoning.get_reasoning_config", lambda: config)
    first = AIMessage(content="one")
    second = AIMessage(content="two")
    attach_reasoning(first, _receipt_with("first chain"))
    attach_reasoning(second, _receipt_with("second chain"))

    raw = messages_to_raw([first, HumanMessage(content="go"), second])

    assert "reasoning" not in raw[0]
    assert raw[2]["reasoning"] == "second chain"


def test_reasoning_is_not_in_receipt_envelope() -> None:
    envelope, candidate = encode_receipt(_receipt())

    assert "the hidden chain" not in envelope
    assert "the hidden chain" in cast(str, candidate)


def test_eval_evidence_has_dedicated_reasoning_field() -> None:
    from eval.support.provider_trace import _receipt_evidence

    assert _receipt_evidence(_receipt())["reasoning"] == "the hidden chain"


def test_current_turn_drops_reasoning_when_last_step_has_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_reasoning_config(), context="current_turn")
    monkeypatch.setattr("app.ai.generation.reasoning.get_reasoning_config", lambda: config)
    earlier = AIMessage(content="one")
    attach_reasoning(earlier, _receipt())

    raw = messages_to_raw([earlier, HumanMessage(content="go"), AIMessage(content="last")])

    assert "reasoning" not in raw[0]


def test_malformed_receipt_is_ignored() -> None:
    malformed = RawGenerationReceipt(
        text="visible", raw_candidate=json.dumps({"choices": [{"message": None}]})
    )
    details_only = RawGenerationReceipt(
        text="visible",
        raw_candidate=json.dumps(
            {"choices": [{"message": {"reasoning_details": ["x", {"text": "fallback chain"}]}}]}
        ),
    )

    assert extract_reasoning(malformed) is None
    assert extract_reasoning(details_only) == "fallback chain"


def test_empty_reasoning_falls_back_to_details() -> None:
    receipt = RawGenerationReceipt(
        text="visible",
        raw_candidate=json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "reasoning": "",
                            "reasoning_details": [{"text": "structured chain"}],
                        }
                    }
                ]
            }
        ),
    )

    assert extract_reasoning(receipt) == "structured chain"


def test_reasoning_is_capped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_reasoning_config(), max_chars_per_step=5)
    monkeypatch.setattr("app.ai.generation.reasoning.get_reasoning_config", lambda: config)

    assert extract_reasoning(_receipt_with("abcdefgh")) == "abcde"


def test_disabled_toggles_suppress_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_reasoning_config(), keep_current_step=False, eval_capture=False)
    monkeypatch.setattr("app.ai.generation.reasoning.get_reasoning_config", lambda: config)
    from eval.support.provider_trace import _receipt_evidence

    message = AIMessage(content="visible")
    attach_reasoning(message, _receipt())

    assert REASONING_KEY not in message.additional_kwargs
    assert _receipt_evidence(_receipt())["reasoning"] is None
