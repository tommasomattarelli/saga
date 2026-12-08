from typing import cast
from uuid import UUID

from eval.dialogue.cases import scenario_for
from eval.dialogue.pipeline import initial_state
from eval.support.dm_wire import dm_wire_request_for_eval

from app.ai.providers.local import provider_kwargs
from app.ai.router import ModelConfig
from app.ai.tools.dm_tools import all_tool_names
from app.core.dm.dm_generation import build_dm_generation_request
from app.core.dm.dm_helpers import messages_to_raw
from app.core.dm.dm_nodes import step_system_prompt
from app.core.dm.loop_policy import closing_step


def test_eval_wire_matches_production() -> None:
    state = initial_state(scenario_for("npc_speaks"), UUID(int=0))
    config = ModelConfig(
        provider="openrouter",
        model="fixture-model",
        max_tokens=60000,
        destination_fingerprint="eval-openrouter-v1",
    )
    allowed = all_tool_names()
    expected = build_dm_generation_request(
        step_system_prompt(state, allowed, closing_step(state)),
        messages_to_raw(state["messages"]),
        config=config,
        allowed_tools=allowed,
        campaign_id=str(state["campaign_id"]),
        player_action=state["player_action"],
        step=state["step_count"],
        previous_head_turn_id=None,
        session_affinity="eval-campaign",
        taxonomy=(state.get("world_baseline") or {}).get("taxonomy"),
    )
    expected_kwargs, _, _ = provider_kwargs(expected, "openrouter")
    request, kwargs = dm_wire_request_for_eval(state, config, session_id="eval-campaign")

    assert kwargs == expected_kwargs
    assert request.identity == expected.identity
    messages = cast(list[dict[str, object]], kwargs["messages"])
    assert "<scene>" not in str(messages[0]["content"])
    assert "<scene>" in str(messages[-1]["content"])
