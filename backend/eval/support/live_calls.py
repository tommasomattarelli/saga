import copy
import hashlib
import json
import math
import subprocess
import time
import uuid
from dataclasses import replace

import httpx
import openai

from app.ai.generation.generation_context import Generation, generation_context
from app.ai.generation.generation_contracts import GenerationRequest
from app.ai.providers.local import LocalProvider
from app.ai.router import ModelConfig, get_user_generation
from app.core.npc.npc_resolver import npcs_at_current_location
from app.exceptions import AIProviderError
from eval.probes.actor_probe import actor_request, run_actor
from eval.probes.probes import PROBES_BY_NAME, grade
from eval.scenario_tools.scenario import Scenario
from eval.support.dialogue_affinity import provider_with_session
from eval.support.dm_wire import dm_wire_request_for_eval, scenario_state
from eval.support.ledger import Attempt, RequestLedger
from eval.support.provider_trace import ProviderTrace, generation_request_evidence


class EvaluationPausedError(RuntimeError):
    pass


async def validate_free_models(models: list[str]) -> None:
    await validate_eval_models(models)


async def validate_eval_models(models: list[str], paid_models: set[str] | None = None) -> None:
    permitted = paid_models or set()
    if any(not model.endswith(":free") and model not in permitted for model in models):
        raise ValueError("Paid models require an explicit evaluation allowlist.")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get("https://openrouter.ai/api/v1/models")
        response.raise_for_status()
    catalog = {model["id"]: model for model in response.json()["data"]}
    for model_id in models:
        model = catalog.get(model_id)
        if (
            not model
            or "tools" not in model.get("supported_parameters", [])
            or any(
                not math.isfinite(float(model.get("pricing", {}).get(key, -1)))
                or float(model.get("pricing", {}).get(key, -1)) < 0
                or (
                    model_id.endswith(":free")
                    and float(model.get("pricing", {}).get(key, -1)) != 0
                )
                for key in ("prompt", "completion")
            )
        ):
            raise ValueError(f"Selected tool-capable model is unavailable: {model_id}")


async def resolve_eval_generation(
    user_id: uuid.UUID, model: str, *, allow_paid: bool = False
) -> Generation:
    if not model.endswith(":free") and not allow_paid:
        raise ValueError("Paid models require explicit evaluation permission.")
    provider, config = await get_user_generation(user_id)
    if config.provider != "openrouter":
        raise ValueError("Live evaluation requires the owner's OpenRouter profile.")
    if isinstance(provider, LocalProvider):
        provider = copy.copy(provider)
        # The shared personal client stays untouched; SDK retries must not hide requests.
        provider.client = provider.client.with_options(max_retries=0)
    return provider, replace(config, model=model)


def source_identity() -> tuple[str, bool]:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(
        ["git", "status", "--porcelain", "--", ".", ":!../scratch"], text=True
    )
    return commit, bool(status.strip())


def dm_request(
    sc: Scenario, probe: str, config: ModelConfig, *, session_id: str | None = None
) -> GenerationRequest:
    config = replace(
        config, destination_fingerprint=config.destination_fingerprint or "eval-wire-v1"
    )
    state = scenario_state(sc, probe, uuid.UUID(int=0))
    request, _ = dm_wire_request_for_eval(state, config, session_id=session_id)
    return request


async def run_trial(
    generation: Generation,
    sc: Scenario,
    probe: str,
    run: int,
    ledger: RequestLedger,
    *,
    checkpoint: str,
    session_id: str | None = None,
) -> Attempt | None:
    provider, config = generation
    actor = probe == "actor_language"
    if actor and (
        "npc_speaks" not in sc.stimuli or not npcs_at_current_location(sc.campaign.world_state)
    ):
        return None
    if actor:
        evidence = actor_request(sc, config)
    else:
        generation_request = dm_request(sc, probe, config, session_id=session_id)
        evidence = generation_request_evidence(generation_request)
    commit, dirty = source_identity()
    headers = {"x-session-id": session_id} if session_id is not None else {}
    fingerprint = {"body": evidence, "headers": headers} if headers else evidence
    digest = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()
    key = f"{checkpoint}|{config.model}|{sc.name}|{probe}|{run}|{commit}|{digest}"
    if ledger.completed(key):
        return None
    attempt = Attempt(
        key,
        sc.name,
        probe,
        run,
        checkpoint=checkpoint,
        model=config.model,
        commit=commit,
        dirty=dirty,
        request=evidence,
        request_headers=headers,
        request_hash=digest,
    )
    ledger.reserve(attempt)
    trace = ProviderTrace(provider_with_session(provider, session_id))
    started = time.monotonic()
    try:
        if actor:
            with generation_context((trace, config)):
                public, attempt.failed = await run_actor(sc)
            attempt.response = {"raw": trace.response, "actor": public}
        else:
            response = await trace.send(generation_request)
            attempt.response = trace.response
            attempt.failed = grade(
                PROBES_BY_NAME[probe],
                response.text or "",
                {call.name for call in response.tool_calls},
                expect_language=sc.language,
                tool_calls=response.tool_calls,
                player_name=str(sc.campaign.character_data.get("name", "")),
            )
    except Exception as exc:
        trace.error = exc
    attempt.request = trace.request or evidence
    attempt.seconds = time.monotonic() - started
    attempt.status = "error" if trace.error else "ok"
    if trace.error:
        status = getattr(trace.error, "status_code", None)
        attempt.error = f"Provider request failed{f' (HTTP {status})' if status else ''}."
        attempt.failed = ["transport-or-capability-error"]
    ledger.record(attempt)
    in_band_limit = isinstance(trace.error, AIProviderError) and "(code 429)" in str(trace.error)
    if isinstance(trace.error, openai.RateLimitError) or in_band_limit:
        raise EvaluationPausedError("Provider quota/rate limit reached; checkpoint saved.")
    return attempt
