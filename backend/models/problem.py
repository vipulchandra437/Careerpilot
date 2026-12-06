"""DSA Practice Studio problem models (architecture.md §5, PRD §6.3).

The `Problem` holds a curated DSA problem with deterministic test cases
(expected output strings). Grading is done in the sandbox (backend/sandbox)
— never in the API process. `UserProblemProgress` records each student's
submission result and carries the consecutive-correct/wrong counters used by
the adaptive-difficulty logic.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Integer, String, JSON, DateTime, Text, UniqueConstraint, ForeignKey, PrimaryKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Problem(Base):
    """A curated DSA practice problem scoped to {gap_skill, difficulty}.

    ``source`` separates the reviewed curated bank from LLM-generated rows so
    the DSA Studio never shows a generated prompt as if it were curated content.
    ``test_cases`` entries may carry ``isPublic: false``: Run executes public
    cases only, Submit executes everything, and hidden expected output is never
    sent back to the browser.
    """

    __tablename__ = "problem"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    slug: Mapped[str] = mapped_column(
        String(160), nullable=False, unique=True, index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    function_signature: Mapped[str] = mapped_column(Text, nullable=False)
    starter_code: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    language: Mapped[str] = mapped_column(
        String(32), nullable=False, default="python"
    )
    # list of {"name", "stdin", "expected", "isPublic"} — deterministic expected
    # outputs the sandbox grades against. Never derived from the student's
    # runtime. isPublic=false means the expected output is hidden from the
    # browser after Run and Submit.
    test_cases: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    expected_time_complexity: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium", index=True
    )
    topic_ids: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )  # foreign keys to topic.id
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="curated", server_default="curated", index=True
    )
    companies: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    # Progressive hints: [concept, approach, algorithm].
    hints: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # {"python": "code", ...} — returned only on an explicit solution request.
    solutions: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # {"python": "starter", ...}; `starter_code` remains the default.
    starter_templates: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Curated company tags (fictional set used by the career-target wizard).
    companies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Accepted code count (how many users have solved this)
    accepted_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    # Total submission count
    attempts_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Topic(Base):
    """A DSA topic for problem categorisation (e.g. Arrays, DP, Trees)."""

    __tablename__ = "topic"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ProblemTopic(Base):
    """Junction table: many-to-many problem ↔ topic."""

    __tablename__ = "problem_topic"
    __table_args__ = (
        UniqueConstraint(
            "problem_id", "topic_id", name="uq_problem_topic"
        ),
        PrimaryKeyConstraint("problem_id", "topic_id"),
    )

    problem_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("problem.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("topic.id", ondelete="CASCADE"), primary_key=True
    )


class Submission(Base):
    """A student's submission to a Problem (separate from ChallengeAttempt).

    Records the code, sandbox results, and adaptive-difficulty state for
    problems in the DSA Studio curated bank.
    """

    __tablename__ = "submission"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    problem_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    roadmap_milestone_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="failed")
    code_submitted: Mapped[str] = mapped_column(Text, nullable=False)
    # per-test results from the sandbox: {"name", "passed", "timed_out",
    # "exit_code", "stdout", "stderr", "elapsed_ms"}
    results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    difficulty_at_submission: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    consecutive_correct: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    consecutive_wrong: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )