from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from helixrag_api import __version__
from helixrag_api.deps import SessionDep
from helixrag_api.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(session: SessionDep) -> HealthOut:
    try:
        await session.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        database_ok = False
    return HealthOut(
        status="ok" if database_ok else "degraded",
        checks={"database": database_ok, "redis": None},  # redis consommé à partir de 002
        version=__version__,
    )
