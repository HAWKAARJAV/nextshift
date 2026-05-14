from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import Any

from pydantic import ValidationError

from sales_outbound_bot.observability.hooks import ToolSpanHooks
from sales_outbound_bot.settings import Settings
from sales_outbound_bot.tools.definitions import ToolHandler

logger = logging.getLogger(__name__)


class ToolExecutionError(RuntimeError):
    """Raised when a tool fails after retries, times out, or receives invalid arguments."""


def _sleep_backoff(attempt: int, base_ms: float) -> None:
    time.sleep((base_ms / 1000.0) * (2**attempt))


def _invoke_handler(handler: ToolHandler, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    return handler(args)


def execute_tool(
    tool_id: str,
    handler: ToolHandler,
    args: dict[str, Any],
    *,
    settings: Settings,
    hooks: ToolSpanHooks | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run a synchronous tool with wall-clock timeout and bounded retries."""
    last_exc: BaseException | None = None
    deadline = time.monotonic() + max(settings.tool_timeout_s, 0.05) * (settings.tool_max_retries + 1)

    for attempt in range(settings.tool_max_retries + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        attempt_timeout = min(settings.tool_timeout_s, remaining)
        started = time.perf_counter()
        if hooks:
            hooks.on_tool_start(tool_id, args, attempt=attempt)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(_invoke_handler, handler, args)
                try:
                    result, trace = fut.result(timeout=attempt_timeout)
                except FuturesTimeout as exc:
                    raise TimeoutError(f"tool {tool_id} exceeded {attempt_timeout}s") from exc
            elapsed_ms = (time.perf_counter() - started) * 1000
            trace = {**trace, "attempt": attempt, "elapsed_ms": round(elapsed_ms, 2)}
            logger.info(
                "tool_success",
                extra={
                    "structured": {
                        "tool_id": tool_id,
                        "attempt": attempt,
                        "elapsed_ms": trace["elapsed_ms"],
                    }
                },
            )
            if hooks:
                hooks.on_tool_end(tool_id, result, trace, attempt=attempt)
            return result, trace
        except ValidationError as exc:
            logger.warning(
                "tool_validation_error",
                extra={"structured": {"tool_id": tool_id, "error": str(exc)}},
            )
            if hooks:
                hooks.on_tool_error(tool_id, exc, attempt=attempt)
            raise ToolExecutionError(f"Tool {tool_id!r} received invalid arguments") from exc
        except BaseException as exc:
            last_exc = exc
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.warning(
                "tool_failure",
                extra={
                    "structured": {
                        "tool_id": tool_id,
                        "attempt": attempt,
                        "error": str(exc),
                        "elapsed_ms": round(elapsed_ms, 2),
                    }
                },
            )
            if hooks:
                hooks.on_tool_error(tool_id, exc, attempt=attempt)
            if attempt >= settings.tool_max_retries:
                break
            _sleep_backoff(attempt, settings.tool_retry_backoff_ms)

    raise ToolExecutionError(f"Tool {tool_id!r} failed after retries") from last_exc
