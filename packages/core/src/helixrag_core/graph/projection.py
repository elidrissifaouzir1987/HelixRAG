"""Projection du sous-graphe AUTORISÉ (T002, R1, constitution VI, SC-005).

Le graphe n'est JAMAIS lu depuis la table `entities` seule : il est DÉRIVÉ des
chunks que l'utilisateur a le droit de voir. Un nœud entité n'existe que si ≥ 1
chunk autorisé le mentionne ; degrés et arêtes sont recalculés sur ce
sous-ensemble — jamais les compteurs globaux.

Chunk autorisé = jointure
`chunk_entities → chunks → document_versions(is_current) → documents(active) →
document_locations → sources → collections ∩ collections du user` (admin = tout,
et les doublons `duplicate_of` sont exclus, comme le service).

SC-005 (testé) : une entité mentionnée en collection A et B, vue par un membre de
A seulement → l'entité apparaît, mais seulement ses mentions/arêtes/documents de A.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.graph.communities import assign_communities
from helixrag_core.models.collection import CollectionMember
from helixrag_core.models.document import (
    Chunk,
    DocType,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.entity import ChunkEntity, Entity, EntityKind
from helixrag_core.models.source import Source
from helixrag_core.models.user import User, UserRole


@dataclass(frozen=True)
class GraphNode:
    id: uuid.UUID
    kind: str  # "entity" | "document"
    label: str
    degree: int
    entity_kind: str | None = None
    doc_type: str | None = None
    # Communauté Louvain (calculée sur le sous-graphe autorisé, stable).
    community: int | None = None


@dataclass(frozen=True)
class GraphEdgeOut:
    src: uuid.UUID
    dst: uuid.UUID
    relation: str
    weight: float


@dataclass(frozen=True)
class GraphResult:
    nodes: list[GraphNode]
    edges: list[GraphEdgeOut]
    truncated: bool
    total_nodes: int


@dataclass
class _AllowedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    doc_type: str
    collection_id: uuid.UUID


@dataclass
class _AllowedEntity:
    entity_id: uuid.UUID
    name: str
    kind: EntityKind
    aliases: list[str] = field(default_factory=list)


def visible_collection_ids(user: User) -> Select[tuple[uuid.UUID]]:
    """Sous-requête des collections visibles par l'utilisateur (member)."""
    return select(CollectionMember.collection_id).where(
        CollectionMember.user_id == user.id
    )


def _allowed_chunks_query(
    user: User,
    *,
    collection_id: uuid.UUID | None = None,
) -> Select[tuple[uuid.UUID, uuid.UUID, str, DocType, uuid.UUID]]:
    """Chunks servis et autorisés : (chunk_id, doc_id, title, doc_type, collection_id).

    Un chunk peut apparaître pour plusieurs collections s'il est localisé dans
    plusieurs sources → on distinct sur toutes les colonnes (une ligne par
    (chunk, collection) autorisée), ce qui matérialise le cloisonnement R1.
    """
    query = (
        select(
            Chunk.id.label("id"),
            Document.id.label("document_id"),
            Document.title.label("title"),
            Document.doc_type.label("doc_type"),
            Source.collection_id.label("collection_id"),
        )
        .join(ChunkEntity, ChunkEntity.chunk_id == Chunk.id)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .join(DocumentLocation, DocumentLocation.document_id == Document.id)
        .join(Source, DocumentLocation.source_id == Source.id)
        .where(
            DocumentVersion.is_current.is_(True),
            Document.status == DocumentStatus.ACTIVE,
            Chunk.duplicate_of.is_(None),
        )
        .distinct()
    )
    if user.role != UserRole.ADMIN:
        query = query.where(Source.collection_id.in_(visible_collection_ids(user)))
    if collection_id is not None:
        query = query.where(Source.collection_id == collection_id)
    return query


