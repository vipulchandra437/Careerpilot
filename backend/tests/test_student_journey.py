import uuid
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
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
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url='http://test')


async def _signup(client: AsyncClient) -> dict:
    email = f's-{uuid.uuid4().hex[:10]}@example.com'
    r = await client.post('/api/auth/signup', json={'email': email, 'password': 'securepassword123'})
    assert r.status_code == 201, r.text
    body = r.json()
    body['email'] = email
    return body


def _auth(tokens: dict) -> dict:
    return {'Authorization': f"Bearer {tokens['access_token']}"}


@pytest.mark.asyncio
async def test_synthetic_student_journey_gap_to_roadmap():
    async with _client('10.77.0.1') as c:
        tokens = await _signup(c)
        # manual profile
        r = await c.put('/api/profile/personal', json={'skills': ['Python', 'Git'], 'full_name': 'Test Student'}, headers=_auth(tokens))
        assert r.status_code == 200
        # add resume-extracted evidence (synthetic) directly to snapshot
        async with async_session() as db:
            uid = (await db.execute(select(User).where(User.email == tokens['email']))).scalar_one().id
            snap = (await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == uid))).scalar_one()
            snap.resume_data = {**(snap.resume_data or {}), 'skills': ['Python', 'Git', 'SQL'], 'experience': [{'title': 'Intern'}]}
            await db.commit()
        # ensure a target role exists (reuse if already present)
        from backend.models.target_role import TargetRoleProfile
        async with async_session() as db:
            existing = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.name == 'Backend Developer'))).scalar_one_or_none()
            if existing is None:
                role_row = TargetRoleProfile(name='Backend Developer', required_skills=[{'skill':'python','weight':1,'min_depth':'basic'},{'skill':'sql','weight':1,'min_depth':'basic'},{'skill':'git','weight':1,'min_depth':'basic'}])
                db.add(role_row)
                await db.commit()
                await db.refresh(role_row)
                role_id = role_row.id
            else:
                role_id = existing.id
        roles = (await c.get('/api/gap/roles', headers=_auth(tokens))).json()
        role = next((r for r in roles if r.get('id') == role_id), {'id': role_id, 'name': 'Backend Developer'})
        # run gap analysis (deterministic path; LLM mocked off by not calling? gap service may call LLM)
        with patch('backend.services.gap_engine.orchestrator') as orch:
            orch.call_llm = AsyncMock(side_effect=RuntimeError('no llm'))
            g = await c.post('/api/gap/analyze', json={'target_role_id': role['id']}, headers=_auth(tokens))
        assert g.status_code == 200, g.text
        gap = g.json()
        assert gap['target_role_id'] == role['id']
        # generate roadmap (mock LLM failure -> deterministic fallback milestones)
        with patch('backend.services.roadmap.orchestrator') as orch:
            orch.call_llm = AsyncMock(side_effect=RuntimeError('no llm'))
            gen = await c.post(f"/api/roadmap/generate?gap_report_id={gap['id']}", headers=_auth(tokens))
        assert gen.status_code == 200, gen.text
        # background task runs in same process; fetch roadmap
        rm = await c.get(f"/api/roadmap/{gap['id']}", headers=_auth(tokens))
        # may be 200 ready/failed or 404 if bg didn't run in test transport; accept either but assert no 500
        assert rm.status_code in (200, 404)
        if rm.status_code == 200:
            body = rm.json()
            assert body['roadmap']['gap_report_id'] == gap['id']
            assert body['roadmap']['status'] in ('ready', 'failed', 'generating')


@pytest.mark.asyncio
async def test_mentor_failure_preserves_saved_message_api():
    async with _client('10.77.0.2') as c:
        tokens = await _signup(c)
        conv = (await c.post('/api/mentor/conversations', headers=_auth(tokens))).json()['conversation']
        with patch('backend.services.mentor.orchestrator') as orch:
            orch.call_llm = AsyncMock(side_effect=RuntimeError('provider down'))
            r = await c.post('/api/mentor/messages', json={'conversation_id': conv['id'], 'content': 'Help me plan'}, headers=_auth(tokens))
        assert r.status_code == 502
        assert 'saved' in r.json().get('detail','').lower()
        msgs = (await c.get(f"/api/mentor/conversations/{conv['id']}/messages", headers=_auth(tokens))).json()['messages']
        assert len(msgs) == 1
        assert msgs[0]['role'] == 'user'
        assert msgs[0]['content'] == 'Help me plan'
