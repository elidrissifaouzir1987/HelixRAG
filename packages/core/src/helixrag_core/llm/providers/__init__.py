"""Providers de chat concrets (R3) — SDK importés PARESSEUSEMENT.

Aucun `import anthropic/openai/google.genai` au niveau module : les tests tournent
sans clé ni SDK configuré. `build_chat_provider` construit l'implémentation d'après
le nom du provider et la clé (déchiffrée) ; Ollama et l'endpoint générique passent par
le client OpenAI (base_url) — un seul chemin de code de stream (R3).
"""

from __future__ import annotations

from helixrag_core.llm.chat import ChatProvider
from helixrag_core.llm.providers.anthropic import AnthropicChatProvider
from helixrag_core.llm.providers.gemini import GeminiChatProvider
from helixrag_core.llm.providers.openai_compat import OpenAICompatChatProvider

# Provider identifiers (data-model.md llm_credentials.provider).
PROVIDER_ANTHROPIC = "anthropic"
PROVIDER_OPENAI = "openai"
PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI_COMPATIBLE = "openai_compatible"
PROVIDER_OLLAMA = "ollama"


def build_chat_provider(
    provider: str, *, api_key: str | None = None, base_url: str | None = None
) -> ChatProvider:
    """Instancie un provider de chat. La clé n'est jamais loguée (FR-006)."""
    if provider == PROVIDER_ANTHROPIC:
        return AnthropicChatProvider(api_key=api_key or "")
    if provider == PROVIDER_GEMINI:
        return GeminiChatProvider(api_key=api_key or "")
    if provider == PROVIDER_OPENAI:
        return OpenAICompatChatProvider(api_key=api_key or "", base_url=base_url)
    if provider == PROVIDER_OPENAI_COMPATIBLE:
        return OpenAICompatChatProvider(api_key=api_key or "sk-none", base_url=base_url)
    if provider == PROVIDER_OLLAMA:
        # Ollama expose /v1 OpenAI-compatible ; clé factice acceptée.
        return OpenAICompatChatProvider(
            api_key="ollama", base_url=(base_url or "http://127.0.0.1:11434") + "/v1"
        )
    raise ValueError(f"provider de chat inconnu : {provider}")


__all__ = [
    "PROVIDER_ANTHROPIC",
    "PROVIDER_GEMINI",
    "PROVIDER_OLLAMA",
    "PROVIDER_OPENAI",
    "PROVIDER_OPENAI_COMPATIBLE",
    "AnthropicChatProvider",
    "GeminiChatProvider",
    "OpenAICompatChatProvider",
    "build_chat_provider",
]
