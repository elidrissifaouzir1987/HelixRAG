"""Modèle 004 — mémoire des jugements de contradiction (T001, FR-007).

Les corrélations 004 réutilisent entièrement les tables 002
(`entities`, `chunk_entities`, `graph_edges`). La seule table nouvelle est
`contradiction_verdicts` : elle mémorise le verdict du modèle sur une paire de
passages candidats — POSITIF comme NÉGATIF — pour ne JAMAIS rejuger deux fois la
même paire (edge case spec, idempotence). La paire est stockée normalisée
(min/max par ordre canonique des UUID) avec contrainte d'unicité.

Une arête `contredit` (GraphEdge) n'est créée que pour les verdicts POSITIFS ;
le verdict négatif ne vit que dans cette table (il ne pollue pas le graphe).
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from helixrag_core.db import Base, TimestampMixin


class ContradictionVerdict(TimestampMixin, Base):
    """Jugement mémorisé d'une paire de passages candidats à la contradiction.

    `chunk_a` / `chunk_b` sont NORMALISÉS (chunk_a < chunk_b par ordre str des
    UUID) → une seule ligne par paire non orientée, contrainte unique. `verdict`
    True = contradictoires (arête `contredit` créée par ailleurs) ; False =
    compatibles (mémorisé pour ne pas rejuger).
    """

    __tablename__ = "contradiction_verdicts"
    __table_args__ = (UniqueConstraint("chunk_a", "chunk_b"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    chunk_a: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )
    chunk_b: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )
    verdict: Mapped[bool] = mapped_column(Boolean)
    justification: Mapped[str] = mapped_column(String(500), default="")
    model_id: Mapped[str | None] = mapped_column(String(80), default=None)


def normalize_pair(a: uuid.UUID, b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    """Ordonne une paire de chunks de façon canonique (chunk_a < chunk_b)."""
    return (a, b) if str(a) < str(b) else (b, a)
