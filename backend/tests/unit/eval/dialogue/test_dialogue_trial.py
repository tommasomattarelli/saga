import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import eval.dialogue.trial as dialogue_trial
import pytest
from eval.dialogue.cases import scenario_for
from eval.dialogue.trial import run_case

from app.ai.generation.generation_contracts import RawGenerationReceipt
from app.ai.npc.npc_outcomes import NPCSpeaking
from app.ai.providers.local import provider_kwargs
from app.ai.router import ModelConfig


@pytest.mark.parametrize("case_name", ["npc_followup", "npc_followup_short"])
async def test_followup_uses_runtime_reminder_and_reports_raw_vs_clean_echo(
    monkeypatch, case_name
):
    sc = scenario_for(case_name)
    line = sc.stimuli["npc_followup"].npc_dialogue
    response = RawGenerationReceipt(text=f'[[npc:Aldric:1]] "{line}"\n\nThe elder nods.')
    trace = SimpleNamespace(send=AsyncMock(return_value=response), count=1, errors=False)
    data, _ = await run_case(
        case_name, sc, trace, ModelConfig("openrouter", "m:free", 1000), uuid.uuid4()
    )
    sent = provider_kwargs(trace.send.await_args.args[0], "openrouter")[0]
    messages = sent["messages"]
    assert isinstance(messages, list)
    tail = str(next(m["content"] for m in reversed(messages) if m["role"] == "user"))
    assert "language reminder" in tail.casefold()
    assert "[[npc:Aldric:1]]" in tail
    assert '"completed_beats": [{"step": 0, "actors": ["Aldric"]}]' in tail
    assert line in str(messages[-1]["content"])
    assert data["metrics"]["raw_echo_exact"] == 1
    assert data["metrics"]["final_echo_exact"] == 0
    assert data["metrics"]["echo_guard_removals"] == 1
    assert data["metrics"]["raw_marker_count"] == 1
    assert data["metrics"]["accepted_marker_count"] == 1
    assert data["metrics"]["final_marker_count"] == 0
    assert data["metrics"]["fallback_speech_parts"] == 0


async def test_actor_scene_case_supplies_production_scene_context(monkeypatch):
    sc = scenario_for("actor_scene")
    received = {}

    async def invoke(**kwargs):
        received.update(kwargs)
        return NPCSpeaking(npc_name="Aldric", lines=("I remember the road.",))

    monkeypatch.setattr(dialogue_trial, "invoke_single_npc", invoke)
    trace = SimpleNamespace(count=0, errors=False)
    await run_case(
        "actor_scene", sc, trace, ModelConfig("openrouter", "m:free", 1000), uuid.uuid4()
    )
    scene = json.loads(received["scene_context"])
    assert scene["location"] == "Thornhaven"
    assert "condition" in scene
    assert scene["player"]["name"] == sc.campaign.character_data["name"]
