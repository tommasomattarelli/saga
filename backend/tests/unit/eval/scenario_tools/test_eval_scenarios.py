from types import SimpleNamespace

import eval.scenario_tools.build as scenario_build
import eval.scenario_tools.scenario as scenarios


def test_captured_scenario_reports_probes_it_cannot_ask() -> None:
    sc = scenarios.load("debug-shrine")

    assert sc.reconstructed is False
    assert "npc_speaks" in sc.unsupported
    assert "npc_followup" in sc.unsupported
    assert "travel_move" in sc.stimuli
    assert sc.campaign.world_baseline["nodes"]


def test_reconstructed_scenario_is_labelled_and_moves_the_player() -> None:
    sc = scenarios.load("debug-thornhaven")

    assert sc.reconstructed is True
    assert (
        sc.campaign.world_state["player_position"]
        == sc.campaign.world_state["meta"]["current_location"]
    )
    assert "npc_speaks" not in sc.unsupported


def test_empty_scenarios_have_an_attack_player_stimulus() -> None:
    assert "attack_player" not in scenarios.load("empty").unsupported
    assert "attack_player" not in scenarios.load("empty-conflict").unsupported
    assert "attack_player" not in scenarios.load("empty-conflict-it").unsupported


def test_overlay_inherits_the_captured_state_and_moves_only_its_language() -> None:
    base = scenarios.load("debug-thornhaven")
    overlay = scenarios.load("debug-thornhaven-it")

    assert overlay.name == "debug-thornhaven-it"
    assert overlay.language == "it"
    assert overlay.campaign.world_state == base.campaign.world_state
    assert overlay.stimuli["npc_speaks"].player != base.stimuli["npc_speaks"].player
    # Untouched probes still inherit the base stimulus.
    assert (
        overlay.stimuli["npc_followup"].npc_dialogue == base.stimuli["npc_followup"].npc_dialogue
    )


def test_coherent_and_conflict_travel_cases_preserve_the_same_mechanical_inputs() -> None:
    captured = scenarios.load("debug-shrine")
    coherent = scenarios.load("travel-coherent")
    conflict = scenarios.load("travel-conflict")

    assert coherent.name == "travel-coherent" and conflict.name == "travel-conflict"
    for case in (coherent, conflict):
        assert vars(case.campaign) == vars(captured.campaign)
        assert case.stimuli == captured.stimuli
        assert case.summary_context == captured.summary_context
        assert case.global_summary == captured.global_summary
        assert case.recall == captured.recall
    assert coherent.reconstructed is True
    assert conflict.reconstructed is False
    assert conflict.history == captured.history
    assert coherent.history and coherent.history != captured.history
    assert "You stand at the Shrine of First Light" in coherent.history[-1]["content"]
    assert "You stand at the threshold" in str(conflict.history)


def test_travel_cases_send_identical_prompt_tools_and_action_but_different_history() -> None:
    from eval.support.live_calls import dm_request

    from app.ai.providers.local import provider_kwargs
    from app.ai.router import ModelConfig

    config = ModelConfig("openrouter", "model:free", 60000)
    coherent = provider_kwargs(
        dm_request(scenarios.load("travel-coherent"), "travel_move", config), "openrouter"
    )[0]
    conflict = provider_kwargs(
        dm_request(scenarios.load("travel-conflict"), "travel_move", config), "openrouter"
    )[0]
    coherent_messages = coherent["messages"]
    conflict_messages = conflict["messages"]

    assert coherent["messages"][0] == conflict["messages"][0]
    assert coherent["tools"] == conflict["tools"]
    assert coherent_messages != conflict_messages
    action = "I follow the forest path east toward Thornhaven."
    assert str(coherent_messages[-1]["content"]).startswith(action)
    assert str(conflict_messages[-1]["content"]).startswith(action)
    assert 'location="Shrine of First Light"' in str(coherent_messages[-1]["content"])
    assert any(tool["function"]["name"] == "move_to" for tool in coherent["tools"])


def test_long_coherent_travel_is_ten_realistically_sized_turns_with_the_same_inputs() -> None:
    from eval.support.live_calls import dm_request

    from app.ai.router import ModelConfig

    short = scenarios.load("travel-coherent")
    long = scenarios.load("travel-coherent-long")
    assert long.name == "travel-coherent-long"
    assert long.reconstructed is True
    assert vars(long.campaign) == vars(short.campaign)
    assert long.stimuli == short.stimuli
    assert long.summary_context == short.summary_context
    assert long.global_summary == short.global_summary
    assert long.recall == short.recall
    assert len(long.history) == 20
    assert [message["role"] for message in long.history] == ["user", "assistant"] * 10
    assert all(1000 <= len(message["content"]) <= 1800 for message in long.history[1::2])

    from app.ai.providers.local import provider_kwargs

    config = ModelConfig("openrouter", "model:free", 60000)
    short_request = provider_kwargs(dm_request(short, "travel_move", config), "openrouter")[0]
    long_request = provider_kwargs(dm_request(long, "travel_move", config), "openrouter")[0]
    assert short_request["messages"][0] == long_request["messages"][0]
    assert short_request["tools"] == long_request["tools"]
    assert short_request["messages"][-1] == long_request["messages"][-1]


def test_empty_scenario_builds_a_prompt_with_the_current_hp_shape() -> None:
    from app.ai.prompts.dm import build_dm_system_prompt

    sc = scenarios.load("empty")
    prompt = build_dm_system_prompt(sc.campaign)  # type: ignore[arg-type]

    assert 'hp="unharmed"' in prompt


def test_build_uses_configured_raw_turns_and_preserves_authored_window(monkeypatch) -> None:
    monkeypatch.setattr(
        scenario_build,
        "load_world",
        lambda _: SimpleNamespace(nodes={}, edges={}, npcs={}),
    )
    monkeypatch.setattr(scenario_build, "replay", lambda *_: ({}, {}, {}, {}, 0))
    monkeypatch.setattr(
        scenario_build,
        "configured_memory_policy",
        lambda: SimpleNamespace(raw_turns=7),
        raising=False,
    )
    meta = {
        "name": "test",
        "turns": 1,
        "language": "en",
        "world": {"slug": "test"},
        "character": {},
        "start": {"location": "test", "time_of_day": "day", "weather": "clear"},
    }
    turns = [{"n": 1, "player": "go", "dm": "You go."}]

    default = scenario_build.assemble(meta, turns, {}, None)
    authored = scenario_build.assemble(meta, turns, {"active_window_turns": 4}, None)
    authored_zero = scenario_build.assemble(meta, turns, {"active_window_turns": 0}, None)
    monkeypatch.setattr(
        scenario_build,
        "configured_memory_policy",
        lambda: SimpleNamespace(raw_turns=0),
    )
    configured_zero = scenario_build.assemble(meta, turns, {}, None)

    assert default["meta"]["active_window_turns"] == 7
    assert authored["meta"]["active_window_turns"] == 4
    assert authored_zero["meta"]["active_window_turns"] == 0
    assert configured_zero["meta"]["active_window_turns"] == 0
    assert configured_zero["history"] == []


def test_build_history_with_zero_window_is_empty() -> None:
    assert scenario_build.build_history([{"n": 1, "player": "go", "dm": "You go."}], 0) == []
