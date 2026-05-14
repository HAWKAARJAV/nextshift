from __future__ import annotations

import uuid
from typing import Any, Callable

from pydantic import BaseModel, Field


class CrmTouchInput(BaseModel):
    lead_id: str | None = None
    stage: str
    note: str | None = None


class ScheduleMeetingInput(BaseModel):
    email: str
    slot_hint: str | None = None


class EscalateHumanInput(BaseModel):
    reason: str
    summary: str | None = None


ToolHandler = Callable[[dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]]


def crm_log_touch(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = CrmTouchInput.model_validate(args)
    event_id = str(uuid.uuid4())
    trace = {"tool": "crm_log_touch", "stage": payload.stage, "lead_id": payload.lead_id, "event_id": event_id}
    return {"ok": True, "event_id": event_id, "stage": payload.stage}, trace


def schedule_meeting(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = ScheduleMeetingInput.model_validate(args)
    invite_id = str(uuid.uuid4())
    trace = {
        "tool": "schedule_meeting",
        "email": payload.email,
        "slot_hint": payload.slot_hint,
        "invite_id": invite_id,
    }
    return {"ok": True, "invite_id": invite_id}, trace


def escalate_human(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = EscalateHumanInput.model_validate(args)
    ticket = str(uuid.uuid4())
    trace = {"tool": "escalate_human", "ticket": ticket, "reason": payload.reason}
    return {"ok": True, "ticket": ticket}, trace


TOOL_REGISTRY: dict[str, ToolHandler] = {
    "crm_log_touch": crm_log_touch,
    "schedule_meeting": schedule_meeting,
    "escalate_human": escalate_human,
}


def list_registered_tool_ids() -> frozenset[str]:
    return frozenset(TOOL_REGISTRY.keys())


def interpolate_params(raw: dict[str, Any], slots: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
            slot_key = value[2:-2].strip()
            out[key] = slots.get(slot_key, "")
        else:
            out[key] = value
    return out
