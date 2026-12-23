"""Focused warning/UTC regressions for Batch 4B-1 (SQLite, no live AI)."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.llm_usage import LLMUsageLog
from backend.models.user import User  # noqa: F401


def _resp(content="ok"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))

class _FakeCompletions:
    def __init__(self):
        self.calls = 0
    async def create(self, **kwargs):
        self.calls += 1
        return _resp()

def _fake_client():
    comp = _FakeCompletions()
    return SimpleNamespace(chat=SimpleNamespace(completions=comp)), comp

def _settings(st, **over):
    st.llm_daily_call_limit = 5
    st.openrouter_api_key = "test"
    st.llm_pricing = {"openai/gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60}}
    st.openrouter_site_url = "http://localhost"
    st.openrouter_app_name = "test"
    st.llm_connect_timeout_s = 5.0
    st.llm_request_timeout_s = 20.0
    st.llm_total_budget_s = 35.0
    st.llm_max_provider_attempts = 1
    st.llm_retry_after_max_s = 60.0
    for k, v in over.items():
        setattr(st, k, v)

async def _make_user(session):
    uid = str(uuid.uuid4())
    session.add(User(id=uid, email=f"w-{uid[:8]}@example.com", password_hash="x"))
    await session.commit()
    return uid

async def _seed_usage(session, user_id, n, day):
    for _ in range(n):
        session.add(LLMUsageLog(user_id=user_id, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=day))
    await session.commit()

async def _count_quota(session, user_id, usage_date):
    day = usage_date.isoformat() if hasattr(usage_date, "isoformat") else usage_date
    r = await session.execute(text("SELECT request_count FROM llm_daily_usage WHERE user_id=:uid AND date(usage_date)=date(:d)"), {"uid": user_id, "d": day})
    row = r.scalar_one_or_none()
    return int(row) if row is not None else 0

@pytest_asyncio.fixture
async def sqlite_env(tmp_path):
    # File-backed SQLite with independent connections (see test_ai_quota_concurrency.py):
    # StaticPool's single shared connection breaks isolation under concurrency.
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'quota_warn.db').as_posix()}",
        poolclass=NullPool,
        connect_args={"timeout": 30},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield maker
    finally:
        await engine.dispose()

@pytest.mark.asyncio
async def test_W01_current_utc_day_usage_recognized(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 2, datetime.now(timezone.utc))
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=2)
        with pytest.raises(Exception) as e:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 0

@pytest.mark.asyncio
async def test_W02_previous_day_usage_excluded(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 5, datetime.now(timezone.utc) - timedelta(days=1))
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=1)
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"

@pytest.mark.asyncio
async def test_W03_exact_utc_midnight_boundary_included(sqlite_env):
    maker = sqlite_env
    today = datetime.now(timezone.utc).date()
    midnight = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 1, midnight)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=1)
        with pytest.raises(Exception) as e:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429

@pytest.mark.asyncio
async def test_W04_next_utc_midnight_excluded(sqlite_env):
    maker = sqlite_env
    today = datetime.now(timezone.utc).date()
    next_midnight = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 1, next_midnight)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=1)
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"

@pytest.mark.asyncio
async def test_W05_existing_timestamp_records_remain_readable(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        s.add(LLMUsageLog(user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=datetime.now(timezone.utc)))
        await s.commit()
    async with maker() as s:
        rows = (await s.execute(text("select created_at from llm_usage_log where user_id=:uid"), {"uid": uid})).all()
    assert len(rows) == 1
    assert rows[0][0] is not None

@pytest.mark.asyncio
async def test_W06_quota_counter_seeding_remains_correct(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 3, datetime.now(timezone.utc))
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 4

@pytest.mark.asyncio
async def test_W07_existing_counter_row_still_enforced(sqlite_env):
    maker = sqlite_env
    today = datetime.now(timezone.utc).date()
    async with maker() as s:
        uid = await _make_user(s)
        await s.execute(text("INSERT INTO llm_daily_usage (id,user_id,usage_date,request_count,updated_at) VALUES (:id,:uid,:d,5,:now)"),
                        {"id": str(uuid.uuid4()), "uid": uid, "d": today.isoformat(), "now": datetime.now(timezone.utc).isoformat()})
        await s.commit()
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        with pytest.raises(Exception) as e:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 0

@pytest.mark.asyncio
async def test_W08_concurrent_sqlite_requests_do_not_exceed_quota(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=2)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(8)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 2
    assert len(rejected) == 6
    assert comp.calls == 2

@pytest.mark.asyncio
async def test_W09_repeated_reservations_preserve_counter(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=3)
        for _ in range(3):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
        with pytest.raises(Exception):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 3

@pytest.mark.asyncio
async def test_W10_no_deprecated_sqlite_date_adapter_warnings_in_quota_path(sqlite_env, recwarn):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 1, datetime.now(timezone.utc))
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    dep = [w for w in recwarn if issubclass(w.category, DeprecationWarning) and "default date adapter" in str(w.message).lower()]
    dep += [w for w in recwarn if issubclass(w.category, DeprecationWarning) and "default datetime adapter" in str(w.message).lower()]
    dep += [w for w in recwarn if issubclass(w.category, DeprecationWarning) and "timestamp converter" in str(w.message).lower()]
    assert dep == []

