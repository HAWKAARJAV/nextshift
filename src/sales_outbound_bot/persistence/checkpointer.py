from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from sales_outbound_bot.settings import Settings


@asynccontextmanager
async def build_async_checkpointer(settings: Settings) -> AsyncIterator[BaseCheckpointSaver]:
    """Async checkpointer for worker-safe `ainvoke` / `astream` (Postgres saver can swap in later)."""
    if settings.checkpoint_backend == "memory":
        yield MemorySaver()
        return

    settings.ensure_runtime_paths()
    try:
        async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path)) as saver:
            yield saver
    except Exception as exc:  # pragma: no cover - depends on sqlite/runtime environment
        raise RuntimeError(
            f"Failed to initialize SQLite checkpoint backend at {settings.checkpoint_path}. "
            "Check that the path is writable or switch SALES_BOT_CHECKPOINT_BACKEND=memory for local runs."
        ) from exc


def describe_checkpoint_backend(settings: Settings) -> dict[str, Any]:
    return {
        "backend": settings.checkpoint_backend,
        "path": str(settings.checkpoint_path) if settings.checkpoint_backend == "sqlite" else None,
    }
