"""Service app_settings (005) — get/set de réglages JSON par clé.

Petit CRUD clé/valeur pour les réglages éditables en admin (réglages web). Les
secrets NE passent PAS par ici (ils restent dans llm_credentials, Fernet).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.models.settings import AppSetting


async def get_setting(session: AsyncSession, key: str) -> Any | None:
    """Valeur JSON du réglage `key`, ou `None` si absent."""
    row = await session.scalar(select(AppSetting).where(AppSetting.key == key))
    return row.value if row is not None else None


async def set_setting(session: AsyncSession, key: str, value: Any) -> AppSetting:
    """Écrit (ou remplace) le réglage `key` avec `value` (JSON sérialisable)."""
    row = await session.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None:
        row = AppSetting(key=key, value=value)
        session.add(row)
        return row
    row.value = value
    return row
