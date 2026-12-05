"""DSA Studio API (Problems view).

Read-only problem browsing plus bookmarks. Execution still goes through the
existing challenge routes so there is exactly one sandbox path. Solutions are
returned only by the explicit solution endpoint, never with the problem.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.dependencies import get_current_user
from backend.database import get_db
from backend.services.coding_challenges import LANGUAGES
from backend.services.dsa import (
    get_problem,
    get_solution,
    list_problems,
    list_topics,
    toggle_bookmark,
)

router = APIRouter(prefix="/dsa", tags=["dsa-studio"])


@router.get("/problems")
async def browse_problems(
    q: str | None = Query(default=None, max_length=100),
    difficulty: str = Query(default="all", max_length=20),
    topic: str = Query(default="all", max_length=60),
    status: str = Query(default="all", max_length=20),
    bookmarked: bool = False,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {
        "problems": await list_problems(
            db,
            user_id=user.id,
            query=q,
            difficulty=difficulty,
            topic=topic,
            status=status,
            bookmarked_only=bookmarked,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/topics")
async def browse_topics(
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {"topics": await list_topics(db)}


@router.get("/problems/{slug_or_id}")
async def read_problem(
    slug_or_id: str,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    problem = await get_problem(db, user_id=user.id, slug_or_id=slug_or_id)
    if problem is None:
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem


@router.get("/problems/{slug_or_id}/solution")
async def read_solution(
    slug_or_id: str,
    language: str = Query(default="python", max_length=20),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return a full solution only when the student explicitly asks for it."""
    if language not in LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language")
    code = await get_solution(db, slug_or_id=slug_or_id, language=language)
    if code is None:
        raise HTTPException(status_code=404, detail="No solution for this language")
    return {"language": language, "code": code}


@router.post("/problems/{slug_or_id}/bookmark")
async def bookmark_problem(
    slug_or_id: str,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bookmarked = await toggle_bookmark(db, user_id=user.id, slug_or_id=slug_or_id)
    if bookmarked is None:
        raise HTTPException(status_code=404, detail="Problem not found")
    return {"bookmarked": bookmarked}
