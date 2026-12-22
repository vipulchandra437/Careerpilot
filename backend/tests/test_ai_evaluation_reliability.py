"""Stage 3 Batch 3E: E17-E20 runtime reliability/accounting (mocked provider boundary).

Covers actual backend orchestrator behavior (no app-level retry loop; daily call-count limit;
cost estimation) and frontend voice LLM fallback behavior.
"""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.llm_usage import LLMUsageLog
from backend.models.user import User  # noqa: F401


def _usage_resp(tokens_in=100, tokens_out=50, content="ok"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=tokens_in, completion_tokens=tokens_out),
    )


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


async def _make_user(db):
    u = User(id=str(uuid.uuid4()), email=f"r-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    db.add(u)
    await db.commit()
    return u


class _FakeCompletions:
    def __init__(self, effects):
        self.effects = list(effects)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        effect = self.effects.pop(0)
        if isinstance(effect, Exception):
            raise effect
        if callable(effect):
            return effect(**kwargs)
        return effect


def _fake_client(effects):
    comp = _FakeCompletions(effects)
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    return client, comp


def _patch_settings(st):
    st.llm_daily_call_limit = 999
    st.openrouter_api_key = "test"
    st.llm_pricing = {"openai/gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60}}
    st.openrouter_site_url = "http://localhost"
    st.openrouter_app_name = "test"
    st.llm_connect_timeout_s = 5.0
    st.llm_request_timeout_s = 20.0
    st.llm_total_budget_s = 35.0
    st.llm_max_provider_attempts = 2
    st.llm_retry_after_max_s = 60.0


@pytest.mark.asyncio
async def test_E17A_successful_first_request_records_usage_fields():
    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp(120, 30, "hello")])
    orch._get_client = lambda: client
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        resp = await orch.call_llm("gap_analysis", "prompt", uuid.uuid4())
    assert resp.content == "hello"
    assert resp.tokens_in == 120
    assert resp.tokens_out == 30
    assert resp.cost_usd == round((120/1_000_000)*0.15 + (30/1_000_000)*0.60, 6)
    assert comp.calls == 1
    await engine.dispose()


@pytest.mark.asyncio
async def test_E17B_E17C_E17E_timeout_and_repeated_timeout_no_app_retry_loop():
    # Batch 4A: bounded app-level retry is owned by orchestrator (max 2 attempts for transient errors).
    for exc in [TimeoutError("connection timeout"), TimeoutError("read timeout")]:
        orch = Orchestrator()
        client, comp = _fake_client([exc, exc, exc])
        orch._get_client = lambda: client
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
            _patch_settings(st)
            st.llm_max_provider_attempts = 2
            with pytest.raises(TimeoutError):
                await orch.call_llm("mentor_chat", "prompt", uuid.uuid4())
        assert comp.calls == 2  # bounded: exactly max attempts, no loop
        await engine.dispose()


@pytest.mark.asyncio
async def test_E17F_G_H_I_J_provider_errors_propagate_no_retry():
    # Batch 4A: transient 500/503/429 retry (bounded); 400/401/402 do not retry.
    transient = [500, 503, 429]
    for status in transient:
        err = Exception(f"HTTP {status}")
        setattr(err, "status_code", status)
        orch = Orchestrator()
        client, comp = _fake_client([err, err, err])
        orch._get_client = lambda: client
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
            _patch_settings(st)
            st.llm_max_provider_attempts = 2
            st.llm_total_budget_s = 35.0
            with pytest.raises(Exception):
                await orch.call_llm("roadmap", "prompt", uuid.uuid4())
        assert comp.calls == 2
        await engine.dispose()

    for status in [400, 401, 402]:
        err = Exception(f"HTTP {status}")
        setattr(err, "status_code", status)
        orch = Orchestrator()
        client, comp = _fake_client([err, err, err])
        orch._get_client = lambda: client
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
            _patch_settings(st)
            st.llm_max_provider_attempts = 2
            with pytest.raises(Exception):
                await orch.call_llm("roadmap", "prompt", uuid.uuid4())
        assert comp.calls == 1
        await engine.dispose()


