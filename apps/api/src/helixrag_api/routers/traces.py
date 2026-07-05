"""GET /admin/traces/{message_id} — trace de réponse (FR-015, admin)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import select

from helixrag_api.deps import AdminDep, SessionDep
from helixrag_api.schemas import AnswerTraceOut
from helixrag_core.errors import NotFoundError
from helixrag_core.models.chat import AnswerTrace

router = APIRouter(prefix="/admin/traces", tags=["admin"])


@router.get("/{message_id}")
async def get_trace(
    message_id: uuid.UUID, session: SessionDep, admin: AdminDep
) -> AnswerTraceOut:
    trace = await session.scalar(
        select(AnswerTrace).where(AnswerTrace.message_id == message_id)
    )
    if trace is None:
        raise NotFoundError()
    return AnswerTraceOut(
        message_id=trace.message_id,
        rewritten_queries=trace.rewritten_queries,
        candidates=trace.candidates,
        kept=trace.kept,
        timings_ms=trace.timings_ms,
    )
