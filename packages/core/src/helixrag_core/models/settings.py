"""Réglages applicatifs éditables en admin (005) — table clé/valeur JSON.

Utilisée pour les réglages web (fournisseur, seuil, URL SearXNG…) qui doivent être
modifiables à chaud depuis l'UI admin (contrat api.md : « PAS de variable
d'environnement pour ce qui est éditable en admin »). Les SECRETS (clé Brave) NE
passent PAS par cette table : ils restent dans `llm_credentials` (Fernet, write-only).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from helixrag_core.db import Base, TimestampMixin


class AppSetting(TimestampMixin, Base):
    """Un réglage applicatif (clé unique → valeur JSON arbitraire)."""

    __tablename__ = "app_settings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    value: Mapped[Any] = mapped_column(JSON, default=dict)
