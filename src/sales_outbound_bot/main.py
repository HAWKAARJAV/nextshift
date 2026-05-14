from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pydantic import BaseModel, Field, ValidationError

from sales_outbound_bot.graph import build_graph, load_script_and_settings
from sales_outbound_bot.logging_config import configure_logging
from sales_outbound_bot.persistence import build_async_checkpointer, describe_checkpoint_backend
from sales_outbound_bot.settings import Settings
from sales_outbound_bot.state import new_thread_id


class CreateConversationResponse(BaseModel):
    thread_id: str
    opening: str | None = None
    current_node: str | None = None
    script_version: str | None = None


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class MessageResponse(BaseModel):
    thread_id: str
    reply: str | None
    current_node: str | None
    script_version: str | None
    slots: dict[str, str]
    tool_trace: list[dict[str, Any]]
    fast_path: bool | None = None
    rolling_summary: str | None = None


def _serialize_message(message: BaseMessage) -> dict[str, Any]:
    if isinstance(message, HumanMessage):
        role = "human"
    elif isinstance(message, AIMessage):
        role = "assistant"
    else:
        role = message.type
    content = message.content
    if not isinstance(content, str):
        content = json.dumps(content)
    return {"role": role, "content": content}


def _patch_for_sse(patch: dict[str, Any]) -> dict[str, Any]:
    """Make graph update patches JSON-safe for SSE (avoid dumping full LC objects)."""
    safe: dict[str, Any] = {}
    for key, value in patch.items():
        if key == "messages" and isinstance(value, list):
            safe[key] = [_serialize_message(m) for m in value if isinstance(m, BaseMessage)]
        else:
            safe[key] = value
    return safe


class AppState:
    def __init__(self) -> None:
        self.graph = None
        self.settings: Settings | None = None


STATE = AppState()


def _format_startup_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return f"Invalid environment configuration:\n{exc}"
    return str(exc)


def _build_runtime(settings: Settings | None = None) -> tuple[Any, Settings]:
    try:
        compiled, resolved_settings = load_script_and_settings(settings=settings)
    except Exception as exc:
        raise RuntimeError(_format_startup_error(exc)) from exc
    configure_logging(resolved_settings)
    workflow = build_graph(compiled, resolved_settings)
    return workflow, resolved_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            workflow, resolved_settings = _build_runtime(settings)
            logging.getLogger(__name__).info(
                "startup",
                extra={
                    "structured": {
                        **describe_checkpoint_backend(resolved_settings),
                        "script": str(resolved_settings.script_path),
                    }
                },
            )
            async with build_async_checkpointer(resolved_settings) as checkpointer:
                STATE.graph = workflow.compile(checkpointer=checkpointer)
                STATE.settings = resolved_settings
                yield
        except Exception as exc:
            logging.basicConfig(level=logging.INFO)
            logging.getLogger(__name__).exception("startup_failed: %s", _format_startup_error(exc))
            raise RuntimeError(
                "Application startup failed. Review the error above and check .env.example for working local defaults."
            ) from exc
        finally:
            STATE.graph = None
            STATE.settings = None

    application = FastAPI(title="Sales Outbound Bot", version="0.1.0", lifespan=lifespan)
    application.include_router(router)
    return application


router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/v1/conversations", response_model=CreateConversationResponse)
async def create_conversation() -> CreateConversationResponse:
    if STATE.graph is None:
        raise HTTPException(status_code=503, detail="Graph not ready")
    thread_id = new_thread_id()
    config = {"configurable": {"thread_id": thread_id}}
    result = await STATE.graph.ainvoke({}, config)
    opening = None
    for message in reversed(list(result.get("messages") or [])):
        if isinstance(message, AIMessage):
            content = message.content
            opening = content if isinstance(content, str) else json.dumps(content)
            break
    return CreateConversationResponse(
        thread_id=thread_id,
        opening=opening,
        current_node=result.get("current_node"),
        script_version=result.get("script_version"),
    )


@router.post("/v1/conversations/{thread_id}/messages", response_model=MessageResponse)
async def append_message(thread_id: str, body: MessageRequest) -> MessageResponse:
    if STATE.graph is None:
        raise HTTPException(status_code=503, detail="Graph not ready")
    config = {"configurable": {"thread_id": thread_id}}
    result = await STATE.graph.ainvoke(
        {"messages": [HumanMessage(content=body.text)]},
        config,
    )
    reply = None
    for message in reversed(list(result.get("messages") or [])):
        if isinstance(message, AIMessage):
            content = message.content
            reply = content if isinstance(content, str) else json.dumps(content)
            break
    return MessageResponse(
        thread_id=thread_id,
        reply=reply,
        current_node=result.get("current_node"),
        script_version=result.get("script_version"),
        slots=dict(result.get("slots") or {}),
        tool_trace=list(result.get("tool_trace") or []),
        fast_path=result.get("fast_path"),
        rolling_summary=result.get("rolling_summary"),
    )


@router.post("/v1/conversations/{thread_id}/messages/stream")
async def append_message_stream(thread_id: str, body: MessageRequest) -> StreamingResponse:
    if STATE.graph is None:
        raise HTTPException(status_code=503, detail="Graph not ready")
    config = {"configurable": {"thread_id": thread_id}}

    async def event_stream() -> AsyncIterator[bytes]:
        async for chunk in STATE.graph.astream(
            {"messages": [HumanMessage(content=body.text)]},
            config,
            stream_mode="updates",
        ):
            for node, patch in chunk.items():
                if not isinstance(patch, dict):
                    continue
                payload = {"event": "node_completed", "node": node, "data": _patch_for_sse(patch)}
                yield ("data: " + json.dumps(payload, default=str) + "\n\n").encode("utf-8")

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/v1/conversations/{thread_id}")
async def get_conversation(thread_id: str) -> dict[str, Any]:
    if STATE.graph is None:
        raise HTTPException(status_code=503, detail="Graph not ready")
    config = {"configurable": {"thread_id": thread_id}}
    snap = await STATE.graph.aget_state(config)
    if snap is None or snap.values is None:
        raise HTTPException(status_code=404, detail="Unknown thread")
    values = snap.values
    return {
        "thread_id": thread_id,
        "current_node": values.get("current_node"),
        "script_version": values.get("script_version"),
        "slots": dict(values.get("slots") or {}),
        "tool_trace": list(values.get("tool_trace") or []),
        "rolling_summary": values.get("rolling_summary"),
        "memory_turns": list(values.get("memory_turns") or []),
        "messages": [_serialize_message(m) for m in values.get("messages") or []],
    }


def run() -> None:
    import uvicorn

    uvicorn.run("sales_outbound_bot.main:app", host="0.0.0.0", port=8000, reload=False)


app = create_app()
