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
