import logging
import re
import time
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager

from backend.config import get_settings

from backend.api.health import router as health_router
from backend.api.auth import router as auth_router
from backend.api.profile import router as profile_router
from backend.api.roles import router as roles_router
from backend.api.admin_topics import router as admin_topics_router
from backend.api.admin_users import router as admin_users_router
from backend.api.admin_usage import router as admin_usage_router
from backend.api.gap import router as gap_router
from backend.api.roadmap import router as roadmap_router
from backend.api.challenges import router as challenges_router
from backend.api.dsa import router as dsa_router
from backend.api.interviews import router as interviews_router
from backend.api.mentor import router as mentor_router
from backend.api.ai_usage import router as ai_usage_router
from backend.database import engine, Base

logger = logging.getLogger(__name__)


class RedactSensitiveQueryParams(logging.Filter):
    """Redact sensitive query-string values (OAuth auth codes, state, tokens)
    from uvicorn access logs before they are written to disk/console.

    The uvicorn access logger records the full request URL, including
    `?code=...&state=...` for the GitHub connect callback. Codes and tokens
    must never appear in logs.

    NOTE: uvicorn's access formatter builds the log line from `record.args`
    (specifically args[2] = full_path), NOT from record.msg. So this filter
    sanitizes the full_path element of record.args.
    """

    # Match ?key=value pairs (also after & or at start) and blank the value.
    _SENSITIVE_KEYS = ("code", "state", "token", "access_token", "refresh_token")

    @staticmethod
    def _redact(text: str) -> str:
        for key in RedactSensitiveQueryParams._SENSITIVE_KEYS:
            pattern = re.compile(rf"([?&]{key}=)([^&\s]*)", re.IGNORECASE)
            text = pattern.sub(r"\1[REDACTED]", text)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        # Sanitize the full_path argument (args[2]) used by uvicorn's formatter.
        if isinstance(record.args, (tuple, list)) and len(record.args) >= 5:
            full_path = record.args[2]
            if isinstance(full_path, str) and ("?" in full_path):
                redacted = self._redact(full_path)
                if redacted != full_path:
                    new_args = list(record.args)
                    new_args[2] = redacted
                    record.args = tuple(new_args)
        return True


async def _apply_lightweight_migrations(conn):
    """Idempotent, non-destructive column migrations for pre-existing DBs.

    DEVELOPMENT ONLY convenience path. Production schema changes must ship as
    Alembic migrations (`alembic upgrade head`) so schema ownership is explicit.
    `Base.metadata.create_all` creates missing TABLES but never ALTERs an existing
    table; this helper covers a small set of legacy dev DB drift cases.

    Current migrations:
      - users.is_active (added for PRD §6.7 enable/disable)
      - roadmap_milestones.linked_action_id widened to TEXT (resource URLs)
    """
    from sqlalchemy import inspect, text

    # create_all cannot widen an existing Postgres VARCHAR; SQLite ignores the
    # length, so only Postgres needs the ALTER here.
    if conn.dialect.name == "postgresql":
        row = (await conn.execute(text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = 'roadmap_milestones' AND column_name = 'linked_action_id'"
        ))).first()
        if row and str(row[0]).lower() != "text":
            await conn.execute(text(
                "ALTER TABLE roadmap_milestones ALTER COLUMN linked_action_id TYPE TEXT"
            ))
            logger.info("Migration: widened roadmap_milestones.linked_action_id to TEXT")

    # --- DSA Studio columns (both SQLite and PostgreSQL) -------------------
    def _column_exists(conn_sync, table: str, column: str) -> bool:
        return column in {c["name"] for c in inspect(conn_sync).get_columns(table)}

    async def _ensure_generic_column(table: str, column: str, ddl: str):
        exists = await conn.run_sync(lambda c: _column_exists(c, table, column))
        if not exists:
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            logger.info("Migration: added %s.%s", table, column)

    for column, ddl in (
        ("slug", "VARCHAR(160)"),
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'generated'"),
        ("problem_number", "INTEGER"),
        ("hints", "JSON NOT NULL DEFAULT '[]'"),
        ("solutions", "JSON NOT NULL DEFAULT '{}'"),
        ("starter_templates", "JSON NOT NULL DEFAULT '{}'"),
        ("companies", "JSON NOT NULL DEFAULT '[]'"),
    ):
        await _ensure_generic_column("challenges", column, ddl)
    await conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_challenges_slug ON challenges (slug)"
    ))

    if conn.dialect.name != "sqlite":
        return

    # SQLite-only columns.
    await _ensure_generic_column("users", "is_active", "BOOLEAN NOT NULL DEFAULT 1")
    for col in ["full_name", "headline", "bio", "location", "phone", "website", "linkedin_url", "github_url", "avatar_key"]:
        await _ensure_generic_column("profile_snapshots", col, "TEXT")
    await _ensure_generic_column("profile_snapshots", "profile_data", "JSON")
    await _ensure_generic_column("mentor_messages", "conversation_id", "TEXT")
    await _ensure_generic_column("challenges", "language", "TEXT NOT NULL DEFAULT 'python'")


