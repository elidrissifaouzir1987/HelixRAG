"""Quota mensuel de coût par utilisateur (006, R2) — garde du chat + réglage admin.

Un quota borne le COÛT ESTIMÉ (tarifs du catalogue) accumulé sur le mois calendaire
courant. Il ne bloque QUE les modèles payants (prix catalogue > 0) : les modèles
locaux (Ollama, prix 0) restent toujours disponibles (constitution I). Réinitialisation
implicite par le calcul mensuel (aucune remise à zéro stockée).

Quota EFFECTIF d'un utilisateur (par priorité) :
1. `users.monthly_cost_quota_usd` (surcharge par utilisateur) ;
2. sinon `app_settings["quota"]["default_monthly_usd"]` (global) ;
3. sinon `None` = illimité.

La garde `ensure_within_quota` est appelée AVANT tout stream/création de message dans
post_message, regenerate et duel. En duel, si l'UN des deux modèles est payant et
dépasse, elle lève 402 avec le modèle en cause (pas de duel partiel).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import QuotaExceededError
from helixrag_core.llm.catalog import is_paid_model
from helixrag_core.models.user import User
from helixrag_core.services import analytics_service, app_settings_service

QUOTA_SETTINGS_KEY = "quota"
DEFAULT_MONTHLY_KEY = "default_monthly_usd"


async def get_global_quota(session: AsyncSession) -> float | None:
    """Quota global (app_settings), ou None = illimité."""
    value = await app_settings_service.get_setting(session, QUOTA_SETTINGS_KEY)
    if isinstance(value, dict):
        raw = value.get(DEFAULT_MONTHLY_KEY)
        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
    return None


async def set_global_quota(session: AsyncSession, value: float | None) -> None:
    """Écrit le quota global (None = illimité) dans app_settings."""
    await app_settings_service.set_setting(
        session, QUOTA_SETTINGS_KEY, {DEFAULT_MONTHLY_KEY: value}
    )


async def effective_quota(session: AsyncSession, user: User) -> float | None:
    """Quota effectif de l'utilisateur : surcharge propre, sinon global, sinon None."""
    if user.monthly_cost_quota_usd is not None:
        return user.monthly_cost_quota_usd
    return await get_global_quota(session)


async def month_consumption(
    session: AsyncSession, user: User, *, now: Any = None
) -> float:
    """Coût estimé accumulé par l'utilisateur sur le mois calendaire courant."""
    per_user = await analytics_service.month_cost_by_user(session, now=now)
    return per_user.get(str(user.id), 0.0)


async def ensure_within_quota(
    session: AsyncSession,
    user: User,
    model_id: str,
    *,
    now: Any = None,
) -> None:
    """Lève `QuotaExceededError` (402) si `model_id` est payant ET la consommation du
    mois atteint le quota effectif. Modèle local (prix 0) ou quota illimité → no-op.

    Appelée AVANT tout stream/message (post_message, regenerate, duel — R2)."""
    if not is_paid_model(model_id):
        return  # modèle local : jamais bloqué (constitution I)
    limit = await effective_quota(session, user)
    if limit is None:
        return  # illimité
    spent = await month_consumption(session, user, now=now)
    if spent >= limit:
        resets_at = analytics_service.next_month_start(now).isoformat()
        raise QuotaExceededError(
            details={
                "limit_usd": limit,
                "spent_usd": round(spent, 6),
                "resets_at": resets_at,
                "model_id": model_id,
            }
        )


__all__ = [
    "DEFAULT_MONTHLY_KEY",
    "QUOTA_SETTINGS_KEY",
    "effective_quota",
    "ensure_within_quota",
    "get_global_quota",
    "month_consumption",
    "set_global_quota",
]
