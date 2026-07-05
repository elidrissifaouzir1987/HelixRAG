"""Abstraction LLM minimale pour l'enrichissement (T033, FR-007).

Le routeur multi-provider complet (chat, reranking, coûts) arrive en 003. Ici, on
n'a besoin que d'un provider capable de renvoyer du JSON structuré pour enrichir un
passage. Trois pièces :

- `LLMProvider` (Protocol) : `complete_json(system, user, schema_hint) -> dict`.
- `OllamaProvider` : POST /api/chat avec `format=json` (Ollama local, sans clé API,
  constitution I). Toute indisponibilité → `LLMUnavailableError`.
- `FakeLLMProvider` : déterministe, dérive un JSON valide du texte utilisateur, pour
  les tests. Enregistre chaque appel (le test vérifie que le CONTENU du chunk n'est
  jamais concaténé au prompt système — FR-014).

Config (`Settings.enrichment_llm`) : "provider:modèle". Le modèle peut lui-même
contenir des « : » (ex. "ollama:qwen3:8b") : seul le premier « : » sépare le
provider du modèle. None = enrichissement désactivé.
"""

from __future__ import annotations

import json
from typing import Any, Protocol, runtime_checkable

import httpx

from helixrag_core.config import Settings

_OLLAMA_TIMEOUT = httpx.Timeout(120.0, connect=5.0)  # génération locale parfois lente


class LLMUnavailableError(RuntimeError):
    """Provider LLM injoignable ou en erreur — l'enrichissement est simplement omis."""


@runtime_checkable
class LLMProvider(Protocol):
    async def complete_json(
        self, *, system: str, user: str, schema_hint: str
    ) -> dict[str, Any]:
        """Renvoie un objet JSON (dict) produit par le modèle. Lève
        `LLMUnavailableError` si le service est indisponible."""
        ...


class OllamaProvider:
    """Provider Ollama local (POST /api/chat, format=json)."""

    def __init__(self, base_url: str, model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model

    async def complete_json(
        self, *, system: str, user: str, schema_hint: str
    ) -> dict[str, Any]:
        payload = {
            "model": self._model,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.0},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=_OLLAMA_TIMEOUT) as client:
                response = await client.post(
                    f"{self._base_url}/api/chat", json=payload
                )
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"ollama /api/chat: {exc}") from exc

        content = body.get("message", {}).get("content", "")
        try:
            parsed = json.loads(content)
        except (json.JSONDecodeError, TypeError) as exc:
            # JSON malformé : traité comme sortie invalide (schéma non conforme).
            raise ValueError(f"réponse Ollama non-JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("réponse Ollama JSON mais pas un objet")
        return parsed


class FakeLLMProvider:
    """Provider déterministe pour les tests (aucun réseau).

    Dérive un JSON valide du TEXTE utilisateur. Enregistre chaque appel dans
    `self.calls` (system/user/schema_hint) pour permettre aux tests de vérifier
    STRUCTURELLEMENT que le contenu n'entre jamais dans le prompt système (FR-014).
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def complete_json(
        self, *, system: str, user: str, schema_hint: str
    ) -> dict[str, Any]:
        self.calls.append({"system": system, "user": user, "schema_hint": schema_hint})
        # Deux « entités » stables dérivées du hash → co_occurs vérifiable.
        import hashlib

        tag = hashlib.sha256(user.encode("utf-8")).hexdigest()[:6]
        return {
            "summary": f"Résumé déterministe {tag}.",
            "entities": [
                {"name": "Omniscia", "kind": "project"},
                {"name": "HelixRAG", "kind": "tech"},
            ],
            "themes": ["ingestion", "test"],
            "questions": [f"Question type {tag} ?"],
        }


class BrokenSchemaLLMProvider:
    """Provider de test qui renvoie du JSON VALIDE mais HORS schéma (kind interdit,
    types faux) — pour vérifier que la validation pydantic écarte l'enrichissement
    sans faire échouer le job."""

    async def complete_json(
        self, *, system: str, user: str, schema_hint: str
    ) -> dict[str, Any]:
        return {
            "summary": 12345,  # devrait être str
            "entities": [{"name": "X", "kind": "alien"}],  # kind hors whitelist
            "themes": "pas une liste",
            "questions": ["a", "b", "c", "d", "e"],  # > max 3
        }


def build_enrichment_provider(settings: Settings) -> LLMProvider | None:
    """Construit le provider d'enrichissement depuis la config, ou None si désactivé.

    `settings.enrichment_llm` = "provider:modèle" (le modèle peut contenir des « : »).
    Seul le provider `ollama` est câblé en 002 ; un provider inconnu → None (désactivé,
    jamais bloquant).
    """
    spec = settings.enrichment_llm
    if not spec:
        return None
    provider_name, _, model = spec.partition(":")
    if provider_name == "ollama" and model:
        return OllamaProvider(settings.ollama_url, model)
    return None
