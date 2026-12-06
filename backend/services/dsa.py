"""DSA Studio queries: curated + LeetCode catalog problems, filters, and progress.

Curated rows (source == "curated") are runnable in the sandbox. LeetCode catalog
rows (source == "leetcode") are browse-only metadata (no copied statements) that
link to leetCode. LLM-generated challenges never appear here.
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
    """List DSA problems (curated + LeetCode catalog) with filters and status."""
    stmt = select(Challenge).where(Challenge.source.in_(["curated", "leetcode"]))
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
            "source": problem.source,
            "runnable": problem.source == "curated",
            "leetcode_url": f"https://leetcode.com/problems/{problem.slug}/" if problem.source == "leetcode" and problem.slug else None,
        })

    start = max(0, offset)
    return rows[start:start + max(1, min(limit, 5000))]


async def list_topics(db: AsyncSession) -> list[str]:
    """Return distinct skills used by the DSA bank (the studio's topics)."""
    rows = (await db.execute(
        select(Challenge.skill)
        .where(Challenge.source.in_(["curated", "leetcode"]))
        .distinct()
        .order_by(func.lower(Challenge.skill))
    )).scalars().all()
    return [row for row in rows if row]


async def _find_problem(db: AsyncSession, slug_or_id: str) -> Challenge | None:
    """Look up a problem (curated or leetcode catalog) by slug first, then by id."""
    for field in (Challenge.slug, Challenge.id):
        problem = (await db.execute(
            select(Challenge).where(
                field == slug_or_id,
                Challenge.source.in_(["curated", "leetcode"]),
            )
        )).scalar_one_or_none()
        if problem is not None:
            return problem
    return None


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
    runnable = problem.source == "curated" and bool(problem.test_cases)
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
        "source": problem.source,
        "runnable": runnable,
        "leetcode_url": f"https://leetcode.com/problems/{problem.slug}/" if problem.source == "leetcode" and problem.slug else None,
    }


async def get_solution(db: AsyncSession, *, slug_or_id: str, language: str) -> str | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    return (problem.solutions or {}).get(language)

