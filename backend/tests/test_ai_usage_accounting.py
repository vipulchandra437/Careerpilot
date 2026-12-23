"""Batch 4C: usage persistence, cost status and idempotency (U01-U20, mocked provider only).

U05/U06/U15/U16 (timeout, provider failure, UTC rollover, exhausted quota) are proven by
the existing Q11/Q12/Q10/Q02 cases and are not duplicated here.
"""
import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.llm_usage import LLMUsageLog
from backend.models.user import User
from backend.services.usage import record_usage
from backend.tests._pg_runtime import pg_runtime, pg_unavailable


def _resp(content="ok", usage=True, tokens=(10, 5)):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1]) if usage else None,
    )


class _FakeCompletions:
    def __init__(self, effects):
        self.effects = list(effects)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        e = self.effects.pop(0) if self.effects else _resp()
        if isinstance(e, Exception):
            raise e
        return e


def _client(effects):
    comp = _FakeCompletions(effects)
    return SimpleNamespace(chat=SimpleNamespace(completions=comp)), comp


@pytest_asyncio.fixture
async def env(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'acct.db').as_posix()}",
        poolclass=NullPool,
        connect_args={"timeout": 30},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield maker
    await engine.dispose()


async def _user(maker, suffix="") -> str:
    uid = str(uuid.uuid4())
    async with maker() as s:
        s.add(User(id=uid, email=f"u-{uid[:8]}{suffix}@example.com", password_hash="x"))
        await s.commit()
    return uid


def _ai(maker, client, limit=10):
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


def _settings_obj(limit=10):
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


async def _rows(maker) -> list[LLMUsageLog]:
    async with maker() as s:
        return list((await s.execute(select(LLMUsageLog).order_by(LLMUsageLog.created_at))).scalars().all())


async def _persist(maker, uid, resp):
    async with maker() as s:
        row = await record_usage(
            s,
            user_id=uid,
            feature="mentor_chat",
            model=resp.model,
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            cost_usd=resp.cost_usd,
            operation_id=resp.operation_id,
            attempt_index=resp.attempt_index,
            usage_status=resp.usage_status,
            cost_status=resp.cost_status,
        )
        await s.commit()
        return row


# U01 known usage + known pricing
@pytest.mark.asyncio
async def test_U01_known_usage_and_pricing(env):
    uid = await _user(env)
    client, _ = _client([])
    with _ai(env, client):
        orch = Orchestrator()
        resp = await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.usage_status == "known"
    assert resp.cost_status == "estimated"
    assert (resp.tokens_in, resp.tokens_out) == (10, 5)
    assert resp.cost_usd > 0
    row = await _persist(env, uid, resp)
    assert row.usage_status == "known" and row.cost_status == "estimated"
    assert row.operation_id == resp.operation_id


# U02 missing token metadata
@pytest.mark.asyncio
async def test_U02_missing_token_metadata_is_unknown_not_zero(env):
    uid = await _user(env)
    client, _ = _client([_resp(usage=False)])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.usage_status == "unknown"
    assert resp.cost_status == "unknown"
    row = await _persist(env, uid, resp)
    assert row.usage_status == "unknown" and row.cost_status == "unknown"


# U03 unknown model pricing
@pytest.mark.asyncio
async def test_U03_unknown_model_pricing(env):
    uid = await _user(env)
    client, _ = _client([])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid), model_override="unknown/model-x")
    assert resp.usage_status == "known"
    assert resp.cost_status == "unknown"
    assert resp.cost_usd == 0


# U04 genuine zero
@pytest.mark.asyncio
async def test_U04_genuine_zero_cost(env):
    uid = await _user(env)
    client, _ = _client([_resp(tokens=(0, 0))])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert resp.usage_status == "known"
    assert resp.cost_status == "zero_known"
    assert resp.cost_usd == 0


# U07 retry followed by success: one logical operation, attempt 2 recorded
@pytest.mark.asyncio
async def test_U07_retry_then_success_single_operation(env):
    uid = await _user(env)
    err = RuntimeError("transient")
    err.status_code = 503
    client, comp = _client([err, _resp()])
    st = _settings_obj(10)
    st.llm_max_provider_attempts = 2
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", st), patch.object(Orchestrator, "_get_client", lambda self: client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert comp.calls == 2
    assert resp.attempt_index == 2
    await _persist(env, uid, resp)  # idempotent: the success row already exists
    rows = await _rows(env)
    # Both actually dispatched attempts are traceable under ONE logical operation.
    assert [(r.attempt_index, r.outcome) for r in rows] == [(1, "retryable_failure"), (2, "success")]
    assert len({r.operation_id for r in rows}) == 1


