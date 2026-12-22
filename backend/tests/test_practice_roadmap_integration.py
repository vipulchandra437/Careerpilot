import pytest
import pytest_asyncio
from unittest.mock import patch
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import select

from backend.database import Base
from backend.models.user import User  # noqa
from backend.models.profile import ProfileSnapshot  # noqa
from backend.models.target_role import TargetRoleProfile  # noqa
from backend.models.gap import GapReport  # noqa
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.models.challenge import Challenge, UserProblemProgress
from backend.services.coding_challenges import submit_solution
from types import SimpleNamespace


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine('sqlite+aiosqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


def _ok_result():
    return SimpleNamespace(all_passed=True, tests=[{"name":"t1","passed":True,"stdout":"ok","stderr":"","timed_out":False,"exit_code":0,"expected":"1","actual":"1"}], error=None)


def _fail_result():
    return SimpleNamespace(all_passed=False, tests=[{"name":"t1","passed":False,"stdout":"","stderr":"","timed_out":False,"exit_code":0,"expected":"1","actual":"2"}], error=None)


@pytest.mark.asyncio
async def test_submit_passes_and_marks_linked_milestone_done(db):
    ch = Challenge(id='c1', target_role_id='t1', skill='sql', difficulty='beginner', title='SQL', prompt='p', function_signature='def f():', starter_code='', test_cases=[{"input":"1","expected":"1"}], language='python', source='curated')
    db.add(ch)
    roadmap = Roadmap(id='r1', user_id='u1', gap_report_id='g1', version='v1.0', status='ready')
    db.add(roadmap)
    await db.flush()
    ms = RoadmapMilestone(id='m1', roadmap_id='r1', title='Learn SQL', linked_gap_skill='sql', status='not_started', linked_action_type='challenge', linked_action_id='c1', order_index=0)
    db.add(ms)
    await db.commit()

    with patch('backend.services.coding_challenges.run_code', return_value=_ok_result()):
        attempt = await submit_solution(db, user_id='u1', challenge=ch, code='print(1)', language='python', roadmap_milestone_id='m1')

    assert attempt.status == 'passed'
    ms2 = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.id == 'm1'))).scalar_one()
    assert ms2.status == 'done'
    prog = (await db.execute(select(UserProblemProgress).where(UserProblemProgress.user_id == 'u1', UserProblemProgress.challenge_id == 'c1'))).scalar_one()
    assert prog.status == 'solved'


@pytest.mark.asyncio
async def test_failed_submit_does_not_mark_milestone_done(db):
    ch = Challenge(id='c2', target_role_id='t1', skill='sql', difficulty='beginner', title='SQL2', prompt='p', function_signature='def f():', starter_code='', test_cases=[{"input":"1","expected":"1"}], language='python', source='curated')
    db.add(ch)
    roadmap = Roadmap(id='r2', user_id='u1', gap_report_id='g2', version='v1.0', status='ready')
    db.add(roadmap)
    await db.flush()
    db.add(RoadmapMilestone(id='m2', roadmap_id='r2', title='Learn SQL', linked_gap_skill='sql', status='not_started', linked_action_type='challenge', linked_action_id='c2', order_index=0))
    await db.commit()

    with patch('backend.services.coding_challenges.run_code', return_value=_fail_result()):
        attempt = await submit_solution(db, user_id='u1', challenge=ch, code='bad', language='python', roadmap_milestone_id='m2')

    assert attempt.status == 'failed'
    ms2 = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.id == 'm2'))).scalar_one()
    assert ms2.status == 'not_started'


@pytest.mark.asyncio
async def test_unrelated_challenge_does_not_complete_milestone(db):
    ch = Challenge(id='c3', target_role_id='t1', skill='docker', difficulty='beginner', title='Docker', prompt='p', function_signature='def f():', starter_code='', test_cases=[{"input":"1","expected":"1"}], language='python', source='curated')
    db.add(ch)
    roadmap = Roadmap(id='r3', user_id='u1', gap_report_id='g3', version='v1.0', status='ready')
    db.add(roadmap)
    await db.flush()
    db.add(RoadmapMilestone(id='m3', roadmap_id='r3', title='Learn SQL', linked_gap_skill='sql', status='not_started', linked_action_type='challenge', linked_action_id='other', order_index=0))
    await db.commit()

    # no milestone_id passed (unrelated) - should not affect milestone
    with patch('backend.services.coding_challenges.run_code', return_value=_ok_result()):
        attempt = await submit_solution(db, user_id='u1', challenge=ch, code='ok', language='python', roadmap_milestone_id=None)

    assert attempt.status == 'passed'
    ms2 = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.id == 'm3'))).scalar_one()
    assert ms2.status == 'not_started'
