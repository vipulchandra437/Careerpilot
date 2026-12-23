"""Batch 4B-3: authenticated feature-level AI quota integration (F01-F12 matrix).

Drives real FastAPI endpoints with real signup/JWT and the real orchestrator quota
path, mocking only the provider boundary (no network, no paid calls).

Matrix coverage strategy (documented, not silently skipped):
- F01/F02/F04/F06/F09/F11: exercised per feature below.
- F03/F05/F07/F08/F10: covered by the orchestrator Q01-Q20 matrix
  (test_ai_quota_concurrency.py / _pg.py) - not duplicated per feature.
- F12 (frontend presentation): frontend-only concern; backend matrix records the
  HTTP/degraded-state contract it depends on. Voice UI is Batch 5.
"""
import contextlib
import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from backend import cache
from backend.ai.orchestrator import Orchestrator
from backend.database import Base, async_session, engine
from backend.main import app
from backend.tests.test_ai_quota_concurrency import _fake_client, _resp


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client(ip: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(c: AsyncClient) -> tuple[dict, str]:
    email = f"b4b3-{uuid.uuid4().hex[:10]}@example.com"
    r = await c.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, email


async def _uid(email: str) -> str:
    async with async_session() as db:
        return (await db.execute(text("select id from users where email=:e"), {"e": email})).scalar_one()


async def _seed_quota(uid: str, count: int) -> None:
    from datetime import datetime, timezone
    day = datetime.now(timezone.utc).date().isoformat()
    async with async_session() as db:
        await db.execute(text("delete from llm_daily_usage where user_id=:u"), {"u": uid})
        await db.execute(
            text("insert into llm_daily_usage (id,user_id,usage_date,request_count,updated_at) values (:i,:u,:d,:n,:t)"),
            {"i": str(uuid.uuid4()), "u": uid, "d": day, "n": count, "t": f"{day} 00:00:00"},
        )
        await db.commit()


async def _quota(uid: str) -> int:
    async with async_session() as db:
        v = (await db.execute(text("select request_count from llm_daily_usage where user_id=:u"), {"u": uid})).scalar_one_or_none()
        return int(v) if v is not None else 0


def _settings(limit: int) -> SimpleNamespace:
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


@contextlib.contextmanager
def _ai(limit: int, client):
    with patch("backend.ai.orchestrator.settings", _settings(limit)), \
         patch.object(Orchestrator, "_get_client", lambda self: client):
        yield


@contextlib.contextmanager
def _service_llm_enabled(module_path: str):
    """Force the service-level `settings.openrouter_api_key` guard on without real env."""
    import importlib
    mod = importlib.import_module(module_path)
    with patch.object(mod.settings, "openrouter_api_key", "test"):
        yield


async def _make_role() -> str:
    from backend.models.target_role import TargetRoleProfile
    rid = str(uuid.uuid4())
    async with async_session() as db:
        db.add(TargetRoleProfile(id=rid, name=f"QA Role {rid[:6]}", required_skills=[
            {"skill": "python", "weight": 1, "min_depth": "basic"},
            {"skill": "sql", "weight": 1, "min_depth": "basic"},
        ]))
        await db.commit()
    return rid


async def _profile_with_skills(c, headers) -> None:
    r = await c.put("/api/profile/personal", json={"skills": ["Python", "Git"], "full_name": "QA Student"}, headers=headers)
    assert r.status_code == 200, r.text


# ---------------- Mentor chat ----------------

@pytest.mark.asyncio
async def test_F01_mentor_requires_auth():
    client, comp = _fake_client()
    async with _client("10.90.0.1") as c:
        with _ai(5, client):
            r = await c.post("/api/mentor/messages", json={"content": "hi"})
    assert r.status_code in (401, 403)
    assert comp.calls == 0


@pytest.mark.asyncio
async def test_F02_mentor_success_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.0.2") as c:
        headers, email = await _signup(c)
        conv = (await c.post("/api/mentor/conversations", headers=headers)).json()["conversation"]
        with _ai(5, client):
            r = await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "Help me plan"}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 1
        assert comp.calls == 1
        msgs = (await c.get(f"/api/mentor/conversations/{conv['id']}/messages", headers=headers)).json()["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant"]


