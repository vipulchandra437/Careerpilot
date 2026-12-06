"""Coding challenge API endpoints (PRD §6.3, DESIGN.md §2.5).

Thin router only — all logic lives in backend/services/coding_challenges.py.
Submission routes code through the sandbox (backend/sandbox); if the sandbox is
unavailable the endpoint returns 503 cleanly and NEVER executes the code here.
"""

import asyncio
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.dependencies import get_current_user
from backend.database import get_db
from backend.models.challenge import Challenge, ChallengeAttempt, ChallengeProgress
from backend.models.target_role import TargetRoleProfile
from backend.models.roadmap import RoadmapMilestone, Roadmap
from backend.sandbox.executor import SandboxRunError
from backend.services.coding_challenges import (
    generate_challenge,
    submit_solution,
    get_challenge,
    list_challenges,
    check_solution,
    get_progress_for_skill,
    DIFFICULTIES,
    LANGUAGES,
)

router = APIRouter(prefix="/challenges", tags=["coding-challenges"])

# shortcut: in-memory limiter is per process; use a shared store when running
# several API instances, or one user can exceed the cap by hitting each replica.
_sandbox_attempts: dict[str, deque[float]] = defaultdict(deque)
_SANDBOX_RUNS_PER_MINUTE = 20


def _check_sandbox_rate(user_id: str) -> None:
    """Cap sandbox calls per user so one account cannot hammer the execution service."""
    attempts = _sandbox_attempts[user_id]
    now = time.monotonic()
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()
    if len(attempts) >= _SANDBOX_RUNS_PER_MINUTE:
        raise HTTPException(
            status_code=429,
            detail="Too many runs. Wait a minute and try again.",
        )
    attempts.append(now)


class GenerateRequest(BaseModel):
    skill: str = Field(min_length=1, max_length=60)
    difficulty: str = "adaptive"
    language: str = "python"
    target_role_id: str | None = None
    roadmap_milestone_id: str | None = None

    @field_validator("skill")
    @classmethod
    def limit_skill(cls, value: str) -> str:
        # The skill is interpolated into an LLM prompt. Keep it a short skill
        # name, not a sentence that could carry instructions.
        if not re.fullmatch(r"[A-Za-z0-9 .+#_/-]+", value) or len(value.split()) > 4:
            raise ValueError("Skill must be a short skill name")
        return value


class SubmitRequest(BaseModel):
    code: str = Field(max_length=50_000)
    language: str = "python"
    roadmap_milestone_id: str | None = None

    @field_validator("language")
    @classmethod
    def known_language(cls, value: str) -> str:
        # Only languages the sandbox is configured for may be executed.
        if value not in LANGUAGES:
            raise ValueError("Unsupported language")
        return value


class ChallengeOut(BaseModel):
    id: str
    skill: str
    difficulty: str
    language: str = "python"
    title: str
    prompt: str
    function_signature: str
    starter_code: str
    expected_time_complexity: str | None = None


async def _owned_milestone(db: AsyncSession, user_id: str, milestone_id: str) -> RoadmapMilestone:
    result = await db.execute(
        select(RoadmapMilestone)
        .join(Roadmap, RoadmapMilestone.roadmap_id == Roadmap.id)
        .where(RoadmapMilestone.id == milestone_id)
        .where(Roadmap.user_id == user_id)
    )
    milestone = result.scalar_one_or_none()
    if milestone is None:
        raise HTTPException(status_code=404, detail="Milestone not found")
    return milestone


def _ensure_milestone_matches_skill(milestone: RoadmapMilestone, skill: str) -> None:
    # A passed challenge may only complete the milestone it was generated for.
    if (
        milestone.linked_action_type != "challenge"
        or (milestone.linked_gap_skill or "").strip().lower() != (skill or "").strip().lower()
    ):
        raise HTTPException(status_code=400, detail="Challenge does not match this roadmap milestone")


@router.get("/difficulties")
async def difficulties(user=Depends(get_current_user)):
    """Adapter-friendly list of supported difficulties and languages."""
    return {"difficulties": list(DIFFICULTIES), "languages": list(LANGUAGES)}


