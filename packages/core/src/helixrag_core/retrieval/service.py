"""Service de retrieval hybride (R1/R2) — `retrieve(query, user, scope)`.

Pipeline :
1. embed la requête (MLClient, kind="query") ;
2. vector_search + lexical_search scopés (backend SQLite ou Postgres) ;
3. fusion RRF (rang only) → top ; expansion graphe 1 saut (poids x0,5) ;
4. rerank cross-encoder du top-N + seuil `retrieval_min_score` ;
5. hydrate les passages retenus (titre doc, ancrage, extrait, version).

Le SCOPE (collections visibles ∩ scope conversation) est calculé DANS la requête à
chaque branche (SC-005). Une `RetrievalTrace` (candidats/retenus/timings) accompagne
le résultat pour la persistance admin (FR-015).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models import User, UserRole
from helixrag_core.models.collection import CollectionMember
from helixrag_core.models.document import (
    Chunk,
    DocType,
    Document,
    DocumentVersion,
)
from helixrag_core.retrieval.backend import SearchBackend
from helixrag_core.retrieval.fusion import (
    Candidate,
    expand_graph_neighbors,
    reciprocal_rank_fusion,
)
from helixrag_core.retrieval.rerank import RerankedPassage, rerank_and_threshold

_SNIPPET_MAX = 500
_GRAPH_SEED_TOP = 10
_GRAPH_WEIGHT = 0.5


@dataclass(frozen=True)
class RetrievedPassage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    doc_type: DocType
    text: str
    snippet: str
    score: float
    section_path: list[str]
    page: int | None
    t0: float | None
    t1: float | None
    version_no: int


@dataclass
class RetrievalTrace:
    rewritten_queries: list[str] = field(default_factory=list)
    candidates: list[dict[str, object]] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievalResult:
    passages: list[RetrievedPassage]
    trace: RetrievalTrace


def _snippet(text: str) -> str:
    text = " ".join(text.split())
    return text[:_SNIPPET_MAX]


async def _visible_collection_ids(session: AsyncSession, user: User) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(CollectionMember.collection_id).where(CollectionMember.user_id == user.id)
    )
    return list(rows)


async def resolve_scope(
    session: AsyncSession,
    user: User,
    scope_collection_ids: list[uuid.UUID] | None,
) -> list[uuid.UUID] | None:
    """Périmètre effectif de recherche = collections visibles ∩ scope demandé.

    - admin sans scope → None (aucune restriction) ;
    - membre → ses collections, intersectées avec le scope conversation s'il existe.
    Le résultat vide `[]` signifie « aucune collection » (jamais de fuite).
    """
    if user.role == UserRole.ADMIN:
        if not scope_collection_ids:
            return None
        return list(scope_collection_ids)
    visible = set(await _visible_collection_ids(session, user))
    if scope_collection_ids:
        visible &= set(scope_collection_ids)
    return list(visible)


async def retrieve(
    session: AsyncSession,
    backend: SearchBackend,
    ml: MLClientProtocol,
    settings: Settings,
    *,
    query: str,
    user: User,
    scope_collection_ids: list[uuid.UUID] | None = None,
    rewritten_queries: list[str] | None = None,
) -> RetrievalResult:
    trace = RetrievalTrace(rewritten_queries=rewritten_queries or [])
    collection_ids = await resolve_scope(session, user, scope_collection_ids)

    t0 = time.perf_counter()
    query_embedding = (await ml.embed_texts([query], kind="query"))[0]
    trace.timings_ms["embed"] = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    vector_hits = await backend.vector_search(
        query_embedding, collection_ids=collection_ids, limit=settings.retrieval_top_k
    )
    lexical_hits = await backend.lexical_search(
        query, collection_ids=collection_ids, limit=settings.retrieval_top_k
    )
    trace.timings_ms["search"] = (time.perf_counter() - t0) * 1000

    fused = reciprocal_rank_fusion(
        {"vector": vector_hits, "lexical": lexical_hits}, k=settings.rrf_k
    )

    # Expansion graphe (1 saut) depuis les top-10 chunks fusionnés, restreinte au scope.
    ordered = sorted(fused.items(), key=lambda kv: kv[1][0], reverse=True)
    seed_ids = [cid for cid, _ in ordered[:_GRAPH_SEED_TOP]]
    scoped_ids = {h.chunk_id for h in vector_hits} | {h.chunk_id for h in lexical_hits}
    t0 = time.perf_counter()
    neighbors = await expand_graph_neighbors(
        session, seed_ids, scoped_chunk_ids=scoped_ids, exclude=set(fused)
    )
    trace.timings_ms["graph"] = (time.perf_counter() - t0) * 1000

    candidates: dict[uuid.UUID, Candidate] = {
        cid: Candidate(chunk_id=cid, score=score, source=source)
        for cid, (score, source) in fused.items()
    }
    graph_base = ordered[0][1][0] if ordered else 1.0 / (settings.rrf_k + 1)
    for cid in neighbors:
        candidates[cid] = Candidate(
            chunk_id=cid, score=graph_base * _GRAPH_WEIGHT, source="graph"
        )

    top = sorted(candidates.values(), key=lambda c: c.score, reverse=True)[
        : settings.rerank_top_n
    ]
    trace.candidates = [
        {"chunk_id": str(c.chunk_id), "source": c.source, "rank": i, "score": c.score}
        for i, c in enumerate(top)
    ]

    # Hydrate les textes du top-N pour le rerank.
    texts = await _load_chunk_texts(session, [c.chunk_id for c in top])
    rerank_input = [(c.chunk_id, texts[c.chunk_id]) for c in top if c.chunk_id in texts]

    t0 = time.perf_counter()
    reranked = await rerank_and_threshold(
        ml,
        query,
        rerank_input,
        min_score=settings.retrieval_min_score,
        max_passages=settings.retrieval_max_passages,
    )
    trace.timings_ms["rerank"] = (time.perf_counter() - t0) * 1000
    trace.kept = [str(p.chunk_id) for p in reranked]

    passages = await _hydrate_passages(session, reranked)
    return RetrievalResult(passages=passages, trace=trace)


async def _load_chunk_texts(
    session: AsyncSession, chunk_ids: list[uuid.UUID]
) -> dict[uuid.UUID, str]:
    if not chunk_ids:
        return {}
    rows = await session.execute(
        select(Chunk.id, Chunk.text).where(Chunk.id.in_(chunk_ids))
    )
    return {cid: text for cid, text in rows.all()}


async def _hydrate_passages(
    session: AsyncSession, reranked: list[RerankedPassage]
) -> list[RetrievedPassage]:
    if not reranked:
        return []
    chunk_ids = [p.chunk_id for p in reranked]
    score_by_id = {p.chunk_id: p.score for p in reranked}
    rows = await session.execute(
        select(Chunk, DocumentVersion.version_no, Document.id, Document.title, Document.doc_type)
        .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(Chunk.id.in_(chunk_ids))
    )
    by_id: dict[uuid.UUID, RetrievedPassage] = {}
    for chunk, version_no, doc_id, title, doc_type in rows.all():
        by_id[chunk.id] = RetrievedPassage(
            chunk_id=chunk.id,
            document_id=doc_id,
            document_title=title,
            doc_type=doc_type,
            text=chunk.text,
            snippet=_snippet(chunk.text),
            score=score_by_id[chunk.id],
            section_path=chunk.section_path,
            page=chunk.page,
            t0=chunk.t0,
            t1=chunk.t1,
            version_no=version_no,
        )
    # Conserve l'ordre du rerank (score décroissant).
    return [by_id[cid] for cid in chunk_ids if cid in by_id]
