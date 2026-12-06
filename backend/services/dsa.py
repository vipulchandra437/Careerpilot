"""DSA Studio queries: curated problems, filters, and progress.

Only rows from the seeded ``challenges`` table with ``source == "curated"`` are
listed here (MEMORY D1/D2), so LLM-generated challenges never appear in the
studio. Nothing here runs user code; execution stays on the challenge routes.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.challenge import Challenge, UserProblemProgress

DIFFICULTY_ALIASES = {
    "easy": "beginner",
    "medium": "intermediate",
    "hard": "advanced",
    "beginner": "beginner",
    "intermediate": "intermediate",
    "advanced": "advanced",
}


async def _progress_map(db: AsyncSession, user_id: str, ids: list[str]) -> dict[str, UserProblemProgress]:
    if not ids:
        return {}
    rows = (await db.execute(
        select(UserProblemProgress).where(
            UserProblemProgress.user_id == user_id,
            UserProblemProgress.challenge_id.in_(ids),
        )
    )).scalars().all()
    return {row.challenge_id: row for row in rows}



async def list_problems(
    db: AsyncSession,
    *,
    user_id: str,
    query: str | None = None,
    difficulty: str | None = None,
    topic: str | None = None,
    status: str = "all",
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """List curated problems with filters and status.

    The bank is small, so status filters run in Python after the base
    query; this keeps the join logic simple and still correct for pagination.
    """
    stmt = select(Challenge).where(Challenge.source == "curated")
    if query:
        stmt = stmt.where(Challenge.title.ilike(f"%{query.strip()}%"))
    if difficulty and difficulty != "all":
        level = DIFFICULTY_ALIASES.get(difficulty.lower(), difficulty.lower())
        stmt = stmt.where(Challenge.difficulty == level)
    if topic and topic != "all":
        stmt = stmt.where(Challenge.skill == topic)
    stmt = stmt.order_by(Challenge.problem_number.asc(), Challenge.created_at.asc())

    problems = (await db.execute(stmt)).scalars().all()
    ids = [problem.id for problem in problems]
    progress = await _progress_map(db, user_id, ids)

    rows: list[dict] = []
    for problem in problems:
        state = progress.get(problem.id)
        item_status = state.status if state else "unsolved"
        if status != "all" and item_status != status:
            continue
        rows.append({
            "id": problem.id,
            "slug": problem.slug,
            "number": problem.problem_number,
            "title": problem.title,
            "topics": [problem.skill] if problem.skill else [],
            "difficulty": problem.difficulty,
            "companies": problem.companies or [],
            "status": item_status,
        })

    start = max(0, offset)
    return rows[start:start + max(1, min(limit, 200))]


async def list_topics(db: AsyncSession) -> list[str]:
    """Return distinct skills used by the curated bank (the studio's topics)."""
    rows = (await db.execute(
        select(Challenge.skill)
        .where(Challenge.source == "curated")
        .distinct()
        .order_by(func.lower(Challenge.skill))
    )).scalars().all()
    return [row for row in rows if row]


async def _find_problem(db: AsyncSession, slug_or_id: str) -> Challenge | None:
    """Look up a curated problem by slug first, then by id."""
    problem = (await db.execute(
        select(Challenge).where(
            Challenge.slug == slug_or_id,
            Challenge.source == "curated",
        )
    )).scalar_one_or_none()
    if problem is not None:
        return problem
    return (await db.execute(
        select(Challenge).where(
            Challenge.id == slug_or_id,
            Challenge.source == "curated",
        )
    )).scalar_one_or_none()


async def get_problem(db: AsyncSession, *, user_id: str, slug_or_id: str) -> dict | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    state = (await _progress_map(db, user_id, [problem.id])).get(problem.id)
    # Public samples only: hidden expected output must never reach the browser.
    samples = [
        {
            "name": test.get("name", ""),
            "stdin": test.get("stdin", ""),
            "expected": test.get("expected", ""),
        }
        for test in (problem.test_cases or [])
        if not test.get("hidden")
    ]
    return {
        "id": problem.id,
        "slug": problem.slug,
        "number": problem.problem_number,
        "title": problem.title,
        "prompt": problem.prompt,
        "function_signature": problem.function_signature,
        "topics": [problem.skill] if problem.skill else [],
        "difficulty": problem.difficulty,
        "expected_time_complexity": problem.expected_time_complexity,
        "companies": problem.companies or [],
        "hints": problem.hints or [],
        "starter_code": problem.starter_code,
        "starter_templates": problem.starter_templates or {},
        "samples": samples,
        "status": state.status if state else "unsolved",
    }


async def get_solution(db: AsyncSession, *, slug_or_id: str, language: str) -> str | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    return (problem.solutions or {}).get(language)

