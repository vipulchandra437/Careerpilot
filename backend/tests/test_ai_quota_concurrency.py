"""Batch 4B: atomic daily AI quota (RB-04/RB-05). Mocked provider only, no live AI."""
import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import Date, bindparam, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.llm_usage import LLMUsageLog
from backend.models.user import User  # noqa: F401


def _resp(content="ok"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))


class _FakeCompletions:
    def __init__(self, effects=None, delay=0):
        self.effects = list(effects or [])
        self.delay = delay
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.effects:
            e = self.effects.pop(0)
            if isinstance(e, Exception):
                raise e
            if callable(e):
                r = e(**kwargs)
                if asyncio.iscoroutine(r):
                    return await r
                return r
            return e
        return _resp()


def _fake_client(effects=None, delay=0):
    comp = _FakeCompletions(effects=effects, delay=delay)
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


async def _make_user(session, email=None):
    uid = str(uuid.uuid4())
    session.add(User(id=uid, email=email or f"q-{uid[:8]}@example.com", password_hash="x"))
    await session.commit()
    return uid


async def _seed_usage(session, user_id, n, day=None):
    day = day or datetime.now(timezone.utc)
    for _ in range(n):
        session.add(LLMUsageLog(user_id=user_id, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=day))
    await session.commit()


async def _count_logs(session, user_id):
    r = await session.execute(text("SELECT COUNT(*) FROM llm_usage_log WHERE user_id=:uid"), {"uid": user_id})
    return int(r.scalar_one())


async def _count_quota(session, user_id, usage_date):
    day = usage_date.date() if isinstance(usage_date, datetime) else usage_date
    if isinstance(day, str):
        day = date.fromisoformat(day[:10])
    # Typed Date bind: SQLite gets an ISO string via SQLAlchemy (no sqlite3 adapter warning),
    # PostgreSQL/asyncpg gets a real date object (it rejects plain strings).
    stmt = text("SELECT request_count FROM llm_daily_usage WHERE user_id=:uid AND usage_date=:d").bindparams(bindparam("d", type_=Date()))
    r = await session.execute(stmt, {"uid": user_id, "d": day})
    row = r.scalar_one_or_none()
    return int(row) if row is not None else 0


@pytest_asyncio.fixture
async def sqlite_env(tmp_path):
    # File-backed SQLite with independent connections. StaticPool shares ONE
    # connection across concurrent sessions, so transactions interleave (no
    # isolation) and CI admitted only 1 request instead of the limit. Real
    # concurrency needs separate connections like production.
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'quota.db').as_posix()}",
        poolclass=NullPool,
        connect_args={"timeout": 30},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield maker
    await engine.dispose()


# --- SQLite atomic/concurrency-proof (serialized writer) ---

@pytest.mark.asyncio
async def test_Q01_new_student_below_limit(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"
    assert comp.calls == 1
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1


@pytest.mark.asyncio
async def test_Q02_student_exactly_at_daily_limit(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 5)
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
async def test_Q03_student_already_above_limit(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 7)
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
async def test_Q04_one_remaining_slot_10_concurrent_requests(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 4)  # 1 remaining of 5
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(10)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 1
    assert len(rejected) == 9
    assert comp.calls == 1
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5


@pytest.mark.asyncio
async def test_Q05_five_remaining_slots_20_concurrent(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(20)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 5
    assert len(rejected) == 15
    assert comp.calls == 5
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5


@pytest.mark.asyncio
async def test_Q06_zero_remaining_slots_concurrent(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 5)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(10)], return_exceptions=True)
    assert all(getattr(r, "status_code", None) == 429 for r in results)
    assert comp.calls == 0


@pytest.mark.asyncio
async def test_Q07_two_independent_students_different_limits(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        u1 = await _make_user(s, "a@example.com")
        u2 = await _make_user(s, "b@example.com")
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=2)
        r1 = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(u1)) for _ in range(4)], return_exceptions=True)
        r2 = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(u2)) for _ in range(4)], return_exceptions=True)
    a1 = [r for r in r1 if not isinstance(r, Exception)]
    a2 = [r for r in r2 if not isinstance(r, Exception)]
    assert len(a1) == 2
    assert len(a2) == 2
    assert comp.calls == 4


