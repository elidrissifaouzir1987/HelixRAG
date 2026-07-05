"""Providers LLM (admin) + catalogue /models (US1/US2).

Clés write-only (FR-006) : GET /providers ne renvoie JAMAIS la clé, seulement statut
et métadonnées. Les écritures (PUT/verify/DELETE) sont réservées aux admins et
journalisées (audit). GET /models est accessible à tout utilisateur (disponibilité
selon clés configurées + Ollama découvert).
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from helixrag_api.deps import AdminDep, CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    ModelOut,
    ProviderOut,
    ProviderPutIn,
    ProviderVerifyOut,
)
from helixrag_core.llm import credentials as creds
from helixrag_core.llm.catalog import build_catalog
from helixrag_core.llm.providers import (
    PROVIDER_ANTHROPIC,
    PROVIDER_GEMINI,
    PROVIDER_OPENAI,
    PROVIDER_OPENAI_COMPATIBLE,
)
from helixrag_core.models.chat import LLMCredential
from helixrag_core.services.audit_service import record_audit

_VALID_PROVIDERS = {
    PROVIDER_ANTHROPIC,
    PROVIDER_OPENAI,
    PROVIDER_GEMINI,
    PROVIDER_OPENAI_COMPATIBLE,
}
# Modèle de test pour « vérifier la connexion » par provider.
_PROBE_MODEL = {
    PROVIDER_ANTHROPIC: "claude-haiku-4-5",
    PROVIDER_OPENAI: "gpt-4o-mini",
    PROVIDER_GEMINI: "gemini-2.0-flash",
    PROVIDER_OPENAI_COMPATIBLE: "gpt-4o-mini",
}

models_router = APIRouter(prefix="/models", tags=["models"])
providers_router = APIRouter(prefix="/providers", tags=["providers"])


@models_router.get("")
async def list_models(
    session: SessionDep, user: CurrentUserDep, settings: SettingsDep
) -> list[ModelOut]:
    configured = await creds.configured_providers(session)
    catalog = await build_catalog(
        configured_providers=configured, ollama_url=settings.ollama_url
    )
    return [
        ModelOut(
            id=m.id, provider=m.provider, label=m.label, quality=m.quality,
            speed=m.speed, price_in=m.price_in, price_out=m.price_out,
            available=m.available,
        )
        for m in catalog
    ]


@providers_router.get("")
async def list_providers(session: SessionDep, admin: AdminDep) -> list[ProviderOut]:
    rows = await session.scalars(select(LLMCredential))
    return [
        ProviderOut(
            provider=c.provider,
            status=c.status.value,
            verified_at=c.verified_at,
            base_url=c.base_url,
        )
        for c in rows
    ]


def _validate_provider(provider: str) -> None:
    if provider not in _VALID_PROVIDERS:
        from helixrag_core.errors import NotFoundError

        raise NotFoundError()


@providers_router.put("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def put_provider(
    provider: str,
    body: ProviderPutIn,
    session: SessionDep,
    admin: AdminDep,
    settings: SettingsDep,
) -> Response:
    _validate_provider(provider)
    await creds.upsert_credential(
        session, settings, provider=provider, api_key=body.api_key, base_url=body.base_url
    )
    # Audit SANS la clé (constitution I) : on journalise l'action, jamais le secret.
    await record_audit(
        session, action="llm_credential_set", actor_id=admin.id,
        target_type="llm_provider", detail={"provider": provider},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@providers_router.post("/{provider}/verify")
async def verify_provider(
    provider: str, session: SessionDep, admin: AdminDep, settings: SettingsDep
) -> ProviderVerifyOut:
    _validate_provider(provider)
    result = await creds.verify_credential(
        session, settings, provider, probe_model=_PROBE_MODEL[provider]
    )
    return ProviderVerifyOut(status=result.value)


@providers_router.delete("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(
    provider: str, request: Request, session: SessionDep, admin: AdminDep
) -> Response:
    _validate_provider(provider)
    await creds.delete_credential(session, provider)
    await record_audit(
        session, action="llm_credential_deleted", actor_id=admin.id,
        target_type="llm_provider", detail={"provider": provider},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
