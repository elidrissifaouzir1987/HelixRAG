"""Modèles chat 003 (migration 0003) — conversations, messages, citations,
credentials LLM, traces de réponse (data-model.md).

Conventions 001/002 : UUID, timestamps naïfs UTC (`TimestampMixin`), enums
`native_enum=False` portables SQLite/Postgres, JSON portable.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Enum,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from helixrag_core.db import Base, TimestampMixin, utcnow


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(
        e,
        name=name,
        native_enum=False,
        length=20,
        values_callable=lambda x: [m.value for m in x],
    )


class ConversationStatus(enum.StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"  # réservé (006)


class MessageRole(enum.StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageState(enum.StrEnum):
    COMPLETE = "complete"
    INTERRUPTED = "interrupted"
    ERROR = "error"


class CredentialStatus(enum.StrEnum):
    UNVERIFIED = "unverified"
    VALID = "valid"
    INVALID = "invalid"


class CitationOrigin(enum.StrEnum):
    """Origine d'une citation (005, FR-003) : corpus interne vs page web."""

    INTERNAL = "internal"
    WEB = "web"


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="Nouvelle conversation")
    model_id: Mapped[str] = mapped_column(String(80))
    # [] = toutes les collections autorisées de l'utilisateur.
    scope_collection_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[ConversationStatus] = mapped_column(
        _enum(ConversationStatus, "conversation_status"),
        default=ConversationStatus.ACTIVE,
    )
    # Recherche web activée PAR conversation (005, FR-012) — désactivée par défaut
    # (vie privée d'abord, constitution I). Contrôle la bascule automatique ET la
    # disponibilité de l'outil « web » de la recherche approfondie.
    web_enabled: Mapped[bool] = mapped_column(default=False)


class Message(TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "position", name="uq_messages_conversation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole, "message_role"))
    content: Mapped[str] = mapped_column(Text, default="")
    model_id: Mapped[str | None] = mapped_column(String(80), default=None)
    usage: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    state: Mapped[MessageState] = mapped_column(
        _enum(MessageState, "message_state"), default=MessageState.COMPLETE
    )
    # Régénération : l'ancienne réponse pointe la nouvelle (FR-009).
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), default=None
    )
    # Deux réponses d'un même duel partagent ce groupe (US4 — champ posé dès 003).
    duel_group: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)


class Citation(Base):
    """Lien message ↔ source — construit côté serveur (FR-014), jamais par le modèle.

    Deux origines (005, FR-003) :
    - `internal` : ancrage habituel sur un `chunk` du corpus (chunk_id renseigné) ;
    - `web`      : page web éphémère (chunk_id NULL ; url/web_title/site renseignés).
    Les résultats web ne sont JAMAIS persistés comme documents (FR-005) — seule la
    citation (URL, titre, extrait) est conservée dans la conversation."""

    __tablename__ = "citations"
    __table_args__ = (
        UniqueConstraint("message_id", "rank", name="uq_citations_message_id"),
        Index("ix_citations_message_id", "message_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE")
    )
    # RESTRICT : une citation interne garde toujours son passage (data-model.md).
    # NULLABLE depuis 005 : une citation web n'a pas de chunk (source éphémère).
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="RESTRICT"), default=None
    )
    origin: Mapped[CitationOrigin] = mapped_column(
        _enum(CitationOrigin, "citation_origin"), default=CitationOrigin.INTERNAL
    )
    # Métadonnées web (renseignées uniquement pour origin=web).
    url: Mapped[str | None] = mapped_column(String(1024), default=None)
    web_title: Mapped[str | None] = mapped_column(String(300), default=None)
    site: Mapped[str | None] = mapped_column(String(200), default=None)
    rank: Mapped[int]
    score: Mapped[float] = mapped_column(Float)
    snippet: Mapped[str] = mapped_column(String(500), default="")
    # Version du document interne cité ; 0 pour une citation web (pas de version).
    version_no: Mapped[int] = mapped_column(default=0)
    # Fourni au modèle (False) vs réellement cité [n] dans le texte final (True).
    was_cited: Mapped[bool] = mapped_column(default=False)


class LLMCredential(TimestampMixin, Base):
    """Clé fournisseur chiffrée (Fernet), write-only : `encrypted_key` n'est JAMAIS
    sérialisée dans une réponse API."""

    __tablename__ = "llm_credentials"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    encrypted_key: Mapped[bytes] = mapped_column(LargeBinary)
    base_url: Mapped[str | None] = mapped_column(String(300), default=None)
    status: Mapped[CredentialStatus] = mapped_column(
        _enum(CredentialStatus, "credential_status"), default=CredentialStatus.UNVERIFIED
    )
    verified_at: Mapped[datetime | None] = mapped_column(default=None)


class AnswerTrace(Base):
    """Trace admin d'une réponse (FR-015) : requêtes, candidats, retenus, timings."""

    __tablename__ = "answer_traces"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    rewritten_queries: Mapped[list[str]] = mapped_column(JSON, default=list)
    # [{chunk_id, source ∈ vector|lexical|graph, rank, score}]
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    kept: Mapped[list[str]] = mapped_column(JSON, default=list)  # chunk_ids retenus
    timings_ms: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
