from __future__ import annotations

"""JSON-schema style tool metadata for LLM registration / observability (execution remains YAML-driven)."""

TOOL_JSON_SCHEMAS: dict[str, dict[str, object]] = {
    "crm_log_touch": {
        "type": "function",
        "name": "crm_log_touch",
        "description": "Log a CRM touch for the current lead conversation stage.",
        "parameters": {
            "type": "object",
            "properties": {
                "lead_id": {"type": "string", "description": "Optional lead identifier"},
                "stage": {"type": "string", "description": "Pipeline stage label"},
                "note": {"type": "string", "description": "Optional free-form note"},
            },
            "required": ["stage"],
            "additionalProperties": False,
        },
    },
    "schedule_meeting": {
        "type": "function",
        "name": "schedule_meeting",
        "description": "Schedule a meeting invite to the provided email.",
        "parameters": {
            "type": "object",
            "properties": {
                "email": {"type": "string", "description": "Invitee email"},
                "slot_hint": {"type": "string", "description": "Optional preferred slot text"},
            },
            "required": ["email"],
            "additionalProperties": False,
        },
    },
    "escalate_human": {
        "type": "function",
        "name": "escalate_human",
        "description": "Escalate the conversation to a human with a reason.",
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {"type": "string"},
                "summary": {"type": "string"},
            },
            "required": ["reason"],
            "additionalProperties": False,
        },
    },
}


def schemas_for_tools(tool_ids: frozenset[str]) -> list[dict[str, object]]:
    return [TOOL_JSON_SCHEMAS[t] for t in sorted(tool_ids) if t in TOOL_JSON_SCHEMAS]
