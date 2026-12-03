from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config import ENV_FILE, Settings


def test_env_file_is_repo_root_dotenv():
    # uvicorn is started from the repo root per README, where .env also lives.
    assert ENV_FILE == Path(__file__).resolve().parents[2] / ".env"
    assert Settings.model_config["env_file"] == ENV_FILE


def test_env_example_is_a_valid_settings_source():
    # Copying .env.example to .env must not fail backend startup on extra keys.
    Settings(_env_file=ENV_FILE.parent / ".env.example")


def test_vercel_production_rejects_placeholder_jwt(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            _env_file=None,
            jwt_secret_key="replace-with-a-random-secret",
            github_token_encryption_key="test-encryption-key",
            openrouter_api_key="test-openrouter-key",
            database_url="postgresql+asyncpg://user:pass@host/db",
        )


def test_vercel_production_rejects_sqlite(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None,
            jwt_secret_key="test-jwt-secret",
            github_token_encryption_key="test-encryption-key",
            openrouter_api_key="test-openrouter-key",
            database_url="sqlite+aiosqlite:///./test.db",
        )


def test_vercel_production_accepts_core_secrets(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    settings = Settings(
        _env_file=None,
        jwt_secret_key="test-jwt-secret",
        github_token_encryption_key="test-encryption-key",
        openrouter_api_key="test-openrouter-key",
        database_url="postgresql+asyncpg://user:pass@host/db",
    )
    assert settings.jwt_secret_key == "test-jwt-secret"
