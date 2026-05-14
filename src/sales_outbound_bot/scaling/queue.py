from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class SessionJobQueue(Protocol):
    """Redis-ready abstraction: enqueue opaque session jobs for horizontal workers."""

    async def enqueue(self, payload: dict[str, Any]) -> str:
        """Return job id."""
        ...

    async def acknowledge(self, job_id: str) -> None:
        ...


class InMemorySessionQueue:
    """Development placeholder; swap for Redis Streams / RQ / Celery."""

    def __init__(self) -> None:
        self._seq = 0

    async def enqueue(self, payload: dict[str, Any]) -> str:
        self._seq += 1
        return f"mem-{self._seq}"

    async def acknowledge(self, job_id: str) -> None:
        return None
