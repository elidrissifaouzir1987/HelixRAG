"""Résolution du provider de chat pour un modèle (R3).

Détermine, d'après l'id de modèle et le catalogue, quel provider instancier :
- modèle du catalogue statique cloud → clé déchiffrée depuis llm_credentials
  (NotFound si non configurée → l'appelant renvoie une erreur lisible) ;
- tout autre id (modèle Ollama découvert, ex. « qwen2.5:7b ») → provider Ollama local,
  sans clé (constitution I).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.errors import NotFoundError
from helixrag_core.llm.catalog import STATIC_CATALOG
from helixrag_core.llm.chat import ChatProvider, ProviderError
from helixrag_core.llm.credentials import credential_for
from helixrag_core.llm.providers import PROVIDER_OLLAMA, build_chat_provider


def _provider_of_model(model_id: str) -> str | None:
    for m in STATIC_CATALOG:
        if m.id == model_id:
            return m.provider
    return None


async def resolve_chat_provider(
    session: AsyncSession, settings: Settings, model_id: str
) -> ChatProvider:
    """Instancie le provider pour `model_id`. Ollama local si hors catalogue cloud.

    Lève `ProviderError` si le modèle cloud n'a pas de clé configurée (message sûr)."""
    provider_name = _provider_of_model(model_id)
    if provider_name is None:
        # Modèle local (Ollama) : aucun besoin de clé.
        return build_chat_provider(PROVIDER_OLLAMA, base_url=settings.ollama_url)
    try:
        api_key, base_url = await credential_for(session, settings, provider_name)
    except NotFoundError as exc:
        raise ProviderError(
            f"Aucune clé configurée pour le fournisseur « {provider_name} ». "
            "Un administrateur doit l'enregistrer dans les réglages.",
            code="provider_not_configured",
        ) from exc
    return build_chat_provider(provider_name, api_key=api_key, base_url=base_url)
