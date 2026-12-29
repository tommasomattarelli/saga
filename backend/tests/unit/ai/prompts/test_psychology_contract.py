from app.ai.prompts.npc import build_npc_system_prompt
from app.ai.prompts.obligations import compose_obligations
from app.ai.tools.dm_tools import get_tool


def test_actor_contract_teaches_semantic_shift_and_explicit_no_op():
    system = build_npc_system_prompt()

    assert "axis_changes" in system
    assert '{"key": "trust", "value":' in system
    assert "GOOD" in system and "BAD" in system
    assert "empty" in system.lower()
    assert "every hit" in system.lower() or "automatic" in system.lower()
    assert "The strict native response schema is active" in system
    assert "Use this array form by default; do not switch representation on your own" in system


def test_dm_obligations_cover_standalone_psychology_and_actor_fallback():
    text = compose_obligations({"change_npc_psychology", "invoke_npc"})

    assert "change_npc_psychology" in text
    assert "invoke_npc" in text
    assert "instead of invoke_npc" in text and "never in addition to it" in text
    assert "next turn" in text
    assert "already applied by the actor" in text
    assert "empty" in text.lower()
    assert "GOOD" in text and "BAD" in text
    assert "applies the shift twice" in text
    assert "no automatic" in text.lower() or "not automatic" in text.lower()


def test_tool_descriptions_state_standalone_and_no_op_semantics():
    psychology = get_tool("change_npc_psychology")
    invoke = get_tool("invoke_npc")
    assert psychology is not None and invoke is not None

    psych_desc = psychology.tool_description()
    invoke_desc = invoke.tool_description()

    assert "meaningful" in psych_desc.lower()
    assert "instead of invoke_npc" in psych_desc
    assert "next turn" in psych_desc
    assert "empty" in invoke_desc.lower() or "no change" in invoke_desc.lower()
    assert "Do not also call change_npc_psychology" in invoke_desc
