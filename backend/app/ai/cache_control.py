from __future__ import annotations

import json
from dataclasses import dataclass

from app.ai.generation_contracts import GenerationRequest
from app.config_loader import load_saga_config

_EXPLICIT_CACHE_PREFIXES = ("anthropic/", "alibaba/")
_INSTRUCTIONS_END = "</instructions>"
_BREAKPOINTS_PER_REQUEST = 1


@dataclass(frozen=True)
class CacheConfig:
    enabled: bool
    min_prefix_tokens: int
    max_breakpoints: int


def get_cache_config() -> CacheConfig:
    section = load_saga_config().get("context", {}).get("cache", {})
    enabled = section.get("enabled", True)
    minimum = section.get("min_prefix_tokens", 1024)
    maximum = section.get("max_breakpoints", 4)
    if not isinstance(enabled, bool):
        raise ValueError("saga.config.yaml: context.cache.enabled must be a boolean")
    if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
        raise ValueError("saga.config.yaml: context.cache.min_prefix_tokens must be positive")
    if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 4:
        raise ValueError("saga.config.yaml: context.cache.max_breakpoints must be in 1..4")
    return CacheConfig(enabled, minimum, maximum)


def apply_cache_control(
    system_prompt: str, request: GenerationRequest
) -> str | list[dict[str, object]]:
    config = get_cache_config()
    if not config.enabled or config.max_breakpoints < _BREAKPOINTS_PER_REQUEST:
        return system_prompt
    if request.provider != "openrouter" or not request.model.startswith(_EXPLICIT_CACHE_PREFIXES):
        return system_prompt
    split = system_prompt.find(_INSTRUCTIONS_END)
    if split < 0:
        return system_prompt
    split += len(_INSTRUCTIONS_END)
    prefix_chars = split + len(json.dumps(request.tool_declarations))
    if prefix_chars // 4 < config.min_prefix_tokens:
        return system_prompt
    return [
        {
            "type": "text",
            "text": system_prompt[:split],
            "cache_control": {"type": "ephemeral"},
        },
        {"type": "text", "text": system_prompt[split:]},
    ]
