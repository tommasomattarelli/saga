import json
from pathlib import Path

import pytest

from app.ai.generation import wire_dump


def test_default_dump_root_is_repo_scratch() -> None:
    assert wire_dump._DEFAULT_ROOT == wire_dump._REPO_ROOT / "scratch" / "wire-dump"


def test_disabled_dump_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wire_dump, "wire_dump_enabled", lambda: False)

    result = wire_dump.dump_wire(
        provider="openrouter",
        model="fixture-model",
        kwargs={"model": "fixture-model", "messages": [], "api_key": "secret"},
        response_id="gen-1",
        response_text="{}",
        root=tmp_path,
    )

    assert result is None
    assert list(tmp_path.iterdir()) == []


def test_enabled_dump_keeps_request_fields_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wire_dump, "wire_dump_enabled", lambda: True)

    result = wire_dump.dump_wire(
        provider="openrouter",
        model="fixture-model",
        kwargs={
            "model": "fixture-model",
            "messages": [{"role": "user", "content": "go"}],
            "tools": [{"type": "function"}],
            "extra_body": {"provider": {"require_parameters": True}},
            "api_key": "secret",
        },
        response_id="gen-1",
        response_text='{"choices":[]}',
        root=tmp_path,
    )

    assert result is not None
    payload = json.loads(result.read_text(encoding="utf-8"))
    assert payload["provider"] == "openrouter"
    assert payload["response_id"] == "gen-1"
    assert payload["request"]["messages"] == [{"role": "user", "content": "go"}]
    assert payload["request"]["tools"] == [{"type": "function"}]
    assert payload["response"] == '{"choices":[]}'
    assert "api_key" not in json.dumps(payload)
