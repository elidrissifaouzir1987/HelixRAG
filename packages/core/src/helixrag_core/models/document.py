from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from helixrag_core.db import Base, TimestampMixin
from helixrag_core.stores.vector import EmbeddingVector

EMBEDDING_DIM = 1024  # BGE-M3 (texte)
IMAGE_EMBEDDING_DIM = 768  # SigLIP (espace image, non comparable au texte)


class DocType(enum.StrEnum):
    PDF = "pdf"
    OFFICE = "office"
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    CODE = "code"


class DocumentStatus(enum.StrEnum):
    ACTIVE = "active"
    REMOVED = "removed"


class ChunkKind(enum.StrEnum):
    TEXT = "text"
    TABLE = "table"
    CODE = "code"
    IMAGE = "image"
    AV = "av"


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(
        e, name=name, native_enum=False, length=20,
        values_callable=lambda x: [m.value for m in x],
    )


class Document(TimestampMixin, Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    doc_type: Mapped[DocType] = mapped_column(_enum(DocType, "doc_type"))
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[DocumentStatus] = mapped_column(
        _enum(DocumentStatus, "document_status"), default=DocumentStatus.ACTIVE
    )


class DocumentLocation(TimestampMixin, Base):
    __tablename__ = "document_locations"
    __table_args__ = (UniqueConstraint("source_id", "path"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(1024))
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]


class DocumentVersion(TimestampMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_no"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    version_no: Mapped[int]
    content_hash: Mapped[str] = mapped_column(String(64))
    blob_key: Mapped[str] = mapped_column(String(128))
    is_current: Mapped[bool] = mapped_column(default=False, index=True)
    extracted_meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Chunk(TimestampMixin, Base):
    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_version_position", "version_id", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[ChunkKind] = mapped_column(_enum(ChunkKind, "chunk_kind"), default=ChunkKind.TEXT)
    section_path: Mapped[list[str]] = mapped_column(JSON, default=list)
    page: Mapped[int | None] = mapped_column(default=None)
    t0: Mapped[float | None] = mapped_column(default=None)
    t1: Mapped[float | None] = mapped_column(default=None)
    lang: Mapped[str | None] = mapped_column(String(8), default=None)
    embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(EMBEDDING_DIM), default=None
    )
    # Chunks image : vecteur SigLIP pour la recherche visuelle (003+) ; le texte du
    # chunk (OCR + caption) est de toute façon embedé en BGE-M3 dans `embedding`.
    image_embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(IMAGE_EMBEDDING_DIM), default=None
    )
    # Sur Postgres, la colonne jumelle `tsv` (tsvector) est maintenue par trigger
    # (migration 0002) à partir de `text` ; SQLite n'a que `text` (R2).
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    hypothetical_questions: Mapped[list[str] | None] = mapped_column(JSON, default=None)
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), default=None
    )
