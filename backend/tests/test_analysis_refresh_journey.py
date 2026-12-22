import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.gap import GapReport
from backend.models.profile import ProfileSnapshot
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.models.target_role import TargetRoleProfile
from backend.models.user import User
from backend.services.profile_merge import compute_merge
from backend.services.roadmap import mark_generation_failed, run_roadmap_generation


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


@pytest.mark.asyncio
async def test_connected_refresh_journey_and_roadmap_dependency():
    async with _client("127.0.0.95") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}

        # 1-3 create student + initial profile + target role
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200
        async with async_session() as db:
            role_id = str(uuid.uuid4())
            db.add(TargetRoleProfile(id=role_id, name="Backend Journey Role", required_skills=[{"skill":"Python","weight":1.0,"min_depth":"basic"},{"skill":"SQL","weight":1.0,"min_depth":"basic"}]))
            await db.commit()

        # 4 deterministic gap analysis
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        report1 = r.json()
        # 5 SQL missing
        sql_gap = next((g for g in report1["gaps"] if g["skill"].lower() == "sql"), None)
        assert sql_gap is not None, report1["gaps"]
        assert sql_gap["severity"] != "none"
        # 8 fresh
        assert report1["stale"] is False

        # 6 generate roadmap (deterministic service path)
        async with async_session() as db:
            user = (await db.execute(select(User).where(User.email == auth["email"]))).scalar_one()
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))).scalar_one()
            report = (await db.execute(select(GapReport).where(GapReport.id == report1["id"]))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            roadmap = await run_roadmap_generation(db, str(user.id), report, merged, "Backend Journey Role", use_llm=False)
            assert roadmap.status == "ready"
            roadmap_id = roadmap.id

        # 7 persisted roadmap exists
        r = await c.get(f"/api/roadmap/{report1['id']}", headers=h)
        assert r.status_code == 200
        rm_body = r.json()
        assert rm_body["roadmap"]["id"] == roadmap_id

        # 9-10 add SQL via real profile update
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "SQL"]})
        assert r.status_code == 200

        # 11-12 stale report
        r = await c.get("/api/gap/report", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        stale = r.json()
        assert stale["id"] == report1["id"]
        assert stale["stale"] is True

        # 13 progress summary stale metadata
        r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": role_id})
        assert r.status_code == 200
        ps = r.json()
        assert ps["gap"]["stale"] is True
        assert ps["gap"]["target_role_id"] == role_id

        # 14 (UI) not browser-run; data contract verified above

        # 15 re-run analysis
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        report2 = r.json()
        # 16 SQL now recognized (deterministic-only: matched skills may be absent from gaps)
        sql_gap2 = next((g for g in report2["gaps"] if g["skill"].lower() == "sql"), None)
        assert sql_gap2 is None or sql_gap2["severity"] == "none"
        # 17 stale false
        assert report2["stale"] is False

        # 18 roadmap dependency: gap refreshed but roadmap is older than refreshed gap
        async with async_session() as db:
            gap_row = (await db.execute(select(GapReport).where(GapReport.id == report1["id"]))).scalar_one()
            roadmap_row = (await db.execute(select(Roadmap).where(Roadmap.id == roadmap_id))).scalar_one()
            gap_at = gap_row.created_at
            road_at = roadmap_row.created_at
            if gap_at.tzinfo is None:
                gap_at = gap_at.replace(tzinfo=timezone.utc)
            if road_at.tzinfo is None:
                road_at = road_at.replace(tzinfo=timezone.utc)
            # roadmap generated before re-analysis => outdated relative to gap
            assert road_at <= gap_at

        # 19 regenerate roadmap explicitly (service path)
        async with async_session() as db:
            report = (await db.execute(select(GapReport).where(GapReport.id == report1["id"]))).scalar_one()
            user = (await db.execute(select(User).where(User.email == auth["email"]))).scalar_one()
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            roadmap2 = await run_roadmap_generation(db, str(user.id), report, merged, "Backend Journey Role", use_llm=False)
            assert roadmap2.status == "ready"

        # 20 final roadmap state
        r = await c.get(f"/api/roadmap/{report1['id']}", headers=h)
        assert r.status_code == 200
        rm2 = r.json()
        assert rm2["roadmap"]["status"] == "ready"
        assert isinstance(rm2["milestones"], list)  # may be empty when no gaps remain

        # 21-22 fresh DB session sees persisted info
        async with async_session() as db:
            gap_row = (await db.execute(select(GapReport).where(GapReport.id == report1["id"]))).scalar_one()
            assert gap_row.gaps is not None
            roadmap_row = (await db.execute(select(Roadmap).where(Roadmap.id == roadmap_id))).scalar_one()
            assert roadmap_row.status == "ready"


@pytest.mark.asyncio
async def test_failed_roadmap_regeneration_preserves_previous_progress():
    async with async_session() as db:
        uid = str(uuid.uuid4())
        db.add(User(id=uid, email=f"rf-{uid[:8]}@example.com", password_hash="x"))
        role_id = str(uuid.uuid4())
        db.add(TargetRoleProfile(id=role_id, name="Roadmap Fail Role", required_skills=[{"skill":"SQL","weight":1.0,"min_depth":"basic"}]))
        snap = ProfileSnapshot(user_id=uid, resume_data={"skills": ["Python"]}, computed_at=datetime.now(timezone.utc))
        db.add(snap)
        await db.flush()
        report = GapReport(snapshot_id=snap.id, target_role_id=role_id, gaps=[{"skill":"SQL","severity":"critical","reason":"x","suggested_resource":"y","matched":False}], created_at=datetime.now(timezone.utc))
        db.add(report)
        await db.flush()
        roadmap = await run_roadmap_generation(db, uid, report, compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data), "Roadmap Fail Role", use_llm=False)
        # mark one milestone done to simulate earned progress
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap.id))).scalars().all()
        assert ms
        ms[0].status = "done"
        ms[0].linked_action_id = "act-1"
        await db.commit()
        # simulate failure marker
        await mark_generation_failed(db, report.id, uid, "provider timeout")
        # previous milestone row still exists
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap.id))).scalars().all()
        assert len(ms) == 1
        assert ms[0].status == "done"


