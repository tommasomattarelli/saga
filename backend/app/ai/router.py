"""Generation configuration — one model for every AI call (ADR 0018)."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy.orm import raiseload

from app.ai.providers.base import AIProvider, get_provider
from app.config_loader import load_saga_config
from app.dependencies import get_db_context
from app.exceptions import ValidationError
from app.models.user import User

if TYPE_CHECKING:
    from app.ai.embeddings.embedding_config import EmbeddingSpace, ResolvedEmbedding
    from app.ai.generation.generation_execution import GenerationRecoveryPolicy

PROVIDER_NAMES = ("openai", "openrouter", "google", "local")


@dataclass(frozen=True)
class OpenRouterAttribution:
    referer: str
    title: str
    visibility: str


def get_openrouter_attribution() -> OpenRouterAttribution:
    section = load_saga_config().get("openrouter", {})
    return OpenRouterAttribution(
        referer=str(section.get("app_referer", "https://github.com/tommasomattarelli/saga")),
        title=str(section.get("app_title", "SAGA")),
        visibility=str(section.get("app_visibility", "hidden")),
    )


@dataclass
class ModelConfig:
    """The provider/model pair a generation call runs on (ADR 0018 A1)."""

    provider: str
    model: str
    max_tokens: int
    local_endpoint: str | None = None
    allow_json_mode_fallback: bool = False
    allow_prompt_only_fallback: bool = False
    destination_fingerprint: str | None = None


def _load_config() -> dict:
    return load_saga_config()


def get_instance_default() -> ModelConfig:
    """Provider and model a user inherits before configuring their own (ADR 0018 A6)."""
    generation = _load_config().get("generation", {})
    default = generation.get("default", {})
    cap = int(generation.get("max_output_tokens", 0) or 0)
    if cap <= 0:
        raise ValueError(
            "saga.config.yaml: generation.max_output_tokens must be a positive integer"
        )
    return ModelConfig(
        provider=str(default.get("provider", "")),
        model=str(default.get("model", "")),
        max_tokens=cap,
        local_endpoint=default.get("local_endpoint"),
    )


def get_generation_recovery_policy() -> GenerationRecoveryPolicy:
    from app.ai.generation.generation_execution import GenerationRecoveryPolicy

    value = _load_config().get("generation", {}).get("max_sends_per_result")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(
            "saga.config.yaml: generation.max_sends_per_result must be a positive integer"
        )
    return GenerationRecoveryPolicy(value)


def get_memory_terminal_payload_retention_days() -> int:
    memory = _load_config().get("memory", {})
    value = memory.get("terminal_payload_retention_days", 1) if isinstance(memory, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(
            "saga.config.yaml: memory.terminal_payload_retention_days must be a positive integer"
        )
    return value


def get_allowed_providers() -> list[str]:
    """Instance allowlist shared by generation and embeddings (ADR 0018 A5)."""
    allowed = _load_config().get("providers", {}).get("allowed", list(PROVIDER_NAMES))
    if isinstance(allowed, str) and allowed.strip().lower() == "all":
        return list(PROVIDER_NAMES)
    return [str(name) for name in allowed]


def get_server_key_fallback() -> dict[str, bool]:
    """Operator half of the double consent for server keys (ADR 0018 A4)."""
    raw = _load_config().get("providers", {}).get("server_key_fallback", {})
    return {str(provider): bool(enabled) for provider, enabled in raw.items()}


def get_local_endpoints() -> dict[str, str]:
    """Named local endpoints the backend may contact (ADR 0018 A5/B2)."""
    raw = _load_config().get("providers", {}).get("local_endpoints", {})
    return {
        str(name): str(config.get("base_url", ""))
        for name, config in raw.items()
        if isinstance(config, dict)
    }


def validate_generation_config() -> None:
    """Fail fast on an unusable generation or providers block (ADR 0018 A9)."""
    problems: list[str] = []
    generation = _load_config().get("generation")
    if not isinstance(generation, dict):
        problems.append("the generation block is missing")
    else:
        default = generation.get("default", {})
        provider = str(default.get("provider", "")).strip()
        model = str(default.get("model", "")).strip()
        cap = int(generation.get("max_output_tokens", 0) or 0)
        if provider not in PROVIDER_NAMES or provider not in get_allowed_providers():
            problems.append(
                f"generation.default.provider `{provider}` is not in providers.allowed"
            )
        if not model:
            problems.append("generation.default.model is empty")
        if provider == "local" and default.get("local_endpoint") not in get_local_endpoints():
            problems.append("generation.default.local_endpoint must name a configured endpoint")
        if cap <= 0:
            problems.append("generation.max_output_tokens must be a positive integer")
        if not isinstance(generation.get("openrouter_session_affinity", True), bool):
            problems.append("generation.openrouter_session_affinity must be a boolean")
        for name in ("allow_json_mode_fallback", "allow_prompt_only_fallback"):
            if not isinstance(generation.get(name, False), bool):
                problems.append(f"generation.{name} must be a boolean")
        sends = generation.get("max_sends_per_result")
        if isinstance(sends, bool) or not isinstance(sends, int) or sends < 1:
            problems.append("generation.max_sends_per_result must be a positive integer")
    memory = _load_config().get("memory", {})
    retention_days = (
        memory.get("terminal_payload_retention_days", 1) if isinstance(memory, dict) else None
    )
    if (
        isinstance(retention_days, bool)
        or not isinstance(retention_days, int)
        or retention_days < 1
    ):
        problems.append("memory.terminal_payload_retention_days must be a positive integer")
    for name, base_url in get_local_endpoints().items():
        if not base_url.startswith(("http://", "https://")):
            problems.append(f"providers.local_endpoints.{name}.base_url must be an http(s) URL")
    if problems:
        raise ValueError("saga.config.yaml (ADR 0018): " + "; ".join(problems))


def validate_user_generation(user: User) -> None:
    from app.ai.credentials import resolve_generation

    resolve_generation(user)


async def get_user_embedding(
    user_id: uuid.UUID | str, *, space: EmbeddingSpace | None = None
) -> ResolvedEmbedding:
    """Resolve credentials and policy for an embedding call (ADR 0018 B).

    Short DB session only — network happens afterwards with no session held.
    A manifest space is honored verbatim and revalidated against today's policy.
    """
    from app.ai.credentials import resolve_embedding

    async with get_db_context() as db:
        user = await db.get(User, uuid.UUID(str(user_id)))
        if user is None:
            raise ValidationError("The user's AI settings are unavailable.")
        return resolve_embedding(user, space)


def validate_embedding_config() -> None:
    """Startup validation entry point; registration lives with the rebuild agent."""
    from app.ai.embeddings.embedding_config import (
        validate_embedding_config as _validate,
    )

    _validate()


async def get_user_generation(user_id: uuid.UUID | str) -> tuple[AIProvider, ModelConfig]:
    from app.ai.credentials import resolve_generation

    async with get_db_context() as db:
        user = await db.get(
            User,
            uuid.UUID(str(user_id)),
            options=[raiseload(User.campaigns)],
        )
        if user is None:
            raise ValidationError("The user's AI settings are unavailable.")
        config, key, base_url = resolve_generation(user)
    provider = get_provider(config.provider, api_key=key, base_url=base_url)
    if config.provider == "openrouter" and _load_config().get("generation", {}).get(
        "openrouter_session_affinity", True
    ):
        from app.ai.context.session_affinity import campaign_provider

        provider = campaign_provider(provider)
    return provider, config


async def get_generation() -> tuple[AIProvider, ModelConfig]:
    from app.ai.generation.generation_context import resolve_generation_context

    return await resolve_generation_context()


_NPC_VERBOSITY_MAP: dict[str, int] = {
    "null": 0,
    "minimal": 1,
    "low": 2,
    "medium": 3,
    "high": 5,
    "unlimited": 999,
}


@dataclass
class GameplayConfig:
    """Runtime gameplay settings loaded from saga.config.yaml."""

    max_agent_steps: int = 8
    npc_verbosity: str = "medium"
    auto_create_npcs: bool = True
    npc_auto_create_detail: str = "standard"
    consecutive_empty_steps_max: int = 2
    npc_last_interactions_kept: int = 3
    npc_max_lines: int = 4
    npc_narrative_max_chars: int = 1000
    npc_condition_max_chars: int = 80
    npc_name_match_threshold: float = 0.85
    max_action_chars: int = 2000

    def __post_init__(self) -> None:
        if self.max_agent_steps < 1 or self.consecutive_empty_steps_max < 1:
            raise ValueError("DM call and stall limits must be positive integers.")
        if self.npc_max_lines < 1 or self.npc_narrative_max_chars < 1:
            raise ValueError("NPC line and narrative limits must be positive integers.")
        if self.max_action_chars < 1:
            raise ValueError("The action length limit must be a positive integer.")

    @property
    def max_npc_calls(self) -> int:
        return _NPC_VERBOSITY_MAP.get(self.npc_verbosity, 3)


def _bool_env(key: str, fallback: bool) -> bool:
    val = os.getenv(key)
    if val is None:
        return fallback
    return val.lower() not in ("false", "0", "no")


def get_gameplay_config() -> GameplayConfig:
    """Read the gameplay section from saga.config.yaml with env overrides."""
    config = _load_config()
    gp = config.get("gameplay", {})
    return GameplayConfig(
        max_agent_steps=int(
            os.getenv("SAGA_GAMEPLAY_MAX_AGENT_STEPS", gp.get("max_agent_steps", 8))
        ),
        npc_verbosity=os.getenv("SAGA_GAMEPLAY_NPC_VERBOSITY", gp.get("npc_verbosity", "medium")),
        auto_create_npcs=_bool_env(
            "SAGA_GAMEPLAY_AUTO_CREATE_NPCS", gp.get("auto_create_npcs", True)
        ),
        npc_auto_create_detail=os.getenv(
            "SAGA_GAMEPLAY_NPC_AUTO_CREATE_DETAIL",
            gp.get("npc_auto_create_detail", "standard"),
        ),
        consecutive_empty_steps_max=int(
            os.getenv(
                "SAGA_GAMEPLAY_CONSECUTIVE_EMPTY_STEPS_MAX",
                gp.get("consecutive_empty_steps_max", 2),
            )
        ),
        npc_last_interactions_kept=int(
            os.getenv(
                "SAGA_GAMEPLAY_NPC_LAST_INTERACTIONS_KEPT",
                gp.get("npc_last_interactions_kept", 3),
            )
        ),
        npc_max_lines=int(os.getenv("SAGA_GAMEPLAY_NPC_MAX_LINES", gp.get("npc_max_lines", 4))),
        npc_narrative_max_chars=int(
            os.getenv(
                "SAGA_GAMEPLAY_NPC_NARRATIVE_MAX_CHARS", gp.get("npc_narrative_max_chars", 1000)
            )
        ),
        npc_condition_max_chars=int(
            os.getenv(
                "SAGA_GAMEPLAY_NPC_CONDITION_MAX_CHARS",
                gp.get("npc_condition_max_chars", 80),
            )
        ),
        npc_name_match_threshold=float(
            os.getenv(
                "SAGA_GAMEPLAY_NPC_NAME_MATCH_THRESHOLD",
                gp.get("npc_name_match_threshold", 0.85),
            )
        ),
        max_action_chars=int(
            os.getenv("SAGA_GAMEPLAY_MAX_ACTION_CHARS", gp.get("max_action_chars", 2000))
        ),
    )
