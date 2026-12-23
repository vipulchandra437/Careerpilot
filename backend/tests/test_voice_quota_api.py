"""Batch 4C closure: cross-runtime voice quota admission and usage trust boundary.

A7/A8: the operation id must be a durable admission, bound to user/purpose/UTC day,
and only the trusted server runtime (JWT + internal secret) may record usage.

Real FastAPI app + real JWT signup; provider boundary mocked (no network, no paid calls).
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from backend import cache
from backend.ai.orchestrator import Orchestrator
from backend.api.ai_usage import get_settings as ai_usage_get_settings
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.llm_usage import LLMOperationAdmission
from backend.tests.test_ai_quota_concurrency import _fake_client

SECRET = "test-internal-secret"


@pytest.fixture(autouse=True)
def _schema():
    import asyncio as _asyncio
    async def create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    _asyncio.run(create())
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


class _Ctx:
    def __init__(self, *patches):
        self._patches = patches

    def __enter__(self):
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self._patches):
            p.stop()


def _ai(limit: int, client=None):
    patches = [patch("backend.ai.orchestrator.settings", _settings(limit))]
    if client is not None:
        patches.append(patch.object(Orchestrator, "_get_client", lambda self: client))
    return _Ctx(*patches)


class _InternalCtx:
    def __init__(self, secret: str):
        self.secret = secret

    def __enter__(self):
        self._p1 = patch.object(ai_usage_get_settings(), "internal_api_secret", self.secret)
        self._p2 = patch("backend.ai.orchestrator.settings", _settings(200))
        self._p1.start()
        self._p2.start()

    def __exit__(self, *exc):
        self._p2.stop()
        self._p1.stop()


def _internal(secret: str = SECRET) -> _InternalCtx:
    return _InternalCtx(secret)


def _auth_headers(headers: dict, internal: bool = True) -> dict:
    return {**headers, **({"X-Internal-Auth": SECRET} if internal else {})}


async def _admit(c: AsyncClient, headers: dict, limit: int = 5) -> str:
    with _ai(limit):
        r = await c.post("/api/ai/quota/admit", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["operation_id"]


async def _quota(uid: str) -> int:
    async with async_session() as db:
        v = (await db.execute(text("select request_count from llm_daily_usage where user_id=:u"), {"u": uid})).scalar_one_or_none()
        return int(v) if v is not None else 0


async def _usage(uid: str) -> list[tuple]:
    async with async_session() as db:
        return (await db.execute(text("select id, operation_id, tokens_in, tokens_out, cost_usd, usage_status, cost_status, provider from llm_usage_log where user_id=:u order by created_at"), {"u": uid})).all()


def _payload(op: str, **over) -> dict:
    p = {"operation_id": op, "provider": "groq", "model": "openai/gpt-4o-mini", "tokens_in": 1000, "tokens_out": 500}
    p.update(over)
    return p


# ---------------- admission ----------------

@pytest.mark.asyncio
async def test_A01_admit_requires_auth():
    async with _client("10.92.0.1") as c:
        r = await c.post("/api/ai/quota/admit")
    assert r.status_code in (401, 403)


@pytest.mark.asyncio
async def test_A02_admission_is_a_durable_row_bound_to_user_and_day():
    async with _client("10.92.0.2") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        async with async_session() as db:
            adm = (await db.execute(text("select user_id, purpose, usage_date, consumed_at from llm_operation_admissions where id=:i"), {"i": op})).one()
        assert adm[0] == uid
        assert adm[1] == "voice_interview"
        assert str(adm[2]) == datetime.now(timezone.utc).date().isoformat()
        assert adm[3] is None
        assert await _quota(uid) == 1


@pytest.mark.asyncio
async def test_A03_admit_at_limit_returns_429():
    async with _client("10.92.0.3") as c:
        headers, email = await _signup(c)
        await _admit(c, headers, limit=1)
        with _ai(1):
            r = await c.post("/api/ai/quota/admit", headers=headers)
        assert r.status_code == 429
        assert await _quota(await _uid(email)) == 1


# ---------------- trust boundary ----------------

@pytest.mark.asyncio
async def test_A04_record_without_internal_auth_is_rejected():
    async with _client("10.92.0.4") as c:
        headers, _ = await _signup(c)
        op = await _admit(c, headers)
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers, internal=False))
        assert r.status_code == 403


@pytest.mark.asyncio
async def test_A05_record_unknown_operation_is_rejected():
    async with _client("10.92.0.5") as c:
        headers, _ = await _signup(c)
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(str(uuid.uuid4())), headers=_auth_headers(headers))
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_A06_record_cross_user_is_rejected():
    async with _client("10.92.0.6") as c:
        h_a, _ = await _signup(c)
        h_b, _ = await _signup(c)
        op = await _admit(c, h_a)
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(h_b))
        assert r.status_code == 403


@pytest.mark.asyncio
async def test_A07_record_success_stores_server_computed_cost():
    async with _client("10.92.0.7") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        assert r.status_code == 200, r.text
        rows = await _usage(uid)
        assert len(rows) == 1
        assert rows[0][1] == op and rows[0][2] == 1000 and rows[0][3] == 500
        assert abs(float(rows[0][4]) - 0.00045) < 1e-9
        assert rows[0][5] == "known" and rows[0][6] == "estimated" and rows[0][7] == "groq"
        # response reflects the stored record
        assert abs(r.json()["cost_usd"] - float(rows[0][4])) < 1e-12
        async with async_session() as db:
            assert (await db.execute(text("select consumed_at from llm_operation_admissions where id=:i"), {"i": op})).scalar_one() is not None


@pytest.mark.asyncio
async def test_A08_exact_replay_is_idempotent():
    async with _client("10.92.0.8") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        with _internal():
            r1 = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
            r2 = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json() == r2.json()
        assert len(await _usage(uid)) == 1


@pytest.mark.asyncio
async def test_A09_conflicting_replay_is_rejected():
    async with _client("10.92.0.9") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        with _internal():
            assert (await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))).status_code == 200
            r = await c.post("/api/ai/usage/record", json=_payload(op, tokens_in=999999), headers=_auth_headers(headers))
        assert r.status_code == 409
        rows = await _usage(uid)
        assert len(rows) == 1 and rows[0][2] == 1000  # stored record unchanged


@pytest.mark.asyncio
async def test_A10_admission_from_previous_utc_day_is_rejected():
    async with _client("10.92.1.1") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = str(uuid.uuid4())
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        async with async_session() as db:
            db.add(LLMOperationAdmission(id=op, user_id=uid, purpose="voice_interview", usage_date=yesterday, created_at=datetime.now(timezone.utc)))
            await db.commit()
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        assert r.status_code == 409


@pytest.mark.asyncio
async def test_A11_admission_purpose_mismatch_is_rejected():
    async with _client("10.92.1.2") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = str(uuid.uuid4())
        async with async_session() as db:
            db.add(LLMOperationAdmission(id=op, user_id=uid, purpose="other_purpose", usage_date=datetime.now(timezone.utc).date(), created_at=datetime.now(timezone.utc)))
            await db.commit()
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        assert r.status_code == 409


@pytest.mark.asyncio
async def test_A12_concurrent_duplicate_finalization():
    async with _client("10.92.1.3") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        with _internal():
            results = await asyncio.gather(*[
                c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers)) for _ in range(2)
            ])
        assert [r.status_code for r in results] == [200, 200]
        assert len(await _usage(uid)) == 1


@pytest.mark.asyncio
async def test_A13_invalid_token_values_are_rejected():
    async with _client("10.92.1.4") as c:
        headers, _ = await _signup(c)
        op = await _admit(c, headers)
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op, tokens_in=-1), headers=_auth_headers(headers))
        assert r.status_code == 422


@pytest.mark.asyncio
async def test_A14_unknown_model_and_unknown_usage_status():
    async with _client("10.92.1.5") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op1 = await _admit(c, headers)
        op2 = await _admit(c, headers)
        with _internal():
            r1 = await c.post("/api/ai/usage/record", json=_payload(op1, model="gemini-2.5-flash-lite"), headers=_auth_headers(headers))
            r2 = await c.post("/api/ai/usage/record", json=_payload(op2, usage_status="unknown"), headers=_auth_headers(headers))
        assert r1.status_code == 200 and r1.json()["cost_status"] == "unknown"
        assert r2.status_code == 200 and r2.json()["cost_status"] == "unknown"
        rows = await _usage(uid)
        assert len(rows) == 2 and all(x[6] == "unknown" for x in rows)


@pytest.mark.asyncio
async def test_A15_voice_and_backend_share_the_same_limit():
    client, comp = _fake_client()
    async with _client("10.92.1.6") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        conv = (await c.post("/api/mentor/conversations", headers=headers)).json()["conversation"]
        with _ai(2, client):
            assert (await c.post("/api/ai/quota/admit", headers=headers)).status_code == 200
            assert (await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "hi"}, headers=headers)).status_code == 200
            r = await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "again"}, headers=headers)
        assert r.status_code == 429
        assert comp.calls == 1
        assert await _quota(uid) == 2

@pytest.mark.asyncio
async def test_A16_record_persistence_failure_is_recoverable():
    async with _client("10.92.1.7") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        op = await _admit(c, headers)
        with _internal(), patch("backend.api.ai_usage.record_usage", side_effect=RuntimeError("db down")):
            with pytest.raises(RuntimeError):
                await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        async with async_session() as db:
            consumed = (await db.execute(text("select consumed_at from llm_operation_admissions where id=:i"), {"i": op})).scalar_one()
        assert consumed is None  # transaction rolled back: the admission was not burned
        with _internal():
            r = await c.post("/api/ai/usage/record", json=_payload(op), headers=_auth_headers(headers))
        assert r.status_code == 200, r.text
        assert len(await _usage(uid)) == 1
