"""Provider Google Gemini — SDK `google-genai` importé PARESSEUSEMENT (R3)."""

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


class GeminiChatProvider:
    def __init__(self, *, api_key: str) -> None:
        self._api_key = api_key

    def _client(self) -> Any:
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover
            raise ProviderError("SDK google-genai indisponible") from exc
        return genai.Client(api_key=self._api_key)

    def _contents(self, messages: list[ChatMessage]) -> list[dict[str, object]]:
        # Gemini : rôle "model" pour l'assistant ; parts = [{text}].
        return [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
        ]

    async def stream_chat(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> AsyncIterator[StreamEvent]:
        client = self._client()
        input_tokens = 0
        output_tokens = 0
        try:
            from google.genai import types

            config = types.GenerateContentConfig(system_instruction=system)
            stream = await client.aio.models.generate_content_stream(
                model=model, contents=self._contents(messages), config=config
            )
            async for chunk in stream:
                if getattr(chunk, "text", None):
                    yield DeltaEvent(text=chunk.text)
                usage = getattr(chunk, "usage_metadata", None)
                if usage is not None:
                    input_tokens = getattr(usage, "prompt_token_count", 0) or 0
                    output_tokens = getattr(usage, "candidates_token_count", 0) or 0
        except Exception as exc:
            yield ErrorEvent(code="provider_error", message=_safe(exc))
            return
        yield UsageEvent(usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens))

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        client = self._client()
        try:
            from google.genai import types

            config = types.GenerateContentConfig(system_instruction=system)
            resp = await client.aio.models.generate_content(
                model=model, contents=self._contents(messages), config=config
            )
        except Exception as exc:
            raise ProviderError(_safe(exc)) from exc
        return resp.text or ""


def _safe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]
