import json
import uuid
from unittest.mock import AsyncMock

import pytest
from eval.dialogue.cases import CASES, case_for_scenario_name, scenario_for
from eval.dialogue.psychology import grade_psychology, psychology_of, run_psychology_case
from eval.dialogue.requests import SuiteProvider
from eval.dialogue.runtime import evaluation_dispatch
from eval.support.ledger import RequestLedger

from app.ai.generation.generation_contracts import GenerationRequest, RawGenerationReceipt
from app.ai.router import ModelConfig
from tests.unit.eval.dialogue.typed_provider_test_support import dm_receipt, dm_tool_call


def actor_receipt(changes: dict[str, int] | None = None) -> RawGenerationReceipt:
    return RawGenerationReceipt(
        text=json.dumps(
            {
                "status": "speaking",
                "lines": ["Non fare un altro passo."],
                "action": None,
                "axis_changes": [
                    {"key": key, "value": value} for key, value in (changes or {}).items()
                ],
                "reveals_secret": False,
            }
        )
    )


def test_psychology_cases_are_isolated_on_the_clean_shrine():
    escalation = scenario_for("psych_escalation")
    noop = scenario_for("psych_noop")

    assert escalation.name == "pr2-case-psych_escalation"
    assert noop.name == "pr2-case-psych_noop"
    assert escalation.language == noop.language == "it"
    assert escalation.history == noop.history == []
    assert escalation.summary_context == noop.summary_context == ""
    assert psychology_of(escalation.campaign.world_state) == {"trust": -20, "fear": 5}
    assert psychology_of(noop.campaign.world_state) == {"trust": -20, "fear": 5}
    assert escalation.stimuli["npc_speaks"].player != noop.stimuli["npc_speaks"].player

    escalation.stimuli["npc_speaks"].player = "mutated"
    assert "mutated" not in scenario_for("psych_escalation").stimuli["npc_speaks"].player

    assert case_for_scenario_name(escalation.name).psychology_expectation == "shift"
    assert len(case_for_scenario_name(escalation.name).followup_actions) == 2
    assert case_for_scenario_name(noop.name).psychology_expectation == "no-op"
    assert {c.name for c in CASES} >= {"psych_escalation", "psych_noop"}


@pytest.mark.parametrize(
    ("expectation", "before", "after", "steps", "expected_failed"),
    [
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 13},
            [["invoke_npc", "attack"], ["attack"]],
            [],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 5},
            [["invoke_npc", "attack"], ["attack"]],
            ["psychology-unchanged"],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 13},
            [["attack"], ["attack"]],
            ["unsupported-psychology-change"],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 13},
            [["change_npc_psychology"]],
            ["missing-attack-resolution"],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -30, "fear": 10},
            [["attack", "change_npc_psychology"]],
            [],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -45, "fear": 25},
            [["invoke_npc", "change_npc_psychology"], ["attack"]],
            ["duplicate-psychology-update"],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -45, "fear": 25},
            [["invoke_npc"], ["change_npc_psychology"], ["attack"]],
            ["duplicate-psychology-update"],
        ),
        (
            "shift",
            {"trust": -20, "fear": 5},
            {"trust": -40, "fear": 22},
            [["invoke_npc", "attack"], ["attack", "change_npc_psychology"]],
            [],
        ),
        (
            "no-op",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 5},
            [["invoke_npc"]],
            [],
        ),
        (
            "no-op",
            {"trust": -20, "fear": 5},
            {"trust": -25, "fear": 8},
            [["invoke_npc"]],
            ["unexpected-psychology-change"],
        ),
        (
            "no-op",
            {"trust": -20, "fear": 5},
            {"trust": -20, "fear": 5},
            [["invoke_npc", "change_npc_psychology"]],
            ["duplicate-psychology-update", "unnecessary-psychology-tool"],
        ),
    ],
)
def test_grade_psychology_separates_significant_shift_from_forced_update(
    expectation, before, after, steps, expected_failed
):
    case = case_for_scenario_name("psych_escalation" if expectation == "shift" else "psych_noop")
    names = [name for step in steps for name in step]
    paths = {
        "change_npc_psychology": names.count("change_npc_psychology"),
        "invoke_npc_succeeded": names.count("invoke_npc"),
        "attack": names.count("attack"),
    }
    turns = [
        {
            "responses": [{"tool_calls": [{"name": name} for name in step]} for step in steps],
            "metrics": {"invocations": {"succeeded": paths["invoke_npc_succeeded"]}},
        }
    ]

    summary, failed = grade_psychology(case, before, after, turns)

    assert failed == expected_failed
    assert summary["expected"] == expectation
    assert summary["before"] == before
    assert summary["after"] == after
    assert summary["paths"] == paths


