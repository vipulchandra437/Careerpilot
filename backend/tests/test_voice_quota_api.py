"""Batch 4C: cross-runtime voice quota admission and usage recording (RB-08/RB-09).

Real FastAPI app + real JWT signup; provider boundary mocked (no network, no paid calls).
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from backend import cache
from backend.ai.orchestrator import Orchestrator
from backend.database import Base, async_session, engine
from backend.main import app
from backend.tests.test_ai_quota_concurrency import _fake_client


@pytest.fixture(autouse=True)
def _schema():
    import asyncio
    async def create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(create())
    cache.clear()
    yield


def _client(ip: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(c: AsyncClient) -> tuple[dict, str]:
    email = f"v-{uuid.uuid4().hex[:10]}@example.com"
    r = await c.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, email


async def _uid(email: str) -> str:
    async with async_session() as db:
        return (await db.execute(text("select id from users where email=:e"), {"e": email})).scalar_one()


def _settings(limit: int):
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


def _ai(limit: int):
    class _Ctx:
        def __enter__(self):
            self._p = patch("backend.ai.orchestrator.settings", _settings(limit))
            self._p.start()

        def __exit__(self, *exc):
            self._p.stop()
    return _Ctx()


async def _quota(uid: str) -> int:
    async with async_session() as db:
        v = (await db.execute(text("select request_count from llm_daily_usage where user_id=:u"), {"u": uid})).scalar_one_or_none()
        return int(v) if v is not None else 0


async def _usage_rows(uid: str) -> int:
    async with async_session() as db:
        return (await db.execute(text("select count(*) from llm_usage_log where user_id=:u"), {"u": uid})).scalar_one()


@pytest.mark.asyncio
async def test_V01_admit_requires_auth():
    async with _client("10.91.0.1") as c:
        r = await c.post("/api/ai/quota/admit")
    assert r.status_code in (401, 403)


@pytest.mark.asyncio
async def test_V02_admit_consumes_one_shared_slot():
    async with _client("10.91.0.2") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        with _ai(5):
            r = await c.post("/api/ai/quota/admit", headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["admitted"] is True and body["remaining"] == 4
        uuid.UUID(body["operation_id"])
        assert await _quota(uid) == 1


@pytest.mark.asyncio
async def test_V03_admit_at_limit_returns_429():
    async with _client("10.91.0.3") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        with _ai(1):
            assert (await c.post("/api/ai/quota/admit", headers=headers)).status_code == 200
            r = await c.post("/api/ai/quota/admit", headers=headers)
        assert r.status_code == 429
        assert "daily" in r.json()["detail"].lower()
        assert await _quota(uid) == 1


@pytest.mark.asyncio
async def test_V04_record_computes_cost_server_side():
    async with _client("10.91.0.4") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = str(uuid.uuid4())
        r = await c.post("/api/ai/usage/record", json={"operation_id": op, "provider": "groq", "model": "openai/gpt-4o-mini", "tokens_in": 1000, "tokens_out": 500}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["cost_status"] == "estimated"
        assert abs(body["cost_usd"] - 0.00045) < 1e-9  # 1000/1M*0.15 + 500/1M*0.60
        async with async_session() as db:
            row = (await db.execute(text("select operation_id, tokens_in, cost_usd, usage_status, cost_status from llm_usage_log where user_id=:u"), {"u": uid})).one()
        assert row[0] == op and row[1] == 1000 and abs(float(row[2]) - 0.00045) < 1e-9
        assert row[3] == "known" and row[4] == "estimated"


@pytest.mark.asyncio
async def test_V05_record_unknown_model_is_unknown_cost():
    async with _client("10.91.0.5") as c:
        headers, _ = await _signup(c)
        r = await c.post("/api/ai/usage/record", json={"operation_id": str(uuid.uuid4()), "provider": "gemini", "model": "gemini-2.5-flash-lite", "tokens_in": 10, "tokens_out": 5}, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["cost_status"] == "unknown"
        assert r.json()["cost_usd"] == 0


@pytest.mark.asyncio
async def test_V06_record_replay_is_idempotent():
    async with _client("10.91.0.6") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = str(uuid.uuid4())
        payload = {"operation_id": op, "provider": "groq", "model": "openai/gpt-4o-mini", "tokens_in": 10, "tokens_out": 5}
        assert (await c.post("/api/ai/usage/record", json=payload, headers=headers)).status_code == 200
        assert (await c.post("/api/ai/usage/record", json=payload, headers=headers)).status_code == 200
        assert await _usage_rows(uid) == 1


@pytest.mark.asyncio
async def test_V07_record_operation_ownership():
    async with _client("10.91.0.7") as c:
        h_a, _ = await _signup(c)
        h_b, _ = await _signup(c)
        op = str(uuid.uuid4())
        payload = {"operation_id": op, "provider": "groq", "model": "openai/gpt-4o-mini", "tokens_in": 1, "tokens_out": 1}
        assert (await c.post("/api/ai/usage/record", json=payload, headers=h_a)).status_code == 200
        r = await c.post("/api/ai/usage/record", json=payload, headers=h_b)
        assert r.status_code == 409


@pytest.mark.asyncio
async def test_V08_voice_and_backend_share_the_same_limit():
    client, comp = _fake_client()
    async with _client("10.91.0.8") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        conv = (await c.post("/api/mentor/conversations", headers=headers)).json()["conversation"]
        with _ai(2), patch.object(Orchestrator, "_get_client", lambda self: client):
            assert (await c.post("/api/ai/quota/admit", headers=headers)).status_code == 200
            assert (await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "hi"}, headers=headers)).status_code == 200
            r = await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "again"}, headers=headers)
        assert r.status_code == 429
        assert comp.calls == 1
        assert await _quota(uid) == 2


@pytest.mark.asyncio
async def test_V09_record_unknown_usage_status():
    async with _client("10.91.0.9") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        r = await c.post("/api/ai/usage/record", json={"operation_id": str(uuid.uuid4()), "provider": "groq", "model": "openai/gpt-4o-mini", "tokens_in": 0, "tokens_out": 0, "usage_status": "unknown"}, headers=headers)
        assert r.status_code == 200
        assert r.json()["cost_status"] == "unknown"
        async with async_session() as db:
            row = (await db.execute(text("select usage_status, cost_status from llm_usage_log where user_id=:u"), {"u": uid})).one()
        assert row[0] == "unknown" and row[1] == "unknown"
