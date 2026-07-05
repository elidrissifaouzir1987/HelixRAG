"""Credentials LLM — Fernet write-only + test de connexion (FR-006, R3).

La clé n'est JAMAIS relue en clair par une route (write-only côté UI) : elle est
chiffrée au repos (Fernet) et uniquement déchiffrée en mémoire pour un appel provider
(stream de chat ou vérification). Aucune sérialisation de `encrypted_key`.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.db import utcnow
from helixrag_core.errors import AppError, NotFoundError
from helixrag_core.llm.chat import ChatMessage, ProviderError
from helixrag_core.llm.providers import build_chat_provider
from helixrag_core.models.chat import CredentialStatus, LLMCredential


def _fernet(settings: Settings) -> Fernet:
    if settings.fernet_key is None:
        raise AppError(
            "Chiffrement indisponible : HELIXRAG_FERNET_KEY est requise pour "
            "enregistrer une clé de fournisseur LLM."
        )
    return Fernet(settings.fernet_key.get_secret_value().encode("utf-8"))


async def upsert_credential(
    session: AsyncSession,
    settings: Settings,
    *,
    provider: str,
    api_key: str,
    base_url: str | None = None,
) -> LLMCredential:
    """Écrit (ou remplace) la clé chiffrée d'un provider. Statut remis à `unverified`."""
    encrypted = _fernet(settings).encrypt(api_key.encode("utf-8"))
    existing = await session.scalar(
        select(LLMCredential).where(LLMCredential.provider == provider)
    )
    if existing is None:
        credential = LLMCredential(
            provider=provider,
            encrypted_key=encrypted,
            base_url=base_url,
            status=CredentialStatus.UNVERIFIED,
        )
        session.add(credential)
        return credential
    existing.encrypted_key = encrypted
    existing.base_url = base_url
    existing.status = CredentialStatus.UNVERIFIED
    existing.verified_at = None
    return existing


async def delete_credential(session: AsyncSession, provider: str) -> None:
    credential = await session.scalar(
        select(LLMCredential).where(LLMCredential.provider == provider)
    )
    if credential is None:
        raise NotFoundError()
    await session.delete(credential)


async def configured_providers(session: AsyncSession) -> set[str]:
    rows = await session.scalars(select(LLMCredential.provider))
    return set(rows)


def _decrypt(settings: Settings, credential: LLMCredential) -> str:
    try:
        return _fernet(settings).decrypt(credential.encrypted_key).decode("utf-8")
    except InvalidToken as exc:
        raise AppError("Impossible de déchiffrer la clé du fournisseur.") from exc


async def credential_for(
    session: AsyncSession, settings: Settings, provider: str
) -> tuple[str, str | None]:
    """Clé déchiffrée (en mémoire) + base_url pour un provider. NotFound si absente."""
    credential = await session.scalar(
        select(LLMCredential).where(LLMCredential.provider == provider)
    )
    if credential is None:
        raise NotFoundError()
    return _decrypt(settings, credential), credential.base_url


async def verify_credential(
    session: AsyncSession, settings: Settings, provider: str, *, probe_model: str
) -> CredentialStatus:
    """Test de connexion RÉEL : un appel `complete` minimal. Met à jour le statut.

    Succès → `valid` ; toute erreur provider → `invalid`. La clé n'apparaît jamais
    dans le message d'erreur (FR-006)."""
    credential = await session.scalar(
        select(LLMCredential).where(LLMCredential.provider == provider)
    )
    if credential is None:
        raise NotFoundError()
    api_key = _decrypt(settings, credential)
    chat_provider = build_chat_provider(
        provider, api_key=api_key, base_url=credential.base_url
    )
    try:
        await chat_provider.complete(
            system="ping",
            messages=[ChatMessage(role="user", content="ping")],
            model=probe_model,
        )
        credential.status = CredentialStatus.VALID
    except ProviderError:
        credential.status = CredentialStatus.INVALID
    credential.verified_at = utcnow()
    return credential.status