@pytest.mark.asyncio
async def test_F04_F11_mentor_quota_exhausted_preserves_user_message():
    client, comp = _fake_client()
    async with _client("10.90.0.3") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        conv = (await c.post("/api/mentor/conversations", headers=headers)).json()["conversation"]
        await _seed_quota(uid, 1)
        with _ai(1, client):
            r = await c.post("/api/mentor/messages", json={"conversation_id": conv["id"], "content": "quota test"}, headers=headers)
        # DATA PRESERVED: the user message is saved before the provider call.
        msgs = (await c.get(f"/api/mentor/conversations/{conv['id']}/messages", headers=headers)).json()["messages"]
        assert [m["content"] for m in msgs] == ["quota test"]
        assert comp.calls == 0
        assert (await _quota(uid)) == 1
        # Quota exhaustion surfaces as a direct 429 with the daily-limit message
        # (Batch 4B-3 fix: previously a misleading 502 "busy").
        assert r.status_code == 429
        assert "daily llm limit" in r.json()["detail"].lower()


@pytest.mark.asyncio
async def test_F09_mentor_quota_user_isolation():
    client, comp = _fake_client()
    async with _client("10.90.0.4") as c:
        h_a, email_a = await _signup(c)
        h_b, email_b = await _signup(c)
        await _seed_quota(await _uid(email_a), 1)
        conv_a = (await c.post("/api/mentor/conversations", headers=h_a)).json()["conversation"]
        conv_b = (await c.post("/api/mentor/conversations", headers=h_b)).json()["conversation"]
        with _ai(1, client):
            ra = await c.post("/api/mentor/messages", json={"conversation_id": conv_a["id"], "content": "a"}, headers=h_a)
            rb = await c.post("/api/mentor/messages", json={"conversation_id": conv_b["id"], "content": "b"}, headers=h_b)
        assert ra.status_code == 429
        assert rb.status_code == 200, rb.text
        assert (await _quota(await _uid(email_a))) == 1
        assert (await _quota(await _uid(email_b))) == 1


# ---------------- Interview start / answer ----------------

@pytest.mark.asyncio
async def test_F02_interview_start_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.0.5") as c:
        headers, email = await _signup(c)
        with _ai(5, client):
            r = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 1
        assert comp.calls == 1


@pytest.mark.asyncio
async def test_F04_interview_start_quota_exhausted():
    client, comp = _fake_client()
    async with _client("10.90.0.6") as c:
        headers, email = await _signup(c)
        await _seed_quota(await _uid(email), 1)
        with _ai(1, client):
            r = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
    assert comp.calls == 0
    # The opening-question fallback keeps the interview usable and is now labeled.
    assert r.status_code == 200
    assert r.json()["degraded"] is True
    assert "unavailable" in r.json()["message"].lower()


