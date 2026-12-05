from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import structlog

from app.ai.prompts.prompt_prefix import split_at_instructions
from app.config_loader import load_saga_config

logger = structlog.get_logger()


@dataclass(frozen=True)
class PrefixConfig:
    compaction_style: bool
    recent_turns: int


def get_prefix_config() -> PrefixConfig:
    section = load_saga_config().get("context", {}).get("prefix", {})
    style = section.get("compaction_style", True)
    recent = section.get("recent_turns", 8)
    if not isinstance(style, bool):
        raise ValueError("saga.config.yaml: context.prefix.compaction_style must be a boolean")
    if isinstance(recent, bool) or not isinstance(recent, int) or recent < 1:
        raise ValueError("saga.config.yaml: context.prefix.recent_turns must be positive")
    return PrefixConfig(style, recent)


def _merge_dynamic_tail(
    messages: list[dict[str, object]], dynamic: str
) -> list[dict[str, object]]:
    if not dynamic.strip():
        return list(messages)
    for index in reversed(range(len(messages))):
        message = messages[index]
        if isinstance(message, dict) and message.get("role") == "user":
            merged = list(messages)
            content = str(merged[index].get("content") or "")
            merged[index] = {**merged[index], "content": f"{content}\n\n{dynamic.lstrip()}"}
            return merged
    return [*messages, {"role": "user", "content": dynamic}]


def apply_prefix_style(
    system_prompt: str, messages: list[dict[str, object]]
) -> tuple[str, list[dict[str, object]]]:
    if not get_prefix_config().compaction_style:
        logger.info("prefix_style_fallback", reason="disabled")
        return system_prompt, messages
    parts = split_at_instructions(system_prompt)
    if parts is None:
        logger.info("prefix_style_fallback", reason="missing_marker")
        return system_prompt, messages
    static, dynamic = parts
    return static, _merge_dynamic_tail(messages, dynamic)


def visible_turn_ids(
    ancestry_ids: tuple[UUID, ...], raw_ids: tuple[UUID, ...], *, compacted: bool
) -> tuple[UUID, ...]:
    config = get_prefix_config()
    if not config.compaction_style:
        return raw_ids
    if not compacted:
        return ancestry_ids
    return raw_ids[-config.recent_turns :]
