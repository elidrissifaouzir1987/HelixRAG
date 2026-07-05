"""Graphe de connaissances : mémoire des verdicts de contradiction (004, T001).

Les corrélations réutilisent entièrement entities/chunk_entities/graph_edges (002).
Seule table nouvelle : `contradiction_verdicts` — paire de passages normalisée
(chunk_a/chunk_b, unique), verdict bool, justification, modèle, date (FR-007).

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-05

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contradiction_verdicts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_a", sa.Uuid(), nullable=False),
        sa.Column("chunk_b", sa.Uuid(), nullable=False),
        sa.Column("verdict", sa.Boolean(), nullable=False),
        sa.Column("justification", sa.String(length=500), nullable=False),
        sa.Column("model_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["chunk_a"], ["chunks.id"],
            name=op.f("fk_contradiction_verdicts_chunk_a_chunks"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["chunk_b"], ["chunks.id"],
            name=op.f("fk_contradiction_verdicts_chunk_b_chunks"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contradiction_verdicts")),
        sa.UniqueConstraint(
            "chunk_a", "chunk_b", name=op.f("uq_contradiction_verdicts_chunk_a")
        ),
    )
    op.create_index(
        op.f("ix_contradiction_verdicts_chunk_a"),
        "contradiction_verdicts", ["chunk_a"],
    )
    op.create_index(
        op.f("ix_contradiction_verdicts_chunk_b"),
        "contradiction_verdicts", ["chunk_b"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_contradiction_verdicts_chunk_b"), table_name="contradiction_verdicts"
    )
    op.drop_index(
        op.f("ix_contradiction_verdicts_chunk_a"), table_name="contradiction_verdicts"
    )
    op.drop_table("contradiction_verdicts")
