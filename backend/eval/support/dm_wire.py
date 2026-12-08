from uuid import UUID

from app.ai.generation.generation_contracts import GenerationRequest
from app.ai.prompts.prefix_style import get_prefix_config
from app.ai.providers.local import provider_kwargs
from app.ai.router import ModelConfig
from app.ai.tools.dm_tools import all_tool_names
from app.core.dm.dm_generation import dm_wire_request
from app.core.dm.dm_helpers import messages_to_raw
from app.core.dm.dm_nodes import step_system_prompt
from app.core.dm.game_state import GameState
from app.core.dm.loop_policy import closing_step
from eval.scenario_tools.scenario import Scenario


def scenario_state(sc: Scenario, probe: str, user_id: UUID) -> GameState:
    from eval.dialogue.pipeline import initial_state

    state = initial_state(sc, user_id, probe)
    recent = get_prefix_config().recent_turns
    history = sc.history[-recent:] if len(sc.history) > recent else sc.history
    state["messages"] = sc.messages(probe, history=history)
    return state


def dm_wire_request_for_eval(
    state: GameState, config: ModelConfig, *, session_id: str | None = None
) -> tuple[GenerationRequest, dict[str, object]]:
    allowed = all_tool_names()
    request = dm_wire_request(
        step_system_prompt(state, allowed, closing_step(state)),
        messages_to_raw(state["messages"]),
        config=config,
        allowed_tools=allowed,
        campaign_id=str(state["campaign_id"]),
        player_action=state["player_action"],
        step=state["step_count"],
        previous_head_turn_id=None,
        session_affinity=session_id,
        taxonomy=(state.get("world_baseline") or {}).get("taxonomy"),
    )
    kwargs, _, _ = provider_kwargs(request, config.provider)
    return request, kwargs
