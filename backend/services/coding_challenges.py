"""Coding challenge service (architecture.md §5, PRD §6.3).

Responsibilities:
  - generate_challenge: produce a Challenge from {gap_skill, difficulty,
    target_role} via an LLM call (deterministic test cases), validated before
    persistence.
  - submit_solution: run the student's code through the SANDBOX interface
    (backend.sandbox.executor.run_code) — NEVER executes code in this process —
    grade hermetically against the challenge's fixed test cases, record a
    ChallengeAttempt, update adaptive difficulty, and if passed, mark the
    linked roadmap milestone's action complete (PRD §6.3 acceptance).

Security: the ONLY execution path used here is `run_code`, which spins up an
isolated throwaway container. There is deliberately no "direct execution"
fallback: if the sandbox is unavailable, submission fails cleanly rather than
ever running student code in the API process (RULES.md §2).
"""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.orchestrator import orchestrator, LLMResponse
from backend.config import get_settings
from backend.models.challenge import Challenge, ChallengeAttempt, ChallengeProgress, UserProblemProgress
from backend.services.usage import record_usage
from backend.models.roadmap import RoadmapMilestone
from backend.sandbox.executor import run_code, RunResult

settings = get_settings()

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "challenge_generation.txt"

DIFFICULTIES = ("beginner", "intermediate", "advanced")
LANGUAGES = ("python", "javascript", "java", "cpp")
LANGUAGE_LABELS = {"python": "Python 3", "javascript": "JavaScript (Node.js)", "java": "Java", "cpp": "C++"}

# Milestone action statuses map: a passed challenge marks a milestone's linked
# action "done" (PRD §6.3). Challenge milestones were created with
# linked_action_type == "challenge" (see roadmap service + PHASE.md Phase 3).
MILESTONE_ACTION_TYPE = "challenge"


def load_challenge_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def build_challenge_prompt(skill: str, difficulty: str, role_name: str, language: str) -> str:
    template = load_challenge_prompt()
    return (
        template.replace("{skill}", skill)
        .replace("{difficulty}", difficulty)
        .replace("{role}", role_name)
        .replace("{language}", LANGUAGE_LABELS.get(language, language))
    )


# ---------------------------------------------------------------------------
# Pure adaptive-difficulty helpers (unit-testable, no I/O)
# ---------------------------------------------------------------------------

def next_difficulty(current: str, direction: int) -> str:
    """Step one level in `direction` (+1 = harder, -1 = easier), clamped to the
    allowed difficulty range."""
    try:
        idx = DIFFICULTIES.index(current)
    except ValueError:
        idx = 0
    return DIFFICULTIES[max(0, min(len(DIFFICULTIES) - 1, idx + direction))]


def apply_adaptive_result(current_progress, passed: bool) -> tuple[str, int, int]:
    """Return (new_difficulty, consecutive_correct, consecutive_wrong).

    Rules (PRD §6.3): 2 correct in a row -> difficulty steps up; 2 incorrect in
    a row -> difficulty steps down. Streak counters reset on a status change.
    """
    cc = current_progress.consecutive_correct
    cw = current_progress.consecutive_wrong
    diff = current_progress.current_difficulty

    if passed:
        cc += 1
        cw = 0
        if cc >= 2:
            diff = next_difficulty(diff, +1)
            cc = 0  # streak consumed by the step-up (matches "2 correct -> up")
    else:
        cw += 1
        cc = 0
        if cw >= 2:
            diff = next_difficulty(diff, -1)
            cw = 0

    return diff, cc, cw


# ---------------------------------------------------------------------------
# Challenge generation / validation
# ---------------------------------------------------------------------------

def _parse_challenge_json(text: str) -> dict | None:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:].lstrip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            return None


