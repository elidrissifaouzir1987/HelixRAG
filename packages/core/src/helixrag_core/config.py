"""Configuration fail-fast (constitution : SC-004, principe VII).

Toute variable obligatoire absente ou invalide arrête le démarrage avec un
message nommant précisément la variable HELIXRAG_* en cause.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import EmailStr, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "HELIXRAG_"


class ConfigError(RuntimeError):
    """Configuration invalide — le message liste chaque variable fautive."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"

    database_url: str
    jwt_secret: SecretStr
    admin_email: EmailStr
    admin_password: SecretStr

    access_token_ttl_minutes: int = Field(default=15, ge=1)
    refresh_token_ttl_days: int = Field(default=7, ge=1)
    cookie_secure: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    redis_url: str | None = None  # défini → JobQueue ARQ ; absent → LocalJobQueue (R1)

    # ── Ingestion (002) ──
    ml_inference_url: str = "http://127.0.0.1:8100"
    blob_dir: str = "./data/blobs"
    max_upload_mb: int = Field(default=500, ge=1)
    ingest_concurrency: int = Field(default=2, ge=1)
    # Seuil de similarité cosinus pour marquer un near-dup (FR-008/T032).
    dedup_threshold: float = Field(default=0.97, ge=0.0, le=1.0)
    # Enrichissement LLM optionnel (FR-007/T033) : "provider:modèle" (ex.
    # "ollama:qwen3:8b", "ollama:llama3.2") ; None = enrichissement désactivé.
    enrichment_llm: str | None = None
    ollama_url: str = "http://127.0.0.1:11434"
    # Chiffrement des credentials de sources (Drive…) ; requis seulement pour les
    # connecteurs à secrets — validé à l'usage, pas au démarrage.
    fernet_key: SecretStr | None = None

    # ── Retrieval & chat (003) ──
    # Nombre de candidats par liste (vecteur / lexical) avant fusion RRF.
    retrieval_top_k: int = Field(default=60, ge=1)
    # Constante RRF standard (score = Σ 1/(k + rang)).
    rrf_k: int = Field(default=60, ge=1)
    # Passages soumis au reranker cross-encoder (top-40, R2).
    rerank_top_n: int = Field(default=40, ge=1)
    # Passages retenus au maximum après rerank + seuil.
    retrieval_max_passages: int = Field(default=10, ge=1)
    # Seuil de confiance post-rerank : sous ce score, chemin « aucune source » (FR-002).
    # Plancher absolu du score cross-encoder (calibré live : hors-corpus ≤ 5e-5,
    # table pertinente ≈ 1e-2, texte fort ≈ 0,99) + coupe relative dans rerank.py.
    retrieval_min_score: float = Field(default=0.005, ge=0.0, le=1.0)
    # Longueur maximale d'une question utilisateur (edge case « question trop longue »).
    chat_max_question_chars: int = Field(default=8000, ge=1)
    # Budget de caractères pour l'historique envoyé au modèle (les plus anciens
    # échanges sont écartés au-delà — troncature contrôlée, edge case 003).
    chat_history_max_chars: int = Field(default=24000, ge=1000)

    # ── Graphe & recherche approfondie (004) ──
    # NOTE 004-graphe : deep_search_max_steps est aussi requis par graph/ (agent
    # backend). Défini ici par l'agent deep search (T010) ; si l'agent backend
    # l'ajoute aussi, garder UNE seule définition. graph_max_nodes attendu par T002.
    # Plafond d'étapes d'une recherche approfondie (R3, plan.md — défaut 6).
    deep_search_max_steps: int = Field(default=6, ge=1, le=20)
    # Nombre max de passages accumulés au fil du plan avant la synthèse (R3).
    deep_search_max_passages: int = Field(default=24, ge=1)
    # Plafond de nœuds affichés par l'écran Graphe (T002/T008 — défaut 400).
    graph_max_nodes: int = Field(default=400, ge=1)

    # ── Connecteurs vivants (005) ──
    # Plafond global de pages par run du connecteur crawler (borne dure ; la config
    # de la source peut demander moins, jamais plus — R3, plan.md).
    crawler_max_pages: int = Field(default=100, ge=1)
    # Timeout réseau par page (crawler + fetch web), en secondes.
    crawler_fetch_timeout_s: float = Field(default=10.0, gt=0.0)

    # ── Recherche web agentique (005, R1) ──
    # Seuil de confiance sous lequel la bascule web se déclenche (si web activé) :
    # si le meilleur score post-rerank < ce seuil ET conversation.web_enabled ET un
    # provider web configuré → recherche web. Échelle du score cross-encoder (rerank).
    web_confidence_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    # Nombre maximum de pages web récupérées et lues par bascule (fetch parallèle).
    web_max_results: int = Field(default=5, ge=1, le=20)
    # Timeout par page web (fetch httpx) — borne l'edge case « page énorme ».
    web_fetch_timeout_s: float = Field(default=10.0, gt=0.0)
    # Troncature du texte principal extrait d'une page (constitution III, borné).
    web_max_page_chars: int = Field(default=20000, ge=1000)

    @field_validator("database_url")
    @classmethod
    def _database_url_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("ne doit pas être vide")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_strong(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("doit contenir au moins 32 caractères")
        return value

    @field_validator("admin_password")
    @classmethod
    def _admin_password_strong(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 12:
            raise ValueError("doit contenir au moins 12 caractères")
        return value


def load_settings(**overrides: Any) -> Settings:
    """Charge la configuration ; lève ConfigError avec chaque variable en cause."""
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        lines = []
        for err in exc.errors():
            variable = ENV_PREFIX + str(err["loc"][0]).upper() if err["loc"] else "(racine)"
            lines.append(f"  - {variable}: {err['msg']}")
        raise ConfigError(
            "Configuration invalide, démarrage refusé. Variables à corriger :\n"
            + "\n".join(lines)
        ) from exc
