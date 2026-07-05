"""Accès base de données (SQLAlchemy 2 async).

Convention temps : datetimes **naïfs en UTC** partout (portable SQLite/Postgres,
pas de comparaison naive/aware piégeuse). Utiliser exclusivement `utcnow()`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

_SQLITE_MEMORY_URLS = ("sqlite+aiosqlite://", "sqlite+aiosqlite:///:memory:")


def utcnow() -> datetime:
    """UTC courant, naïf (convention du projet)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


def create_db_engine(url: str) -> AsyncEngine:
    if url in _SQLITE_MEMORY_URLS:
        # Une base mémoire par connexion sinon : pool statique obligatoire en test.
        return create_async_engine(
            url, poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
    # pool_pre_ping : une déconnexion client en plein stream SSE peut casser la
    # connexion du pool ; sans ping, la requête suivante la réutilise et échoue.
    # timeout (SQLite fichier) : busy timeout — sans lui, des ingestions
    # concurrentes lèvent « database is locked » au premier verrou disputé.
    connect_args = {"timeout": 30} if url.startswith("sqlite") else {}
    return create_async_engine(url, pool_pre_ping=True, connect_args=connect_args)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
