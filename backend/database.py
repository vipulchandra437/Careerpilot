import logging
import time

from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from backend.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Serverless/Neon closes idle DB connections between warm invocations; pre-ping
# discards stale pooled connections instead of failing the request.
_engine_kwargs = {"echo": False, "pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"timeout": 30}
else:
    _engine_kwargs.update({"pool_recycle": 300, "pool_timeout": 30})
    _engine_kwargs["connect_args"] = {"command_timeout": 30}
engine = create_async_engine(settings.database_url, **_engine_kwargs)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "before_cursor_execute")
def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    conn.info.setdefault("_q_start", []).append(time.perf_counter())


@event.listens_for(engine.sync_engine, "after_cursor_execute")
def _after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    starts = conn.info.get("_q_start") or []
    start = starts.pop() if starts else None
    if start is None:
        return
    ms = (time.perf_counter() - start) * 1000
    if ms >= 500:
        logger.warning("slow query %.0fms: %s", ms, str(statement)[:300])


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
