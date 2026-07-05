"""Retrieval hybride 003 : SearchBackend (SQLite/Postgres), fusion RRF, rerank, service."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.retrieval.backend import SearchBackend, SearchHit
from helixrag_core.retrieval.postgres_backend import PostgresSearchBackend
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend


def select_search_backend(session: AsyncSession, database_url: str) -> SearchBackend:
    """Sélectionne l'implémentation d'après l'URL de base (R1).

    `sqlite+…` → SqliteSearchBackend (cosinus Python) ; sinon PostgresSearchBackend
    (pgvector + FTS réels). Le comportement fonctionnel est identique.
    """
    if database_url.startswith("sqlite"):
        return SqliteSearchBackend(session)
    return PostgresSearchBackend(session)


__all__ = [
    "PostgresSearchBackend",
    "SearchBackend",
    "SearchHit",
    "SqliteSearchBackend",
    "select_search_backend",
]
