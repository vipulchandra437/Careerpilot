"""Coding challenge models (architecture.md §3, PRD §6.3).

The `Challenge` holds a fixed set of deterministic test cases (expected output
strings). Grading is done in the sandbox (backend/sandbox) — never in the API
process. `ChallengeAttempt` records each submission result and carries the
consecutive-correct/wrong counters used by the adaptive-difficulty logic.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Integer, String, JSON, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Challenge(Base):
    """A practice challenge scoped to {gap_skill, difficulty, target_role}.

    ``source`` separates the reviewed curated bank from LLM-generated rows so the
    DSA Studio never shows a generated prompt as if it were curated content.
    ``test_cases`` entries may carry ``hidden: true``: Run executes public cases
    only, Submit executes everything, and hidden expected output is never sent
    back to the browser.
    """

    __tablename__ = "challenges"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    target_role_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    skill: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    function_signature: Mapped[str] = mapped_column(Text, nullable=False)
    starter_code: Mapped[str] = mapped_column(Text, nullable=False, default="")
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="python")
    # list of {"name", "stdin", "expected", "hidden"} — deterministic expected
    # outputs the sandbox grades against. Never derived from the student's runtime.
    test_cases: Mapped[list | None] = mapped_column(JSON, nullable=False, default=list)
    expected_time_complexity: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- DSA Studio fields (curated bank) ---------------------------------
    slug: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True, index=True)
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="generated", server_default="generated", index=True
    )
    problem_number: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Progressive hints: [concept, approach, algorithm].
    hints: Mapped[list | None] = mapped_column(JSON, nullable=False, default=list)
    # {"python": "code", ...} — returned only on an explicit solution request.
    solutions: Mapped[dict | None] = mapped_column(JSON, nullable=False, default=dict)
    # {"python": "starter", ...}; `starter_code` remains the default.
    starter_templates: Mapped[dict | None] = mapped_column(JSON, nullable=False, default=dict)
    # Curated company tags (fictional set used by the career-target wizard).
    companies: Mapped[list | None] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class ChallengeAttempt(Base):
    """One submission of a challenge, plus the adaptive-difficulty streak state.

    `consecutive_correct` / `consecutive_wrong` snapshot the streak at the time
    of the attempt so adaptive difficulty (2 correct -> up, 2 incorrect -> down)
    is auditable after the fact.
    """

    __tablename__ = "challenge_attempts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    challenge_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    roadmap_milestone_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="failed")
    code_submitted: Mapped[str] = mapped_column(Text, nullable=False)
    # per-test results from the sandbox: {"name", "passed", "timed_out",
    # "exit_code", "stdout", "stderr", "elapsed_ms"}
    results: Mapped[list | None] = mapped_column(JSON, nullable=False, default=list)
    difficulty_at_submission: Mapped[str | None] = mapped_column(String(20), nullable=True)
    consecutive_correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_wrong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class ChallengeProgress(Base):
    """Per-(user, skill) adaptive-difficulty state (PRD §6.3).

    `consecutive_correct` (2 -> difficulty steps up) and `consecutive_wrong`
    (2 -> difficulty steps down) are updated on every submission and persisted
    here so the next generated challenge for that skill uses the right level.
    """

    __tablename__ = "challenge_progress"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    skill: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    current_difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="beginner"
    )
    consecutive_correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_wrong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class Bookmark(Base):
    """A user's saved problem. One row per (user, challenge)."""

    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("user_id", "challenge_id", name="uq_bookmark_user_challenge"),)

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    challenge_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class UserProblemProgress(Base):
    """Per-(user, problem) status derived from graded submissions.

    ``status`` is "solved" once any submission is accepted, otherwise
    "attempted". This is the source of the Problems-table status icon and the
    real Solved count — never a hard-coded number.
    """

    __tablename__ = "user_problem_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "challenge_id", name="uq_progress_user_challenge"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    challenge_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="attempted")
    attempts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    best_runtime_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DailyChallenge(Base):
    """The deterministic problem of the day (date is an IST calendar day)."""

    __tablename__ = "daily_challenges"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    challenge_date: Mapped[str] = mapped_column(String(10), nullable=False, unique=True, index=True)
    challenge_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