async def _load_projection(
    session: AsyncSession,
    user: User,
    *,
    collection_id: uuid.UUID | None,
) -> tuple[
    dict[uuid.UUID, _AllowedChunk],
    dict[uuid.UUID, set[uuid.UUID]],  # chunk_id -> entity_ids
    dict[uuid.UUID, _AllowedEntity],
]:
    """Charge chunks autorisés, mentions (chunk→entities) et entités impliquées."""
    rows = (await session.execute(_allowed_chunks_query(user, collection_id=collection_id))).all()
    chunks: dict[uuid.UUID, _AllowedChunk] = {}
    for chunk_id, doc_id, title, doc_type, coll_id in rows:
        # Une entité peut être servie via plusieurs collections ; pour la
        # projection d'ensemble on garde une entrée par chunk (le cloisonnement
        # collection est déjà appliqué par le WHERE). On mémorise la première
        # collection vue (suffisant : le chunk EST autorisé).
        if chunk_id not in chunks:
            chunks[chunk_id] = _AllowedChunk(
                chunk_id=chunk_id, document_id=doc_id, document_title=title,
                doc_type=str(doc_type), collection_id=coll_id,
            )

    if not chunks:
        return {}, {}, {}

    chunk_ids = list(chunks)
    mention_rows = (
        await session.execute(
            select(ChunkEntity.chunk_id, ChunkEntity.entity_id).where(
                ChunkEntity.chunk_id.in_(chunk_ids)
            )
        )
    ).all()
    mentions: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    entity_ids: set[uuid.UUID] = set()
    for chunk_id, entity_id in mention_rows:
        mentions[chunk_id].add(entity_id)
        entity_ids.add(entity_id)

    entities: dict[uuid.UUID, _AllowedEntity] = {}
    if entity_ids:
        for ent in await session.scalars(
            select(Entity).where(Entity.id.in_(entity_ids))
        ):
            entities[ent.id] = _AllowedEntity(
                entity_id=ent.id, name=ent.name, kind=ent.kind,
                aliases=list(ent.aliases or []),
            )
    return chunks, mentions, entities


def _matches_query(name: str, aliases: list[str], q: str) -> bool:
    needle = q.strip().lower()
    if not needle:
        return True
    if needle in name.lower():
        return True
    return any(needle in a.lower() for a in aliases)


