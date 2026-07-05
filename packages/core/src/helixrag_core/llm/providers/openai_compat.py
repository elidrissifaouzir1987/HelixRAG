"""Provider OpenAI-compatible — SDK `openai` importé PARESSEUSEMENT (R3).

Sert OpenAI, l'endpoint générique OpenAI-compatible ET Ollama (`/v1`) : un seul chemin
de code de stream. `base_url=None` → API OpenAI publique.
"""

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


class OpenAICompatChatProvider:
    def __init__(self, *, api_key: str, base_url: str | None = None) -> None:
        self._api_key = api_key
        self._base_url = base_url

    def _client(self) -> Any:
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:  # pragma: no cover
            raise ProviderError("SDK openai indisponible") from exc
        return AsyncOpenAI(api_key=self._api_key or "sk-none", base_url=self._base_url)

    def _payload(self, system: str, messages: list[ChatMessage]) -> list[dict[str, str]]:
        return [{"role": "system", "content": system}] + [
            {"role": m.role, "content": m.content} for m in messages
        ]

    async def stream_chat(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> AsyncIterator[StreamEvent]:
        client = self._client()
        input_tokens = 0
        output_tokens = 0
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=self._payload(system, messages),
                stream=True,
                stream_options={"include_usage": True},
            )
            async for chunk in stream:
                if chunk.usage is not None:
                    input_tokens = chunk.usage.prompt_tokens
                    output_tokens = chunk.usage.completion_tokens
                if chunk.choices and chunk.choices[0].delta.content:
                    yield DeltaEvent(text=chunk.choices[0].delta.content)
        except Exception as exc:
            yield ErrorEvent(code="provider_error", message=_safe(exc))
            return
        yield UsageEvent(usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens))

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        client = self._client()
        try:
            resp = await client.chat.completions.create(
                model=model, messages=self._payload(system, messages), stream=False
            )
        except Exception as exc:
            raise ProviderError(_safe(exc)) from exc
        return resp.choices[0].message.content or ""


def _safe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]
