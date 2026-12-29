from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage

from app.ai.npc.npc_outcomes import NPCSpeaking
from app.core.dm.dm_tools_executor import tools_node


def _state() -> dict:
    tc = {
        "id": "tc1",
        "name": "invoke_npc",
        "args": {"name": "Lyra", "context": "after the threat"},
        "type": "tool_call",
    }
    return {
        "messages": [AIMessage(content="", tool_calls=[tc])],
        "world_state": {
            "meta": {"current_location": "shrine"},
            "npcs": {
                "lyra-id": {
                    "name": "Lyra",
                    "location": "shrine",
                    "lifecycle": "alive",
                    "psychology": {"trust": -20, "fear": 5},
                }
            },
        },
        "world_baseline": {},
        "char_data": {},
        "player_action": "threaten Lyra",
        "campaign_id": "test-campaign-id",
        "narration": "",
        "step_count": 1,
        "tool_events": [],
        "dice_results": [],
        "npc_beats": [],
        "npc_lines": [],
        "user_id": "11111111-1111-1111-1111-111111111111",
        "scene_mood": "neutral",
        "time_passed_minutes": 0,
        "narration_segments": [],
        "system_prompt": "",
        "model_config": {},
        "model_used": "gpt-4",
        "importance_score": 0,
        "death_event": None,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("axis_changes", "expected"),
    [
        ({"trust": -8, "fear": 6}, "Applied psychology changes: trust -8, fear +6."),
        ({}, "Applied psychology changes: none."),
    ],
)
async def test_invoke_npc_result_reports_applied_psychology_changes(axis_changes, expected):
    with patch(
        "app.core.dm.npc_beat.invoke_npcs_parallel",
        new_callable=AsyncMock,
        return_value=[NPCSpeaking("Lyra", ("Non ti seguo.",), axis_changes=axis_changes)],
    ):
        result = await tools_node(_state())

    tool_message = next(message for message in result["messages"] if message.name == "invoke_npc")
    assert expected in tool_message.content
    assert "Do not call change_npc_psychology" in tool_message.content
