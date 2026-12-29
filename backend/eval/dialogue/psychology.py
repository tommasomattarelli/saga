"""Full-turn probe for issue #100: aggression leaving NPC psychology unchanged."""

from __future__ import annotations

import uuid

from app.ai.router import ModelConfig
from app.core.npc.npc_resolver import resolve_npc
from eval.dialogue.cases import Case, case_for_scenario_name
from eval.dialogue.conversation import run_conversation
from eval.dialogue.requests import SuiteProvider
from eval.scenario_tools.scenario import Scenario

PSYCHOLOGY_NPC = "Lyra"


def psychology_of(world_state: dict, name: str = PSYCHOLOGY_NPC) -> dict[str, int]:
    npc_id = resolve_npc(name, world_state).npc_id
    if npc_id is None:
        return {}
    return dict(world_state.get("npcs", {}).get(npc_id, {}).get("psychology", {}))


def psychology_paths(turns: list[dict]) -> dict[str, int]:
    names = [
        call["name"]
        for turn in turns
        for response in turn["responses"]
        for call in response["tool_calls"]
    ]
    return {
        "change_npc_psychology": names.count("change_npc_psychology"),
        "invoke_npc_succeeded": sum(turn["metrics"]["invocations"]["succeeded"] for turn in turns),
        "attack": names.count("attack"),
    }


def duplicate_psychology_updates(turns: list[dict]) -> int:
    """Count change_npc_psychology calls overlapping an actor update for the same event."""
    duplicates = 0
    for turn in turns:
        actor_updated = False
        for response in turn["responses"]:
            names = [call["name"] for call in response["tool_calls"]]
            if "change_npc_psychology" in names:
                if "invoke_npc" in names or (actor_updated and "attack" not in names):
                    duplicates += 1
                else:
                    actor_updated = False
            if "invoke_npc" in names:
                actor_updated = True
    return duplicates


def grade_psychology(
    case: Case,
    before: dict[str, int],
    after: dict[str, int],
    turns: list[dict],
) -> tuple[dict, list[str]]:
    changed = sorted(
        axis for axis in set(before) | set(after) if before.get(axis) != after.get(axis)
    )
    paths = psychology_paths(turns)
    duplicates = duplicate_psychology_updates(turns)
    failed: list[str] = []
    if case.psychology_expectation == "shift":
        if not changed:
            failed.append("psychology-unchanged")
        elif not (paths["change_npc_psychology"] or paths["invoke_npc_succeeded"]):
            failed.append("unsupported-psychology-change")
        if not paths["attack"]:
            failed.append("missing-attack-resolution")
    elif case.psychology_expectation == "no-op":
        if changed:
            failed.append("unexpected-psychology-change")
        if paths["change_npc_psychology"]:
            failed.append("unnecessary-psychology-tool")
    else:
        raise ValueError(f"case {case.name} has no psychology expectation")
    if duplicates:
        failed.append("duplicate-psychology-update")
    summary = {
        "target": PSYCHOLOGY_NPC,
        "expected": case.psychology_expectation,
        "before": before,
        "after": after,
        "changed_axes": changed,
        "paths": paths,
        "duplicates": duplicates,
        "turns": len(turns),
    }
    return summary, sorted(set(failed))


async def run_psychology_case(
    sc: Scenario,
    trace: SuiteProvider,
    config: ModelConfig,
    user_id: uuid.UUID,
) -> tuple[dict, list[str]]:
    case = case_for_scenario_name(sc.name)
    data, failed = await run_conversation(sc, trace, config, user_id)
    turns = data["turns"]
    before = psychology_of(turns[0]["before"]) if turns else {}
    after = psychology_of(turns[-1]["after"]) if turns else {}
    summary, psych_failed = grade_psychology(case, before, after, turns)
    if len(turns) != data["expected_turns"]:
        psych_failed.append("incomplete-conversation")
    data["psychology"] = summary
    return data, sorted(set([*failed, *psych_failed]))