# U08 corrective challenge retry = two logical call_llm invocations (documented policy, owner decision needed)
@pytest.mark.asyncio
async def test_U08_corrective_retry_consumes_two_admissions(env):
    uid = await _user(env)
    bad = _resp("not json")
    good = _resp('{"title":"T","prompt":"P","function_signature":"f()","starter_code":"","test_cases":[{"name":"a","stdin":"1","expected":"1"},{"name":"b","stdin":"2","expected":"2"},{"name":"c","stdin":"3","expected":"3"}],"expected_time_complexity":"O(1)"}')
    client, comp = _client([bad, good])
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", _settings_obj(10)), patch.object(Orchestrator, "_get_client", lambda self: client), \
         patch("backend.services.coding_challenges.settings.openrouter_api_key", "test"):
        async with env() as db:
            from backend.services.coding_challenges import generate_challenge
            ch = await generate_challenge(db, user_id=uid, skill="Python", difficulty="beginner", target_role_id="general", role_name="Engineer", language="python", use_llm=True)
            await db.commit()
    assert ch is not None
    assert comp.calls == 2  # corrective retry = two call_llm invocations / admissions
    async with env() as s:
        n = (await s.execute(text("select request_count from llm_daily_usage"))).scalar_one()
    assert n == 2


# U09 deterministic fallback without dispatch after quota rejection
@pytest.mark.asyncio
async def test_U09_quota_rejection_no_dispatch_no_usage(env):
    uid = await _user(env)
    async with env() as s:
        await s.execute(text("insert into llm_daily_usage (id,user_id,usage_date,request_count,updated_at) values (:i,:u,:d,1,:t)"),
                        {"i": str(uuid.uuid4()), "u": uid, "d": datetime.now(timezone.utc).date().isoformat(), "t": "2026-01-01 00:00:00"})
        await s.commit()
    client, comp = _client([])
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", _settings_obj(1)), patch.object(Orchestrator, "_get_client", lambda self: client):
        with pytest.raises(Exception) as e:
            await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 0
    assert await _rows(env) == []


# U10 sequential duplicate completion replay
@pytest.mark.asyncio
async def test_U10_sequential_duplicate_replay(env):
    uid = await _user(env)
    client, _ = _client([])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    r1 = await _persist(env, uid, resp)
    r2 = await _persist(env, uid, resp)
    assert r1.id == r2.id
    assert len(await _rows(env)) == 1


# U12 distinct intentional requests
@pytest.mark.asyncio
async def test_U12_distinct_operations_get_distinct_rows(env):
    uid = await _user(env)
    client, _ = _client([])
    with _ai(env, client):
        r1 = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
        r2 = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert r1.operation_id != r2.operation_id
    await _persist(env, uid, r1)
    await _persist(env, uid, r2)
    assert len(await _rows(env)) == 2


# U13 persistence failure recovery: after a duplicate conflict the session stays usable
@pytest.mark.asyncio
async def test_U13_session_usable_after_duplicate_conflict(env):
    uid = await _user(env)
    client, _ = _client([])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    await _persist(env, uid, resp)
    async with env() as s:
        # force the database constraint path, bypassing the pre-check
        s.add(LLMUsageLog(user_id=uid, feature="mentor_chat", model=resp.model, tokens_in=1, tokens_out=1, cost_usd=0.0,
                          operation_id=resp.operation_id, attempt_index=resp.attempt_index, usage_status="known", cost_status="estimated"))
        with pytest.raises(Exception):
            await s.flush()
        await s.rollback()
    # the session/DB is healthy again and a new operation persists
    client2, _ = _client([])
    with _ai(env, client2):
        resp2 = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    await _persist(env, uid, resp2)
    assert len(await _rows(env)) == 2


# U14 user isolation of idempotency keys
@pytest.mark.asyncio
async def test_U14_operation_ownership(env):
    u1 = await _user(env, "a")
    u2 = await _user(env, "b")
    client, _ = _client([])
    with _ai(env, client):
        resp = await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(u1))
    await _persist(env, u1, resp)
    with pytest.raises(PermissionError):
        await _persist(env, u2, resp)


# U19 quota seeding counts logical operations, not provider attempts
@pytest.mark.asyncio
async def test_U19_quota_seed_counts_logical_operations(env):
    uid = await _user(env)
    op = str(uuid.uuid4())
    async with env() as s:
        for attempt in (1, 2):
            s.add(LLMUsageLog(id=str(uuid.uuid4()), user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0,
                              created_at=datetime.now(timezone.utc), operation_id=op, attempt_index=attempt, usage_status="known", cost_status="estimated"))
        # legacy row: NULL operation id counts as its own admission
        s.add(LLMUsageLog(id=str(uuid.uuid4()), user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0,
                          created_at=datetime.now(timezone.utc)))
        await s.commit()
    client, _ = _client([])
    with _ai(env, client, limit=10):
        await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    async with env() as s:
        n = (await s.execute(text("select request_count from llm_daily_usage where user_id=:u"), {"u": uid})).scalar_one()
    # 2 distinct logical operations seeded + 1 new admission
    assert n == 3


