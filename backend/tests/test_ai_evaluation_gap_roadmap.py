"""Stage 3 Batch 3B: gap analysis + roadmap evaluation (E05-E09).

Contracts: docs/remediation/evidence/stage-03/batch-3b-contracts.md
- Gap analyze: POST /api/gap/analyze {target_role_id} (auth). Uses run_gap_analysis().
- Gap report: GET /api/gap/report?target_role_id=...
- run_gap_analysis() does deterministic_pass + optional LLM call_llm(feature="gap_analysis") when key set; merges; upserts GapReport.
- Roadmap generate: POST /api/roadmap/generate?gap_report_id=... returns {status:"generating"} and schedules _generate_roadmap_background.
- run_roadmap_generation() calls orchestrator.call_llm(feature="roadmap") when key set; validates milestones; falls back to _fallback_milestones(); upserts roadmap+milestones.
- Failure marker: mark_generation_failed() sets status failed + error and bumps version.
- Milestone completion: PATCH /api/roadmap/milestones/{id} body {status}.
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
from backend.auth import create_access_token
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.gap import GapReport
from backend.models.profile import ProfileSnapshot
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.models.target_role import TargetRoleProfile
from backend.models.user import User, UserRole


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _seed_user_profile(*, skills, email_prefix="e05"):
    async with async_session() as db:
        user = User(email=f"{email_prefix}-{uuid.uuid4().hex[:8]}@example.com", role=UserRole.student, password_hash="unused")
        db.add(user)
        await db.flush()
        snap = ProfileSnapshot(user_id=user.id, github_data={}, resume_data={"skills": skills, "experience": [], "education": [], "projects": []}, linkedin_data={})
        db.add(snap)
        await db.commit()
        return user.id, user.role.value, snap.id


async def _seed_role(name, required_skills):
    async with async_session() as db:
        role = TargetRoleProfile(name=f"{name}-{uuid.uuid4().hex[:6]}", required_skills=required_skills)
        db.add(role)
        await db.commit()
        return role.id, role.name


def _auth(user_id, role_value):
    return {"Authorization": f"Bearer {create_access_token(user_id, role_value)}"}


@pytest.mark.asyncio
async def test_E05_gap_analysis_deterministic_fallback_provider_unavailable():
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["Python", "Git"], email_prefix="e05")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill": "Python", "weight": 0.9, "min_depth": "basic"},
        {"skill": "Git", "weight": 0.6, "min_depth": "basic"},
        {"skill": "SQL", "weight": 0.9, "min_depth": "basic"},
        {"skill": "Docker", "weight": 0.7, "min_depth": "basic"},
    ])
    mock = AsyncMock(side_effect=RuntimeError("provider unavailable"))
    with patch("backend.services.gap_engine.settings") as settings, patch("backend.services.gap_engine.orchestrator.call_llm", mock):
        settings.openrouter_api_key = "test-key"  # force LLM path attempt
        async with _client() as client:
            r = await client.post("/api/gap/analyze", json={"target_role_id": role_id}, headers=_auth(user_id, role_value))
    assert r.status_code == 200, r.text
    body = r.json()
    # correct user/snapshot/role
    assert body["snapshot_id"] == snapshot_id
    assert body["target_role_id"] == role_id
    assert body["target_role_name"] == role_name
    # provider was actually invoked (LLM path attempted) then fallback used
    assert mock.await_count == 1
    assert mock.call_args.kwargs["feature"] == "gap_analysis"

    gaps = body["gaps"]
    by_skill = {g["skill"].lower(): g for g in gaps}
    # required missing skills identified
    assert "sql" in by_skill
    assert "docker" in by_skill
    assert by_skill["sql"]["matched"] is False
    assert by_skill["docker"]["matched"] is False
    # present skills not reported as missing gaps
    assert "python" not in by_skill or by_skill["python"]["matched"] is True
    assert "git" not in by_skill or by_skill["git"]["matched"] is True
    # no invented skill requirements (only role-required skills appear)
    allowed = {"python", "git", "sql", "docker"}
    assert {k.lower() for k in by_skill.keys()}.issubset(allowed)
    # bounded/valid severity values
    valid_sev = {"critical", "important", "nice_to_have", "none"}
    for g in gaps:
        assert g["severity"] in valid_sev
        assert isinstance(g["reason"], str) and g["reason"]

    # persisted and reload returns correct report
    async with async_session() as db:
        report = (await db.execute(select(GapReport).where(GapReport.snapshot_id == snapshot_id, GapReport.target_role_id == role_id))).scalar_one()
        persisted_skills = {g["skill"].lower() for g in (report.gaps or [])}
        assert "sql" in persisted_skills and "docker" in persisted_skills
    async with _client() as client:
        r2 = await client.get(f"/api/gap/report?target_role_id={role_id}", headers=_auth(user_id, role_value))
    assert r2.status_code == 200
    assert r2.json()["id"] == body["id"]


@pytest.mark.asyncio
async def test_E06_zero_gap_analysis_and_distinguishable_zero_gap_roadmap():
    # mixed-case + duplicate skills in profile; requirements include explicit proficiency/weight
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["python", "SQL", "Git", "Python", "git"], email_prefix="e06")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill": "Python", "weight": 0.9, "min_depth": "intermediate"},
        {"skill": "SQL", "weight": 0.8, "min_depth": "basic"},
        {"skill": "Git", "weight": 0.6, "min_depth": "basic"},
    ])
    # no LLM key => deterministic-only path (also avoids external call)
    with patch("backend.services.gap_engine.settings") as settings:
        settings.openrouter_api_key = ""
        async with _client() as client:
            r = await client.post("/api/gap/analyze", json={"target_role_id": role_id}, headers=_auth(user_id, role_value))
    assert r.status_code == 200, r.text
    body = r.json()
    gaps = body["gaps"]
    # No missing required skills / no invented gaps
    missing = [g for g in gaps if g.get("matched") is False]
    assert missing == []
    names = [g.get("skill","").lower() for g in gaps]
    assert "python" not in names
    assert "sql" not in names
    assert "git" not in names
    # valid persisted report
    async with async_session() as db:
        report = (await db.execute(select(GapReport).where(GapReport.id == body["id"]))).scalar_one()
        assert report is not None
        assert isinstance(report.gaps, list)

    # Zero-gap roadmap behavior: generate roadmap (deterministic fallback, no LLM)
    async with async_session() as db:
        gap = (await db.execute(select(GapReport).where(GapReport.id == body["id"]))).scalar_one()
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id == snapshot_id))).scalar_one()
        from backend.services.profile_merge import compute_merge
        from backend.services.roadmap import run_roadmap_generation
        merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)
        with patch("backend.services.roadmap.settings") as rs:
            rs.openrouter_api_key = ""
            roadmap = await run_roadmap_generation(db, user_id, gap, merged, role_name, use_llm=False)
    assert roadmap.status == "ready"
    assert roadmap.error is None
    async with async_session() as db:
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap.id))).scalars().all()
    # no fake missing-skill milestones / distinguishable from failed
    assert all(m.status in ("not_started","in_progress","done") for m in ms)
    assert roadmap.status != "failed"


@pytest.mark.asyncio
async def test_E07_successful_roadmap_generation_persists_milestones():
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["Python"], email_prefix="e07")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill": "Python", "weight": 0.9, "min_depth": "basic"},
        {"skill": "SQL", "weight": 0.9, "min_depth": "basic"},
    ])
    # create real gap report
    async with async_session() as db:
        gap = GapReport(snapshot_id=snapshot_id, target_role_id=role_id, gaps=[{"skill":"SQL","severity":"critical","reason":"missing","suggested_resource":"https://sql","matched":False}])
        db.add(gap)
        await db.commit()
        await db.refresh(gap)
        gap_id = gap.id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id==snapshot_id))).scalar_one()
        from backend.services.profile_merge import compute_merge
        merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)

    good = json.dumps({"milestones":[
        {"title":"Learn SQL basics","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://www.w3schools.com/sql/","order_index":0,"estimated_hours":6},
        {"title":"Practice SQL queries","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://sqlbolt.com/","order_index":1,"estimated_hours":4}
    ]})
    mock = AsyncMock(return_value=LLMResponse(content=good, model="mock-model", tokens_in=50, tokens_out=80, cost_usd=0.002))
    with patch("backend.services.roadmap.settings") as rs, patch("backend.services.roadmap.orchestrator.call_llm", mock):
        rs.openrouter_api_key = "test-key"
        async with async_session() as db:
            # reload gap in this session
            gap_obj = (await db.execute(select(GapReport).where(GapReport.id==gap_id))).scalar_one()
            roadmap = await __import__("backend.services.roadmap", fromlist=["run_roadmap_generation"]).run_roadmap_generation(db, user_id, gap_obj, merged, role_name, use_llm=True)

    assert roadmap.user_id == user_id
    assert roadmap.gap_report_id == gap_id
    assert roadmap.status == "ready"
    assert roadmap.error is None
    assert mock.await_count == 1
    assert mock.call_args.kwargs["feature"] == "roadmap"

    async with async_session() as db:
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id).order_by(RoadmapMilestone.order_index))).scalars().all()
        assert len(ms) == 2
        assert [m.order_index for m in ms] == [0,1]
        assert all(m.linked_gap_skill == "SQL" for m in ms)
        assert all(m.status == "not_started" for m in ms)
        assert all(m.linked_action_type == "resource" for m in ms)
        assert all(m.linked_action_id.startswith("https://") for m in ms)
        # no duplicate milestones
        assert len({m.id for m in ms}) == 2

    # reload returns persisted roadmap
    async with _client() as client:
        res = await client.get(f"/api/roadmap/{gap_id}", headers=_auth(user_id, role_value))
    assert res.status_code == 200
    body = res.json()
    assert body["roadmap"]["id"] == roadmap.id
    assert body["roadmap"]["status"] == "ready"
    assert len(body["milestones"]) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["provider_exception","malformed_json","empty_response","missing_credentials"])
async def test_E08_roadmap_provider_failures_use_deterministic_fallback(mode):
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["Python"], email_prefix=f"e08-{mode[:2]}")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill": "Python", "weight": 0.9, "min_depth": "basic"},
        {"skill": "SQL", "weight": 0.9, "min_depth": "basic"},
    ])
    async with async_session() as db:
        gap = GapReport(snapshot_id=snapshot_id, target_role_id=role_id, gaps=[{"skill":"SQL","severity":"critical","reason":"missing","suggested_resource":"","matched":False}])
        db.add(gap)
        await db.commit()
        await db.refresh(gap)
        gap_id = gap.id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id==snapshot_id))).scalar_one()
        from backend.services.profile_merge import compute_merge
        merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)

    async def _run():
        async with async_session() as db:
            gap_obj = (await db.execute(select(GapReport).where(GapReport.id==gap_id))).scalar_one()
            from backend.services.roadmap import run_roadmap_generation
            if mode == "missing_credentials":
                with patch("backend.services.roadmap.settings") as rs:
                    rs.openrouter_api_key = ""
                    return await run_roadmap_generation(db, user_id, gap_obj, merged, role_name, use_llm=True)
            # other modes: key present, bad provider behavior
            if mode == "provider_exception":
                mock = AsyncMock(side_effect=RuntimeError("provider down"))
            elif mode == "malformed_json":
                mock = AsyncMock(return_value=LLMResponse(content="{not-json", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
            else: # empty
                mock = AsyncMock(return_value=LLMResponse(content="", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
            with patch("backend.services.roadmap.settings") as rs, patch("backend.services.roadmap.orchestrator.call_llm", mock):
                rs.openrouter_api_key = "test-key"
                return await run_roadmap_generation(db, user_id, gap_obj, merged, role_name, use_llm=True)

    roadmap = await _run()
    # contract: fallback supported => ready with useful fallback milestones, not pending/false success
    assert roadmap.status == "ready"
    assert roadmap.error is None
    async with async_session() as db:
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id).order_by(RoadmapMilestone.order_index))).scalars().all()
    assert len(ms) >= 1
    assert any(m.linked_gap_skill.lower() == "sql" for m in ms)
    assert all(m.title and m.linked_action_type in ("challenge","interview","resource") for m in ms)
    assert all(m.status == "not_started" for m in ms)


@pytest.mark.asyncio
async def test_E08b_background_generation_unexpected_failure_marks_failed_terminal_state():
    # contract: unexpected exception in background task -> mark_generation_failed persists terminal failed state
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["Python"], email_prefix="e08b")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill":"SQL","weight":0.9,"min_depth":"basic"}
    ])
    async with async_session() as db:
        gap = GapReport(snapshot_id=snapshot_id, target_role_id=role_id, gaps=[{"skill":"SQL","severity":"critical","reason":"missing","suggested_resource":"","matched":False}])
        db.add(gap)
        await db.commit()
        await db.refresh(gap)
        gap_id = gap.id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id==snapshot_id))).scalar_one()
        from backend.services.profile_merge import compute_merge
        merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)

    from backend.api.roadmap import _generate_roadmap_background
    with patch("backend.api.roadmap.run_roadmap_generation", new=AsyncMock(side_effect=RuntimeError("boom"))):
        await _generate_roadmap_background(gap_id, user_id, role_name, merged)

    async with async_session() as db:
        roadmap = (await db.execute(select(Roadmap).where(Roadmap.gap_report_id==gap_id))).scalar_one()
    assert roadmap.status == "failed"
    assert roadmap.error and "boom" in roadmap.error
    assert roadmap.version == "v1.0" or roadmap.version.startswith("v")

    # not pending forever; GET returns roadmap with failed status (not 404)
    async with _client() as client:
        res = await client.get(f"/api/roadmap/{gap_id}", headers=_auth(user_id, role_value))
    assert res.status_code == 200
    body = res.json()
    assert body["roadmap"]["status"] == "failed"
    assert body["roadmap"]["error"]


@pytest.mark.asyncio
async def test_E09_roadmap_regeneration_failure_preserves_progress_and_success_carries_matching():
    user_id, role_value, snapshot_id = await _seed_user_profile(skills=["Python"], email_prefix="e09")
    role_id, role_name = await _seed_role("Backend Engineer", [
        {"skill":"SQL","weight":0.9,"min_depth":"basic"},
        {"skill":"Docker","weight":0.7,"min_depth":"basic"},
    ])
    async with async_session() as db:
        gap = GapReport(snapshot_id=snapshot_id, target_role_id=role_id, gaps=[
            {"skill":"SQL","severity":"critical","reason":"missing","suggested_resource":"","matched":False},
            {"skill":"Docker","severity":"important","reason":"missing","suggested_resource":"","matched":False},
        ])
        db.add(gap)
        await db.commit()
        await db.refresh(gap)
        gap_id = gap.id
        snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.id==snapshot_id))).scalar_one()
        from backend.services.profile_merge import compute_merge
        merged = compute_merge(snap.github_data, snap.resume_data, snap.linkedin_data, snap.profile_data)

    # initial successful generation
    initial = json.dumps({"milestones":[
        {"title":"Learn SQL","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://sql.example.com/1","order_index":0,"estimated_hours":6},
        {"title":"Learn Docker","linked_gap_skill":"Docker","status":"not_started","linked_action_type":"resource","linked_action_id":"https://docker.example.com/1","order_index":1,"estimated_hours":4},
        {"title":"SQL practice","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://sql.example.com/2","order_index":2,"estimated_hours":3},
    ]})
    mock = AsyncMock(return_value=LLMResponse(content=initial, model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
    with patch("backend.services.roadmap.settings") as rs, patch("backend.services.roadmap.orchestrator.call_llm", mock):
        rs.openrouter_api_key = "test-key"
        async with async_session() as db:
            gap_obj = (await db.execute(select(GapReport).where(GapReport.id==gap_id))).scalar_one()
            from backend.services.roadmap import run_roadmap_generation
            roadmap = await run_roadmap_generation(db, user_id, gap_obj, merged, role_name, use_llm=True)
    async with async_session() as db:
        ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id).order_by(RoadmapMilestone.order_index))).scalars().all()
        assert len(ms) == 3
        sql_ms = [m for m in ms if m.title == "Learn SQL"][0]
        sql_id = sql_ms.id

    # mark selected milestone completed using actual endpoint
    async with _client() as client:
        pr = await client.patch(f"/api/roadmap/milestones/{sql_id}", json={"status":"done"}, headers=_auth(user_id, role_value))
    assert pr.status_code == 200, pr.text
    async with async_session() as db:
        roadmap_before = (await db.execute(select(Roadmap).where(Roadmap.id==roadmap.id))).scalar_one()
        before_version = roadmap_before.version
        before_ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id))).scalars().all()
        completed_before = {m.id for m in before_ms if m.status == "done"}
        assert sql_id in completed_before

    # simulate regeneration failure (real background wrapper failure path)
    from backend.api.roadmap import _generate_roadmap_background
    with patch("backend.api.roadmap.run_roadmap_generation", new=AsyncMock(side_effect=RuntimeError("regen failed"))):
        await _generate_roadmap_background(gap_id, user_id, role_name, merged)

    async with async_session() as db:
        roadmap_after_fail = (await db.execute(select(Roadmap).where(Roadmap.id==roadmap.id))).scalar_one()
        ms_after_fail = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id))).scalars().all()
    # existing usable roadmap content preserved
    assert len(ms_after_fail) == 3
    # earned progress survives
    sql_after_fail = [m for m in ms_after_fail if m.id == sql_id][0]
    assert sql_after_fail.status == "done"
    # failure status + error handled, version bumped
    assert roadmap_after_fail.status == "failed"
    assert roadmap_after_fail.error and "regen failed" in roadmap_after_fail.error
    assert roadmap_after_fail.version != before_version
    # no unintended duplicate roadmap/milestones
    async with async_session() as db:
        roadmap_count = len((await db.execute(select(Roadmap).where(Roadmap.gap_report_id==gap_id))).scalars().all())
        assert roadmap_count == 1

    # unrelated user/target data unchanged
    async with async_session() as db:
        gap_still = (await db.execute(select(GapReport).where(GapReport.id==gap_id))).scalar_one()
        assert gap_still.target_role_id == role_id

    # successful regeneration
    regenerated = json.dumps({"milestones":[
        {"title":"Learn SQL","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://sql.example.com/1","order_index":0,"estimated_hours":6},
        {"title":"Docker deep dive","linked_gap_skill":"Docker","status":"not_started","linked_action_type":"resource","linked_action_id":"https://docker.example.com/2","order_index":1,"estimated_hours":5},
        {"title":"SQL practice","linked_gap_skill":"SQL","status":"not_started","linked_action_type":"resource","linked_action_id":"https://sql.example.com/2","order_index":2,"estimated_hours":3},
    ]})
    mock2 = AsyncMock(return_value=LLMResponse(content=regenerated, model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
    with patch("backend.services.roadmap.settings") as rs, patch("backend.services.roadmap.orchestrator.call_llm", mock2):
        rs.openrouter_api_key = "test-key"
        async with async_session() as db:
            gap_obj = (await db.execute(select(GapReport).where(GapReport.id==gap_id))).scalar_one()
            from backend.services.roadmap import run_roadmap_generation
            roadmap2 = await run_roadmap_generation(db, user_id, gap_obj, merged, role_name, use_llm=True)

    assert roadmap2.status == "ready"
    assert roadmap2.error is None
    async with async_session() as db:
        ms2 = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id==roadmap.id).order_by(RoadmapMilestone.order_index))).scalars().all()
    # matching completed milestone retains progress by (skill,action_type,action_id) policy
    sql_after = [m for m in ms2 if m.linked_gap_skill=="SQL" and m.linked_action_id=="https://sql.example.com/1"]
    assert len(sql_after) == 1
    assert sql_after[0].status == "done"
    # newly introduced milestone not falsely completed
    docker_new = [m for m in ms2 if m.linked_action_id=="https://docker.example.com/2"]
    assert len(docker_new) == 1
    assert docker_new[0].status == "not_started"
    # no duplicate roadmaps
    async with async_session() as db:
        roadmap_count2 = len((await db.execute(select(Roadmap).where(Roadmap.gap_report_id==gap_id))).scalars().all())
        assert roadmap_count2 == 1
    # survives reload
    async with _client() as client:
        res = await client.get(f"/api/roadmap/{gap_id}", headers=_auth(user_id, role_value))
    assert res.status_code == 200
    b = res.json()
    assert b["roadmap"]["status"] == "ready"
    by_action = {m["linked_action_id"]: m for m in b["milestones"]}
    assert by_action["https://sql.example.com/1"]["status"] == "done"
    assert by_action["https://docker.example.com/2"]["status"] == "not_started"
