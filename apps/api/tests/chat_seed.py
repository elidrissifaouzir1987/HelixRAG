"""Helpers de seed pour les tests retrieval/chat (003).

Crée collection → source → document → version courante → chunks (embeddings
déterministes) sans passer par tout le pipeline d'ingestion — rapide et contrôlé.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.db import utcnow
from helixrag_core.ml.client import deterministic_vector
from helixrag_core.models import (
    Collection,
    CollectionMember,
    CollectionRole,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
    Source,
    User,
    UserRole,
)
from helixrag_core.models.document import Chunk, ChunkKind, DocType
from helixrag_core.models.entity import ChunkEntity, Entity, EntityKind
from helixrag_core.security import hash_password


async def make_user(
    session: AsyncSession, email: str, role: UserRole = UserRole.MEMBER
) -> User:
    user = User(
        email=email,
        password_hash=hash_password("password-1234"),
        display_name=email.split("@")[0],
        role=role,
    )
    session.add(user)
    await session.flush()
    return user


async def make_collection(session: AsyncSession, name: str) -> Collection:
    collection = Collection(name=name)
    session.add(collection)
    await session.flush()
    return collection


async def add_member(
    session: AsyncSession, collection: Collection, user: User
) -> None:
    session.add(
        CollectionMember(
            collection_id=collection.id, user_id=user.id, collection_role=CollectionRole.READER
        )
    )
    await session.flush()


async def seed_document(
    session: AsyncSession,
    collection: Collection,
    *,
    title: str,
    chunks: list[str],
    doc_type: DocType = DocType.TEXT,
    embed_query: str | None = None,
) -> tuple[Document, list[Chunk]]:
    """Crée un document à version courante avec `chunks` (embeddings = SHA du texte).

    `embed_query` : si fourni, le PREMIER chunk reçoit l'embedding de cette requête
    (permet de forcer un top-1 cosinus déterministe pour les tests)."""
    source = Source(
        connector_slug="upload",
        name=f"src-{uuid.uuid4().hex[:6]}",
        collection_id=collection.id,
        config={},
        status="active",  # type: ignore[arg-type]
    )
    session.add(source)
    await session.flush()

    document = Document(
        content_hash=uuid.uuid4().hex,
        title=title,
        doc_type=doc_type,
        meta={},
        status=DocumentStatus.ACTIVE,
    )
    session.add(document)
    await session.flush()

    session.add(
        DocumentLocation(
            document_id=document.id,
            source_id=source.id,
            path=f"/{title}",
            first_seen_at=utcnow(),
            last_seen_at=utcnow(),
        )
    )
    version = DocumentVersion(
        document_id=document.id,
        version_no=1,
        content_hash=document.content_hash,
        blob_key=uuid.uuid4().hex,
        is_current=True,
        extracted_meta={},
    )
    session.add(version)
    await session.flush()

    created: list[Chunk] = []
    for i, text in enumerate(chunks):
        embed_source = embed_query if (embed_query and i == 0) else text
        chunk = Chunk(
            version_id=version.id,
            position=i,
            text=text,
            kind=ChunkKind.TEXT,
            section_path=[title],
            page=i + 1 if doc_type == DocType.PDF else None,
            embedding=deterministic_vector(embed_source),
        )
        session.add(chunk)
        created.append(chunk)
    await session.flush()
    return document, created


async def link_entity(
    session: AsyncSession, chunk: Chunk, name: str, kind: EntityKind = EntityKind.PROJECT
) -> Entity:
    """Attache une entité (crée-la si besoin) à un chunk (pour l'expansion graphe)."""
    from sqlalchemy import select

    normalized = name.lower()
    entity = await session.scalar(
        select(Entity).where(Entity.normalized == normalized, Entity.kind == kind)
    )
    if entity is None:
        entity = Entity(name=name, normalized=normalized, kind=kind, aliases=[])
        session.add(entity)
        await session.flush()
    session.add(ChunkEntity(chunk_id=chunk.id, entity_id=entity.id))
    await session.flush()
    return entity
