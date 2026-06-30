"""Claude Opus 4.8 wrapper — the brain of the Growth Operator.

Replaces the previous OpenAI chat helper. Two entry points:

- ``claude_chat`` for a single system+user completion.
- ``agentic_loop`` for tool-use: Claude decides which tools to call, we execute
  them, feed results back, and repeat until Claude finishes.

The ``anthropic`` import is lazy so the rest of the package imports cleanly in
environments where the SDK / API key are not present (dry-run, tests, CI).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from .config import settings

logger = logging.getLogger(__name__)

MAX_TOKENS = 16000
AGENTIC_MAX_TOKENS = 32000


def _client():
    import anthropic  # lazy

    if settings.anthropic_api_key:
        return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    # Falls back to ANTHROPIC_API_KEY env / ant profile resolution.
    return anthropic.Anthropic()


def _text_from(message) -> str:
    parts = []
    for block in message.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts).strip()


def claude_chat(system: str, user: str, *, effort: str | None = None) -> str:
    """Single completion. Adaptive thinking, configurable effort."""
    client = _client()
    response = client.messages.create(
        model=settings.claude_model,
        max_tokens=MAX_TOKENS,
        thinking={"type": "adaptive"},
        output_config={"effort": effort or settings.claude_effort},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return _text_from(response)


def agentic_loop(
    system: str,
    user: str,
    tools: list[dict],
    tool_executor: Callable[[str, dict], Any],
    *,
    effort: str | None = None,
    max_iters: int = 12,
    extra_tools: list[dict] | None = None,
) -> dict:
    """Manual tool-use agentic loop.

    ``tools`` are the JSON tool definitions exposed to Claude. ``tool_executor``
    is called as ``tool_executor(name, input_dict)`` and must return a
    JSON-serialisable result (or a string). ``extra_tools`` may include
    server-side tools (e.g. web_search) that Claude runs itself.

    Returns ``{"text": <final text>, "tool_calls": [...], "stop_reason": ...}``.
    """
    client = _client()
    all_tools = list(tools) + list(extra_tools or [])
    messages: list[dict] = [{"role": "user", "content": user}]
    executed: list[dict] = []

    for _ in range(max_iters):
        response = client.messages.create(
            model=settings.claude_model,
            max_tokens=AGENTIC_MAX_TOKENS,
            thinking={"type": "adaptive"},
            output_config={"effort": effort or settings.claude_effort},
            system=system,
            tools=all_tools,
            messages=messages,
        )

        if response.stop_reason == "pause_turn":
            # Server-side tool (e.g. web_search) needs another round; resume.
            messages.append({"role": "assistant", "content": response.content})
            continue

        if response.stop_reason != "tool_use":
            return {
                "text": _text_from(response),
                "tool_calls": executed,
                "stop_reason": response.stop_reason,
            }

        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if getattr(block, "type", None) != "tool_use":
                continue
            name, tool_input, tool_id = block.name, block.input, block.id
            try:
                result = tool_executor(name, tool_input)
                is_error = False
            except Exception as exc:  # surfaced back to Claude so it can adapt
                logger.exception("Tool %s failed", name)
                result, is_error = f"Error executing {name}: {exc}", True
            executed.append({"name": name, "input": tool_input, "is_error": is_error})
            content = result if isinstance(result, str) else json.dumps(result, default=str)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": content,
                    "is_error": is_error,
                }
            )
        messages.append({"role": "user", "content": tool_results})

    logger.warning("agentic_loop hit max_iters=%s without end_turn", max_iters)
    return {"text": "", "tool_calls": executed, "stop_reason": "max_iters"}
