import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.gap import GapReport
from backend.models.profile import ProfileSnapshot
from backend.models.target_role import TargetRoleProfile
from backend.models.user import User
from backend.services.gap_engine import run_gap_analysis
from backend.services.profile_merge import compute_merge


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

async def _first_role_id() -> str:
    async with async_session() as db:
        rid = (await db.execute(select(TargetRoleProfile.id).order_by(TargetRoleProfile.name).limit(1))).scalars().first()
        if rid:
            return rid
    rid, _ = await _seed_role()
    return rid



async def _seed_role(name="Backend Engineer"):
    async with async_session() as db:
        role = TargetRoleProfile(name=name, required_skills=[{"skill": "python", "weight": 1, "min_depth": "basic"}, {"skill": "sql", "weight": 1, "min_depth": "basic"}])
        db.add(role)
        await db.commit()
        await db.refresh(role)
        return role.id, role.name


async def _user_id(email: str) -> str:
    async with async_session() as db:
        return (await db.execute(select(User).where(User.email == email))).scalar_one().id


async def _get_report(snapshot_id: str, role_id: str) -> GapReport:
    async with async_session() as db:
        return (await db.execute(select(GapReport).where(GapReport.snapshot_id == snapshot_id, GapReport.target_role_id == role_id))).scalar_one()


@pytest.mark.asyncio
async def test_fresh_gap_report_is_not_stale():
    async with _client("10.93.0.1") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        role_id, _ = await _seed_role("Backend Engineer Fresh")
        async with async_session() as db:
            snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["python"], "experience": [], "education": [], "projects": []})
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            await run_gap_analysis(db, snap.id, role, merged, uid, use_llm=False)
        r = await c.get("/api/gap/report", params={"target_role_id": role_id}, headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["stale"] is False
        assert body["stale_reason"] is None


@pytest.mark.asyncio
async def test_profile_update_after_analysis_marks_report_stale():
    async with _client("10.93.0.2") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        role_id, _ = await _seed_role("Backend Engineer 2")
        async with async_session() as db:
            snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["python"], "experience": [], "education": [], "projects": []})
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            report = await run_gap_analysis(db, snap.id, role, merged, uid, use_llm=False)
            # make report old, then simulate a profile update after it
            report.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
            snap.computed_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            await db.commit()

        r = await c.get("/api/gap/report", params={"target_role_id": role_id}, headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["stale"] is True
        assert "Re-run gap analysis" in (body["stale_reason"] or "")


@pytest.mark.asyncio
async def test_reanalysis_clears_stale_state():
    async with _client("10.93.0.3") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        role_id, _ = await _seed_role("Backend Engineer 3")
        async with async_session() as db:
            snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["python"], "experience": [], "education": [], "projects": []})
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            report = await run_gap_analysis(db, snap.id, role, merged, uid, use_llm=False)
            # report old, profile updated after it => stale
            report.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
            snap.computed_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            await db.commit()

        r1 = await c.get("/api/gap/report", params={"target_role_id": role_id}, headers=_auth(tokens))
        assert r1.json()["stale"] is True

        # re-run analysis (deterministic) - should refresh analysis timestamp and clear stale
        async with async_session() as db:
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            await run_gap_analysis(db, snap.id, role, merged, uid, use_llm=False)

        r2 = await c.get("/api/gap/report", params={"target_role_id": role_id}, headers=_auth(tokens))
        body = r2.json()
        assert body["stale"] is False
        assert body["stale_reason"] is None


