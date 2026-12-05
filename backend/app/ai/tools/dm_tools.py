"""DM tools — public facade.

Tool infrastructure lives in tools_base; concrete tools are split by domain across
tools_combat / tools_inventory / tools_world / tools_special. Importing this module
registers every tool and exposes the stable public surface used across the app.
"""

from __future__ import annotations

from app.ai.tools.tools_base import (
    DmTool,
    SceneMood,
    ToolResult,
    all_tool_names,
    execute_tool,
    get_tool,
    get_tool_schemas,
    visible_tool_names,
)
from app.ai.tools.tools_inventory import AddItem, RemoveItem
from app.ai.tools.tools_npc import KillNpc, RemoveNpc, RestoreNpc, UpdateNpc
from app.ai.tools.tools_relation import UpdateRelation
from app.ai.tools.tools_resolution import Attack, Heal
from app.ai.tools.tools_special import InvokeNpc, RequestDice
from app.ai.tools.tools_world import (
    AdvanceTime,
    ChangeNpcPsychology,
    LogEvent,
    MoveTo,
    SetSceneMood,
    UpdateQuest,
)

# Computed after all tool modules above have registered themselves.
VISIBLE_TOOLS: frozenset[str] = visible_tool_names()

__all__ = [
    "AddItem",
    "all_tool_names",
    "AdvanceTime",
    "Attack",
    "ChangeNpcPsychology",
    "DmTool",
    "Heal",
    "InvokeNpc",
    "KillNpc",
    "LogEvent",
    "MoveTo",
    "RemoveItem",
    "RemoveNpc",
    "RestoreNpc",
    "RequestDice",
    "SceneMood",
    "SetSceneMood",
    "ToolResult",
    "UpdateNpc",
    "UpdateQuest",
    "UpdateRelation",
    "VISIBLE_TOOLS",
    "execute_tool",
    "get_tool",
    "get_tool_schemas",
]
