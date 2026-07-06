"""Graphe de connaissances (T006, contracts/api.md) — routes REST 004.

Toutes filtrées par les collections de l'utilisateur (R1, constitution VI) : la
projection est DÉRIVÉE des chunks autorisés, jamais post-filtrée. Un member hors
d'une collection ne voit AUCUN nœud/arête/passage de celle-ci (SC-005).

- GET  /graph                          — sous-graphe filtré (kind/collection/q) + truncated
- GET  /graph/entities/{id}            — détail : mentions ancrées + documents
- GET  /graph/entities/{id}/timeline   — chronologie (dates source/ingestion)
- GET  /graph/entities/{id}/map        — voisinage 1-2 sauts (forme /graph)
- GET  /documents/{id}/related         — documents liés pondérés + reasons
- POST /documents/{id}/contradictions  — jugement synchrone (corpus labo) ; 409 sans LLM
- POST /graph/extract                  — extraction rétroactive (admin) ; 409 si en cours

NOTE — /contradictions est exécuté SYNCHRONEMENT : le contrat prévoit 202 (job) ou
la réponse directe ; au corpus labo, le nombre de candidats est faible et le
jugement tient dans une requête. On renvoie donc directement le résultat
(idempotence garantie par la table `contradiction_verdicts` : un second appel ne
rejuge rien). La bascule en job asynchrone est un ajout ultérieur non nécessaire ici.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status

from helixrag_api.deps import AdminDep, CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    ContradictionPairOut,
    ContradictionsOut,
    DocumentMentionOut,
    EntityCore,
    EntityDetailOut,
    GraphEdgeSchemaOut,
    GraphExtractIn,
    GraphExtractOut,
    GraphNodeOut,
    GraphOut,
    IngestJobOut,
    MentionOut,
    PassageRefOut,
    RelatedDocumentOut,
    RelatedOut,
    RelatedReasonOut,
    TimelineDocumentOut,
    TimelineItemOut,
    TimelineOut,
    TimelinePassageOut,
)
from helixrag_core.errors import NotFoundError
from helixrag_core.graph import contradictions as contra
from helixrag_core.graph import correlations, extraction, projection
from helixrag_core.graph.projection import GraphResult
from helixrag_core.models.entity import EntityKind
from helixrag_core.models.source import IngestJob

router = APIRouter(tags=["graph"])


def _graph_out(result: GraphResult) -> GraphOut:
    return GraphOut(
        nodes=[
            GraphNodeOut(
                id=n.id, kind=n.kind, label=n.label, degree=n.degree,
                entity_kind=n.entity_kind, doc_type=n.doc_type,
                community=n.community,
            )
            for n in result.nodes
        ],
        edges=[
            GraphEdgeSchemaOut(src=e.src, dst=e.dst, relation=e.relation, weight=e.weight)
            for e in result.edges
        ],
        truncated=result.truncated,
        total_nodes=result.total_nodes,
    )


@router.get("/graph")
async def get_graph(
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
    entity_kind: EntityKind | None = None,
    collection_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int = Query(default=0, ge=0, le=5000),
) -> GraphOut:
    effective_limit = limit or settings.graph_max_nodes
    result = await projection.build_graph(
        session, user, entity_kind=entity_kind, collection_id=collection_id,
        q=q, limit=effective_limit,
    )
    return _graph_out(result)


@router.get("/graph/entities/{entity_id}")
async def get_entity(
    entity_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> EntityDetailOut:
    detail = await projection.entity_detail(session, user, entity_id)
    if detail is None:
        raise NotFoundError()
    return EntityDetailOut(
        entity=EntityCore(
            id=detail.id, name=detail.name, kind=detail.kind,
            aliases=detail.aliases, degree=detail.degree,
        ),
        mentions=[
            MentionOut(
                chunk_id=m.chunk_id, document_id=m.document_id,
                document_title=m.document_title, snippet=m.snippet,
                section_path=m.section_path, page=m.page, t0=m.t0,
            )
            for m in detail.mentions
        ],
        documents=[
            DocumentMentionOut(
                id=d.id, title=d.title, doc_type=d.doc_type,
                mention_count=d.mention_count,
            )
            for d in detail.documents
        ],
    )


@router.get("/graph/entities/{entity_id}/timeline")
async def get_entity_timeline(
    entity_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> TimelineOut:
    items = await correlations.timeline(session, user, entity_id)
    return TimelineOut(
        items=[
            TimelineItemOut(
                date=it.date, date_source=it.date_source,
                document=TimelineDocumentOut(
                    id=it.document_id, title=it.document_title, doc_type=it.doc_type
                ),
                passages=[
                    TimelinePassageOut(
                        chunk_id=p.chunk_id, snippet=p.snippet,
                        section_path=p.section_path, page=p.page, t0=p.t0,
                    )
                    for p in it.passages
                ],
            )
            for it in items
        ]
    )


@router.get("/graph/entities/{entity_id}/map")
async def get_entity_map(
    entity_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
    depth: int = Query(default=2, ge=1, le=3),
) -> GraphOut:
    result = await correlations.entity_map(
        session, user, entity_id, depth=depth, limit=settings.graph_max_nodes
    )
    return _graph_out(result)


@router.get("/documents/{document_id}/related")
async def get_related(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> RelatedOut:
    # Visibilité d'abord : document non autorisé → 404 (ne révèle pas l'existence).
    from helixrag_core.services import ingestion_service

    await ingestion_service.get_visible_document(session, user, document_id)
    items = await correlations.related(session, user, document_id)
    return RelatedOut(
        items=[
            RelatedDocumentOut(
                document=TimelineDocumentOut(
                    id=r.document_id, title=r.title, doc_type=r.doc_type
                ),
                strength=r.strength,
                reasons=[
                    RelatedReasonOut(type=rs.type, detail=rs.detail) for rs in r.reasons
                ],
            )
            for r in items
        ]
    )


@router.post("/documents/{document_id}/contradictions")
async def post_contradictions(
    document_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
) -> ContradictionsOut:
    # Visibilité d'abord : document non autorisé → 404.
    from helixrag_core.services import ingestion_service

    await ingestion_service.get_visible_document(session, user, document_id)
    result = await contra.detect_contradictions(
        session, user, document_id, settings=settings
    )
    return ContradictionsOut(
        pairs=[
            ContradictionPairOut(
                a=PassageRefOut(
                    chunk_id=p.a.chunk_id, document_id=p.a.document_id, snippet=p.a.snippet
                ),
                b=PassageRefOut(
                    chunk_id=p.b.chunk_id, document_id=p.b.document_id, snippet=p.b.snippet
                ),
                justification=p.justification,
            )
            for p in result.pairs
        ],
        judged_candidates=result.judged_candidates,
        model_id=result.model_id,
    )


def _job_out(job: IngestJob) -> IngestJobOut:
    return IngestJobOut(
        id=job.id, filename=job.filename, status=job.status, stage=job.stage,
        progress=job.progress, error=job.error, document_id=job.document_id,
        source_id=job.source_id, collection_id=job.collection_id,
        created_at=job.created_at, updated_at=job.updated_at,
    )


@router.post("/graph/extract", status_code=status.HTTP_202_ACCEPTED)
async def post_extract(
    body: GraphExtractIn,
    request: Request,
    session: SessionDep,
    _admin: AdminDep,
) -> GraphExtractOut:
    jobs = await extraction.create_extract_jobs(
        session, collection_id=body.collection_id, force=body.force
    )
    await session.flush()
    await session.commit()
    for job in jobs:
        await request.app.state.job_queue.enqueue(
            extraction.EXTRACT_JOB_NAME, job_id=job.id
        )
    return GraphExtractOut(jobs=[_job_out(job) for job in jobs])