@pytest.mark.asyncio
async def test_Q08_multiple_features_share_quota(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    features = ["mentor_chat", "gap_analysis", "roadmap", "mock_interview", "resume_analysis", "mentor_chat"]
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = []
        for f in features:
            try:
                results.append(await orch.call_llm(f, "p", uuid.UUID(uid)))
            except Exception as e:
                results.append(e)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 5
    assert len(rejected) == 1


@pytest.mark.asyncio
async def test_Q09_concurrent_requests_no_counter_row(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    # no usage row, no counter row
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=3)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(10)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    assert len(admitted) == 3
    assert comp.calls == 3
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 3


@pytest.mark.asyncio
async def test_Q10_utc_midnight_reset(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        await _seed_usage(s, uid, 5, day=yesterday)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_Q11_provider_failure_after_admission(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client(effects=[RuntimeError("boom")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        with pytest.raises(RuntimeError):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    # admission was reserved before provider call; no refund (unknown provider-side consumption)
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_Q12_provider_timeout_after_admission(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    async def slow(**kw):
        await asyncio.sleep(10)
    orch = Orchestrator()
    client, comp = _fake_client(effects=[slow])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5, llm_total_budget_s=0.2, llm_request_timeout_s=0.2)
        with pytest.raises((asyncio.TimeoutError, TimeoutError)):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1


@pytest.mark.asyncio
async def test_Q13_cancellation_after_admission(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    started = asyncio.Event()
    async def slow(**kw):
        started.set()
        await asyncio.sleep(10)
    orch = Orchestrator()
    client, comp = _fake_client(effects=[slow])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5, llm_total_budget_s=30.0)
        task = asyncio.create_task(orch.call_llm("mentor_chat", "p", uuid.UUID(uid)))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1


@pytest.mark.asyncio
async def test_Q14_internal_retries_do_not_consume_extra_quota(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    # first attempt fails transiently, second succeeds; same logical request
    err = RuntimeError("transient")
    err.status_code = 503
    orch = Orchestrator()
    client, comp = _fake_client(effects=[err, _resp("ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5, llm_max_provider_attempts=2)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"
    assert comp.calls == 2  # retried
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1  # single quota slot


@pytest.mark.asyncio
async def test_Q15_duplicate_finalization_does_not_double_count(sqlite_env):
    # reservation is the single admission point; calling reserve twice means two admissions (correct).
    # This test verifies idempotent behavior is not accidentally double-incrementing within one call.
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.content == "ok"
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1


@pytest.mark.asyncio
async def test_Q16_db_rollback_does_not_leak_or_oversubscribe(sqlite_env):
    # reserve commits in its own session; caller rollback should not affect quota.
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        async with maker() as caller_session:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
            await caller_session.rollback()  # unrelated caller rollback
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 1


@pytest.mark.asyncio
async def test_Q17_existing_usage_records_before_counter_row_preserved(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 3)  # pre-existing logs, no counter row
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        # 2 more should pass, 3rd should fail
        for _ in range(2):
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
        with pytest.raises(Exception) as e:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 2
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5


@pytest.mark.asyncio
async def test_Q18_restart_persistence(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=2)
        await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
        # "restart" = new orchestrator instance
        orch2 = Orchestrator()
        client2, comp2 = _fake_client()
        orch2._get_client = lambda: client2
        await orch2.call_llm("mentor_chat", "p", uuid.UUID(uid))
        with pytest.raises(Exception) as e:
            await orch2.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 1 and comp2.calls == 1


@pytest.mark.asyncio
async def test_Q19_high_contention_50_concurrent(sqlite_env):
    maker = sqlite_env
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.005)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(50)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 5
    assert len(rejected) == 45
    assert comp.calls == 5
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5

