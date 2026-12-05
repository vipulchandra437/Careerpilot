"""DSA Studio queries: curated problems, filters, bookmarks, progress.

Only rows with ``source == "curated"`` are listed here, so LLM-generated
challenges (including old malformed ones) never appear in the studio. Stats and
submissions build on the same tables; nothing here runs user code.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.challenge import Bookmark, Challenge, UserProblemProgress

DIFFICULTY_ALIASES = {
    "easy": "beginner",
    "medium": "intermediate",
    "hard": "advanced",
    "beginner": "beginner",
    "intermediate": "intermediate",
    "advanced": "advanced",
}


def public_tests(challenge: Challenge) -> list[dict]:
    return [
        {"name": test.get("name", ""), "stdin": test.get("stdin", ""), "expected": test.get("expected", "")}
        for test in (challenge.test_cases or [])
        if not test.get("hidden")
    ]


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


async def _bookmark_ids(db: AsyncSession, user_id: str) -> set[str]:
    rows = (await db.execute(
        select(Bookmark.challenge_id).where(Bookmark.user_id == user_id)
    )).scalars().all()
    return set(rows)


async def list_problems(
    db: AsyncSession,
    *,
    user_id: str,
    query: str | None = None,
    difficulty: str | None = None,
    topic: str | None = None,
    status: str = "all",
    bookmarked_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """List curated problems with filters, status and bookmark state.

    The bank is small, so status/bookmark filters run in Python after the base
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

    challenges = (await db.execute(stmt)).scalars().all()
    ids = [challenge.id for challenge in challenges]
    progress = await _progress_map(db, user_id, ids)
    bookmarks = await _bookmark_ids(db, user_id)

    rows: list[dict] = []
    for challenge in challenges:
        state = progress.get(challenge.id)
        item_status = state.status if state else "unsolved"
        is_bookmarked = challenge.id in bookmarks
        if status != "all" and item_status != status:
            continue
        if bookmarked_only and not is_bookmarked:
            continue
        rows.append({
            "id": challenge.id,
            "slug": challenge.slug,
            "number": challenge.problem_number,
            "title": challenge.title,
            "topics": [challenge.skill],
            "difficulty": challenge.difficulty,
            "status": item_status,
            "bookmarked": is_bookmarked,
        })

    start = max(0, offset)
    return rows[start:start + max(1, min(limit, 200))]


async def list_topics(db: AsyncSession) -> list[str]:
    rows = (await db.execute(
        select(Challenge.skill)
        .where(Challenge.source == "curated")
        .distinct()
        .order_by(func.lower(Challenge.skill))
    )).scalars().all()
    return [row for row in rows if row]


async def _find_problem(db: AsyncSession, slug_or_id: str) -> Challenge | None:
    challenge = (await db.execute(
        select(Challenge).where(Challenge.slug == slug_or_id)
    )).scalar_one_or_none()
    if challenge is None:
        challenge = (await db.execute(
            select(Challenge).where(Challenge.id == slug_or_id)
        )).scalar_one_or_none()
    if challenge is None or challenge.source != "curated":
        return None
    return challenge


async def get_problem(db: AsyncSession, *, user_id: str, slug_or_id: str) -> dict | None:
    challenge = await _find_problem(db, slug_or_id)
    if challenge is None:
        return None
    state = (await _progress_map(db, user_id, [challenge.id])).get(challenge.id)
    bookmarked = challenge.id in await _bookmark_ids(db, user_id)
    return {
        "id": challenge.id,
        "slug": challenge.slug,
        "number": challenge.problem_number,
        "title": challenge.title,
        "prompt": challenge.prompt,
        "function_signature": challenge.function_signature,
        "topics": [challenge.skill],
        "difficulty": challenge.difficulty,
        "expected_time_complexity": challenge.expected_time_complexity,
        "companies": challenge.companies or [],
        "hints": challenge.hints or [],
        "starter_code": challenge.starter_code,
        "starter_templates": challenge.starter_templates or {},
        "samples": public_tests(challenge),
        "status": state.status if state else "unsolved",
        "bookmarked": bookmarked,
    }


async def get_solution(db: AsyncSession, *, slug_or_id: str, language: str) -> str | None:
    challenge = await _find_problem(db, slug_or_id)
    if challenge is None:
        return None
    return (challenge.solutions or {}).get(language)


async def toggle_bookmark(db: AsyncSession, *, user_id: str, slug_or_id: str) -> bool | None:
    challenge = await _find_problem(db, slug_or_id)
    if challenge is None:
        return None
    existing = (await db.execute(
        select(Bookmark).where(
            Bookmark.user_id == user_id,
            Bookmark.challenge_id == challenge.id,
        )
    )).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        await db.commit()
        return False
    db.add(Bookmark(user_id=user_id, challenge_id=challenge.id))
    await db.commit()
    return True
