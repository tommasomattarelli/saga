"""Pure helper functions for the DM graph — message conversion and segment management."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.ai.generation import reasoning
from app.ai.providers.schemas import (
    REASONING_DETAILS_KEY,
    TEXT_SIGNATURE_KEY,
    TOOL_CALL_SIGNATURES_KEY,
)


def tool_calls_from_ai_message(msg: AIMessage) -> list[dict]:
    tcs = getattr(msg, "tool_calls", None) or []
    return list(tcs)


def last_ai_message(messages: list) -> AIMessage | None:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            return msg
    return None


def raw_history_to_lc(messages: list[dict]) -> list:
    lc: list = []
    for msg in messages:
        role = msg.get("role", "")
        content = msg.get("content") or ""
        if role == "user":
            lc.append(HumanMessage(content=content))
        elif role == "assistant":
            lc.append(AIMessage(content=content))
    return lc


def messages_to_raw(messages: list) -> list[dict]:
    raw: list[dict] = []
    keep_all = reasoning.get_reasoning_config().context == "all_turns"
    last_ai_index = max(
        (index for index, msg in enumerate(messages) if isinstance(msg, AIMessage)),
        default=-1,
    )
    for index, msg in enumerate(messages):
        if isinstance(msg, HumanMessage):
            raw.append({"role": "user", "content": str(msg.content)})
        elif isinstance(msg, AIMessage):
            entry: dict = {
                "role": "assistant",
                "content": msg.additional_kwargs.get("generation_text", msg.content or None),
            }
            if "tool_calls" in msg.additional_kwargs:
                entry["tool_calls"] = msg.additional_kwargs["tool_calls"]
            elif msg.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["args"]),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            signatures = msg.additional_kwargs.get(TOOL_CALL_SIGNATURES_KEY)
            if signatures:
                entry[TOOL_CALL_SIGNATURES_KEY] = signatures
            text_signature = msg.additional_kwargs.get(TEXT_SIGNATURE_KEY)
            if text_signature is not None:
                entry[TEXT_SIGNATURE_KEY] = text_signature
            reasoning_details = msg.additional_kwargs.get(REASONING_DETAILS_KEY)
            if reasoning_details and (keep_all or index == last_ai_index):
                entry[REASONING_DETAILS_KEY] = reasoning_details
            raw.append(entry)
        elif isinstance(msg, ToolMessage):
            raw.append(
                {
                    "role": "tool",
                    "tool_call_id": msg.tool_call_id,
                    "name": msg.name or msg.tool_call_id,
                    "content": str(msg.content),
                }
            )
        elif isinstance(msg, dict):
            raw.append(msg)
    return raw


def get_or_create_segment(segments: list[dict], step: int) -> dict:
    for seg in segments:
        if seg.get("step") == step:
            return seg
    seg = {"step": step, "text": "", "dice": None}
    segments.append(seg)
    return seg
