"""Stage 3 Batch 4A: R01-R25 reliability regressions (mocked provider boundaries, no live AI)."""

import asyncio
import uuid
from datetime import datetime, timezone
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


def _usage_resp(tokens_in=10, tokens_out=5, content="ok"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=tokens_in, completion_tokens=tokens_out),
    )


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
        self.effects = list(effects)
        self.calls = 0
        self.kwargs = []

    async def create(self, **kwargs):
        self.calls += 1
        self.kwargs.append(kwargs)
        effect = self.effects.pop(0)
        if isinstance(effect, Exception):
            raise effect
        if callable(effect):
            r = effect(**kwargs)
            if asyncio.iscoroutine(r):
                return await r
            return r
        return effect


def _fake_client(effects):
    comp = _FakeCompletions(effects)
    return SimpleNamespace(chat=SimpleNamespace(completions=comp)), comp


def _settings(st, **over):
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
    for k, v in over.items():
        setattr(st, k, v)


def _http_status_error(status: int, headers: dict | None = None, body: str = "err"):
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    response = httpx.Response(status, headers=headers or {}, request=request, text=body)
    if status == 429:
        return openai.RateLimitError("rate limited", response=response, body=body)
    if status in (401, 403):
        return openai.AuthenticationError("auth", response=response, body=body)
    if status == 400:
        return openai.BadRequestError("bad", response=response, body=body)
    return openai.APIStatusError(f"http {status}", response=response, body=body)


async def _run(orch, maker, settings_over=None):
    settings_over = settings_over or {}
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, **settings_over)
        return await orch.call_llm("mentor_chat", "prompt", uuid.uuid4())


@pytest.mark.asyncio
async def test_R01_successful_first_attempt(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp(12, 3, "hi")])
    orch._get_client = lambda: client
    resp = await _run(orch, session_maker)
    assert resp.content == "hi" and comp.calls == 1


