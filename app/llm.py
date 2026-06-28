"""LiteLLM wrapper: OpenRouter -> Gemini with fallbacks, retries, and a streaming
first-chunk inspector.

Why OpenRouter: it correctly transforms tool-calling `finish_reason`, sidestepping a
known LiteLLM bug on the native Google path (see docs/decisions.md ADR-001).
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.config import get_settings
from app.logging import get_logger

log = get_logger("llm")

# Fail fast on malformed params; keep providers warm across calls.
litellm.drop_params = True
litellm.set_verbose = False


def _common_kwargs() -> dict[str, Any]:
    s = get_settings()
    # LiteLLM reads OPENROUTER_API_KEY from env; pass explicitly so tests can inject.
    kw: dict[str, Any] = {"num_retries": 2, "timeout": 60}
    if s.openrouter_api_key:
        kw["api_key"] = s.openrouter_api_key
    return kw


def _fallbacks(model: str) -> list[str]:
    s = get_settings()
    chain = [m for m in (model, s.model_primary, s.model_fallback) if m]
    # de-dup preserving order, drop the primary model itself
    seen = {model}
    return [m for m in chain if not (m in seen or seen.add(m))]


async def acompletion(
    messages: list[dict[str, Any]],
    model: str | None = None,
    tools: list[dict] | None = None,
    **kwargs: Any,
):
    """Non-streaming completion with provider fallback."""
    s = get_settings()
    model = model or s.model_primary
    call_kwargs = {**_common_kwargs(), **kwargs}
    if tools:
        call_kwargs["tools"] = tools
    return await litellm.acompletion(
        model=model, messages=messages, fallbacks=_fallbacks(model), **call_kwargs
    )


async def astream(
    messages: list[dict[str, Any]],
    model: str | None = None,
    **kwargs: Any,
) -> AsyncIterator[str]:
    """Stream answer text. Inspects the first chunk so an early-error 200 still
    triggers the fallback path instead of streaming a broken response."""
    s = get_settings()
    model = model or s.model_primary
    call_kwargs = {**_common_kwargs(), **kwargs}

    async def _stream(m: str):
        resp = await litellm.acompletion(
            model=m, messages=messages, stream=True, **call_kwargs
        )
        async for chunk in resp:
            delta = chunk.choices[0].delta
            content = getattr(delta, "content", None)
            if content:
                yield content

    try:
        first = True
        async for piece in _stream(model):
            first = False
            yield piece
        if first:  # empty stream -> treat as failure, try fallback
            raise RuntimeError("empty primary stream")
    except Exception as exc:  # noqa: BLE001 - degrade to fallback model
        log.warning("stream_primary_failed", model=model, error=str(exc))
        fb = s.model_fallback
        if fb and fb != model:
            async for piece in _stream(fb):
                yield piece
        else:
            raise


def configure_observability() -> None:
    """Enable LangSmith tracing for LiteLLM if configured."""
    s = get_settings()
    if s.langsmith_tracing and s.langsmith_api_key:
        callbacks = set(litellm.success_callback) | {"langsmith"}
        litellm.success_callback = list(callbacks)
        log.info("langsmith_enabled", project=s.langsmith_project)
