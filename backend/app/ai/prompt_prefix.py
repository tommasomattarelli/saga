from __future__ import annotations

_END = "</instructions>"


def split_at_instructions(prompt: str) -> tuple[str, str] | None:
    index = prompt.find(_END)
    if index < 0:
        return None
    split = index + len(_END)
    return prompt[:split], prompt[split:]
