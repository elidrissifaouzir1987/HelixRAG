"""Erreurs métier — mappées sur l'enveloppe API {"error": {code, message}} (R8)."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    code: str = "app_error"
    status: int = 400
    default_message: str = "Erreur applicative"

    def __init__(self, message: str | None = None, details: Any = None) -> None:
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


class InvalidCredentialsError(AppError):
    code = "invalid_credentials"
    status = 401
    default_message = "Identifiants invalides"


class InvalidTokenError(AppError):
    code = "invalid_token"
    status = 401
    default_message = "Session invalide ou expirée"


class ForbiddenError(AppError):
    code = "forbidden"
    status = 403
    default_message = "Opération non autorisée"


class NotFoundError(AppError):
    code = "not_found"
    status = 404
    default_message = "Ressource introuvable"


class EmailTakenError(AppError):
    code = "email_taken"
    status = 409
    default_message = "Un compte existe déjà avec cet email"


class NameTakenError(AppError):
    code = "name_taken"
    status = 409
    default_message = "Ce nom est déjà utilisé"


class LastAdminError(AppError):
    code = "last_admin"
    status = 409
    default_message = "Impossible de supprimer ou rétrograder le dernier administrateur"


class RateLimitedError(AppError):
    code = "rate_limited"
    status = 429
    default_message = "Trop de tentatives, réessayez dans une minute"


# ── Ingestion (002) ──


class UnsupportedFormatError(AppError):
    code = "unsupported_format"
    status = 415
    default_message = "Format de fichier non supporté"


class FileTooLargeError(AppError):
    code = "file_too_large"
    status = 413
    default_message = "Fichier trop volumineux"


class SyncInProgressError(AppError):
    code = "sync_in_progress"
    status = 409
    default_message = "Une synchronisation est déjà en cours pour cette source"


class JobNotRetryableError(AppError):
    code = "job_not_retryable"
    status = 409
    default_message = "Seuls les travaux en échec peuvent être relancés"


# ── Graphe de connaissances (004) ──


class LLMRequiredError(AppError):
    code = "llm_required"
    status = 409
    default_message = (
        "Cette fonction nécessite un modèle de langage configuré "
        "(détection de contradictions)"
    )


class ExtractionInProgressError(AppError):
    code = "extraction_in_progress"
    status = 409
    default_message = "Une extraction d'entités est déjà en cours sur ce périmètre"


# ── Administration & quotas (006) ──


class QuotaExceededError(AppError):
    """Quota mensuel de coût atteint sur un modèle payant (FR-002, R2).

    `details` = {limit_usd, spent_usd, resets_at} : plafond effectif, consommation du
    mois et échéance (1er du mois suivant, ISO). Les modèles locaux (prix 0) ne sont
    jamais bloqués — cette erreur ne concerne que les modèles à coût non nul."""

    code = "quota_exceeded"
    status = 402
    default_message = (
        "Quota mensuel de coût atteint : les modèles payants sont indisponibles "
        "jusqu'au renouvellement. Les modèles locaux restent utilisables."
    )