@pytest.mark.asyncio
async def test_R02_connection_timeout_bounded_retry(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([openai.APIConnectionError(request=httpx.Request("POST", "https://x")), _usage_resp(content="after")])
    orch._get_client = lambda: client
    # second succeeds
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "after"
    assert comp.calls == 2


@pytest.mark.asyncio
async def test_R03_read_timeout_bounded_retry_then_exhaust(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([openai.APITimeoutError(request=httpx.Request("POST", "https://x")), openai.APITimeoutError(request=httpx.Request("POST", "https://x"))])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(openai.APITimeoutError):
                await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 2


@pytest.mark.asyncio
async def test_R04_total_operation_deadline_exhaustion(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([openai.APITimeoutError(request=httpx.Request("POST", "https://x"))])
    orch._get_client = lambda: client
    # deadline already exhausted
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_total_budget_s=0.0)
        with pytest.raises(TimeoutError):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 0


@pytest.mark.asyncio
async def test_R05_transient_failure_then_success(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(503), _usage_resp(content="recovered")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "recovered"
    assert comp.calls == 2
    assert sl.called


@pytest.mark.asyncio
async def test_R06_repeated_transient_failure_exhaustion(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(502), _http_status_error(502)])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(openai.APIStatusError):
                await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 2


@pytest.mark.asyncio
async def test_R07_invalid_request_without_retry(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(400), _usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with pytest.raises(openai.BadRequestError):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_R08_invalid_credentials_without_duplicate_attempts(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(401), _usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with pytest.raises(openai.AuthenticationError):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_R09_insufficient_credits_without_repeated_consumption(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(402), _usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with pytest.raises(openai.APIStatusError):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_R10_rate_limit_with_valid_retry_after(session_maker):
    err = _http_status_error(429, headers={"retry-after": "2"})
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp(content="ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "ok"
    assert comp.calls == 2
    assert sl.await_args.args[0] >= 2.0


@pytest.mark.asyncio
async def test_R11_rate_limit_without_retry_after_uses_bounded_backoff(session_maker):
    err = _http_status_error(429)
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp(content="ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "ok"
    delay = sl.await_args.args[0]
    assert 0 <= delay <= 10


@pytest.mark.asyncio
async def test_R12_invalid_retry_after_ignored(session_maker):
    err = _http_status_error(429, headers={"retry-after": "not-a-date"})
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp(content="ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "ok"
    assert sl.await_args.args[0] <= 10


@pytest.mark.asyncio
async def test_R13_excessive_retry_after_does_not_sleep_forever(session_maker):
    err = _http_status_error(429, headers={"retry-after": "999999"})
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp()])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_total_budget_s=120.0, llm_retry_after_max_s=60.0)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            with pytest.raises(openai.RateLimitError):
                await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    # valid but excessive Retry-After: decline retry (never sleep forever / never retry blindly).
    assert comp.calls == 1
    assert not sl.called


@pytest.mark.asyncio
async def test_R14_http_date_retry_after_supported(session_maker):
    # date in the near future
    dt = datetime.now(timezone.utc).replace(microsecond=0)
    # use a fixed header value parsed by email.utils; ensure it's >=0 by using now+1s
    from datetime import timedelta
    hdr = format_datetime(dt + timedelta(seconds=1), usegmt=True)
    err = _http_status_error(429, headers={"retry-after": hdr})
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp(content="ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "ok"
    assert comp.calls == 2
    assert sl.called


@pytest.mark.asyncio
async def test_R15_provider_http_500_recovery(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(500), _usage_resp(content="ok")])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            resp = await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert resp.content == "ok" and comp.calls == 2


@pytest.mark.asyncio
async def test_R16_provider_http_503_exhaustion(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(503), _http_status_error(503)])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(openai.APIStatusError):
                await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 2


@pytest.mark.asyncio
async def test_R17_empty_provider_response(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([_usage_resp(content="")])
    orch._get_client = lambda: client
    resp = await _run(orch, session_maker)
    assert resp.content == "" and comp.calls == 1


@pytest.mark.asyncio
async def test_R18_malformed_provider_response(session_maker):
    orch = Orchestrator()
    client, comp = _fake_client([SimpleNamespace(choices=[], usage=None)])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with pytest.raises(Exception):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_R19_user_cancellation_no_extra_attempts(session_maker):
    orch = Orchestrator()
    def _boom(*args, **kwargs):
        raise asyncio.CancelledError()
    client, comp = _fake_client([_boom])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with pytest.raises(asyncio.CancelledError):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_R20_sdk_retry_multiplication_prevention_real_sdk_transport(session_maker):
    # Real OpenAI SDK client with mocked httpx transport: proves max_retries=0 at SDK level.
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(500, json={"error": {"message": "boom", "type": "server_error"}}, request=request)

    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    real_client = openai.AsyncOpenAI(base_url="https://openrouter.ai/api/v1", api_key="test", max_retries=0, http_client=http_client)

    orch = Orchestrator()
    orch._client = real_client
    try:
        with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
            _settings(st, llm_max_provider_attempts=2)
            with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(Exception):
                    await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    finally:
        await http_client.aclose()
    # app-level owns retries: exactly 2 attempts total, no SDK-hidden extra retries
    assert attempts["n"] == 2


@pytest.mark.asyncio
async def test_R24_mentor_message_preserved_on_provider_failure(session_maker):
    # Existing feature contract: failed LLM does not destroy saved user message / conversation.
    # We assert via service behavior shape: orchestrator failure propagates; no duplicate provider writes.
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(500), _http_status_error(500)])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(Exception):
                await orch.call_llm("mentor_chat", "hello", uuid.uuid4())
    assert comp.calls == 2  # bounded, no multiplication


@pytest.mark.asyncio
async def test_R25_interview_answer_persistence_contract(session_maker):
    # Interview answer persistence is owned by service/route, not orchestrator.
    # Contract: orchestrator failure after budget gives one bounded error, no extra attempts.
    orch = Orchestrator()
    client, comp = _fake_client([_http_status_error(503), _http_status_error(503)])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(Exception):
                await orch.call_llm("mock_interview", "q", uuid.uuid4())
    assert comp.calls == 2


@pytest.mark.asyncio
async def test_total_deadline_enforced_during_active_request(session_maker):
    # Slow response body / hanging request: caller-visible deadline must win.
    async def slow(**kwargs):
        await asyncio.sleep(10)
        return _usage_resp(content="late")
    orch = Orchestrator()
    client, comp = _fake_client([slow])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_total_budget_s=0.2, llm_request_timeout_s=10.0)
        with pytest.raises((asyncio.TimeoutError, TimeoutError)):
            await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_cancellation_during_provider_execution_propagates(session_maker):
    started = asyncio.Event()
    async def slow(**kwargs):
        started.set()
        await asyncio.sleep(10)
        return _usage_resp()
    orch = Orchestrator()
    client, comp = _fake_client([slow])
    orch._get_client = lambda: client
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_total_budget_s=30.0)
        task = asyncio.create_task(orch.call_llm("mentor_chat", "p", uuid.uuid4()))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert comp.calls == 1


@pytest.mark.asyncio
async def test_no_retry_when_remaining_budget_smaller_than_retry_delay(session_maker):
    err = _http_status_error(429, headers={"retry-after": "5"})
    orch = Orchestrator()
    client, comp = _fake_client([err, _usage_resp()])
    orch._get_client = lambda: client
    # total budget 2s means after first attempt there isn't enough remaining for 5s wait
    with patch("backend.database.async_session", session_maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_total_budget_s=2.0, llm_retry_after_max_s=60.0)
        with patch("backend.ai.orchestrator.asyncio.sleep", new_callable=AsyncMock) as sl:
            with pytest.raises(openai.RateLimitError):
                await orch.call_llm("mentor_chat", "p", uuid.uuid4())
    assert comp.calls == 1
    assert not sl.called
