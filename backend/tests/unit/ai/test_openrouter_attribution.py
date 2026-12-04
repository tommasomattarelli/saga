from dataclasses import replace
from uuid import uuid4

import pytest

from app.ai import router
from app.ai.context.session_affinity import campaign_provider, campaign_session
from app.ai.providers import base as provider_base
from app.ai.providers.local import LocalProvider


def test_openrouter_client_sends_attribution_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider_base, "_providers", {})
    provider = provider_base.get_provider("openrouter", api_key="fixture-key")

    assert isinstance(provider, LocalProvider)
    headers = provider.client.default_headers
    assert headers["HTTP-Referer"] == "https://github.com/tommasomattarelli/saga"
    assert headers["X-OpenRouter-Title"] == "SAGA"
    assert headers["X-OpenRouter-App-Visibility"] == "hidden"


def test_non_openrouter_clients_have_no_attribution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_base, "_providers", {})
    local = provider_base.get_provider("local", api_key="fixture-key")
    google = provider_base.get_provider("google", api_key="fixture-key")
    names = {"http-referer", "x-openrouter-title", "x-openrouter-app-visibility"}

    assert not names & {name.lower() for name in local.client.default_headers}
    google_headers = google.client._api_client._httpx_client.headers  # type: ignore[attr-defined]
    assert not names & {name.lower() for name in google_headers}


def test_campaign_session_keeps_attribution_and_session_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_base, "_providers", {})
    provider = provider_base.get_provider("openrouter", api_key="fixture-key")
    campaign_id = uuid4()

    with campaign_session(campaign_id):
        scoped = campaign_provider(provider)

    headers = scoped.client.default_headers
    assert headers["x-session-id"] == str(campaign_id)
    assert headers["HTTP-Referer"] == "https://github.com/tommasomattarelli/saga"
    assert headers["X-OpenRouter-Title"] == "SAGA"


def test_attribution_values_are_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    original = router.get_openrouter_attribution()
    custom = replace(original, referer="https://example.test", title="Custom", visibility="public")
    monkeypatch.setattr(router, "get_openrouter_attribution", lambda: custom)
    monkeypatch.setattr(provider_base, "_providers", {})

    provider = provider_base.get_provider("openrouter", api_key="fixture-key")
    headers = provider.client.default_headers

    assert headers["HTTP-Referer"] == "https://example.test"
    assert headers["X-OpenRouter-Title"] == "Custom"
    assert headers["X-OpenRouter-App-Visibility"] == "public"