# U20 PostgreSQL: concurrent duplicate finalization hits the unique constraint and recovers
@pytest.mark.asyncio
async def test_U20_pg_concurrent_duplicate_finalization():
    rt = pg_runtime()
    if not rt:
        pg_unavailable()
    import subprocess
    dbname = f"cp_u_{uuid.uuid4().hex[:10]}"
    subprocess.check_call([str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"create database {dbname}"],
                          env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"postgresql+asyncpg://{rt['user']}:{rt['pw']}@{rt['host']}:{rt['port']}/{dbname}"
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        uid = await _user(maker)
        op = str(uuid.uuid4())

        async def first_writer():
            async with maker() as s:
                s.add(LLMUsageLog(user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0,
                                  operation_id=op, attempt_index=1, usage_status="known", cost_status="estimated"))
                await s.flush()
                await asyncio.sleep(0.5)  # keep the row uncommitted so the second writer races
                await s.commit()

        async def second_writer():
            async with maker() as s:
                await asyncio.sleep(0.1)  # start after the first flush
                row = await record_usage(s, user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0,
                                         operation_id=op, attempt_index=1, usage_status="known", cost_status="estimated")
                await s.commit()
                return row

        _, second = await asyncio.gather(first_writer(), second_writer())
        assert second is not None
        async with maker() as s:
            n = (await s.execute(select(func.count(LLMUsageLog.id)))).scalar_one()
        assert n == 1
    finally:
        await engine.dispose()
        subprocess.run([str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"drop database if exists {dbname} with (force)"],
                       env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# U21 timeout attempt is traceable
@pytest.mark.asyncio
async def test_U21_timeout_attempt_recorded(env):
    uid = await _user(env)
    class _Slow:
        async def create(self, **kw):
            await asyncio.sleep(10)
    client = SimpleNamespace(chat=SimpleNamespace(completions=_Slow()))
    st = _settings_obj(10)
    st.llm_request_timeout_s = 0.1
    st.llm_total_budget_s = 0.2
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", st), patch.object(Orchestrator, "_get_client", lambda self: client):
        with pytest.raises((asyncio.TimeoutError, TimeoutError)):
            await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    rows = await _rows(env)
    assert len(rows) == 1
    assert rows[0].outcome == "timeout"
    assert rows[0].usage_status == "unknown" and rows[0].cost_status == "unknown"
    assert rows[0].tokens_in == 0 and float(rows[0].cost_usd) == 0


# U22 non-retryable failure is traceable
@pytest.mark.asyncio
async def test_U22_non_retryable_failure_recorded(env):
    uid = await _user(env)
    err = RuntimeError("bad request")
    err.status_code = 400
    client, comp = _client([err])
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", _settings_obj(10)), patch.object(Orchestrator, "_get_client", lambda self: client):
        with pytest.raises(RuntimeError):
            await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    rows = await _rows(env)
    assert [(r.attempt_index, r.outcome) for r in rows] == [(1, "non_retryable_failure")]
    assert comp.calls == 1


# U23 malformed provider response is traceable
@pytest.mark.asyncio
async def test_U23_malformed_response_recorded(env):
    uid = await _user(env)
    client, comp = _client([SimpleNamespace()])  # no choices attribute
    with patch("backend.database.async_session", env), patch("backend.ai.orchestrator.settings", _settings_obj(10)), patch.object(Orchestrator, "_get_client", lambda self: client):
        with pytest.raises(AttributeError):
            await Orchestrator().call_llm("mentor_chat", "p", uuid.UUID(uid))
    rows = await _rows(env)
    assert [(r.attempt_index, r.outcome) for r in rows] == [(1, "malformed")]
    assert comp.calls == 1


# U24 unrelated IntegrityError is not reported as a duplicate
@pytest.mark.asyncio
async def test_U24_unrelated_integrity_error_is_not_a_duplicate():
    from sqlalchemy.exc import IntegrityError
    class _Res:
        def scalar_one_or_none(self):
            return None
    class _BoomSession:
        async def execute(self, stmt):
            return _Res()
        def add(self, row):
            pass
        async def flush(self):
            raise IntegrityError("stmt", {}, Exception("other constraint"))
    with pytest.raises(IntegrityError):
        await record_usage(_BoomSession(), user_id="u", feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0,
                           operation_id="11111111-1111-4111-8111-111111111111", attempt_index=1)
