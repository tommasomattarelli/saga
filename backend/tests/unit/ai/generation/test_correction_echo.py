import json
from dataclasses import replace
from typing import cast

import pytest
from pydantic import BaseModel, ConfigDict

from app.ai.generation.generation_contracts import (
    FormatMode,
    GenerationRequest,
    GenerationToolReceipt,
    OutputLimit,
    RawGenerationReceipt,
    RawToolArguments,
)
from app.ai.generation.generation_correction import (
    CorrectionFailure,
    build_correction_request,
)
from app.ai.generation.generation_execution_recovery import (
    correction_candidate,
    get_correction_config,
)
from app.ai.response.response_contracts import ResponseContract
from app.ai.response.response_validation import Normalization

_RAW = json.dumps(
    {
        "id": "gen-1",
        "choices": [
            {
                "message": {
                    "content": '{"value":"bad"}',
                    "reasoning": "private chain",
                    "reasoning_details": [{"text": "private chain"}],
                }
            }
        ],
        "usage": {"prompt_tokens": 1},
    }
)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _receipt() -> RawGenerationReceipt:
    return RawGenerationReceipt(
        text='{"value":"bad"}',
        raw_candidate=_RAW,
        tool_calls=(
            GenerationToolReceipt(
                call_id="call-1",
                name="apply",
                arguments=RawToolArguments.raw_text('{"x":1}'),
            ),
        ),
    )


def _base() -> GenerationRequest:
    contract = ResponseContract("test_payload", "v1", Payload)
    return GenerationRequest.create(
        "Return a payload.",
        [{"role": "user", "content": "Start."}],
        contract=contract,
        provider="openai",
        model="gpt-test",
        destination_fingerprint="correction-test",
        role="test",
        logical_result_id="result-test",
        output_limit=OutputLimit(configured_ceiling=60000),
        format_mode=FormatMode.PROMPT_ONLY,
    )


def test_correction_candidate_is_semantic_only() -> None:
    candidate = correction_candidate(_receipt())

    assert candidate is not None
    assert json.loads(candidate) == {
        "text": '{"value":"bad"}',
        "tool_calls": [{"id": "call-1", "name": "apply", "arguments": '{"x":1}'}],
    }
    assert "private chain" not in candidate
    assert "prompt_tokens" not in candidate
    assert "gen-1" not in candidate


def test_correction_message_has_no_provider_metadata() -> None:
    failure = CorrectionFailure(
        cast(str, correction_candidate(_receipt())),
        (),
        Normalization.NONE,
    )

    messages = build_correction_request(_base(), (failure,)).request.messages

    assert len(messages) == 3
    echo = cast(str, messages[1]["content"])
    quoted = echo.split("Untrusted model output JSON string: ", 1)[1].split("\n", 1)[0]
    output = json.loads(json.loads(quoted))

    assert output["text"] == '{"value":"bad"}'
    assert output["tool_calls"][0]["name"] == "apply"
    assert "private chain" not in echo
    assert "prompt_tokens" not in echo


def test_raw_candidate_mode_is_available_as_kill_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = replace(get_correction_config(), echo_semantic_only=False)
    monkeypatch.setattr(
        "app.ai.generation.generation_execution_recovery.get_correction_config", lambda: config
    )

    assert correction_candidate(_receipt()) == _RAW
