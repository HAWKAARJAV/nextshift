from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from sales_outbound_bot.script.model import OutboundScript


class ScriptCompileError(ValueError):
    """Raised when a script fails structural validation."""


class CompiledScript(BaseModel):
    """Validated outbound script ready for runtime wiring."""

    model_config = ConfigDict(frozen=True)

    script: OutboundScript
    source_path: Path | None = None

    @property
    def version(self) -> str:
        return self.script.version

    @property
    def entry_node(self) -> str:
        return self.script.entry_node

    @property
    def nodes(self):
        return self.script.nodes


def compile_outbound_script(
    script: OutboundScript,
    *,
    available_tool_ids: frozenset[str],
    source_path: Path | None = None,
) -> CompiledScript:
    """Validate graph structure and tool references; fail fast on misconfiguration."""
    errors: list[str] = []
    node_ids = frozenset(script.nodes.keys())

    if script.entry_node not in script.nodes:
        errors.append(f"entry_node {script.entry_node!r} is not defined in nodes")

    for node_id, node in script.nodes.items():
        if not node.allowed_intents and node.transitions:
            errors.append(
                f"node {node_id!r}: allowed_intents is empty but transitions exist "
                "(add intents or remove transitions)"
            )
        for spec in node.tools:
            if spec.id not in available_tool_ids:
                errors.append(
                    f"node {node_id!r}: tool {spec.id!r} is not registered "
                    f"(available: {sorted(available_tool_ids)})"
                )
        for intent, target in node.transitions.items():
            if target not in node_ids:
                errors.append(
                    f"node {node_id!r}: transition {intent!r} -> {target!r} references unknown node"
                )

    # Reachability sanity: warn-only via simple note — full cycle detection optional
    if errors:
        raise ScriptCompileError("Script validation failed:\n- " + "\n- ".join(errors))

    return CompiledScript(script=script, source_path=source_path)


def load_and_compile_script(
    path: Path,
    *,
    available_tool_ids: frozenset[str],
) -> CompiledScript:
    script = OutboundScript.load(path)
    return compile_outbound_script(script, available_tool_ids=available_tool_ids, source_path=path)
