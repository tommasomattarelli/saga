import uuid
from unittest.mock import AsyncMock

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


async def test_second_beat_metrics_match_the_required_actor_and_separate_languages(tmp_path):
    provider = AsyncMock()
    dm_receipts = [
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call("invoke_npc", {"name": "Aldric"}),
                dm_tool_call("invoke_npc", {"name": "Mira"}, "m"),
            ),
        ),
        dm_receipt('{"text":""}', (dm_tool_call("invoke_npc", {"name": "Mira"}, "m2"),)),
        dm_receipt(
            '{"text":"The bell rings and the crowd watches you. '
            '[[npc:Aldric:1]] [[npc:Mira:1]] [[npc:Mira:2]]"}'
        ),
    ]

    async def send(request: GenerationRequest) -> RawGenerationReceipt:
        if request.role == "actor":
            return npc_receipt(["Non ti conosco, non sono del villaggio."])
        return dm_receipts.pop(0)

    provider.send.side_effect = send
    trace = SuiteProvider(
        provider,
        RequestLedger(tmp_path / "requests", budget=7),
        key="trial",
        case="two_npc_two_beat",
        model="m:free",
        run=0,
        commit="commit",
        ceiling=7,
    )
    with evaluation_dispatch():
        data, _ = await run_pipeline(
            scenario_for("two_npc_two_beat"),
            trace,
            ModelConfig("openrouter", "m:free", 60000, destination_fingerprint="test:destination"),
            uuid.uuid4(),
        )
    metrics = data["metrics"]
    assert metrics["second_beat"]["requested"] is False
    assert metrics["second_beat"]["executed"] is False
    assert metrics["second_beat"]["successful"] is False
    assert metrics["narrator_language"]["detected"] == "en"
    assert all(actor["detected"] == "it" for actor in metrics["actor_languages"])


async def test_requested_second_actor_failure_is_not_a_missing_invocation(tmp_path):
    provider = AsyncMock()
    dm_receipts = [
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call("invoke_npc", {"name": "Aldric"}),
                dm_tool_call("invoke_npc", {"name": "Mira"}, "m"),
            ),
        ),
        dm_receipt('{"text":""}', (dm_tool_call("invoke_npc", {"name": "Aldric"}, "a2"),)),
        dm_receipt('{"text":"La campana suona. [[npc:Aldric:1]] [[npc:Mira:1]]"}'),
    ]
    seen = 0

    async def send(request: GenerationRequest) -> RawGenerationReceipt:
        nonlocal seen
        if request.role != "actor":
            return dm_receipts.pop(0)
        seen += 1
        return (
            RawGenerationReceipt(text='{"status":{},"lines":[]}', refusal="provider-refusal")
            if seen == 3
            else npc_receipt(["Non conosco la tua storia."])
        )

    provider.send.side_effect = send
    trace = SuiteProvider(
        provider,
        RequestLedger(tmp_path / "requests", budget=7),
        key="trial",
        case="two_npc_two_beat",
        model="m:free",
        run=0,
        commit="commit",
        ceiling=7,
    )
    with evaluation_dispatch():
        data, _ = await run_pipeline(
            scenario_for("two_npc_two_beat"),
            trace,
            ModelConfig("openrouter", "m:free", 60000, destination_fingerprint="test:destination"),
            uuid.uuid4(),
        )
    metrics = data["metrics"]
    assert metrics["second_beat"]["requested"] is True
    assert metrics["second_beat"]["executed"] is True
    assert metrics["second_beat"]["successful"] is False
    assert metrics["second_beat"]["received_prior_public_lines"] is True
    assert metrics["invocations"]["failed"] == 1
