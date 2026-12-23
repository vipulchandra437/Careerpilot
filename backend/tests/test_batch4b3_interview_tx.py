"""Batch 4B-3 closure: interview transaction safety (M3).

File-backed disposable SQLite, mocked provider. Covers:
- T01 concurrent answers on one session: no lost answers, unique order indexes, quota = admitted calls.
- T02 duplicate identical answer submission: recorded behavior (no replay idempotency claim).
- T03 session ownership: another user cannot answer.
- T04 provider failure after answer persistence: answer + fallback follow-up, degraded.
- T05 recovery: a later answer works after a degraded one.
- T06 one quota slot per answer invocation.
"""
import asyncio
import uuid
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.user import User
from backend.services.interviews import get_session, get_turns, start_session, submit_answer
from backend.tests.test_ai_quota_concurrency import _count_quota, _fake_client


@pytest_asyncio.fixture
async def env(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'tx.db').as_posix()}", connect_args={"timeout": 30})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield maker
    await engine.dispose()


async def _user(maker) -> str:
    uid = str(uuid.uuid4())
    async with maker() as s:
        s.add(User(id=uid, email=f"tx-{uid[:8]}@example.com", password_hash="x"))
        await s.commit()
    return uid


def _ai(maker, client, limit=10):
    class _Ctx:
        def __enter__(self):
            self._p1 = patch("backend.database.async_session", maker)
            self._p2 = patch("backend.ai.orchestrator.settings", _settings_obj(limit))
            self._p3 = patch.object(Orchestrator, "_get_client", lambda self: client)
            self._p1.start()
            self._p2.start()
            self._p3.start()

        def __exit__(self, *exc):
            self._p3.stop()
            self._p2.stop()
            self._p1.stop()
    return _Ctx()


def _settings_obj(limit=10):
    from types import SimpleNamespace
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


async def _start(maker, uid, client):
    with _ai(maker, client):
        async with maker() as db:
            sess = await start_session(db, uid, "technical")
    return sess.id


@pytest.mark.asyncio
async def test_T01_concurrent_answers_no_lost_data_unique_order(env):
    maker = env
    uid = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, uid, opener)
    client, comp = _fake_client(delay=0.05)
    with _ai(maker, client):
        async def answer(txt):
            async with maker() as db:
                return await submit_answer(db, sid, uid, txt)
        results = await asyncio.gather(answer("Answer A"), answer("Answer B"), return_exceptions=True)
    async with maker() as db:
        turns = await get_turns(db, await get_session(db, sid, uid))
        quota = await _count_quota(db, uid, __import__("datetime").datetime.now(__import__("datetime").timezone.utc).date())
    errors = [r for r in results if isinstance(r, Exception)]
    students = [t.content for t in turns if t.role == "student"]
    indexes = [t.order_index for t in turns]
    # No lost answers and no duplicate transcript positions.
    assert sorted(students) == ["Answer A", "Answer B"], (students, errors)
    assert len(indexes) == len(set(indexes)), indexes
    # One admission per logical answer invocation.
    assert quota == 1 + len([r for r in results if not isinstance(r, Exception)])
    assert comp.calls == len([r for r in results if not isinstance(r, Exception)])


@pytest.mark.asyncio
async def test_T02_duplicate_identical_answer_is_not_deduplicated(env):
    maker = env
    uid = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, uid, opener)
    client, _ = _fake_client()
    with _ai(maker, client):
        async with maker() as db:
            await submit_answer(db, sid, uid, "same answer")
        async with maker() as db:
            await submit_answer(db, sid, uid, "same answer")
    async with maker() as db:
        turns = await get_turns(db, await get_session(db, sid, uid))
    # Recorded behavior: each submission is a new turn (no replay idempotency).
    assert len([t for t in turns if t.role == "student" and t.content == "same answer"]) == 2


@pytest.mark.asyncio
async def test_T03_answer_ownership_enforced(env):
    maker = env
    owner = await _user(maker)
    other = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, owner, opener)
    client, _ = _fake_client()
    with _ai(maker, client):
        async with maker() as db:
            with pytest.raises(KeyError):
                await submit_answer(db, sid, other, "intruder")


@pytest.mark.asyncio
async def test_T04_provider_failure_after_answer_persisted(env):
    maker = env
    uid = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, uid, opener)
    fail, _ = _fake_client(effects=[RuntimeError("down")])
    with _ai(maker, fail):
        async with maker() as db:
            sess, follow_up, degraded = await submit_answer(db, sid, uid, "kept answer")
    assert degraded is True
    assert follow_up and "?" in follow_up
    async with maker() as db:
        turns = await get_turns(db, await get_session(db, sid, uid))
        assert any(t.role == "student" and t.content == "kept answer" for t in turns)
        assert any(t.role == "interviewer" and t.content == follow_up for t in turns)


@pytest.mark.asyncio
async def test_T05_recovery_after_degraded_answer(env):
    maker = env
    uid = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, uid, opener)
    fail, _ = _fake_client(effects=[RuntimeError("down")])
    with _ai(maker, fail):
        async with maker() as db:
            await submit_answer(db, sid, uid, "first")
    ok, comp = _fake_client()
    with _ai(maker, ok):
        async with maker() as db:
            _, follow_up, degraded = await submit_answer(db, sid, uid, "second")
    assert degraded is False
    assert comp.calls == 1
    assert follow_up


@pytest.mark.asyncio
async def test_T06_one_quota_slot_per_answer(env):
    maker = env
    uid = await _user(maker)
    opener, _ = _fake_client()
    sid = await _start(maker, uid, opener)
    client, _ = _fake_client()
    with _ai(maker, client):
        async with maker() as db:
            before = await _count_quota(db, uid, __import__("datetime").datetime.now(__import__("datetime").timezone.utc).date())
            await submit_answer(db, sid, uid, "answer")
            after = await _count_quota(db, uid, __import__("datetime").datetime.now(__import__("datetime").timezone.utc).date())
    assert after == before + 1
