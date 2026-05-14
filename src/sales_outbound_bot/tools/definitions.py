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


class UpdateLeadStatusInput(BaseModel):
    lead_id: str | None = None
    status: str
    note: str | None = None


class LogObjectionInput(BaseModel):
    lead_id: str | None = None
    objection_type: str
    detail: str | None = None


class CreateFollowupTaskInput(BaseModel):
    lead_id: str | None = None
    title: str
    due_hint: str | None = None


ToolHandler = Callable[[dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]]


def crm_log_touch(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = CrmTouchInput.model_validate(args)
    event_id = str(uuid.uuid4())
    trace = {
        "tool": "crm_log_touch",
        "stage": payload.stage,
        "lead_id": payload.lead_id,
        "event_id": event_id,
    }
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


def update_lead_status(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = UpdateLeadStatusInput.model_validate(args)
    row_id = str(uuid.uuid4())
    trace = {
        "tool": "update_lead_status",
        "status": payload.status,
        "lead_id": payload.lead_id,
        "note": payload.note,
        "row_id": row_id,
    }
    return {"ok": True, "row_id": row_id, "status": payload.status}, trace


def log_objection(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = LogObjectionInput.model_validate(args)
    oid = str(uuid.uuid4())
    trace = {
        "tool": "log_objection",
        "objection_type": payload.objection_type,
        "detail": (payload.detail or "")[:500],
        "lead_id": payload.lead_id,
        "objection_id": oid,
    }
    return {"ok": True, "objection_id": oid}, trace


def create_followup_task(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = CreateFollowupTaskInput.model_validate(args)
    task_id = str(uuid.uuid4())
    trace = {
        "tool": "create_followup_task",
        "title": payload.title,
        "due_hint": payload.due_hint,
        "lead_id": payload.lead_id,
        "task_id": task_id,
    }
    return {"ok": True, "task_id": task_id}, trace


TOOL_REGISTRY: dict[str, ToolHandler] = {
    "crm_log_touch": crm_log_touch,
    "schedule_meeting": schedule_meeting,
    "escalate_human": escalate_human,
    "update_lead_status": update_lead_status,
    "log_objection": log_objection,
    "create_followup_task": create_followup_task,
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
