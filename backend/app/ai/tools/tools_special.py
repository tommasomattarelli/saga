"""Special tools — resolved by the agent loop (tools_node), not by execute()."""

from __future__ import annotations

from pydantic import Field

from app.ai.tools.tools_base import DmTool, ToolResult, register
from app.core.rules.dice import DifficultyLevel
from app.core.rules.health import HazardClass


@register
class RequestDice(DmTool):
    obligation = "request_dice"
    terminal_safe = False

    check: str = Field(description="Type of check (e.g. 'stealth', 'persuasion', 'lockpicking')")
    stat: str = Field(description="Ability stat to use: STR, DEX, CON, INT, WIS, or CHA")
    difficulty: DifficultyLevel = Field(
        description=(
            "How hard the task is for a competent person. Classify it; never pick a number. "
            "trivial = anyone does it · easy = a small obstacle · normal = a real but fair "
            "challenge · hard = demands training · very_hard = only an expert should try · "
            "near_impossible = the fortress gate, the dragon's hide"
        )
    )
    advantage: bool = Field(
        default=False,
        description="The situation favours the actor (a drunk guard, an ally's help, high ground).",
    )
    disadvantage: bool = Field(
        default=False,
        description="The situation hinders the actor (darkness, a wound, unstable footing).",
    )
    hazard_class: HazardClass | None = Field(
        default=None,
        description=(
            "Only for physical danger the actor is reacting to (trap, fall, poison burst). "
            "How badly it can hurt: minor, serious, deadly. The roll then doses the damage."
        ),
    )
    reason: str = Field(default="", description="Brief reason this check is needed")

    @classmethod
    def tool_name(cls) -> str:
        return "request_dice"

    @classmethod
    def tool_description(cls) -> str:
        return (
            "Request a dice roll from the player, in or out of combat. Use ONLY for actions with "
            "uncertain outcome AND meaningful stakes. Trivial actions (walking, talking) do not "
            "need a roll. Impossible actions should be narrated as failures without a roll."
        )

    @classmethod
    def visible(cls) -> bool:
        return True

    def execute(self, world_state: dict, char_data: dict) -> ToolResult:
        # Handled by agent loop — this should never be called directly
        return ToolResult(
            description="(dice handled by agent loop)",
            world_state=world_state,
            char_data=char_data,
        )


@register
class InvokeNpc(DmTool):
    obligation = "invoke_npc"
    terminal_safe = False

    name: str = Field(description="NPC name to speak")
    context: str = Field(
        default="", description="Brief context for what this NPC should respond to"
    )

    @classmethod
    def tool_name(cls) -> str:
        return "invoke_npc"

    @classmethod
    def tool_description(cls) -> str:
        return (
            "Invite an NPC's spoken lines, intentional silence or descriptive action/intention, "
            "plus any axis_changes caused by this exchange (empty when the NPC's perception "
            "of the player has not genuinely changed). Emit all independent NPC calls "
            "together in one response (one beat). Dependent reactions belong to a later beat. "
            "Copy the returned placement handles into your next narration; actions do not "
            "themselves execute mechanics. Do not also call change_npc_psychology for the "
            "same event, in this step or a later one: the actor owns that update."
        )

    @classmethod
    def visible(cls) -> bool:
        return True

    def execute(self, world_state: dict, char_data: dict) -> ToolResult:
        # Handled by agent loop
        return ToolResult(
            description="(NPC handled by agent loop)",
            world_state=world_state,
            char_data=char_data,
        )
