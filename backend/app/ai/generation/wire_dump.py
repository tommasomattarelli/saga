from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from app.config_loader import load_saga_config

_REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFAULT_ROOT = _REPO_ROOT / "scratch" / "wire-dump"
_REQUEST_FIELDS = (
    "model",
    "messages",
    "max_tokens",
    "tools",
    "tool_choice",
    "response_format",
    "extra_body",
)


def wire_dump_enabled() -> bool:
    enabled = load_saga_config().get("context", {}).get("cache", {}).get("wire_dump", False)
    if not isinstance(enabled, bool):
        raise ValueError("saga.config.yaml: context.cache.wire_dump must be a boolean")
    return enabled


def dump_wire(
    *,
    provider: str,
    model: str,
    kwargs: dict[str, object],
    response_id: str | None,
    response_text: str,
    root: Path = _DEFAULT_ROOT,
) -> Path | None:
    if not wire_dump_enabled():
        return None
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "provider": provider,
        "model": model,
        "response_id": response_id,
        "request": {name: kwargs[name] for name in _REQUEST_FIELDS if name in kwargs},
        "response": response_text,
    }
    path = root / f"{response_id or uuid4().hex}.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return path