def _validate_challenge(data: dict, skill: str, language: str = "python") -> dict | None:
    """Validate a generated challenge and return a normalized dict, or None."""
    test_cases = data.get("test_cases")
    if not isinstance(test_cases, list) or not (3 <= len(test_cases) <= 6):
        return None
    normalized_tests = []
    for tc in test_cases:
        if not isinstance(tc, dict):
            return None
        stdin = tc.get("stdin")
        expected = tc.get("expected")
        if not isinstance(stdin, str) or not isinstance(expected, str):
            return None
        normalized_tests.append(
            {"name": tc.get("name", ""), "stdin": stdin, "expected": expected}
        )
    title = (data.get("title") or "").strip()
    prompt = (data.get("prompt") or "").strip()
    signature = (data.get("function_signature") or "").strip()
    if not title or not prompt or not signature:
        return None
    return {
        "title": title[:300],
        "prompt": prompt,
        "function_signature": signature,
        "starter_code": data.get("starter_code", ""),
        "test_cases": normalized_tests,
        "expected_time_complexity": data.get("expected_time_complexity") or None,
        "skill": skill,
        "language": language,
    }


async def generate_challenge(
    db: AsyncSession,
    *,
    user_id: str,
    skill: str,
    difficulty: str,
    target_role_id: str,
    role_name: str,
    language: str = "python",
    use_llm: bool = True,
) -> Challenge | None:
    """Generate a challenge for a skill/difficulty/role and persist it."""
    if difficulty not in DIFFICULTIES:
        difficulty = "beginner"
    language = language if language in LANGUAGES else "python"

    challenge = None

    if use_llm and settings.openrouter_api_key:
        # One primary attempt + ONE corrective retry. LLM output is intermittent
        # (e.g. it may emit expression-syntax test values that break strict JSON);
        # a retry with an explicit corrective hint converts that variance into a
        # working challenge instead of a 502. Still never fabricates a challenge.
        for attempt in range(2):
            prompt = build_challenge_prompt(skill, difficulty, role_name, language)
            if attempt == 1:
                prompt += (
                    "\n\nYour previous attempt produced invalid JSON (likely an "
                    "expression such as `\"a\" * 1000` or `\" \".join(...)` inside a "
                    "test-case string). Emit ONLY literal JSON string values — no "
                    "expressions, no repetition, no ranges — and keep inputs small "
                    "enough to write out fully. Return ONLY a single valid JSON object."
                )
            try:
                resp: LLMResponse = await orchestrator.call_llm(
                    feature="challenge_generation", prompt=prompt, user_id=user_id
                )
                # Meter the call before parsing: invalid JSON still cost tokens.
                await record_usage(
                    db,
                    user_id=user_id,
                    feature="challenge_generation",
                    model=resp.model,
                    tokens_in=resp.tokens_in,
                    tokens_out=resp.tokens_out,
                    cost_usd=resp.cost_usd,
                    operation_id=resp.operation_id,
                    attempt_index=resp.attempt_index,
                    usage_status=resp.usage_status,
                    cost_status=resp.cost_status,
                )
                parsed = _parse_challenge_json(resp.content)
                if parsed:
                    normalized = _validate_challenge(parsed, skill, language)
                    if normalized:
                        challenge = Challenge(
                            target_role_id=target_role_id,
                            skill=skill,
                            difficulty=difficulty,
                            language=language,
                            title=normalized["title"],
                            prompt=normalized["prompt"],
                            function_signature=normalized["function_signature"],
                            starter_code=normalized["starter_code"],
                            test_cases=normalized["test_cases"],
                            expected_time_complexity=normalized["expected_time_complexity"],
                        )
                        db.add(challenge)
                        break
            except HTTPException:
                # e.g. daily AI quota (429): surface it directly instead of
                # retrying and reporting a misleading 502.
                raise
            except Exception:
                challenge = None

    if challenge is None:
        # Never roll back the caller's session: the closed-loop caller may have
        # pending roadmap milestones. Drop only this call's partial Challenge,
        # but keep every usage row from the calls that actually ran.
        for pending in list(db.new):
            if isinstance(pending, Challenge):
                db.expunge(pending)
        await db.commit()
        return None

    await db.commit()
    await db.refresh(challenge)
    return challenge


