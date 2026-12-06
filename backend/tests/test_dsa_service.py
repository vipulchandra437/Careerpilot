"""DSA Studio service: curated listing, filters and public-sample exposure."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pytest_asyncio import fixture as asyncio_fixture
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.challenge import Challenge
from backend.sandbox.executor import RunResult
from backend.api.challenges import practice_stats
from backend.services.coding_challenges import submit_solution
from backend.services.dsa import get_problem, list_problems, list_topics, toggle_bookmark


@asyncio_fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


def _problem(pid, skill, difficulty, number, source="curated", test_cases=None):
    return Challenge(
        id=pid,
        target_role_id="general",
        skill=skill,
        difficulty=difficulty,
        title=f"Problem {pid}",
        prompt="prompt",
        function_signature="def solve():",
        starter_code="",
        language="python",
        test_cases=test_cases or [{"name": "public", "stdin": "1", "expected": "1"}],
        source=source,
        slug=pid,
        problem_number=number,
        hints=["hint"],
        solutions={"python": "print(1)"},
        starter_templates={"python": ""},
        companies=["Acme"],
    )


async def _seed(db):
    db.add_all([
        _problem("c1", "arrays", "beginner", 1, test_cases=[
            {"name": "public", "stdin": "1", "expected": "1"},
            {"name": "secret", "stdin": "2", "expected": "2", "hidden": True},
        ]),
        _problem("c2", "strings", "advanced", 2),
        _problem("g1", "arrays", "beginner", 3, source="generated"),
    ])
    await db.commit()


@pytest.mark.asyncio
async def test_list_shows_only_curated_with_filters(db):
    await _seed(db)

    rows = await list_problems(db, user_id="u1")
    assert [row["id"] for row in rows] == ["c1", "c2"]
    assert rows[0]["topics"] == ["arrays"]
    assert rows[0]["companies"] == ["Acme"]

    easy = await list_problems(db, user_id="u1", difficulty="easy")
    assert [row["id"] for row in easy] == ["c1"]

    arrays = await list_problems(db, user_id="u1", topic="arrays")
    assert [row["id"] for row in arrays] == ["c1"]


@pytest.mark.asyncio
async def test_topics_come_from_curated_skills(db):
    await _seed(db)
    assert await list_topics(db) == ["arrays", "strings"]


@pytest.mark.asyncio
async def test_problem_exposes_public_samples_only(db):
    await _seed(db)
    problem = await get_problem(db, user_id="u1", slug_or_id="c1")

    assert problem is not None
    assert problem["id"] == "c1"
    assert problem["topics"] == ["arrays"]
    assert [sample["name"] for sample in problem["samples"]] == ["public"]


@pytest.mark.asyncio
async def test_submit_marks_problem_solved(db):
    await _seed(db)
    challenge = await db.get(Challenge, "c1")
    passes = RunResult({}, {"tests": [{"name": "public", "passed": True}]})
    with patch("backend.services.coding_challenges.run_code", return_value=passes):
        await submit_solution(db, user_id="u1", challenge=challenge, code="print(1)")

    solved = await list_problems(db, user_id="u1", status="solved")
    assert [row["id"] for row in solved] == ["c1"]


@pytest.mark.asyncio
async def test_practice_stats_returns_heatmap_and_daily_challenge(db):
    await _seed(db)
    stats = await practice_stats(user=SimpleNamespace(id="u1"), db=db)

    assert stats["problemCount"] == 2
    assert len(stats["heatmap"]) == 7
    assert stats["dailyChallenge"]["slug"] in {"c1", "c2"}


@pytest.mark.asyncio
async def test_toggle_bookmark_round_trip(db):
    await _seed(db)
    assert await toggle_bookmark(db, user_id="u1", slug_or_id="c1") is True
    assert [row["id"] for row in await list_problems(db, user_id="u1", bookmarked_only=True)] == ["c1"]
    assert await toggle_bookmark(db, user_id="u1", slug_or_id="c1") is False
    assert await list_problems(db, user_id="u1", bookmarked_only=True) == []
