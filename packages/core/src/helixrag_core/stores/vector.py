"""Types SQLAlchemy portables Postgres/SQLite (research R2).

- EmbeddingVector : pgvector `vector(dim)` sur Postgres, JSON sur SQLite.
- SearchText : colonne texte ; sur Postgres, un trigger (migration 0002) maintient la
  colonne jumelle `tsv` (tsvector). SQLite stocke le texte brut — en 002 on alimente
  ces index, on ne les interroge pas (les requêtes arrivent en 003, testées sur
  Postgres).
"""

from __future__ import annotations

import json
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Dialect, Text
from sqlalchemy.types import TypeDecorator


class EmbeddingVector(TypeDecorator[list[float]]):
    impl = Text
    cache_ok = True

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        if value is None or dialect.name == "postgresql":
            return value
        return json.dumps(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        if dialect.name == "postgresql":
            return list(value)
        return [float(x) for x in json.loads(value)]