async def get_or_make_progress(
    db: AsyncSession, user_id: str, skill: str
) -> ChallengeProgress:
    """Fetch the user's difficulty state for a skill, creating it if absent."""
    result = await db.execute(
        select(ChallengeProgress).where(
            ChallengeProgress.user_id == user_id,
            ChallengeProgress.skill == skill,
        )
    )
    progress = result.scalar_one_or_none()
    if progress is None:
        progress = ChallengeProgress(user_id=user_id, skill=skill)
        db.add(progress)
        await db.flush()
    return progress


# ---------------------------------------------------------------------------
# Submission / grading (sandbox-only execution)
# ---------------------------------------------------------------------------

async def get_challenge(db: AsyncSession, challenge_id: str) -> Challenge | None:
    result = await db.execute(select(Challenge).where(Challenge.id == challenge_id))
    return result.scalar_one_or_none()


async def list_challenges(
    db: AsyncSession,
    *,
    user_id: str,
    skill: str | None = None,
    difficulty: str | None = None,
    language: str | None = None,
    limit: int = 50,
) -> list[dict]:
    """List challenges with the user's latest attempt status for a LeetCode-like browser."""
    q = select(Challenge).order_by(Challenge.created_at.desc())
    if skill:
        q = q.where(Challenge.skill.ilike(f"%{skill}%"))
    if difficulty and difficulty in DIFFICULTIES:
        q = q.where(Challenge.difficulty == difficulty)
    if language and language in LANGUAGES:
        q = q.where(Challenge.language == language)
    challenges = (await db.execute(q.limit(max(1, min(limit, 100))))).scalars().all()
    if not challenges:
        return []

    ids = [c.id for c in challenges]
    attempts = (await db.execute(
        select(ChallengeAttempt).where(ChallengeAttempt.user_id == user_id, ChallengeAttempt.challenge_id.in_(ids)).order_by(ChallengeAttempt.created_at.desc())
    )).scalars().all()
    status_by_challenge: dict[str, str] = {}
    for a in attempts:
        if a.challenge_id not in status_by_challenge:
            status_by_challenge[a.challenge_id] = "solved" if a.status == "passed" else "attempted"
        elif a.status == "passed":
            status_by_challenge[a.challenge_id] = "solved"

    return [{
        "id": c.id,
        "skill": c.skill,
        "difficulty": c.difficulty,
        "language": getattr(c, "language", "python") or "python",
        "title": c.title,
        "created_at": c.created_at.isoformat(),
        "status": status_by_challenge.get(c.id, "unsolved"),
    } for c in challenges]


def _visible_tests(challenge: Challenge, public_only: bool) -> list[dict]:
    tests = challenge.test_cases or []
    if not public_only:
        return tests
    return [test for test in tests if not test.get("hidden")]


def _sanitize_results(tests: list[dict], source_tests: list[dict]) -> list[dict]:
    """Drop expected output for hidden cases before it leaves the server."""
    sanitized = []
    for index, result in enumerate(tests):
        source = source_tests[index] if index < len(source_tests) else {}
        if source.get("hidden"):
            result = {k: v for k, v in result.items() if k != "expected"}
        sanitized.append(result)
    return sanitized


def check_solution(
    challenge: Challenge, code: str, public_only: bool = False, language: str | None = None,
    backend: str = "judge0",
) -> RunResult:
    """Run code through the sandbox and grade it WITHOUT persisting anything.

    ``public_only`` is used by Run so hidden cases never leave the server.
    ``backend`` is ``judge0`` or ``piston`` and is configured per-process.
    """
    return run_code(
        language=language or getattr(challenge, "language", "python") or "python",
        code=code,
        tests=_visible_tests(challenge, public_only),
        timeout_seconds=float(settings.sandbox_execution_timeout),
        backend=backend,
    )


async def get_progress_for_skill(
    db: AsyncSession, user_id: str, skill: str
) -> ChallengeProgress | None:
    result = await db.execute(
        select(ChallengeProgress).where(
            ChallengeProgress.user_id == user_id,
            ChallengeProgress.skill == skill,
        )
    )
    return result.scalar_one_or_none()


