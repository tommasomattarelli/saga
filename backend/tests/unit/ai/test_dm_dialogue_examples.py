import pytest

from app.ai.prompts.dm import build_dm_system_prompt
from app.ai.prompts.obligations import compose_obligations
from app.models.campaign import Campaign


@pytest.mark.parametrize("language", ["en", "it"])
@pytest.mark.parametrize(
    ("allowed", "closing"),
    [(set(), False), ({"invoke_npc"}, False), ({"advance_time", "log_event"}, True)],
)
def test_composition_examples_remain_in_dm_core_independently_of_actor_tool_availability(
    language: str,
    allowed: set[str],
    closing: bool,
) -> None:
    campaign = Campaign(world_state={}, character_data={}, quests={}, language=language)
    prompt = build_dm_system_prompt(campaign, allowed_tools=allowed, closing=closing)
    core = prompt.split("<dm_core>", 1)[1].split("</dm_core>", 1)[0]
    engine = prompt.split("<engine>", 1)[1].split("</engine>", 1)[0]

    assert "DIALOGUE COMPOSITION:" in core
    assert prompt.count("DIALOGUE COMPOSITION:") == 1
    assert "GOOD DM:" in core and "BAD DM:" in core
    assert "DIALOGUE COMPOSITION:" not in engine
    assert ('tool="invoke_npc"' in prompt) == ("invoke_npc" in allowed)
    assert "invoke_npc(name=" not in core
    assert "{campaign_language}" not in prompt
    assert ("CLOSING STEP:" in prompt) == closing


def test_composition_examples_contrast_copying_omission_and_invented_speech() -> None:
    campaign = Campaign(world_state={}, character_data={}, quests={}, language="it")
    prompt = build_dm_system_prompt(campaign, allowed_tools=set(), closing=True)

    assert "Example 1: placement" in prompt
    assert '[[npc:Lysa:1]] "I do not have the key."' in prompt
    assert "[[npc:Lysa:1]] I do not have the key." in prompt
    assert "Example 2: complete beat in Italian (it)" in prompt
    assert (
        "GOOD DM: Lysa posa il sigillo sul tavolo, poi lo copre con la mano. [[npc:Lysa:1]] "
        "La sua esitazione dura abbastanza da far voltare Neri. [[npc:Lysa:2]] "
        "Neri arretra di un passo, gli occhi fissi sulla cera rotta. [[npc:Neri:1]] "
        "Il fuoco del braciere crepita nella pausa che segue." in prompt
    )
    assert "GOOD DM: Lysa steps back, her hand going to the latch" in prompt
    assert "GOOD DM: Lysa rests a hand on the latch, listening to the corridor beyond." in prompt
    assert "Example 3: closing with an existing result" in prompt
    assert "A room for ten coins" in prompt
    assert "Each example is independent" in prompt


def test_actor_tool_obligation_keeps_call_policy_without_duplicating_placement_examples() -> None:
    obligation = compose_obligations({"invoke_npc"})

    assert "parallel beat" in obligation and "subsequent beat" in obligation
    assert "Example exchange:" in obligation
    assert "invoke_npc(name=" not in obligation
    assert "Intentional silence is valid" in obligation
    assert "without retrying" in obligation
    assert "Example 1: placement" not in obligation
    assert "DIALOGUE PROTOCOL:" not in obligation


def test_step_prose_contract_and_actor_line_weaving_are_in_dm_core() -> None:
    campaign = Campaign(world_state={}, character_data={}, quests={}, language="en")
    prompt = build_dm_system_prompt(campaign, allowed_tools={"invoke_npc"})
    core = prompt.split("<dm_core>", 1)[1].split("</dm_core>", 1)[0]

    assert "A step may emit tool calls, prose, or both" in core
    assert "prose is optional and never replaces a required call" in core
    assert "Do not predict outcomes and do not re-describe an attempt" in core
    assert "Never repeat the player's exact words" in core
    assert "Never narrate in the first person" in core
    assert "Example 5: handles come only from actor results" in core
    assert "Adjacent handles are acceptable only for instantaneous beats" in core
    assert "Example 4: weaving three lines from one actor" in core
    assert "GOOD DM: Lyra studies the menhir" in core
    assert "The wind fills the silence." in core
    assert prompt.count("Example 4: weaving three lines from one actor") == 1
