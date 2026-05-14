from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from sales_outbound_bot.graph import build_graph, load_script_and_settings


def test_bootstrap_opener():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-a"}}
    state = graph.invoke({}, config)
    last = state["messages"][-1]
    assert isinstance(last, AIMessage)
    assert "Acme" in last.content
    assert state["current_node"] == "intro"


def test_positive_path_advances_script():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-b"}}
    graph.invoke({}, config)
    state = graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    assert state["current_node"] == "qualify_need"
    assert isinstance(state["messages"][-1], AIMessage)
    assert "actively" in state["messages"][-1].content.lower()


def test_meeting_path_runs_tools():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-c"}}
    graph.invoke({}, config)
    graph.invoke({"messages": [HumanMessage(content="Sure, go ahead.")]}, config)
    state = graph.invoke(
        {"messages": [HumanMessage(content="Yes, we are actively looking at this quarter.")]},
        config,
    )
    assert state["current_node"] == "offer_meeting"
    state = graph.invoke(
        {
            "messages": [
                HumanMessage(content="Sounds good — send it to alex@example.com for Tuesday morning.")
            ]
        },
        config,
    )
    assert state["current_node"] == "confirm_booking"
    assert state["slots"].get("email") == "alex@example.com"
    assert any(entry.get("tool") == "schedule_meeting" for entry in state.get("tool_trace") or [])


def test_rolling_memory_populated():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-mem"}}
    graph.invoke({}, config)
    state = graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    assert state.get("rolling_summary")
    assert state.get("memory_turns")