_db_ready = False


def _db_auto_create_enabled(settings) -> bool:
    if settings.db_auto_create is not None:
        return bool(settings.db_auto_create)
    return settings.environment.lower() == "development"


def _expected_alembic_heads() -> set[str]:
    """Resolve expected migration head(s) from Alembic scripts (source of truth)."""
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    cfg = Config(str(ini))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = set(script.get_heads())
    if not heads:
        raise RuntimeError("Alembic migration heads could not be resolved.")
    return heads


async def _assert_schema_managed(conn):
    """Production/staging guard: require Alembic-managed schema, no silent DDL/mutation."""
    from sqlalchemy import inspect, text

    def _inspect(sync_conn):
        insp = inspect(sync_conn)
        tables = set(insp.get_table_names())
        cols = {}
        for t in ("profile_snapshots", "users", "roadmaps"):
            if t in tables:
                cols[t] = {c["name"] for c in insp.get_columns(t)}
        return tables, cols

    tables, cols = await conn.run_sync(_inspect)
    if "alembic_version" not in tables:
        raise RuntimeError(
            "Database schema is not initialized (missing alembic_version). "
            "Run `alembic upgrade head` before starting the API."
        )
    rows = (await conn.execute(text("SELECT version_num FROM alembic_version"))).fetchall()
    versions = [r[0] for r in rows if r and r[0]]
    if not versions:
        raise RuntimeError("alembic_version is empty. Run `alembic upgrade head` before starting the API.")
    if len(versions) != 1:
        raise RuntimeError(
            f"alembic_version has multiple revisions {versions}; database is in an incompatible migration state. "
            "Resolve Alembic heads, then run `alembic upgrade head`."
        )
    current = versions[0]

    expected_heads = _expected_alembic_heads()
    if current not in {rev for head in expected_heads for rev in _revision_chain(head)} and current not in expected_heads:
        # unknown revision (not in known chain)
        known = _all_revision_ids()
        if current not in known:
            raise RuntimeError(
                f"Database Alembic revision '{current}' is unknown to this application build. "
                f"Expected head(s): {sorted(expected_heads)}. Deploy matching code/migrations or run a supported upgrade."
            )
    if current not in expected_heads:
        raise RuntimeError(
            f"Database Alembic revision '{current}' is outdated. Expected head(s): {sorted(expected_heads)}. "
            "Run `alembic upgrade head` before starting the API."
        )

    required_tables = {"users", "profile_snapshots", "gap_reports", "roadmaps", "interview_sessions"}
    missing_tables = sorted(required_tables - tables)
    if missing_tables:
        raise RuntimeError(
            f"Database schema is missing required tables: {missing_tables}. "
            "Run `alembic upgrade head` before starting the API."
        )
    required_columns = {
        "profile_snapshots": {"profile_data"},
        "users": {"id", "email"},
        "roadmaps": {"id", "user_id"},
    }
    missing_cols = []
    for table, req in required_columns.items():
        present = cols.get(table, set())
        for col in req:
            if col not in present:
                missing_cols.append(f"{table}.{col}")
    if missing_cols:
        raise RuntimeError(
            f"Database schema is missing required columns: {missing_cols}. "
            "Run `alembic upgrade head` before starting the API."
        )
    logger.info("Database schema verified (alembic revision %s, head match)", current)


def _all_revision_ids() -> set[str]:
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    cfg = Config(str(ini))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    return {rev.revision for rev in script.walk_revisions()}