@router.get("/practice/stats")
async def practice_stats(
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch user's coding practice statistics."""
    # Total attempts (submissions)
    total_attempts = (
        await db.execute(
            select(ChallengeAttempt).where(ChallengeAttempt.user_id == user.id)
        )
    ).scalars().all()
    total = len(total_attempts)

    # Passed attempts
    passed = sum(1 for a in total_attempts if a.status == "passed")

    # Solve rate
    solve_rate = passed / total if total > 0 else 0.0

    # Difficulty distribution from attempts (one query, not one per attempt)
    difficulty_counts: dict[str, int] = {"beginner": 0, "intermediate": 0, "advanced": 0}
    attempted_ids = {a.challenge_id for a in total_attempts}
    challenges_by_id: dict[str, Challenge] = {}
    if attempted_ids:
        rows = (
            await db.execute(select(Challenge).where(Challenge.id.in_(attempted_ids)))
        ).scalars().all()
        challenges_by_id = {row.id: row for row in rows}
    for a in total_attempts:
        challenge = challenges_by_id.get(a.challenge_id)
        if challenge and challenge.difficulty in difficulty_counts:
            difficulty_counts[challenge.difficulty] += 1

    # Current streak from progress (per-skill aggregated)
    progress_rows = (
        await db.execute(
            select(ChallengeProgress).where(ChallengeProgress.user_id == user.id)
        )
    ).scalars().all()

    # Overall consecutive_correct: take the max across all skills
    overall_streak = 0
    if progress_rows:
        overall_streak = max(
            (p.consecutive_correct for p in progress_rows if p.consecutive_correct is not None),
            default=0,
        )

    curated = (
        await db.execute(
            select(Challenge)
            .where(Challenge.source == "curated")
            .order_by(Challenge.problem_number.asc())
        )
    ).scalars().all()

    # Activity (UTC) from real attempts for contribution graph/streak.
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=offset) for offset in range(125, -1, -1)]
    counts = {day: 0 for day in days}
    solved_days = {day: 0 for day in days}
    for attempt in total_attempts:
        created = getattr(attempt, "created_at", None)
        if created is None:
            continue
        day = created.date()
        if day in counts:
            counts[day] += 1
            if attempt.status == "passed":
                solved_days[day] += 1
    heatmap = [{"date": day.isoformat(), "count": counts[day]} for day in days]

    # Calendar-day contribution streak ending today (or yesterday if today empty).
    active_days = {day for day, count in counts.items() if count > 0}
    streak = 0
    cursor = today if today in active_days else (today - timedelta(days=1))
    while cursor in active_days:
        streak += 1
        cursor -= timedelta(days=1)

    # Last 30 days progress (cumulative solved).
    progress_days = [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    cumulative = 0
    progress_series = []
    for day in progress_days:
        cumulative += solved_days.get(day, 0)
        progress_series.append({"date": day.isoformat(), "solved": cumulative})

    # Deterministic problem of the day: same for every user, stable per date.
    daily_challenge = None
    if curated:
        pick = curated[today.toordinal() % len(curated)]
        daily_challenge = {
            "id": pick.id,
            "slug": pick.slug,
            "number": pick.problem_number,
            "title": pick.title,
            "difficulty": pick.difficulty,
        }

    return {
        "problemCount": len(curated),
        "attempts": total,
        "dailyStreak": overall_streak,
        "contributionStreak": streak,
        "solveRate": round(solve_rate, 2),
        "difficultyStats": difficulty_counts,
        "heatmap": heatmap,
        "progress": progress_series,
        "dailyChallenge": daily_challenge,
    }


@router.get("")
async def browse_challenges(
    skill: str | None = None,
    difficulty: str | None = None,
    language: str | None = None,
    limit: int = 50,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List challenges for the practice browser."""
    return {"challenges": await list_challenges(db, user_id=user.id, skill=skill, difficulty=difficulty, language=language, limit=limit)}


@router.post("/generate", response_model=ChallengeOut)
async def create_challenge(
    req: GenerateRequest,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate (and persist) a challenge for {skill, difficulty, target_role}.

    `difficulty` may be one of the fixed levels OR "adaptive": in the adaptive
    case the level is resolved from the user's ChallengeProgress for this skill
    (2 correct -> step up, 2 incorrect -> step down, PRD §6.3), defaulting to
    "beginner" when no progress exists yet. Optionally ties the challenge to a
    roadmap milestone owned by the user so a passed submission marks that
    milestone's action complete.
    """
    if req.difficulty != "adaptive" and req.difficulty not in DIFFICULTIES:
        raise HTTPException(status_code=400, detail="Invalid difficulty")
    if req.language not in LANGUAGES:
        raise HTTPException(status_code=400, detail="Invalid language")

    if req.difficulty == "adaptive":
        progress = await get_progress_for_skill(db, user.id, req.skill)
        difficulty = progress.current_difficulty if progress else "beginner"
    else:
        difficulty = req.difficulty

    role_name = "General Software Engineer"
    target_role_id = req.target_role_id or "general"
    if req.target_role_id:
        role_result = await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == req.target_role_id))
        role = role_result.scalar_one_or_none()
        if not role:
            raise HTTPException(status_code=404, detail="Target role not found")
        role_name, target_role_id = role.name, role.id

    if req.roadmap_milestone_id:
        milestone = await _owned_milestone(db, user.id, req.roadmap_milestone_id)
        _ensure_milestone_matches_skill(milestone, req.skill)

    challenge = await generate_challenge(
        db, user_id=user.id, skill=req.skill, difficulty=difficulty,
        target_role_id=target_role_id, role_name=role_name, language=req.language, use_llm=True,
    )
    if challenge is None:
        raise HTTPException(
            status_code=502,
            detail="Challenge generation failed (LLM unavailable or invalid output).",
        )

    return ChallengeOut(
        id=challenge.id,
        skill=challenge.skill,
        difficulty=challenge.difficulty,
        language=getattr(challenge, "language", "python") or "python",
        title=challenge.title,
        prompt=challenge.prompt,
        function_signature=challenge.function_signature,
        starter_code=challenge.starter_code,
        expected_time_complexity=challenge.expected_time_complexity,
    )