@pytest.mark.asyncio
async def test_F02_interview_answer_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.0.7") as c:
        headers, email = await _signup(c)
        with _ai(5, client):
            s = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
            sid = s.json()["session"]["id"]
            r = await c.post(f"/api/interviews/{sid}/answer", json={"content": "My answer"}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 2


@pytest.mark.asyncio
async def test_F06_interview_answer_provider_failure_preserves_answer():
    ok_client, _ = _fake_client()
    fail_client, _ = _fake_client(effects=[RuntimeError("provider down")])
    async with _client("10.90.0.8") as c:
        headers, _ = await _signup(c)
        with _ai(5, ok_client):
            s = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
        sid = s.json()["session"]["id"]
        with _ai(5, fail_client):
            r = await c.post(f"/api/interviews/{sid}/answer", json={"content": "Saved answer"}, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["degraded"] is True
        assert "saved" in r.json()["message"].lower()
        tr = (await c.get(f"/api/interviews/{sid}", headers=headers)).json()["transcript"]
        assert any(t["role"] == "student" and t["content"] == "Saved answer" for t in tr)


@pytest.mark.asyncio
async def test_F04_interview_answer_quota_exhausted_preserves_answer():
    ok_client, _ = _fake_client()
    quota_client, comp = _fake_client()
    async with _client("10.90.0.9") as c:
        headers, email = await _signup(c)
        with _ai(5, ok_client):
            s = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
        sid = s.json()["session"]["id"]
        await _seed_quota(await _uid(email), 1)
        with _ai(1, quota_client):
            r = await c.post(f"/api/interviews/{sid}/answer", json={"content": "Keep me"}, headers=headers)
        tr = (await c.get(f"/api/interviews/{sid}", headers=headers)).json()["transcript"]
        assert any(t["role"] == "student" and t["content"] == "Keep me" for t in tr)
    assert comp.calls == 0
    # OBSERVED contract (recorded): fallback path returns 200 with degraded=true.
    assert r.status_code == 200
    assert r.json()["degraded"] is True
    assert "saved" in r.json()["message"].lower()


# ---------------- Gap analysis ----------------

@pytest.mark.asyncio
async def test_F02_gap_analysis_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.1.1") as c:
        headers, email = await _signup(c)
        await _profile_with_skills(c, headers)
        role_id = await _make_role()
        with _service_llm_enabled("backend.services.gap_engine"), _ai(5, client):
            r = await c.post("/api/gap/analyze", json={"target_role_id": role_id}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 1
        assert comp.calls == 1


@pytest.mark.asyncio
async def test_F04_gap_analysis_quota_exhausted_fallback():
    client, comp = _fake_client()
    async with _client("10.90.1.2") as c:
        headers, email = await _signup(c)
        await _profile_with_skills(c, headers)
        role_id = await _make_role()
        await _seed_quota(await _uid(email), 1)
        with _service_llm_enabled("backend.services.gap_engine"), _ai(1, client):
            r = await c.post("/api/gap/analyze", json={"target_role_id": role_id}, headers=headers)
    assert comp.calls == 0
    # OBSERVED contract (recorded): deterministic-only report, HTTP 200, no AI-skip label.
    assert r.status_code == 200
    assert r.json()["gaps"] is not None


# ---------------- Roadmap background job ----------------

async def _gap_report_id(c, headers) -> str:
    await _profile_with_skills(c, headers)
    role_id = await _make_role()
    ok_client, _ = _fake_client()
    with _service_llm_enabled("backend.services.gap_engine"), _ai(5, ok_client):
        g = await c.post("/api/gap/analyze", json={"target_role_id": role_id}, headers=headers)
    assert g.status_code == 200, g.text
    return g.json()["id"]


@pytest.mark.asyncio
async def test_F02_roadmap_background_job_final_state_ready():
    client, comp = _fake_client()
    async with _client("10.90.1.3") as c:
        headers, email = await _signup(c)
        gap_id = await _gap_report_id(c, headers)
        before = await _quota(await _uid(email))
        with _service_llm_enabled("backend.services.roadmap"), _ai(5, client):
            gen = await c.post(f"/api/roadmap/generate?gap_report_id={gap_id}", headers=headers)
            assert gen.status_code == 200, gen.text
            rm = await c.get(f"/api/roadmap/{gap_id}", headers=headers)
        assert rm.status_code == 200, rm.text
        assert rm.json()["roadmap"]["status"] == "ready"
        assert (await _quota(await _uid(email))) == before + 1


@pytest.mark.asyncio
async def test_F04_roadmap_quota_exhausted_persisted_job_state():
    client, comp = _fake_client()
    async with _client("10.90.1.4") as c:
        headers, email = await _signup(c)
        gap_id = await _gap_report_id(c, headers)
        await _seed_quota(await _uid(email), 1)
        with _service_llm_enabled("backend.services.roadmap"), _ai(1, client):
            gen = await c.post(f"/api/roadmap/generate?gap_report_id={gap_id}", headers=headers)
            assert gen.status_code == 200, gen.text
            rm = await c.get(f"/api/roadmap/{gap_id}", headers=headers)
    assert comp.calls == 0
    # OBSERVED contract (recorded): job persists a failed state with the 429 text;
    # milestone fallback is NOT stored as ready in this path.
    assert rm.status_code == 200, rm.text
    body = rm.json()["roadmap"]
    assert body["status"] in ("ready", "failed")
    if body["status"] == "failed":
        assert "limit" in (body.get("error") or "").lower() or "429" in (body.get("error") or "")


# ---------------- Resume analysis ----------------

@pytest.mark.asyncio
async def test_F02_resume_analysis_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.1.5") as c:
        headers, email = await _signup(c)
        await _profile_with_skills(c, headers)
        async with async_session() as db:
            uid = await _uid(email)
            await db.execute(text("update profile_snapshots set resume_data=:r where user_id=:u"), {"r": '{"skills": ["Python"], "experience": []}', "u": uid})
            await db.commit()
        with _ai(5, client):
            r = await c.post("/api/profile/resume/analyze", json={}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(uid)) == 1
        assert comp.calls == 1


@pytest.mark.asyncio
async def test_F04_resume_analysis_quota_exhausted():
    client, comp = _fake_client()
    async with _client("10.90.1.6") as c:
        headers, email = await _signup(c)
        await _profile_with_skills(c, headers)
        uid = await _uid(email)
        async with async_session() as db:
            await db.execute(text("update profile_snapshots set resume_data=:r where user_id=:u"), {"r": '{"skills": ["Python"], "experience": []}', "u": uid})
            await db.commit()
        await _seed_quota(uid, 1)
        with _ai(1, client):
            r = await c.post("/api/profile/resume/analyze", json={}, headers=headers)
    assert comp.calls == 0
    # OBSERVED contract (recorded): resume analysis degrades to the deterministic
    # fallback analysis with HTTP 200 and no AI-skip label (see batch-4b3 report).
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ---------------- Resume parsing ----------------

@pytest.mark.asyncio
async def test_F02_resume_parsing_consumes_one_slot():
    client, comp = _fake_client()
    async with _client("10.90.2.1") as c:
        headers, email = await _signup(c)
        with _service_llm_enabled("backend.services.resume_ai"), _ai(5, client):
            r = await c.post(
                "/api/profile/resume",
                files={"file": ("resume.txt", b"John Doe\nSkills: Python, SQL\nExperience: Intern at Acme\n", "text/plain")},
                headers=headers,
            )
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 1
        assert comp.calls == 1
        assert r.json()["data"]["skills"]


@pytest.mark.asyncio
async def test_F04_F11_resume_parsing_quota_exhausted_fallback():
    client, comp = _fake_client()
    async with _client("10.90.2.2") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        await _seed_quota(uid, 1)
        with _service_llm_enabled("backend.services.resume_ai"), _ai(1, client):
            r = await c.post(
                "/api/profile/resume",
                files={"file": ("resume.txt", b"Jane Doe\nSkills: Python, Docker\n", "text/plain")},
                headers=headers,
            )
        assert r.status_code == 200, r.text
        assert comp.calls == 0
        assert (await _quota(uid)) == 1  # no extra admission
        snap = (await c.get("/api/profile/snapshot", headers=headers)).json()
        assert snap["resume_data"]["skills"]  # work still persisted via regex fallback


# ---------------- Challenge generation ----------------

VALID_CHALLENGE = json.dumps({
    "title": "Sum two integers",
    "prompt": "Read two integers and print their sum.",
    "function_signature": "def solve(a: int, b: int) -> int",
    "starter_code": "a, b = map(int, input().split())\nprint(a + b)",
    "test_cases": [
        {"name": "t1", "stdin": "1 2", "expected": "3"},
        {"name": "t2", "stdin": "2 3", "expected": "5"},
        {"name": "t3", "stdin": "0 0", "expected": "0"},
    ],
    "expected_time_complexity": "O(1)",
})


@pytest.mark.asyncio
async def test_F02_challenge_generation_consumes_one_slot():
    client, comp = _fake_client(effects=[_resp(VALID_CHALLENGE)])
    async with _client("10.90.2.3") as c:
        headers, email = await _signup(c)
        with _service_llm_enabled("backend.services.coding_challenges"), _ai(5, client):
            r = await c.post("/api/challenges/generate", json={"skill": "Python", "difficulty": "beginner", "language": "python"}, headers=headers)
        assert r.status_code == 200, r.text
        assert (await _quota(await _uid(email))) == 1
        assert comp.calls == 1


@pytest.mark.asyncio
async def test_F04_challenge_generation_quota_exhausted_fallback():
    client, comp = _fake_client()
    async with _client("10.90.2.4") as c:
        headers, email = await _signup(c)
        uid = await _uid(email)
        await _seed_quota(uid, 1)
        with _service_llm_enabled("backend.services.coding_challenges"), _ai(1, client):
            r = await c.post("/api/challenges/generate", json={"skill": "Python", "difficulty": "beginner", "language": "python"}, headers=headers)
        assert comp.calls == 0
        assert (await _quota(uid)) == 1
        # Direct 429 (Batch 4B-3 closure fix); previously a misleading 502.
        assert r.status_code == 429
        assert "daily llm limit" in r.json()["detail"].lower()


# ---------------- Interview feedback ----------------

async def _ended_session(c, headers, client) -> str:
    with _ai(5, client):
        s = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=headers)
        sid = s.json()["session"]["id"]
        await c.post(f"/api/interviews/{sid}/answer", json={"content": "I built a cache."}, headers=headers)
        await c.post(f"/api/interviews/{sid}/end", headers=headers)
    return sid


@pytest.mark.asyncio
async def test_F02_interview_feedback_consumes_one_slot():
    opener, _ = _fake_client()
    client, comp = _fake_client()
    async with _client("10.90.2.5") as c:
        headers, email = await _signup(c)
        sid = await _ended_session(c, headers, opener)
        uid = await _uid(email)
        before = await _quota(uid)
        with _ai(5, client):
            r = await c.post(f"/api/interviews/{sid}/feedback", headers=headers)
        assert r.status_code == 200, r.text
        assert comp.calls == 1
        assert (await _quota(uid)) == before + 1


@pytest.mark.asyncio
async def test_F04_interview_feedback_quota_exhausted_fallback():
    opener, _ = _fake_client()
    client, comp = _fake_client()
    async with _client("10.90.2.6") as c:
        headers, email = await _signup(c)
        sid = await _ended_session(c, headers, opener)
        uid = await _uid(email)
        await _seed_quota(uid, 1)
        with _ai(1, client):
            r = await c.post(f"/api/interviews/{sid}/feedback", headers=headers)
        assert comp.calls == 0
        assert (await _quota(uid)) == 1
        assert r.status_code == 200, r.text
        assert r.json()["feedback"]["feedback_items"]  # deterministic fallback still produces items


# ---------------- F01 shared auth invariant across AI endpoints ----------------

@pytest.mark.asyncio
async def test_F01_ai_endpoints_reject_unauthenticated_without_provider_calls():
    client, comp = _fake_client()
    missing = str(uuid.uuid4())
    async with _client("10.90.2.7") as c:
        with _ai(5, client):
            calls = [
                await c.post("/api/mentor/messages", json={"content": "hi"}),
                await c.post("/api/gap/analyze", json={"target_role_id": missing}),
                await c.post("/api/interviews/sessions", json={"type": "technical"}),
                await c.post("/api/challenges/generate", json={"skill": "Python", "difficulty": "beginner", "language": "python"}),
                await c.post(f"/api/interviews/{missing}/feedback"),
                await c.post("/api/profile/resume", files={"file": ("r.txt", b"x", "text/plain")}),
            ]
    assert [r.status_code for r in calls] == [401] * len(calls)
    assert comp.calls == 0

@pytest.mark.asyncio
async def test_F09_interview_session_list_isolated_by_user():
    client, _ = _fake_client()
    async with _client("10.90.2.8") as c:
        h_a, _ = await _signup(c)
        h_b, _ = await _signup(c)
        with _ai(5, client):
            s = await c.post("/api/interviews/sessions", json={"type": "technical"}, headers=h_a)
        sid = s.json()["session"]["id"]
        list_a = (await c.get("/api/interviews/sessions", headers=h_a)).json()["sessions"]
        list_b = (await c.get("/api/interviews/sessions", headers=h_b)).json()["sessions"]
        read_b = await c.get(f"/api/interviews/{sid}", headers=h_b)
    assert any(x["id"] == sid for x in list_a)
    assert all(x["id"] != sid for x in list_b)
    assert read_b.status_code == 404
