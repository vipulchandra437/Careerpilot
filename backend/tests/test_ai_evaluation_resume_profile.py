"""Stage 3 Batch 3A: resume parsing + manual profile skill evaluation (E01-E04).

Contract evidence: docs/remediation/evidence/stage-03/batch-3a-contracts.md
- Resume upload: POST /api/profile/resume (multipart field `file`), auth required.
- Parsing: parse_resume_with_ai() calls orchestrator.call_llm(feature="resume_parsing")
  when OPENROUTER_API_KEY is set; falls back to parse_resume() on error/unusable JSON.
- Manual profile: PUT /api/profile/personal stores profile_data + mirrors resume_data.
- Merge: compute_merge(github_data, resume_data, linkedin_data, profile_data).
"""

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.ai.orchestrator import LLMResponse
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.profile import ProfileSnapshot
from backend.models.user import User


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client(ip: str = "127.0.0.1") -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(client: AsyncClient) -> dict:
    email = f"e-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    body = r.json()
    body["email"] = email
    return body


def _auth(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _synthetic_resume_text() -> str:
    return """Jane Student
jane.student@example.com

EDUCATION
B.Tech in Computer Science, Example University, 2024

SKILLS
Python, SQL, Git

PROJECTS
Campus Portal - Built a web portal using Python and SQL for student records.

EXPERIENCE
Software Intern, Acme Labs, 2023
- Built data scripts in Python and used Git for collaboration.
"""


def _resume_file(name: str = "resume.txt", content: str | None = None):
    data = (content or _synthetic_resume_text()).encode("utf-8")
    return {"file": (name, data, "text/plain")}


def _llm_ok_response() -> LLMResponse:
    payload = {
        "experience": [{"title": "Software Intern", "company": "Acme Labs", "duration": "2023", "description": "Built data scripts in Python and used Git for collaboration."}],
        "education": [{"degree": "B.Tech in Computer Science", "institution": "Example University", "year": "2024"}],
        "projects": [{"name": "Campus Portal", "description": "Built a web portal using Python and SQL for student records.", "technologies": ["Python", "SQL"]}],
    }
    return LLMResponse(content=json.dumps(payload), model="mock-model", tokens_in=100, tokens_out=120, cost_usd=0.001)


async def _get_snapshot(user_id: str) -> ProfileSnapshot | None:
    async with async_session() as s:
        r = await s.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user_id))
        return r.scalar_one_or_none()


@pytest.mark.asyncio
async def test_E01_resume_parsing_success():
    mock = AsyncMock(return_value=_llm_ok_response())
    with patch("backend.services.resume_ai.settings") as settings, patch("backend.services.resume_ai.orchestrator.call_llm", mock):
        settings.openrouter_api_key = "test-key"
        async with _client("127.0.0.11") as client:
            tokens = await _signup(client)
            # resolve user id from DB (signup response shape varies; see existing tests)
            async with async_session() as db:
                user_id = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            r = await client.post("/api/profile/resume", files=_resume_file(), headers=_auth(tokens))
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["status"] == "ok"
            data = body["data"]
            # supported fields extracted
            assert "python" in [s.lower() for s in data["skills"]]
            assert "sql" in [s.lower() for s in data["skills"]]
            assert "git" in [s.lower() for s in data["skills"]]
            assert len(data["experience"]) >= 1
            assert len(data["education"]) >= 1
            assert len(data["projects"]) >= 1
            assert data["filename"] == "resume.txt"
            # provider mock actually invoked
            assert mock.await_count == 1
            assert mock.call_args.kwargs["feature"] == "resume_parsing"
            assert mock.call_args.kwargs["user_id"] == user_id

    snap = await _get_snapshot(user_id)
    assert snap is not None
    assert snap.user_id == user_id
    skills = [s.lower() for s in (snap.resume_data or {}).get("skills", [])]
    assert "python" in skills and "sql" in skills and "git" in skills
    assert (snap.resume_data or {}).get("experience")
    assert (snap.resume_data or {}).get("education")
    # survives reload
    snap2 = await _get_snapshot(user_id)
    assert snap2 is not None
    assert (snap2.resume_data or {}).get("filename") == "resume.txt"


