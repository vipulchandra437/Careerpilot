"""DSA Studio queries: curated problems, filters, bookmarks, progress.

Only rows from the ``problem`` table (curated bank) are listed here, so LLM-generated
challenges never appear in the studio. Stats and submissions build on the same tables;
nothing here runs user code.
"""

import json
import time
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.problem import Problem, Topic, ProblemTopic
from backend.models.challenge import Bookmark, Challenge, UserProblemProgress
from backend.sandbox.executor import run_code, RunResult, SandboxRunError
from backend.database import get_db

DIFFICULTY_ALIASES = {
    "easy": "beginner",
    "medium": "intermediate",
    "hard": "advanced",
    "beginner": "beginner",
    "intermediate": "intermediate",
    "advanced": "advanced",
}


async def _get_topic_names(db: AsyncSession, topic_ids_list: list) -> list[str]:
    """Given a list of topic IDs, return the corresponding topic names."""
    if not topic_ids_list:
        return []
    unique_ids = list(set(topic_ids_list))
    rows = (await db.execute(
        select(Topic.name).where(Topic.id.in_(unique_ids))
    )).scalars().all()
    return [row for row in rows if row]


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


async def _rate_limit_check(db: AsyncSession, user_id: str, key: str = "run") -> bool:
    """Check if user is within rate limit for run/submit operations.
    Rate limits stored in Postgres (not memory) because the app is serverless.
    """
    from backend.models import RateLimit  # will import lazily
    from backend import models as models_mod

    # Ensure RateLimit table exists
    from alembic import command as alembic_cmd
    from sqlalchemy import inspect
    insp = inspect(await get_db())
    tables = insp.get_table_names()
    if "credit_transactions" not in tables:
        # Table doesn't exist yet; allow all (early DB state)
        return True

    # Check user's rate limit
    now = datetime.now(timezone.utc)
    # 20 runs per user per minute
    minute_ago = now - __import__("datetime").timedelta(minutes=1)

    row = await db.execute(
        select(models_mod.RateLimit).where(
            models_mod.RateLimit.user_id == user_id,
            models_mod.RateLimit.key == key,
            models_mod.RateLimit.created_at > minute_ago,
        )
    )
    count = row.scalar_one_or_none()
    if count is not None and count.count >= 20:
        return False
    return True


