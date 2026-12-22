"""Batch 4A correction: Retry-After semantics (mocked provider boundary, no live AI)."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import openai
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.user import User  # noqa: F401


def _usage_resp(content="ok"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))

@pytest_asyncio.fixture
async def session_maker():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield maker
    await engine.dispose()

class _FakeCompletions:
    def __init__(self, effects):
        self.effects=list(effects)
        self.calls=0
    async def create(self, **kwargs):
        self.calls += 1
        e = self.effects.pop(0)
        if isinstance(e, Exception):
            raise e
        if callable(e):
            r = e(**kwargs)
            if asyncio.iscoroutine(r):
                return await r
            return r
        return e

def _fake_client(effects):
    comp = _FakeCompletions(effects)
    return SimpleNamespace(chat=SimpleNamespace(completions=comp)), comp

def _settings(st, **over):
    st.llm_daily_call_limit=999
    st.openrouter_api_key="test"
    st.llm_pricing={"openai/gpt-4o-mini":{"input_per_1m":0.15,"output_per_1m":0.60}}
    st.openrouter_site_url="http://localhost"
    st.openrouter_app_name="test"
    st.llm_connect_timeout_s=5.0
    st.llm_request_timeout_s=20.0
    st.llm_total_budget_s=120.0
    st.llm_max_provider_attempts=2
    st.llm_retry_after_max_s=60.0
    for k, v in over.items():
        setattr(st, k, v)

def _rate_limit(retry_after):
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    response = httpx.Response(429, headers={"retry-after": str(retry_after)}, request=request, text="rl")
    return openai.RateLimitError("rate limited", response=response, body="rl")

async def _run_case(session_maker, retry_after, *, total_budget=120.0, max_wait=60.0, now=None):
    orch = Orchestrator()
    client, comp = _fake_client([_rate_limit(retry_after), _usage_resp("after")])
    orch._get_client = lambda: client
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(float(s))
    now = [1000.0] if now is None else now

    def fake_mono():
        return now[0]
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st, \
            patch("backend.ai.orchestrator.asyncio.sleep", AsyncMock(side_effect=fake_sleep)), \
            patch("backend.ai.orchestrator.time.monotonic", side_effect=fake_mono):
        _settings(st, llm_total_budget_s=total_budget, llm_retry_after_max_s=max_wait)
        try:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
            return {"ok": True, "calls": comp.calls, "sleeps": sleeps, "resp": resp.content}
        except Exception as e:
            return {"ok": False, "calls": comp.calls, "sleeps": sleeps, "err": type(e).__name__}

@pytest.mark.asyncio
@pytest.mark.parametrize("seconds,expected_delay", [(0,0.0),(5,5.0),(10,10.0),(20,20.0),(34,34.0),(35,35.0),(60,60.0)])
async def test_retry_after_seconds_respected_exactly(session_maker, seconds, expected_delay):
    # budget large enough, max_wait allows
    r = await _run_case(session_maker, seconds, total_budget=120.0, max_wait=60.0)
    assert r["ok"] is True
    assert r["calls"] == 2
    assert r["sleeps"] == [expected_delay]

@pytest.mark.asyncio
async def test_retry_after_300_declined_when_exceeds_app_max_wait(session_maker):
    r = await _run_case(session_maker, 300, total_budget=400.0, max_wait=60.0)
    assert r["ok"] is False
    assert r["calls"] == 1
    assert r["sleeps"] == []

@pytest.mark.asyncio
async def test_retry_after_600_declined(session_maker):
    r = await _run_case(session_maker, 600, total_budget=1000.0, max_wait=60.0)
    assert r["ok"] is False
    assert r["calls"] == 1
    assert r["sleeps"] == []

@pytest.mark.asyncio
async def test_retry_after_exceeds_remaining_budget_declined(session_maker):
    # valid 20s but only 5s budget remains
    r = await _run_case(session_maker, 20, total_budget=5.0, max_wait=60.0)
    assert r["ok"] is False
    assert r["calls"] == 1
    assert r["sleeps"] == []

@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["bogus", "not-a-date", "1.2.3"])
async def test_retry_after_malformed_uses_bounded_backoff(session_maker, value):
    r = await _run_case(session_maker, value, total_budget=120.0, max_wait=60.0)
    assert r["ok"] is True
    assert r["calls"] == 2
    assert len(r["sleeps"]) == 1
    assert 0 <= r["sleeps"][0] <= 10

@pytest.mark.asyncio
async def test_retry_after_negative_treated_as_malformed(session_maker):
    r = await _run_case(session_maker, -5, total_budget=120.0, max_wait=60.0)
    assert r["ok"] is True
    assert r["calls"] == 2
    assert 0 <= r["sleeps"][0] <= 10

@pytest.mark.asyncio
async def test_retry_after_http_date_future_respected(session_maker):
    hdr = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=5), usegmt=True)
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(float(s))
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st, \
         patch("backend.ai.orchestrator.asyncio.sleep", AsyncMock(side_effect=fake_sleep)), \
         patch("backend.ai.orchestrator.time.monotonic", return_value=1000.0):
        _settings(st, llm_total_budget_s=120.0, llm_retry_after_max_s=60.0)
        orch = Orchestrator()
        client, comp = _fake_client([_rate_limit(hdr), _usage_resp("after")])
        orch._get_client = lambda: client
        resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "after"
    assert comp.calls == 2
    assert len(sleeps) == 1
    assert 3.0 <= sleeps[0] <= 6.0

@pytest.mark.asyncio
async def test_retry_after_http_date_past_treated_as_zero_delay(session_maker):
    hdr = format_datetime(datetime.now(timezone.utc) - timedelta(seconds=5), usegmt=True)
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(float(s))
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st, \
         patch("backend.ai.orchestrator.asyncio.sleep", AsyncMock(side_effect=fake_sleep)), \
         patch("backend.ai.orchestrator.time.monotonic", return_value=1000.0):
        _settings(st, llm_total_budget_s=120.0, llm_retry_after_max_s=60.0)
        orch = Orchestrator()
        client, comp = _fake_client([_rate_limit(hdr), _usage_resp("after")])
        orch._get_client = lambda: client
        resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "after"
    assert comp.calls == 2
    assert sleeps == [0.0]
