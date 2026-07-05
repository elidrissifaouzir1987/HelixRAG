"""Réglages web (admin) — GET/PUT/POST /settings/web (005, contrat api.md).

- GET : réglage EXPURGÉ (`has_brave_key` seul, jamais la clé) ;
- PUT : write-only — le provider/URL/seuil vont dans app_settings, la clé Brave
  passe par le module credentials (Fernet, provider "brave"), jamais relue ;
- POST /test : exécute une VRAIE recherche via le provider construit → {ok, results}.

Admin only (RBAC), écritures journalisées (audit sans secret).
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from helixrag_api.deps import AdminDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    WebSettingsOut,
    WebSettingsPutIn,
    WebSettingsTestOut,
)
from helixrag_core.llm import credentials as creds
from helixrag_core.services import app_settings_service as app_settings
from helixrag_core.services.audit_service import record_audit
from helixrag_core.websearch.provider import (
    BRAVE_CREDENTIAL_PROVIDER,
    WEB_SETTINGS_KEY,
    WebSearchError,
    build_web_provider,
)

router = APIRouter(prefix="/settings/web", tags=["settings"])

_DEFAULT: dict[str, object] = {"provider": "none", "searxng_url": None}


async def _current(session: SessionDep) -> dict[str, object]:
    value = await app_settings.get_setting(session, WEB_SETTINGS_KEY)
    if isinstance(value, dict):
        return {**_DEFAULT, **value}
    return dict(_DEFAULT)


async def _has_brave_key(session: SessionDep) -> bool:
    return BRAVE_CREDENTIAL_PROVIDER in await creds.configured_providers(session)


@router.get("")
async def get_web_settings(
    session: SessionDep, admin: AdminDep, settings: SettingsDep
) -> WebSettingsOut:
    config = await _current(session)
    provider = config.get("provider")
    searxng_url = config.get("searxng_url")
    return WebSettingsOut(
        provider=provider if isinstance(provider, str) else "none",
        searxng_url=searxng_url if isinstance(searxng_url, str) else None,
        has_brave_key=await _has_brave_key(session),
        confidence_threshold=settings.web_confidence_threshold,
        max_results=settings.web_max_results,
    )


@router.put("", status_code=status.HTTP_204_NO_CONTENT)
async def put_web_settings(
    body: WebSettingsPutIn,
    session: SessionDep,
    admin: AdminDep,
    settings: SettingsDep,
) -> Response:
    # Réglages non secrets → app_settings.
    await app_settings.set_setting(
        session,
        WEB_SETTINGS_KEY,
        {"provider": body.provider, "searxng_url": body.searxng_url},
    )
    # Clé Brave (secret) → llm_credentials (Fernet), write-only. Fournie seulement si
    # renseignée (l'omettre conserve la clé existante).
    if body.brave_api_key:
        await creds.upsert_credential(
            session,
            settings,
            provider=BRAVE_CREDENTIAL_PROVIDER,
            api_key=body.brave_api_key,
        )
    await record_audit(
        session,
        action="web_settings_set",
        actor_id=admin.id,
        target_type="web_settings",
        detail={"provider": body.provider, "brave_key_set": bool(body.brave_api_key)},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/test")
async def test_web_settings(
    session: SessionDep, admin: AdminDep, settings: SettingsDep
) -> WebSettingsTestOut:
    """Exécute une VRAIE recherche de test via le provider configuré."""
    config = await _current(session)
    provider_name = config.get("provider")
    provider = await build_web_provider(session, settings)
    if provider is None:
        return WebSettingsTestOut(
            ok=False,
            results=0,
            provider=provider_name if isinstance(provider_name, str) else "none",
        )
    try:
        results = await provider.search("test", max_results=settings.web_max_results)
        ok = True
        count = len(results)
    except WebSearchError:
        ok = False
        count = 0
    return WebSettingsTestOut(
        ok=ok,
        results=count,
        provider=provider_name if isinstance(provider_name, str) else "none",
    )
