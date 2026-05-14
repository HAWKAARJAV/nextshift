import pytest

from sales_outbound_bot.script import OutboundScript, ScriptCompileError, ScriptNode, ToolCallSpec, compile_outbound_script
from sales_outbound_bot.tools import list_registered_tool_ids


def test_compile_rejects_unknown_tool():
    script = OutboundScript(
        version="x",
        entry_node="a",
        nodes={
            "a": ScriptNode(
                allowed_intents=["yes"],
                templates={"default": "hi"},
                transitions={"yes": "b"},
                tools=[ToolCallSpec(id="does_not_exist")],
            ),
            "b": ScriptNode(
                allowed_intents=["yes"],
                templates={"default": "bye"},
                transitions={"yes": "a"},
            ),
        },
    )
    with pytest.raises(ScriptCompileError):
        compile_outbound_script(script, available_tool_ids=list_registered_tool_ids())


def test_default_script_compiles():
    from sales_outbound_bot.graph import load_script_and_settings

    compiled, _ = load_script_and_settings()
    assert compiled.version
    assert compiled.entry_node in compiled.script.nodes
