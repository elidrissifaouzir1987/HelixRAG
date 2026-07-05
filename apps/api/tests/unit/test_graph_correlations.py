"""Corrélations : timeline, related (T004, FR-004/006).

Fixtures de graphe dédiées. Timeline : dates meta source ordonnées, repli
ingestion. Related : classement par force (entités partagées pondérées + version).
Permissions : les corrélations ne sortent jamais des collections du user (R1).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.models  # noqa: F401
from helixrag_core.db import Base, create_db_engine, create_session_factory, utcnow
from helixrag_core.graph import correlations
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
    url = f"sqlite+aiosqlite:///{(tmp_path / 'corr.sqlite3').as_posix()}"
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


async def _member(session: AsyncSession, email: str, *colls: Collection) -> User:
    user = User(
        email=email, display_name=email, password_hash="x",
        role=UserRole.MEMBER, is_active=True,
    )
    session.add(user)
    await session.flush()
    for c in colls:
        session.add(
            CollectionMember(
                collection_id=c.id, user_id=user.id,
                collection_role=CollectionRole.READER,
            )
        )
    await session.flush()
    return user


async def _admin(session: AsyncSession) -> User:
    u = User(
        email="admin@x", display_name="a", password_hash="x",
        role=UserRole.ADMIN, is_active=True,
    )
    session.add(u)
    await session.flush()
    return u


async def _entity(session: AsyncSession, name: str) -> Entity:
    e = Entity(name=name, normalized=name.lower(), kind=EntityKind.PROJECT)
    session.add(e)
    await session.flush()
    return e


async def _doc(
    session: AsyncSession,
    *,
    collection: Collection,
    title: str,
    entity_mentions: dict[Entity, int],
    meta: dict[str, object] | None = None,
    created_at: datetime | None = None,
) -> Document:
    source = Source(
        connector_slug="folder", name=f"s-{uuid.uuid4().hex[:6]}",
        collection_id=collection.id,
    )
    session.add(source)
    await session.flush()
    doc = Document(
        content_hash=uuid.uuid4().hex, title=title, doc_type=DocType.TEXT,
        status=DocumentStatus.ACTIVE, meta=meta or {},
    )
    if created_at is not None:
        doc.created_at = created_at
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id, version_no=1, content_hash=doc.content_hash,
        blob_key="k", is_current=True,
    )
    session.add(version)
    await session.flush()
    # Un chunk par occurrence pour matérialiser mention_count.
    pos = 0
    for ent, count in entity_mentions.items():
        for _ in range(count):
            chunk = Chunk(version_id=version.id, position=pos, text=f"{ent.name} #{pos}")
            session.add(chunk)
            await session.flush()
            session.add(ChunkEntity(chunk_id=chunk.id, entity_id=ent.id))
            pos += 1
    now = utcnow()
    session.add(
        DocumentLocation(
            document_id=doc.id, source_id=source.id, path=f"/{title}",
            first_seen_at=now, last_seen_at=now,
        )
    )
    await session.flush()
    return doc


# ── Timeline ─────────────────────────────────────────────────────────────────


async def test_timeline_orders_by_source_date(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    ent = await _entity(session, "Omniscia")
    await _doc(
        session, collection=coll, title="Récent", entity_mentions={ent: 1},
        meta={"date": "2025-06-01"},
    )
    await _doc(
        session, collection=coll, title="Ancien", entity_mentions={ent: 1},
        meta={"created": "2020-01-15T09:00:00Z"},
    )
    await _doc(
        session, collection=coll, title="Milieu", entity_mentions={ent: 1},
        meta={"modified": "2023-03-03"},
    )
    admin = await _admin(session)
    await session.commit()

    items = await correlations.timeline(session, admin, ent.id)
    titles = [it.document_title for it in items]
    assert titles == ["Ancien", "Milieu", "Récent"]
    assert all(it.date_source == "source" for it in items)


async def test_timeline_falls_back_to_ingestion_date(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    ent = await _entity(session, "X")
    old = utcnow() - timedelta(days=10)
    new = utcnow()
    await _doc(
        session, collection=coll, title="SansDate1", entity_mentions={ent: 1},
        created_at=new,
    )
    await _doc(
        session, collection=coll, title="SansDate0", entity_mentions={ent: 1},
        created_at=old,
    )
    admin = await _admin(session)
    await session.commit()

    items = await correlations.timeline(session, admin, ent.id)
    assert [it.document_title for it in items] == ["SansDate0", "SansDate1"]
    assert all(it.date_source == "ingestion" for it in items)


async def test_timeline_empty_for_unmentioned_entity(session: AsyncSession) -> None:
    ent = await _entity(session, "Lonely")
    admin = await _admin(session)
    await session.commit()
    assert await correlations.timeline(session, admin, ent.id) == []


async def test_timeline_respects_permissions(session: AsyncSession) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    ent = await _entity(session, "Shared")
    await _doc(
        session, collection=coll_a, title="InA", entity_mentions={ent: 1},
        meta={"date": "2024-01-01"},
    )
    await _doc(
        session, collection=coll_b, title="InB", entity_mentions={ent: 1},
        meta={"date": "2024-02-01"},
    )
    member_a = await _member(session, "a@x", coll_a)
    await session.commit()

    items = await correlations.timeline(session, member_a, ent.id)
    assert [it.document_title for it in items] == ["InA"]


# ── Related ──────────────────────────────────────────────────────────────────


async def test_related_ranked_by_shared_entities(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    a = await _entity(session, "Alpha")
    b = await _entity(session, "Beta")
    c = await _entity(session, "Gamma")
    # Source : Alpha x2, Beta x1.
    source_doc = await _doc(
        session, collection=coll, title="Source",
        entity_mentions={a: 2, b: 1},
    )
    # Strong : Alpha x2, Beta x2 → partage Alpha (min 2) + Beta (min 1) = 3.
    strong = await _doc(
        session, collection=coll, title="Strong",
        entity_mentions={a: 2, b: 2},
    )
    # Weak : Alpha x1 → partage Alpha (min 1) = 1.
    weak = await _doc(
        session, collection=coll, title="Weak", entity_mentions={a: 1},
    )
    # Unrelated : Gamma seulement → aucun partage.
    await _doc(session, collection=coll, title="None", entity_mentions={c: 1})
    admin = await _admin(session)
    await session.commit()

    items = await correlations.related(session, admin, source_doc.id)
    titles = [it.title for it in items]
    assert titles[0] == "Strong"
    assert "Weak" in titles
    assert "None" not in titles
    assert items[0].strength > items[1].strength
    # Strong doit être Strong (id) et porter des reasons shared_entities + co_mention.
    strong_item = next(it for it in items if it.title == "Strong")
    assert strong_item.document_id == strong.id
    reason_types = {r.type for r in strong_item.reasons}
    assert "shared_entities" in reason_types
    assert "co_mention" in reason_types
    _ = weak


async def test_related_respects_permissions(session: AsyncSession) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    shared = await _entity(session, "Shared")
    source_doc = await _doc(
        session, collection=coll_a, title="Src", entity_mentions={shared: 1}
    )
    # Autre doc partageant l'entité mais en collection B (non autorisée).
    await _doc(session, collection=coll_b, title="Hidden", entity_mentions={shared: 1})
    # Doc lié en A visible.
    await _doc(session, collection=coll_a, title="Visible", entity_mentions={shared: 1})
    member_a = await _member(session, "a@x", coll_a)
    await session.commit()

    items = await correlations.related(session, member_a, source_doc.id)
    titles = {it.title for it in items}
    assert titles == {"Visible"}


async def test_related_empty_for_isolated_document(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    lone = await _entity(session, "Solo")
    doc = await _doc(session, collection=coll, title="Alone", entity_mentions={lone: 1})
    admin = await _admin(session)
    await session.commit()
    assert await correlations.related(session, admin, doc.id) == []