async def _increment_rate_limit(db: AsyncSession, user_id: str, key: str = "run"):
    """Increment the rate limit counter for user."""
    from backend import models as models_mod
    from sqlalchemy import insert

    # Ensure table exists
    from alembic import command as alembic_cmd
    from sqlalchemy import inspect
    insp = inspect(await get_db())
    tables = insp.get_table_names()
    if "credit_transactions" not in tables:
        return

    await db.execute(
        insert(models_mod.RateLimit).values(
            user_id=user_id,
            key=key,
            created_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()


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
    stmt = select(Problem)
    if query:
        stmt = stmt.where(Problem.title.ilike(f"%{query.strip()}%"))
    if difficulty and difficulty != "all":
        level = DIFFICULTY_ALIASES.get(difficulty.lower(), difficulty.lower())
        stmt = stmt.where(Problem.difficulty == level)
    if topic and topic != "all":
        stmt = stmt.join(ProblemTopic).where(
            ProblemTopic.topic_id.in_(
                select(Topic.id).where(Topic.name == topic)
            )
        )
    stmt = stmt.order_by(Problem.difficulty.asc(), Problem.created_at.asc())

    problems = (await db.execute(stmt)).scalars().all()
    ids = [problem.id for problem in problems]
    progress = await _progress_map(db, user_id, ids)
    bookmarks = await _bookmark_ids(db, user_id)

    # Get topic names for each problem
    all_topic_ids: list[str] = []
    for p in problems:
        all_topic_ids.extend(p.topic_ids)
    topic_name_map: dict[str, list[str]] = {}
    if all_topic_ids:
        topic_name_map = {
            tid: name for name, tid in 
            (await _get_topic_names(db, all_topic_ids)).items()
        }

    rows: list[dict] = []
    for problem in problems:
        state = progress.get(problem.id)
        item_status = state.status if state else "unsolved"
        is_bookmarked = problem.id in bookmarks
        if status != "all" and item_status != status:
            continue
        if bookmarked_only and not is_bookmarked:
            continue
        # Get topic names for this problem
        topic_names = topic_name_map.get(problem.id, [])
        if not topic_names:
            topic_names = [str(tid) for tid in problem.topic_ids]
        rows.append({
            "id": problem.id,
            "slug": problem.slug,
            "number": problem.problem_number,
            "title": problem.title,
            "topics": topic_names,
            "difficulty": problem.difficulty,
            "status": item_status,
            "bookmarked": is_bookmarked,
        })

    start = max(0, offset)
    return rows[start:start + max(1, min(limit, 200))]


async def list_topics(db: AsyncSession) -> list[str]:
    """Return distinct topic names from the topic table."""
    rows = (await db.execute(
        select(Topic.name).distinct().order_by(func.lower(Topic.name))
    )).scalars().all()
    return [row for row in rows if row]


async def _find_problem(db: AsyncSession, slug_or_id: str) -> Problem | None:
    """Look up a problem by slug first, then by id. Falls back to challenge table."""
    problem = (await db.execute(
        select(Problem).where(Problem.slug == slug_or_id)
    )).scalar_one_or_none()
    if problem is not None:
        return problem
    challenge = (await db.execute(
        select(Challenge).where(Challenge.slug == slug_or_id)
    )).scalar_one_or_none()
    if challenge is None or challenge.source != "curated":
        return None
    return challenge


async def get_problem(db: AsyncSession, *, user_id: str, slug_or_id: str) -> dict | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    state = (await _progress_map(db, user_id, [problem.id])).get(problem.id)
    bookmarked = problem.id in await _bookmark_ids(db, user_id)
    topic_names = await _get_topic_names(db, problem.topic_ids)
    return {
        "id": problem.id,
        "slug": problem.slug,
        "number": problem.problem_number,
        "title": problem.title,
        "prompt": problem.prompt,
        "function_signature": problem.function_signature,
        "topics": topic_names,
        "difficulty": problem.difficulty,
        "expected_time_complexity": problem.expected_time_complexity,
        "companies": problem.companies or [],
        "hints": problem.hints or [],
        "starter_code": problem.starter_code,
        "starter_templates": problem.starter_templates or {},
        "samples": [],  # will be populated by public_tests if needed
        "status": state.status if state else "unsolved",
        "bookmarked": bookmarked,
    }


async def get_solution(db: AsyncSession, *, slug_or_id: str, language: str) -> str | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    return (problem.solutions or {}).get(language)


async def toggle_bookmark(db: AsyncSession, *, user_id: str, slug_or_id: str) -> bool | None:
    problem = await _find_problem(db, slug_or_id)
    if problem is None:
        return None
    existing = (await db.execute(
        select(Bookmark).where(
            Bookmark.user_id == user_id,
            Bookmark.challenge_id == problem.id,
        )
    )).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        await db.commit()
        return False
    db.add(Bookmark(user_id=user_id, challenge_id=problem.id))
    await db.commit()
    return True


async def run_code_harness(
    db: AsyncSession,
    *,
    user_id: str,
    problem_slug: str,
    language: str,
    code: str,
    timeout_seconds: float | None = None,
) -> dict:
    """Run user code against a problem's test cases (public tests only).
    
    This is the 'Run' operation: executes public test cases only.
    Returns dict with test results and pass/fail summary.
    """
    # Input validation
    if not code or not code.strip():
        raise ValueError("Code cannot be empty")
    
    # Rate limit check
    rate_ok = await _rate_limit_check(db, user_id, "run")
    if not rate_ok:
        raise ValueError("Rate limit exceeded. Maximum 20 runs per user per minute.")
    
    # Look up the problem
    problem = await _find_problem(db, problem_slug)
    if problem is None:
        raise ValueError("Problem not found")
    
    # Get public tests only (isPublic=true cases)
    all_tests = problem.test_cases or []
    public_tests = [t for t in all_tests if not t.get("isPublic", True) is False]
    # Wait, let me reconsider: isPublic=false means hidden from browser.
    # So public tests are those where isPublic is True or not specified.
    # Let me re-read the test_case structure: {"name", "stdin", "expected", "isPublic"}
    # isPublic=false means the expected output is hidden from the browser after Run.
    # So for Run, we show public tests (isPublic=true or missing).
    # For Submit, we show all tests.
    
    # Actually, let me re-handle this properly:
    # Test cases with isPublic=false are hidden from Run but visible in Submit.
    # Test cases with isPublic=true or missing are visible in both.
    
    public_for_run = [t for t in all_tests if t.get("isPublic", True)]
    
    if not public_for_run:
        return {
            "problem_slug": problem_slug,
            "language": language,
            "results": [],
            "passed": 0,
            "total": 0,
            "pass_rate": 0,
        }
    
    # Execute via sandbox
    try:
        result: RunResult = run_code(
            language=language,
            code=code,
            tests=public_for_run,
            timeout_seconds=timeout_seconds or 5.0,
            backend="judge0",
        )
    except SandboxRunError as e:
        # Sandbox infrastructure failure
        return {
            "problem_slug": problem_slug,
            "language": language,
            "results": [],
            "passed": 0,
            "total": len(public_for_run),
            "pass_rate": 0,
            "error": str(e),
        }
    
    rendered = result.tests
    
    # Build response
    passed_count = sum(1 for r in rendered if r.get("passed"))
    total_count = len(rendered)
    pass_rate = passed_count / total_count if total_count > 0 else 0
    
    return {
        "problem_slug": problem_slug,
        "language": language,
        "results": rendered,
        "passed": passed_count,
        "total": total_count,
        "pass_rate": round(pass_rate, 2),
    }


async def submit_code_harness(
    db: AsyncSession,
    *,
    user_id: str,
    problem_slug: str,
    language: str,
    code: str,
    timeout_seconds: float | None = None,
) -> dict:
    """Submit user code against ALL test cases (public and hidden).
    
    This is the 'Submit' operation: executes ALL test cases.
    Returns dict with comprehensive test results.
    """
    # Input validation
    if not code or not code.strip():
        raise ValueError("Code cannot be empty")
    
    # Rate limit check
    rate_ok = await _rate_limit_check(db, user_id, "submit")
    if not rate_ok:
        raise ValueError("Rate limit exceeded. Maximum 20 submissions per user per minute.")
    
    # Look up the problem
    problem = await _find_problem(db, problem_slug)
    if problem is None:
        raise ValueError("Problem not found")
    
    # Get ALL test cases (public and hidden)
    all_tests = problem.test_cases or []
    
    # Execute via sandbox
    try:
        result: RunResult = run_code(
            language=language,
            code=code,
            tests=all_tests,
            timeout_seconds=timeout_seconds or 5.0,
            backend="judge0",
        )
    except SandboxRunError as e:
        # Sandbox infrastructure failure
        return {
            "problem_slug": problem_slug,
            "language": language,
            "results": [],
            "passed": 0,
            "total": len(all_tests),
            "pass_rate": 0,
            "error": str(e),
        }
    
    rendered = result.tests
    
    # Build response
    passed_count = sum(1 for r in rendered if r.get("passed"))
    total_count = len(rendered)
    pass_rate = passed_count / total_count if total_count > 0 else 0
    
    return {
        "problem_slug": problem_slug,
        "language": language,
        "results": rendered,
        "passed": passed_count,
        "total": total_count,
        "pass_rate": round(pass_rate, 2),
    }