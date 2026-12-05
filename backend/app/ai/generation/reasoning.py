from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from langchain_core.messages import AIMessage

from app.ai.generation.generation_contracts import RawGenerationReceipt
from app.ai.providers.schemas import REASONING_DETAILS_KEY
from app.config_loader import load_saga_config

ReasoningContext = Literal["all_turns", "current_turn"]


@dataclass(frozen=True)
class ReasoningConfig:
    keep_current_step: bool
    eval_capture: bool
    context: ReasoningContext
    max_chars_per_step: int


def get_reasoning_config() -> ReasoningConfig:
    section = load_saga_config().get("context", {}).get("reasoning", {})
    keep = section.get("keep_current_step", True)
    capture = section.get("eval_capture", True)
    context = section.get("context", "all_turns")
    cap = section.get("max_chars_per_step", 40000)
    if not isinstance(keep, bool) or not isinstance(capture, bool):
        raise ValueError("saga.config.yaml: context.reasoning toggles must be booleans")
    if context not in ("all_turns", "current_turn"):
        raise ValueError("saga.config.yaml: context.reasoning.context is invalid")
    if isinstance(cap, bool) or not isinstance(cap, int) or cap < 1:
        raise ValueError("saga.config.yaml: context.reasoning.max_chars_per_step must be positive")
    return ReasoningConfig(keep, capture, context, cap)


def _response_message(receipt: RawGenerationReceipt) -> dict | None:
    if receipt.raw_candidate is None:
        return None
    try:
        message = json.loads(receipt.raw_candidate)["choices"][0]["message"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError):
        return None
    return message if isinstance(message, dict) else None


def extract_reasoning(receipt: RawGenerationReceipt) -> str | None:
    message = _response_message(receipt)
    if message is None:
        return None
    text = message.get("reasoning")
    if isinstance(text, str) and text:
        return text[: get_reasoning_config().max_chars_per_step]
    details = message.get("reasoning_details")
    if not isinstance(details, list):
        return None
    for detail in details:
        if isinstance(detail, dict):
            text = detail.get("text")
            if isinstance(text, str) and text:
                return text[: get_reasoning_config().max_chars_per_step]
    return None


def extract_reasoning_details(receipt: RawGenerationReceipt) -> list[dict] | None:
    message = _response_message(receipt)
    if message is None:
        return None
    details = message.get("reasoning_details")
    if isinstance(details, list) and details and all(isinstance(item, dict) for item in details):
        return list(details)
    text = message.get("reasoning")
    if isinstance(text, str) and text:
        return [{"type": "reasoning.text", "text": text, "format": "unknown"}]
    return None


def attach_reasoning(message: AIMessage, receipt: RawGenerationReceipt) -> None:
    if not get_reasoning_config().keep_current_step:
        return
    details = extract_reasoning_details(receipt)
    if details is not None:
        message.additional_kwargs[REASONING_DETAILS_KEY] = details
