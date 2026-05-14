from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class ToolCallSpec(BaseModel):
    id: str
    when: Literal["on_enter", "on_exit"] = "on_enter"
    params: dict[str, Any] = Field(default_factory=dict)


class ScriptNode(BaseModel):
    description: str | None = None
    allowed_intents: list[str] = Field(default_factory=list)
    templates: dict[str, str] = Field(default_factory=dict)
    transitions: dict[str, str] = Field(default_factory=dict)
    required_slots: list[str] = Field(default_factory=list)
    tools: list[ToolCallSpec] = Field(default_factory=list)


class OutboundScript(BaseModel):
    version: str
    entry_node: str
    nodes: dict[str, ScriptNode]

    @classmethod
    def load(cls, path: Path) -> OutboundScript:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls.model_validate(raw)

    def template_for(self, node_id: str, variant: str = "default") -> str:
        node = self.nodes[node_id]
        return node.templates.get(variant) or node.templates.get("default", "")
