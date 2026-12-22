import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import select

from backend.database import Base
from backend.models import User, ProfileSnapshot, GapReport, TargetRoleProfile  # noqa
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.services.roadmap import mark_generation_failed, run_roadmap_generation


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine('sqlite+aiosqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_mark_generation_failed_bumps_existing_version(db):
    roadmap = Roadmap(user_id='u1', gap_report_id='g1', version='v1.0', status='ready')
    db.add(roadmap)
    await db.commit()
    failed = await mark_generation_failed(db, 'g1', 'u1', 'boom')
    assert failed.status == 'failed'
    assert failed.version == 'v2.0'
    assert failed.error == 'boom'


@pytest.mark.asyncio
async def test_mark_generation_failed_new_roadmap_stays_v1(db):
    failed = await mark_generation_failed(db, 'g-new', 'u1', 'first fail')
    assert failed.status == 'failed'
    assert failed.version == 'v1.0'


@pytest.mark.asyncio
async def test_regenerate_after_failure_preserves_progress_on_matching_action(db):
    # existing roadmap with a completed milestone whose action matches fallback output
    roadmap = Roadmap(user_id='u1', gap_report_id='g1', version='v1.0', status='ready')
    db.add(roadmap)
    await db.flush()
    # fallback for critical sql uses challenge action sql-queries
    db.add(RoadmapMilestone(roadmap_id=roadmap.id, title='Learn SQL', linked_gap_skill='sql', status='done',
                            linked_action_type='challenge', linked_action_id='sql-queries', order_index=0))
    await db.commit()

    failed = await mark_generation_failed(db, 'g1', 'u1', 'oops')
    assert failed.version == 'v2.0'
    assert failed.status == 'failed'

    gap = GapReport(id='g1', snapshot_id='s1', target_role_id='t1', gaps=[{'skill':'sql','severity':'critical','reason':'missing','matched':False}])
    db.add(gap)
    await db.commit()
    from backend.services.profile_merge import MergedProfile
    merged = MergedProfile(skills=[], experience=[], education=[], projects=[], languages_used={})
    regen = await run_roadmap_generation(db, user_id='u1', gap_report=gap, merged=merged, target_role_name='Backend', use_llm=False)
    assert regen.status == 'ready'
    ms = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == regen.id))).scalars().all()
    sql = [m for m in ms if m.linked_gap_skill == 'sql']
    assert sql
    assert any(m.status == 'done' for m in sql)
