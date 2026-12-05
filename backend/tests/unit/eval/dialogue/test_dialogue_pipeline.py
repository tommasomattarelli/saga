import uuid
from unittest.mock import AsyncMock

import pytest
from eval.dialogue.cases import scenario_for
from eval.dialogue.pipeline import run_pipeline
from eval.dialogue.requests import SuiteProvider
from eval.dialogue.runtime import evaluation_dispatch
from eval.support.ledger import RequestLedger

from app.ai.generation.generation_contracts import GenerationRequest, RawGenerationReceipt
from app.ai.router import ModelConfig
from tests.unit.eval.dialogue.typed_provider_test_support import (
    dm_receipt,
    dm_tool_call,
    npc_receipt,
)


@pytest.mark.parametrize(
    ("case_name", "semantic_review"),
    [("two_npc_two_beat", False), ("two_npc_natural", True)],
)
async def test_real_two_beat_path_counts_dm_and_actors_without_db_or_background(
    tmp_path, case_name, semantic_review
):
    provider = AsyncMock()
    dm_receipts = [
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call(
                    "invoke_npc",
                    {"name": "Aldric", "context": "Your independent answer."},
                ),
                dm_tool_call(
                    "invoke_npc",
                    {"name": "Mira", "context": "Your independent answer."},
                    "m",
                ),
            ),
        ),
        dm_receipt(
            '{"text":""}',
            (dm_tool_call("invoke_npc", {"name": "Aldric", "context": "React to Mira."}, "a2"),),
        ),
        dm_receipt('{"text":"[[npc:Aldric:1]] [[npc:Mira:1]] [[npc:Aldric:2]]"}'),
    ]
    actor_inputs: list[str] = []

    async def send(request: GenerationRequest) -> RawGenerationReceipt:
        if request.role == "actor":
            content = request.messages[0]["content"]
            assert isinstance(content, str)
            actor_inputs.append(content)
            line = (
                "Una seconda risposta." if "React to Mira." in content else "Una prima risposta."
            )
            return npc_receipt([line])
        return dm_receipts.pop(0)

    provider.send.side_effect = send
    ledger = RequestLedger(tmp_path / "calls", budget=7)
    trace = SuiteProvider(
        provider,
        ledger,
        key="trial",
        case=case_name,
        model="m:free",
        run=0,
        commit="commit",
        ceiling=7,
    )
    with evaluation_dispatch():
        data, failed = await run_pipeline(
            scenario_for(case_name),
            trace,
            ModelConfig("openrouter", "m:free", 60000, destination_fingerprint="test:destination"),
            uuid.uuid4(),
        )
    assert trace.count == 6 and ledger.spent == 6
    assert data["dm_steps"] == 3 and len(data["beats"]) == 2
    assert "Una prima risposta." not in actor_inputs[0]
    assert "Una prima risposta." not in actor_inputs[1]
    assert "Una prima risposta." in actor_inputs[2]
    assert "[[npc:" not in data["narration"]
    assert data["narration"].count("Una prima risposta.") == 2
    assert data["narration"].count("Una seconda risposta.") == 1
    assert "not-batched" not in failed and "missing-dependent-beat" not in failed
    assert data["metrics"]["invocations"] == {
        "requested": 3,
        "selected": 3,
        "executed": 3,
        "succeeded": 3,
        "speaking": 3,
        "silent": 0,
        "failed": 0,
    }
    assert data["metrics"]["second_beat"]["successful"] is True
    assert data["metrics"]["second_beat"]["requested"] is True
    assert data["metrics"]["language_status"] == (
        "likely-it" if not semantic_review else "needs-review"
    )
    assert data["metrics"]["language_review_required"] is True
    assert data["metrics"]["semantic_review_required"] is semantic_review
    assert data["metrics"]["raw_marker_count"] == 3
    assert data["metrics"]["accepted_marker_count"] == 3
    assert data["metrics"]["fallback_speech_parts"] == 0
    assert data["metrics"]["final_marker_count"] == 0
    actor_attempts = [attempt for attempt in ledger.results() if attempt.probe.endswith(":actor")]
    assert len(actor_attempts) == 3
    assert all(
        attempt.request["identity_snapshot"]["role"] == "actor" for attempt in actor_attempts
    )
    requests = [
        {
            "system_prompt": request.args[0].system_prompt,
            "messages": request.args[0].messages,
            "tools": request.args[0].tool_declarations,
        }
        for request in provider.send.await_args_list
        if request.args[0].role == "dm"
    ]
    assert len({request["system_prompt"] for request in requests}) == 1
    for request in requests:
        assert request["system_prompt"].count("DIALOGUE COMPOSITION:") == 1
        assert "GOOD DM:" in request["system_prompt"]
        assert "BAD DM:" in request["system_prompt"]
    closing_request = requests[-1]
    assert "CLOSING STEP:" in str(closing_request["messages"])
    assert 'tool="invoke_npc"' in closing_request["system_prompt"]
    assert "invoke_npc" in {tool["function"]["name"] for tool in closing_request["tools"]}