@router.get("/{challenge_id}", response_model=ChallengeOut)
async def read_challenge(
    challenge_id: str,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch a challenge's prompt/starter (test-case answers are never exposed)."""
    challenge = await get_challenge(db, challenge_id)
    if not challenge:
        raise HTTPException(status_code=404, detail="Challenge not found")
    return ChallengeOut(
        id=challenge.id,
        skill=challenge.skill,
        difficulty=challenge.difficulty,
        language=getattr(challenge, "language", "python") or "python",
        title=challenge.title,
        prompt=challenge.prompt,
        function_signature=challenge.function_signature,
        starter_code=challenge.starter_code,
        expected_time_complexity=challenge.expected_time_complexity,
    )


@router.post("/{challenge_id}/run")
async def run_without_submit(
    challenge_id: str,
    req: SubmitRequest,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    backend: str = "judge0",
):
    """Run code in the sandbox and return results WITHOUT recording a submission.

    Used by the "Run" action (DESIGN.md §2.5) so a student can test against the
    fixed test cases before formally submitting. No attempt is persisted and no
    roadmap milestone is touched. Returns 503 if the sandbox is unavailable.
    ``backend`` is ``judge0`` or ``piston`` and is configured per-process.
    """
    challenge = await get_challenge(db, challenge_id)
    if not challenge:
        raise HTTPException(status_code=404, detail="Challenge not found")
    if getattr(challenge, "source", "") != "curated" or not (challenge.test_cases or []):
        raise HTTPException(status_code=400, detail="This problem is not runnable in the sandbox")
    _check_sandbox_rate(user.id)
    try:
        result = await asyncio.to_thread(
            check_solution, challenge, req.code, True, req.language, backend
        )
    except SandboxRunError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Sandbox unavailable: {e}. Code was not executed.",
        )
    tests = result.tests
    return {
        "passed": result.all_passed,
        "tests": tests,
        "error": result.error,
    }


@router.post("/{challenge_id}/submit")
async def submit(
    challenge_id: str,
    req: SubmitRequest,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run a submission through the sandbox and return graded results.

    Returns 503 if the sandbox is unavailable. It NEVER executes the submitted
    code in the API process (RULES.md §2).
    """
    challenge = await get_challenge(db, challenge_id)
    if not challenge:
        raise HTTPException(status_code=404, detail="Challenge not found")
    if getattr(challenge, "source", "") != "curated" or not (challenge.test_cases or []):
        raise HTTPException(status_code=400, detail="This problem is not runnable in the sandbox")

    if req.roadmap_milestone_id:
        milestone = await _owned_milestone(db, user.id, req.roadmap_milestone_id)
        _ensure_milestone_matches_skill(milestone, challenge.skill)

    _check_sandbox_rate(user.id)
    try:
        attempt = await submit_solution(
            db,
            user_id=user.id,
            challenge=challenge,
            code=req.code,
            language=req.language,
            roadmap_milestone_id=req.roadmap_milestone_id,
        )
    except SandboxRunError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Sandbox unavailable: {e}. Code was not executed.",
        )

    # Return the graded result WITHOUT the student's stored code (not needed).
    passed = attempt.status == "passed"
    return {
        "attempt_id": attempt.id,
        "status": attempt.status,
        "passed": passed,
        "tests": attempt.results,
        "difficulty": attempt.difficulty_at_submission,
        "consecutive_correct": attempt.consecutive_correct,
        "consecutive_wrong": attempt.consecutive_wrong,
        "milestone_marked_done": passed and req.roadmap_milestone_id is not None,
    }