async def build_graph(
    session: AsyncSession,
    user: User,
    *,
    entity_kind: EntityKind | None = None,
    collection_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int = 400,
) -> GraphResult:
    """Construit le sous-graphe autorisé filtré (kind/collection/q) et plafonné.

    Nœuds = entités (autorisées, filtrées) + documents qui les mentionnent ;
    arêtes = mentions (entité→document, recalculées) + co_occurs (entité↔entité,
    poids = nb de chunks autorisés partagés). Au-delà de `limit` nœuds, seuls les
    plus connectés (degré décroissant) sont renvoyés (`truncated=True`).
    """
    allowed_chunks, mentions, entities = await _load_projection(
        session, user, collection_id=collection_id
    )
    if not allowed_chunks:
        return GraphResult(nodes=[], edges=[], truncated=False, total_nodes=0)

    # Filtre entités par kind / q → ensemble d'entités retenues.
    kept_entities: dict[uuid.UUID, _AllowedEntity] = {}
    for eid, ent in entities.items():
        if entity_kind is not None and ent.kind != entity_kind:
            continue
        if q and not _matches_query(ent.name, ent.aliases, q):
            continue
        kept_entities[eid] = ent

    # Mentions entité→document recalculées sur le sous-ensemble autorisé :
    # (entity_id, document_id) -> nb de chunks autorisés distincts.
    ent_doc_weight: dict[tuple[uuid.UUID, uuid.UUID], int] = defaultdict(int)
    # co_occurs recalculé : (min,max entity) -> nb chunks autorisés partagés.
    co_weight: dict[tuple[uuid.UUID, uuid.UUID], int] = defaultdict(int)
    doc_ids: set[uuid.UUID] = set()

    for chunk_id, ac in allowed_chunks.items():
        ents_here = [e for e in mentions.get(chunk_id, set()) if e in kept_entities]
        if not ents_here:
            continue
        for eid in ents_here:
            ent_doc_weight[(eid, ac.document_id)] += 1
            doc_ids.add(ac.document_id)
        for i in range(len(ents_here)):
            for j in range(i + 1, len(ents_here)):
                a, b = sorted((ents_here[i], ents_here[j]), key=str)
                co_weight[(a, b)] += 1

    # Degré (recalculé) : entité = #docs mentionnés + #voisins co_occurs ;
    # document = #entités qui le mentionnent.
    entity_degree: dict[uuid.UUID, int] = defaultdict(int)
    doc_degree: dict[uuid.UUID, int] = defaultdict(int)
    for (eid, did) in ent_doc_weight:
        entity_degree[eid] += 1
        doc_degree[did] += 1
    for (a, b) in co_weight:
        entity_degree[a] += 1
        entity_degree[b] += 1

    # Un nœud entité n'est présent que s'il a ≥1 arête dans le sous-graphe.
    present_entities = {
        eid for eid in kept_entities if entity_degree.get(eid, 0) > 0
    }
    # Un document n'est présent que s'il est mentionné par une entité retenue.
    present_docs = {did for did in doc_ids if doc_degree.get(did, 0) > 0}

    # Titre + doc_type des documents présents (via allowed_chunks).
    doc_meta: dict[uuid.UUID, tuple[str, str]] = {}
    for ac in allowed_chunks.values():
        if ac.document_id in present_docs:
            doc_meta.setdefault(ac.document_id, (ac.document_title, ac.doc_type))

    nodes: list[GraphNode] = []
    for eid in present_entities:
        ent = kept_entities[eid]
        nodes.append(
            GraphNode(
                id=eid, kind="entity", label=ent.name,
                degree=entity_degree[eid], entity_kind=ent.kind.value,
            )
        )
    for did in present_docs:
        title, doc_type = doc_meta.get(did, ("", "text"))
        nodes.append(
            GraphNode(
                id=did, kind="document", label=title,
                degree=doc_degree[did], doc_type=doc_type,
            )
        )

    total_nodes = len(nodes)
    # Plafond : garde les plus connectés (SC-007) ; documents et entités confondus.
    nodes.sort(key=lambda n: (-n.degree, n.label))
    truncated = total_nodes > limit
    if truncated:
        nodes = nodes[:limit]
    kept_ids = {n.id for n in nodes}

    edges: list[GraphEdgeOut] = []
    for (eid, did), w in ent_doc_weight.items():
        if eid in kept_ids and did in kept_ids:
            edges.append(GraphEdgeOut(src=eid, dst=did, relation="mentions", weight=float(w)))
    for (a, b), w in co_weight.items():
        if a in kept_ids and b in kept_ids:
            edges.append(GraphEdgeOut(src=a, dst=b, relation="co_occurs", weight=float(w)))

    # Communautés Louvain sur le sous-graphe autorisé final (après plafond) :
    # calculées APRÈS le cloisonnement R1, jamais sur le graphe global.
    membership = assign_communities([n.id for n in nodes], edges)
    nodes = [replace(n, community=membership.get(n.id)) for n in nodes]

    return GraphResult(
        nodes=nodes, edges=edges, truncated=truncated, total_nodes=total_nodes
    )


# ── Détail d'une entité (mentions ancrées + documents), autorisé ─────────────


@dataclass(frozen=True)
class MentionRef:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    snippet: str
    section_path: list[str]
    page: int | None
    t0: float | None


@dataclass(frozen=True)
class DocumentMention:
    id: uuid.UUID
    title: str
    doc_type: str
    mention_count: int


@dataclass(frozen=True)
class EntityDetail:
    id: uuid.UUID
    name: str
    kind: str
    aliases: list[str]
    degree: int
    mentions: list[MentionRef]
    documents: list[DocumentMention]


def _snippet(text: str, limit: int = 240) -> str:
    text = " ".join(text.split())
    return text[:limit]


