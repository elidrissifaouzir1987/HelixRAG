"""Provider Anthropic (Claude) — SDK `anthropic` importé PARESSEUSEMENT (R3)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from helixrag_core.llm.chat import (
    ChatMessage,
    DeltaEvent,
    ErrorEvent,
    ProviderError,
    StreamEvent,
    Usage,
    UsageEvent,
)

_MAX_TOKENS = 2048


class AnthropicChatProvider:
    def __init__(self, *, api_key: str) -> None:
        self._api_key = api_key

    def _client(self) -> Any:
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:  # pragma: no cover - SDK toujours installé ici
            raise ProviderError("SDK anthropic indisponible") from exc
        return AsyncAnthropic(api_key=self._api_key)

    async def stream_chat(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> AsyncIterator[StreamEvent]:
        client = self._client()
        payload = [{"role": m.role, "content": m.content} for m in messages]
        input_tokens = 0
        output_tokens = 0
        try:
            async with client.messages.stream(
                model=model, system=system, max_tokens=_MAX_TOKENS, messages=payload
            ) as stream:
                async for text in stream.text_stream:
                    yield DeltaEvent(text=text)
                final = await stream.get_final_message()
                input_tokens = final.usage.input_tokens
                output_tokens = final.usage.output_tokens
        except Exception as exc:
            yield ErrorEvent(code="provider_error", message=_safe(exc))
            return
        yield UsageEvent(usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens))

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        client = self._client()
        payload = [{"role": m.role, "content": m.content} for m in messages]
        try:
            resp = await client.messages.create(
                model=model, system=system, max_tokens=_MAX_TOKENS, messages=payload
            )
        except Exception as exc:
            raise ProviderError(_safe(exc)) from exc
        return "".join(block.text for block in resp.content if block.type == "text")


def _safe(exc: Exception) -> str:
    """Message d'erreur sans secret (jamais la clé API)."""
    return f"{type(exc).__name__}: {exc}"[:300]
