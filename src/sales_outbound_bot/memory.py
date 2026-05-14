from __future__ import annotations

from sales_outbound_bot.settings import Settings


def append_turns(
    turns: list[dict[str, str]],
    *,
    user_text: str,
    assistant_text: str,
    settings: Settings,
) -> list[dict[str, str]]:
    out = list(turns)
    out.append({"role": "user", "text": user_text[: settings.memory_snippet_max_chars]})
    out.append({"role": "assistant", "text": assistant_text[: settings.memory_snippet_max_chars]})
    max_items = settings.memory_turn_pairs * 2
    if len(out) > max_items:
        out = out[-max_items:]
    return out


def append_summary_line(
    summary: str,
    *,
    node_id: str,
    intent: str | None,
    user_text: str,
    settings: Settings,
) -> str:
    snippet = user_text[: settings.memory_summary_user_chars].replace("\n", " ")
    line = f"[{node_id}] intent={intent!s} user={snippet!r}\n"
    merged = (summary + line)[-settings.memory_summary_max_chars :]
    return merged