async def entity_detail(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> EntityDetail | None:
    """Détail d'une entité : mentions ancrées + documents, filtrés aux chunks
    autorisés (R1/SC-005). None si l'entité n'a aucune mention autorisée."""
    entity = await session.get(Entity, entity_id)
    if entity is None:
        return None

    # Chunks autorisés qui mentionnent CETTE entité.
    subq = _allowed_chunks_query(user).subquery()
    rows = (
        await session.execute(
            select(
                Chunk.id, Chunk.text, Chunk.section_path, Chunk.page, Chunk.t0,
                subq.c.document_id, subq.c.title,
            )
            .join(subq, subq.c.id == Chunk.id)
            .join(ChunkEntity, ChunkEntity.chunk_id == Chunk.id)
            .where(ChunkEntity.entity_id == entity_id)
        )
    ).all()

    mentions: list[MentionRef] = []
    doc_counts: dict[uuid.UUID, DocumentMention] = {}
    doc_types: dict[uuid.UUID, str] = {}
    # doc_type via une passe séparée (léger) : on récupère depuis allowed subq déjà.
    doc_type_rows = (
        await session.execute(
            select(subq.c.document_id, subq.c.doc_type).distinct()
        )
    ).all()
    for did, dtype in doc_type_rows:
        doc_types[did] = str(dtype)

    counts: dict[uuid.UUID, int] = defaultdict(int)
    doc_titles: dict[uuid.UUID, str] = {}
    seen: set[uuid.UUID] = set()
    for chunk_id, text, section_path, page, t0, doc_id, title in rows:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        mentions.append(
            MentionRef(
                chunk_id=chunk_id, document_id=doc_id, document_title=title,
                snippet=_snippet(text), section_path=list(section_path or []),
                page=page, t0=t0,
            )
        )
        counts[doc_id] += 1
        doc_titles[doc_id] = title

    if not mentions:
        return None

    for did, cnt in counts.items():
        doc_counts[did] = DocumentMention(
            id=did, title=doc_titles[did],
            doc_type=doc_types.get(did, "text"), mention_count=cnt,
        )

    degree = len(doc_counts)
    return EntityDetail(
        id=entity.id, name=entity.name, kind=entity.kind.value,
        aliases=list(entity.aliases or []), degree=degree,
        mentions=mentions,
        documents=sorted(doc_counts.values(), key=lambda d: (-d.mention_count, d.title)),
    )


async def entity_map(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    *,
    depth: int = 2,
    limit: int = 400,
) -> GraphResult:
    """Voisinage 1-2 sauts d'une entité, même forme que /graph (R1, FR-005).

    Réutilise `build_graph` puis restreint au sous-graphe atteignable depuis
    l'entité centre en `depth` sauts (arêtes co_occurs entre entités + mentions
    entité→document). L'entité doit être autorisée (présente dans le graphe).
    """
    full = await build_graph(session, user, limit=max(limit, 10_000))
    node_by_id = {n.id: n for n in full.nodes}
    if entity_id not in node_by_id:
        return GraphResult(nodes=[], edges=[], truncated=False, total_nodes=0)

    adjacency: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for e in full.edges:
        adjacency[e.src].add(e.dst)
        adjacency[e.dst].add(e.src)

    reachable: set[uuid.UUID] = {entity_id}
    frontier: set[uuid.UUID] = {entity_id}
    for _ in range(max(depth, 1)):
        nxt: set[uuid.UUID] = set()
        for nid in frontier:
            nxt |= adjacency.get(nid, set())
        new = nxt - reachable
        reachable |= new
        frontier = new
        if not frontier:
            break

    sub_nodes = [node_by_id[nid] for nid in reachable if nid in node_by_id]
    sub_nodes.sort(key=lambda n: (-n.degree, n.label))
    total = len(sub_nodes)
    truncated = total > limit
    if truncated:
        sub_nodes = sub_nodes[:limit]
    kept = {n.id for n in sub_nodes}
    sub_edges = [e for e in full.edges if e.src in kept and e.dst in kept]

    return GraphResult(
        nodes=sub_nodes, edges=sub_edges, truncated=truncated, total_nodes=total
    )