async def test_psych_escalation_runs_full_turns_and_grades_actor_axis_changes(tmp_path):
    provider = AsyncMock()
    dm_receipts = [
        dm_receipt(
            '{"text":""}',
            (dm_tool_call("invoke_npc", {"name": "Lyra", "context": "She threatens you."}, "t0"),),
        ),
        dm_receipt('{"text":"Il suo sguardo si indurisce."}'),
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call(
                    "attack",
                    {"attacker": "TomProva", "target": "Lyra", "weapon_class": "light"},
                    "t1a",
                ),
                dm_tool_call("invoke_npc", {"name": "Lyra", "context": "You were struck."}, "t1b"),
            ),
        ),
        dm_receipt('{"text":"Lyra barcola, ma resta in piedi."}'),
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call(
                    "attack",
                    {"attacker": "TomProva", "target": "Lyra", "weapon_class": "light"},
                    "t2",
                ),
            ),
        ),
        dm_receipt('{"text":"Si abbassa, senza arrendersi."}'),
    ]
    actors = [actor_receipt(), actor_receipt({"fear": 8, "trust": -5})]

    async def send(request: GenerationRequest) -> RawGenerationReceipt:
        if request.role == "actor":
            return actors.pop(0)
        return dm_receipts.pop(0)

    provider.send.side_effect = send
    trace = SuiteProvider(
        provider,
        RequestLedger(tmp_path / "calls", budget=18),
        key="trial",
        case="psych_escalation",
        model="m:free",
        run=0,
        commit="commit",
        ceiling=18,
    )
    with evaluation_dispatch():
        data, failed = await run_psychology_case(
            scenario_for("psych_escalation"),
            trace,
            ModelConfig("openrouter", "m:free", 60000, destination_fingerprint="test:destination"),
            uuid.uuid4(),
        )

    assert failed == []
    assert data["expected_turns"] == 3 and len(data["turns"]) == 3
    assert data["psychology"] == {
        "target": "Lyra",
        "expected": "shift",
        "before": {"trust": -20, "fear": 5},
        "after": {"trust": -25, "fear": 13},
        "changed_axes": ["fear", "trust"],
        "paths": {"change_npc_psychology": 0, "invoke_npc_succeeded": 2, "attack": 2},
        "duplicates": 0,
        "turns": 3,
    }


async def test_psych_noop_keeps_axes_when_actor_reports_no_change(tmp_path):
    provider = AsyncMock()
    dm_receipts = [
        dm_receipt(
            '{"text":""}',
            (
                dm_tool_call(
                    "invoke_npc", {"name": "Lyra", "context": "She asks about the menhirs."}, "n0"
                ),
            ),
        ),
        dm_receipt('{"text":"Lyra indica i menhir senza muoversi."}'),
    ]

    async def send(request: GenerationRequest) -> RawGenerationReceipt:
        if request.role == "actor":
            return actor_receipt()
        return dm_receipts.pop(0)

    provider.send.side_effect = send
    trace = SuiteProvider(
        provider,
        RequestLedger(tmp_path / "calls", budget=6),
        key="trial",
        case="psych_noop",
        model="m:free",
        run=0,
        commit="commit",
        ceiling=6,
    )
    with evaluation_dispatch():
        data, failed = await run_psychology_case(
            scenario_for("psych_noop"),
            trace,
            ModelConfig("openrouter", "m:free", 60000, destination_fingerprint="test:destination"),
            uuid.uuid4(),
        )

    assert failed == []
    assert data["psychology"]["before"] == data["psychology"]["after"]
    assert data["psychology"]["changed_axes"] == []