@pytest.mark.asyncio
async def test_E17K_L_empty_and_malformed_provider_response_handling():
    # empty content
    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp(10, 0, "")])
    orch._get_client = lambda: client
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        resp = await orch.call_llm("gap_analysis", "prompt", uuid.uuid4())
    assert resp.content == ""  # actual behavior: empty content returned; callers/fallbacks decide
    assert comp.calls == 1
    await engine.dispose()

    # malformed shape
    orch2 = Orchestrator()
    bad = SimpleNamespace(choices=[], usage=None)
    client2, comp2 = _fake_client([bad])
    orch2._get_client = lambda: client2
    engine2 = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine2.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker2 = async_sessionmaker(engine2, expire_on_commit=False)
    with patch("backend.database.async_session", maker2), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        with pytest.raises(Exception):
            await orch2.call_llm("gap_analysis", "prompt", uuid.uuid4())
    assert comp2.calls == 1
    await engine2.dispose()


@pytest.mark.asyncio
async def test_E19_daily_usage_limit_enforced_before_provider_call():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        user = await _make_user(session)
        other = await _make_user(session)
        # at limit
        for _ in range(2):
            session.add(LLMUsageLog(user_id=user.id, feature="gap_analysis", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        await session.commit()

    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp(), _usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        st.llm_daily_call_limit = 2
        st.llm_pricing = {}
        with pytest.raises(Exception) as e:
            await orch.call_llm("gap_analysis", "prompt", uuid.UUID(user.id))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 0  # provider not called

    # other user unaffected
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        st.llm_daily_call_limit = 2
        resp = await orch.call_llm("gap_analysis", "prompt", uuid.UUID(other.id))
    assert resp.content == "ok"
    assert comp.calls == 1

    # below limit allows call
    async with maker() as session:
        user2 = await _make_user(session)
        session.add(LLMUsageLog(user_id=user2.id, feature="gap_analysis", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        await session.commit()
        user2_id = user2.id
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        st.llm_daily_call_limit = 2
        resp2 = await orch.call_llm("gap_analysis", "prompt", uuid.UUID(user2_id))
    assert resp2.content == "ok"
    await engine.dispose()


@pytest.mark.asyncio
async def test_E19G_daily_reset_boundary_uses_utc_day():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        user = await _make_user(session)
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        # previous-day usage should not count
        session.add(LLMUsageLog(user_id=user.id, feature="gap_analysis", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=yesterday))
        session.add(LLMUsageLog(user_id=user.id, feature="gap_analysis", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=yesterday))
        await session.commit()
        uid = user.id
    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        st.llm_daily_call_limit = 2
        resp = await orch.call_llm("gap_analysis", "prompt", uuid.UUID(uid))
    assert resp.content == "ok"
    assert comp.calls == 1
    await engine.dispose()


def test_E20_cost_calculation_controlled_pricing_and_edge_cases():
    orch = Orchestrator()
    with patch("backend.ai.orchestrator.settings") as st:
        st.llm_pricing = {"m": {"input_per_1m": 1.0, "output_per_1m": 2.0}}
        # instructed example
        assert orch._estimate_cost_usd("m", 1000, 500) == 0.002
        # zero
        assert orch._estimate_cost_usd("m", 0, 0) == 0.0
        # input only / output only
        assert orch._estimate_cost_usd("m", 1000, 0) == 0.001
        assert orch._estimate_cost_usd("m", 0, 1000) == 0.002
        # large
        assert orch._estimate_cost_usd("m", 1_000_000, 1_000_000) == 3.0
        # unknown model => 0.0 (no guess)
        assert orch._estimate_cost_usd("unknown", 1000, 500) == 0.0


@pytest.mark.asyncio
async def test_E20_orchestrator_returns_token_usage_and_cost_no_fabrication():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    orch = Orchestrator()
    # missing usage metadata
    resp_obj = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))], usage=None)
    client, comp = _fake_client([resp_obj])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _patch_settings(st)
        resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.tokens_in == 0 and resp.tokens_out == 0 and resp.cost_usd == 0.0
    assert comp.calls == 1
    await engine.dispose()
