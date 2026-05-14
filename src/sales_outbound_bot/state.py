from __future__ import annotations

import json
import re
import uuid
from typing import Annotated, Any, Sequence

from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, ConfigDict, Field


class GraphState(BaseModel):
    """Typed graph state; LangGraph merges partial dict updates from each node."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    script_version: str | None = None
    current_node: str | None = None
    slots: dict[str, str] = Field(default_factory=dict)
    last_intent: str | None = None
    last_user_text: str = ""
    tool_trace: list[dict[str, Any]] = Field(default_factory=list)
    fast_path: bool | None = None
    rolling_summary: str = ""
    memory_turns: list[dict[str, str]] = Field(default_factory=list)


def latest_user_text(messages: Sequence[BaseMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            content = message.content
            return content if isinstance(content, str) else json.dumps(content)
    return ""


def render_template(template: str, slots: dict[str, str], extras: dict[str, str] | None = None) -> str:
    merged = {
        **{
            "company": "Acme",
            "topic": "pipeline automation",
            "value_prop": "cut manual CRM work",
        },
        **slots,
    }
    if extras:
        merged.update(extras)

    def repl(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        return merged.get(key, match.group(0))

    return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", repl, template)


def new_thread_id() -> str:
    return str(uuid.uuid4())
