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
    assert state["script_version"] == "2"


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


def test_flow_a_competitor_stack():
    """HubSpot / existing stack routes to competitor handler with objection trace."""
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "flow-a"}}
    graph.invoke({}, config)
    graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    state = graph.invoke(
        {"messages": [HumanMessage(content="We already use HubSpot internally.")]},
        config,
    )
    assert state["current_node"] == "handle_competitor"
    trace = state.get("tool_trace") or []
    assert any(e.get("tool") == "log_objection" for e in trace)
    assert any(e.get("objection_type") == "competitor_stack" for e in trace if e.get("tool") == "log_objection")


def test_flow_b_pricing_objection():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "flow-b"}}
    graph.invoke({}, config)
    graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    state = graph.invoke(
        {"messages": [HumanMessage(content="Pricing will probably be difficult for us.")]},
        config,
    )
    assert state["current_node"] == "handle_pricing"
    trace = state.get("tool_trace") or []
    assert any(e.get("tool") == "log_objection" for e in trace)


def test_flow_c_booking_without_email_then_confirm():
    """Wednesday + book it without email uses collect_booking_email glue; then schedule runs."""
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "flow-c"}}
    graph.invoke({}, config)
    graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    graph.invoke(
        {"messages": [HumanMessage(content="Yes, we are actively looking at this quarter.")]},
        config,
    )
    state = graph.invoke(
        {"messages": [HumanMessage(content="Wednesday works. Book it.")]},
        config,
    )
    assert state["current_node"] == "collect_booking_email"
    assert any(e.get("tool") == "update_lead_status" for e in state.get("tool_trace") or [])
    state = graph.invoke(
        {"messages": [HumanMessage(content="Use alex@example.com")]},
        config,
    )
    assert state["current_node"] == "confirm_booking"
    assert state["slots"].get("email") == "alex@example.com"
    assert any(e.get("tool") == "schedule_meeting" for e in state.get("tool_trace") or [])


def test_flow_d_hesitant_clarification():
    compiled, settings = load_script_and_settings()
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "flow-d"}}
    graph.invoke({}, config)
    graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)
    state = graph.invoke(
        {"messages": [HumanMessage(content="Maybe, depends what this is about.")]},
        config,
    )
    assert state["current_node"] == "clarify_interest"
    assert "timing" in state["messages"][-1].content.lower() or "budget" in state["messages"][-1].content.lower()