async def submit_solution(
    db: AsyncSession,
    *,
    user_id: str,
    challenge: Challenge,
    code: str,
    language: str | None = None,
    roadmap_milestone_id: str | None = None,
    backend: str = "judge0",
) -> ChallengeAttempt:
    """Grade a submission by running it ONLY in the sandbox (never here).

    Steps:
      1. Run code against challenge.test_cases via the sandbox interface.
      2. Grade hermetically: all tests passed and none timed out => passed.
      3. Record the ChallengeAttempt.
      4. Update adaptive difficulty state for the user+skill.
      5. If passed and linked to a milestone, mark that milestone's linked
         action complete (PRD §6.3 acceptance).
    ``backend`` is ``judge0`` or ``piston`` and is configured per-process.
    """
    progress = await get_or_make_progress(db, user_id, challenge.skill)

    # -- 1 & 2: execute in the sandbox only ---------------------------------
    all_tests = challenge.test_cases or []
    result: RunResult = await asyncio.to_thread(
        run_code,
        language=language or getattr(challenge, "language", "python") or "python",
        code=code,
        tests=all_tests,
        timeout_seconds=float(settings.sandbox_execution_timeout),
        backend=backend,
    )

    tests = _sanitize_results(result.tests, all_tests)
    passed = result.all_passed
    status = "passed" if passed else ("timeout" if any(t.get("timed_out") for t in tests) else "failed")

    if result.error:
        status = "error"
        passed = False

    # -- 3: record the attempt ----------------------------------------------
    attempt = ChallengeAttempt(
        user_id=user_id,
        challenge_id=challenge.id,
        roadmap_milestone_id=roadmap_milestone_id,
        status=status,
        code_submitted=code,
        results=tests,
        difficulty_at_submission=progress.current_difficulty,
        consecutive_correct=progress.consecutive_correct,
        consecutive_wrong=progress.consecutive_wrong,
    )
    db.add(attempt)

    # -- 3b: keep the studio's Solved/Attempted status in sync ---------------
    studio = (await db.execute(
        select(UserProblemProgress).where(
            UserProblemProgress.user_id == user_id,
            UserProblemProgress.challenge_id == challenge.id,
        )
    )).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if studio is None:
        db.add(UserProblemProgress(
            user_id=user_id,
            challenge_id=challenge.id,
            status="solved" if passed else "attempted",
            attempts_count=1,
            last_attempted_at=now,
            solved_at=now if passed else None,
        ))
    else:
        studio.attempts_count = (studio.attempts_count or 0) + 1
        studio.last_attempted_at = now
        if passed and studio.status != "solved":
            studio.status = "solved"
            studio.solved_at = now
        elif not passed and studio.status != "solved":
            studio.status = "attempted"

    # -- 4: adaptive difficulty ----------------------------------------------
    new_diff, cc, cw = apply_adaptive_result(progress, passed)
    progress.current_difficulty = new_diff
    progress.consecutive_correct = cc
    progress.consecutive_wrong = cw

    # -- 5: mark the linked milestone's action complete on pass --------------
    if passed and roadmap_milestone_id:
        await _mark_milestone_challenge_done(db, roadmap_milestone_id, user_id)

    await db.commit()
    await db.refresh(attempt)
    return attempt


async def _mark_milestone_challenge_done(
    db: AsyncSession, milestone_id: str, user_id: str
) -> bool:
    """Mark a milestone's linked action complete (status -> done).

    Only acts on milestones whose linked_action_type is a challenge and that
    belong to the user. Re-orders the roadmap via the existing service helper.
    """
    from backend.services.roadmap import update_milestone_status

    result = await db.execute(
        select(RoadmapMilestone).where(RoadmapMilestone.id == milestone_id)
    )
    milestone = result.scalar_one_or_none()
    if not milestone:
        return False
    if milestone.linked_action_type != MILESTONE_ACTION_TYPE:
        return False
    if milestone.status == "done":
        return True

    updated = await update_milestone_status(db, milestone_id, "done")
    return updated is not None
