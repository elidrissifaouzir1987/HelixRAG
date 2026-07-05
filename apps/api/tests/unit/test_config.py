import pytest

from helixrag_core.config import ConfigError, load_settings


def _base_kwargs() -> dict[str, object]:
    return {
        "_env_file": None,
        "database_url": "sqlite+aiosqlite://",
        "jwt_secret": "test-secret-key-of-sufficient-length-42",
        "admin_email": "admin@test.dev",
        "admin_password": "admin-password-123",
    }


def test_missing_required_variables_are_named() -> None:
    with pytest.raises(ConfigError) as exc_info:
        load_settings(_env_file=None)
    message = str(exc_info.value)
    for variable in (
        "HELIXRAG_DATABASE_URL",
        "HELIXRAG_JWT_SECRET",
        "HELIXRAG_ADMIN_EMAIL",
        "HELIXRAG_ADMIN_PASSWORD",
    ):
        assert variable in message


def test_short_jwt_secret_rejected() -> None:
    kwargs = _base_kwargs()
    kwargs["jwt_secret"] = "too-short"
    with pytest.raises(ConfigError) as exc_info:
        load_settings(**kwargs)
    assert "HELIXRAG_JWT_SECRET" in str(exc_info.value)


def test_short_admin_password_rejected() -> None:
    kwargs = _base_kwargs()
    kwargs["admin_password"] = "short"
    with pytest.raises(ConfigError) as exc_info:
        load_settings(**kwargs)
    assert "HELIXRAG_ADMIN_PASSWORD" in str(exc_info.value)


def test_invalid_admin_email_rejected() -> None:
    kwargs = _base_kwargs()
    kwargs["admin_email"] = "not-an-email"
    with pytest.raises(ConfigError) as exc_info:
        load_settings(**kwargs)
    assert "HELIXRAG_ADMIN_EMAIL" in str(exc_info.value)


def test_valid_configuration_loads() -> None:
    settings = load_settings(**_base_kwargs())
    assert settings.access_token_ttl_minutes == 15
    assert settings.refresh_token_ttl_days == 7