@pytest.mark.asyncio
async def test_E02_resume_provider_unavailable_fallback_preserves_manual_data():
    mock = AsyncMock(side_effect=RuntimeError("provider unavailable"))
    async with _client("127.0.0.12") as client:
        tokens = await _signup(client)
        async with async_session() as db:
            user_id = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
        # seed manual profile data
        pr = await client.put("/api/profile/personal", json={"skills": ["Docker"], "projects": [], "education": [], "experience": []}, headers=_auth(tokens))
        assert pr.status_code == 200, pr.text

        with patch("backend.services.resume_ai.settings") as settings, patch("backend.services.resume_ai.orchestrator.call_llm", mock):
            settings.openrouter_api_key = "test-key"
            r = await client.post("/api/profile/resume", files=_resume_file(), headers=_auth(tokens))
        # no unhandled exception, deterministic fallback used
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "ok"
        data = body["data"]
        # useful info extracted by fallback (regex parser)
        skills = [s.lower() for s in data["skills"]]
        assert "python" in skills
        assert "sql" in skills or "git" in skills
        # provider failure was actually exercised
        assert mock.await_count == 1

    snap = await _get_snapshot(user_id)
    assert snap is not None
    # resume persisted
    assert (snap.resume_data or {}).get("filename") == "resume.txt"
    persisted_skills = [s.lower() for s in (snap.resume_data or {}).get("skills", [])]
    assert "python" in persisted_skills
    # manual profile data remains intact
    manual_skills = (snap.profile_data or {}).get("skills", [])
    assert "Docker" in manual_skills
    # no fabricated AI success flag exists; response is normal parsed data
    assert "error" not in body


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_content,case", [
    ("not-json at all", "invalid_json"),
    ("{}", "missing_required_fields"),
    (json.dumps({"experience": "oops", "education": 1, "projects": False}), "wrong_types"),
    ("", "empty_response"),
    (json.dumps({"experience": [], "education": [], "projects": []}), "empty_lists"),
])
async def test_E03_malformed_ai_response_handled_safely(bad_content, case):
    mock = AsyncMock(return_value=LLMResponse(content=bad_content, model="mock-model", tokens_in=1, tokens_out=1, cost_usd=0.0))
    async with _client(f"127.0.0.{20 + len(case)}") as client:
        tokens = await _signup(client)
        async with async_session() as db:
            user_id = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
        # existing valid manual data
        pr = await client.put("/api/profile/personal", json={"skills": ["Python"], "projects": [], "education": [], "experience": []}, headers=_auth(tokens))
        assert pr.status_code == 200

        with patch("backend.services.resume_ai.settings") as settings, patch("backend.services.resume_ai.orchestrator.call_llm", mock):
            settings.openrouter_api_key = "test-key"
            r = await client.post("/api/profile/resume", files=_resume_file(), headers=_auth(tokens))

        # no unhandled server exception
        assert r.status_code == 200, f"{case}: {r.text}"
        body = r.json()
        assert body["status"] == "ok"
        data = body["data"]
        # safe/fallback result still gives structured dict
        assert isinstance(data.get("skills"), list)
        assert isinstance(data.get("experience"), list)
        assert isinstance(data.get("education"), list)
        assert isinstance(data.get("projects"), list)
        # provider mock was exercised
        assert mock.await_count == 1

    snap = await _get_snapshot(user_id)
    assert snap is not None
    # no corrupted persistence: resume_data is a dict with expected keys
    rd = snap.resume_data or {}
    assert isinstance(rd, dict)
    assert isinstance(rd.get("skills", []), list)
    # existing valid manual data preserved
    manual_skills = (snap.profile_data or {}).get("skills", [])
    assert "Python" in manual_skills


@pytest.mark.asyncio
async def test_E04_manual_profile_skills_persist_merge_and_survive_resume():
    async with _client("127.0.0.44") as client:
        tokens = await _signup(client)
        async with async_session() as db:
            user_id = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id

        # Save manual skills
        payload = {"skills": ["Python", "SQL", "Git"], "projects": [], "education": [], "experience": []}
        r = await client.put("/api/profile/personal", json=payload, headers=_auth(tokens))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["resume_data"]["skills"] == ["Python", "SQL", "Git"]

        # persisted in profile_data and compat resume_data
        snap = await _get_snapshot(user_id)
        assert snap is not None
        assert snap.profile_data["skills"] == ["Python", "SQL", "Git"]
        assert snap.resume_data["skills"] == ["Python", "SQL", "Git"]

        # merged representation contains manual skills (actual endpoint: GET /api/profile/snapshot)
        mr = await client.get("/api/profile/snapshot", headers=_auth(tokens))
        assert mr.status_code == 200, mr.text
        merged = (mr.json().get("merged") or {})
        merged_names = [s["name"].lower() for s in merged.get("skills", []) if isinstance(s, dict)]
        assert "python" in merged_names and "sql" in merged_names and "git" in merged_names

        # no duplicate skill entries
        assert len(merged_names) == len(set(merged_names))

        # repeated save remains consistent (no duplicates)
        r2 = await client.put("/api/profile/personal", json=payload, headers=_auth(tokens))
        assert r2.status_code == 200
        snap2 = await _get_snapshot(user_id)
        assert snap2.profile_data["skills"] == ["Python", "SQL", "Git"]
        assert snap2.resume_data["skills"] == ["Python", "SQL", "Git"]

        # upload resume (provider mocked) - manual skills must survive
        mock = AsyncMock(return_value=_llm_ok_response())
        with patch("backend.services.resume_ai.settings") as settings, patch("backend.services.resume_ai.orchestrator.call_llm", mock):
            settings.openrouter_api_key = "test-key"
            up = await client.post("/api/profile/resume", files=_resume_file(), headers=_auth(tokens))
        assert up.status_code == 200, up.text
        snap3 = await _get_snapshot(user_id)
        assert "Python" in (snap3.profile_data or {}).get("skills", [])
        assert "SQL" in (snap3.profile_data or {}).get("skills", [])
        assert "Git" in (snap3.profile_data or {}).get("skills", [])
        # resume skills also present
        resume_skills = [s.lower() for s in (snap3.resume_data or {}).get("skills", [])]
        assert "python" in resume_skills

        # remove a manual-only skill (keep Python, SQL) - stale Git must not remain as manual
        r3 = await client.put("/api/profile/personal", json={"skills": ["Python", "SQL"], "projects": [], "education": [], "experience": []}, headers=_auth(tokens))
        assert r3.status_code == 200
        snap4 = await _get_snapshot(user_id)
        manual_after = (snap4.profile_data or {}).get("skills", [])
        assert "Git" not in manual_after
        assert "Python" in manual_after and "SQL" in manual_after

        # survives reload/new DB session
        async with async_session() as db2:
            fresh = (await db2.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user_id))).scalar_one()
            assert "Git" not in (fresh.profile_data or {}).get("skills", [])
            assert "Python" in (fresh.profile_data or {}).get("skills", [])

    # ownership: unauthenticated request rejected
    async with _client("127.0.0.45") as c2:
        r_unauth = await c2.put("/api/profile/personal", json=payload)
        assert r_unauth.status_code in (401, 403)
