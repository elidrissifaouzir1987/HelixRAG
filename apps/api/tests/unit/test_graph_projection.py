"""Projection du sous-graphe autorisé (T002, R1, SC-005).

Le graphe est DÉRIVÉ des chunks autorisés. Cas critique SC-005 : une entité
mentionnée dans deux collections A et B, vue par un membre de A seulement, doit
apparaître mais SANS aucune mention/arête/document de B. Un membre sans collection
voit un graphe vide.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.models  # noqa: F401
from helixrag_core.db import Base, create_db_engine, create_session_factory, utcnow
from helixrag_core.graph import projection
from helixrag_core.models.collection import (
    Collection,
    CollectionMember,
    CollectionRole,
)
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

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def session(tmp_path: Path) -> AsyncIterator[AsyncSession]:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'graph.sqlite3').as_posix()}"
    engine = create_db_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = create_session_factory(engine)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


async def _collection(session: AsyncSession, name: str) -> Collection:
    coll = Collection(name=name)
    session.add(coll)
    await session.flush()
    return coll


async def _member(session: AsyncSession, email: str, *collections: Collection) -> User:
    user = User(
        email=email, display_name=email, password_hash="x", role=UserRole.MEMBER,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    for coll in collections:
        session.add(
            CollectionMember(
                collection_id=coll.id, user_id=user.id,
                collection_role=CollectionRole.READER,
            )
        )
    await session.flush()
    return user


async def _admin(session: AsyncSession) -> User:
    user = User(
        email="admin@x", display_name="admin", password_hash="x",
        role=UserRole.ADMIN, is_active=True,
    )
    session.add(user)
    await session.flush()
    return user


async def _entity(session: AsyncSession, name: str, kind: EntityKind) -> Entity:
    ent = Entity(name=name, normalized=name.lower(), kind=kind)
    session.add(ent)
    await session.flush()
    return ent


async def _document_with_chunk(
    session: AsyncSession,
    *,
    collection: Collection,
    title: str,
    text: str,
    entities: list[Entity],
    status: DocumentStatus = DocumentStatus.ACTIVE,
    meta: dict[str, object] | None = None,
) -> tuple[Document, Chunk]:
    source = Source(
        connector_slug="folder", name=f"src-{title}-{uuid.uuid4().hex[:6]}",
        collection_id=collection.id,
    )
    session.add(source)
    await session.flush()
    doc = Document(
        content_hash=uuid.uuid4().hex, title=title, doc_type=DocType.TEXT,
        status=status, meta=meta or {},
    )
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id, version_no=1, content_hash=doc.content_hash,
        blob_key="k", is_current=True,
    )
    session.add(version)
    await session.flush()
    chunk = Chunk(version_id=version.id, position=0, text=text)
    session.add(chunk)
    await session.flush()
    for ent in entities:
        session.add(ChunkEntity(chunk_id=chunk.id, entity_id=ent.id))
    now = utcnow()
    session.add(
        DocumentLocation(
            document_id=doc.id, source_id=source.id, path=f"/{title}",
            first_seen_at=now, last_seen_at=now,
        )
    )
    await session.flush()
    return doc, chunk


# ── SC-005 : entité partagée entre deux collections ──────────────────────────


async def test_shared_entity_visible_but_only_authorized_side(
    session: AsyncSession,
) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    omniscia = await _entity(session, "Omniscia", EntityKind.PROJECT)
    alice = await _entity(session, "Alice", EntityKind.PERSON)
    bob = await _entity(session, "Bob", EntityKind.PERSON)

    # Collection A : Omniscia + Alice co-mentionnés.
    await _document_with_chunk(
        session, collection=coll_a, title="DocA",
        text="Omniscia et Alice", entities=[omniscia, alice],
    )
    # Collection B : Omniscia + Bob co-mentionnés.
    doc_b, _ = await _document_with_chunk(
        session, collection=coll_b, title="DocB",
        text="Omniscia et Bob", entities=[omniscia, bob],
    )
    member_a = await _member(session, "a@x", coll_a)
    await session.commit()

    result = await projection.build_graph(session, member_a)

    labels = {n.label for n in result.nodes}
    # Voit Omniscia (présent en A) et Alice ; jamais Bob (collection B).
    assert "Omniscia" in labels
    assert "Alice" in labels
    assert "Bob" not in labels
    # Document B invisible.
    assert "DocB" not in labels
    assert "DocA" in labels

    # Aucune arête ne touche Bob ni DocB.
    node_ids = {n.id for n in result.nodes}
    assert bob.id not in node_ids
    assert doc_b.id not in node_ids
    for edge in result.edges:
        assert edge.src in node_ids and edge.dst in node_ids

    # co_occurs Omniscia↔Alice présent, poids 1 (un seul chunk autorisé).
    co = [e for e in result.edges if e.relation == "co_occurs"]
    assert len(co) == 1
    assert co[0].weight == 1.0


async def test_member_without_collection_sees_empty_graph(
    session: AsyncSession,
) -> None:
    coll = await _collection(session, "Secret")
    ent = await _entity(session, "Secret", EntityKind.ORG)
    await _document_with_chunk(
        session, collection=coll, title="D", text="Secret", entities=[ent]
    )
    outsider = await _member(session, "out@x")  # aucune collection
    await session.commit()

    result = await projection.build_graph(session, outsider)
    assert result.nodes == []
    assert result.edges == []
    assert result.total_nodes == 0


async def test_admin_sees_everything(session: AsyncSession) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    e1 = await _entity(session, "E1", EntityKind.ORG)
    e2 = await _entity(session, "E2", EntityKind.ORG)
    await _document_with_chunk(
        session, collection=coll_a, title="DA", text="E1", entities=[e1]
    )
    await _document_with_chunk(
        session, collection=coll_b, title="DB", text="E2", entities=[e2]
    )
    admin = await _admin(session)
    await session.commit()

    result = await projection.build_graph(session, admin)
    labels = {n.label for n in result.nodes}
    assert {"E1", "E2", "DA", "DB"} <= labels


# ── Filtres & documents removed ──────────────────────────────────────────────


async def test_filter_by_entity_kind(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    person = await _entity(session, "Alice", EntityKind.PERSON)
    org = await _entity(session, "Acme", EntityKind.ORG)
    await _document_with_chunk(
        session, collection=coll, title="D", text="Alice Acme",
        entities=[person, org],
    )
    admin = await _admin(session)
    await session.commit()

    result = await projection.build_graph(
        session, admin, entity_kind=EntityKind.PERSON
    )
    entity_labels = {n.label for n in result.nodes if n.kind == "entity"}
    assert entity_labels == {"Alice"}
    assert "Acme" not in entity_labels


async def test_filter_by_name_query(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    a = await _entity(session, "Omniscia", EntityKind.PROJECT)
    b = await _entity(session, "Helios", EntityKind.PROJECT)
    await _document_with_chunk(
        session, collection=coll, title="D", text="Omniscia Helios", entities=[a, b]
    )
    admin = await _admin(session)
    await session.commit()

    result = await projection.build_graph(session, admin, q="omni")
    entity_labels = {n.label for n in result.nodes if n.kind == "entity"}
    assert entity_labels == {"Omniscia"}


async def test_removed_document_excluded(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    ent = await _entity(session, "Ghost", EntityKind.ORG)
    await _document_with_chunk(
        session, collection=coll, title="Gone", text="Ghost", entities=[ent],
        status=DocumentStatus.REMOVED,
    )
    admin = await _admin(session)
    await session.commit()

    result = await projection.build_graph(session, admin)
    assert result.nodes == []


async def test_truncation_keeps_top_degree(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    hub = await _entity(session, "Hub", EntityKind.ORG)
    # Hub co-mentionné avec 5 entités → degré élevé ; chacune des feuilles a degré 2.
    leaves = [await _entity(session, f"L{i}", EntityKind.OTHER) for i in range(5)]
    for i, leaf in enumerate(leaves):
        await _document_with_chunk(
            session, collection=coll, title=f"D{i}", text="x",
            entities=[hub, leaf],
        )
    admin = await _admin(session)
    await session.commit()

    result = await projection.build_graph(session, admin, limit=2)
    assert result.truncated is True
    assert len(result.nodes) == 2
    # Le nœud de plus haut degré (Hub) est conservé.
    assert any(n.label == "Hub" for n in result.nodes)


# ── Détail d'entité (mentions ancrées, cloisonné) ────────────────────────────


async def test_entity_detail_only_authorized_mentions(session: AsyncSession) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    omniscia = await _entity(session, "Omniscia", EntityKind.PROJECT)
    await _document_with_chunk(
        session, collection=coll_a, title="DocA",
        text="Omniscia en A", entities=[omniscia],
    )
    await _document_with_chunk(
        session, collection=coll_b, title="DocB",
        text="Omniscia en B", entities=[omniscia],
    )
    member_a = await _member(session, "a@x", coll_a)
    await session.commit()

    detail = await projection.entity_detail(session, member_a, omniscia.id)
    assert detail is not None
    assert detail.name == "Omniscia"
    titles = {d.title for d in detail.documents}
    assert titles == {"DocA"}  # jamais DocB
    assert all("en A" in m.snippet for m in detail.mentions)


async def test_entity_detail_none_when_no_authorized_mention(
    session: AsyncSession,
) -> None:
    coll = await _collection(session, "A")
    ent = await _entity(session, "Hidden", EntityKind.ORG)
    await _document_with_chunk(
        session, collection=coll, title="D", text="Hidden", entities=[ent]
    )
    outsider = await _member(session, "out@x")
    await session.commit()

    detail = await projection.entity_detail(session, outsider, ent.id)
    assert detail is None


async def test_entity_map_neighbourhood(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    center = await _entity(session, "Center", EntityKind.PROJECT)
    near = await _entity(session, "Near", EntityKind.ORG)
    far = await _entity(session, "Far", EntityKind.ORG)
    # Center↔Near co-occur ; Near↔Far co-occur (Far à 2 sauts de Center).
    await _document_with_chunk(
        session, collection=coll, title="D1", text="x", entities=[center, near]
    )
    await _document_with_chunk(
        session, collection=coll, title="D2", text="y", entities=[near, far]
    )
    admin = await _admin(session)
    await session.commit()

    depth1 = await projection.entity_map(session, admin, center.id, depth=1)
    labels1 = {n.label for n in depth1.nodes}
    assert "Center" in labels1 and "Near" in labels1
    # Far est à 2 sauts → absent en depth 1.
    assert "Far" not in labels1

    depth2 = await projection.entity_map(session, admin, center.id, depth=2)
    labels2 = {n.label for n in depth2.nodes}
    assert "Far" in labels2
