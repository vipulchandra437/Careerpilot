import os
from pydantic import model_validator
from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path

# README starts uvicorn from the repo root, where .env also lives.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/career_platform"
    jwt_secret_key: str = "replace-with-a-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7
    openrouter_api_key: str = ""
    openrouter_site_url: str = "https://your-site.com"
    openrouter_app_name: str = "CareerPlatform"
    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = "http://localhost:3000/api/auth/github/callback"
    # Dedicated key for encrypting GitHub OAuth tokens at rest (Fernet). Set to a
    # long random string in .env (GITHUB_TOKEN_ENCRYPTION_KEY). If unset we fall
    # back to a SHA-256 derivation of jwt_secret_key for local/dev convenience —
    # production must set an explicit dedicated key (RULES.md §2 "tokens encrypted
    # at rest").
    github_token_encryption_key: str = ""
    s3_bucket: str = "career-platform-uploads"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_region: str = "us-east-1"
    sandbox_execution_timeout: int = 5
    sandbox_memory_limit_mb: int = 256
    judge0_base_url: str = "https://ce.judge0.com"
    judge0_auth_headers: dict = {}
    judge0_language_ids: dict[str, int] = {"python": 71, "javascript": 63, "java": 62, "cpp": 54}
    judge0_cpu_time_limit: int = 5
    judge0_cpu_extra_time: int = 1
    judge0_wall_time_limit: int = 10
    judge0_memory_limit_kb: int = 128000
    judge0_stack_limit_kb: int = 65536
    judge0_max_processes: int = 32
    piston_enabled: bool = False
    piston_base_url: str = "http://localhost:2000/api/v2"
    piston_language_ids: dict[str, int] = {"python": 0, "javascript": 1, "java": 2, "cpp": 3}
    piston_versions: dict[str, str] = {
        "python": "3.10.0",
        "javascript": "18.15.0",
        "java": "15.0.2",
        "cpp": "10.2.0",
    }
    piston_cpu_time_limit: int = 5
    piston_wall_time_limit: int = 10
    piston_memory_limit_mb: int = 256
    judge0_poll_interval_ms: int = 500
    judge0_poll_timeout_s: int = 30

    # Per-user daily cap on LLM calls; billing/credits were removed, so this is
    # the only spend guard left (AUDIT-3).
    llm_daily_call_limit: int = 200

    # AI provider reliability (Batch 4A). Timeouts are seconds.
    llm_connect_timeout_s: float = 5.0
    llm_request_timeout_s: float = 20.0
    llm_total_budget_s: float = 35.0
    llm_max_provider_attempts: int = 2  # total attempts, including the first call
    llm_retry_after_max_s: float = 60.0  # decline retry when server asks to wait longer

    # Server-to-server secret for the trusted voice runtime to submit provider
    # usage (Batch 4C). Empty = usage recording is refused (fail closed); the
    # browser never receives this value.
    internal_api_secret: str = ""

    next_public_api_url: str = "http://localhost:3000"
    # Comma-separated origins allowed by CORS / CSRF origin checks.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,https://careerpilot-sage-ten.vercel.app"
    # Schema ownership: development auto-creates missing tables for convenience.
    # Production/staging should use Alembic migrations (`alembic upgrade head`).
    # Set DB_AUTO_CREATE=true only for legacy environments that intentionally
    # rely on startup DDL (not recommended for production).
    db_auto_create: bool | None = None

    @model_validator(mode="after")
    def validate_runtime_env(self):
        # Always validate basic config shape (startup fails fast on broken config).
        if not self.database_url:
            raise ValueError("DATABASE_URL must be set")
        if not self.jwt_secret_key:
            raise ValueError("JWT_SECRET_KEY must be set")
        if self.jwt_access_token_expire_minutes <= 0:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be > 0")
        if self.jwt_refresh_token_expire_days <= 0:
            raise ValueError("JWT_REFRESH_TOKEN_EXPIRE_DAYS must be > 0")

        # Vercel sets VERCEL_ENV=production. Check core secrets there even though
        # ENVIRONMENT=production stays off until the HTTPS S3 endpoint and
        # self-hosted Judge0 are available (MEMORY.md P8-2).
        deployed = self.environment.lower() == "production" or os.getenv("VERCEL_ENV") == "production"
        if not deployed:
            return self

        if self.jwt_secret_key == "replace-with-a-random-secret":
            raise ValueError("JWT_SECRET_KEY must be set to a unique secret in production")
        if not self.github_token_encryption_key:
            raise ValueError("GITHUB_TOKEN_ENCRYPTION_KEY must be set in production")
        if self.github_token_encryption_key == "replace-with-a-random-long-key":
            raise ValueError("GITHUB_TOKEN_ENCRYPTION_KEY must be replaced in production")
        if self.database_url.startswith("sqlite"):
            raise ValueError("DATABASE_URL must not use SQLite in production")
        if not self.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY must be set in production")
        if self.openrouter_api_key == "sk-or-replace-with-your-key":
            raise ValueError("OPENROUTER_API_KEY must be replaced in production")

        # Full infrastructure checks require the S3/Judge0 prerequisites above.
        if self.environment.lower() == "production":
            if not self.s3_endpoint_url.startswith("https://"):
                raise ValueError("S3_ENDPOINT_URL must use HTTPS in production")
            if self.s3_access_key == "minioadmin" or self.s3_secret_key == "minioadmin":
                raise ValueError("S3 credentials must not use MinIO defaults in production")
            if self.judge0_base_url.startswith("https://ce.judge0.com"):
                raise ValueError("Production must use an authenticated self-hosted Judge0 endpoint")
            if not self.judge0_auth_headers:
                raise ValueError("JUDGE0_AUTH_HEADERS must be set in production")
        return self

    # Used by the orchestrator to compute llm_usage_log.cost_usd. These rates are
    # CONFIRMED ACCURATE against real OpenRouter billing (MEMORY.md P7-0 RESOLVED):
    # atomic same-response compare showed our estimate matches OpenRouter's actual
    # usage.cost to within 0.0-1.1% across all features/models (gap/roadmap/challenge
    # on the gpt-4o-mini default to <=0.5%). Override any entry via env, e.g.
    # LLM_PRICING__OPENAI_GPT4O_MINI__0=0.15
    # Format: {"model": {"input_per_1m": float, "output_per_1m": float}}
    llm_pricing: dict[str, dict[str, float]] = {
        "openai/gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60},
        "openai/gpt-4o": {"input_per_1m": 2.50, "output_per_1m": 10.00},
    }

    model_config = {"env_file": ENV_FILE, "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