def _revision_chain(head: str) -> set[str]:
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    cfg = Config(str(ini))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    return {rev.revision for rev in script.iterate_revisions(head, "base")}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Attach the redactor in startup, AFTER uvicorn has configured its loggers
    # (uvicorn's logging config otherwise clears any filter added at import).
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactSensitiveQueryParams) for f in access_logger.filters):
        access_logger.addFilter(RedactSensitiveQueryParams())
    # The Vercel runtime can enter this lifespan more than once per process, so a
    # schema check here used to cost a full table-introspection round trip on
    # API calls. Run it once per process instead; the DDL is idempotent.
    global _db_ready
    if not _db_ready:
        try:
            settings = get_settings()
            async with engine.begin() as conn:
                if _db_auto_create_enabled(settings):
                    await conn.run_sync(Base.metadata.create_all)
                    await _apply_lightweight_migrations(conn)
                    logger.info("Database tables created/verified (development auto-create)")
                else:
                    await _assert_schema_managed(conn)
            # Seed operations are data initialization, not schema ownership.
            try:
                from backend.seed_dsa import ensure_dsa_challenges
                added = await ensure_dsa_challenges()
                if added:
                    logger.info("Seeded %s built-in DSA challenges", added)
            except Exception:
                logger.exception("Could not seed built-in DSA challenges")
            try:
                from backend.seed_roles import ensure_target_roles
                added_roles = await ensure_target_roles()
                if added_roles:
                    logger.info("Seeded %s target roles", added_roles)
            except Exception:
                logger.exception("Could not seed target roles")
            _db_ready = True
        except Exception as e:
            # Hard-fail: never start the API without a working database. Starting
            # without a DB causes write endpoints (signup, resume upload, etc.) to
            # fail silently and leave users with phantom/empty accounts (e.g., a
            # user who "registered" can never log back in). Fail loudly instead.
            logger.error(f"CRITICAL: Database unavailable, refusing to start: {e}")
            raise RuntimeError(
                f"Database startup check failed: {e}. "
                "Check DATABASE_URL, database reachability, and Alembic migration state."
            ) from e
    yield
    # No engine.dispose() here: Mangum also runs shutdown after every request,
    # and closing the pool forced a fresh DB handshake (≥1s cross-region) on
    # the next call. The platform reclaims the container and its sockets.


app = FastAPI(
    title="Career Platform API",
    version="0.1.0",
    lifespan=lifespan,
)

_settings = get_settings()
_allowed_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]

# CORS: explicit allowlist (no wildcard+credentials). Browser API calls are
# same-origin via Next.js proxy in prod, but this makes cross-origin policy clear.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class OriginCheckMiddleware(BaseHTTPMiddleware):
    # CSRF defense-in-depth: auth uses Bearer tokens (not cookies), so classic
    # CSRF is not applicable. This additionally blocks cross-origin browser
    # mutations when an Origin header is present.
    async def dispatch(self, request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin and origin not in _allowed_origins:
                return JSONResponse(status_code=403, content={"detail": "Origin not allowed"})
        return await call_next(request)


# shortcut: in-memory limiter is per process; use a shared store for multi-instance serverless.
_rate_hits: dict[str, deque[float]] = defaultdict(deque)


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/api"):
            ip = request.client.host if request.client else "unknown"
            # skip test transport / local test runner
            if ip not in {"testclient", "unknown"}:
                now = time.monotonic()
                hits = _rate_hits.setdefault(ip, deque())
                while hits and hits[0] <= now - 60:
                    hits.popleft()
                if len(hits) >= 120:
                    return JSONResponse(status_code=429, content={"detail": "Too many requests. Try again later."})
                hits.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Resource-Policy"] = "same-site"
        # API responses carry user data; never let intermediaries cache them.
        if request.url.path.startswith("/api"):
            response.headers.setdefault("Cache-Control", "no-store")
        # Avoid exposing server implementation details.
        if "server" in response.headers:
            del response.headers["server"]
        return response


app.add_middleware(OriginCheckMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(profile_router, prefix="/api")
app.include_router(roles_router, prefix="/api")
app.include_router(admin_topics_router, prefix="/api")
app.include_router(admin_users_router, prefix="/api")
app.include_router(admin_usage_router, prefix="/api")
app.include_router(gap_router, prefix="/api")
app.include_router(roadmap_router, prefix="/api")
app.include_router(challenges_router, prefix="/api")
app.include_router(dsa_router, prefix="/api")
app.include_router(interviews_router, prefix="/api")
app.include_router(mentor_router, prefix="/api")
app.include_router(ai_usage_router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The UI renders `detail` as text. FastAPI's default is a list of objects,
    # which crashes React on every 422 (e.g. an over-long password on signup).
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    message = str(first.get("msg", "Invalid request"))
    return JSONResponse(
        status_code=422,
        content={"detail": f"{location}: {message}" if location else message},
    )