@pytest.mark.asyncio
async def test_api_level_roadmap_regeneration_failure_then_retry_preserves_progress(monkeypatch):
    """API regenerate request accepted + controlled background failure + retry success (GET polling)."""
    from backend.api import roadmap as roadmap_api

    async with _client("127.0.0.96") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200
        async with async_session() as db:
            role_id = str(uuid.uuid4())
            db.add(TargetRoleProfile(id=role_id, name="Roadmap API Fail Role", required_skills=[{"skill":"SQL","weight":1.0,"min_depth":"basic"}]))
            await db.commit()
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_id, "use_llm": False})
        assert r.status_code == 200
        gap_report_id = r.json()["id"]

        async with async_session() as db:
            user = (await db.execute(select(User).where(User.email == auth["email"]))).scalar_one()
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))).scalar_one()
            report = (await db.execute(select(GapReport).where(GapReport.id == gap_report_id))).scalar_one()
            merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
            roadmap = await run_roadmap_generation(db, str(user.id), report, merged, "Roadmap API Fail Role", use_llm=False)
            ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap.id))).scalars().all()
            assert ms
            ms[0].status = "done"
            ms[0].linked_action_id = "act-keep"
            kept_milestone_id = ms[0].id
            await db.commit()

        # API accepts regeneration request (background task scheduled by FastAPI)
        real_bg = roadmap_api._generate_roadmap_background
        async def _noop_bg(*_a, **_k):
            return None
        monkeypatch.setattr(roadmap_api, "_generate_roadmap_background", _noop_bg)
        r = await c.post(f"/api/roadmap/{gap_report_id}/regenerate", headers=h)
        assert r.status_code == 200
        assert r.json()["status"] == "generating"
        monkeypatch.setattr(roadmap_api, "_generate_roadmap_background", real_bg)

        # Force a deterministic terminal failure state for the same roadmap (simulates genuine background failure)
        async with async_session() as db:
            await mark_generation_failed(db, gap_report_id, str(user.id), "simulated provider timeout")

        r = await c.get(f"/api/roadmap/{gap_report_id}", headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["roadmap"]["status"] == "failed"
        assert body["roadmap"]["error"]
        # previous milestones/progress preserved after failure marker
        kept = next((m for m in body["milestones"] if m["id"] == kept_milestone_id), None)
        assert kept is not None
        assert kept["status"] == "done"

        # retry: real deterministic regeneration completes
        await roadmap_api._generate_roadmap_background(gap_report_id=gap_report_id, user_id=str(user.id), target_role_name="Roadmap API Fail Role", merged=merged)
        r = await c.get(f"/api/roadmap/{gap_report_id}", headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["roadmap"]["status"] == "ready"
        assert body["roadmap"]["error"] is None
        assert isinstance(body["milestones"], list)
        # Progress carryover is key-based (skill/action/id). Failed generation preserved milestones;
        # successful regeneration rebuilds from current gaps and carries matching-action progress.
