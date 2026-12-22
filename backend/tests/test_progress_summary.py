import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.target_role import TargetRoleProfile
from backend.models.profile import ProfileSnapshot
from backend.models.gap import GapReport
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.models.challenge import Challenge, ChallengeAttempt, UserProblemProgress
from backend.models.interview import InterviewSession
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


async def _user_id(email: str) -> str:
    async with async_session() as db:
        return (await db.execute(select(User).where(User.email == email))).scalar_one().id


@pytest.mark.asyncio
async def test_progress_summary_new_student_empty_state():
    async with _client("10.92.0.1") as c:
        tokens = await _signup(c)
        r = await c.get("/api/profile/progress-summary", headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["profile_completion"] == 0
        assert body["gap"] is None
        assert body["roadmap"] is None
        assert body["coding"]["solved_count"] == 0
        assert body["coding"]["attempt_count"] == 0
        assert body["coding"]["unique_solved_challenges"] == 0
        assert body["interviews"]["count"] == 0
        assert body["interviews"]["completed_count"] == 0


@pytest.mark.asyncio
async def test_progress_summary_existing_student_counts():
    async with _client("10.92.0.2") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        async with async_session() as db:
            role = TargetRoleProfile(name="Backend Engineer PS1", required_skills=[{"skill":"python","weight":1,"min_depth":"basic"}])
            db.add(role)
            await db.flush()
            snap = ProfileSnapshot(user_id=uid, full_name="Test", headline="h", bio="b", location="l",
                                   resume_data={"name":"T","summary":"s","skills":["python"],"experience":[{"x":1}],"education":[{"y":1}],"projects":[{"z":1}]})
            db.add(snap)
            await db.flush()
            gap = GapReport(snapshot_id=snap.id, target_role_id=role.id, gaps=[{"skill":"sql","severity":"critical"}])
            db.add(gap)
            await db.flush()
            roadmap = Roadmap(user_id=uid, gap_report_id=gap.id, version="v1.0", status="ready")
            db.add(roadmap)
            await db.flush()
            for i, done in enumerate([True, True, False, False]):
                db.add(RoadmapMilestone(roadmap_id=roadmap.id, title=f"m{i}", linked_gap_skill="sql", status="done" if done else "not_started", linked_action_type="resource", linked_action_id=f"http://x/{i}", order_index=i))
            # 3 unique challenges, 5 attempts, 2 unique solved
            ids = [f"ch-{uuid.uuid4().hex[:8]}" for _ in range(3)]
            for n, cid in enumerate(ids):
                db.add(Challenge(id=cid, target_role_id=role.id, skill="sql", difficulty="beginner", title=f"C{n}", prompt="p", function_signature="def f():", starter_code="", test_cases=[{"input":"1","expected":"1"}], language="python", source="curated"))
            await db.flush()
            # ids[0] solved twice, ids[1] solved once, ids[2] failed twice
            db.add(ChallengeAttempt(user_id=uid, challenge_id=ids[0], status="passed", code_submitted="a"))
            db.add(ChallengeAttempt(user_id=uid, challenge_id=ids[0], status="passed", code_submitted="a"))
            db.add(ChallengeAttempt(user_id=uid, challenge_id=ids[1], status="passed", code_submitted="a"))
            db.add(ChallengeAttempt(user_id=uid, challenge_id=ids[2], status="failed", code_submitted="a"))
            db.add(ChallengeAttempt(user_id=uid, challenge_id=ids[2], status="failed", code_submitted="a"))
            db.add(UserProblemProgress(user_id=uid, challenge_id=ids[0], status="solved", attempts_count=2))
            db.add(UserProblemProgress(user_id=uid, challenge_id=ids[1], status="solved", attempts_count=1))
            db.add(UserProblemProgress(user_id=uid, challenge_id=ids[2], status="attempted", attempts_count=2))
            db.add(InterviewSession(user_id=uid, type="technical", status="completed"))
            db.add(InterviewSession(user_id=uid, type="technical", status="in_progress"))
            await db.commit()
            gap_id = gap.id
            role_id = role.id

        r = await c.get("/api/profile/progress-summary", headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["profile_completion"] == 100
        assert body["gap"]["id"] == gap_id
        assert body["gap"]["target_role_id"] == role_id
        assert body["gap"]["target_role_name"] == "Backend Engineer PS1"
        assert body["roadmap"]["total_milestones"] == 4
        assert body["roadmap"]["completed_milestones"] == 2
        assert body["roadmap"]["progress_percent"] == 50
        assert body["coding"]["attempt_count"] == 5
        assert body["coding"]["solved_count"] == 2
        assert body["coding"]["unique_solved_challenges"] == 2
        assert body["interviews"]["count"] == 2
        assert body["interviews"]["completed_count"] == 1


@pytest.mark.asyncio
async def test_progress_summary_target_specific_and_failed_roadmap():
    async with _client("10.92.0.3") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        async with async_session() as db:
            role_a = TargetRoleProfile(name="Backend Engineer PS2", required_skills=[])
            role_b = TargetRoleProfile(name="Data Analyst PS2", required_skills=[])
            db.add_all([role_a, role_b])
            await db.flush()
            snap = ProfileSnapshot(user_id=uid, resume_data={"name":"T","summary":"s","skills":["python"],"experience":[1],"education":[1],"projects":[1]})
            db.add(snap)
            await db.flush()
            gap_a = GapReport(snapshot_id=snap.id, target_role_id=role_a.id, gaps=[{"skill":"sql"}])
            gap_b = GapReport(snapshot_id=snap.id, target_role_id=role_b.id, gaps=[{"skill":"excel"}])
            db.add_all([gap_a, gap_b])
            await db.flush()
            # roadmap for A failed, B ready with milestones
            db.add(Roadmap(user_id=uid, gap_report_id=gap_a.id, version="v1.0", status="failed"))
            rm_b = Roadmap(user_id=uid, gap_report_id=gap_b.id, version="v1.0", status="ready")
            db.add(rm_b)
            await db.flush()
            db.add(RoadmapMilestone(roadmap_id=rm_b.id, title="m", linked_gap_skill="excel", status="not_started", linked_action_type="resource", linked_action_id="http://x", order_index=0))
            await db.commit()
            role_a_id, role_b_id = role_a.id, role_b.id

        # target-specific A (failed roadmap)
        r = await c.get("/api/profile/progress-summary", params={"target_role_id": role_a_id}, headers=_auth(tokens))
        body = r.json()
        assert body["gap"]["target_role_id"] == role_a_id
        assert body["roadmap"]["status"] == "failed"
        assert body["roadmap"]["total_milestones"] == 0
        assert body["roadmap"]["progress_percent"] == 0

        # target-specific B (ready)
        r2 = await c.get("/api/profile/progress-summary", params={"target_role_id": role_b_id}, headers=_auth(tokens))
        body2 = r2.json()
        assert body2["gap"]["target_role_id"] == role_b_id
        assert body2["roadmap"]["status"] == "ready"
        assert body2["roadmap"]["total_milestones"] == 1


@pytest.mark.asyncio
async def test_progress_summary_repeated_submission_does_not_inflate_unique_solved():
    async with _client("10.92.0.4") as c:
        tokens = await _signup(c)
        uid = await _user_id(tokens["email"])
        async with async_session() as db:
            role = TargetRoleProfile(name="Backend Engineer PS3", required_skills=[])
            db.add(role)
            await db.flush()
            cid = f"chx-{uuid.uuid4().hex[:8]}"
            db.add(Challenge(id=cid, target_role_id=role.id, skill="sql", difficulty="beginner", title="C", prompt="p", function_signature="def f():", starter_code="", test_cases=[{"input":"1","expected":"1"}], language="python", source="curated"))
            await db.flush()
            db.add(ChallengeAttempt(user_id=uid, challenge_id=cid, status="passed", code_submitted="a"))
            db.add(ChallengeAttempt(user_id=uid, challenge_id=cid, status="passed", code_submitted="a"))
            db.add(UserProblemProgress(user_id=uid, challenge_id=cid, status="solved", attempts_count=2))
            await db.commit()
        r = await c.get("/api/profile/progress-summary", headers=_auth(tokens))
        body = r.json()
        assert body["coding"]["attempt_count"] == 2
        assert body["coding"]["solved_count"] == 1
        assert body["coding"]["unique_solved_challenges"] == 1


@pytest.mark.asyncio
async def test_progress_summary_freshness_contract_missing_fresh_stale_and_per_target():
    """M5/F: progress-summary exposes stale/stale_reason; missing/fresh/stale; target-independent."""
    async with _client("127.0.0.92") as c:
        auth = await _signup(c)
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python"]})
        assert r.status_code == 200

        # create two target roles
        async with async_session() as db:
            role_a = str(uuid.uuid4())
            role_b = str(uuid.uuid4())
            db.add(TargetRoleProfile(id=role_a, name="Backend M5A", required_skills=[{"skill":"Python","weight":1.0,"min_depth":"basic"},{"skill":"SQL","weight":0.8,"min_depth":"basic"}]))
            db.add(TargetRoleProfile(id=role_b, name="Data Analyst M5B", required_skills=[{"skill":"SQL","weight":1.0,"min_depth":"basic"}]))
            await db.commit()

        # missing report
        r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": role_a})
        assert r.status_code == 200
        assert r.json()["gap"] is None

        # analyze A -> fresh
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_a, "use_llm": False})
        assert r.status_code == 200
        r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": role_a})
        g = r.json()["gap"]
        assert g["stale"] is False
        assert g["stale_reason"] is None

        # analyze B -> fresh
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_b, "use_llm": False})
        assert r.status_code == 200

        # profile update makes both stale
        r = await c.put("/api/profile/personal", headers=h, json={"skills": ["Python", "Go"]})
        assert r.status_code == 200
        for rid in (role_a, role_b):
            r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": rid})
            g = r.json()["gap"]
            assert g["target_role_id"] == rid
            assert g["stale"] is True
            assert isinstance(g["stale_reason"], str) and g["stale_reason"]

        # refresh A only; B remains stale
        r = await c.post("/api/gap/analyze", headers=h, json={"target_role_id": role_a, "use_llm": False})
        assert r.status_code == 200
        r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": role_a})
        assert r.json()["gap"]["stale"] is False
        r = await c.get("/api/profile/progress-summary", headers=h, params={"target_role_id": role_b})
        assert r.json()["gap"]["stale"] is True
