"""Abstract AI provider interface."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from app.ai.providers.schemas import AgentResponse

if TYPE_CHECKING:
    from app.ai.generation.generation_contracts import GenerationRequest, RawGenerationReceipt

_llm_io = logging.getLogger("llm_io")


class AIProvider(ABC):
    """Base class for AI providers."""

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        messages: list[dict],
        model: str,
        max_tokens: int = 2000,
        json_mode: bool = False,
    ) -> str:
        """Generate a response from the AI model."""
        ...

    @abstractmethod
    def stream(
        self,
        system_prompt: str,
        messages: list[dict],
        model: str,
        max_tokens: int = 2000,
    ) -> AsyncIterator[str]:
        """Stream a response from the AI model, yielding text chunks."""
        ...

    async def generate_with_tools(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        model: str,
        max_tokens: int = 2000,
    ) -> AgentResponse:
        """Generate a response with tool-calling support."""
        raise NotImplementedError(f"{self.__class__.__name__} does not support tool calling")

    async def send(self, request: GenerationRequest) -> RawGenerationReceipt:
        raise NotImplementedError(f"{self.__class__.__name__} does not support typed generation")


async def logged_generate(
    provider: AIProvider,
    *,
    caller: str,
    system_prompt: str,
    messages: list[dict],
    model: str,
    max_tokens: int = 2000,
    json_mode: bool = False,
) -> str:
    """Wrap provider.generate() with safe metadata logging."""
    _llm_io.info(
        json.dumps(
            {
                "event": "generation_input",
                "caller": caller,
                "model": model,
                "message_count": len(messages),
                "max_tokens": max_tokens,
                "json_mode": json_mode,
            },
            ensure_ascii=False,
        )
    )

    result = await provider.generate(
        system_prompt=system_prompt,
        messages=messages,
        model=model,
        max_tokens=max_tokens,
        json_mode=json_mode,
    )

    _llm_io.info(
        json.dumps(
            {
                "event": "generation_output",
                "caller": caller,
                "model": model,
            },
            ensure_ascii=False,
        )
    )

    return result


# Provider registry
_providers: dict[tuple[str, str | None, str | None], AIProvider] = {}


def get_provider(
    name: str, *, api_key: str | None = None, base_url: str | None = None
) -> AIProvider:
    """Get a registered AI provider by name (lazy initialization)."""
    if name == "anthropic":
        raise ValueError(
            "The direct Anthropic provider was removed; select OpenRouter explicitly."
        )
    cache_key = (name, api_key, base_url)
    if cache_key not in _providers:
        if name == "openai":
            from app.ai.providers.openai import OpenAIProvider

            _providers[cache_key] = OpenAIProvider(api_key=api_key)
        elif name == "google":
            from app.ai.providers.google import GoogleProvider

            _providers[cache_key] = GoogleProvider(api_key=api_key)
        elif name == "local":
            from app.ai.providers.local import LocalProvider
            from app.config import settings

            _providers[cache_key] = LocalProvider(
                base_url=base_url or settings.local_model_url,
                api_key=api_key,
                provider_kind="local",
            )
        elif name == "openrouter":
            from app.ai.providers.local import LocalProvider
            from app.ai.router import get_openrouter_attribution
            from app.config import settings

            attribution = get_openrouter_attribution()
            _providers[cache_key] = LocalProvider(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key or settings.openrouter_api_key,
                provider_kind="openrouter",
                default_headers={
                    "HTTP-Referer": attribution.referer,
                    "X-OpenRouter-Title": attribution.title,
                    "X-OpenRouter-App-Visibility": attribution.visibility,
                },
            )
        else:
            raise ValueError(f"Unknown AI provider: {name}")
    return _providers[cache_key]
