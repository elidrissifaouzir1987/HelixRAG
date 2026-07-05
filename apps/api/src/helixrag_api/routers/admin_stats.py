"""Administration (006) — tableau de bord d'usage + réglage des quotas (admin only).

- GET  /admin/stats            : agrégats analytics (volumes, coûts, qualité, santé,
  consommation par utilisateur) — service core (aucune requête directe en route, IV).
- GET  /admin/quota            : quota global (app_settings), None = illimité.
- PUT  /admin/quota            : fixe le quota global (204) — écriture journalisée.
- PUT  /admin/users/{id}/quota : surcharge par utilisateur (null = hérite du global,
  204) — écriture journalisée.

RBAC : AdminDep sur toutes les routes (non-admin → 403). Les écritures de quota sont
tracées via l'audit (jamais de secret).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response, status

from helixrag_api.deps import AdminDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    AdminStatsOut,
    QuotaOut,
    QuotaPutIn,
    UserQuotaPutIn,
)
from helixrag_core.errors import NotFoundError
from helixrag_core.models.user import User
from helixrag_core.services import analytics_service, quota_service
from helixrag_core.services.audit_service import record_audit

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats")
async def get_stats(
    request: Request, session: SessionDep, admin: AdminDep, settings: SettingsDep
) -> AdminStatsOut:
    ml = getattr(request.app.state, "ml_client", None)
    stats = await analytics_service.compute_admin_stats(
        session, ml=ml, settings=settings
    )
    return AdminStatsOut.model_validate(
        {
            "volumes": vars(stats.volumes),
            "costs": vars(stats.costs),
            "quality": vars(stats.quality),
            "health": vars(stats.health),
            "users": stats.users,
        }
    )


@router.get("/quota")
async def get_quota(session: SessionDep, admin: AdminDep) -> QuotaOut:
    return QuotaOut(default_monthly_usd=await quota_service.get_global_quota(session))


@router.put("/quota", status_code=status.HTTP_204_NO_CONTENT)
async def put_quota(
    body: QuotaPutIn, session: SessionDep, admin: AdminDep
) -> Response:
    await quota_service.set_global_quota(session, body.default_monthly_usd)
    await record_audit(
        session,
        action="quota_global_set",
        actor_id=admin.id,
        target_type="app_settings",
        detail={"default_monthly_usd": body.default_monthly_usd},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/users/{user_id}/quota", status_code=status.HTTP_204_NO_CONTENT)
async def put_user_quota(
    user_id: uuid.UUID,
    body: UserQuotaPutIn,
    session: SessionDep,
    admin: AdminDep,
) -> Response:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("Utilisateur introuvable")
    user.monthly_cost_quota_usd = body.monthly_usd
    await record_audit(
        session,
        action="quota_user_set",
        actor_id=admin.id,
        target_type="user",
        target_id=user_id,
        detail={"monthly_usd": body.monthly_usd},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
