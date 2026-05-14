from __future__ import annotations

from pathlib import Path

from langgraph.graph import END, START, StateGraph

from sales_outbound_bot.runtime.pipeline import make_nodes, should_handle_user
from sales_outbound_bot.script import CompiledScript, load_and_compile_script
from sales_outbound_bot.settings import Settings, get_settings
from sales_outbound_bot.state import GraphState
from sales_outbound_bot.tools import list_registered_tool_ids


def build_graph(compiled: CompiledScript, settings: Settings) -> StateGraph:
    bootstrap, fill_slots, classify_intent, apply_transition, compose_reply, prune_transcript = make_nodes(
        compiled,
        settings,
    )

    graph = StateGraph(GraphState)
    graph.add_node("bootstrap", bootstrap)
    graph.add_node("fill_slots", fill_slots)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("apply_transition", apply_transition)
    graph.add_node("compose_reply", compose_reply)
    graph.add_node("prune_transcript", prune_transcript)

    graph.add_edge(START, "bootstrap")
    graph.add_conditional_edges(
        "bootstrap",
        should_handle_user,
        {"continue": "fill_slots", "wait": END},
    )
    graph.add_edge("fill_slots", "classify_intent")
    graph.add_edge("classify_intent", "apply_transition")
    graph.add_edge("apply_transition", "compose_reply")
    graph.add_edge("compose_reply", "prune_transcript")
    graph.add_edge("prune_transcript", END)

    return graph


def load_script_and_settings(
    script_path: Path | None = None,
    checkpoint_path: Path | None = None,
    settings: Settings | None = None,
) -> tuple[CompiledScript, Settings]:
    settings = settings or get_settings()
    if script_path:
        settings.script_path = script_path
    if checkpoint_path:
        settings.checkpoint_path = checkpoint_path
    compiled = load_and_compile_script(settings.script_path, available_tool_ids=list_registered_tool_ids())
    return compiled, settings
