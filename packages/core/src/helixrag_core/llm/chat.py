"""Interface de chat streaming multi-provider (R3) — étend le module llm 002.

Le provider d'enrichissement 002 (`llm/provider.py`, `complete_json`) reste intact ;
ici on ajoute la brique de CHAT en streaming utilisée par 003 :

- `StreamEvent` : union typée `delta` (texte) / `usage` (tokens) / `error` (typée) ;
- `ChatProvider` (Protocol) : `stream_chat(...) -> AsyncIterator[StreamEvent]` +
  `complete(...)` (utilitaire non-streamé pour titres & suggestions) ;
- `ChatMessage` : rôle + contenu (les passages documentaires arrivent ENCADRÉS dans
  le contenu utilisateur, jamais dans le système — FR-014, construit par chat/prompts) ;
- `FakeChatProvider` : streaming déterministe, sans réseau (tests).

Les implémentations concrètes (Anthropic, OpenAI/Ollama/générique, Gemini) vivent dans
`llm/providers/` et importent leur SDK PARESSEUSEMENT (aucun import au chargement du
module — les tests tournent sans clé configurée).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable


class ProviderError(RuntimeError):
    """Erreur d'un provider chat (clé invalide, réseau, service local absent).

    Le message est SÛR à afficher : il ne contient jamais la clé API (FR-006).
    """

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class DeltaEvent:
    text: str
    type: Literal["delta"] = "delta"


@dataclass(frozen=True)
class UsageEvent:
    usage: Usage
    type: Literal["usage"] = "usage"


@dataclass(frozen=True)
class ErrorEvent:
    code: str
    message: str
    type: Literal["error"] = "error"


StreamEvent = DeltaEvent | UsageEvent | ErrorEvent


@runtime_checkable
class ChatProvider(Protocol):
    def stream_chat(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        model: str,
    ) -> AsyncIterator[StreamEvent]:
        """Streame la réponse fragment par fragment, puis un `UsageEvent` final.

        Renvoie un async iterator (implémenté par un `async def` générateur) ; émet un
        `ErrorEvent` en cas d'échec (le message finalise en `interrupted|error`,
        jamais de corruption — SC-008)."""
        ...

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        """Réponse complète non-streamée (titres, suggestions, réécriture)."""
        ...


class FakeChatProvider:
    """Provider de chat déterministe pour les tests (aucun réseau).

    Rejoue un script fixe OU dérive une réponse du dernier message utilisateur.
    - `script` : liste de fragments streamés tels quels ;
    - `fail_after` : nombre de deltas après lequel émettre une `ProviderError`
      (simule une coupure fournisseur en plein flux — SC-008).
    Enregistre `self.calls` (system, messages, model) pour vérifier STRUCTURELLEMENT
    que le contenu documentaire n'entre jamais dans le système (FR-014)."""

    def __init__(
        self,
        *,
        script: list[str] | None = None,
        fail_after: int | None = None,
        complete_reply: str = "Titre déterministe",
    ) -> None:
        self._script = script
        self._fail_after = fail_after
        self._complete_reply = complete_reply
        self.calls: list[dict[str, object]] = []

    def _fragments(self, messages: list[ChatMessage]) -> list[str]:
        if self._script is not None:
            return self._script
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"), ""
        )
        # Réponse par défaut : cite [1] si des passages ont été fournis, sinon texte nu.
        head = "Réponse déterministe basée sur les sources." if "[1]" in last_user else "OK."
        return [head, " Voir [1]." if "[1]" in last_user else ""]

    async def stream_chat(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        model: str,
    ) -> AsyncIterator[StreamEvent]:
        self.calls.append({"system": system, "messages": messages, "model": model})
        emitted = 0
        text_len = 0
        for fragment in self._fragments(messages):
            if not fragment:
                continue
            if self._fail_after is not None and emitted >= self._fail_after:
                yield ErrorEvent(code="provider_error", message="flux interrompu (simulé)")
                return
            yield DeltaEvent(text=fragment)
            emitted += 1
            text_len += len(fragment)
        yield UsageEvent(usage=Usage(input_tokens=len(system) // 4, output_tokens=text_len // 4))

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        self.calls.append(
            {"system": system, "messages": messages, "model": model, "mode": "complete"}
        )
        return self._complete_reply
