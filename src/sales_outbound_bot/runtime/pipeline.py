from __future__ import annotations

import logging
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage

from sales_outbound_bot.memory import append_summary_line, append_turns
from sales_outbound_bot.runtime.intent_heuristics import heuristic_intent
from sales_outbound_bot.script.compiler import CompiledScript
from sales_outbound_bot.settings import Settings
from sales_outbound_bot.state import GraphState, latest_user_text, render_template
from sales_outbound_bot.tools import TOOL_REGISTRY, ToolExecutionError, execute_tool, interpolate_params

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
DAY_TOKENS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "tomorrow",
    "next week",
    "this week",
)


def classify_with_llm(text: str, allowed: list[str], settings: Settings) -> str:
    try:
        from langchain_openai import ChatOpenAI
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("Install the `llm` extra to enable OpenAI classification.") from exc

    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")

    model = ChatOpenAI(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        temperature=0,
    )
    prompt = (
        "You label a single user intent for a sales call script. "
        f"Allowed intents: {allowed}. "
        "Reply with exactly one token from the allowed list.\n"
        f"User: {text}"
    )
    response = model.invoke(prompt)
    label = str(response.content).strip().split()[0]
    return label if label in allowed else "unclear"


def make_nodes(compiled: CompiledScript, settings: Settings):
    script = compiled.script

    def bootstrap(state: GraphState) -> dict[str, Any]:
        messages = list(state.messages or [])
        if any(isinstance(m, AIMessage) for m in messages):
            return {}
        slots = dict(state.slots or {})
        text = render_template(script.template_for(script.entry_node), slots)
        logger.info(
            "graph_bootstrap",
            extra={"structured": {"entry_node": script.entry_node, "script_version": script.version}},
        )
        return {
            "messages": [AIMessage(content=text)],
            "current_node": script.entry_node,
            "script_version": script.version,
            "slots": slots,
            "tool_trace": list(state.tool_trace or []),
        }

    def classify_intent(state: GraphState) -> dict[str, Any]:
        messages = list(state.messages or [])
        text = latest_user_text(messages)
        node_id = state.current_node or script.entry_node
        node = script.nodes[node_id]
        allowed = list(node.allowed_intents)
        if not text:
            return {"last_intent": None, "last_user_text": ""}
        fast_path = True
        intent = heuristic_intent(text, allowed)
        if settings.openai_api_key and intent == "unclear":
            try:
                intent = classify_with_llm(text, allowed, settings)
                fast_path = False
            except Exception:
                intent = "unclear"
                fast_path = True
        if intent not in allowed:
            intent = node.transitions.get("default", "unclear")
        logger.info(
            "intent_classified",
            extra={
                "structured": {
                    "node_id": node_id,
                    "intent": intent,
                    "fast_path": fast_path,
                }
            },
        )
        return {"last_intent": intent, "last_user_text": text, "fast_path": fast_path}

    def apply_transition(state: GraphState) -> dict[str, Any]:
        node_id = state.current_node or script.entry_node
        intent = state.last_intent
        slots = dict(state.slots or {})
        trace = list(state.tool_trace or [])

        if intent is None:
            return {"tool_trace": trace}

        current = script.nodes[node_id]
        next_node = current.transitions.get(
            intent or "",
            current.transitions.get("default", node_id),
        )

        # Slot-aware booking: YAML may point at confirm_booking, but we need an email first.
        if (
            next_node == "confirm_booking"
            and intent in ("meeting_accept", "accept_slot")
            and not (str(slots.get("email") or "").strip())
            and "collect_booking_email" in script.nodes
        ):
            next_node = "collect_booking_email"

        if next_node == node_id:
            return {"tool_trace": trace, "slots": slots}

        def run_tools_for(node_name: str, phase: str) -> None:
            spec = script.nodes[node_name]
            for call in spec.tools:
                if call.when != phase:
                    continue
                handler = TOOL_REGISTRY.get(call.id)
                if not handler:
                    trace.append({"tool": call.id, "error": "unknown_tool"})
                    continue
                args = interpolate_params(call.params, slots)
                try:
                    result, entry = execute_tool(call.id, handler, args, settings=settings)
                    trace.append({**entry, "result": result})
                except ToolExecutionError as exc:
                    trace.append({"tool": call.id, "error": str(exc), "args": args})
                except Exception as exc:  # pragma: no cover - defensive
                    trace.append({"tool": call.id, "error": str(exc), "args": args})

        run_tools_for(node_id, "on_exit")
        run_tools_for(next_node, "on_enter")

        trace.append(
            {
                "trace_type": "transition",
                "from_node": node_id,
                "to_node": next_node,
                "intent": intent,
            }
        )

        logger.info(
            "graph_transition",
            extra={"structured": {"from": node_id, "to": next_node, "intent": intent}},
        )
        return {"current_node": next_node, "slots": slots, "tool_trace": trace}

    def compose_reply(state: GraphState) -> dict[str, Any]:
        if state.last_intent is None:
            return {}
        node_id = state.current_node or script.entry_node
        slots = dict(state.slots or {})
        template = script.template_for(node_id)
        text = render_template(template, slots).strip()
        if not text:
            return {}
        user_text = state.last_user_text or latest_user_text(list(state.messages or []))
        turns = append_turns(
            list(state.memory_turns or []),
            user_text=user_text,
            assistant_text=text,
            settings=settings,
        )
        summary = append_summary_line(
            state.rolling_summary or "",
            node_id=node_id,
            intent=state.last_intent,
            user_text=user_text,
            settings=settings,
        )
        return {
            "messages": [AIMessage(content=text)],
            "memory_turns": turns,
            "rolling_summary": summary,
        }

    def fill_slots(state: GraphState) -> dict[str, Any]:
        text = latest_user_text(list(state.messages or []))
        slots = dict(state.slots or {})
        if text:
            slots["utterance_snippet"] = text.strip()[:240]
        match = EMAIL_RE.search(text)
        if match:
            slots["email"] = match.group(0)
        lowered = text.lower()
        if not slots.get("preferred_time"):
            for token in DAY_TOKENS:
                if token in lowered:
                    slots["preferred_time"] = token
                    break
        if not slots.get("preferred_time"):
            for token in ("morning", "afternoon", "evening"):
                if token in lowered:
                    slots["preferred_time"] = token
                    break
        return {"slots": slots}

    def prune_transcript(state: GraphState) -> dict[str, Any]:
        msgs = list(state.messages or [])
        max_keep = settings.transcript_max_messages
        if len(msgs) <= max_keep:
            return {}
        to_remove = msgs[:-max_keep]
        removals = [RemoveMessage(id=m.id) for m in to_remove if getattr(m, "id", None)]
        if not removals:
            return {}
        logger.info(
            "transcript_pruned",
            extra={"structured": {"removed": len(removals), "kept": max_keep}},
        )
        return {"messages": removals}

    return bootstrap, fill_slots, classify_intent, apply_transition, compose_reply, prune_transcript


def should_handle_user(state: GraphState) -> str:
    messages = list(state.messages or [])
    if not messages:
        return "wait"
    if isinstance(messages[-1], HumanMessage):
        return "continue"
    return "wait"
