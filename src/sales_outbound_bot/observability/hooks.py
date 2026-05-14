from __future__ import annotations

from collections.abc import Callable
from typing import Any


class ToolSpanHooks:
    """Optional hooks for LangSmith / metrics (no-op by default)."""

    def on_tool_start(self, tool_id: str, args: dict[str, Any], *, attempt: int) -> None:
        return None

    def on_tool_end(
        self,
        tool_id: str,
        result: dict[str, Any],
        trace: dict[str, Any],
        *,
        attempt: int,
    ) -> None:
        return None

    def on_tool_error(self, tool_id: str, exc: BaseException, *, attempt: int) -> None:
        return None
