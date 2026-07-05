"""Recherche web agentique (005) : citations web, web par conversation, app_settings.

- `citations.chunk_id` devient NULLABLE (une citation web n'a pas de chunk) ;
- `citations.origin` enum internal|web (défaut internal, native_enum=False) ;
- `citations.url` / `web_title` / `site` nullable (métadonnées web) ;
- `conversations.web_enabled` bool défaut false (vie privée d'abord) ;
- table minimale `app_settings` (clé unique → valeur JSON) pour les réglages web
  éditables en admin (le secret Brave reste dans llm_credentials, Fernet).

`answer_traces` inchangé : les requêtes web s'ajoutent au JSON existant (pas de
colonne). SQLite exige `batch_alter_table` pour altérer une colonne existante
(recréation de table transparente) — compatible Postgres.

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-05

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_origin_enum = sa.Enum(
    "internal", "web", name="citation_origin", native_enum=False, length=20
)


def upgrade() -> None:
    # ── citations : chunk_id nullable + colonnes web (batch pour SQLite) ──
    with op.batch_alter_table("citations", schema=None) as batch:
        batch.alter_column("chunk_id", existing_type=sa.Uuid(), nullable=True)
        batch.add_column(
            sa.Column(
                "origin",
                _origin_enum,
                nullable=False,
                server_default="internal",
            )
        )
        batch.add_column(sa.Column("url", sa.String(length=1024), nullable=True))
        batch.add_column(sa.Column("web_title", sa.String(length=300), nullable=True))
        batch.add_column(sa.Column("site", sa.String(length=200), nullable=True))

    # ── conversations : web_enabled ──
    with op.batch_alter_table("conversations", schema=None) as batch:
        batch.add_column(
            sa.Column(
                "web_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    # ── app_settings : réglages clé/valeur éditables en admin ──
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_settings")),
        sa.UniqueConstraint("key", name=op.f("uq_app_settings_key")),
    )
    op.create_index(op.f("ix_app_settings_key"), "app_settings", ["key"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_app_settings_key"), table_name="app_settings")
    op.drop_table("app_settings")

    with op.batch_alter_table("conversations", schema=None) as batch:
        batch.drop_column("web_enabled")

    with op.batch_alter_table("citations", schema=None) as batch:
        batch.drop_column("site")
        batch.drop_column("web_title")
        batch.drop_column("url")
        batch.drop_column("origin")
        batch.alter_column("chunk_id", existing_type=sa.Uuid(), nullable=False)
