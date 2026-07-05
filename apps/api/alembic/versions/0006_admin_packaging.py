"""Administration & quotas (006) : quota mensuel de coût par utilisateur.

Seule évolution de schéma de la phase finale (plan.md) : une colonne nullable
`users.monthly_cost_quota_usd` (surcharge par utilisateur ; None = hérite du quota
global qui vit dans `app_settings`). SQLite exige `batch_alter_table` pour ajouter
une colonne — transparent et compatible Postgres. Les agrégats analytics et la garde
de quota se calculent entièrement sur les tables existantes (aucune table nouvelle).

Revision ID: 0006
Revises: 0005
Create Date: 2026-07-06

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch:
        batch.add_column(
            sa.Column("monthly_cost_quota_usd", sa.Float(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch:
        batch.drop_column("monthly_cost_quota_usd")
