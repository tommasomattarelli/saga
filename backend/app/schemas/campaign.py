import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.rules.campaign_language import LanguageCode, default_campaign_language
from app.memory.world_state import migrate_world_state
from app.models.campaign import CampaignStatus, Difficulty
from app.models.quest import QuestRegistry
from app.schemas.narration import NarrationSegment


class CampaignCreate(BaseModel):
    world_id: str
    name: str
    difficulty: Difficulty
    language: LanguageCode = Field(default_factory=default_campaign_language)
    character_data: dict = {}

    @field_validator("character_data")
    @classmethod
    def _reject_retired_quest_container(cls, value: dict) -> dict:
        if "active_quests" in value:
            raise ValueError("character_data.active_quests is retired; quests are campaign-owned")
        return value


class CampaignUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    language: LanguageCode


class CampaignLanguageOption(BaseModel):
    code: LanguageCode
    display_name: str
    is_default: bool


class CampaignResponse(BaseModel):
    id: uuid.UUID
    name: str
    language: LanguageCode = "en"
    world_slug: str
    status: CampaignStatus
    difficulty: Difficulty
    turn_number: int
    active_head_turn_id: uuid.UUID | None = None
    context_epoch: int = 0
    memory_policy_id: uuid.UUID | None = None
    character_data: dict
    world_state: dict
    quests: QuestRegistry
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("world_state")
    @classmethod
    def _migrate(cls, state: dict) -> dict:
        """Rungs run lazily on the write path, so a save that has not taken a turn since
        an upgrade is still on the old shape. Reads normalize it too, or the UI renders
        pre-rung data — ADR 0003's v8 statblocks showed as 0/0 life bars. Read-only: the
        stored state is rewritten by the next turn, not here."""
        return migrate_world_state(state)


class TurnSubmit(BaseModel):
    model_config = {"extra": "forbid"}

    action: str
    request_id: uuid.UUID
    expected_head_turn_id: uuid.UUID | None
    expected_context_epoch: int = Field(ge=0)


class TurnResponse(BaseModel):
    request_id: uuid.UUID
    turn_id: uuid.UUID
    head_turn_id: uuid.UUID
    context_epoch: int
    turn_number: int
    player_action: str = ""
    narration: str
    narration_segments: list[NarrationSegment] | None = None
    # dice_results: pre-rolled by server, frontend animates as clickable UX
    dice_results: list[dict] | None = None
    # kept for backward-compat with journal endpoint
    dice_rolls: dict | None = None
    world_state: dict = {}
    character_data: dict = {}
    quests: QuestRegistry
    scene_mood: str | None = None
    tool_events: list[dict] = []
    death_event: dict | None = None
    model_used: str
    importance_score: int = 5
    time_passed_minutes: int = 0
    requires_player_action: bool = True

    model_config = {"from_attributes": True}
