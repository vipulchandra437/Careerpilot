"""Batch 4B-3: SQLite locking and concurrency for the daily quota reservation (M3).

Uses disposable file-backed SQLite databases (real cross-connection locks), mocked
provider only. Cases:
- L01 write-lock contention: bounded SQLITE_BUSY failure, no provider dispatch, no
  quota increment, recovery after lock release (3 iterations).
- L02 concurrent reservations on a file DB: no over-admission (3 iterations).
- L03 rollback after a committed reservation neither leaks nor duplicates quota.
"""
import asyncio
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.user import User  # noqa: F401
from backend.tests.test_ai_quota_concurrency import _count_quota, _fake_client, _make_user


def _settings_obj(limit: int = 10) -> SimpleNamespace:
    return SimpleNamespace(
        llm_daily_call_limit=limit,
        openrouter_api_key="test",
        llm_pricing={"openai/gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60}},
        openrouter_site_url="http://localhost",
        openrouter_app_name="test",
        llm_connect_timeout_s=5.0,
        llm_request_timeout_s=20.0,
        llm_total_budget_s=35.0,
        llm_max_provider_attempts=1,
        llm_retry_after_max_s=60.0,
    )


def _ai(maker, client, limit: int = 10):
    class _Ctx:
        def __enter__(self):
            self._p1 = patch("backend.database.async_session", maker)
            self._p2 = patch("backend.ai.orchestrator.settings", _settings_obj(limit))
            self._p3 = patch.object(Orchestrator, "_get_client", lambda self: client)
            self._p1.start()
            self._p2.start()
            self._p3.start()

        def __exit__(self, *exc):
            self._p3.stop()
            self._p2.stop()
            self._p1.stop()
    return _Ctx()


@pytest_asyncio.fixture
async def file_env(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'lock.db').as_posix()}",
        connect_args={"timeout": 1},  # bounded busy wait for the test
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def _today():
    return datetime.now(timezone.utc).date()


@pytest.mark.asyncio
async def test_L01_write_lock_contention_is_bounded_and_recovers(file_env):
    maker = file_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client

    for i in range(3):  # contention-sensitive case repeated 3x
        calls_before = comp.calls
        holder = maker()
        h = await holder.__aenter__()
        try:
            await h.execute(text("insert into llm_usage_log (id,user_id,feature,model,tokens_in,tokens_out,cost_usd,created_at) values (:i,:u,'mentor_chat','m',1,1,0, CURRENT_TIMESTAMP)"), {"i": str(uuid.uuid4()), "u": uid})
            started = time.monotonic()
            with _ai(maker, client):
                with pytest.raises(OperationalError) as err:
                    await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
            elapsed = time.monotonic() - started
        finally:
            await h.rollback()
            await holder.__aexit__(None, None, None)
        assert "database is locked" in str(err.value).lower()
        assert elapsed < 10  # bounded, not hung
        assert comp.calls == calls_before  # never dispatch the provider without admission
        async with maker() as s:
            assert await _count_quota(s, uid, _today()) == i  # no increment while locked
        # Recovery after lock release: the same reservation now succeeds.
        with _ai(maker, client):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
        assert comp.calls == calls_before + 1
        async with maker() as s:
            assert await _count_quota(s, uid, _today()) == i + 1


@pytest.mark.asyncio
async def test_L02_concurrent_reservations_no_over_admission(file_env):
    maker = file_env
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    for _ in range(3):  # repeated 3x
        async with maker() as s:
            uid = await _make_user(s)
        with _ai(maker, client, limit=5):
            results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(20)], return_exceptions=True)
        admitted = [r for r in results if not isinstance(r, Exception)]
        rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
        other = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) != 429]
        assert len(admitted) == 5
        assert len(rejected) == 15
        assert other == []
        async with maker() as s:
            assert await _count_quota(s, uid, _today()) == 5


@pytest.mark.asyncio
async def test_L03_rollback_after_reservation_does_not_leak_or_duplicate(file_env):
    maker = file_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, _ = _fake_client()
    orch._get_client = lambda: client
    with _ai(maker, client, limit=5):
        async with maker() as caller:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
            await caller.rollback()
    async with maker() as s:
        assert await _count_quota(s, uid, _today()) == 1
