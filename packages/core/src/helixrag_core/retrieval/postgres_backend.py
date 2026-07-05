"""`PostgresSearchBackend` — retrieval réel pgvector + FTS (R1, CI/compose).

- vecteur : `embedding <=> :q` (distance cosinus, index HNSW `vector_cosine_ops`),
  score = `1 - distance` (similarité cosinus, cohérent avec le backend SQLite) ;
- lexical : `ts_rank_cd(tsv, plainto_tsquery('simple', :q))`, index GIN sur `tsv`.

Le scope collections est appliqué DANS la requête (SC-005). Near-dups exclus
(`duplicate_of IS NULL`), version courante uniquement. Testé sous
`@pytest.mark.postgres` (service container pgvector, job CI dédié).
"""

from __future__ import annotations

import uuid

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.retrieval.backend import SearchHit

# Jointure commune : chunk → version courante → document actif → source → collection.
_SCOPE_JOIN = """
    FROM chunks c
    JOIN document_versions dv ON dv.id = c.version_id AND dv.is_current
    JOIN documents d ON d.id = dv.document_id AND d.status = 'active'
    JOIN document_locations dl ON dl.document_id = d.id
    JOIN sources s ON s.id = dl.source_id
    WHERE c.duplicate_of IS NULL
"""


def _scope_clause(collection_ids: list[uuid.UUID] | None) -> str:
    return "" if collection_ids is None else " AND s.collection_id IN :collection_ids"


class PostgresSearchBackend:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def vector_search(
        self,
        query_embedding: list[float],
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        if collection_ids is not None and len(collection_ids) == 0:
            return []
        sql = text(
            f"""
            SELECT DISTINCT c.id AS chunk_id,
                   1 - (c.embedding <=> :q) AS score
            {_SCOPE_JOIN}
              AND c.embedding IS NOT NULL{_scope_clause(collection_ids)}
            ORDER BY score DESC
            LIMIT :limit
            """
        )
        params: dict[str, object] = {"q": str(list(query_embedding)), "limit": limit}
        if collection_ids is not None:
            sql = sql.bindparams(bindparam("collection_ids", expanding=True))
            params["collection_ids"] = collection_ids
        rows = await self._session.execute(sql, params)
        return [SearchHit(chunk_id=r.chunk_id, score=float(r.score)) for r in rows]

    async def lexical_search(
        self,
        query: str,
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        if collection_ids is not None and len(collection_ids) == 0:
            return []
        sql = text(
            f"""
            SELECT DISTINCT c.id AS chunk_id,
                   ts_rank_cd(c.tsv, plainto_tsquery('simple', :q)) AS score
            {_SCOPE_JOIN}
              AND c.tsv @@ plainto_tsquery('simple', :q){_scope_clause(collection_ids)}
            ORDER BY score DESC
            LIMIT :limit
            """
        )
        params: dict[str, object] = {"q": query, "limit": limit}
        if collection_ids is not None:
            sql = sql.bindparams(bindparam("collection_ids", expanding=True))
            params["collection_ids"] = collection_ids
        rows = await self._session.execute(sql, params)
        return [SearchHit(chunk_id=r.chunk_id, score=float(r.score)) for r in rows]
