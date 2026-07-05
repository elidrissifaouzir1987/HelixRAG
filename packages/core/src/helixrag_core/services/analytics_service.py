"""Analytics d'usage (006, R1) — agrégats SQL à la demande sur les tables existantes.

Aucune table de statistiques, aucune tâche de fond : le tableau de bord admin est
calculé au vol par des requêtes portables (SQLite/Postgres). Base vide → zéros propres
(jamais d'exception). La santé des services (ML, Ollama) est sondée avec un timeout
court et n'échoue jamais (indisponible = False).

Le coût d'un message assistant vit dans son JSON `usage.cost_usd` (posé par le service
de chat à partir du catalogue de prix). On agrège :
- le mois calendaire courant (UTC) et le total, par fournisseur (déduit du catalogue à
  partir de `model_id`, inconnu → « autre ») et par modèle (avec compte de messages) ;
- le taux « aucune source » sur 30 jours = messages assistants dont le `content` est
  le texte FIXE `NO_SOURCE_ANSWER` / total des messages assistants sur la fenêtre ;
- le top 10 des documents par nombre de citations INTERNES (was_cited=True) ;
- les 20 dernières questions utilisateur (avec le modèle de la conversation) ;
- la consommation du mois par utilisateur.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.prompts import NO_SOURCE_ANSWER
from helixrag_core.config import Settings
from helixrag_core.db import utcnow
from helixrag_core.llm.catalog import provider_of
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.chat import (
    Citation,
    CitationOrigin,
    Conversation,
    Message,
    MessageRole,
)
from helixrag_core.models.document import (
    Chunk,
    Document,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.entity import Entity
from helixrag_core.models.source import IngestJob, JobStatus, Source, SourceStatus
from helixrag_core.models.user import User


def month_start(now: datetime | None = None) -> datetime:
    """Premier instant du mois calendaire courant (UTC naïf, convention projet)."""
    ref = now or utcnow()
    return ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month_start(now: datetime | None = None) -> datetime:
    """Premier instant du mois calendaire SUIVANT (échéance du quota, R2)."""
    start = month_start(now)
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


@dataclass
class Volumes:
    documents: int = 0
    chunks: int = 0
    entities: int = 0
    conversations: int = 0
    users: int = 0


@dataclass
class Costs:
    month_usd: float = 0.0
    total_usd: float = 0.0
    by_provider: list[dict[str, Any]] = field(default_factory=list)
    by_model: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Quality:
    no_source_rate_30d: float = 0.0
    top_documents: list[dict[str, Any]] = field(default_factory=list)
    recent_questions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Health:
    api: bool = True
    ml: bool = False
    ollama: bool = False
    pending_jobs: int = 0
    sources_in_error: int = 0


@dataclass
class AdminStats:
    volumes: Volumes
    costs: Costs
    quality: Quality
    health: Health
    users: list[dict[str, Any]]


# Le coût est extrait du JSON `usage` de façon portable : on lit la clé "cost_usd".
# `func.json_extract` (SQLite) et `Message.usage["cost_usd"]` (Postgres) diffèrent —
# on charge donc les valeurs `usage` en Python pour l'agrégation des coûts (volumétrie
# labo modeste ; exactitude et portabilité priment sur la micro-optimisation SQL, R1).


def _cost_of(usage: dict[str, Any] | None) -> float:
    if not usage:
        return 0.0
    value = usage.get("cost_usd")
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


async def compute_volumes(session: AsyncSession) -> Volumes:
    documents = await session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.status == DocumentStatus.ACTIVE)
    )
    chunks = await session.scalar(select(func.count()).select_from(Chunk))
    entities = await session.scalar(select(func.count()).select_from(Entity))
    conversations = await session.scalar(
        select(func.count()).select_from(Conversation)
    )
    users = await session.scalar(select(func.count()).select_from(User))
    return Volumes(
        documents=documents or 0,
        chunks=chunks or 0,
        entities=entities or 0,
        conversations=conversations or 0,
        users=users or 0,
    )


async def _assistant_cost_rows(
    session: AsyncSession,
) -> list[tuple[str | None, dict[str, Any] | None, datetime]]:
    """(model_id, usage, created_at) de tous les messages assistants (coûts)."""
    rows = await session.execute(
        select(Message.model_id, Message.usage, Message.created_at).where(
            Message.role == MessageRole.ASSISTANT
        )
    )
    return [(m, u, c) for m, u, c in rows.all()]


async def compute_costs(session: AsyncSession, *, now: datetime | None = None) -> Costs:
    start = month_start(now)
    rows = await _assistant_cost_rows(session)

    total = 0.0
    month = 0.0
    by_provider_month: dict[str, float] = {}
    by_model: dict[str, dict[str, float]] = {}

    for model_id, usage, created_at in rows:
        cost = _cost_of(usage)
        total += cost
        in_month = created_at >= start
        if in_month:
            month += cost
        model_key = model_id or "(inconnu)"
        entry = by_model.setdefault(model_key, {"month_usd": 0.0, "messages": 0.0})
        entry["messages"] += 1
        if in_month:
            entry["month_usd"] += cost
            provider = provider_of(model_id or "")
            by_provider_month[provider] = by_provider_month.get(provider, 0.0) + cost

    by_provider = [
        {"provider": provider, "month_usd": round(amount, 6)}
        for provider, amount in sorted(
            by_provider_month.items(), key=lambda kv: (-kv[1], kv[0])
        )
    ]
    by_model_out = [
        {
            "model_id": model_id,
            "month_usd": round(data["month_usd"], 6),
            "messages": int(data["messages"]),
        }
        for model_id, data in sorted(
            by_model.items(), key=lambda kv: (-kv[1]["month_usd"], kv[0])
        )
    ]
    return Costs(
        month_usd=round(month, 6),
        total_usd=round(total, 6),
        by_provider=by_provider,
        by_model=by_model_out,
    )


async def compute_no_source_rate_30d(
    session: AsyncSession, *, now: datetime | None = None
) -> float:
    """Part des messages assistants « aucune source » sur 30 jours glissants (FR-001).

    Le texte FIXE `NO_SOURCE_ANSWER` identifie sans ambiguïté ce chemin (aucun appel
    LLM ne le produit autrement). 0 message assistant sur la fenêtre → taux 0.
    """
    since = (now or utcnow()) - timedelta(days=30)
    total = await session.scalar(
        select(func.count())
        .select_from(Message)
        .where(Message.role == MessageRole.ASSISTANT, Message.created_at >= since)
    )
    if not total:
        return 0.0
    no_source = await session.scalar(
        select(func.count())
        .select_from(Message)
        .where(
            Message.role == MessageRole.ASSISTANT,
            Message.created_at >= since,
            Message.content == NO_SOURCE_ANSWER,
        )
    )
    return round((no_source or 0) / total, 4)


async def compute_top_documents(
    session: AsyncSession, *, limit: int = 10
) -> list[dict[str, Any]]:
    """Top documents par nombre de citations INTERNES réellement citées (was_cited).

    Une citation interne porte un chunk → version → document. On compte les citations
    `origin=internal` marquées `was_cited=True` (réellement citées [n] dans le texte)."""
    citations = func.count(Citation.id).label("citations")
    rows = await session.execute(
        select(Document.id, Document.title, citations)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .join(Chunk, Chunk.version_id == DocumentVersion.id)
        .join(Citation, Citation.chunk_id == Chunk.id)
        .where(
            Citation.origin == CitationOrigin.INTERNAL,
            Citation.was_cited.is_(True),
        )
        .group_by(Document.id, Document.title)
        .order_by(citations.desc(), Document.title)
        .limit(limit)
    )
    return [
        {"id": str(doc_id), "title": title, "citations": int(count)}
        for doc_id, title, count in rows.all()
    ]


async def compute_recent_questions(
    session: AsyncSession, *, limit: int = 20
) -> list[dict[str, Any]]:
    """20 dernières questions utilisateur avec le modèle de leur conversation."""
    rows = await session.execute(
        select(Message.content, Message.created_at, Conversation.model_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.role == MessageRole.USER)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    return [
        {"content": content, "created_at": created_at, "model_id": model_id}
        for content, created_at, model_id in rows.all()
    ]


async def compute_quality(
    session: AsyncSession, *, now: datetime | None = None
) -> Quality:
    return Quality(
        no_source_rate_30d=await compute_no_source_rate_30d(session, now=now),
        top_documents=await compute_top_documents(session),
        recent_questions=await compute_recent_questions(session),
    )


async def _ml_reachable(ml: MLClientProtocol) -> bool:
    """Sonde ML avec timeout court — ne lève JAMAIS (santé = booléen).

    wait_for : le client ML partage un httpx à timeout long (transcriptions) ;
    sans borne ici, un ML joignable mais gelé bloquerait /admin/stats.
    """
    import asyncio

    try:
        health = await asyncio.wait_for(ml.health(), timeout=2.0)
        return str(getattr(health, "status", "")) == "ok"
    except Exception:
        return False


async def _ollama_reachable(ollama_url: str) -> bool:
    """Sonde Ollama (/api/tags) — timeout court, jamais d'exception (R1)."""
    import httpx

    try:
        timeout = httpx.Timeout(2.0, connect=1.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{ollama_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
        return True
    except Exception:
        return False


async def compute_health(
    session: AsyncSession,
    *,
    ml: MLClientProtocol | None = None,
    settings: Settings | None = None,
) -> Health:
    pending = await session.scalar(
        select(func.count())
        .select_from(IngestJob)
        .where(IngestJob.status.in_([JobStatus.PENDING, JobStatus.RUNNING]))
    )
    sources_error = await session.scalar(
        select(func.count())
        .select_from(Source)
        .where(Source.status == SourceStatus.ERROR)
    )
    ml_ok = await _ml_reachable(ml) if ml is not None else False
    ollama_ok = (
        await _ollama_reachable(settings.ollama_url) if settings is not None else False
    )
    return Health(
        api=True,
        ml=ml_ok,
        ollama=ollama_ok,
        pending_jobs=pending or 0,
        sources_in_error=sources_error or 0,
    )


async def month_cost_by_user(
    session: AsyncSession, *, now: datetime | None = None
) -> dict[str, float]:
    """Consommation du mois calendaire courant, par identifiant d'utilisateur (str).

    On relie chaque message assistant à sa conversation → propriétaire. Portable :
    les coûts (usage JSON) sont sommés en Python (voir note en tête de module).
    """
    start = month_start(now)
    rows = await session.execute(
        select(Conversation.owner_id, Message.usage)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Message.role == MessageRole.ASSISTANT,
            Message.created_at >= start,
        )
    )
    totals: dict[str, float] = {}
    for owner_id, usage in rows.all():
        key = str(owner_id)
        totals[key] = totals.get(key, 0.0) + _cost_of(usage)
    return totals


async def compute_user_consumption(
    session: AsyncSession, *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Ligne par utilisateur : id, email, coût du mois, quota effectif propre.

    `quota_usd` reflète UNIQUEMENT la surcharge par utilisateur (None = hérite du
    global) — le quota global est exposé séparément par /admin/quota.
    """
    per_user = await month_cost_by_user(session, now=now)
    users = list(await session.scalars(select(User).order_by(User.email)))
    return [
        {
            "id": str(user.id),
            "email": user.email,
            "month_cost_usd": round(per_user.get(str(user.id), 0.0), 6),
            "quota_usd": user.monthly_cost_quota_usd,
        }
        for user in users
    ]


async def compute_admin_stats(
    session: AsyncSession,
    *,
    ml: MLClientProtocol | None = None,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> AdminStats:
    """Assemble tous les agrégats du tableau de bord admin (FR-001)."""
    return AdminStats(
        volumes=await compute_volumes(session),
        costs=await compute_costs(session, now=now),
        quality=await compute_quality(session, now=now),
        health=await compute_health(session, ml=ml, settings=settings),
        users=await compute_user_consumption(session, now=now),
    )


__all__ = [
    "AdminStats",
    "Costs",
    "Health",
    "Quality",
    "Volumes",
    "compute_admin_stats",
    "compute_costs",
    "compute_health",
    "compute_no_source_rate_30d",
    "compute_quality",
    "compute_recent_questions",
    "compute_top_documents",
    "compute_user_consumption",
    "compute_volumes",
    "month_cost_by_user",
    "month_start",
    "next_month_start",
]
