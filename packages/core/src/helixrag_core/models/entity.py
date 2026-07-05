from __future__ import annotations

import enum
import uuid
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from helixrag_core.db import Base, TimestampMixin


class EntityKind(enum.StrEnum):
    PERSON = "person"
    ORG = "org"
    PROJECT = "project"
    TECH = "tech"
    EVENT = "event"
    OTHER = "other"


class Entity(TimestampMixin, Base):
    __tablename__ = "entities"
    __table_args__ = (UniqueConstraint("normalized", "kind"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    normalized: Mapped[str] = mapped_column(String(200), index=True)
    kind: Mapped[EntityKind] = mapped_column(
        Enum(
            EntityKind,
            name="entity_kind",
            native_enum=False,
            length=20,
            values_callable=lambda x: [m.value for m in x],
        )
    )
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)


class ChunkEntity(Base):
    __tablename__ = "chunk_entities"

    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )


class GraphEdge(TimestampMixin, Base):
    """Arêtes du graphe de connaissances — nœuds = entités ou documents.

    Alimentées dès 002 (mentions, co_occurs, authored_by, versions) ;
    les requêtes de corrélation arrivent en 004 (CTE récursives).
    """

    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint("src_kind", "src_id", "dst_kind", "dst_id", "relation"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    src_kind: Mapped[str] = mapped_column(String(10))  # entity | document
    src_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    dst_kind: Mapped[str] = mapped_column(String(10))
    dst_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    relation: Mapped[str] = mapped_column(String(30), index=True)
    weight: Mapped[float] = mapped_column(default=1.0)
    evidence_chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), default=None
    )
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
