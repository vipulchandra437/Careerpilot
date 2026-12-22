"""Stage 2.1 profile data integrity regression tests."""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.profile import ProfileSnapshot
from backend.models.user import User


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client(ip: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(client: AsyncClient) -> dict:
    email = f"t-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    body = r.json()
    body["email"] = email
    return body


def _auth(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.mark.asyncio
async def test_manual_profile_persists_in_profile_data_and_resume_compat():
    async with _client("10.88.0.1") as c:
        tokens = await _signup(c)
        payload = {"skills": ["Python", "SQL"], "projects": [{"name": "P1"}], "education": [{"degree": "BS"}], "experience": [{"title": "Intern"}]}
        r = await c.put("/api/profile/personal", json=payload, headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["resume_data"]["skills"] == ["Python", "SQL"]
    async with async_session() as db:
        uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
        assert snap.profile_data["skills"] == ["Python", "SQL"]
        assert snap.resume_data["skills"] == ["Python", "SQL"]


@pytest.mark.asyncio
async def test_manual_skill_removal_does_not_leave_stale_manual_skill():
    async with _client("10.88.0.2") as c:
        tokens = await _signup(c)
        await c.put("/api/profile/personal", json={"skills": ["Python", "SQL"]}, headers=_auth(tokens))
        await c.put("/api/profile/personal", json={"skills": ["Python"]}, headers=_auth(tokens))
        snap = (await c.get("/api/profile/snapshot", headers=_auth(tokens))).json()
        assert snap["resume_data"]["skills"] == ["Python"]
    async with async_session() as db:
        uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
        assert snap.profile_data["skills"] == ["Python"]
        assert "SQL" not in (snap.resume_data.get("skills") or [])


@pytest.mark.asyncio
async def test_manual_then_resume_upload_preserves_manual_and_resume_skills():
    async with _client("10.88.0.3") as c:
        tokens = await _signup(c)
        await c.put("/api/profile/personal", json={"skills": ["SQL"]}, headers=_auth(tokens))
        # simulate resume-extracted data saved by upload flow
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            snap.resume_data = {**(snap.resume_data or {}), "skills": ["Python", "SQL"], "projects": [{"name": "ResumeProj"}]}
            await db.commit()
        snap = (await c.get("/api/profile/snapshot", headers=_auth(tokens))).json()
        names = [s["name"] for s in (snap["merged"]["skills"] if snap["merged"] else [])]
        assert "python" in names and "sql" in names
        assert any(p["name"] == "ResumeProj" for p in (snap["merged"]["projects"] if snap["merged"] else []))


@pytest.mark.asyncio
async def test_resume_then_manual_update_keeps_both():
    async with _client("10.88.0.4") as c:
        tokens = await _signup(c)
        # seed resume-extracted snapshot
        async with async_session() as db:
            user = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one()
            db.add(ProfileSnapshot(user_id=user.id, resume_data={"skills": ["Python"], "projects": [{"name": "R"}]}))
            await db.commit()
        await c.put("/api/profile/personal", json={"skills": ["SQL"]}, headers=_auth(tokens))
        snap = (await c.get("/api/profile/snapshot", headers=_auth(tokens))).json()
        names = [s["name"] for s in (snap["merged"]["skills"] if snap["merged"] else [])]
        assert "python" in names and "sql" in names


@pytest.mark.asyncio
async def test_repeated_manual_updates_no_duplicate_skills():
    async with _client("10.88.0.5") as c:
        tokens = await _signup(c)
        for _ in range(3):
            await c.put("/api/profile/personal", json={"skills": ["Python", "python", " SQL "]}, headers=_auth(tokens))
        snap = (await c.get("/api/profile/snapshot", headers=_auth(tokens))).json()
        skills = snap["resume_data"]["skills"]
        assert skills.count("Python") == 1
        assert skills.count("SQL") == 1


@pytest.mark.asyncio
async def test_empty_and_null_manual_values_safe():
    async with _client("10.88.0.6") as c:
        tokens = await _signup(c)
        r = await c.put("/api/profile/personal", json={"full_name": "  Alex  ", "headline": ""}, headers=_auth(tokens))
        assert r.status_code == 200
        assert r.json()["personal"]["full_name"] == "Alex"
        assert r.json()["personal"]["headline"] is None
        # null profile_data existing is tolerated
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            snap.profile_data = None
            await db.commit()
        r2 = await c.get("/api/profile/snapshot", headers=_auth(tokens))
        assert r2.status_code == 200


@pytest.mark.asyncio
async def test_manual_skills_used_by_gap_analysis():
    async with _client("10.88.0.7") as c:
        tokens = await _signup(c)
        await c.put("/api/profile/personal", json={"skills": ["Python", "SQL", "REST APIs"]}, headers=_auth(tokens))
        roles = (await c.get("/api/gap/roles", headers=_auth(tokens))).json()
        backend = next((r for r in roles if "Backend" in r.get("name", "")), None)
        if backend is None:
            # seed a minimal role for this isolated test
            from backend.models.target_role import TargetRoleProfile
            async with async_session() as db:
                role = TargetRoleProfile(name="Backend Developer", required_skills=[{"skill":"python","weight":1,"min_depth":"basic"},{"skill":"sql","weight":1,"min_depth":"basic"},{"skill":"rest api","weight":1,"min_depth":"basic"},{"skill":"git","weight":1,"min_depth":"basic"}])
                db.add(role)
                await db.commit()
                await db.refresh(role)
                backend = {"id": role.id}
        g = await c.post("/api/gap/analyze", json={"target_role_id": backend["id"]}, headers=_auth(tokens))
        assert g.status_code == 200
        report = g.json()
        # response shape: {gaps:[...], ...}; empty/missing gap for a skill means it was recognized.
        gaps = report.get("gaps") or report.get("missing_skills") or []
        gap_names = { (x.get("skill") or x.get("name") or "").lower() for x in gaps if isinstance(x, dict) }
        assert "python" not in gap_names
        assert "sql" not in gap_names


@pytest.mark.asyncio
async def test_profile_persists_across_sessions():
    async with _client("10.88.0.8") as c:
        tokens = await _signup(c)
        await c.put("/api/profile/personal", json={"skills": ["Go"]}, headers=_auth(tokens))
    async with _client("10.88.0.9") as c2:
        # login again
        # find email from DB
        async with async_session() as db:
            user = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one()
            email = user.email
        login = await c2.post("/api/auth/login", json={"email": email, "password": "securepassword123"})
        assert login.status_code == 200
        snap = (await c2.get("/api/profile/snapshot", headers=_auth(login.json()))).json()
        assert "Go" in (snap["resume_data"]["skills"] or [])


@pytest.mark.asyncio
async def test_resume_replacement_preserves_manual_profile_data():
    async with _client("10.88.0.10") as c:
        tokens = await _signup(c)
        await c.put("/api/profile/personal", json={"skills": ["ManualSkill"]}, headers=_auth(tokens))
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            snap.resume_data = {**(snap.resume_data or {}), "skills": ["ExtractedA", "ManualSkill"], "filename": "a.pdf"}
            await db.commit()
        # replacement resume
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            # simulate parser replacing resume_data
            snap.resume_data = {"skills": ["ExtractedB"], "filename": "b.pdf"}
            await db.commit()
        snap = (await c.get("/api/profile/snapshot", headers=_auth(tokens))).json()
        # manual profile_data still has ManualSkill
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens["email"]))).scalar_one().id
            s = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            assert "ManualSkill" in (s.profile_data.get("skills") or [])
        # merged view should include manual + extracted (from resume_data)
        names = [s["name"] for s in (snap["merged"]["skills"] if snap["merged"] else [])]
        assert "manualskill" in names
        assert "extractedb" in names
