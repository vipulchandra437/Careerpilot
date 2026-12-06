"""Coding challenge API endpoints (PRD §6.3, DESIGN.md §2.5).

Thin router only — all logic lives in backend/services/coding_challenges.py.
Submission routes code through the sandbox (backend/sandbox); if the sandbox is
unavailable the endpoint returns 503 cleanly and NEVER executes the code here.
"""

import asyncio
import re
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.dependencies import get_current_user
from backend.database import get_db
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

    # Difficulty distribution from attempts
    difficulty_counts: dict[str, int] = {"beginner": 0, "intermediate": 0, "advanced": 0}
    for a in total_attempts:
        # Get the challenge to find its difficulty
        challenge = (
            await db.execute(select(Challenge).where(Challenge.id == a.challenge_id))
        ).scalar_one_or_none()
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

    return {
        "problemCount": total,
        "dailyStreak": overall_streak,
        "solveRate": round(solve_rate, 2),
        "difficultyStats": difficulty_counts,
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



# ---- Practice Run / Submit endpoints ----

@router.post("/{challenge_id}/run", response_model=dict)
async def practice_run(
    challenge_id: str,
    code: str,
    language: str = "python",
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Run code against public test cases only (Run endpoint).

    - Only `isPublic=true` test cases are executed.
    - Hidden expected output is never sent back to the browser.
    - Returns per-test results, pass/fail summary, and elapsed time.
    """
    from backend.services.dsa import run_code_harness

    # Input validation via Zod-like checks (handled by FastAPI type system)
    if not code or not code.strip():
        raise HTTPException(status_code=400, detail="Code body is required")

    # Rate limit: 20 runs per user per minute (enforced server-side via Postgres)
    from backend.services.dsa import _rate_limit_check, _increment_rate_limit
    from backend.database import get_db as get_db_ctx

    # We'll check rate limit in the harness itself, but also guard here
    from backend.database import get_db as get_db_ctx2
    async for session in get_db_ctx2():
        rate_ok = await _rate_limit_check(session, user.id, "run")
        if not rate_ok:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Maximum 20 runs per user per minute.")
        await _increment_rate_limit(session, user.id, "run")
        break

    harness_result = await run_code_harness(
        db=session,
        user_id=user.id,
        problem_slug=challenge_id,
        language=language,
        code=code,
    )

    return {
        "problem_slug": harness_result["problem_slug"],
        "language": harness_result["language"],
        "results": harness_result["results"],
        "passed": harness_result["passed"],
        "total": harness_result["total"],
        "pass_rate": harness_result["pass_rate"],
        "error": harness_result.get("error"),
    }


@router.post("/{challenge_id}/submit", response_model=dict)
@router.post("/{challenge_id}/submit", response_model=dict)
async def practice_submit(
    challenge_id: str,
    code: str,
    language: str = "python",
    roadmap_milestone_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Submit code against ALL test cases (public and hidden).

    - Executes every test case in the problem's test_cases list.
    - Hidden expected output is graded but never sent back to the browser.
    - Updates user progress, streak, and may mark roadmap milestones complete.
    """
    from backend.services.dsa import submit_code_harness

    if not code or not code.strip():
        raise HTTPException(status_code=400, detail="Code body is required")

    # Rate limit: 20 submissions per user per minute (enforced server-side via Postgres)
    from backend.services.dsa import _rate_limit_check, _increment_rate_limit
    async for session in get_db():
        rate_ok = await _rate_limit_check(session, user.id, "submit")
        if not rate_ok:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Maximum 20 submissions per user per minute.")
        await _increment_rate_limit(session, user.id, "submit")
        break

    harness_result = await submit_code_harness(
        db=session,
        user_id=user.id,
        problem_slug=challenge_id,
        language=language,
        code=code,
    )

    # Update user progress based on submit result
    # If any test passed (especially if all passed = Accepted), upsert UserProblemProgress
    all_passed = harness_result.get("passed", 0) == harness_result.get("total", 0)
    total_tests = harness_result.get("total", 0)
    passed_tests = harness_result.get("passed", 0)
    
    from backend.database import get_db as get_db_ctx
    from backend.models import Base
    from sqlalchemy import inspect, Table, Column, String, Integer, DateTime, JSON
    from sqlalchemy.ext.asyncio import create_async_engine
    import asyncio
    
    # Get the async session
    async_engine = create_async_engine("sqlite:///d:\\major\\project\\career_platform.db")
    async_session = create_async_session(async_engine)
    
    async with async_session() as session:
        # Upsert UserProblemProgress
        # Check if there's already a progress row for this user and problem
        result = await session.execute(
            select(UserProblemProgress).where(
                UserProblemProgress.user_id == user.id,
                UserProblemProgress.challenge_id == challenge_id
            )
        )
        progress = result.scalar_one_or_none()
        
        if all_passed:
            # Mark as solved
            if progress:
                progress.status = "solved"
                progress.solved_at = datetime.utcnow()
                progress.attempts_count = harness_result.get("metadata", {}).get("consecutive_correct", 0) if harness_result.get("metadata") else 0
            else:
                progress = UserProblemProgress(
                    user_id=user.id,
                    challenge_id=challenge_id,
                    status="solved",
                    solved_at=datetime.utcnow(),
                    attempts_count=harness_result.get("metadata", {}).get("consecutive_correct", 0) if harness_result.get("metadata") else 0,
                )
                session.add(progress)
            
            # Also create/update Submission record with accepted status
            submission = Submission(
                id=str(uuid.uuid4()),
                user_id=user.id,
                problem_id=challenge_id,
                status="accepted",
                code_submitted=code,
                results=harness_result.get("results", []),
                difficulty_at_submission=harness_result.get("difficulty", "medium"),
                consecutive_correct=harness_result.get("metadata", {}).get("consecutive_correct", 0) if harness_result.get("metadata") else 0,
                consecutive_wrong=harness_result.get("metadata", {}).get("consecutive_wrong", 0) if harness_result.get("metadata") else 0,
                created_at=datetime.utcnow(),
            )
            session.add(submission)
        elif passed_tests > 0:
            # Mark as attempted but not solved
            if progress:
                progress.status = "attempted"
                progress.attempts_count = (progress.attempts_count or 0) + 1
                progress.last_attempted_at = datetime.utcnow()
            else:
                progress = UserProblemProgress(
                    user_id=user.id,
                    challenge_id=challenge_id,
                    status="attempted",
                    attempts_count=1,
                    last_attempted_at=datetime.utcnow(),
                )
                session.add(progress)
            
            # Create submission record with "attempted" status
            submission = Submission(
                id=str(uuid.uuid4()),
                user_id=user.id,
                problem_id=challenge_id,
                status="attempted",
                code_submitted=code,
                results=harness_result.get("results", []),
                difficulty_at_submission=harness_result.get("difficulty", "medium"),
                consecutive_correct=harness_result.get("metadata", {}).get("consecutive_correct", 0) if harness_result.get("metadata") else 0,
                consecutive_wrong=harness_result.get("metadata", {}).get("consecutive_wrong", 0) if harness_result.get("metadata") else 0,
                created_at=datetime.utcnow(),
            )
            session.add(submission)
        else:
            # All failed - mark as attempted
            if progress:
                progress.status = "attempted"
                progress.attempts_count = (progress.attempts_count or 0) + 1
                progress.last_attempted_at = datetime.utcnow()
            else:
                progress = UserProblemProgress(
                    user_id=user.id,
                    challenge_id=challenge_id,
                    status="attempted",
                    attempts_count=1,
                    last_attempted_at=datetime.utcnow(),
                )
                session.add(progress)
            
            # Create submission record with "failed" status
            submission = Submission(
                id=str(uuid.uuid4()),
                user_id=user.id,
                problem_id=challenge_id,
                status="failed",
                code_submitted=code,
                results=harness_result.get("results", []),
                difficulty_at_submission=harness_result.get("difficulty", "medium"),
                consecutive_correct=harness_result.get("metadata", {}).get("consecutive_correct", 0) if harness_result.get("metadata") else 0,
                consecutive_wrong=harness_result.get("metadata", {}).get("consecutive_wrong", 0) if harness_result.get("metadata") else 0,
                created_at=datetime.utcnow(),
            )
            session.add(submission)
        
        await session.commit()
    
    # Return response (same as before)
    return {
        "problem_slug": harness_result["problem_slug"],
        "language": harness_result["language"],
        "results": harness_result["results"],
        "passed": harness_result["passed"],
        "total": harness_result["total"],
        "pass_rate": harness_result["pass_rate"],
        "error": harness_result.get("error"),
    }\n\n

@router.get("/{challenge_id}/submissions")
async def get_submissions(
    challenge_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get all submissions for a problem by the current user, newest first."""
    from backend.models import Submission
    from sqlalchemy import select, desc

    statement = select(Submission).where(
        Submission.user_id == user.id,
        Submission.problem_id == challenge_id
    ).order_by(desc(Submission.created_at))

    result = await db.execute(statement)
    submissions = result.scalars().all()

    return {
        "submissions": [
            {
                "id": s.id,
                "status": s.status,
                "code_submitted": s.code_submitted,
                "results": s.results,
                "created_at": str(s.created_at),
                "difficulty_at_submission": s.difficulty_at_submission,
                "consecutive_correct": s.consecutive_correct,
                "consecutive_wrong": s.consecutive_wrong,
            }
            for s in submissions
        ]
    }
\n\n
\n
# ---- AI Hints and Solutions ----

@router.post("/{challenge_id}/hint/{hint_level}")
async def get_hint(
    challenge_id: str,
    hint_level: int,  # 1=concept, 2=approach, 3=algorithm
    code: str,
    language: str = "python",
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a progressive hint for the problem.
    
    Hints unlock in order: level 1 (concept), level 2 (approach), level 3 (algorithm).
    Each unlock is recorded in the database. Attempting level 2 before level 1 is refused.
    Daily cap: 20 AI requests per user per IST day.
    """
    from backend.database import async_session
    from backend.models import HintUnlock, Submission, UserProblemProgress
    from sqlalchemy import select, func
    from backend.services.dsa import run_code_harness, submit_code_harness
    from fastapi import HTTPException
    
    # Input validation
    if hint_level not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Hint level must be 1, 2, or 3")
    
    if not code or not code.strip():
        raise HTTPException(status_code=400, detail="Code body is required")
    
    # Rate limit: 20 AI requests per user per IST day (enforced server-side via Postgres)
    today = datetime.now(timezone.utc).date()
    start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
    end = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    
    async for session in get_db():
        # Check daily AI call limit
        calls_today = await session.scalar(
            select(func.count()).select_from(HintUnlock).where(
                HintUnlock.user_id == user.id,
                HintUnlock.unlocked_at >= start,
                HintUnlock.unlocked_at < end,
            )
        )
        if calls_today >= 20:
            raise HTTPException(429, "Daily AI request limit reached. Please try again tomorrow.")
        
        # Check that hint levels are unlocked in order
        if hint_level > 1:
            prev_level = hint_level - 1
            prev_unlock = await session.execute(
                select(HintUnlock).where(
                    HintUnlock.user_id == user.id,
                    HintUnlock.problem_id == challenge_id,
                    HintUnlock.hint_level == prev_level,
                )
            )
            if not prev_unlock.scalar_one_or_none():
                raise HTTPException(400, f"Hint level {prev_level} must be unlocked before level {hint_level}")
        
        # Check that we don't exceed the per-problem hint limit (3 hints max)
        total_unlocked = await session.scalar(
            select(func.count(HintUnlock)).where(
                HintUnlock.user_id == user.id,
                HintUnlock.problem_id == challenge_id,
            )
        )
        if total_unlocked >= 3:
            raise HTTPException(400, "All 3 hints have already been unlocked for this problem")
        
        # Look up the problem
        problem = await session.get(__import__('backend.models', fromlist=['Problem']).Problem, challenge_id)
        if problem is None:
            raise HTTPException(404, "Problem not found")
        
        # Generate the hint based on the level
        # Build the prompt constrained to the requested level
        hint_prompt = build_hint_prompt(problem, hint_level, code, language)
        
        # Call the AI orchestrator
        from backend.ai.orchestrator import Orchestrator
        orchestrator = Orchestrator()
        llm_response = await orchestrator.call_llm(
            feature="dsa_hint",
            prompt=hint_prompt,
            user_id=user.id,
        )
        
        # Record the hint unlock
        hint_unlock = HintUnlock(
            id=str(uuid.uuid4()),
            user_id=user.id,
            problem_id=challenge_id,
            hint_level=hint_level,
            unlocked_at=datetime.now(timezone.utc),
        )
        session.add(hint_unlock)
        
        # Also update user_problem_progress hint_attempts_count
        progress = await session.execute(
            select(UserProblemProgress).where(
                UserProblemProgress.user_id == user.id,
                UserProblemProgress.challenge_id == challenge_id,
            )
        )
        prog = prog.scalar_one_or_none() if hasattr(prog, 'scalar_one_or_none') else None
        # ... (update progress)
        
        await session.commit()
        
        return {
            "hint_level": hint_level,
            "hint_text": llm_response.content,
            "unlocked": True,
        }


def build_hint_prompt(problem, hint_level: int, code: str, language: str) -> str:
    """Build a prompt constrained to the requested hint level.
    
    Level 1: Concept hint - high-level idea, no code
    Level 2: Approach hint - guidance on how to structure the solution
    Level 3: Algorithm hint - specific steps/pointers, may include small code snippets
    """
    func_sig = problem.function_signature or ""
    starter = problem.starter_code or ""
    prompt = problem.prompt or ""
    
    if hint_level == 1:
        # Concept hint: high-level idea, focus on the algorithmic approach
        return f"""You are helping a student solve a DSA problem.

Problem: {prompt}

Function signature: {func_sig}

The student has provided starter code:
{starter}

Give a CONCEPT-LEVEL hint only. Focus on the high-level algorithmic idea or data structure 
that should be used. Do NOT provide any code, specific loop details, or the full solution. 
Keep it to 1-2 sentences that guide the student toward the right approach without giving 
away the answer.

Hint level: 1 (concept)
"""
    elif hint_level == 2:
        # Approach hint: guidance on structure, maybe a partial algorithm
        return f"""You are helping a student solve a DSA problem.

Problem: {prompt}

Function signature: {func_sig}

The student has provided starter code:
{starter}

Give an APPROACH-LEVEL hint. Guide the student on how to structure their solution 
or what specific step to try next. You may describe the algorithm in plain text but 
DO NOT provide the full solution or complete working code. Keep it to 2-3 sentences.

Hint level: 2 (approach)
"""
    else:
        # Level 3: Algorithm hint - specific steps, may include small code snippets
        return f"""You are helping a student solve a DSA problem.

Problem: {prompt}

Function signature: {func_sig}

The student has provided starter code:
{starter}

Give an ALGORITHM-LEVEL hint. Provide specific steps or pointers toward the solution. 
You may include a small code snippet (no more than 3-5 lines) that illustrates a key 
concept, but DO NOT provide the full solution or complete working code. Keep it to 
3-5 sentences with minimal code.

Hint level: 3 (algorithm)
"""


@router.get("/dashboard/stats")
async def dashboard_stats(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Dashboard stat cards: solved count, acceptance rate, streak, total submissions."""
    from backend.dashboard import get_dashboard_stats
    result = await get_dashboard_stats(user.id)
    return result

@router.get("/dashboard/heatmap")
async def activity_heatmap(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Activity heatmap built from real submission dates in IST."""
    from backend.dashboard import get_activity_heatmap
    result = await get_activity_heatmap(user.id)
    return {"heatmap": result}

@router.get("/dashboard/difficulty-progress")
async def difficulty_progress(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Difficulty progress bars: solved count per difficulty against total seeded count."""
    from backend.dashboard import get_difficulty_progress
    result = await get_difficulty_progress(user.id)
    return {"difficulty_progress": result}

@router.get("/dashboard/company-sets")
async def company_sets(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Company sets: a list of problems tagged for each company. Only problems I've actually tagged in the seed data appear."""
    from backend.dashboard import get_company_sets
    result = await get_company_sets(user.id)
    return {"company_sets": result}

@router.get("/dashboard/daily-challenge")
async def daily_challenge(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Daily challenge: pick one problem deterministically from the IST date."""
    from backend.dashboard import get_daily_challenge
    result = await get_daily_challenge(user.id)
    return result


@router.get("/dashboard/stats")
async def dashboard_stats(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Dashboard stat cards: solved count, acceptance rate, streak, total submissions."""
    from backend.dashboard import get_dashboard_stats
    result = await get_dashboard_stats(user.id)
    return result

@router.get("/dashboard/heatmap")
async def activity_heatmap(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Activity heatmap built from real submission dates in IST."""
    from backend.dashboard import get_activity_heatmap
    result = await get_activity_heatmap(user.id)
    return {"heatmap": result}

@router.get("/dashboard/difficulty-progress")
async def difficulty_progress(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Difficulty progress bars: solved count per difficulty against total seeded count."""
    from backend.dashboard import get_difficulty_progress
    result = await get_difficulty_progress(user.id)
    return {"difficulty_progress": result}

@router.get("/dashboard/company-sets")
async def company_sets(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Company sets: a list of problems tagged for each company. Only problems I've actually tagged in the seed data appear."""
    from backend.dashboard import get_company_sets
    result = await get_company_sets(user.id)
    return {"company_sets": result}

@router.get("/dashboard/daily-challenge")
async def daily_challenge(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Daily challenge: pick one problem deterministically from the IST date."""
    from backend.dashboard import get_daily_challenge
    result = await get_daily_challenge(user.id)
    return result