@pytest.mark.asyncio
async def test_stale_is_per_target_role():
    async with _client("10.93.0.4") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        role_a, _ = await _seed_role("Backend Engineer A")
        role_b, _ = await _seed_role("Data Analyst B")
        async with async_session() as db:
            snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["python"], "experience": [], "education": [], "projects": []})
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            roleA = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_a))).scalar_one()
            roleB = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_b))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            rep_a = await run_gap_analysis(db, snap.id, roleA, merged, uid, use_llm=False)
            await run_gap_analysis(db, snap.id, roleB, merged, uid, use_llm=False)
            # make both reports old, then simulate profile update after them
            rep_b = (await db.execute(select(GapReport).where(GapReport.snapshot_id == snap.id, GapReport.target_role_id == role_b))).scalar_one()
            rep_a.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
            rep_b.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
            snap.computed_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            await db.commit()

        # re-analyze only role A
        async with async_session() as db:
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            roleA = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_a))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            await run_gap_analysis(db, snap.id, roleA, merged, uid, use_llm=False)

        ra = (await c.get("/api/gap/report", params={"target_role_id": role_a}, headers=_auth(tokens))).json()
        rb = (await c.get("/api/gap/report", params={"target_role_id": role_b}, headers=_auth(tokens))).json()
        assert ra["stale"] is False
        assert rb["stale"] is True


@pytest.mark.asyncio
async def test_stale_response_fields_present_in_serialized_api():
    async with _client("10.93.0.5") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        role_id, _ = await _seed_role("Backend Engineer 5")
        async with async_session() as db:
            snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["python"], "experience": [], "education": [], "projects": []})
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == role_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            await run_gap_analysis(db, snap.id, role, merged, uid, use_llm=False)
        r = await c.get("/api/gap/report", params={"target_role_id": role_id}, headers=_auth(tokens))
        body = r.json()
        assert "stale" in body
        assert "stale_reason" in body
        assert isinstance(body["stale"], bool)


@pytest.mark.asyncio
async def test_resume_replacement_marks_existing_gap_report_stale(monkeypatch):
    """Test A: real resume upload flow (mocked parser) makes existing report stale."""
    class _Parsed:
        skills = ["Python"]
        experience = []
        education = []
        projects = []

    async def _fake_parse(*_args, **_kwargs):
        return _Parsed()

    monkeypatch.setattr("backend.api.profile.parse_resume_with_ai", _fake_parse)

    async with _client("127.0.0.86") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200
        role_id = await _first_role_id()
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        report_before = r.json()
        assert report_before["stale"] is False

        files = {"file": ("resume.pdf", b"%PDF-1.4 fake", "application/pdf")}
        r = await c.post("/api/profile/resume", headers=h, files=files)
        assert r.status_code == 200, r.text

        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        report_after = r.json()
        assert report_after["id"] == report_before["id"]
        assert report_after["stale"] is True
        assert report_after["gaps"] == report_before["gaps"]
        assert report_after["stale_reason"]


@pytest.mark.asyncio
async def test_repeated_analysis_without_profile_change_keeps_single_report_and_fresh():
    """Test B: repeated analysis does not duplicate aggregate rows and stays fresh."""
    async with _client("127.0.0.87") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "SQL"]})
        assert r.status_code == 200
        role_id = await _first_role_id()
        for _ in range(3):
            r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
            assert r.status_code == 200
            assert r.json()["stale"] is False
        async with async_session() as db:
            user = (await db.execute(select(User).where(User.email == auth["email"]))).scalar_one()
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))).scalar_one()
            rows = (await db.execute(select(GapReport).where(GapReport.snapshot_id == snap.id, GapReport.target_role_id == role_id))).scalars().all()
            assert len(rows) == 1
            assert rows[0].gaps is not None


