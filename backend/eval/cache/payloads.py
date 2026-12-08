from typing import cast
from unittest.mock import patch
from uuid import UUID

from langchain_core.messages import AIMessage
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from pydantic import BaseModel, ConfigDict, JsonValue

from app.ai.npc.npc_director import NPCInput
from app.ai.npc.npc_outcomes import NPCResult, NPCSpeaking
from app.ai.router import ModelConfig, get_gameplay_config
from app.ai.tools.dm_tools import all_tool_names
from app.core.dm.dm_tools_executor import tools_node
from app.core.dm.game_state import GameState
from eval.dialogue.cases import scenario_for
from eval.dialogue.pipeline import apply_update
from eval.support.dm_wire import dm_wire_request_for_eval, scenario_state


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wire: dict[str, JsonValue]

    def wire_messages(self) -> list[ChatCompletionMessageParam]:
        return cast(list[ChatCompletionMessageParam], self.wire["messages"])

    def wire_tools(self) -> list[ChatCompletionToolParam]:
        return cast(list[ChatCompletionToolParam], self.wire.get("tools", []))

    def body(self) -> dict[str, JsonValue]:
        return self.wire


def _request(state: GameState, config: ModelConfig) -> Payload:
    _, kwargs = dm_wire_request_for_eval(state, config)
    return Payload(wire=cast(dict[str, JsonValue], kwargs))


async def build_payloads(model: str, max_tokens: int) -> dict[str, Payload]:
    config = ModelConfig(
        provider="openrouter",
        model=model,
        max_tokens=max_tokens,
        destination_fingerprint="eval-wire-v1",
    )
    scenario = scenario_for("npc_speaks")
    state = scenario_state(scenario, "npc_speaks", UUID(int=0))
    state["max_agent_steps"] = get_gameplay_config().max_agent_steps
    first = _request(state, config)
    stimulus = scenario.stimuli["npc_followup"]

    async def actor(actors: list[NPCInput], owner: UUID) -> list[NPCResult]:
        if len(actors) != 1 or actors[0].npc_name != stimulus.npc_name:
            raise ValueError("Cache replay must resolve exactly the fixture's existing NPC.")
        return [NPCSpeaking(stimulus.npc_name, (stimulus.npc_dialogue,), stimulus.npc_action)]

    state["messages"].append(
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "cache-probe-npc",
                    "type": "tool_call",
                    "name": "invoke_npc",
                    "args": {"name": stimulus.npc_name, "context": stimulus.npc_context},
                }
            ],
        )
    )
    state["step_count"] = 1
    state["allowed_tools"] = sorted(all_tool_names())
    # The real executor derives markers, NPC history and reminders from a fixed actor result.
    with patch("app.core.dm.npc_beat.invoke_npcs_parallel", actor):
        apply_update(state, await tools_node(state))
    if len(state["npc_lines"]) != 1:
        raise ValueError("Cache replay did not produce the expected NPC line.")
    return {"A": first, "B": _request(state, config)}