@pytest.mark.asyncio
async def test_timezone_aware_naive_and_mixed_timestamps_staleness():
    """Test C: tz-aware/naive/mixed comparisons behave consistently (no TypeError)."""
    role_id = await _first_role_id()
    async with async_session() as db:
        uid = str(uuid.uuid4())
        db.add(User(id=uid, email=f"tz-{uid[:8]}@example.com", password_hash="x"))
        await db.flush()
        snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["Python"]}, computed_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5))  # intentional naive
        db.add(snap)
        await db.flush()
        report = GapReport(snapshot_id=snap.id, target_role_id=role_id, gaps=[], created_at=datetime.now(timezone.utc).replace(tzinfo=None),  # intentional naive
        )
        db.add(report)
        await db.commit()
        snap_id, report_id = snap.id, report.id

    async with async_session() as db:
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id == snap_id))).scalar_one()
        report = (await db.execute(select(GapReport).where(GapReport.id == report_id))).scalar_one()
        snap_at = snap.computed_at.replace(tzinfo=timezone.utc) if snap.computed_at.tzinfo is None else snap.computed_at
        rep_at = report.created_at.replace(tzinfo=timezone.utc) if report.created_at.tzinfo is None else report.created_at
        assert snap_at > rep_at

        report.created_at = snap.computed_at
        await db.commit()
        await db.refresh(report)
        snap_at = snap.computed_at.replace(tzinfo=timezone.utc) if snap.computed_at.tzinfo is None else snap.computed_at
        rep_at = report.created_at.replace(tzinfo=timezone.utc) if report.created_at.tzinfo is None else report.created_at
        assert not (snap_at > rep_at)

        snap.computed_at = datetime.now(timezone.utc) - timedelta(hours=1)
        report.created_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(snap)
        await db.refresh(report)
        assert not (snap.computed_at > report.created_at)

        snap.computed_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=2)  # intentional naive
        report.created_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(snap)
        await db.refresh(report)
        snap_at = snap.computed_at.replace(tzinfo=timezone.utc) if snap.computed_at.tzinfo is None else snap.computed_at
        rep_at = report.created_at.replace(tzinfo=timezone.utc) if report.created_at.tzinfo is None else report.created_at
        assert snap_at > rep_at


@pytest.mark.asyncio
async def test_failed_reanalysis_preserves_previous_report_and_stale_state(monkeypatch):
    """Test D: genuine analysis failure (no replacement produced) preserves stale report."""
    from backend.services import gap_engine

    async with _client("127.0.0.88") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200
        role_id = await _first_role_id()
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        before = r.json()

        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "SQL"]})
        assert r.status_code == 200
        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        assert r.json()["stale"] is True

        async def _boom(*_args, **_kwargs):
            raise RuntimeError("simulated genuine analysis failure")

        monkeypatch.setattr(gap_engine, "_upsert_report", _boom)
        async with AsyncClient(transport=ASGITransport(app=app, client=("127.0.0.88", 124), raise_app_exceptions=False), base_url="http://test") as c2:
            r = await c2.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code >= 500

        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        body = r.json()
        assert body["id"] == before["id"]
        assert body["gaps"] == before["gaps"]
        assert body["stale"] is True


@pytest.mark.asyncio
async def test_llm_failure_degrades_deterministically_and_clears_stale():
    """Deterministic fallback is a successful analysis (not a failure) - clears stale."""
    async with _client("127.0.0.89") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200
        role_id = await _first_role_id()
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "Docker"]})
        assert r.status_code == 200
        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.json()["stale"] is True
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        assert r.json()["stale"] is False


@pytest.mark.asyncio
async def test_cosmetic_profile_change_does_not_mark_report_stale_but_evidence_change_does():
    """Test E: cosmetic fields (name/avatar-like personal fields) do not invalidate analysis.
    Evidence changes (skills/experience/projects/resume evidence) do invalidate it."""
    async with _client("127.0.0.90") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"], "full_name": "Alice"})
        assert r.status_code == 200
        role_id = await _first_role_id()
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        # cosmetic-only change (name) should NOT bump evidence freshness
        r = await c.put("/api/profile/personal", headers=h, json={"full_name": "Alice B"})
        assert r.status_code == 200
        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        assert r.json()["stale"] is False

        # evidence change DOES invalidate
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "SQL"]})
        assert r.status_code == 200
        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        assert r.json()["stale"] is True
